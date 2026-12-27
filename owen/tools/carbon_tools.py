"""Carbono forestal de un inventario de campo: Excel con fórmulas, parcelas y estratos en el mapa (core/forest_carbon.py y core/carbon_excel.py)."""

import os
import re

from qgis.core import (QgsClassificationQuantile, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsCoordinateTransformContext, QgsDistanceArea, QgsFeature, QgsField, QgsFields,
                       QgsFillSymbol, QgsGeometry, QgsGraduatedSymbolRenderer, QgsMarkerSymbol, QgsPointXY, QgsProject, QgsSpatialIndex, QgsStyle, QgsUnitTypes, QgsVectorFileWriter,
                       QgsVectorLayer, QgsWkbTypes)

from ..core import carbon_excel as X
from ..core import forest_carbon as F
from ..core.text import normalize
from .object_tools import _DBL, _STR
from .registry import RISK_READ, Param, ToolError

MAX_TREES = 200000


def _folder():
    folder = QgsProject.instance().readEntry("owen", "output_folder", "")[0]
    if not folder or not os.path.isdir(folder):
        from .source_tools import ask_download_dir
        root = ask_download_dir()
        if not root:
            raise ToolError("Selecciona primero la carpeta de descargas.")
        folder = os.path.join(root, "Carbono_forestal")
    os.makedirs(folder, exist_ok=True)
    return folder


def _number(value):
    """Un número de la tabla o None si está vacío. «12,5» vale; un texto que no es número también queda vacío."""
    if value is None or str(value).strip() in ("", "NULL", "None", "nan"):
        return None
    try:
        out = float(str(value).strip().replace(",", "."))
    except ValueError:
        return None
    return out if out == out and abs(out) != float("inf") else None


def _key(value):
    """La clave de una parcela como texto: 12 y 12.0 son la misma; «01» y «1», no."""
    if value is None or str(value) in ("", "NULL"):
        return ""
    if isinstance(value, float) and value == int(value):
        value = int(value)
    return str(value).strip()


def _field(layer, wanted, what, needed=None):
    """El campo que se pidió (sin importar mayúsculas ni acentos) o el que parece ser. `needed` = mensaje si no hay."""
    names = layer.fields().names()
    if wanted not in (None, ""):
        found = next((n for n in names if n == wanted), None) or next((n for n in names if normalize(n) == normalize(str(wanted))), None)
        if not found:
            raise ToolError("La capa «%s» no tiene el campo «%s». Campos: %s." % (layer.name(), wanted, ", ".join(names)))
        return found
    found = F.guess(names, what)
    if not found and needed:
        raise ToolError("%s Campos de «%s»: %s." % (needed, layer.name(), ", ".join(names)))
    return found


def _is_kind(layer, kind):
    return QgsWkbTypes.geometryType(layer.wkbType()) == QgsWkbTypes.geometryType(kind)


def _center(geoms):
    pts = [g.centroid().asPoint() for g in geoms]
    return QgsPointXY(sum(p.x() for p in pts) / len(pts), sum(p.y() for p in pts) / len(pts))


def _strata(layer, field):
    """[(nombre, geometría unida, hectáreas)] con la superficie medida sobre el elipsoide."""
    if not _is_kind(layer, QgsWkbTypes.Polygon):
        raise ToolError("«%s» no es de polígonos; los estratos deben ser superficies." % layer.name())
    if not layer.crs().isValid():
        raise ToolError("La capa «%s» no tiene sistema de referencia. Asígnalo antes de medir su superficie." % layer.name())
    names = layer.fields().names()
    if field:
        field = _field(layer, field, None)
    else:
        field = next((n for n in names if re.match(r"(?:estrato|tipo|clase|vegetac|cobertura|stratum|forest|nombre|name|grupo)", normalize(n))), None)
    measure = QgsDistanceArea()
    measure.setSourceCrs(layer.crs(), QgsProject.instance().transformContext())
    measure.setEllipsoid(layer.crs().ellipsoidAcronym() or "WGS84")
    groups = {}
    for f in (layer.getSelectedFeatures() if layer.selectedFeatureCount() else layer.getFeatures()):
        if f.hasGeometry():
            groups.setdefault(_key(f[field]) if field else "", []).append(f.geometry().makeValid())
    if not groups:
        raise ToolError("La capa «%s» no tiene polígonos." % layer.name())
    out = []
    for name, geoms in groups.items():
        whole = QgsGeometry.unaryUnion(geoms)
        out.append((name or ("Sin nombre" if field else layer.name()), whole, measure.convertAreaMeasurement(measure.measureArea(whole), QgsUnitTypes.AreaHectares)))
    return out


