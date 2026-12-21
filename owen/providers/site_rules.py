import re
from .course_layers import _plan


def site_intent(text, n, context=None):
    if re.search(r"\b(?:prioriz(?:a|ar)|compara|evalua|ordena|rank|prioritize|priorize|classer) "
                 r"(?:(?:los|las|mis|os|les|the) )?(?:sitios|ubicaciones|emplazamientos|sites|locais)\b|"
                 r"\bmejores? (?:sitios|zonas|ubicaciones|lugares) para (?:construir|instalar|ubicar|poner)\b", n):
        return _plan("Abro la evaluación de sitios. Elige puntos y criterios. Revisaremos las distancias "
                     "y las exclusiones antes de crear un mapa.", [{"tool": "open_site_planner", "args": {}}])
