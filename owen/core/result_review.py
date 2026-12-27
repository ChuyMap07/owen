"""Controles acotados de resultados. Informe reproducible, sin rutas, atributos ni geometrías."""
import math
from .text import normalize

VECTOR_LIMIT = 128
GRID = 64
OUTPUT_TOOLS = {"ndvi", "spectral_index", "ndvi_trend", "buffer_layer", "centroids",
                "reproject_layer", "clip_layer", "dissolve_layer",
                "near_features", "fix_topology", "zonal_statistics", "extract_by_location",
                "intersect_layers", "difference_layers", "sample_raster_values", "slope", "aspect", "hillshade", "contours"}


def compare(facts, expected=None):
    """Usa los conteos únicamente donde se espera una correspondencia uno a uno."""
    expected = expected or {}
    lines, problems = [], []
    if not facts.get("valid"):
        return [], ["No se pudo abrir la capa de salida."]
    if facts.get("kind") == "table":
        return ["Tabla sin geometría. Se omiten los controles espaciales."], []
    if facts.get("crs"):
        lines.append("SRC de salida · %s" % facts["crs"])
    else:
        problems.append("Falta el SRC de salida. Revisa la referencia de los datos originales.")
    if facts.get("bad_extent"):
        problems.append("Extensión incompatible con el SRC. Comprueba las coordenadas y las unidades.")
    target = expected.get("crs")
    if target and facts.get("crs") and target != facts["crs"]:
        problems.append("Se esperaba %s y se obtuvo %s." % (target, facts["crs"]))
    if expected.get("metric") and facts.get("geographic"):
        problems.append("El buffer sigue en grados. Comprueba la proyección antes de medir.")
    if facts.get("skipped"):
        lines.append("Revisión parcial. Se omitió la lectura de la fuente.")
        return lines, problems
    if facts.get("kind") == "vector":
        count, n = facts.get("count", -1), facts["sample"]
        if count >= 0:
            lines.append("Entidades en la salida · %d" % count)
        source = expected.get("count", -1)
        if 0 <= source and count >= 0 and source != count:
            problems.append("El recuento cambió de %d a %d. Revisa las geometrías omitidas." % (source, count))
        if not n:
            problems.append("No se leyeron entidades. Revisa los filtros y el área de trabajo.")
        else:
            lines.append("Muestra de geometrías · %d" % n)
            if not facts["empty"] and not facts["invalid"] and not facts["complex"]:
                lines.append("Sin geometrías vacías ni inválidas en la muestra.")
            if facts["empty"] or facts["invalid"]:
                problems.append("Geometrías vacías · %d. Inválidas · %d. Revisa la topología en una copia."
                                % (facts["empty"], facts["invalid"]))
            if facts["complex"]:
                lines.append("Geometrías complejas sin validar · %d" % facts["complex"])
    elif facts.get("kind") == "raster":
        lines.append("Banda 1 · %d valores útiles de %d celdas muestreadas." % (facts["used"], facts["sample"]))
        if not facts["used"]:
            problems.append("Muestra sin valores útiles. Revisa NoData, extensión y resolución.")
        else:
            lo, hi = facts["min"], facts["max"]
            lines.append("Rango observado · %g a %g" % (lo, hi))
            if expected.get("aspect") and (lo < -1 or hi > 360):
                problems.append("Orientación fuera del intervalo esperado. Comprueba valores sin dirección.")
            if expected.get("slope") and (lo < 0 or (expected["slope"] == "degrees" and hi > 90)):
                problems.append("Pendientes fuera de rango. Comprueba la unidad de salida y NoData.")
    return lines, problems


def _local(layer):
    """No muestrear servicios web, bases externas o rásters virtuales de procedencia incierta."""
    import os
    if layer.providerType() == "memory":
        return True
    if layer.providerType() not in ("ogr", "gdal"):
        return False
    path = layer.source().split("|", 1)[0]
    return (not path.lower().startswith(("/vsi", "//", "\\\\")) and "://" not in path
            and path.lower().endswith((".gpkg", ".shp", ".geojson", ".fgb", ".tif", ".tiff", ".img", ".asc"))
            and os.path.isfile(path))


