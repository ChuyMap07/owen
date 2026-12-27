"""Revisiones de cada paso, antes y después de ejecutarlo (sentido común geográfico).

Un modelo pequeño no siempre nota que un geoproceso va a salir mal (una distancia en una capa en grados) o que
salió «bien» pero vacío. Estas revisiones lo detectan con datos reales de QGIS:

- pre_check(step, qtools) → mensaje de error (el paso NO se ejecuta y el modelo recibe el motivo) o None.
  Sólo detiene lo que con seguridad saldría mal.
- post_check(step, result, qtools) → aviso que se agrega al resultado (lo ven el usuario y el modelo) o None.

Los mensajes están en español y se traducen con los catálogos (scripts/tr_curso_8.py).
"""

import re

# Algoritmos de Processing cuya distancia se mide en las unidades del SRC de la capa
_DISTANCE_ALGS = re.compile(r"^(?:native|qgis):(?:buffer|singlesidedbuffer|multiringconstantbuffer|"
                            r"bufferbym|wedgebuffers|taperedbuffer|offsetline|simplifygeometries|densifygeometriesgivenaninterval|"
                            r"snapgeometries|translategeometry|pointsalonglines)$|^gdal:(?:buffervectors|offsetcurve|"
                            r"onesidebuffer)$")
_DISTANCE_KEYS = ("DISTANCE", "DIST", "TOLERANCE", "INTERVAL", "BUFFER")
# Algoritmos de terreno que necesitan el MDE en metros (o un factor de escala)
_TERRAIN_ALGS = re.compile(r"^(?:native|qgis):(?:slope|aspect|hillshade|ruggednessindex|relief)$|"
                           r"^gdal:(?:slope|aspect|hillshade|roughness|triterrainindex|tpitopographicpositionindex)$")
_INPUT_KEYS = ("INPUT", "LAYER", "INPUT_LAYER")


def _layer(qtools, ref):
    if not isinstance(ref, str) or not ref:
        return None
    try:
        return qtools.resolve_layer(ref)
    except Exception:  # noqa: BLE001
        return None


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _wrong_degrees(layer):
    """El SRC dice grados pero las coordenadas son de metros (SRC mal asignado)."""
    try:
        if not layer.crs().isGeographic():
            return False
        e = layer.extent()
        if e.isNull():          # (isEmpty no sirve: la extensión de un solo punto no tiene área)
            return False
        return max(abs(e.xMinimum()), abs(e.xMaximum())) > 360 or max(abs(e.yMinimum()), abs(e.yMaximum())) > 90
    except Exception:  # noqa: BLE001
        return False


def pre_check(step, qtools):
    if step.tool in ("slope", "aspect", "hillshade", "buffer_layer", "reproject_layer", "zonal_statistics",
                     "extract_by_location"):
        for key in ("raster", "dem", "layer", "polygons", "other"):
            layer = _layer(qtools, step.args.get(key))
            if layer is not None and (not layer.crs().isValid() or _wrong_degrees(layer)):
                return "El SRC de '%s' es inválido o incompatible con su extensión. Verifica el origen antes de continuar." % layer.name()
    if step.tool != "run_processing":
        return None
    alg = str(step.args.get("algorithm") or "").strip().lower()
    params = step.args.get("parameters") if isinstance(step.args.get("parameters"), dict) else {}
    layer = None
    for key in _INPUT_KEYS:
        layer = _layer(qtools, params.get(key))
        if layer is not None:
            break
    if layer is None:
        return None
    crs = layer.crs()
    if _wrong_degrees(layer):
        return ("La capa '%s' dice estar en %s (grados), pero sus coordenadas son de metros: su SRC está mal "
                "asignado. Asígnale el SRC correcto (set_layer_crs) antes de procesarla." % (layer.name(),
                                                                                               crs.authid()))
    if not crs.isGeographic():
        return None
    if _DISTANCE_ALGS.match(alg):
        for key in _DISTANCE_KEYS:
            dist = _num(params.get(key))
            if dist is not None and dist > 2:
                return ("La capa '%s' está en %s (grados): %s=%s serían %s grados, no metros. Para un buffer usa "
                        "buffer_layer (mide en metros) o reproyecta antes la capa a metros (reproject_layer)."
                        % (layer.name(), crs.authid(), key, "%g" % dist, "%g" % dist))
    if _TERRAIN_ALGS.match(alg):
        scale = _num(params.get("SCALE")) or _num(params.get("Z_FACTOR"))
        if not scale or scale <= 1:
            return ("El MDE '%s' está en %s (grados): la pendiente o el sombreado saldrían mal. Usa slope o "
                    "hillshade de Owen, o reproyecta antes el MDE a metros (reproject_layer)." % (layer.name(),
                                                                                                 crs.authid()))
    return None


