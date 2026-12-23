"""«Traza una carretera tipo C de Ciudad Victoria a Jaumave»: consigue el terreno, busca la ruta, la dibuja y la revisa (2.71.0).

`design_route` junta los datos (Copernicus GLO-30 y ESA WorldCover, o el MDE del proyecto), llama a `core/route_design.py` en otro
hilo y guarda todo en `<descargas>/Trazos/<nombre>`: GeoPackage, perfil, tablas en CSV, plano en DXF y memoria en Word y PDF.
`route_standards` enseña los valores que se usan y de qué documento sale cada uno.
"""
import csv
import json
import math
import os
import re
from pathlib import Path
from urllib.parse import urlencode

from ..core import route_norms as N
from ..core.i18n import tr
from ..core.text import normalize
from .registry import RISK_EDIT, RISK_READ, Param, ToolError

FOLDER = "Trazos"
MAX_KM = 150.0
LAST = N.LAST
_COORD = re.compile(r"^\s*(-?\d+(?:\.\d+)?)\s*[,; ]\s*(-?\d+(?:\.\d+)?)\s*$")
ROAD_TYPES = ["ET", "ET4", "A", "A4", "B", "C", "D"]
RAIL_TYPES = ["carga", "mixta", "pasajeros"]


# ------------------------------------------------------------------ por dónde pasa
def _search_place(text):
    """Resultados de OpenStreetMap para un lugar, con el más importante primero."""
    from . import geocode_tools
    try:
        raw = geocode_tools._get("%s/search?%s" % (geocode_tools.NOMINATIM, urlencode({"q": text, "format": "jsonv2", "limit": 8})))
        return geocode_tools.parse_nominatim(raw)
    except (OSError, ValueError) as exc:
        raise ToolError("No pude buscar «%s» en OpenStreetMap: %s. También puedes dar las coordenadas o una capa de puntos." % (text, exc))


def _far(a, b):
    """Kilómetros entre dos (lon, lat)."""
    k = math.cos(math.radians((a[1] + b[1]) / 2))
    return 111.32 * math.hypot((a[0] - b[0]) * k, a[1] - b[1])


def _best_place(text, rows, near=None):
    """El resultado que la persona quiso decir: la población y no el centro de su municipio, y el de México entre homónimos.

    OpenStreetMap pone primero el municipio de Jaumave, cuyo centro queda a 9 km del pueblo, y al Tampico de Illinois.
    """
    def pick(found):
        found = sorted(found, key=lambda r: not re.search(r"m[eé]xico$", r["nombre"].strip(), re.I))
        close = [r for r in found if near and _far(near, (r["lon"], r["lat"])) <= MAX_KM]
        return close or found

    def town(found, area):
        return next((r for r in found if r["tipo"].startswith("place/") and
                     _far((area["lon"], area["lat"]), (r["lon"], r["lat"])) <= 80), None)

    row = pick(rows)[0]
    if not row["tipo"].startswith("boundary/"):
        return row, False
    found = town(pick(rows), row)
    if not found and not text.lower().startswith("ciudad "):         # el municipio de Tula, su cabecera Ciudad Tula
        try:
            more = _search_place("Ciudad " + text)
            found = town(pick(more), row) if more else None
        except ToolError:
            found = None
    return (found, False) if found else (row, True)


def _stop(qtools, text, near=None, notes=None):
    """(lon, lat, nombre) de coordenadas «lat, lon», una capa de puntos o un lugar."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsVectorLayer
    from .world_zone import _layer
    text = str(text).strip().strip("«»\"'")
    m = _COORD.match(text)
    if m:
        lat, lon = float(m[1]), float(m[2])
        if abs(lat) > 90 and abs(lon) <= 90:
            lat, lon = lon, lat
        if abs(lat) > 80 or abs(lon) > 180:
            raise ToolError("«%s» no son coordenadas válidas. Escríbelas como latitud, longitud." % text)
        return lon, lat, "%.5f, %.5f" % (lat, lon)
    layer = _layer(qtools, text)
    if isinstance(layer, QgsVectorLayer):
        rows = [f for f in (layer.getSelectedFeatures() if layer.selectedFeatureCount() else layer.getFeatures()) if f.hasGeometry()]
        if len(rows) != 1:
            raise ToolError("La capa «%s» tiene %d elementos. Selecciona uno para usarlo como punto del trazo." % (layer.name(), len(rows)))
        g = rows[0].geometry().centroid()
        g.transform(QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), qtools.project))
        return g.asPoint().x(), g.asPoint().y(), layer.name()
    rows = _search_place(text)
    if not rows:
        raise ToolError("No encontré «%s». Escribe también el estado, o da sus coordenadas." % text)
    row, area = _best_place(text, rows, near)
    if area and notes is not None:
        notes.append(tr("«%s» aparece como municipio o zona, no como población: usé su centro. Si no es ahí, da las coordenadas.") % text)
    return row["lon"], row["lat"], row["nombre"]


def _points_of(qtools, name):
    """Puntos de una capa, en su orden, como origen, puntos intermedios y destino."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform
    layer = qtools.resolve_layer(name, vector=True)
    tx = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), qtools.project)
    out = []
    for f in (layer.getSelectedFeatures() if layer.selectedFeatureCount() else layer.getFeatures()):
        if f.hasGeometry():
            g = f.geometry()
            g.transform(tx)
            for v in g.vertices():
                out.append((v.x(), v.y()))
    return layer, out


