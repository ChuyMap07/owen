"""Parámetros geomorfológicos de una o varias cuencas en un libro de Excel con el proceso y sus gráficas (core/basin_excel.py)."""

import math
import os
import re
import tempfile

from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsPointXY, QgsProject, QgsRasterLayer, QgsVectorLayer, QgsWkbTypes)

from ..core import basin_excel as X
from ..core import basin_net as N
from ..core.text import normalize
from .registry import RISK_READ, Param, ToolError

MAX_BASINS, MAX_CELLS = 12, 16_000_000
_NAMES = re.compile(r"^(?:nom|name|cuenca|subcuenca|nomb|label|etiqueta)")


def perimeter(geom):
    """(perímetro, ¿se suavizó?). Un contorno sacado de un ráster va en escalones y mide hasta 27 % de más: se mide sin los escalones."""
    rings = [r for part in (geom.asMultiPolygon() if geom.isMultipart() else [geom.asPolygon()]) for r in part]
    steps = [N.stair_step([(p.x(), p.y()) for p in r]) for r in rings if len(r) > 12]
    if steps and all(steps):
        plain = geom.simplify(max(steps) * 1.05)
        if not plain.isEmpty():
            return plain.length(), True
    return geom.length(), False


def _folder():
    folder = QgsProject.instance().readEntry("owen", "output_folder", "")[0]
    if not folder or not os.path.isdir(folder):
        from .source_tools import ask_download_dir
        root = ask_download_dir()
        if not root:
            raise ToolError("Selecciona primero la carpeta de descargas.")
        folder = os.path.join(root, "Geomorfologia")
    os.makedirs(folder, exist_ok=True)
    return folder


def _metric(geom, crs):
    """La geometría en metros: el mismo SRC si es proyectado; si está en grados o en Mercator web, la zona UTM que le toca."""
    if not crs.isValid():
        raise ToolError("La capa de la cuenca no tiene sistema de referencia. Asígnalo antes de medirla.")
    if not crs.isGeographic() and crs.authid() not in ("EPSG:3857", "EPSG:900913") and _in_metres(crs):
        return QgsGeometry(geom), crs
    from ..core.norma import utm_zone
    here = QgsGeometry(geom)
    here.transform(QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance()))
    c = here.boundingBox().center()
    utm = QgsCoordinateReferenceSystem("EPSG:%d" % utm_zone(c.x(), c.y())[2])
    out = QgsGeometry(geom)
    out.transform(QgsCoordinateTransform(crs, utm, QgsProject.instance()))
    return out, utm


def _in_metres(crs):
    from qgis.core import QgsUnitTypes
    return QgsUnitTypes.toString(crs.mapUnits()) == QgsUnitTypes.toString(QgsCoordinateReferenceSystem("EPSG:32614").mapUnits())


def basins_from(qtools, refs, field=None):
    """[(nombre, geometría, SRC)] de las capas dadas. Con varios polígonos, cada uno es una cuenca (o sólo los seleccionados)."""
    out = []
    for ref in refs:
        lyr = qtools.resolve_layer(str(ref), vector=True)
        if QgsWkbTypes.geometryType(lyr.wkbType()) != QgsWkbTypes.geometryType(QgsWkbTypes.Polygon):
            raise ToolError("«%s» no es de polígonos; necesito el contorno de la cuenca." % lyr.name())
        names = lyr.fields().names()
        if field and field not in names:
            raise ToolError("La capa «%s» no tiene el campo «%s». Campos: %s." % (lyr.name(), field, ", ".join(names)))
        col = field or next((n for n in names if _NAMES.match(normalize(n)) and lyr.fields().field(n).typeName().lower() in ("string", "text", "varchar")), None)
        feats = [f for f in (list(lyr.getSelectedFeatures()) or lyr.getFeatures()) if f.hasGeometry()]
        if len(feats) > MAX_BASINS:
            raise ToolError("«%s» tiene %d polígonos. Selecciona hasta %d cuencas y vuelve a pedirlo." % (lyr.name(), len(feats), MAX_BASINS))
        for i, f in enumerate(feats, 1):
            label = str(f[col]).strip() if col and f[col] is not None and str(f[col]).strip() not in ("", "NULL") else ""
            out.append((label or (lyr.name() if len(feats) == 1 else "%s %d" % (lyr.name(), i)), f.geometry().makeValid(), lyr.crs()))
    if not out:
        raise ToolError("La capa de la cuenca no tiene polígonos.")
    if len(out) > MAX_BASINS:
        raise ToolError("Son %d cuencas; hazlas de %d en %d." % (len(out), MAX_BASINS, MAX_BASINS))
    return out


