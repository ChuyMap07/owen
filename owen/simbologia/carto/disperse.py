"""Dispersar marcadores que se enciman o quedan más cerca que la separación mínima."""

import math
import random

from qgis.core import QgsGeometry, QgsRectangle

from .geometry import Groups, Index
from ..i18n import tr

EXPANDED, RANDOM, SQUARES, RINGS = "expanded", "random", "squares", "rings"
SQUARE, RING, CROSS, X_CROSS, COLUMN, ROW = "square", "ring", "cross", "x_cross", "column", "row"
PATTERNS = (EXPANDED, RANDOM, SQUARES, RINGS, SQUARE, RING, CROSS, X_CROSS, COLUMN, ROW)


def group_boxes(boxes, spacing):
    """Grupos de dos o más rectángulos ``(x, y, ancho, alto)`` que se tocan o están a menos de ``spacing``."""
    shapes = [QgsGeometry.fromRect(QgsRectangle(x - w / 2, y - h / 2, x + w / 2, y + h / 2)) for x, y, w, h in boxes]
    index, groups = Index(shapes), Groups(len(boxes))
    for first, shape in enumerate(shapes):
        for second in index.near(shape, spacing):
            if second > first and _gap(boxes[first], boxes[second]) < spacing:
                groups.join(first, second)
    return [group for group in groups.all() if len(group) > 1]


def _gap(a, b):
    """Espacio libre entre dos rectángulos; negativo si se enciman."""
    return max(abs(a[0] - b[0]) - (a[2] + b[2]) / 2, abs(a[1] - b[1]) - (a[3] + b[3]) / 2)


def _slots(pattern, count, size, spacing):
    """Lugares del patrón alrededor de (0, 0), en el orden en que los llena ArcGIS Pro (medido en 3.4).

    ``size``: lado del símbolo más grande del grupo. Empiezan al este (o abajo a la derecha) y van contra el reloj.
    """
    step = size + spacing
    if pattern == ROW:
        return [((i - (count - 1) / 2) * step, 0.0) for i in range(count)]
    if pattern == COLUMN:
        return [(0.0, ((count - 1) / 2 - i) * step) for i in range(count)]
    if pattern == RING:
        return _circle(count, _ring_radius(count, size, step))
    if pattern == SQUARE:
        return _on_square(count, math.ceil(count / 4) * step / 2)
    if pattern in (CROSS, X_CROSS):
        return _cross(count, size, spacing, pattern == X_CROSS)
    # Anillos o cuadros concéntricos: 6 (u 8) en el primero. Un símbolo que sobraría solo se queda en el anterior.
    slots, turn = [], 1
    radius = _ring_radius(min(count, 6), size, step)
    while len(slots) < count:
        left = count - len(slots)
        capacity = 8 * turn if pattern == SQUARES else 6 if turn == 1 else int(2 * math.pi * radius / step)
        here = left if left <= capacity + 1 else capacity
        if pattern == RINGS:
            slots += _circle(here, max(radius, _ring_radius(here, size, step)))
            radius += step
        else:
            slots += _on_square(here, max(turn * step if count > 4 else 0.0, math.ceil(here / 4) * step / 2))
        turn += 1
    return slots


def _ring_radius(count, size, step):
    return max(count * step / (2 * math.pi), size / 2)


def _circle(count, radius):
    return [(radius * math.cos(2 * math.pi * i / count), radius * math.sin(2 * math.pi * i / count))
            for i in range(count)]


def _on_square(count, half):
    """``count`` lugares en un cuadrado: las esquinas y el resto repartido por lado (derecha, arriba, izquierda, abajo)."""
    if count == 1:
        return [(half, 0.0)]
    if count == 2:
        return [(half, 0.0), (-half, 0.0)]
    corners = [(half, -half), (half, half), (-half, half), (-half, -half)]
    if count == 3:
        return corners[:3]
    slots, (each, extra) = [], divmod(count, 4)
    for side, (x, y) in enumerate(corners):
        parts = each + (side < extra)
        ex, ey = corners[(side + 1) % 4]
        slots += [(x + (ex - x) * i / parts, y + (ey - y) * i / parts) for i in range(parts)]
    return slots


