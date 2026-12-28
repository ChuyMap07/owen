"""Dónde se parece la geología a la de los sitios con oro ya conocidos: un modelo de tres pesos, aprendido de las cartas del SGM.

Sin QGIS: sólo Python y numpy. De dónde sale (27-dic-2026) y qué NO dice:
- se compararon los sitios marcados «Au» en 56 cartas geológico-mineras 1:50 000 con el resto de la roca de su misma carta. Aquí sólo quedan los
  tres pesos (`WEIGHTS`); los sitios y las cartas no vienen en el complemento. Los guiones están en `training/oro/`;
- se probó en cartas que nadie había usado (`TESTED`). Un bosque aleatorio con más datos no acertó más;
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
LEARNED = {"charts": 56, "sites": 1297}
# prueba en otras cartas, que nadie había usado, con cada sitio en el símbolo de su mina y sin contar las «fracturas»: parte de los sitios que cae
# en el 20 % mejor calificado (media por carta), y en cuántas cartas no pasó de lo que da el azar
# es la prueba única del 28-dic-2026 (`training/oro/INFORME.md`); antes, en 59 cartas, había dado 53 % y 8
TESTED = {"charts": 212, "sites": 2928, "best20": 48, "failed": 37, "auc": 0.712}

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


def is_fault(name):
    """¿La línea de la carta es una falla? Las «fracturas» no cuentan: Owen llama así a todo trazo recto y corto sin símbolo, y muchos son el rumbo que
    el SGM dibuja encima de la veta de una mina ya conocida. Contarlas era darle al modelo parte de la respuesta."""
    name = normalize(str(name or ""))
    return bool(FAULT.match(name)) and name != "fractura"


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


def contrast(scores, ok):
    """¿El puntaje distingue unas celdas de otras? En un mapa constante no hay por dónde empezar."""
    return bool(ok.any()) and float(scores[ok].max() - scores[ok].min()) > 1e-6


def visits(value, allowed, place, count, gap, reach):
    """Dónde ir: [(fila, columna)]. Cada punto es el que más terreno alto añade a `reach` metros o menos, sin contar el que ya cubren los elegidos.

    value = cuánto vale cada celda de terreno alto (0 fuera de él), allowed = celdas donde se puede proponer, place = puntaje, que decide los empates.
    Siempre a `gap` metros o más entre puntos. Se detiene cuando ya no hay nada que añadir."""
    import numpy as np
    n = int(reach // CELL)
    disc = [(i, j) for i in range(-n, n + 1) for j in range(-n, n + 1) if (i * i + j * j) * CELL * CELL <= reach * reach]
    left, free = np.pad(np.asarray(value, "float64"), n), np.array(allowed, bool)
    h, w = free.shape
    rows, cols = np.ogrid[:h, :w]
    out = []
    while len(out) < count and free.any():
        gain = sum(left[n + i:n + i + h, n + j:n + j + w] for i, j in disc)
        gain = np.where(free, gain + 1e-6 * place, -1)
        r, c = np.unravel_index(int(np.argmax(gain)), gain.shape)
        if gain[r, c] < 1e-3:
            break
        out.append((int(r), int(c)))
        for i, j in disc:
            left[n + r + i, n + c + j] = 0
        free &= (rows - r) ** 2 + (cols - c) ** 2 >= (gap / CELL) ** 2
    return out