def post_check(step, result, qtools, new_ids=(), expected=None):
    """Revisa lo que dejó el paso: capas nuevas vacías, rásters sin datos, campos calculados todos nulos.
    `new_ids`: capas que el paso marcó como resultado (qtools.result_order)."""
    if not isinstance(result, dict):
        return None
    if step.tool in ("create_empty_layer",):
        return None                     # vacía a propósito: es para digitalizar
    if step.tool == "verify_result":
        return "\n".join(result.get("warnings", [])) or None
    warnings = []
    from . import result_review
    if new_ids and step.tool in result_review.OUTPUT_TOOLS:
        # El id identifica la salida nueva aunque ya exista otra capa del mismo nombre.
        reviews, notes = [], []
        for ref in list(dict.fromkeys(new_ids))[:4]:
            layer = qtools.project.mapLayer(ref)
            info = result_review.inspect(layer, expected)
            reviews.append(info["counts"])
            notes.extend(info["checks"])
            warnings.extend(info["warnings"])
        if len(set(new_ids)) > 4:
            warnings.append("Hay más de cuatro salidas. Revisa las restantes antes de continuar.")
        result["verification"] = reviews
        result["checks"] = notes
        return "\n".join(warnings) or None
    refs = list(dict.fromkeys(list(new_ids) + [r for r in (result.get("layers") or []) if isinstance(r, str)]))
    for ref in refs[:4]:
        layer = qtools.project.mapLayer(ref) if isinstance(ref, str) else None
        if layer is None and isinstance(ref, str):
            found = qtools.project.mapLayersByName(ref)
            layer = found[0] if found else None
        if layer is None:
            continue
        warn = _empty_layer(layer)
        if warn:
            warnings.append(warn)
    if step.tool == "add_calculated_field":
        warn = _all_null(qtools, step.args)
        if warn:
            warnings.append(warn)
    return " ".join(warnings) or None


def _empty_layer(layer):
    try:
        from qgis.core import QgsMapLayer
        vector = getattr(QgsMapLayer, "VectorLayer", None)
        if vector is None:
            vector = QgsMapLayer.LayerType.VectorLayer if hasattr(QgsMapLayer, "LayerType") else None
        if layer.type() == vector:
            if layer.featureCount() == 0:
                return ("Atención: la capa nueva '%s' quedó vacía (0 entidades). Revisa que las capas se "
                        "traslapen y estén en el mismo SRC, o el filtro usado." % layer.name())
            return None
        provider = layer.dataProvider()
        if provider is None or not hasattr(provider, "bandStatistics"):
            return None
        from qgis.core import QgsRasterBandStats
        stats = provider.bandStatistics(1, QgsRasterBandStats.Stats.All if hasattr(QgsRasterBandStats, "Stats")
                                        else QgsRasterBandStats.All, layer.extent(), 2500)
        if getattr(stats, "elementCount", 1) == 0:
            return ("Atención: el ráster nuevo '%s' quedó sin datos (todo NoData). Revisa la extensión, el SRC "
                    "o la fórmula usada." % layer.name())
    except Exception:  # noqa: BLE001 - una revisión nunca debe romper el paso
        return None
    return None


def _all_null(qtools, args):
    try:
        layer = qtools.resolve_layer(str(args.get("layer") or ""), vector=True)
        name = str(args.get("name") or args.get("field") or "")
        idx = layer.fields().indexOf(name)
        if idx < 0:
            return None
        from qgis.core import QgsFeatureRequest
        req = QgsFeatureRequest().setLimit(200)
        values = [f.attribute(idx) for f in layer.getFeatures(req)]
        if values and all(v is None or str(v) in ("", "NULL") for v in values):
            return ("Atención: el campo '%s' quedó vacío en todas las entidades revisadas: la expresión no "
                    "produjo valores (revisa nombres de campos y tipos)." % name)
    except Exception:  # noqa: BLE001
        return None
    return None