def _cross(count, size, spacing, diagonal):
    """Brazos de la cruz. Los factores 0.8, 0.9 y (2 + √2) / 4 se midieron en ArcGIS Pro 3.4."""
    step = size + spacing
    if count == 2:
        first, arms = step / 2, (0, 2)
    else:
        first, arms = max((0.8 if count == 3 else 0.9) * size, step / 2), (0, 1, 2, 3)
    if diagonal:
        step = math.sqrt(2) * ((2 + math.sqrt(2)) / 4 * size + spacing)
    slots = []
    for i in range(count):
        turn = arms[i % len(arms)] * math.pi / 2 + (math.pi / 4 if diagonal else 0.0)
        distance = first + (i // len(arms)) * step
        slots.append((distance * math.cos(turn), distance * math.sin(turn)))
    return slots


def _scale_for(slots, sizes, spacing):
    """Menor escala con la que ningún par de rectángulos queda a menos de ``spacing``."""
    scale = 0.0
    for i, (xi, yi) in enumerate(slots):
        for j in range(i):
            dx, dy = abs(xi - slots[j][0]), abs(yi - slots[j][1])
            options = []
            if dx > 1e-9:
                options.append(((sizes[i][0] + sizes[j][0]) / 2 + spacing) / dx)
            if dy > 1e-9:
                options.append(((sizes[i][1] + sizes[j][1]) / 2 + spacing) / dy)
            scale = max(scale, min(options))
    return scale


def _assign(points, slots):
    """Reparte los lugares moviendo poco cada punto: elige primero el que está más lejos del centro."""
    if max(math.hypot(*point) for point in points) < 1e-9 * (1 + max(math.hypot(*slot) for slot in slots)):
        return list(slots)  # todos en el mismo lugar: en orden
    free = set(range(len(slots)))
    result = [None] * len(points)
    for i in sorted(range(len(points)), key=lambda k: (-math.hypot(*points[k]), k)):
        best = min(free, key=lambda k: ((slots[k][0] - points[i][0]) ** 2 + (slots[k][1] - points[i][1]) ** 2, k))
        free.discard(best)
        result[i] = slots[best]
    return result


def _expand(points, sizes, spacing):
    """Separa los pares en conflicto poco a poco; los que coinciden parten de un círculo pequeño."""
    points = list(points)
    same = {}
    for i, point in enumerate(points):
        same.setdefault((round(point[0], 9), round(point[1], 9)), []).append(i)
    for members in same.values():
        if len(members) > 1:
            ring = _circle(len(members), 1.0)
            scale = _scale_for(ring, [sizes[i] for i in members], spacing)
            for i, (x, y) in zip(members, ring):
                points[i] = (points[i][0] + x * scale, points[i][1] + y * scale)

    slack = 1e-6 * (spacing + max(max(size) for size in sizes))
    for _round in range(500):
        moved = False
        for i in range(len(points)):
            for j in range(i):
                dx, dy = points[i][0] - points[j][0], points[i][1] - points[j][1]
                need_x = (sizes[i][0] + sizes[j][0]) / 2 + spacing - abs(dx)
                need_y = (sizes[i][1] + sizes[j][1]) / 2 + spacing - abs(dy)
                if need_x <= slack or need_y <= slack:
                    continue
                moved = True
                if need_x < need_y:
                    step = (math.copysign(need_x / 2 + slack, dx), 0.0)
                else:
                    step = (0.0, math.copysign(need_y / 2 + slack, dy))
                points[i] = (points[i][0] + step[0], points[i][1] + step[1])
                points[j] = (points[j][0] - step[0], points[j][1] - step[1])
        if not moved:
            return points
    # No se acomodaron: se agranda todo el grupo, que siempre termina.
    scale = max(1.0, _scale_for(points, sizes, spacing))
    return [(x * scale, y * scale) for x, y in points]


def _random(sizes, spacing, seed):
    generator = random.Random(seed)
    radius = math.sqrt(sum((w + spacing) * (h + spacing) for w, h in sizes) / math.pi)
    placed = []
    for w, h in sizes:
        tries = 0
        while True:
            distance, turn = radius * math.sqrt(generator.random()), 2 * math.pi * generator.random()
            box = (distance * math.cos(turn), distance * math.sin(turn), w, h)
            if all(_gap(box, other) >= spacing for other in placed):
                placed.append(box)
                break
            tries += 1
            if tries % 50 == 0:
                radius *= 1.1
    return [(x, y) for x, y, _w, _h in placed]


def disperse(points, sizes, spacing, pattern=EXPANDED, seed=0):
    """Posiciones nuevas de un grupo, alrededor de su centro de masa."""
    count = len(points)
    cx, cy = sum(p[0] for p in points) / count, sum(p[1] for p in points) / count
    local = [(x - cx, y - cy) for x, y in points]
    if pattern == EXPANDED:
        result = _expand(local, sizes, spacing)
    elif pattern == RANDOM:
        result = _random(sizes, spacing, seed)
    elif pattern in PATTERNS:
        # Los anillos y cruces de ArcGIS Pro pueden dejar esquinas de símbolos cuadrados algo encimadas.
        result = _assign(local, _slots(pattern, count, max(max(size) for size in sizes), spacing))
    else:
        raise ValueError(tr("Patrón de dispersión desconocido: {pattern!r}").format(pattern=pattern))
    if pattern in (EXPANDED, RANDOM):
        mx, my = sum(p[0] for p in result) / count, sum(p[1] for p in result) / count
        result = [(x - mx, y - my) for x, y in result]
    return [(x + cx, y + cy) for x, y in result]
