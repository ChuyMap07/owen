"""Agregar polígonos cercanos y agrupar puntos en polígonos."""

import math

from qgis.core import QgsGeometry, QgsPointXY

from .geometry import Groups, Index, delaunay, polygon_parts
from ..i18n import tr


def _segments(geometry):
    """Lados del polígono, con el interior siempre a la izquierda."""
    result = []
    for part in polygon_parts(geometry):
        for number, ring in enumerate(part.asPolygon()):
            turn = sum(p.x() * q.y() - q.x() * p.y() for p, q in zip(ring, ring[1:]))
            if (turn > 0) != (number == 0):
                ring = ring[::-1]
            result += [(p, q) for p, q in zip(ring, ring[1:]) if p != q]
    return result


def _within(point, segment, distance):
    """Tramo ``(desde, hasta)``, de 0 a 1, de ``segment`` a ``distance`` o menos de ``point``; ``None`` si no hay."""
    start, end = segment
    dx, dy, px, py = end.x() - start.x(), end.y() - start.y(), start.x() - point.x(), start.y() - point.y()
    a, b, c = dx * dx + dy * dy, px * dx + py * dy, px * px + py * py - distance * distance
    root = b * b - a * c
    if root < 0:
        return None
    low, high = max(0.0, (-b - math.sqrt(root)) / a), min(1.0, (-b + math.sqrt(root)) / a)
    return (low, high) if low <= high else None


def _bridge(first, second, distance):
    """Superficie que cubren las rectas de ``distance`` o menos entre dos segmentos."""
    pairs = set()
    for t in (0, 1):
        pairs.update((float(t), u) for u in _within(first[t], second, distance) or ())
        pairs.update((u, float(t)) for u in _within(second[t], first, distance) or ())
    if len(pairs) < 2:
        return []
    ct, cu = sum(t for t, _ in pairs) / len(pairs), sum(u for _, u in pairs) / len(pairs)
    pairs = sorted(pairs, key=lambda pair: math.atan2(pair[1] - cu, pair[0] - ct))

    def at(segment, t):
        return QgsPointXY(segment[0].x() + t * (segment[1].x() - segment[0].x()),
                          segment[0].y() + t * (segment[1].y() - segment[0].y()))

    result = []
    for (t0, u0), (t1, u1) in zip(pairs, pairs[1:] + pairs[:1]):
        ring = [at(first, t0), at(second, u0), at(second, u1), at(first, t1)]
        # Dos rectas que se cruzan forman un moño: makeValid lo separa en sus dos triángulos.
        swept = QgsGeometry.fromPolygonXY([ring + ring[:1]]).makeValid()
        result += [QgsGeometry(part) for part in swept.asGeometryCollection() if part.area() > 0]
    return result


def _straight_bridge(first, second, distance):
    """Superficie entre ``first`` y ``second`` que cubren las perpendiculares a ``first``, hacia afuera."""
    dx, dy = first[1].x() - first[0].x(), first[1].y() - first[0].y()
    length = math.hypot(dx, dy)
    dx, dy = dx / length, dy / length

    def local(point):  # a lo largo del lado, y distancia hacia afuera (el interior está a la izquierda)
        x, y = point.x() - first[0].x(), point.y() - first[0].y()
        return x * dx + y * dy, x * dy - y * dx

    (x0, y0), (x1, y1) = sorted((local(second[0]), local(second[1])))
    if x1 - x0 < 1e-9 * length:
        return []
    slope = (y1 - y0) / (x1 - x0)
    low, high = max(0.0, x0), min(length, x1)
    if slope:  # solo donde la distancia está entre 0 y ``distance``
        near, far = sorted((x0 - y0 / slope, x0 + (distance - y0) / slope))
        low, high = max(low, near), min(high, far)
    elif not 0 <= y0 <= distance:
        return []
    if high - low <= 1e-9 * length:
        return []

    def back(x, y):
        return QgsPointXY(first[0].x() + x * dx + y * dy, first[0].y() + x * dy - y * dx)

    ring = [back(low, 0), back(high, 0), back(high, y0 + slope * (high - x0)), back(low, y0 + slope * (low - x0))]
    result = QgsGeometry.fromPolygonXY([ring + ring[:1]])
    return [result] if result.area() > 0 else []