def _save(qtools, path, table, name, crs, fields, rows, kind, value, colors):
    """Capa en el GeoPackage de resultados, graduada por `value`, agregada al proyecto y con deshacer."""
    mem = QgsVectorLayer(kind, name, "memory")
    mem.setCrs(crs)
    spec = QgsFields()
    for fname, ftype in fields:
        spec.append(QgsField(fname, ftype))
    mem.dataProvider().addAttributes(spec)
    mem.updateFields()
    feats = []
    for geom, values in rows:
        f = QgsFeature(mem.fields())
        f.setGeometry(geom)
        f.setAttributes(values)
        feats.append(f)
    mem.dataProvider().addFeatures(feats)
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName, options.layerName = "GPKG", table
    if os.path.exists(path):
        options.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer
    done = QgsVectorFileWriter.writeAsVectorFormatV3(mem, path, QgsCoordinateTransformContext(), options)
    if getattr(done[0], "value", done[0]) != 0:
        raise ToolError("No pude guardar %s: %s" % (path, done[1]))
    layer = QgsVectorLayer("%s|layername=%s" % (path, table), name, "ogr")
    if not layer.isValid():
        raise ToolError("No pude abrir %s." % path)
    distinct = len({v[[f for f, _t in fields].index(value)] for _g, v in rows})
    if distinct > 1:
        symbol = QgsMarkerSymbol.createSimple({"size": "3.4", "outline_color": "white"}) if kind == "Point" else QgsFillSymbol.createSimple({"outline_color": "white", "outline_width": "0.3"})
        renderer = QgsGraduatedSymbolRenderer(value)
        renderer.setSourceSymbol(symbol)
        renderer.setClassificationMethod(QgsClassificationQuantile())
        renderer.setSourceColorRamp(QgsStyle.defaultStyle().colorRamp(colors))
        renderer.updateClasses(layer, min(5, distinct))
        layer.setRenderer(renderer)
    QgsProject.instance().addMapLayer(layer)
    qtools.mark_result(layer)
    lid = layer.id()
    qtools._push_undo("capa '%s'" % name, lambda: QgsProject.instance().removeMapLayer(lid))
    return layer