# ------------------------------------------------------------------ terreno
def _epsg(lon, lat):
    return (32600 if lat >= 0 else 32700) + min(60, int((lon + 180) // 6) + 1)


def _terrain(cache, box, epsg, cell, dem, notes, tick):
    """(ds del MDE en UTM, clases de suelo). Sólo GDAL: corre en otro hilo. Lo bajado se reutiliza."""
    from osgeo import gdal, osr
    from ..core import global_rasters as gr
    from .global_raster_tools import _remote
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(epsg)
    common = dict(dstSRS=srs.ExportToWkt(), outputBounds=box, xRes=cell, yRes=cell)
    key = "%d_%d_%d_%d_%d_%d" % ((epsg, cell) + tuple(int(v) for v in box))
    if dem:
        ds = gdal.Warp("", dem, format="MEM", resampleAlg="average" if cell > 15 else "bilinear", dstNodata=-9999, outputType=gdal.GDT_Float32,
                       **common)
        if ds is None:
            raise ToolError("No pude leer el MDE en la zona del trazo.")
    else:
        path = Path(cache) / ("mde_%s.tif" % key)
        ds = gdal.Open(str(path)) if path.exists() else None
        if ds is None:
            tick(2, tr("Bajo el terreno (Copernicus, 30 m)…"))
            ds = _mosaic(gr.tiles("copernicus_dem", _wgs_box(box, epsg)), path, "bilinear", -9999, gdal.GDT_Float32, common, _remote)
            if ds is None:
                raise ToolError("No pude bajar el terreno. Revisa tu conexión o usa un MDE tuyo: «con el MDE …».")
    path = Path(cache) / ("suelo_%s.tif" % key)
    cover = gdal.Open(str(path)) if path.exists() else None
    if cover is None:
        tick(20, tr("Bajo la cobertura del suelo (agua y zonas construidas)…"))
        try:
            cover = _mosaic(gr.tiles("worldcover", _wgs_box(box, epsg)), path, "mode", 0, gdal.GDT_Byte, common, _remote)
        except (RuntimeError, OSError):
            cover = None
    if cover is None:
        notes.append(tr("No pude bajar la cobertura del suelo: el trazo no sabe dónde hay agua ni zonas construidas. Revísalo con cuidado."))
    return ds, None if cover is None else cover.ReadAsArray()


def _wgs_box(box, epsg):
    from osgeo import osr
    a, b = osr.SpatialReference(), osr.SpatialReference()
    a.ImportFromEPSG(epsg)
    b.ImportFromEPSG(4326)
    for s in (a, b):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    t = osr.CoordinateTransformation(a, b)
    pts = [t.TransformPoint(x, y)[:2] for x in (box[0], (box[0] + box[2]) / 2, box[2]) for y in (box[1], (box[1] + box[3]) / 2, box[3])]
    return min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts)


def _mosaic(urls, path, how, nodata, kind, common, remote):
    """Recorta y une los cuadros. En mar abierto el cuadro no existe: se omite si hay otros."""
    from osgeo import gdal
    found = []
    for url in urls:
        try:
            ds = gdal.Open(remote(url))
        except RuntimeError:
            ds = None
        if ds is not None:
            found.append(ds)
    if not found:
        return None
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    part = str(path) + ".part.tif"
    out = gdal.Warp(part, found, format="GTiff", resampleAlg=how, dstNodata=nodata, outputType=kind,
                    creationOptions=["COMPRESS=DEFLATE", "TILED=YES"], **common)
    if out is None:
        return None
    out = found = None
    os.replace(part, str(path))
    return gdal.Open(str(path))


# ------------------------------------------------------------------ cruces con lo que ya existe
def _cross_query(pts):
    line = ",".join("%.5f,%.5f" % (lat, lon) for lon, lat in pts)
    around = "(around:60,%s)" % line
    return ('[out:json][timeout:60];(way%s["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified)$"];'
            'way%s["railway"="rail"];way%s["waterway"~"^(river|stream|canal)$"];);out geom;' % (around, around, around))


def _parse_cross(raw):
    data = json.loads(raw)
    if data.get("remark") and "error" in str(data["remark"]).lower():
        raise ValueError(data["remark"])
    out = []
    for e in data["elements"]:
        tags, pts = e.get("tags") or {}, [(g["lon"], g["lat"]) for g in e.get("geometry") or []]
        if len(pts) > 1:
            kind = "vía férrea" if tags.get("railway") else "corriente de agua" if tags.get("waterway") else "carretera o camino"
            out.append((pts, kind, tags.get("name") or tags.get("ref") or "", tags.get("highway") or tags.get("waterway") or "rail"))
    return out


def _advice(kind, detail, p, s, structures):
    if any(a <= s <= b for k, a, b in structures if k == "tunel"):
        return "Pasa por encima del túnel"
    if any(a <= s <= b for k, a, b in structures if k == "puente"):
        return "Pasa bajo el viaducto"
    if kind == "corriente de agua":
        return "Puente, según el estudio hidrológico" if detail == "river" else "Alcantarilla, según el estudio hidrológico"
    if kind == "vía férrea" or p["mode"] == "ferrocarril":
        return "Paso a desnivel: 7.50 m libres sobre el riel"
    return "Paso a desnivel" if p["type"] in ("ET2", "ET4", "A4") or detail in ("motorway", "trunk") else "Entronque o cruce a nivel"


# ------------------------------------------------------------------ escribir
def _layer_file(path, name, geom, crs, fields, rows, first=False):
    from qgis.core import QgsFeature, QgsField, QgsFields, QgsProject, QgsVectorFileWriter, QgsWkbTypes
    from .data_tools import _variant
    schema = QgsFields()
    for key, kind in fields:
        schema.append(QgsField(key, _variant(kind)))
    opts = QgsVectorFileWriter.SaveVectorOptions()
    opts.driverName, opts.layerName, opts.fileEncoding = "GPKG", name, "UTF-8"
    actions = getattr(QgsVectorFileWriter, "ActionOnExistingFile", QgsVectorFileWriter)
    opts.actionOnExistingFile = actions.CreateOrOverwriteFile if first else actions.CreateOrOverwriteLayer
    writer = QgsVectorFileWriter.create(str(path), schema, getattr(QgsWkbTypes, geom), crs, QgsProject.instance().transformContext(), opts)
    if writer.hasError():
        raise ToolError("No pude guardar el trazo en «%s»." % path)
    for g, values in rows:
        f = QgsFeature(schema)
        f.setGeometry(g)
        f.setAttributes([v if not hasattr(v, "item") else v.item() for v in values])
        writer.addFeature(f)
    del writer


def _span(d, a, b, step=5.0):
    """Puntos del eje entre dos cadenamientos."""
    import numpy as np
    s = np.unique(np.r_[a, np.arange(math.ceil(a / step) * step, b, step), b])
    x, y, _t, _k = d.axis.at(s)
    return list(zip(x.tolist(), y.tolist())), s


def _ceros(d):
    """[(polígono, tipo, inicio, fin)]: lo que ocupa la obra fuera de puentes y túneles."""
    import numpy as np
    from qgis.core import QgsGeometry, QgsPointXY
    gap = d.ground - d.z
    built = np.zeros(len(d.s), bool)
    for _k, a, b in d.structures:
        built |= (d.s >= a) & (d.s <= b)
    kind = np.where(built, 0, np.where(gap >= 0, 1, 2))
    nx, ny = -np.sin(d.th), np.cos(d.th)
    out, i = [], 0
    while i < len(kind) - 1:
        j = i + 1
        while j < len(kind) - 1 and kind[j] == kind[i]:
            j += 1
        if kind[i]:
            q = slice(i, j + 1)
            left = [QgsPointXY(a, b) for a, b in zip(d.x[q] + nx[q] * d.left[q], d.y[q] + ny[q] * d.left[q])]
            right = [QgsPointXY(a, b) for a, b in zip(d.x[q] - nx[q] * d.right[q], d.y[q] - ny[q] * d.right[q])]
            g = QgsGeometry.fromPolygonXY([left + right[::-1] + left[:1]])
            if not g.isGeosValid():
                g = g.buffer(0, 4)
            if not g.isEmpty():
                g.convertToMultiType()
                out.append((g, "corte" if kind[i] == 1 else "terraplén", float(d.s[i]), float(d.s[j])))
        i = j
    return out


def _tables(folder, d):
    from ..core import route_design as R
    p, files = d.p, []
    rail = p["mode"] == "ferrocarril"

    def write(name, head, rows):
        path = folder / name
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(head)
            w.writerows(rows)
        files.append(str(path))
    arcs = {}
    for e in d.axis.elements:
        if e["pi"]:
            arcs.setdefault(e["pi"], []).append(e)
    rows = []
    for i, c in enumerate(d.axis.curves, 1):
        if not c["r"]:
            continue
        es = arcs[i]
        rows.append([i, "izquierda" if c["delta"] > 0 else "derecha", round(math.degrees(abs(c["delta"])), 4), round(c["r"], 2),
                     round(N.degree(c["r"]), 3), round(c["ls"], 2), round(c["arc"], 2), round(c["t"], 2),
                     round(N.cant(p, c["r"]) * (1 if rail else 100), 2)] + [round(N.unbalance(p, c["r"]), 1) if rail else N.widening(p, c["r"])] +
                    [R.km(es[0]["s0"]), R.km(es[-1]["s0"] + es[-1]["length"]), round(d.axis.pis[i][0], 2), round(d.axis.pis[i][1], 2)])
    write("curvas_horizontales.csv", ["curva", "sentido", "deflexion_grados", "radio_m", "grado", "espiral_m", "arco_m", "subtangente_m",
                                      "sobreelevacion_mm" if rail else "sobreelevacion_pct"] + ["desbalance_mm" if rail else "ampliacion_m"] +
          ["inicio", "fin", "pi_x", "pi_y"], rows)
    pr, rows = d.prof, []
    for i, s in enumerate(pr["s"]):
        inner = 0 < i < len(pr["s"]) - 1
        ln = float(pr["len"][i - 1]) if inner else 0
        rows.append([R.km(s), round(float(s), 2), round(float(pr["pz"][i]), 2), round(float(pr["g"][i]) * 100, 3) if i < len(pr["g"]) else "",
                     round(ln, 1) if inner else "", ("cresta" if pr["a"][i - 1] < 0 else "columpio") if inner and ln else "",
                     round(ln / abs(float(pr["a"][i - 1])), 1) if inner and ln else ""])
    write("rasante.csv", ["cadenamiento", "distancia_m", "elevacion_piv_m", "pendiente_salida_pct", "curva_vertical_m", "tipo", "K"], rows)
    write("estaciones.csv", ["cadenamiento", "x", "y", "terreno_m", "rasante_m", "corte_m", "area_corte_m2", "area_terraplen_m2",
                             "volumen_acumulado_m3"],
          [[R.km(s), round(x, 2), round(y, 2), round(g, 2), round(z, 2), round(g - z, 2), round(c, 1), round(f, 1), round(m)]
           for s, x, y, g, z, c, f, m in zip(*(a.tolist() for a in (d.s, d.x, d.y, d.ground, d.z, d.cut, d.fill, d.mass)))])
    write("revision.csv", ["concepto", "encontrado", "limite", "resultado", "donde", "fuente"],
          [[c[0], c[1], c[2], c[3], c[4], N.SOURCES[c[5]][1]] for c in d.checks])
    return files


def _dxf(path, epsg, axis, polygons, points):
    """Plano para CAD: eje en 3D, derecho de vía, ceros y cadenamientos, cada uno en su capa."""
    from osgeo import ogr
    ds = ogr.GetDriverByName("DXF").CreateDataSource(str(path))
    if ds is None:
        return False
    lyr = ds.CreateLayer("entities", None, ogr.wkbUnknown)

    def add(geom, layer, style=None):
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetField("Layer", layer)
        f.SetGeometry(geom)
        if style:
            f.SetStyleString(style)
        lyr.CreateFeature(f)
    g = ogr.Geometry(ogr.wkbLineString25D)
    for x, y, z in axis:
        g.AddPoint(x, y, z)
    add(g, "EJE")
    for name, geom in polygons:
        poly = ogr.CreateGeometryFromWkb(bytes(geom.asWkb()))
        for i in range(poly.GetGeometryCount() or 0):
            part = poly.GetGeometryRef(i)
            ring = part.GetGeometryRef(0) if part.GetGeometryCount() else part
            line = ogr.Geometry(ogr.wkbLineString)
            for j in range(ring.GetPointCount()):
                line.AddPoint_2D(*ring.GetPoint_2D(j))
            add(line, name)
    for x, y, text, turn in points:
        q = ogr.Geometry(ogr.wkbPoint)
        q.AddPoint_2D(x, y)
        add(q, "CADENAMIENTO", 'LABEL(f:"Arial",t:"%s",s:12g,a:%.1f)' % (text, turn))
    del ds
    return True


def _picture(d, title, path):
    """Perfil: terreno, rasante, puentes, túneles y pendientes; abajo, la curva de volúmenes acumulados."""
    import numpy as np
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    fig = Figure(figsize=(15, 8), dpi=150, facecolor="white")
    FigureCanvasAgg(fig)
    top, low = fig.subplots(2, 1, sharex=True, gridspec_kw={"height_ratios": [3.2, 1], "hspace": .12})
    x, z, g = d.s / 1000, d.z, d.ground
    top.fill_between(x, g, z, where=g >= z, color="#d98f5c", alpha=.75, linewidth=0, interpolate=True, label=tr("Corte"))
    top.fill_between(x, g, z, where=g < z, color="#7fb685", alpha=.75, linewidth=0, interpolate=True, label=tr("Terraplén"))
    seen = set()
    for kind, a, b in d.structures:
        m = (d.s >= a) & (d.s <= b)
        name, color = (tr("Puente o viaducto"), "#2f6fb0") if kind == "puente" else (tr("Túnel"), "#4a4a4a")
        top.plot(x[m], z[m], color=color, linewidth=5, solid_capstyle="butt", zorder=4, label=None if kind in seen else name)
        seen.add(kind)
    top.plot(x, g, color="#8a6d4b", linewidth=1, label=tr("Terreno"))
    top.plot(x, z, color="#c0392b", linewidth=1.6, zorder=5, label=tr("Rasante"))
    pr = d.prof
    long = d.s[-1] / 28
    for a, b, za, zb, gr in zip(pr["s"], pr["s"][1:], pr["pz"], pr["pz"][1:], pr["g"]):
        if b - a > long:
            top.annotate("%+.2f %%" % (gr * 100), ((a + b) / 2000, (za + zb) / 2), xytext=(-24 if gr > .02 else 24 if gr < -.02 else 0, 10), textcoords="offset points", ha="center",
                         fontsize=8, color="#7a2018", zorder=6, bbox=dict(boxstyle="round,pad=.15", fc="white", ec="none", alpha=.8))
    top.set_title(title, loc="left", fontsize=14, fontweight="bold")
    top.set_ylabel(tr("Elevación (m)"))
    top.legend(loc="upper center", bbox_to_anchor=(.5, -.01), ncol=6, frameon=False, fontsize=9)
    low.plot(x, d.mass / 1000, color="#33544f", linewidth=1.4)
    low.fill_between(x, 0, d.mass / 1000, color="#33544f", alpha=.15, linewidth=0)
    low.axhline(0, color="#888888", linewidth=.6)
    low.set_ylabel(tr("Corte − terraplén\nacumulado (miles m³)"), fontsize=9)
    low.set_xlabel(tr("Cadenamiento (km)"))
    for ax in (top, low):
        ax.grid(alpha=.25, linewidth=.5)
        ax.margins(x=.005)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    span = float(np.ptp(np.r_[g, z]))
    top.set_ylim(min(g.min(), z.min()) - span * .06 - 1, max(g.max(), z.max()) + span * .1 + 2)
    fig.savefig(str(path), bbox_inches="tight")


LIMITS = (
    "Es un anteproyecto para comparar rutas y platicar con quien va a proyectar la obra. No sustituye el proyecto ejecutivo ni la firma de un perito.",
    "El terreno mundial tiene celdas de 30 m e incluye árboles y edificios: los volúmenes son una primera idea. Con un MDE más fino mejoran.",
    "No revisa geología, hidrología, drenaje menor, tenencia de la tierra, impacto ambiental, entronques, señalamiento ni costo.",
    "La visibilidad lateral en las curvas se revisa en el proyecto ejecutivo.")


def _report(folder, title, d, stops, notes, sources, picture, cross):
    from ..core import docx, route_design as R
    from .practice_tools import _pdf
    p = d.p
    bad = [c for c in d.checks if c[3] == "no cumple"]
    blocks = [("title", title), ("subtitle", "Memoria del trazo · anteproyecto"), ("h1", "Resultado"),
              ("p", "Longitud: **%.2f km**. Corte: %s m³. Terraplén: %s m³. Puentes y viaductos: %s m. Túneles: %s m." % (
                  d.axis.length / 1000, _n(d.volume_cut), _n(d.volume_fill), _n(d.built("puente")), _n(d.built("tunel")))),
              ("p", "Cumple todos los valores revisados." if not bad else "**No cumple:** " + "; ".join(
                  "%s (%s, límite %s)" % (c[0], c[1], c[2]) for c in bad) + ".")]
    if notes:
        blocks.append(("list", notes))
    blocks += [("h1", "Puntos del trazo"), ("list", [name if _COORD.match(name) else "%s (%.5f, %.5f)" % (name, lat, lon) for lon, lat, name in stops]),
               ("h1", "Valores de proyecto"),
               ("table", ["Concepto", "Valor", "Fuente"], [[a, b, N.SOURCES[c][1]] for a, b, c in N.sheet(p)], [4, 4, 5]),
               ("h1", "Revisión del trazo"),
               ("table", ["Concepto", "Encontrado", "Límite", "Resultado", "Dónde"], [[c[0], c[1], c[2], c[3], c[4] or "—"] for c in d.checks],
                [4, 4, 4, 2, 4]),
               ("break",), ("h1", "Perfil"), ("image", str(picture), 620, 330), ("h1", "Puentes, viaductos y túneles")]
    if d.structures:
        blocks.append(("table", ["Tipo", "Inicio", "Fin", "Longitud (m)", "Altura o profundidad máxima (m)"],
                       [[_kind_name(k), R.km(a), R.km(b), _n(b - a), _n(_depth(d, a, b))] for k, a, b in d.structures], [3, 2, 2, 2, 3]))
    else:
        blocks.append(("p", "El trazo no necesita puentes ni túneles según los criterios usados."))
    if d.culverts:
        blocks += [("h1", "Alcantarillas propuestas"),
                   ("p", "Puntos bajos del terreno donde el terraplén corta el paso del agua: %s." % ", ".join(R.km(s) for s in d.culverts))]
    if cross:
        blocks += [("h1", "Cruces con lo que ya existe (OpenStreetMap)"),
                   ("table", ["Cadenamiento", "Qué cruza", "Nombre", "Recomendación"], [[R.km(c[1]), c[2], c[3] or "—", c[4]] for c in cross], [2, 3, 4, 5])]
    used = list(dict.fromkeys([c for _a, _b, c in N.sheet(p)] + [c[5] for c in d.checks]))
    blocks += [("h1", "Documentos consultados"), ("list", ["%s%s" % (N.SOURCES[k][1], ": " + N.SOURCES[k][2] if N.SOURCES[k][2] else "") for k in used]),
               ("h1", "Datos"), ("list", sources), ("h1", "Límites"), ("list", list(LIMITS))]
    blocks = _translated(blocks, title)
    word = folder / "memoria.docx"
    docx.write_docx(str(word), blocks, title=title, author="Owen")
    out = [str(word)]
    if _pdf(docx.to_html(blocks), str(folder / "memoria.pdf")):
        out.append(str(folder / "memoria.pdf"))
    return out


def _translated(blocks, title):
    """La memoria en el idioma de la interfaz; no se tocan el título ni las rutas de imagen."""
    from ..core import i18n
    code = i18n.lang()
    if code == "es":
        return blocks

    def go(v):
        if isinstance(v, str):
            return v if v == title else i18n.translate_text(v, code)
        return [go(x) for x in v] if isinstance(v, list) else v
    return [b if b[0] in ("image", "break", "title") else (b[0],) + tuple(go(x) for x in b[1:]) for b in blocks]


def _n(v):
    return "{:,.0f}".format(v)


def _kind_name(k):
    return "Puente o viaducto" if k == "puente" else "Túnel"


def _depth(d, a, b):
    import numpy as np
    m = (d.s >= a) & (d.s <= b)
    return float(np.max(np.abs(d.ground[m] - d.z[m]))) if m.any() else 0.0


# ------------------------------------------------------------------ estilo
def _style(layer, name, rail):
    from qgis.core import (QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsPalLayerSettings, QgsProperty,
                           QgsRendererCategory, QgsSingleSymbolRenderer, QgsTextBufferSettings, QgsTextFormat, QgsVectorLayerSimpleLabeling)
    from qgis.PyQt.QtGui import QColor, QFont

    def line(color, width, **more):
        return QgsLineSymbol.createSimple(dict({"color": color, "width": str(width), "capstyle": "flat"}, **more))

    def split(field, rows):
        layer.setRenderer(QgsCategorizedSymbolRenderer(field, [QgsRendererCategory(v, s, tr(t)) for v, s, t in rows]))
    if name == "eje":
        symbol = line("#1d1d1b", 1.1) if rail else line("#a61c1c", 1.2)
        inner = line("#ffffff", .5, line_style="dash", capstyle="flat") if rail else line("#ffd166", .3)
        symbol.appendSymbolLayer(inner.symbolLayer(0).clone())
        layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    elif name == "derecho_via":
        layer.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "255,209,102,40", "outline_color": "#b8860b",
                                                                              "outline_width": "0.25", "outline_style": "dash"})))
    elif name == "ceros":
        split("tipo", [(k, QgsFillSymbol.createSimple({"color": c, "outline_style": "no"}), t) for k, c, t in (
            ("corte", "217,143,92,150", "Corte"), ("terraplén", "127,182,133,150", "Terraplén"))])
    elif name == "estructuras":
        split("tipo", [("puente", line("#2f6fb0", 2.2), "Puente o viaducto"), ("tunel", line("#4a4a4a", 2.2, line_style="dash"), "Túnel")])
    elif name == "elementos":
        split("tipo", [("tangente", line("#7a7a7a", .5), "Tangente"), ("espiral", line("#e08e0b", .7), "Espiral"), ("arco", line("#8e44ad", .7), "Curva circular")])
    elif name == "cruces":
        rows = [("corriente de agua", "#1f78d1", "Corriente de agua"), ("carretera o camino", "#c0392b", "Carretera o camino"),
                ("vía férrea", "#222222", "Vía férrea"), ("alcantarilla propuesta", "#17a2b8", "Alcantarilla propuesta")]
        split("tipo", [(k, QgsMarkerSymbol.createSimple({"name": "diamond", "size": "2.6", "color": c, "outline_color": "#ffffff",
                                                         "outline_width": "0.2"}), t) for k, c, t in rows])
    else:
        # una marca por kilómetro; de lejos no se amontonan las de cada 100 m
        mark = QgsMarkerSymbol.createSimple({"name": "line", "size": "2.6", "color": "#1d1d1b", "outline_color": "#1d1d1b", "outline_width": "0.25"})
        mark.setDataDefinedSize(QgsProperty.fromExpression("CASE WHEN \"distancia_m\" % 1000 = 0 THEN 2.8 WHEN @map_scale < 30000 THEN 1.8 ELSE 0 END"))
        mark.setDataDefinedAngle(QgsProperty.fromField("giro"))
        layer.setRenderer(QgsSingleSymbolRenderer(mark))
        conf = QgsPalLayerSettings()
        conf.fieldName, conf.isExpression = "CASE WHEN \"distancia_m\" % 1000 = 0 OR @map_scale < 25000 THEN \"cadenamiento\" END", True
        fmt = QgsTextFormat()
        fmt.setFont(QFont("Arial"))
        fmt.setSize(7.5)
        fmt.setColor(QColor("#1d1d1b"))
        halo = QgsTextBufferSettings()
        halo.setEnabled(True)
        halo.setSize(.8)
        halo.setColor(QColor("#ffffff"))
        fmt.setBuffer(halo)
        conf.setFormat(fmt)
        layer.setLabeling(QgsVectorLayerSimpleLabeling(conf))
        layer.setLabelsEnabled(True)


