"""Dibujos a pluma propios (montañas, cerros y árboles) generados como SVG con trazo tembloroso.

Se incrustan en el símbolo (``base64:``) y aceptan color de relleno y de trazo. No parten de imágenes de terceros.
"""

import base64
from functools import lru_cache

import numpy as np

VARIANTS = 4
MOUNTAIN, HILL, TREE = "montana", "cerro", "arbol"


def _stroke(random, points, wobble=1.1, steps=7):
    """Línea quebrada → trazo tembloroso (lista de puntos)."""
    result = [np.array(points[0], dtype=float)]
    for start, end in zip(points[:-1], points[1:]):
        start, end = np.array(start, dtype=float), np.array(end, dtype=float)
        for step in range(1, steps + 1):
            result.append(start + (end - start) * step / steps + random.normal(0, wobble, 2) * (step < steps))
    return result


def _path(points, fill=False, width=2.2, close=False):
    data = "M" + " L".join("%.1f %.1f" % tuple(p) for p in points) + (" Z" if close else "")
    paint = 'fill="param(fill)" fill-opacity="param(fill-opacity)"' if fill else 'fill="none"'
    line = 'stroke="none"' if width == 0 else (
        'stroke="param(outline)" stroke-width="%.1f" stroke-linecap="round" stroke-linejoin="round"' % width)
    return '<path d="%s" %s %s/>' % (data, paint, line)


def _mountain(random):
    peak = (50 + random.uniform(-9, 9), 12 + random.uniform(-4, 6))
    left, right = (4, 92), (96, 92)
    ridge = [left, (24 + random.uniform(-4, 4), 56 + random.uniform(-6, 6)), peak,
             (74 + random.uniform(-4, 4), 50 + random.uniform(-6, 6)), right]
    outline = _stroke(random, ridge)
    parts = [_path(outline, fill=True, width=0, close=True), _path(outline)]
    # arista central y sombra a la derecha con rayas cuesta abajo
    spine = _stroke(random, [peak, (peak[0] + 7, 38), (peak[0] - 1, 58), (peak[0] + 8, 80)], 1.3)
    parts.append(_path(spine, width=1.6))
    for step in np.linspace(0.12, 0.88, 9):
        x = peak[0] + 5 + (right[0] - peak[0] - 8) * step
        top = np.interp(x, [p[0] for p in ridge], [p[1] for p in ridge]) + 4
        length = (88 - top) * random.uniform(0.35, 0.75)
        parts.append(_path(_stroke(random, [(x, top), (x + 4, top + length)], 0.6, 4), width=1.4))
    return parts


def _hill(random):
    angles = np.linspace(np.pi, 0, 15)
    height = random.uniform(34, 46)
    dome = [(50 + 44 * np.cos(a) + random.normal(0, 0.6), 88 - height * np.sin(a) + random.normal(0, 0.8)) for a in angles]
    parts = [_path(dome, fill=True, width=0, close=True), _path(dome)]
    for index in range(6):
        x = 58 + index * 5.5
        top = 88 - height * np.sqrt(max(0.0, 1 - ((x - 50) / 44) ** 2)) + 4
        parts.append(_path(_stroke(random, [(x, top), (x + 3, top + (86 - top) * random.uniform(0.3, 0.6))], 0.5, 3), width=1.4))
    return parts


def _tree(random):
    lobes, crown = 9, []
    for angle in np.linspace(0, 2 * np.pi, lobes * 4, endpoint=False):
        radius = 27 + 3.5 * np.sin(lobes * angle) + random.normal(0, 1)
        crown.append((50 + radius * np.cos(angle), 40 + radius * 1.05 * np.sin(angle)))
    parts = [_path(_stroke(random, [(47, 66), (46, 92)], 0.6, 3)), _path(_stroke(random, [(54, 66), (55, 92)], 0.6, 3)),
             _path(crown, fill=True, close=True)]
    for index in range(4):
        x, y = 56 + 4.5 * index, 34 + 5 * index
        parts.append(_path(_stroke(random, [(x, y), (x + 3, y + 10)], 0.7, 3), width=1.4))
    return parts


@lru_cache(maxsize=16)
def drawing(kind, variant=0):
    """Dibujo como ``base64:…``."""
    builder = {MOUNTAIN: _mountain, HILL: _hill, TREE: _tree}[kind]
    parts = builder(np.random.default_rng(100 * variant + len(kind)))
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">%s</svg>' % "".join(parts)
    return "base64:" + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def variants(kind):
    return [drawing(kind, index) for index in range(VARIANTS)]
