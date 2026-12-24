"""Resolver conflictos de caminos y propagar el desplazamiento a lo que hay alrededor.

Los caminos se dividen en tramos cortos. En cada pasada, los tramos demasiado cerca de otro camino casi paralelo se
separan y el desplazamiento se reparte por la línea para que la parte movida empalme suave con la que no se movió. Los
cruces y uniones son un solo vértice para todos los caminos que llegan, así que la red sigue conectada.
"""

import math

import numpy as np
from qgis.core import QgsGeometry, QgsPointXY

from .angle import main_direction, orientations
from .geometry import Index, line_parts
from ..i18n import tr

#: Separaciones que publica la ayuda de Esri, en milímetros de papel.
GAP_MM, DEAD_END_MM = 0.3, 0.5
PARALLEL = math.cos(math.radians(35))  # «casi paralelos»; el límite de ArcGIS no está publicado
ROUNDS = 400
STALLED = 30
ACCEPTED_MM = 0.05  # falta que ya no se distingue en el papel
LOCKED = 0


class Road:
    """Camino de una parte. ``hierarchy``: 1 es el más importante; 0 no se mueve. ``half``: medio ancho dibujado."""

    def __init__(self, line, hierarchy, half):
        self.line, self.hierarchy, self.half = line, hierarchy, half
        self.nodes = None  # posición de cada vértice en la lista común


class Result:
    def __init__(self, lines, moves, remaining):
        self.lines = lines          # geometría nueva de cada camino, o None si no cambió
        self.moves = moves          # [(camino, polígono, dx, dy)]
        self.remaining = remaining  # caminos que siguen demasiado cerca de otro


def _with_joints(roads, tolerance):
    """Agrega un vértice donde el extremo de un camino toca a otro por en medio."""
    lines = [QgsGeometry(road.line) for road in roads]
    index = Index(lines)
    for road in roads:
        points = road.line.asPolyline()
        for end in (points[0], points[-1]):
            spot = QgsGeometry.fromPointXY(end)
            for other in index.near(spot, tolerance):
                if lines[other].distance(spot) > tolerance:
                    continue
                _dist, _vertex, _a, _b, square = lines[other].closestVertex(end)
                if square > tolerance ** 2:
                    _d, _point, after, _side = lines[other].closestSegmentWithContext(end)
                    lines[other].insertVertex(end.x(), end.y(), after)
    return lines


def _segments(points):
    return points[:-1], points[1:] - points[:-1]


def _nearest(points, starts, vectors):
    """Para cada punto, ``(distancia, segmento, punto más cercano)`` contra todos los segmentos."""
    squares = np.maximum((vectors ** 2).sum(axis=1), 1e-30)
    delta = points[:, None, :] - starts[None, :, :]
    t = np.clip((delta * vectors[None]).sum(axis=2) / squares[None], 0, 1)
    closest = starts[None] + t[:, :, None] * vectors[None]
    return np.sqrt(((points[:, None, :] - closest) ** 2).sum(axis=2)), closest


def _free_from_joints(free, nodes, joints, close):
    """Quita de ``free`` el tramo que sale de una unión y sigue encimado: ArcGIS Pro no abre las bifurcaciones."""
    for place in np.flatnonzero(np.isin(nodes, joints)):
        for step in (1, -1):
            at = place + step
            while 0 <= at < len(nodes) and close[at]:
                free[at] = False
                at += step