ALIAS = {"longitud_m": "Longitud (m)", "radio_m": "Radio (m)", "grado": "Grado de curvatura", "espiral_m": "Espiral (m)", "tipo": "Tipo",
         "sobreelevacion": "Sobreelevación", "velocidad": "Velocidad (km/h)", "distancia_m": "Distancia (m)", "terreno_m": "Terreno (m)",
         "rasante_m": "Rasante (m)", "recomendacion": "Recomendación", "altura_m": "Altura o profundidad (m)", "giro": "Giro de la marca"}


# ------------------------------------------------------------------ herramientas
def _params(kind, type, speed, lanes, tracks, max_grade, terrain):
    try:
        if kind == "ferrocarril":
            use = normalize(str(type or "mixta"))
            use = "pasajeros" if use.startswith("pas") else "carga" if use.startswith("carg") else "mixta" if use.startswith("mix") else use
            return N.rail(use, terrain, speed, int(tracks or 1), max_grade)
        return N.road(str(type or "C"), terrain, speed, int(lanes or 2), max_grade)
    except N.NormError as exc:
        raise ToolError(str(exc)) from exc


def _summary(title, d, notes, cross, folder):
    p, bad = d.p, [c for c in d.checks if c[3] == "no cumple"]
    warn = [c for c in d.checks if c[3] == "aviso"]
    out = [tr("%s: %.1f km.") % (title, d.axis.length / 1000)]
    if p["mode"] == "carretera":
        out.append(tr("Carretera tipo %s a %d km/h, terreno %s. Pendiente máxima permitida %g %%, radio mínimo %.0f m.") % (
            p["type"], p["speed"], tr(N.terrain_label(p["terrain"])), p["gmax"] * 100, p["rmin"]))
    else:
        out.append(tr("Vía férrea %s a %d km/h, clase %d. Pendiente máxima compensada %g %%, radio mínimo %.0f m.") % (
            tr(p["name"]), p["speed"], p["klass"], p["gmax"] * 100, p["rmin"]))
    out.append(tr("Corte %s m³ y terraplén %s m³. Puentes y viaductos: %.1f km. Túneles: %.1f km.") % (
        _n(d.volume_cut), _n(d.volume_fill), d.built("puente") / 1000, d.built("tunel") / 1000))
    if bad:
        out.append(tr("No cumple:"))
        out += ["- %s: %s (%s %s). %s" % (tr(c[0]), c[1], tr("límite"), c[2], c[4]) for c in bad]
    else:
        out.append(tr("Cumple los %d valores de norma o referencia que revisé.") % sum(c[3] == "cumple" for c in d.checks))
    if warn:
        out.append(tr("Para revisar:"))
        out += ["- %s: %s. %s" % (tr(c[0]), c[1], c[4]) for c in warn]
    if any(c[0] == "Altura de viaductos" for c in d.checks) and float((d.z - d.ground).max()) > 100:
        out.append(tr("Con viaductos de más de 100 m esta ruta no es realista. Prueba otro punto intermedio o menos velocidad."))
    if cross:
        out.append(tr("Cruza %d caminos, vías o corrientes que ya existen.") % len(cross))
    out += notes
    out.append(tr("Es un anteproyecto: sirve para comparar rutas, no para construir."))
    out.append(tr("Guardé el plano, el perfil, las tablas y la memoria en %s") % folder)
    return "\n".join(out)


