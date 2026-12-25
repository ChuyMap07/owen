"""Puentes y túneles: máscara sobre la línea inferior y parapetos en cada cruce."""

import math

from qgis.core import QgsGeometry, QgsPointXY

from .geometry import line_parts, polygon_parts
from ..i18n import tr

ANGLED, PARALLEL, NONE = "angled", "parallel", "none"


def crossings(above, below):
    """Puntos donde una línea cruza a la otra. No cuenta los extremos: ahí se conectan, no se cruzan."""
    if not above.crosses(below):
        return []
    ends = []
    for line in (above, below):
        for part in line_parts(line):
            points = part.asPolyline()
            ends += [points[0], points[-1]]
    tolerance = 1e-9 * max(1.0, above.length() + below.length())
    found = []
    for part in above.intersection(below).asGeometryCollection():
        if part.length() > 0:  # tramo encimado: no hay un cruce
            continue
        point = part.asPoint()
        if all(point.distance(end) > tolerance for end in ends):
            found.append(point)
    return found


def _around(geometries, point):
    """La parte que contiene el cruce, o ``None``."""
    target = QgsGeometry.fromPointXY(point)
    parts = sorted(geometries, key=target.distance)
    return parts[0] if parts else None


def _direction(line, point, reach):
    """Dirección unitaria de la línea en ``point``."""
    middle = line.lineLocatePoint(QgsGeometry.fromPointXY(point))
    start = line.interpolate(max(0.0, middle - reach)).asPoint()
    end = line.interpolate(min(line.length(), middle + reach)).asPoint()
    size = start.distance(end)
    return (end.x() - start.x()) / size, (end.y() - start.y()) / size


def bridge(above, below, point, above_half, below_half, along, across, wing=ANGLED, wing_length=0.0):
    """``(máscara, parapetos)`` del cruce ``point``; medidas en unidades de mapa.

    ``above_half`` y ``below_half`` son la mitad del ancho dibujado de cada línea.
    """
    width, length = above_half + across, below_half + along
    if width <= 0 or length <= 0:
        raise ValueError(tr("Las líneas o los márgenes no tienen ancho: el puente quedaría vacío."))
    # Solo hace falta el tramo cercano; así dos cruces próximos no se mezclan. En cruces muy
    # oblicuos el puente se alarga, por eso el tramo es amplio.
    zone = QgsGeometry.fromPointXY(point).buffer(12.0 * (width + length), 16)
    above = _around(line_parts(above.intersection(zone)), point)
    below = _around(line_parts(below.intersection(zone)), point)
    flat, miter = QgsGeometry.CapFlat, QgsGeometry.JoinStyleMiter
    road = above.buffer(width, 8, flat, miter, 5.0)
    passage = below.buffer(length, 8, flat, miter, 5.0)
    mask = _around(polygon_parts(road.intersection(passage)), point)
    if mask is None:
        return None, []

    parapets = []
    up = _direction(above, point, length)
    down = _direction(below, point, width)
    for side in (width, -width):
        edge = _around(line_parts(above.offsetCurve(side, 8, miter, 5.0).intersection(passage)), point)
        if edge is None:
            continue
        points = edge.asPolyline()
        if wing != NONE and wing_length > 0:
            points = _add_wings(points, point, up, down, wing, wing_length)
        parapets.append(QgsGeometry.fromPolylineXY(points))
    return mask, parapets


def _add_wings(points, center, up, down, wing, size):
    middle = QgsPointXY((points[0].x() + points[-1].x()) / 2, (points[0].y() + points[-1].y()) / 2)
    # Los dos aletones de un parapeto van hacia el mismo lado de la línea superior.
    normal = (-up[1], up[0])
    side = 1 if normal[0] * (middle.x() - center.x()) + normal[1] * (middle.y() - center.y()) >= 0 else -1
    away = down if side * (normal[0] * down[0] + normal[1] * down[1]) >= 0 else (-down[0], -down[1])

    def tip(end):
        direction = away
        if wing == ANGLED:
            forward = up if up[0] * (end.x() - middle.x()) + up[1] * (end.y() - middle.y()) >= 0 else (-up[0], -up[1])
            direction = (away[0] + forward[0], away[1] + forward[1])
            length = math.hypot(*direction)
            direction = (direction[0] / length, direction[1] / length) if length > 1e-9 else away
        return QgsPointXY(end.x() + size * direction[0], end.y() + size * direction[1])

    return [tip(points[0])] + list(points) + [tip(points[-1])]