def resolve_roads(roads, millimeter, feedback=None):
    """Separa los caminos. ``millimeter``: unidades de mapa que mide un milímetro de papel."""
    gap, tiny = GAP_MM * millimeter, 1e-3 * millimeter
    if any(road.half <= 0 for road in roads):
        raise ValueError(tr("Hay caminos con símbolo de ancho cero: fíltralos o dales un ancho."))
    if not roads:
        return Result([], [], [])
    step = max(min(road.half for road in roads), 0.25 * millimeter)
    lines = _with_joints(roads, tiny)

    # Vértices comunes: los que coinciden son el mismo.
    shared, start, owner = {}, [], []
    for number, (road, line) in enumerate(zip(roads, lines)):
        nodes = []
        for point in line.densifyByDistance(step).asPolyline():
            key = (round(point.x() / tiny), round(point.y() / tiny))
            if key not in shared:
                shared[key] = len(start)
                start.append((point.x(), point.y()))
                owner.append(set())
            if not nodes or nodes[-1] != shared[key]:
                nodes.append(shared[key])
            owner[shared[key]].add(number)
        road.nodes = np.array(nodes)
    start = np.array(start, float)
    position = start.copy()
    # Un cruce lo mueve solo el camino más importante que pasa por él.
    rank = np.array([min(roads[number].hierarchy for number in owners) for owners in owner])
    locked = rank == LOCKED

    neighbor_a, neighbor_b = [], []
    for road in roads:
        neighbor_a += list(road.nodes[:-1]) + list(road.nodes[1:])
        neighbor_b += list(road.nodes[1:]) + list(road.nodes[:-1])
    neighbor_a, neighbor_b = np.array(neighbor_a, int), np.array(neighbor_b, int)
    degree = np.maximum(np.bincount(neighbor_a, minlength=len(start)), 1)

    index = Index(lines)
    pairs = []
    for number, road in enumerate(roads):
        rivals = []
        for other in index.near(lines[number], road.half * 2 + max(r.half for r in roads) * 2 + 4 * gap):
            if other == number or (road.hierarchy == LOCKED and roads[other].hierarchy == LOCKED):
                continue
            rival = roads[other]
            if rival.hierarchy != LOCKED and rival.hierarchy > road.hierarchy:
                continue  # el otro es menos importante: se mueve él
            need = road.half + rival.half + (0 if road.hierarchy == rival.hierarchy else gap)
            free = np.ones(len(road.nodes), bool)
            joints = list(set(road.nodes) & set(rival.nodes))
            for joint in start[joints]:
                # Junto a una unión los símbolos se enciman siempre.
                free &= np.hypot(*(start[road.nodes] - joint).T) > 1.5 * need
            if joints:
                _free_from_joints(free, road.nodes, joints,
                                  _nearest(start[road.nodes], *_segments(start[rival.nodes]))[0].min(axis=1) < need)
            if free.any():
                rivals.append((other, need, free))
        pairs.append(rivals)

    trouble, record, since = set(), math.inf, 0
    # Una pareja separada no se vuelve a medir hasta que los vértices pudieron haberse acercado lo suficiente.
    traveled, rested = 0.0, {}
    for turn in range(ROUNDS):
        if feedback is not None:
            if feedback.isCanceled():
                raise ValueError(tr("Se canceló la herramienta."))
            feedback.setProgress(100 * turn / ROUNDS)
        push, count = np.zeros_like(position), np.zeros(len(position))
        trouble, worst = set(), 0.0
        for number, road in enumerate(roads):
            if road.hierarchy == LOCKED or len(road.nodes) < 2:
                continue
            active = [pair for pair in pairs[number] if traveled >= rested.get((number, pair[0]), 0.0)]
            if not active:
                continue
            points = position[road.nodes]
            tangent = np.gradient(points, axis=0)
            tangent /= np.maximum(np.hypot(*tangent.T), 1e-30)[:, None]
            for other, need, free in active:
                rival = roads[other]
                same = road.hierarchy == rival.hierarchy
                starts, vectors = _segments(position[rival.nodes])
                # Solo cuentan los tramos del otro que están cerca; de los demás basta saber que quedan a más de ``window``.
                window = need + 3 * gap
                low, high = points.min(axis=0) - window, points.max(axis=0) + window
                stops = starts + vectors
                near = np.flatnonzero(((np.maximum(starts, stops) >= low) & (np.minimum(starts, stops) <= high)).all(axis=1))
                if not len(near):
                    rested[number, other] = traveled + (window - need) / 2
                    continue
                starts, vectors = starts[near], vectors[near]
                distances, closest = _nearest(points, starts, vectors)
                best = distances.argmin(axis=1)
                rows = np.arange(len(points))
                distance, target = distances[rows, best], closest[rows, best]
                slack = min(float(distance[free].min()), window) - need
                if slack > 0:
                    rested[number, other] = traveled + slack / 2  # se pueden mover los dos
                    continue
                direction = vectors[best] / np.maximum(np.hypot(*vectors[best].T), 1e-30)[:, None]
                parallel = np.abs((direction * tangent).sum(axis=1)) >= PARALLEL
                hit = (distance < need - 0.02 * millimeter) & parallel & free
                if not hit.any():
                    continue
                lacking = float((need - distance[hit]).max())
                worst = max(worst, lacking)
                if lacking > ACCEPTED_MM * millimeter:
                    trouble.add(number)
                normal = np.column_stack([-direction[:, 1], direction[:, 0]])
                # El lado se decide con la posición original, para no saltar al otro lado del camino.
                rival_start, rival_vectors = _segments(start[rival.nodes])
                base = start[road.nodes] - rival_start[near[best]]
                along = rival_vectors[near[best]]
                side = np.sign(along[:, 0] * base[:, 1] - along[:, 1] * base[:, 0])
                main = np.sign(side[hit].sum()) or (1.0 if number > other else -1.0)
                side = np.where(side == 0, main, side)
                offset = ((points - target) * normal).sum(axis=1) * side
                amount = (need - offset) * (0.5 if same else 1.0)
                np.add.at(push, road.nodes[hit], (normal * (side * amount)[:, None])[hit])
                np.add.at(count, road.nodes[hit], 1)
        if worst == 0:
            break
        if worst < 0.98 * record:
            record, since = worst, turn
        elif turn - since >= STALLED:
            break  # ya no mejora: lo que queda no cabe
        held = (count > 0) & ~locked
        shift = position - start
        shift[held] += 0.6 * push[held] / count[held][:, None]
        for _ in range(4):  # empalme: cada vértice libre toma el promedio de sus vecinos
            average = np.column_stack([
                np.bincount(neighbor_a, shift[neighbor_b, axis], minlength=len(start)) / degree for axis in (0, 1)])
            loose = ~locked
            weight = np.where(held, 0.15, 0.9)[:, None]
            shift[loose] = (shift * (1 - weight) + 0.995 * average * weight)[loose]
        shift[locked] = 0
        traveled += float(np.hypot(*(start + shift - position).T).max())
        position = start + shift

    ends = _shorten_dead_ends(roads, position, owner, DEAD_END_MM * millimeter)
    result, moves = [], []
    for number, road in enumerate(roads):
        before, after = start[road.nodes], position[road.nodes]
        moved = np.hypot(*(after - before).T)
        first, last = ends.get(number, (None, None))
        if moved.max() < 0.01 * millimeter and first is None and last is None:
            result.append(None)
            continue
        coordinates = after
        if first is not None or last is not None:
            coordinates = _trim(after, first or 0.0, last or 0.0)
        line = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in coordinates]).simplify(0.01 * millimeter)
        result.append(line)
        for i in range(len(before) - 1):
            if max(moved[i], moved[i + 1]) < 0.02 * millimeter:
                continue
            corners = [QgsPointXY(*p) for p in (before[i], before[i + 1], after[i + 1], after[i])]
            shape = QgsGeometry.fromMultiPointXY(corners).convexHull()
            if shape.area() <= 0:  # se movió a lo largo de sí mismo
                shape = shape.buffer(0.01 * millimeter, 2)
            dx, dy = (after[i] - before[i] + after[i + 1] - before[i + 1]) / 2
            moves.append((number, shape, float(dx), float(dy)))
    return Result(result, moves, sorted(trouble))