def read_dem(source, wkt, dem_wkt, geom_wkt, box, cell):
    """(alturas con NaN fuera de la cuenca, alturas de todo el rectángulo, geotransformación). Sólo GDAL y numpy."""
    import numpy as np
    from osgeo import gdal, ogr, osr
    pad = 3 * cell
    x0, x1 = box[0] - pad, box[2] + pad
    y0, y1 = box[1] - pad, box[3] + pad
    nx, ny = int(math.ceil((x1 - x0) / cell)), int(math.ceil((y1 - y0) / cell))
    out = gdal.Warp("", source, format="MEM", srcSRS=dem_wkt, dstSRS=wkt, outputBounds=(x0, y1 - ny * cell, x0 + nx * cell, y1), width=nx, height=ny,
                    resampleAlg="near" if dem_wkt == wkt else "bilinear", dstNodata=-99999, outputType=gdal.GDT_Float32)
    if out is None:
        raise ToolError("No pude leer el MDE en la zona de la cuenca.")
    z = out.GetRasterBand(1).ReadAsArray().astype("float32")
    z[(z <= -9000) | ~np.isfinite(z)] = np.nan
    gt = out.GetGeoTransform()
    srs = osr.SpatialReference()
    srs.ImportFromWkt(wkt)
    vec = (ogr.GetDriverByName("Memory") if int(gdal.VersionInfo()) < 3110000 else ogr.GetDriverByName("MEM")).CreateDataSource("b")
    layer = vec.CreateLayer("b", srs, ogr.wkbUnknown)
    feat = ogr.Feature(layer.GetLayerDefn())
    feat.SetGeometry(ogr.CreateGeometryFromWkt(geom_wkt))
    layer.CreateFeature(feat)
    mask = gdal.GetDriverByName("MEM").Create("", nx, ny, 1, gdal.GDT_Byte)
    mask.SetGeoTransform(gt)
    mask.SetProjection(wkt)
    gdal.RasterizeLayer(mask, [1], layer, burn_values=[1])
    inside = np.where(mask.GetRasterBand(1).ReadAsArray() == 1, z, np.nan)
    return inside, z, gt


