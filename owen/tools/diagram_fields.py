"""Qué datos tiene cada caja del diagrama: los de la herramienta de Owen o los del algoritmo de Processing."""

import re

from ..core import diagram, procedures as P
from ..core.i18n import tr
from .registry import RISK_EDIT, ToolError

_ALG_LAYER = {"source": ("vector",), "vector": ("vector",), "raster": ("raster",), "maplayer": ("vector", "raster"), "layer": ("vector", "raster"),
              "multilayer": ("vector", "raster"), "mesh": ()}
_MAKES = re.compile(r"^(?:(?:buffer|clip|dissolve|intersect|difference|merge|reproject|duplicate)_layers?|centroids|count_points_in_polygons|spatial_join|"
                    r"hillshade|slope|aspect|contours|kernel_density|reclassify_\w+|raster_\w+|extract_\w+|voronoi_polygons|interpolate|triangulate|"
                    r"zonal_statistics|ndvi|viewshed|convert_geometry|spectral_index|create_\w*layer|weighted_overlay|classify_image|download_\w+|load_\w+|"
                    r"add_layer_from_file|open_cad|design_route|relief_3d|terrain_style)$")
_KINDS = {"vector": ("point", "line", "polygon", "table"), "raster": ("raster",)}


def algorithm(alg_id):
    from qgis.core import QgsApplication
    reg = QgsApplication.processingRegistry()
    alg_id = str(alg_id or "")
    return reg.algorithmById(alg_id) or reg.algorithmById(alg_id.replace("qgis:", "native:")) or reg.algorithmById(alg_id.replace("native:", "qgis:"))


def _flag(definition, name):
    from qgis.core import QgsProcessingParameterDefinition as D
    flag = getattr(D, "Flag" + name, None)
    if flag is None:
        from qgis.core import Qgis
        flag = getattr(Qgis.ProcessingParameterFlag, name)
    flags = definition.flags()
    return bool(int(getattr(flags, "value", flags)) & int(getattr(flag, "value", flag)))


def _alg_fields(box):
    alg = algorithm(box["args"].get("algorithm"))
    if alg is None:
        return []
    outs, given, rows = {d.name() for d in alg.destinationParameterDefinitions()}, box["args"].get("parameters") or {}, []
    for d in alg.parameterDefinitions():
        name, kind = d.name(), d.type().lower()
        if name in outs or _flag(d, "Hidden"):
            continue
        optional = _flag(d, "Optional")
        row = {"path": ("parameters", name), "label": d.description() or name, "help": d.help() or "", "required": not optional and d.defaultValue() is None,
               "default": d.defaultValue(), "advanced": _flag(d, "Advanced") and name not in given, "kind": "text", "options": []}
        if kind in _ALG_LAYER:
            row.update(kind="layers" if kind == "multilayer" else "layer", accepts=[k for g in _ALG_LAYER[kind] for k in _KINDS[g]], required=not optional)
        elif kind == "enum" and not d.usesStaticStrings():
            row.update(kind="enum", options=[(i, o) for i, o in enumerate(d.options())])
            if d.allowMultiple():
                row.update(kind="text")
        elif kind == "boolean":
            row["kind"] = "bool"
        elif kind in ("number", "distance", "scale", "area", "duration", "volume"):
            row["kind"] = "number"
        elif kind == "field":
            row.update(kind="field", of=("parameters", d.parentLayerParameterName()))
        elif kind in ("matrix", "aggregates", "fieldsmapping", "band"):
            row["kind"] = "text" if kind == "band" else "json"
        rows.append(row)
    return rows + [{"path": ("output_name",), "label": tr("Nombre del resultado"), "help": "", "required": False, "default": None, "advanced": False,
                    "kind": "text", "options": []}]


def _short(name, text, labels):
    """Nombre corto del dato: el que ya usa Owen o el principio de su descripción, que siempre está en palabras."""
    known = {"where": "Filtro"}.get(name) or P._LABELS.get(name) or labels.get(name)
    if known:
        known = tr(known)
    else:
        known = re.split(r"\s*[(:;,\[{]", text, maxsplit=1)[0].strip()
        if not 2 <= len(known) <= 40:
            known = name.replace("_", " ")
    return known[:1].upper() + known[1:]