def register(qtools):
    shared = [Param("type", "string", "carretera: ET, ET4, A, A4, B, C o D; vía férrea: carga, mixta o pasajeros", required=False),
              Param("speed", "number", "velocidad de proyecto en km/h", required=False),
              Param("lanes", "integer", "carriles de la carretera: 2 o 4", required=False),
              Param("tracks", "integer", "número de vías: 1 o 2", required=False),
              Param("max_grade", "number", "pendiente máxima en %, si se pide una menor que la de norma", required=False),
              Param("terrain", "string", "tipo de terreno", required=False, enum=["plano", "lomerio", "montanoso"])]
    names = {"tipo": "type", "velocidad": "speed", "carriles": "lanes", "vias": "tracks", "pendiente": "max_grade", "terreno": "terrain",
             "origen": "start", "destino": "end", "desde": "start", "hasta": "end", "evitar": "avoid", "mde": "dem", "origin": "start",
             "destination": "end", "from": "start", "to": "end", "road_type": "type", "use": "type", "stops": "via"}

    @qtools.registry.tool(
        "route_standards", "Muestra los valores de norma para trazar una carretera o vía férrea (radio, pendiente, espirales, sobreelevación, "
                           "corona, derecho de vía) y el documento de donde sale cada uno. No dibuja nada.",
        [Param("kind", "string", "qué se traza", enum=["carretera", "ferrocarril"])] + shared, risk=RISK_READ, aliases=names)
    def route_standards(kind, type=None, speed=None, lanes=None, tracks=None, max_grade=None, terrain=None):
        p = _params(kind, type, speed, lanes, tracks, max_grade, terrain or "lomerio")
        head = tr("Carretera tipo %s en terreno %s") % (p["type"], tr(N.terrain_label(p["terrain"]))) if kind == "carretera" else \
            tr("Vía férrea %s") % tr(p["name"])
        rows, used = [], {}
        for name, value, key in N.sheet(p):
            used.setdefault(key, len(used) + 1)
            rows.append("- %s: %s [%d]" % (tr(name), value, used[key]))
        label = {"norma": tr("norma o reglamento de México"), "referencia": tr("referencia: en México no encontré un límite oficial"),
                 "criterio": tr("criterio de Owen, se puede cambiar")}
        lines = ["[%d] %s (%s)%s" % (i, N.SOURCES[k][1], label[N.SOURCES[k][0]], " " + N.SOURCES[k][2] if N.SOURCES[k][2] else "")
                 for k, i in used.items()]
        return {"message": "\n".join([head + ":"] + rows + p["notes"] + ["", tr("De dónde sale cada valor:")] + lines), "values": len(rows)}

    @qtools.registry.tool(
        "design_route",
        "TRAZA una carretera o vía férrea NUEVA entre dos lugares con lo que piden las normas: busca la mejor ruta en el terreno y calcula curvas "
        "con espiral, sobreelevación, rasante, cortes y terraplenes, puentes, túneles, derecho de vía y cruces; revisa todo contra la "
        "norma y entrega capas, perfil, tablas, DXF y memoria. Con line=capa usa el trazo que dibujó la persona.",
        [Param("kind", "string", "qué se traza", enum=["carretera", "ferrocarril"]),
         Param("start", "string", "origen: lugar, «lat, lon» o capa de un punto", required=False),
         Param("end", "string", "destino: lugar, «lat, lon» o capa de un punto", required=False),
         Param("via", "array", "lugares por donde debe pasar, en orden", required=False),
         Param("line", "string", "capa de línea (trazo propio) o de puntos en orden, en vez de origen y destino", required=False)] + shared[:5] +
        [Param("avoid", "string", "capa de polígonos que no debe tocar", required=False),
         Param("dem", "string", "MDE del proyecto; si no, baja Copernicus de 30 m", required=False),
         Param("title", "string", "nombre del trazo", required=False), shared[5]],
        risk=RISK_EDIT, aliases=names)
    def design_route(kind, start=None, end=None, via=None, line=None, type=None, speed=None, lanes=None, tracks=None, max_grade=None,
                     avoid=None, dem=None, title=None, terrain=None):
        import numpy as np
        from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsPoint, QgsPointXY, QgsRasterLayer,
                               QgsVectorLayer)
        from ..core import route_design as R
        from ..core import site_study as S
        from . import background, rkit
        from .site_study_tools import _alias, _kind, _open, _osm
        from .source_tools import _in_thread, ask_download_dir
        asked = {k: v for k, v in dict(kind=kind, start=start, end=end, via=via, line=line, type=type, speed=speed, lanes=lanes, tracks=tracks,
                                       max_grade=max_grade, avoid=avoid, dem=dem, terrain=terrain).items() if v is not None}
        project, notes, sources = qtools.project, [], []
        _params(kind, type, speed, lanes, tracks, max_grade, terrain or "lomerio")       # lo imposible se dice antes de bajar nada
        block = raster = None
        if avoid:
            block = qtools.resolve_layer(avoid, vector=True)
            if _kind(block) != 2:
                raise ToolError("Para evitar una zona necesito una capa de polígonos; «%s» no lo es." % block.name())
        if dem:
            raster = qtools.resolve_layer(dem)
            if not isinstance(raster, QgsRasterLayer) or not raster.crs().isValid() or not os.path.exists(rkit.source_path(raster)):
                raise ToolError("«%s» no sirve como MDE: hace falta un ráster guardado en el equipo y con sistema de coordenadas." % raster.name())
        drawn = False
        if line:
            layer, pts = _points_of(qtools, line)
            if len(pts) < 2:
                raise ToolError("La capa «%s» no tiene al menos dos puntos." % layer.name())
            drawn = isinstance(layer, QgsVectorLayer) and _kind(layer) == 1
            if drawn and len(list(layer.getSelectedFeatures() if layer.selectedFeatureCount() else layer.getFeatures())) != 1:
                raise ToolError("Selecciona una sola línea de «%s» para usarla como trazo." % layer.name())
            if not drawn and len(pts) > 12:
                raise ToolError("«%s» tiene %d puntos. Usa hasta 12, en el orden en que debe pasar el trazo." % (layer.name(), len(pts)))
            stops = [(x, y, "%s %d" % (layer.name(), i)) for i, (x, y) in enumerate(pts, 1)]
            where = layer.name()
        else:
            if not start or not end:
                raise ToolError("¿De dónde a dónde? Por ejemplo «de Ciudad Victoria a Jaumave, Tamaulipas».")
            stops = [_stop(qtools, start, notes=notes)]
            for text in list(via or []) + [end]:
                stops.append(_stop(qtools, text, stops[-1], notes))
            ends = [("%.3f, %.3f" % (q[1], q[0]) if _COORD.match(q[2]) else str(t).split(",")[0].strip()) for t, q in ((start, stops[0]), (end, stops[-1]))]
            where = " - ".join(ends)
        total = sum(_far(a, b) for a, b in zip(stops, stops[1:]))
        if not .5 <= total <= MAX_KM:
            raise ToolError("Entre los puntos hay %.1f km en línea recta. Trazo de 0.5 a %d km; divide los proyectos más largos en tramos." % (
                total, MAX_KM))
        if not line:
            notes.append(tr("Lugares usados: %s.") % "; ".join(q[2] for q in stops))
        root = ask_download_dir()
        if not root:
            raise ToolError("No tracé nada: falta elegir la carpeta de descargas.")
        lon, lat = sum(q[0] for q in stops) / len(stops), sum(q[1] for q in stops) / len(stops)
        epsg = _epsg(lon, lat)
        crs, wgs = QgsCoordinateReferenceSystem("EPSG:%d" % epsg), QgsCoordinateReferenceSystem("EPSG:4326")
        to_utm, to_wgs = QgsCoordinateTransform(wgs, crs, project), QgsCoordinateTransform(crs, wgs, project)
        xy = [(p.x(), p.y()) for p in (to_utm.transform(QgsPointXY(a, b)) for a, b, _n2 in stops)]
        margin = 1500 if drawn else max(3000.0, total * 1000 * .28)
        xs, ys = [q[0] for q in xy], [q[1] for q in xy]
        cell = 30.0
        if raster is not None:
            own = QgsCoordinateTransform(raster.crs(), crs, project).transformBoundingBox(raster.extent())
            cell = min(30.0, max(10.0, 5 * round(own.width() / max(1, raster.width()) / 5)))
        size = lambda c: (max(xs) - min(xs) + 2 * margin) * (max(ys) - min(ys) + 2 * margin) / c ** 2  # noqa: E731
        while size(cell) > 9e6:
            cell += 5
        box = [math.floor((min(xs) - margin) / cell) * cell, math.floor((min(ys) - margin) / cell) * cell,
               math.ceil((max(xs) + margin) / cell) * cell, math.ceil((max(ys) + margin) / cell) * cell]
        base = Path(os.path.normpath(root)) / FOLDER
        cache = base / "datos"
        cache.mkdir(parents=True, exist_ok=True)
        path = rkit.source_path(raster) if raster is not None else None
        state = {}

        def data(progress, _stop_asked):
            ds, cover = _terrain(cache, box, epsg, cell, path, notes, progress)
            z = ds.ReadAsArray().astype("float64")
            nod = ds.GetRasterBand(1).GetNoDataValue()
            z[(z == nod) | (z < -500) | (z > 9000)] = np.nan
            state["ds"], state["z"], state["cover"] = ds, z, cover
        background.run_function(data, tr("Preparo el terreno…"))
        sources.append("Terreno: %s, celdas de %g m." % ("capa «%s»" % raster.name() if raster is not None else
                                                         "Copernicus DEM GLO-30 (Agencia Espacial Europea)", cell))
        if state["cover"] is not None:
            sources.append("Agua y zonas construidas: ESA WorldCover 2021.")
        if not np.isfinite(state["z"]).any():
            raise ToolError("El MDE no tiene datos en la zona del trazo.")
        blocked = rkit.geom_mask(state["ds"], block, all_touched=True) > 0 if block is not None else None
        if block is not None:
            sources.append("Zonas que se evitan: capa «%s»." % block.name())
        ground = R.Ground(box[0], box[3], cell, state["z"], state["cover"], blocked)
        terrain_ = terrain or R.classify_terrain(ground)
        p = _params(kind, type, speed, lanes, tracks, max_grade, terrain_)
        notes += p["notes"]

        def work(progress, stop_asked):
            def tick(f, text=""):
                if stop_asked():
                    raise background.Cancelled()
                progress(100 * f, tr(text) if text else "")
            return R.route(ground, p, xy, line=drawn, tick=tick)
        try:
            d = background.run_function(work, tr("Busco la ruta…"))
        except R.RouteError as exc:
            raise ToolError(str(exc)) from exc
        name = title or ("%s %s" % (tr("Carretera") if kind == "carretera" else tr("Vía férrea"), where)).strip()
        slug = re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_")[:60] or "trazo"
        folder, k = base / slug, 2
        while folder.exists():
            folder, k = base / ("%s_%d" % (slug, k)), k + 1
        folder.mkdir(parents=True)

        # --- cruces con OpenStreetMap: si no responde, el trazo sigue y se dice
        axis_pts, axis_s = _span(d, 0, d.axis.length, 10.0)
        axis = QgsGeometry.fromPolylineXY([QgsPointXY(*q) for q in axis_pts])
        thin = [to_wgs.transform(QgsPointXY(*q)) for q in axis_pts[::max(1, len(axis_pts) // 250)] + [axis_pts[-1]]]
        log, cross = [], []
        got = _osm(cache, "cruces", _cross_query([(q.x(), q.y()) for q in thin]), _parse_cross, log, tries=2)
        if got is None:
            notes.append(tr("OpenStreetMap no respondió: faltan los cruces con caminos, vías y ríos. Escribe «repite el trazo» más tarde."))
        else:
            sources.append("Caminos, vías y corrientes: © colaboradores de OpenStreetMap, licencia ODbL.")
        for pts, what, label, detail in got or []:
            g = QgsGeometry.fromPolylineXY([to_utm.transform(QgsPointXY(*q)) for q in pts])
            hit = g.intersection(axis)
            for v in [] if hit.isEmpty() else hit.vertices():
                at = axis.lineLocatePoint(QgsGeometry.fromPointXY(QgsPointXY(v)))
                if not any(c[2] == what and abs(c[1] - at) < 40 for c in cross):     # dos cuerpos del mismo camino son un cruce
                    cross.append((QgsGeometry.fromPointXY(QgsPointXY(v)), at, what, label, _advice(what, detail, p, at, d.structures)))
        cross.sort(key=lambda c: c[1])

        # --- capas
        gpkg, rail = folder / "trazo.gpkg", kind == "ferrocarril"
        zz = np.interp(axis_s, d.s, d.z)
        solid = QgsGeometry.fromPolyline([QgsPoint(x, y, float(z)) for (x, y), z in zip(axis_pts, zz)])
        _layer_file(gpkg, "eje", "LineStringZ", crs, [("nombre", "string"), ("tipo", "string"), ("velocidad", "int"), ("longitud_m", "double")],
                    [(solid, [name, p["type"], p["speed"], round(d.axis.length, 2)])], True)
        rows = []
        for e in d.axis.elements:
            if e["length"] < .01:
                continue
            q, _s = _span(d, e["s0"], e["s0"] + e["length"] - 1e-6)
            c = d.axis.curves[e["pi"] - 1] if e["pi"] else None
            rows.append((QgsGeometry.fromPolylineXY([QgsPointXY(*v) for v in q]),
                         [e["kind"], e["pi"], R.km(e["s0"]), R.km(e["s0"] + e["length"]), round(e["length"], 2), round(e["r"], 2) if e["r"] else None,
                          round(N.degree(e["r"]), 3) if e["r"] else None,
                          None if c is None else "%.0f mm" % N.cant(p, c["r"]) if rail else "%.1f %%" % (100 * N.cant(p, c["r"]))]))
        _layer_file(gpkg, "elementos", "LineString", crs, [("tipo", "string"), ("curva", "int"), ("inicio", "string"), ("fin", "string"),
                                                           ("longitud_m", "double"), ("radio_m", "double"), ("grado", "double"),
                                                           ("sobreelevacion", "string")], rows)
        sign = np.arange(0, d.axis.length + .001, 100.0)
        px, py, pt, _pk = d.axis.at(sign)
        level, soil = np.interp(sign, d.s, d.z), np.interp(sign, d.s, d.ground)
        _layer_file(gpkg, "cadenamientos", "Point", crs, [("cadenamiento", "string"), ("distancia_m", "int"), ("terreno_m", "double"),
                                                         ("rasante_m", "double"), ("giro", "double")],
                    [(QgsGeometry.fromPointXY(QgsPointXY(a, b)), [R.km(s), int(s), round(t, 2), round(z, 2), round(-math.degrees(w) % 360, 2)])
                     for s, a, b, t, z, w in zip(sign.tolist(), px.tolist(), py.tolist(), soil.tolist(), level.tolist(), pt.tolist())])
        ceros = _ceros(d)
        _layer_file(gpkg, "ceros", "MultiPolygon", crs, [("tipo", "string"), ("inicio", "string"), ("fin", "string")],
                    [(g, [t, R.km(a), R.km(b)]) for g, t, a, b in ceros])
        strip = QgsGeometry(axis).buffer(p["row"], 8, _enum("EndCapStyle", "CapFlat", "Flat"), _enum("JoinStyle", "JoinStyleRound", "Round"), 2)
        strip.convertToMultiType()
        _layer_file(gpkg, "derecho_via", "MultiPolygon", crs, [("ancho_por_lado_m", "double"), ("superficie_ha", "double")],
                    [(strip, [p["row"], round(strip.area() / 1e4, 2)])])
        made = [("derecho_via", tr("Derecho de vía")), ("ceros", tr("Cortes y terraplenes")), ("elementos", tr("Tangentes, espirales y curvas")),
                ("eje", name)]
        if d.structures:
            _layer_file(gpkg, "estructuras", "LineString", crs, [("tipo", "string"), ("inicio", "string"), ("fin", "string"), ("longitud_m", "double"),
                                                                ("altura_m", "double")],
                        [(QgsGeometry.fromPolylineXY([QgsPointXY(*v) for v in _span(d, a, b)[0]]),
                          [t, R.km(a), R.km(b), round(b - a, 1), round(_depth(d, a, b), 1)]) for t, a, b in d.structures])
            made.append(("estructuras", tr("Puentes y túneles")))
        spots = [(g, [what, R.km(at), label, advice]) for g, at, what, label, advice in cross]
        cx, cy, _ct, _ck = d.axis.at(d.culverts) if d.culverts else ([], [], [], [])
        spots += [(QgsGeometry.fromPointXY(QgsPointXY(float(a), float(b))), ["alcantarilla propuesta", R.km(s), "", "Punto bajo del terreno"])
                  for s, a, b in zip(d.culverts, cx, cy)]
        if spots:
            _layer_file(gpkg, "cruces", "Point", crs, [("tipo", "string"), ("cadenamiento", "string"), ("nombre", "string"),
                                                      ("recomendacion", "string")], spots)
            made.append(("cruces", tr("Cruces y alcantarillas")))
        made.append(("cadenamientos", tr("Cadenamiento")))

        # --- archivos
        files = _tables(folder, d)
        _dxf(folder / "trazo.dxf", epsg, [(a, b, float(z)) for (a, b), z in zip(axis_pts, zz)],
             [("DERECHO_DE_VIA", strip)] + [("CORTE" if t == "corte" else "TERRAPLEN", g) for g, t, _a, _b in ceros],
             [(a, b, R.km(s), math.degrees(t) + 90) for s, a, b, t in zip(sign.tolist(), px.tolist(), py.tolist(), pt.tolist())])
        picture = folder / "perfil.png"
        _picture(d, "%s · %s" % (name, tr("perfil")), picture)
        files += [str(folder / "trazo.dxf"), str(picture)] + _report(folder, name, d, stops if not drawn else [stops[0], stops[-1]], notes, sources,
                                                                    picture, cross)
        ids, group = [], project.layerTreeRoot().insertGroup(0, name)
        for key, text in made:
            lyr = _open(gpkg, key, text)
            _style(lyr, key, rail)
            _alias(lyr, ALIAS)
            project.addMapLayer(lyr, False)
            node = group.insertLayer(0, lyr)
            if key == "elementos":
                node.setItemVisibilityChecked(False)
            qtools.mark_result(lyr)
            ids.append(lyr.id())
        if qtools.iface is not None:
            shown = project.mapLayer(ids[0])
            qtools._canvas_extent_for(shown, shown.extent())

        def undo(ids=tuple(ids), label=name):
            project.removeMapLayers([i for i in ids if project.mapLayer(i)])
            node = project.layerTreeRoot().findGroup(label)
            if node is not None and not node.findLayers():
                project.layerTreeRoot().removeChildNode(node)
        qtools._push_undo("trazo", undo)
        S.LAST.clear()                  # «ahora evita la capa X» habla de lo último que se hizo
        LAST.clear()
        LAST.update(asked)
        return {"message": _summary(name, d, notes, cross, folder), "layers": [t for _k, t in made], "layer_id": ids[made.index(("eje", name))],
                "folder": str(folder), "files": files, "path": str(picture), "length_m": round(d.axis.length, 1),
                "ok": not any(c[3] == "no cumple" for c in d.checks)}


def _enum(group, old, new):
    """Tapa y unión del buffer: Qgis.EndCapStyle desde QGIS 3.30, QgsGeometry antes."""
    from qgis.core import Qgis, QgsGeometry
    if hasattr(Qgis, group):
        return getattr(getattr(Qgis, group), new)
    return getattr(getattr(QgsGeometry, group, QgsGeometry), old, getattr(QgsGeometry, old, None))
