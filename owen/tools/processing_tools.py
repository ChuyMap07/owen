"""Acceso a TODOS los algoritmos de Processing (como un MCP): buscar, describir y ejecutar.

Seguridad: todas las salidas de archivo/capa se fuerzan a capas temporales nuevas, así que
las fuentes nunca se sobrescriben. Se bloquean los algoritmos que modifican datos en su
lugar, ejecutan SQL sobre bases de datos o descargan de Internet.
"""

from qgis.core import QgsApplication, QgsMapLayer, QgsProcessingContext, QgsProcessingFeedback, QgsProject

from ..core.text import normalize, similarity
from .registry import RISK_EDIT, RISK_READ, Param, ToolError

BLOCKED = (
    "truncatetable", "executesql", "postgisexecutesql", "spatialiteexecutesql", "filedownloader",
    "definecurrentprojection", "setlayerencoding", "importintopostgis", "importintospatialite",
    "dropgeometries_inplace",
)
_LAYER_TYPES = ("source", "vector", "raster", "layer", "mesh", "pointcloud")
_MULTI = "multilayer"


def _registry():
    return QgsApplication.processingRegistry()


def _blocked(alg_id):
    return any(b in alg_id.lower() for b in BLOCKED)


def _param_info(p):
    flags = p.flags()
    try:
        from qgis.core import Qgis
        optional = bool(flags & Qgis.ProcessingParameterFlag.Optional)
    except (AttributeError, TypeError):
        raw = getattr(flags, "value", flags)
        try:
            optional = bool(int(raw) & 8)  # FlagOptional = 8
        except TypeError:
            optional = False
    info = {"name": p.name(), "type": p.type(), "description": p.description(), "optional": optional}
    default = p.defaultValue()
    if default is not None and not isinstance(default, (bytes,)):
        info["default"] = str(default)[:60]
    options = getattr(p, "options", None)
    if callable(options):
        try:
            info["options"] = ["%d=%s" % (i, o) for i, o in enumerate(options())][:20]
        except Exception:  # noqa: BLE001
            pass
    return info


def _as_layer(value, context, name):
    """Convierte un resultado de Processing (capa, id o ruta temporal) en capa."""
    import os
    from qgis.core import QgsRasterLayer, QgsVectorLayer
    if isinstance(value, QgsMapLayer):
        return value
    if not isinstance(value, str) or not value:
        return None
    layer = context.takeResultLayer(value)
    if layer is not None:
        return layer
    layer = context.getMapLayer(value)
    if layer is not None:
        return layer
    if os.path.exists(value.split("|")[0]):
        vec = QgsVectorLayer(value, name, "ogr")
        if vec.isValid():
            return vec
        ras = QgsRasterLayer(value, name)
        if ras.isValid():
            return ras
    return None


# Herramientas de Owen que hacen lo que suele buscarse con un id de algoritmo inventado.
_TOOL_HINTS = (("triang", "triangulate (red de triángulos) o interpolate con method='tin' (ráster TIN)"),
               ("tin", "interpolate con method='tin'"), ("interpol", "interpolate (tin o idw)"),
               ("idw", "interpolate con method='idw'"), ("buffer", "buffer_layer"), ("clip", "clip_layer"),
               ("contour", "contours"), ("slope", "slope"), ("hillshade", "hillshade"),
               ("basin", "delineate_watersheds"), ("watershed", "delineate_watersheds"),
               ("catchment", "delineate_watersheds"), ("cuenca", "delineate_watersheds"),
               ("stream", "delineate_watersheds (red de drenaje)"), ("topolog", "fix_topology"),
               ("fixgeom", "fix_topology (o native:fixgeometries)"), ("excel", "add_points_from_table"),
               ("xlsx", "add_points_from_table"), ("join", "join_table / spatial_join"))


def _unknown(algorithm):
    """Mensaje para un algoritmo que no existe, con los más parecidos y la herramienta de Owen equivalente."""
    import difflib
    alg = str(algorithm or "")
    key = alg.split(":")[-1].lower()
    ids = [a.id() for a in _registry().algorithms() if not _blocked(a.id())]
    near = difflib.get_close_matches(alg.lower(), ids, n=3, cutoff=0.5)
    near += [i for i in ids if key and len(key) > 3 and key[:5] in i.lower() and i not in near][:3]
    msg = "No existe el algoritmo '%s'." % alg
    tool = next((t for k, t in _TOOL_HINTS if k in key), None)
    if tool:
        msg += " Usa la herramienta %s." % tool
    if near:
        msg += " Parecidos: %s." % ", ".join(near[:4])
    return msg + " También puedes usar search_algorithms."


