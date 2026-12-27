"""Punto de reanudación efímero. Sólo se conserva mientras la conversación sigue abierta."""

from copy import deepcopy
from dataclasses import dataclass

from .i18n import tr

# Un paso fallido puede haber dejado efectos parciales. Sólo se repiten consultas locales conocidas.
_READ = {"verify_result", "list_layers", "inspect_layer", "crs_report", "count_features", "field_statistics",
         "measure_features", "raster_statistics", "summarize_by_field", "query_features"}
# Pasos aún sin iniciar. Se vuelven a mostrar al usuario, incluso si son sólo de lectura.
_LOCAL = _READ | {"comparison_layout", "ndvi_trend", "buffer_layer", "clip_layer", "reproject_layer", "slope", "hillshade", "aspect",
                  "extract_to_new_layer", "extract_by_location",
                  "contours", "drainage_density", "landuse_stats", "near_features", "set_layer_color",
                  "set_layer_visibility", "manage_map", "send_layers_to_map", "create_maps_layout", "organize_layers", "thematic_maps"}
_CHANGED = "Cambió el proyecto o la capa activa. Solicita un plan nuevo para revisar las entradas."
_UNAVAILABLE = "Hay pasos pendientes que ya no están disponibles. Solicita un plan nuevo."


def project_state(tools):
    """Metadatos ligeros, sin abrir conexiones, contar entidades ni guardar URI."""
    project = tools.project
    active = tools.iface.activeLayer() if tools.iface is not None else None
    layers = []
    for lid, layer in project.mapLayers().items():
        selected = getattr(layer, "selectedFeatureCount", lambda: 0)()
        subset = getattr(layer, "subsetString", lambda: "")()
        layers.append((lid, layer.name(), layer.crs().authid(), layer.isValid(), selected,
                       hash(subset), hash(layer.source())))
    return (hash(project.fileName()), project.crs().authid(), active.id() if active else None,
            tuple(sorted(layers)), tuple(tools.result_order))


@dataclass(frozen=True)
class Checkpoint:
    done: int
    total: int
    remaining: tuple
    state: tuple

    def problem(self, tools, enabled):
        try:
            if project_state(tools) != self.state:
                return tr(_CHANGED)
        except (AttributeError, RuntimeError, TypeError):
            return tr(_CHANGED)
        if any(s.tool not in enabled or s.tool not in _LOCAL for s in self.remaining):
            return tr(_UNAVAILABLE)
        return ""


def checkpoint(ex, tools):
    """Exige un prefijo exitoso. No se adivina el resultado de un paso que pudo escribir."""
    steps = ex["steps"]
    results = ex["results"]
    if ex.get("warning") or len(results) > len(steps):
        return None
    done = 0
    for i, row in enumerate(results):
        if row.get("tool") != steps[i].tool:
            return None
        if row.get("ok") is not True:
            if i != len(results) - 1 or steps[i].tool not in _READ:
                return None
            if tools.registry.risk_of(steps[i].tool) != "read":
                return None
            break
        done += 1
    offset = ex.get("offset", 0)
    todo = steps[done:]
    if not todo or any(s.tool not in _LOCAL for s in todo):
        return None
    try:
        state = project_state(tools)
    except (AttributeError, RuntimeError, TypeError):
        return None
    return Checkpoint(offset + done, offset + len(steps), tuple(deepcopy(todo)), state)