def expectation(step, tools):
    """Captura antes de ejecutar. «Último resultado» puede referirse a otra capa después."""
    if step.tool == "aspect":
        return {"aspect": True}
    if step.tool in ("sample_raster_values", "zonal_statistics"):
        key = "points" if step.tool == "sample_raster_values" else "polygons"
        try:
            source = tools.resolve_layer(step.args[key])
            return {"count": source.featureCount()} if _local(source) else {}
        except (KeyError, RuntimeError, AttributeError, ValueError):
            return {}
    if step.tool == "slope":
        unit = normalize(step.args.get("unit", "grados"))
        return {"slope": "percent" if unit.startswith(("porc", "perc", "%")) else "degrees"}
    if step.tool not in ("centroids", "reproject_layer", "buffer_layer"):
        return {}
    expected = {"metric": True} if step.tool == "buffer_layer" else {}
    try:
        from qgis.core import QgsVectorLayer
        source = tools.resolve_layer(step.args["layer"])
        if step.tool == "reproject_layer":
            from ..tools.geo_tools import parse_crs
            expected["crs"] = parse_crs(step.args["crs"], source).authid()
        if isinstance(source, QgsVectorLayer) and _local(source) and not step.args.get("dissolve"):
            expected["count"] = source.featureCount()
    except Exception:  # la validación de la herramienta comunica la causa si no puede seguir
        pass
    return expected


def _vector(layer, facts):
    from qgis.core import QgsFeatureRequest
    request = QgsFeatureRequest().setLimit(VECTOR_LIMIT)
    request.setNoAttributes()
    facts.update(count=layer.featureCount(), sample=0, empty=0, invalid=0, complex=0)
    for feature in layer.getFeatures(request):
        facts["sample"] += 1
        g = feature.geometry()
        if g is None or g.isNull() or g.isEmpty():
            facts["empty"] += 1
        elif g.constGet().nCoordinates() > 5000:
            facts["complex"] += 1
        elif not g.isGeosValid():
            facts["invalid"] += 1


def _raster(layer, facts):
    w, h = min(layer.width(), GRID), min(layer.height(), GRID)
    if w < 1 or h < 1 or layer.bandCount() < 1:
        facts["valid"] = False
        return
    block = layer.dataProvider().block(1, layer.extent(), w, h)
    if block is None or not block.isValid():
        facts["valid"] = False
        return
    values = []
    for y in range(h):
        for x in range(w):
            if not block.isNoData(y, x):
                value = block.value(y, x)
                if math.isfinite(value):
                    values.append(value)
    facts.update(sample=w*h, used=len(values))
    if values:
        facts.update(min=min(values), max=max(values))


def _facts(layer):
    from qgis.core import QgsVectorLayer, QgsRasterLayer
    if layer is None or not layer.isValid():
        return {"valid": False}
    if isinstance(layer, QgsVectorLayer) and not layer.isSpatial():
        return {"valid": True, "kind": "table"}
    crs = layer.crs()
    facts = dict(valid=True, crs=(crs.authid() or crs.description()) if crs.isValid() else "")
    facts["geographic"] = crs.isGeographic()
    if not _local(layer) or not isinstance(layer, (QgsVectorLayer, QgsRasterLayer)):
        facts["skipped"] = True
        return facts
    e = layer.extent()
    bounds = (e.xMinimum(), e.xMaximum(), e.yMinimum(), e.yMaximum())
    facts["bad_extent"] = not e.isNull() and (not all(math.isfinite(v) for v in bounds)
        or (crs.isGeographic() and (max(map(abs, bounds[2:])) > 90 or max(map(abs, bounds[:2])) > 360)))
    if isinstance(layer, QgsVectorLayer):
        facts["kind"] = "vector"
        _vector(layer, facts)
    else:
        facts["kind"] = "raster"
        _raster(layer, facts)
    return facts


def inspect(layer, expected=None):
    try:
        facts = _facts(layer)
        notes, problems = compare(facts, expected)
    except Exception:  # una revisión nunca debe provocar que se repita una herramienta ya ejecutada
        facts, notes = {}, []
        problems = ["No pude verificar la salida. Examina la capa antes de continuar."]
    return dict(checks=notes, warnings=problems, counts=facts, message="\n".join(notes + problems))