def _shorten_dead_ends(roads, position, owner, space):
    """``{camino: (recorte al inicio, recorte al final)}`` de los extremos sueltos casi pegados a otro camino."""
    current = [QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in position[road.nodes]]) for road in roads]
    index = Index(current)
    cuts = {}
    for number, road in enumerate(roads):
        if road.hierarchy == LOCKED or road.nodes[0] == road.nodes[-1]:
            continue
        found = []
        for node, reverse in ((road.nodes[0], False), (road.nodes[-1], True)):
            cut = None
            if len(owner[node]) == 1:
                points = position[road.nodes][::-1] if reverse else position[road.nodes]
                line = QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in points])
                for other in index.near(QgsGeometry.fromPointXY(QgsPointXY(*points[0])),
                                        road.half + max(r.half for r in roads) + space):
                    if other == number:
                        continue
                    need = road.half + roads[other].half + space
                    if current[other].distance(line.interpolate(0)) >= need * 0.999:
                        continue
                    # Paralelo a todo lo largo: eso es un conflicto de cercanía, no un extremo que casi toca.
                    reach = line.length() / 2
                    if current[other].distance(line.interpolate(reach)) < need:
                        continue
                    low, high = 0.0, reach
                    for _ in range(40):
                        middle = (low + high) / 2
                        if current[other].distance(line.interpolate(middle)) < need:
                            low = middle
                        else:
                            high = middle
                    cut = max(cut or 0.0, high)
            found.append(cut)
        if found != [None, None]:
            cuts[number] = tuple(found)
    return cuts