def frequency(inside, step):
    """(mínimo, máximo, píxeles por franja de la más alta a la más baja)."""
    import numpy as np
    v = inside[np.isfinite(inside)].astype("float64")
    lo, hi = float(v.min()), float(v.max())
    top, bottom, n = X.limits(lo, hi, step)
    k = np.clip(((v - bottom) // step).astype(int), 0, n - 1)
    return lo, hi, np.bincount(k, minlength=n)[::-1].tolist()


def _sampler(z, gt):
    import numpy as np

    def height(x, y):
        c, r = int((x - gt[0]) / gt[1]), int((y - gt[3]) / gt[5])
        if 0 <= r < z.shape[0] and 0 <= c < z.shape[1] and np.isfinite(z[r, c]):
            return float(z[r, c])
        return None
    return height


def draw(path, inside, gt, rings, lines, main, width=1100, height=700):
    """Mapa de la cuenca: relieve sombreado, corrientes, cauce principal, contorno, escala y norte."""
    import numpy as np
    from qgis.PyQt.QtCore import QPointF, QRectF, Qt
    from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter, QPen, QPolygonF
    ny, nx = inside.shape
    s = min((width - 40.0) / nx, (height - 90.0) / ny)
    every = max(1, int(1 / s))                       # no hace falta más detalle que el de la imagen
    z = inside[::every, ::every].astype("float64")
    ok = np.isfinite(z)
    lo, hi = float(np.nanmin(z)), float(np.nanmax(z))
    t = np.where(ok, (z - lo) / max(hi - lo, 1e-9), 0)
    stops = np.linspace(0, 1, len(X.RAMP))
    rgb = [np.interp(t, stops, [int(c[i:i + 2], 16) for c in reversed(X.RAMP)]) for i in (0, 2, 4)]
    fill = np.where(ok, z, lo)
    dy, dx = np.gradient(fill, gt[1] * every)
    light = dx + dy + .7071                         # luz del noroeste, relieve al doble
    shade = np.clip(light / np.sqrt(1 + 4 * (dx ** 2 + dy ** 2)) / .7071, .45, 1.15)
    rgba = np.zeros(z.shape + (4,), "uint8")
    for i in range(3):
        rgba[..., i] = np.clip(rgb[i] * shade, 0, 255)
    rgba[..., 3] = ok * 255
    raw = rgba.tobytes()
    relief = QImage(raw, z.shape[1], z.shape[0], 4 * z.shape[1], QImage.Format.Format_RGBA8888).copy()
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(QColor("white"))
    ox, oy = (width - nx * s) / 2.0, (height - 60 - ny * s) / 2.0
    to = lambda x, y: QPointF(ox + (x - gt[0]) / gt[1] * s, oy + (y - gt[3]) / gt[5] * s)  # noqa: E731
    p = QPainter(img)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    p.drawImage(QRectF(ox, oy, z.shape[1] * every * s, z.shape[0] * every * s), relief)
    for pts, color, w in [(l, "#1D4ED8", 1.3) for l in lines] + ([(main, "#0B2A6F", 3.2)] if main else []) + [(r, "#111827", 2.4) for r in rings]:
        p.setPen(QPen(QColor(color), w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolyline(QPolygonF([to(x, y) for x, y in pts]))
    metres = nx * gt[1] / 3.0
    mag = 10 ** math.floor(math.log10(metres))
    bar = next(m * mag for m in (5, 2, 1) if m * mag <= metres)
    px = bar / gt[1] * s
    p.setPen(QPen(QColor("#111827"), 2))
    p.setFont(QFont("Arial", 14))
    base = height - 24.0
    p.fillRect(QRectF(20, base - 6, px / 2, 7), QColor("#111827"))
    p.drawRect(QRectF(20, base - 6, px, 7))
    p.drawText(QPointF(28 + px, base + 2), "%g km" % (bar / 1000.0) if bar >= 1000 else "%g m" % bar)
    p.setBrush(QColor("#111827"))
    nxp = width - 36.0
    p.drawPolygon(QPolygonF([QPointF(nxp, base - 34), QPointF(nxp - 9, base - 8), QPointF(nxp, base - 14), QPointF(nxp + 9, base - 8)]))
    p.drawText(QPointF(nxp - 6, base + 10), "N")
    p.end()
    img.save(path)
    return path


def _lines(layer, geom, crs):
    """Las corrientes dentro de la cuenca, como listas de puntos en el SRC de trabajo."""
    from qgis.core import QgsFeatureRequest
    to = QgsCoordinateTransform(layer.crs(), crs, QgsProject.instance())
    back = QgsCoordinateTransform(crs, layer.crs(), QgsProject.instance())
    engine = QgsGeometry.createGeometryEngine(geom.constGet())
    engine.prepareGeometry()
    out = []
    for f in layer.getFeatures(QgsFeatureRequest().setFilterRect(back.transformBoundingBox(geom.boundingBox()))):
        if not f.hasGeometry():
            continue
        g = QgsGeometry(f.geometry())
        g.transform(to)
        shape = g.constGet()
        if not engine.intersects(shape):
            continue
        if not engine.contains(shape):
            g = g.intersection(geom)
        for part in g.asGeometryCollection():
            if QgsWkbTypes.geometryType(part.wkbType()) == QgsWkbTypes.geometryType(QgsWkbTypes.LineString):
                pts = part.asMultiPolyline() if part.isMultipart() else [part.asPolyline()]
                out += [[(p.x(), p.y()) for p in l] for l in pts if len(l) > 1]
    return out


def _measure(name, geom, crs):
    metric, work = _metric(geom, crs)
    if metric.area() <= 0:
        raise ToolError("El polígono de «%s» no tiene área." % name)
    per, smooth = perimeter(metric)
    hull = metric.convexHull().asPolygon()[0]
    far, a, b = N.farthest([(p.x(), p.y()) for p in hull[:-1]])
    box = metric.boundingBox()
    return {"name": name, "geom": metric, "crs": work, "area": metric.area(), "perimetro": per, "smooth": smooth, "longitud": far, "ends": (a, b),
            "box": (box.xMinimum(), box.yMinimum(), box.xMaximum(), box.yMaximum())}


def _cell(dem, m):
    """Tamaño de celda en metros: el del MDE, salvo que la cuenca sea tan grande que no quepa en memoria."""
    ext, x, y = dem.extent(), dem.rasterUnitsPerPixelX(), dem.rasterUnitsPerPixelY()
    if dem.crs() == m["crs"]:
        cell = math.sqrt(abs(x * y))
    else:
        c = m["geom"].centroid().asPoint()
        back = QgsCoordinateTransform(m["crs"], dem.crs(), QgsProject.instance())
        o, e = back.transform(c), back.transform(QgsPointXY(c.x() + 1000, c.y()))
        cell = 1000.0 / max(math.hypot((e.x() - o.x()) / x, (e.y() - o.y()) / y), 1e-9)
        cell = round(cell, 1 if cell < 20 else 0) or cell
    if ext.isEmpty():
        raise ToolError("El MDE «%s» está vacío." % dem.name())
    b = m["box"]
    need = (b[2] - b[0]) * (b[3] - b[1]) / cell ** 2
    return (cell, False) if need <= MAX_CELLS else (float(math.ceil(cell * math.sqrt(need / MAX_CELLS))), True)


def study(qtools, refs, dem, streams=None, interval=None, field=None):
    """Mide las cuencas. Devuelve (lista para basin_excel.write, avisos)."""
    import numpy as np
    from . import background
    d = qtools.resolve_layer(dem)
    if not isinstance(d, QgsRasterLayer):
        raise ToolError("«%s» no es un ráster; necesito el modelo de elevación." % d.name())
    if not d.crs().isValid():
        raise ToolError("El MDE «%s» no tiene sistema de referencia. Asígnalo antes de medir la cuenca." % d.name())
    net = qtools.resolve_layer(streams, vector=True) if streams else None
    if net is not None and QgsWkbTypes.geometryType(net.wkbType()) != QgsWkbTypes.geometryType(QgsWkbTypes.LineString):
        raise ToolError("«%s» no es de líneas; para el drenaje necesito las corrientes." % net.name())
    found = [_measure(*b) for b in basins_from(qtools, refs, field)]
    notes, grids = [], []
    for i, m in enumerate(found):
        cell, coarse = _cell(d, m)
        args = (d.source(), m["crs"].toWkt(), d.crs().toWkt() if d.crs() != m["crs"] else m["crs"].toWkt(), m["geom"].asWkt(), m["box"], cell)
        grid = background.run_function(lambda p, c, a=args: read_dem(*a), "Leo el relieve de «%s» (%d de %d)…" % (m["name"], i + 1, len(found)))
        if not np.isfinite(grid[0]).any():
            raise ToolError("El MDE «%s» no cubre la cuenca «%s»." % (d.name(), m["name"]))
        if coarse:
            notes.append("«%s» es muy grande: leí el relieve con celdas de %g m." % (m["name"], cell))
        grids.append(grid + (cell,))
    relief = max(float(np.nanmax(g[0]) - np.nanmin(g[0])) for g in grids)
    step = float(interval) if interval not in (None, "") else X.pick_step(relief)
    if step <= 0:
        raise ToolError("El intervalo entre franjas debe ser mayor que cero.")
    if relief / step > X.MAX_CLASSES - 2:
        raise ToolError("Con un intervalo de %g m salen más de %d franjas. Usa %g m o más." % (step, X.MAX_CLASSES, X.pick_step(relief, X.MAX_CLASSES - 2)))
    out = []
    for m, (inside, z, gt, cell) in zip(found, grids):
        lo, hi, counts = frequency(inside, step)
        height = _sampler(z, gt)
        near = lambda q: next((v for v in (height(q[0] + dx * cell, q[1] + dy * cell) for dx in (0, -1, 1) for dy in (0, -1, 1)) if v is not None), 0)  # noqa: E731,B023
        a, b = sorted(m["ends"], key=near, reverse=True)
        gy, gx = np.gradient(z, cell)
        slope = np.hypot(gx, gy)[np.isfinite(inside)]
        row = {"name": m["name"], "orientacion": N.axis_text(a, b), "area": m["area"], "perimetro": m["perimetro"], "longitud": m["longitud"], "zmin": lo, "zmax": hi,
               "step": step, "pixel": cell, "counts": counts, "pend_pct": float(100 * np.nanmean(slope)) if np.isfinite(slope).any() else None}
        source = "MDE: «%s», celdas de %g m · Medido en %s (%s)" % (d.name(), cell, m["crs"].authid() or "SRC propio", m["crs"].description())
        lines = _lines(net, m["geom"], m["crs"]) if net is not None else []
        info = N.analyze(lines, height) if lines else None
        if info:
            row.update(corrientes_km=info["total_km"], cauce_km=info["main_km"], orders=info["orders"], profile=N.profile(info["main"], height))
            if row["profile"]:
                row["cauce_zini"], row["cauce_zfin"] = row["profile"][0][1], row["profile"][-1][1]
            source += " · Corrientes: «%s»" % net.name()
            if info["parts"] > 3:
                notes.append("En «%s» la red viene en %d partes sin conectar: el orden de Strahler y el cauce principal pueden quedar cortos." % (m["name"], info["parts"]))
        elif net is not None:
            notes.append("Ninguna corriente de «%s» cae dentro de «%s»." % (net.name(), m["name"]))
        if m["smooth"]:
            notes.append("El contorno de «%s» viene de un ráster: medí el perímetro sin los escalones de las celdas." % m["name"])
        row["source"] = source
        share = 100.0 * sum(counts) * cell ** 2 / m["area"]
        if share < 98:
            notes.append("El MDE sólo cubre %.0f %% de «%s»." % (share, m["name"]))
        poly = m["geom"].asMultiPolygon() if m["geom"].isMultipart() else [m["geom"].asPolygon()]
        fd, png = tempfile.mkstemp(prefix="owen_cuenca_", suffix=".png")
        os.close(fd)
        row["image"] = draw(png, inside, gt, [[(p.x(), p.y()) for p in r] for part in poly for r in part], lines, info["main"] if info else None)
        out.append(row)
    return out, notes


def _brief(row):
    r = X.compute(row)
    text = "- **%s**: %.2f km², Kc %.3f, elongación %.3f, factor de forma %.3f; altitud media %.0f m, mediana %.0f m; integral hipsométrica %.2f" % (
        row["name"], r["area_km2"], r["kc"], r["re"], r["kf"], r["media"], r["mediana"], r["integral"])
    if r.get("dd"):
        text += "; densidad de drenaje %.2f km/km²" % r["dd"]
    return text + "."


def register(qtools):
    reg = qtools.registry

    @reg.tool("basin_geomorphology",
              "PARÁMETROS GEOMORFOLÓGICOS de una o varias cuencas en un libro de EXCEL con fórmulas y gráficas: frecuencia altimétrica, relativa y acumulada, curva "
              "hipsométrica, altitudes media, mediana y frecuente, Gravelius, elongación, factor de forma, rectángulo equivalente, densidad de drenaje, orden de Strahler, "
              "perfil del cauce y comparación entre cuencas. template=true da la plantilla en blanco para llenarla a mano.",
              [Param("basins", "array", "capas de polígono con las cuencas; cada polígono es una cuenca (o los seleccionados)", required=False),
               Param("dem", "string", "MDE", required=False),
               Param("streams", "string", "red de corrientes (líneas), para el drenaje", required=False),
               Param("interval", "number", "intervalo altimétrico en metros; vacío = uno redondo según el desnivel", required=False),
               Param("name_field", "string", "campo con el nombre de cada cuenca", required=False),
               Param("title", "string", "título del libro", required=False),
               Param("template", "boolean", "sólo la plantilla en blanco", required=False, default=False),
               Param("open", "boolean", "abrir el Excel al terminar", required=False, default=True)],
              risk=RISK_READ, aliases={"basin": "basins", "layer": "basins", "layers": "basins", "cuenca": "basins", "cuencas": "basins", "mde": "dem", "rivers": "streams",
                                       "rios": "streams", "red": "streams", "intervalo": "interval", "field": "name_field", "campo": "name_field", "plantilla": "template",
                                       "blank": "template", "titulo": "title", "abrir": "open"})
    def basin_geomorphology(basins=None, dem=None, streams=None, interval=None, name_field=None, title=None, template=False, open=True):
        from . import background
        if not X.available():
            raise ToolError("A este QGIS le falta la biblioteca openpyxl, que escribe los archivos de Excel.")
        if template:
            path = background.free_file(os.path.join(_folder(), "plantilla_geomorfologia_cuencas.xlsx"))
            X.blank(path)
            if open:
                _open(path)
            return {"message": "Guardé la plantilla en blanco para 3 cuencas. Escribe sólo en las celdas amarillas; las fórmulas y las gráficas se llenan solas.\n- Excel: %s" % path,
                    "files": [path], "path": path}
        if not basins or not dem:
            raise ToolError("Necesito la capa de la cuenca (polígono) y el MDE.")
        rows, notes = study(qtools, basins, dem, streams, interval, name_field)
        name = rows[0]["name"] if len(rows) == 1 else "%d_cuencas" % len(rows)
        slug = re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_") or "cuenca"
        path = background.free_file(os.path.join(_folder(), "geomorfologia_%s.xlsx" % slug))
        try:
            X.write(rows, path, title or "Geomorfología de " + (rows[0]["name"] if len(rows) == 1 else "%d cuencas" % len(rows)))
        finally:
            for r in rows:
                try:
                    os.remove(r["image"])
                except OSError:
                    pass
        lines = ["Hice el Excel con los parámetros geomorfológicos de %d cuenca(s), en franjas de %g m:" % (len(rows), rows[0]["step"]), ""]
        lines += [_brief(r) for r in rows]
        if not streams:
            notes.append("Sin una capa de corrientes quedaron vacíos la densidad de drenaje, el orden de Strahler y el perfil del cauce. Pídeme «identifica la red de drenaje del MDE» y repítelo.")
        lines += [""] + ["- %s" % n for n in notes] + ["- El tipo de cuenca y el patrón de drenaje van en blanco: escríbelos en las celdas amarillas.", "- Excel: %s" % path]
        if open:
            _open(path)
        return {"message": "\n".join(lines), "files": [path], "path": path}

    return reg


def _open(path):
    from .climate_tools import _open as show
    show(path)
