"""Comprobaciones de sentido común sobre los planes del modelo (antes de ejecutarlos).

Si un plan contradice la petición, se devuelve el motivo y el modelo lo corrige.
"""

import re

from .text import normalize

_WHOLE_LAYER = re.compile(r"\b(?:capa|capas|todo|toda|todos|todas|completa|completo)\b")


def check_steps(request, steps):
    """Devuelve un mensaje de corrección o None si el plan es razonable."""
    req = normalize(request)
    for step in steps:
        if step.tool == "set_layer_color" and not _WHOLE_LAYER.search(req):
            return ("set_layer_color pinta TODA la capa, pero el usuario pidió un lugar o entidad concreta. "
                    "Usa find_features para localizarla y luego color_features con field y values.")
        if step.tool == "clear_layer_filter" and "filtro" not in req:
            return "El usuario no pidió quitar un filtro."
    return None