def register(qtools):
    reg = qtools.registry

    @reg.tool("forest_carbon",
              "CARBONO FORESTAL de un inventario de campo (árboles con diámetro, por parcelas): biomasa, carbono y CO₂e por parcela, por hectárea y total por estrato, con margen del 95 %, en "
              "EXCEL con fórmulas y en el mapa. Separa los cinco reservorios del IPCC y dice cuáles faltan. Sigue la guía de la FAO.",
              [Param("trees", "string", "capa o tabla de árboles"),
               Param("plot_area", "string", "tamaño de la parcela en m², o el campo que lo trae", required=False),
               Param("zone", "string", "zona ecológica del IPCC, para las raíces", required=False, enum=list(F.ZONES)),
               Param("equation", "string", "biomasa en kg con D (cm), H (m) y R (g/cm³): «0.084*D^2.475» o «Pinus: …; Quercus: …; otras: …». Vacío = Chave 2014, sólo en selvas", required=False),
               Param("biomass", "string", "campo con la biomasa ya calculada (kg por árbol), en vez de ecuación", required=False),
               Param("plot", "string", "campo con la clave de la parcela", required=False),
               Param("dbh", "string", "campo del diámetro a 1.30 m, en cm", required=False),
               Param("height", "string", "campo de la altura, en m", required=False),
               Param("species", "string", "campo de la especie", required=False),
               Param("density", "string", "campo de la densidad de la madera (g/cm³), o un valor promedio", required=False),
               Param("status", "string", "campo que dice si el árbol está vivo o muerto", required=False),
               Param("plots", "string", "capa de parcelas, con las que no tienen árboles y lo medido en ellas", required=False),
               Param("deadwood", "string", "campo de `plots`: madera caída, t C/ha", required=False),
               Param("litter", "string", "campo de `plots`: hojarasca, t C/ha", required=False),
               Param("soil", "string", "campo de `plots`: suelo, t C/ha", required=False),
               Param("strata", "string", "capa de polígonos con los estratos o tipos de bosque; da la superficie", required=False),
               Param("strata_field", "string", "campo con el nombre del estrato", required=False),
               Param("area_ha", "number", "superficie del bosque en hectáreas, si no hay capa de estratos", required=False),
               Param("root_ratio", "number", "relación raíces/parte aérea propia, en vez de la del IPCC", required=False),
               Param("carbon_fraction", "number", "fracción de carbono; vacío = 0.47", required=False),
               Param("title", "string", "título del libro", required=False),
               Param("open", "boolean", "abrir el Excel al terminar", required=False, default=True)],
              risk=RISK_READ, aliases={"layer": "trees", "arboles": "trees", "capa": "trees", "parcela": "plot", "parcelas": "plots", "dap": "dbh", "diameter": "dbh", "diametro": "dbh", "altura": "height",
                                       "especie": "species", "densidad": "density", "wood_density": "density", "ecuacion": "equation", "zona": "zone", "estratos": "strata", "area": "area_ha",
                                       "biomasa": "biomass", "hojarasca": "litter", "suelo": "soil", "titulo": "title", "abrir": "open"})
    def forest_carbon(trees, plot_area=None, zone=None, equation=None, biomass=None, plot=None, dbh=None, height=None, species=None, density=None, status=None, plots=None, deadwood=None,
                      litter=None, soil=None, strata=None, strata_field=None, area_ha=None, root_ratio=None, carbon_fraction=None, title=None, open=True):
        try:
            return _run(qtools, trees, plot_area, zone, equation, biomass, plot, dbh, height, species, density, status, plots, dict(deadwood=deadwood, litter=litter, soil=soil), strata,
                        strata_field, area_ha, root_ratio, carbon_fraction, title, open)
        except F.CarbonError as exc:
            raise ToolError(str(exc))

    return reg


