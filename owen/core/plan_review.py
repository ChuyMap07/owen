"""Revisa un plan completo antes del primer efecto. No llama a las herramientas."""
import math
import re

from .i18n import tr
from .schema import Step
from .text import normalize
from ..tools.registry import ToolError


class Clarification(Exception):
    """Hace falta una decisión del usuario, no otro intento del modelo."""


_DISTANCE = re.compile(r"(?<![\w.,+-])(\d+(?:[.,]\d+)?)\s*(km|kilometros?|m|metros?)\b")
_BUFFER = re.compile(r"\b(?:buf+er|influencia)\b")
_LIMIT = "Indica la capa y una distancia en metros o kilómetros para el área de influencia."
_UNSAFE = "Revisa el SRC y los parámetros del buffer. Para medir en metros usa una capa en un SRC métrico local."
_FIXED = "Propongo medir en metros sobre una copia en UTM. La capa original está en grados y se conserva."


def _metrics(request):
    text = normalize(request)
    matches = _DISTANCE.findall(text)
    if not _BUFFER.search(text) or len(matches) != 1:
        return None
    value, unit = matches[0]
    # 1,000 y 1.000 pueden ser uno o mil. No decidir por el usuario.
    if re.search(r"[.,]\d{3}$", value) or re.search(r"\d\s+\d{3}\s*(?:k?m|metros?)\b", text):
        return None
    distance = float(value.replace(",", "."))
    meters = distance * (1000 if unit.startswith("k") else 1)
    return (distance, meters) if 0 < meters and math.isfinite(meters) else None


def _simple_buffer(step, request, tools, single, enabled):
    """Única sustitución automática propuesta. Nunca se ejecuta sin tarjeta de confirmación."""
    args = step.args
    if (step.tool != "run_processing" or args["algorithm"].strip().lower()
            not in ("native:buffer", "qgis:buffer")):
        return None
    raw = args["parameters"]
    params = {str(k).upper(): v for k, v in raw.items()}
    ref = params.get("INPUT")
    if not isinstance(ref, str) or not ref:
        raise Clarification(tr(_LIMIT))
    if ref.startswith("{paso-"):
        return None                                # la capa todavía no existe: pre_check la revisa al ejecutar
    try:
        layer = tools.resolve_layer(ref, vector=True)
        crs = layer.crs()
        if not crs.isValid():
            raise Clarification(tr(_UNSAFE))
        if not crs.isGeographic():
            return None
        extent = layer.extent()
        region = (crs.authid() == "EPSG:4326" and not extent.isNull()
                  and -80 <= extent.yMinimum() <= extent.yMaximum() <= 84
                  and -180 <= extent.xMinimum() <= extent.xMaximum() < 180
                  and (extent.xMinimum() + 180) // 6 == (extent.xMaximum() + 180) // 6
                  and (extent.yMinimum() >= 0 or extent.yMaximum() <= 0))
        exact = ref == layer.id() or (ref == layer.name() and len(tools.project.mapLayersByName(ref)) == 1)
    except (ToolError, ValueError, AttributeError, RuntimeError):
        raise Clarification(tr(_UNSAFE))
    measures = _metrics(request)
    if not measures:
        raise Clarification(tr(_LIMIT))
    if (not single or not exact or not region or "buffer_layer" not in enabled or args.get("output_name")
            or len(params) != len(raw) or set(params) - {"INPUT", "DISTANCE", "DISSOLVE", "OUTPUT"}
            or params.get("OUTPUT", "TEMPORARY_OUTPUT") != "TEMPORARY_OUTPUT"
            or not isinstance(params.get("DISSOLVE", False), bool)
            or isinstance(params.get("DISTANCE"), bool)):
        raise Clarification(tr(_UNSAFE))
    try:
        distance = float(params.get("DISTANCE"))
    except (ValueError, TypeError, OverflowError):
        raise Clarification(tr(_LIMIT))
    if distance not in measures:
        raise Clarification(tr(_LIMIT))
    return Step("buffer_layer", {"layer": layer.id(), "distance": measures[1], "unit": "m",
                                 "dissolve": params.get("DISSOLVE", False)})


def review(request, steps, tools, enabled):
    """Normaliza alias y tipos, sin añadir argumentos opcionales vacíos al historial."""
    from .procedures import TOKEN, refs
    checked = []
    notice = ""
    for i, raw in enumerate(steps, 1):
        if raw.tool not in enabled:
            raise ToolError(tr("La herramienta del paso %d no está habilitada.") % i)
        try:
            args = tools.registry.get(raw.tool).validate(raw.args)
            if any(isinstance(v, float) and not math.isfinite(v) for v in args.values()):
                raise ToolError(tr("Usa valores numéricos finitos."))
            step = Step(raw.tool, {k: v for k, v in args.items() if v is not None})
            fixed = _simple_buffer(step, request, tools, len(steps) == 1, enabled)
            if fixed:
                tools.registry.get(fixed.tool).validate(fixed.args)
                step = fixed
                notice = tr(_FIXED)
        except ToolError as exc:
            raise ToolError(tr("Revisa el paso %d de %d. %s") % (i, len(steps), exc)) from exc
        for key, ref in refs(step.args):
            m = TOKEN.fullmatch(ref)
            if m and (not 0 < int(m[1]) < i or (m[2] and int(m[2]) < 1)):
                raise ToolError("El paso %d requiere una salida inexistente. Usa un paso anterior y numera desde 1." % i)
        if step.tool == "ndvi" and not any(TOKEN.fullmatch(v) for _, v in refs(step.args)):
            for key in ("nir", "red"):
                source = step.args.get(key) or step.args.get("nir")
                if not source or "@" in source:
                    continue
                try:
                    layer = tools.resolve_layer(source)
                except (ToolError, AttributeError):
                    continue
                band = step.args.get(key + "_band", 1)
                if hasattr(layer, "bandCount") and not 1 <= band <= layer.bandCount():
                    raise Clarification("La imagen tiene %d bandas y se pidió la %d. ¿Qué banda corresponde a %s?" %
                                        (layer.bandCount(), band, key))
        checked.append(step)
    return checked, notice
