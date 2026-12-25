"""Esquemas de color por partes, como el editor de ArcGIS Pro, guardados como rampas nativas de QGIS.

Una parte es ``{"kind", "colors", "weight", "space", "positions"}``: continua (mezcla sus colores, a distancias
iguales o en ``positions``) o discreta (un bloque igual por color). QGIS solo mezcla en RGB en todas sus versiones, así que HSV y Lab se muestrean.
"""

from qgis.PyQt.QtGui import QColor

from .cim import lab_to_rgb
from .cim_ramps import JUMP, gradient_from_stops, join_parts, polar_stops
from .ramps import ramp_stops
from ..i18n import tr

CONTINUOUS, DISCRETE = "continuous", "discrete"
RGB, HSV, HSV_CW, HSV_CCW, LAB = "rgb", "hsv", "hsv_cw", "hsv_ccw", "lab"
KINDS = {CONTINUOUS: tr("Continua"), DISCRETE: tr("Discreta")}
SPACES = {
    RGB: "RGB",
    LAB: "CIE Lab",
    HSV: tr("HSV, camino corto"),
    HSV_CW: tr("HSV, sentido horario"),
    HSV_CCW: tr("HSV, sentido antihorario"),
}
_DIRECTIONS = {HSV: None, HSV_CW: "Clockwise", HSV_CCW: "Counterclockwise"}
LAB_STEPS = 8


def new_part(colors, kind=CONTINUOUS, weight=1.0, space=RGB):
    return {"kind": kind, "colors": [QColor(c) for c in colors], "weight": float(weight), "space": space}


def rgb_to_lab(color):
    """Color → (L, a, b), inverso de :func:`cim.lab_to_rgb` (D65)."""

    def linear(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    def f(t):
        return t ** (1 / 3) if t > 0.008856 else 7.787 * t + 16 / 116.0

    r, g, b = linear(color.redF()), linear(color.greenF()), linear(color.blueF())
    x = f((0.4124 * r + 0.3576 * g + 0.1805 * b) / 0.95047)
    y = f(0.2126 * r + 0.7152 * g + 0.0722 * b)
    z = f((0.0193 * r + 0.1192 * g + 0.9505 * b) / 1.08883)
    return 116 * y - 16, 500 * (x - y), 200 * (y - z)


def _lab_stops(start, end):
    first, last = rgb_to_lab(start), rgb_to_lab(end)
    stops = [(0.0, QColor(start))]
    for step in range(1, LAB_STEPS):
        t = step / LAB_STEPS
        color = QColor(*lab_to_rgb(*(a + (b - a) * t for a, b in zip(first, last))))
        color.setAlphaF(start.alphaF() + (end.alphaF() - start.alphaF()) * t)
        stops.append((t, color))
    return stops + [(1.0, QColor(end))]


def part_stops(part):
    """Paradas (0 a 1) de una parte."""
    colors = part["colors"]
    if not colors:
        raise ValueError(tr("Cada parte necesita al menos un color."))
    if part["kind"] == DISCRETE or len(colors) == 1:
        blocks = [[(0.0, c), (1.0, c)] for c in colors]
        return join_parts(blocks, [1.0] * len(blocks))
    space = part["space"]
    segments = []
    for start, end in zip(colors, colors[1:]):
        if space == LAB:
            segments.append(_lab_stops(start, end))
        elif space in _DIRECTIONS:
            segments.append(polar_stops(start, end, _DIRECTIONS[space]))
        else:
            segments.append([(0.0, start), (1.0, end)])
    places = positions(part)
    return join_parts(segments, [end - start for start, end in zip(places, places[1:])])


def build_ramp(parts):
    """Rampa de QGIS con todas las partes; cada una ocupa lo que diga su peso."""
    parts = [part for part in parts if part["weight"] > 0]
    if not parts:
        raise ValueError(tr("Agrega al menos una parte con peso mayor que cero."))
    return gradient_from_stops(join_parts([part_stops(p) for p in parts], [p["weight"] for p in parts]))


def positions(part):
    """Posición (0 a 1) de cada color de una parte continua; sin ``positions`` van a distancias iguales."""
    count = len(part["colors"])
    own = part.get("positions")
    return list(own) if own and len(own) == count else [i / (count - 1) for i in range(count)] if count > 1 else [0.0]


def move_color(part, index, position):
    """Cambia la posición de un color sin pasar a sus vecinos. Los extremos se quedan en 0 y 1."""
    places = positions(part)
    if not 0 < index < len(places) - 1:
        raise ValueError(tr("El primer color va siempre en 0 % y el último en 100 %."))
    places[index] = max(places[index - 1] + 2 * JUMP, min(places[index + 1] - 2 * JUMP, float(position)))
    part["positions"] = places


def insert_color(part, index, color):
    """Agrega un color después de ``index``, a la mitad del tramo; después del último, este se recorre."""
    places = positions(part)
    custom = bool(part.get("positions"))
    if index >= len(places) - 1:
        before = places[-2] if len(places) > 1 else 0.0
        places = places[:-1] + [(before + 1) / 2 if len(places) > 1 else 0.0, 1.0]
        index = len(part["colors"]) - 1
    else:
        places.insert(index + 1, (places[index] + places[index + 1]) / 2)
    part["colors"].insert(index + 1, QColor(color))
    part["positions"] = places if custom else None


def remove_color(part, index):
    places = positions(part)
    del part["colors"][index], places[index]
    if part.get("positions"):
        if len(places) > 1:
            places[0], places[-1] = 0.0, 1.0
        part["positions"] = places if len(places) > 2 else None


def _even(places):
    return all(abs(at - i / (len(places) - 1)) < 5 * JUMP for i, at in enumerate(places))


def parts_from_ramp(ramp):
    """Partes que reproducen una rampa: una parte continua por tramo sin cortes; los bloques planos son discretos."""
    parts = []
    joined = False
    stops = ramp_stops(ramp)
    for (at, color), (next_at, next_color) in zip(stops, stops[1:]):
        width = next_at - at
        if width <= 2 * JUMP:
            joined = False
            continue
        last = parts[-1] if parts else None
        if color == next_color:
            if last and last["kind"] == DISCRETE and abs(last["step"] - width) < 5 * JUMP:
                last["colors"].append(QColor(color))
                last["weight"] += width
            else:
                parts.append(dict(new_part([color], DISCRETE, width), step=width))
        elif joined and last and last["kind"] == CONTINUOUS:
            last["colors"].append(QColor(next_color))
            last["weight"] += width
            last["ends"].append(last["weight"])
        else:
            parts.append(dict(new_part([color, next_color], CONTINUOUS, width), step=width, ends=[0.0, width]))
        joined = True
    for part in parts:
        part.pop("step")
        ends = [end / part["weight"] for end in part.pop("ends", [])]
        if len(ends) > 2 and not _even(ends):
            part["positions"] = ends[:-1] + [1.0]
        part["weight"] = round(part["weight"] * 100, 1)
    return parts


def reverse_parts(parts):
    swap = {HSV_CW: HSV_CCW, HSV_CCW: HSV_CW}
    return [
        dict(
            p,
            colors=[QColor(c) for c in reversed(p["colors"])],
            space=swap.get(p["space"], p["space"]),
            positions=[1 - at for at in reversed(p["positions"])] if p.get("positions") else None,
        )
        for p in reversed(parts)
    ]


def rotate_cells(colors, count):
    """Gira 90° una cuadrícula bivariada ``{(x, y): color}`` (en el sentido de las agujas del reloj)."""
    return {(y, count - 1 - x): color for (x, y), color in colors.items()}