def _run(qtools, trees, plot_area, zone, equation, biomass, plot, dbh, height, species, density, status, plots, extra, strata, strata_field, area_ha, root_ratio, carbon_fraction, title, show):
    from . import background
    if not _excel():
        raise ToolError("A este QGIS le falta la biblioteca openpyxl, que escribe los archivos de Excel.")
    lyr = qtools.resolve_layer(str(trees), vector=True)
    if lyr.featureCount() > MAX_TREES:
        raise ToolError("«%s» tiene más de %d árboles; hazlo por partes." % (lyr.name(), MAX_TREES))
    cf = F.CF if carbon_fraction in (None, "") else float(carbon_fraction)
    if not .3 <= cf <= .6:
        raise ToolError("La fracción de carbono debe ir entre 0.3 y 0.6; la del IPCC es 0.47.")
    if root_ratio not in (None, "") and not 0 < float(root_ratio) < 5:
        raise ToolError("La relación entre raíces y parte aérea debe ser mayor que 0 y menor que 5.")
    if area_ha not in (None, "") and float(area_ha) <= 0:
        raise ToolError("La superficie debe ser mayor que cero.")
    if zone and zone not in F.ZONES:
        zone = F.zone_in(zone)
    own = root_ratio not in (None, "")
    ratios = (float(root_ratio),) * 2 if own else F.ZONES[zone][1:3] if zone else None
    # ---------------------------------------------------------------- campos
    c_kg = _field(lyr, biomass, None) if biomass else None
    c_d = None if c_kg else _field(lyr, dbh, "dbh", "No encontré el diámetro de los árboles. Dime en qué campo está.")
    c_h, c_sp = _field(lyr, height, "height"), _field(lyr, species, "species")
    r_value = _number(density)
    c_r = _field(lyr, None if r_value else density, "density")
    c_st = _field(lyr, status, "status")
    c_p = _field(lyr, plot, "plot", "No encontré la clave de la parcela de cada árbol. Dime en qué campo está.")
    a_value = _number(plot_area) or F.parse_area(plot_area)
    c_a = None if a_value else _field(lyr, plot_area if plot_area in lyr.fields().names() else None, "plot_area")
    base = qtools.resolve_layer(str(plots), vector=True) if plots else None
    b_a = None
    if base is not None and not a_value and not c_a:
        b_a = _field(base, plot_area, "plot_area")
    if not (a_value or c_a or b_a):
        if plot_area:
            raise ToolError("No encontré el tamaño de la parcela en «%s». Dímelo en metros cuadrados, por ejemplo 400." % plot_area)
        raise ToolError("¿De qué tamaño son las parcelas? Dímelo en metros cuadrados o con su radio: «parcelas de 400 m²».")
    if a_value and not 1 <= a_value <= 1000000:
        raise ToolError("Una parcela de %g m² no parece correcta. Dímela en metros cuadrados." % a_value)
    # ---------------------------------------------------------------- ecuación: nunca una por omisión donde no vale
    if c_kg:
        eqs, shown = [], [(None, "biomasa del campo «%s»" % c_kg)]
    elif equation:
        eqs = F.equations(equation)
        shown = [(k, e.text) for k, e in eqs]
        if any(k for k, _e in eqs) and not c_sp:
            raise ToolError("Diste ecuaciones por especie y no encontré el campo de la especie en «%s»." % lyr.name())
    elif zone and F.ZONES[zone][3]:
        eqs, shown = F.equations(F.CHAVE), [(None, "%s · %s" % (F.CHAVE, F.CHAVE_NAME))]
    else:
        raise ToolError("¿Con qué ecuación calculo la biomasa? La de Chave (2014) sólo vale en selvas: dime si es selva húmeda, subhúmeda o seca. "
                        "Para otro bosque escribe la de tus especies: ecuación «Pinus: 0.084*D^2.475; otras: 0.1*D^2.4».")
    # ---------------------------------------------------------------- parcelas
    table, where, sizes = {}, {}, {}
    pools = {}
    P = QgsProject.instance()
    if base is not None:
        b_p = _field(base, plot if plot in base.fields().names() else None, "plot", "No encontré la clave de la parcela en la capa de parcelas.")
        pools = {k: _field(base, v, k) for k, v in extra.items()}
        for f in base.getFeatures():
            k = _key(f[b_p])
            if not k:
                continue
            if k in table:
                raise ToolError("La parcela «%s» está repetida en «%s»." % (k, base.name()))
            table[k] = {name: _number(f[c]) if c else None for name, c in pools.items()}
            if any(v is not None and v < 0 for v in table[k].values()):
                raise ToolError("La parcela «%s» tiene un valor de carbono negativo." % k)
            if b_a:
                sizes[k] = _number(f[b_a])
            if f.hasGeometry():
                where[k] = (_center([f.geometry()]), base.crs())
    elif any(extra.values()):
        raise ToolError("La hojarasca, la madera caída y el suelo se leen de la capa de parcelas; dime cuál es.")
    rows, spots, odd = [], {}, set()
    for f in lyr.getFeatures():
        k = _key(f[c_p])
        dead = None
        if c_st:
            dead = F.is_dead(f[c_st], c_st)
            if dead is None:
                odd.add(_key(f[c_st]) or "vacío")
        rows.append({"plot": k, "d": _number(f[c_d]) if c_d else None, "h": _number(f[c_h]) if c_h else None, "r": _number(f[c_r]) if c_r else None, "species": _key(f[c_sp]) if c_sp else "",
                     "dead": dead, "kg": _number(f[c_kg]) if c_kg else None, "area": a_value or (_number(f[c_a]) if c_a else sizes.get(k))})
        if f.hasGeometry() and k not in where:
            spots.setdefault(k, []).append(f.geometry())
    if not rows:
        raise ToolError("La capa «%s» no tiene árboles." % lyr.name())
    if odd:
        raise ToolError("No sé si estos valores de «%s» son de árboles vivos o muertos: %s. Escribe «vivo» o «muerto»." % (c_st, ", ".join(sorted(odd)[:8])))
    lost = sorted({r["plot"] for r in rows if base is not None and r["plot"] and r["plot"] not in table})
    if lost:
        raise ToolError("Hay árboles de parcelas que no están en «%s»: %s." % (base.name(), ", ".join(lost[:8])))
    where.update({k: (_center(g), lyr.crs()) for k, g in spots.items()})
    trees_ok, notes, fit = F.prepare(rows, eqs, r_value)
    for t in trees_ok:
        table.setdefault(t["plot"], {})
    for name, label in (("deadwood", "la madera caída"), ("litter", "la hojarasca"), ("soil", "el suelo")):
        empty = sum(1 for p in table.values() if p.get(name) is None)
        if pools.get(name) and empty:
            notes.append("No incluí %s: falta su dato en %d parcela(s)." % (label, empty))
    # ---------------------------------------------------------------- estratos
    zones, areas, outside, unused = [], {"": float(area_ha) if area_ha not in (None, "") else None}, [], []
    if strata:
        s_layer = qtools.resolve_layer(str(strata), vector=True)
        zones = _strata(s_layer, strata_field)
        index = QgsSpatialIndex()
        for i, (_n, g, _a) in enumerate(zones):
            f = QgsFeature(i)
            f.setGeometry(g)
            index.addFeature(f)
        for k in list(table):
            if k not in where or not where[k][1].isValid():
                raise ToolError("La parcela «%s» no tiene ubicación; sin ella no sé en qué estrato está." % k)
            here = QgsGeometry.fromPointXY(QgsCoordinateTransform(where[k][1], s_layer.crs(), P).transform(where[k][0]))
            hit = next((i for i in index.intersects(here.boundingBox()) if zones[i][1].intersects(here)), None)
            if hit is None:
                outside.append(k)
                del table[k]
            else:
                table[k]["stratum"] = zones[hit][0]
        if not table:
            raise ToolError("Ninguna parcela cae dentro de «%s». Revisa el sistema de referencia de las dos capas." % s_layer.name())
        trees_ok = [t for t in trees_ok if t["plot"] in table]
        areas = {n: a for n, _g, a in zones}
        unused = [n for n, _g, _a in zones if n not in {p["stratum"] for p in table.values()}]
    if outside:
        notes.append("Dejé fuera %d parcela(s) que no caen en ningún estrato: %s." % (len(outside), ", ".join(sorted(outside)[:8])))
    if unused:
        notes.append("Sin parcelas no hay cómo estimar estos estratos y no están en el total: %s." % ", ".join(sorted(unused)[:8]))
    if base is None:
        notes.append("Sin una capa de parcelas no puedo saber si hubo parcelas sin árboles. Si las hubo, el carbono sale de más.")
    out = F.compute(trees_ok, table, areas, ratios, cf)
    if any(s["n"] == 1 for s in out["strata"]):
        notes.append("Con una sola parcela no se puede calcular el margen de error.")
    # ---------------------------------------------------------------- archivos
    name = title or "Carbono forestal de " + lyr.name()
    slug = re.sub(r"[^\w\-]+", "_", normalize(title or lyr.name())).strip("_")[:60] or "inventario"
    folder = _folder()
    book = background.free_file(os.path.join(folder, "carbono_%s.xlsx" % slug))
    size = "%g m²" % a_value if a_value else "campo «%s»" % (c_a or b_a)
    X.write(book, name, out, trees_ok, dict(cf=cf, ratios=ratios, zone=zone, own_ratio=own, equations=shown, fit=fit, notes=notes, plots=table, area_text=size,
                                          source="Árboles: «%s», %d registros%s." % (lyr.name(), len(trees_ok), " · Parcelas: «%s»" % base.name() if base is not None else "")))
    files, made = [book], []
    located = [r for r in out["plots"] if r["plot"] in where and where[r["plot"]][1].isValid()]
    gpkg = background.free_file(os.path.join(folder, "carbono_%s.gpkg" % slug))
    if os.path.exists(gpkg):
        os.remove(gpkg)
    keys = out["pools"]
    if located:
        crs = where[located[0]["plot"]][1]
        fields = [("parcela", _STR), ("estrato", _STR)] + [("c_" + k, _DBL) for k in keys] + [("c_total", _DBL), ("co2e", _DBL)]
        made.append(_save(qtools, gpkg, "parcelas", "Carbono por parcela (t C/ha)", crs, fields, [
            (QgsGeometry.fromPointXY(QgsCoordinateTransform(where[r["plot"]][1], crs, P).transform(where[r["plot"]][0])),
             [r["plot"], r["stratum"]] + [round(r[k], 3) for k in keys] + [round(r["total"], 3), round(r["total"] * F.CO2, 3)]) for r in located], "Point", "c_total", "YlGn"))
    if zones:
        stats = {s["name"]: s for s in out["strata"]}
        body = []
        for n, g, a in zones:
            if n in stats:
                s = stats[n]
                g = QgsGeometry(g)
                g.convertToMultiType()
                body.append((g, [n, round(a, 2), s["n"], round(s["mean"], 2), None if s["half"] is None else round(s["half"], 2), round(s["total"], 1), round(s["total"] * F.CO2, 1)]))
        layer = _save(qtools, gpkg, "estratos", "Carbono por estrato (t C/ha)", s_layer.crs(), [("estrato", _STR), ("hectareas", _DBL), ("parcelas", _DBL), ("c_ha", _DBL), ("margen_95", _DBL),
                      ("c_total", _DBL), ("co2e_total", _DBL)], body, "MultiPolygon", "c_ha", "Greens")
        made.append(layer)
        node = P.layerTreeRoot().findLayer(made[0].id())           # los puntos, encima de los polígonos
        if node is not None and node.parent() is not None:
            parent = node.parent()
            parent.insertChildNode(0, node.clone())
            parent.removeChildNode(node)
    if made:
        files.append(gpkg)
    if show:
        from .climate_tools import _open
        _open(book)
    return {"message": _tell(out, len(trees_ok), notes, book), "files": files, "path": book}