def _bridges(geometries, distance, orthogonal):
    """Puentes como los de ArcGIS Pro: todas las rectas de ``distance`` o menos entre dos polígonos distintos.

    Con ``orthogonal``, solo las perpendiculares a un lado; si entre dos polígonos no hay ninguna, van todas.
    """
    owners, segments = [], []
    for number, geometry in enumerate(geometries):
        for segment in _segments(geometry):
            owners.append(number)
            segments.append(segment)
    lines = [QgsGeometry.fromPolylineXY(list(segment)) for segment in segments]
    index, close = Index(lines), {}
    for i, line in enumerate(lines):
        for j in index.near(line, distance):
            if owners[i] < owners[j]:
                close.setdefault((owners[i], owners[j]), []).append((segments[i], segments[j]))
    pieces = []
    for pairs in close.values():
        found = []
        if orthogonal:
            for first, second in pairs:
                found += _straight_bridge(first, second, distance) + _straight_bridge(second, first, distance)
        if not found:
            for first, second in pairs:
                found += _bridge(first, second, distance)
        pieces += found
    return QgsGeometry.unaryUnion(pieces) if pieces else QgsGeometry()


def aggregate_polygons(geometries, distance, orthogonal=False, barriers=(), min_area=0.0, min_hole=0.0):
    """Une los polígonos a ``distance`` o menos. Devuelve ``[(polígono, [posiciones de origen])]``.

    El puente cubre las rectas de ``distance`` o menos entre dos entidades distintas; con ``orthogonal``, solo
    las perpendiculares a sus lados. Las entradas de un mismo polígono no se rellenan, ni las partes de una misma
    entidad se unen.
    """
    if distance <= 0:
        raise ValueError(tr("La distancia de agregación debe ser mayor que cero."))
    solid = QgsGeometry.unaryUnion(geometries)
    tiny = distance * 1e-4

    def grow(geometry, size):
        return geometry.buffer(size, 1, QgsGeometry.CapFlat, QgsGeometry.JoinStyleMiter, 2.0)

    bridges = _bridges(geometries, distance * (1 + 1e-6), orthogonal)
    bridges = bridges.difference(solid)
    if barriers:
        wall = QgsGeometry.unaryUnion(list(barriers)).buffer(tiny, 2)
        bridges = bridges.difference(wall)
    index = Index(geometries)
    kept = []
    for piece in polygon_parts(bridges):
        if piece.area() <= tiny * tiny:
            continue
        reach = grow(piece, tiny * 2)
        if sum(1 for i in index.near(reach) if geometries[i].intersects(reach)) > 1:
            kept.append(grow(piece, tiny))
    joined = solid
    if kept:
        # El puente se amplía un poco para que toque; simplificar borra después ese escalón.
        joined = QgsGeometry.unaryUnion([solid] + kept).simplify(tiny * 3)
    result = []
    for part in polygon_parts(joined):
        part = _fill_gaps(part, solid, distance)
        if min_hole > 0:
            part = part.removeInteriorRings(min_hole)
        if part.area() < min_area:
            continue
        sources = [i for i in index.near(part) if geometries[i].intersects(part)
                   and geometries[i].intersection(part).area() > 0.5 * _smallest_part(geometries[i])]
        result.append((part, sources))
    return result


def _fill_gaps(polygon, solid, distance):
    """Rellena los huecos que quedaron entre puentes si caben en ``distance``, como ArcGIS Pro."""
    rings = polygon.asPolygon()
    kept = rings[:1]
    for ring in rings[1:]:
        small = all(p.distance(q) <= distance for i, p in enumerate(ring) for q in ring[:i])
        if not small or solid.contains(QgsGeometry.fromPolylineXY(ring)):
            kept.append(ring)
    return QgsGeometry.fromPolygonXY(kept) if len(kept) < len(rings) else polygon


def _smallest_part(geometry):
    return min(part.area() for part in polygon_parts(geometry))


def aggregate_points(points, distance):
    """Polígonos alrededor de tres o más puntos a ``distance`` o menos: ``[(polígono, [posiciones])]``.

    Se unen los triángulos de Delaunay cuyos tres lados caben en la distancia; por eso puede haber huecos
    y polígonos que se tocan en un vértice.
    """
    if distance <= 0:
        raise ValueError(tr("La distancia de agregación debe ser mayor que cero."))
    unique, members = [], {}
    for position, point in enumerate(points):
        if point not in members:
            unique.append(point)
        members.setdefault(point, []).append(position)
    triangles = [t for t in delaunay(unique)
                 if all(math.dist(unique[t[k]], unique[t[k - 1]]) <= distance for k in range(3))]
    edges, groups = {}, Groups(len(triangles))
    for number, triangle in enumerate(triangles):
        for k in range(3):
            edge = frozenset((triangle[k], triangle[k - 1]))
            if edge in edges:
                groups.join(number, edges[edge])
            edges[edge] = number
    result = []
    for group in groups.all() if triangles else []:
        shapes = [QgsGeometry.fromPolygonXY([[QgsPointXY(*unique[c]) for c in triangles[number]]]) for number in group]
        corners = sorted({c for number in group for c in triangles[number]})
        polygon = QgsGeometry.unaryUnion(shapes)
        if polygon.area() > 0:
            result.append((polygon, sorted(p for c in corners for p in members[unique[c]])))
    return result

