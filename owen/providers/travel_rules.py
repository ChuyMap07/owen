"""Intervalos explícitos de viaje sobre una red de calles."""
import re
from .course_rules import _ask, _layers, _named, _plan
from ..core.text import normalize


def travel_intent(text, n, context=None):
    m = re.search(r"\b(\d+(?:(?:\s*,\s*|\s+y\s+)\d+)*)\s*min(?:uto)?s?\b", n)
    if not re.search(r"\bisocronas?\b", n) and not (m and re.search(
            r"\b(?:caminando|a pie|en (?:auto|coche|carro)|traslado|alcanzable)\b", n)):
        return None
    points = _layers(context, "point")
    lines = _layers(context, "line")
    points = _named(n, points) or points
    lines = _named(n, lines) or [l for l in lines if re.search("calle|camino|carretera|vial|street|highway",
                                                              normalize(l["name"]))]
    if not m or len(lines) != 1 or len(points) != 1:
        return _ask("¿Qué capa de puntos, red de calles e intervalos en minutos quieres usar?")
    mode = "auto" if re.search(r"\b(?:auto|carro|coche|conduciendo)\b", n) else "pie"
    args = dict(point=points[0]["id"], network=lines[0]["id"], minutes=list(map(int, re.findall(r"\d+", m[1]))),
                mode=mode)
    return _plan("Calculo corredores por las calles a velocidad constante, sin tráfico.",
                 [{"tool": "travel_time_area", "args": args}])
