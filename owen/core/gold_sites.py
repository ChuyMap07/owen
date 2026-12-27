"""Dónde se parece la geología a la de los sitios con oro ya conocidos: un modelo de tres pesos, aprendido de las cartas del SGM.

Sin QGIS: sólo Python y numpy. De dónde sale (27-dic-2026) y qué NO dice:
- se compararon los sitios marcados «Au» en 56 cartas geológico-mineras 1:50 000 con el resto de la roca de su misma carta. Aquí sólo quedan los
  tres pesos (`WEIGHTS`); los sitios y las cartas no vienen en el complemento. Los guiones están en `training/oro/`;
- se probó siempre en cartas a más de 60 km de las usadas para aprender (`TESTED`). Un bosque aleatorio con más datos no acertó más;
- ordena la roca DENTRO de una zona. No es una probabilidad, no sirve para comparar dos zonas y no confirma que haya oro;
- en las minas grandes no se vio una mejora clara, y donde el relleno tapa la roca (Peñasquito) falla: por eso el relleno no se califica;
- el SGM dibuja con más detalle donde ya hay minas, así que parte del acierto puede venir de ahí.
"""

import re

from .prospecting import FAULT, is_intrusive
from .text import normalize

CELL = 100.0                    # metros: el tamaño con que se aprendió
SMOOTH = 9                      # celdas: los sitios de las cartas están corridos unos cientos de metros
WINDOW = 31                     # celdas: 3 km para contar contactos
REACH = {"intrusivo": 2000.0, "falla": 1000.0}
FEATURES = ("intrusivo", "contactos", "falla")
WEIGHTS = {"intrusivo": 0.397, "contactos": 0.374, "falla": 0.362}
MEAN = {"intrusivo": 0.394, "contactos": 0.255, "falla": 0.499}
SPREAD = {"intrusivo": 0.372, "contactos": 0.139, "falla": 0.280}
# prueba en cartas no vistas: parte de los sitios que cae en el 20 % mejor calificado, y en cuántas cartas no pasó de lo que da el azar
TESTED = {"charts": 56, "sites": 1297, "best20": 45, "failed": 9, "auc": 0.704}

NOTHING, COVER, INTRUSIVE, ROCK = 0, 1, 2, 3
_WATER = re.compile(r"^(?:h2o|agua|cuerpo de agua|presa|laguna?|lago)\b")
_LOOSE = re.compile(r"\b(?:aluvi\w*|coluvi\w*|eolic\w*|palustre|lacustre|litoral|residual|talud|caliche|suelos?|gravas?|arenas?|limos?)\b")
_CLASTIC = re.compile(r"\b(?:conglomerad\w*|arenisc\w*|lutit\w*|limolit\w*|gravas?|arenas?)\b")
_VOLCANIC = re.compile(r"\b(?:basalt\w*|andesit\w*|riolit\w*|dacit\w*|traquit\w*|toba\w*|ignimbrit\w*|brecha volcanic\w*)\b")
_QUATERNARY = re.compile(r"^[QO](?:ho|pt|$|[a-z]{2}\b)")          # «Opt» y «Oho» son «Qpt» y «Qho» mal leídas


def kind(key, description):
    """Qué es una unidad de la carta: relleno que tapa la roca, intrusivo, otra roca o nada (agua)."""
    key, n = str(key or "").strip(), normalize(str(description or ""))
    if _WATER.search(n) or key == "H2O":
        return NOTHING
    if is_intrusive(description, key):
        return INTRUSIVE
    volcanic = _VOLCANIC.search(n)
    if not (volcanic and volcanic.start() == 0):
        if _QUATERNARY.search(key) or _LOOSE.search(n):
            return COVER
        clastic = _CLASTIC.search(n)
        if key[:1] == "T" and key[:2] != "TR" and clastic and not (volcanic and volcanic.start() < clastic.start()):
            return COVER                                                # conglomerados y areniscas terciarios: rellenan las cuencas
    return ROCK if key or n else NOTHING


def contacts(units, kinds):
    """Celdas donde se tocan dos unidades de roca distintas. El borde con el relleno no cuenta: ahí la carta sólo dice dónde empieza a taparse."""
    import numpy as np
    rock = kinds >= INTRUSIVE
    out = np.zeros(units.shape, bool)
    out[:, 1:] |= (units[:, 1:] != units[:, :-1]) & rock[:, 1:] & rock[:, :-1]
    out[1:] |= (units[1:] != units[:-1]) & rock[1:] & rock[:-1]
    return out


def average(a, size, ok=None):
    """Promedio en un cuadro de `size` celdas. Con `ok`, sólo de las celdas válidas."""
    import numpy as np

    def total(v):
        half = size // 2
        s = np.pad(np.asarray(v, "float64"), ((half + 1, half), (half + 1, half))).cumsum(0).cumsum(1)
        return s[size:, size:] - s[:-size, size:] - s[size:, :-size] + s[:-size, :-size]
    valid = np.ones(a.shape, bool) if ok is None else ok
    return total(np.where(valid, a, 0)) / np.maximum(total(valid), 1)


def features(kinds, touch, to_intrusive, to_fault):
    """Las tres medidas del modelo, de 0 a 1, en cada celda. Las distancias van en metros; None = no hay nada de eso cerca."""
    import numpy as np
    near = {"intrusivo": to_intrusive, "falla": to_fault}
    out = {k: np.zeros(kinds.shape) if d is None else np.exp(-np.asarray(d, "float64") / REACH[k]) for k, d in near.items()}
    out["contactos"] = np.sqrt(average(touch, WINDOW, kinds > NOTHING))
    return {k: average(out[k], SMOOTH) for k in FEATURES}


def visible(kinds):
    """Celdas que se califican: roca en ellas y en la mayor parte de lo que las rodea."""
    return (kinds >= INTRUSIVE) & (average(kinds >= INTRUSIVE, SMOOTH) > 0.5)


def score(parts):
    """Suma con pesos. Sólo sirve para ordenar celdas de una misma zona."""
    return sum(WEIGHTS[k] * (parts[k] - MEAN[k]) / SPREAD[k] for k in FEATURES)