def register(qtools):
    reg = qtools.registry

    @reg.tool("search_algorithms",
              "Busca algoritmos de Processing (cientos: vector, ráster, GDAL, GRASS…) por palabras en español o inglés.",
              [Param("query", "string", "p. ej. 'buffer', 'pendiente', 'unir atributos', 'voronoi'"),
               Param("limit", "integer", "máximo", required=False, default=12)])
    def search_algorithms(query, limit=12):
        from ..core.gis_knowledge import search_boost
        q = normalize(query)
        words = q.split()
        boosted = search_boost(query)
        scored = []
        for alg in _registry().algorithms():
            if _blocked(alg.id()):
                continue
            hay = normalize("%s %s %s %s" % (alg.id(), alg.displayName(), alg.group(), " ".join(alg.tags())))
            hits = sum(1 for w in words if w in hay)
            score = hits + similarity(q, alg.displayName())
            if alg.id() in boosted or alg.id().replace("qgis:", "native:") in boosted:
                score += 5  # sinónimo en español reconocido
            if hits or score >= 0.75:
                scored.append((score, alg))
        scored.sort(key=lambda x: -x[0])
        return {"algorithms": [{"id": a.id(), "name": a.displayName(), "group": a.group()}
                               for _s, a in scored[:max(1, min(limit or 12, 30))]]}

    @reg.tool("describe_algorithm", "Parámetros y salidas de un algoritmo de Processing antes de ejecutarlo.",
              [Param("algorithm", "string", "id, p. ej. native:buffer")])
    def describe_algorithm(algorithm):
        alg = _registry().algorithmById(algorithm)
        if alg is None:
            raise ToolError(_unknown(algorithm))
        return {"id": alg.id(), "name": alg.displayName(), "help": (alg.shortHelpString() or "")[:400],
                "parameters": [_param_info(p) for p in alg.parameterDefinitions()],
                "outputs": [o.name() for o in alg.outputDefinitions()]}

    @reg.tool("run_processing",
              "Ejecuta cualquier algoritmo de Processing. Las capas se indican por nombre o id; "
              "las salidas siempre se crean como capas temporales NUEVAS (no se modifica nada existente). "
              "Si no conoces los parámetros, usa antes describe_algorithm.",
              [Param("algorithm", "string", "id del algoritmo"),
               Param("parameters", "object", "parámetros {NOMBRE: valor}"),
               Param("output_name", "string", "nombre de la capa resultante", required=False)],
              risk=RISK_EDIT, aliases={"name": "algorithm", "id": "algorithm", "alg": "algorithm",
                                       "inputs": "parameters", "params": "parameters", "args": "parameters",
                                       "output": "output_name"})
    def run_processing(algorithm, parameters, output_name=None):
        from . import background
        alg = None
        for candidate in (algorithm, algorithm.replace("qgis:", "native:"), algorithm.replace("native:", "qgis:")):
            alg = _registry().algorithmById(candidate)
            if alg is not None:
                break
        if alg is None:
            raise ToolError(_unknown(algorithm))
        if _blocked(alg.id()):
            raise ToolError("Por seguridad no ejecuto '%s' (modifica datos en su lugar o usa la red)." % alg.id())
        defs = {p.name(): p for p in alg.parameterDefinitions()}
        upper = {k.upper(): k for k in defs}
        params = {}
        for key, value in dict(parameters).items():
            name = key if key in defs else upper.get(key.upper())
            if name is None:
                raise ToolError("'%s' no es parámetro de %s. Válidos: %s" % (key, alg.id(), ", ".join(defs)))
            ptype = defs[name].type().lower()
            if isinstance(value, str) and any(t in ptype for t in _LAYER_TYPES) and ptype != _MULTI:
                value = qtools.resolve_layer(value)
            elif ptype == _MULTI and isinstance(value, list):
                value = [qtools.resolve_layer(v) if isinstance(v, str) else v for v in value]
            params[name] = value
        destinations = [p.name() for p in alg.destinationParameterDefinitions()]
        for name in destinations:
            if name in params and params[name] is None:   # salida opcional que no se quiere
                del params[name]
                continue
            params[name] = "TEMPORARY_OUTPUT"
        context = QgsProcessingContext()
        context.setProject(QgsProject.instance())
        ok, msg = alg.checkParameterValues(params, context)
        if not ok:
            raise ToolError("Parámetros inválidos para %s: %s" % (alg.id(), msg))
        feedback = QgsProcessingFeedback()
        try:
            result = background.run_algorithm(alg, params, context, feedback)
        except background.Cancelled:
            raise ToolError("Detenido por el usuario: %s no terminó y no se creó ninguna capa." % alg.displayName())
        except Exception as exc:  # noqa: BLE001
            raise ToolError("Processing falló: %s" % exc)
        created, values = [], {}
        for key, value in result.items():
            layer = _as_layer(value, context, output_name or alg.displayName())
            if layer is not None and layer.isValid():
                if QgsProject.instance().mapLayer(layer.id()) is None:
                    base = output_name or alg.displayName()
                    layer.setName(base if not created else "%s (%s)" % (base, key))
                    QgsProject.instance().addMapLayer(layer)
                    qtools.mark_result(layer)
                    lid = layer.id()
                    qtools._push_undo("capa '%s'" % layer.name(),
                                      lambda lid=lid: QgsProject.instance().removeMapLayer(lid))
                created.append(layer.name())
            elif isinstance(value, (int, float, str)) and key not in destinations:
                values[key] = value
        if not created and not values:
            raise ToolError("El algoritmo terminó sin producir resultados.")
        msg = "Ejecuté %s." % alg.displayName()
        if created:
            msg += " Capas nuevas: %s." % ", ".join(created)
        return {"message": msg, "layers": created, "values": values}

    return reg