def fields(registry, box):
    """Datos de la caja en orden: {path, label, kind (layer, layers, field, enum, bool, number, text, list, json), required…}."""
    if box["tool"] == "run_processing":
        return _alg_fields(box)
    try:
        params = registry.get(box["tool"]).params
    except ToolError:
        return []
    from ..ui.chat_view import ARG_LABELS
    layer = next((p.name for p in params if P.layerish(p.name) and p.type == "string"), None)
    rows = []
    for p in params:
        kind = {"boolean": "bool", "integer": "number", "number": "number", "array": "list", "object": "json"}.get(p.type, "text")
        if P.layerish(p.name) and p.type == "string":
            kind = "layer"
        elif P.layerish(p.name) and p.type == "array":
            kind = "layers"
        elif p.enum:
            kind = "enum"
        elif P._FIELD.search(p.name) and p.type == "string" and layer:
            kind = "field"
        text = tr(p.description or p.name)
        rows.append({"path": (p.name,), "label": _short(p.name, text, ARG_LABELS), "help": text,
                     "required": p.required, "default": p.default, "advanced": False, "kind": kind, "of": (layer,) if layer else None,
                     "options": [(e, str(e)) for e in p.enum or []], "accepts": None})
    return rows


def missing(registry, box):
    """Rutas de las capas obligatorias que todavía no se eligen."""
    if box["state"] not in diagram.DIRTY:
        return []
    return [f["path"] for f in fields(registry, box) if f["kind"] in ("layer", "layers") and f["required"]
            and diagram.get_in(box["args"], f["path"]) in (None, "", [])]


def makes(box):
    """¿Se espera que esta caja dé una capa?"""
    if box["tool"] == "run_processing":
        alg = algorithm(box["args"].get("algorithm"))
        return bool(alg and alg.destinationParameterDefinitions())
    return bool(_MAKES.match(box["tool"]))


def coerce(registry, box, path, value):
    """El valor escrito, con el tipo que pide la herramienta. Lanza ToolError si no sirve."""
    if value is None:
        return None
    if len(path) == 1:
        from .registry import Tool
        tool = registry.get(box["tool"])
        only = [p for p in tool.params if p.name == path[0]]
        return Tool(tool.name, "", only, tool.risk, None).validate({path[0]: value})[path[0]] if only else value
    row = next((f for f in fields(registry, box) if f["path"] == tuple(path)), None)
    if row and row["kind"] == "number":
        try:
            number = float(str(value).replace(",", "."))
        except ValueError:
            raise ToolError("'%s' debe ser numérico." % row["label"])
        return int(number) if number.is_integer() else number
    return value


def catalog(registry, api=1):
    """Pasos que se pueden agregar: [(título, ayuda, herramienta, argumentos)]. Primero los de Owen y luego los algoritmos de QGIS."""
    from qgis.core import QgsApplication
    from ..core import toolset
    from ..ui.chat_view import STEP_LABELS
    rows = []
    for name in registry.names():
        if (P.SKIP.match(name) or diagram.locked(name) or name in toolset.GENERAL or name == "run_processing" or registry.risk_of(name) != RISK_EDIT
                or name not in STEP_LABELS):
            continue
        rows.append((STEP_LABELS[name], tr(registry.get(name).description), name, {}))
    rows.sort(key=lambda r: P.normalize(r[0]))
    algs = []
    for alg in QgsApplication.processingRegistry().algorithms():
        if P._ALG.match(alg.id()) and not P._ALG_NO.search(alg.id()) and not _flag_alg(alg):
            algs.append((alg.displayName(), "%s · %s" % (alg.group(), alg.id()), "run_processing", {"algorithm": alg.id(), "parameters": {}}))
    return rows + sorted(algs, key=lambda r: P.normalize(r[0]))


def _flag_alg(alg):
    """Ocultos, obsoletos o que cambian los datos donde están."""
    from .processing_tools import _blocked
    from qgis.core import QgsProcessingAlgorithm as A
    flags = int(getattr(alg.flags(), "value", alg.flags()))
    for name, new in (("FlagHideFromToolbox", "HideFromToolbox"), ("FlagDeprecated", "Deprecated")):
        flag = getattr(A, name, None)
        if flag is None:
            from qgis.core import Qgis
            flag = getattr(Qgis.ProcessingAlgorithmFlag, new, 0)
        if flags & int(getattr(flag, "value", flag)):
            return True
    return _blocked(alg.id())