def _excel():
    from ..core.basin_excel import available
    return available()


def _tell(out, trees, notes, book):
    lines = ["Calculé el carbono forestal con %d árboles en %d parcelas:" % (trees, len(out["plots"])), ""]
    for s in out["strata"]:
        text = "- **%s**: %.1f t C/ha" % (s["name"], s["mean"]) if s["name"] else "- Promedio: %.1f t C/ha" % s["mean"]
        if s["half"] is not None:
            text += " ± %.1f" % s["half"]
        lines.append(text + " (%.1f t de CO₂e por hectárea, %d parcelas)" % (s["mean"] * F.CO2, s["n"]))
    t = out["total"]
    if t:
        text = "- **Total en %s ha**: %s t de carbono, %s t de CO₂e" % tuple("{:,.0f}".format(v) for v in (t["area"], t["c"], t["co2"]))
        lines.append(text + (" (± %.0f %%)" % t["error"] if t["error"] is not None else ""))
    names = dict(F.POOLS)
    lines += ["", "- Incluye: %s." % "; ".join(names[p].lower() for p in out["pools"])]
    lost = [n.lower() for k, n in F.POOLS if k not in out["pools"]]
    if lost:
        lines.append("- NO incluye: %s." % "; ".join(lost))
    if out["only_standing"]:
        lines.append("- La madera muerta sólo cuenta los árboles muertos en pie.")
    lines += ["- " + n for n in notes]
    lines += ["- El margen es sólo el del muestreo, al 95 %; no incluye el error de las ecuaciones.", "- Excel: %s" % book]
    return "\n".join(lines)