def _trim(points, first, last):
    length = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(points, axis=0).T))])
    low, high = first, length[-1] - last
    inside = (length > low) & (length < high)
    ends = [[np.interp(at, length, points[:, axis]) for axis in (0, 1)] for at in (low, high)]
    return np.vstack([ends[:1], points[inside], ends[1:]])


# ---------------------------------------------------------------------------
# Propagar
# ---------------------------------------------------------------------------

AUTO, SOLID, ELASTIC = "auto", "solid", "elastic"


class Field:
    """Desplazamiento en cualquier punto: promedio de los cercanos, que se apaga con la distancia.

    La forma en que se apaga (85 % junto a lo que se movió, 37 % a unas cuatro veces el desplazamiento) se ajustó
    a lo que mide ArcGIS Pro 3.4; su fórmula no se conoce.
    """

    def __init__(self, moves, reach=0.0):
        """``moves``: ``[(polígono, dx, dy)]``. ``reach`` = 0: diez veces el mayor desplazamiento."""
        if not moves:
            raise ValueError(tr("La capa de desplazamiento está vacía: no hay nada que propagar."))
        sizes = [math.hypot(dx, dy) for _shape, dx, dy in moves]
        largest = max(sizes)
        self.reach = reach or 10 * largest
        self._soft = (largest / 2) ** 2 or 1.0
        # Lo que casi no se movió no aporta nada, y lo que está fijo no frena a lo demás.
        kept = [move for move, size in zip(moves, sizes) if size > 0.01 * largest]
        self._vectors = np.array([(dx, dy) for _shape, dx, dy in kept], float).reshape(-1, 2)
        self._sizes = np.hypot(*self._vectors.T)
        starts, vectors, self._owners = [], [], []
        for number, (shape, _dx, _dy) in enumerate(kept):
            points = [(p.x(), p.y()) for p in shape.vertices()]
            for (x0, y0), (x1, y1) in zip(points, points[1:]):
                starts.append((x0, y0))
                vectors.append((x1 - x0, y1 - y0))
                self._owners.append(number)
        self._starts, self._along = np.array(starts, float), np.array(vectors, float)

    def at(self, x, y):
        if not self._owners:
            return 0.0, 0.0
        nearest = np.full(len(self._sizes), math.inf)
        np.minimum.at(nearest, self._owners, _nearest(np.array([(x, y)], float), self._starts, self._along)[0][0])
        near = float(nearest.min())
        if near >= self.reach:
            return 0.0, 0.0
        # Pesa más lo cercano y lo que se movió más.
        weight = self._sizes / (nearest ** 2 + self._soft)
        share = near / self.reach
        fade = 0.85 * math.exp(-share / 0.45) * (1 - share ** 4)
        dx, dy = (self._vectors * weight[:, None]).sum(axis=0) / weight.sum() * fade
        return float(dx), float(dy)


def is_orthogonal(geometry):
    """``True`` si casi todo el contorno va en dos direcciones perpendiculares (un edificio, por ejemplo)."""
    direction = main_direction(geometry)
    if direction is None:
        return False
    total = square = 0.0
    for angle, length in orientations(geometry):
        total += length
        if abs((angle - direction + 45.0) % 90.0 - 45.0) <= 10.0:
            square += length
    return square >= 0.85 * total


def propagate(geometry, kind, field, style=AUTO):
    """Copia de ``geometry`` movida por ``field``. ``kind``: ``point``, ``line`` o ``polygon``."""
    result = QgsGeometry(geometry)
    if style == AUTO:
        style = SOLID if kind == "point" or (kind == "polygon" and is_orthogonal(geometry)) else ELASTIC
    if style == SOLID and kind != "point":
        center = geometry.centroid().asPoint()
        dx, dy = field.at(center.x(), center.y())
        result.translate(dx, dy)
        return result
    for number, vertex in enumerate(list(geometry.vertices())):
        dx, dy = field.at(vertex.x(), vertex.y())
        if dx or dy:
            vertex.setX(vertex.x() + dx)
            vertex.setY(vertex.y() + dy)
            result.moveVertex(vertex, number)
    return result


def road_parts(geometry):
    return [QgsGeometry(part) for part in line_parts(geometry)]
