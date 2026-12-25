"""Resolver conflictos de edificios: agrandar los muy pequeños, alinearlos, separarlos y ocultar los que no caben."""

import math

from qgis.core import QgsGeometry, QgsPointXY

from .angle import main_direction
from .geometry import Index, line_parts
from ..i18n import tr

ROUNDS = 150
KEEP = 0  # jerarquía que nunca se oculta


class Barrier:
    """Barrera: ``geometry`` del terreno, medio ancho dibujado, y qué hacer cerca de ella."""

    def __init__(self, geometry, half, orient=False, gap=None):
        self.geometry, self.half, self.orient, self.gap = geometry, half, orient, gap
        self.is_area = not line_parts(geometry)
        self.edge = QgsGeometry(geometry.constGet().boundary()) if self.is_area else geometry

    @property
    def space(self):
        return self.gap or 0.0


class Building:
    def __init__(self, geometry, footprint, hierarchy=None, is_point=False):
        self.geometry, self.shape = QgsGeometry(geometry), QgsGeometry(footprint)
        self.hierarchy, self.is_point = hierarchy, is_point
        self.angle = 0.0        # giro aplicado, contra el reloj
        self.hidden = False
        self.start = self.center
        self.importance = footprint.length()
        self.on_barrier = False
        self.limit = 0.0

    @property
    def center(self):
        return self.shape.convexHull().centroid().asPoint()

    def move(self, dx, dy):
        self.geometry.translate(dx, dy)
        self.shape.translate(dx, dy)

    def rotate(self, degrees):
        """Gira contra el reloj; los puntos sobre sí mismos (el símbolo) y los polígonos sobre su centro."""
        pivot = self.geometry.asPoint() if self.is_point else self.center
        self.shape.rotate(-degrees, pivot)
        if not self.is_point:
            self.geometry.rotate(-degrees, pivot)
        self.angle += degrees

    def sides(self):
        """``(lado corto, lado largo, orientación del largo)`` del rectángulo que mejor lo encierra."""
        _box, _area, _angle, width, height = self.shape.orientedMinimumBoundingBox()
        ring = _box.asPolygon()[0]
        a, b = ring[0].distance(ring[1]), ring[1].distance(ring[2])
        start, end = (ring[0], ring[1]) if a >= b else (ring[1], ring[2])
        return min(width, height), max(width, height), math.degrees(math.atan2(end.y() - start.y(), end.x() - start.x()))

    def enlarge(self, size):
        """Estira cada lado que mida menos de ``size``. Los puntos no cambian: su símbolo se eligió a propósito."""
        short, long, angle = self.sides()
        if self.is_point or short >= size * 0.999 or short <= 0:
            return False
        margin = max(0.0, (self.shape.boundingBox().width() - self.geometry.boundingBox().width()) / 2)
        core_short, core_long = max(short - 2 * margin, 1e-9), max(long - 2 * margin, 1e-9)
        factor_long = max(1.0, (size - 2 * margin) / core_long)
        factor_short = max(1.0, (size - 2 * margin) / core_short)
        center = self.center
        self.geometry.rotate(angle, center)  # el lado largo queda horizontal
        self.geometry.translate(-center.x(), -center.y())
        self.geometry.transform(_scaling(factor_long, factor_short))
        self.geometry.translate(center.x(), center.y())
        self.geometry.rotate(-angle, center)
        self.shape = QgsGeometry(self.geometry)
        if margin > 0:
            self.shape = self.geometry.buffer(margin, 2, QgsGeometry.CapFlat, QgsGeometry.JoinStyleMiter, 2.0)
        return True


def _scaling(x, y):
    from qgis.PyQt.QtGui import QTransform

    return QTransform.fromScale(x, y)


def _hull(shape):
    return [(p.x(), p.y()) for p in shape.convexHull().asPolygon()[0][:-1]]


def _overlap(first, second):
    """Menor traslación ``(x, y)`` que saca ``first`` de ``second`` (envolventes convexas); ``None`` si no se enciman."""
    best = None
    for polygon in (first, second):
        for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1]):
            length = math.hypot(bx - ax, by - ay)
            if length == 0:
                continue
            nx, ny = (by - ay) / length, (ax - bx) / length
            a = [x * nx + y * ny for x, y in first]
            b = [x * nx + y * ny for x, y in second]
            forward, backward = max(b) - min(a), max(a) - min(b)
            if forward <= 0 or backward <= 0:
                return None
            depth, sign = (forward, 1) if forward <= backward else (backward, -1)
            if best is None or depth < best[0]:
                best = (depth, nx * sign, ny * sign)
    return best


def _separation(first, second, gap):
    """Traslación que aleja ``first`` de ``second`` hasta ``gap``; ``None`` si ya hay lugar."""
    distance = first.shape.distance(second.shape)
    if distance >= gap * 0.999 and distance > 0:
        return None
    if distance > 0:
        line = first.shape.shortestLine(second.shape).asPolyline()
        dx, dy = line[0].x() - line[1].x(), line[0].y() - line[1].y()
        return dx / distance * (gap - distance), dy / distance * (gap - distance)
    if first.shape.intersection(second.shape).area() <= 0 and gap <= 0:
        return None  # solo se tocan
    found = _overlap(_hull(first.shape), _hull(second.shape))
    if found is None:
        return None
    depth, nx, ny = found
    if abs(depth) < 1e-12 and gap <= 0:
        return None
    return nx * (depth + gap), ny * (depth + gap)


def _from_barrier(building, barrier):
    """``(nx, ny, falta)``: dirección que aleja de la barrera y cuánto falta para respetar su separación."""
    center = building.center
    _d, near, _after, _side = barrier.edge.closestSegmentWithContext(center)
    dx, dy = center.x() - near.x(), center.y() - near.y()
    length = math.hypot(dx, dy)
    if length == 0:
        return None
    if barrier.is_area and barrier.geometry.contains(QgsGeometry.fromPointXY(center)):
        dx, dy = -dx, -dy
        length = -length
    nx, ny = dx / abs(length), dy / abs(length)
    reach = max((center.x() - x) * nx + (center.y() - y) * ny for x, y in _hull(building.shape))
    return nx, ny, reach + barrier.half + barrier.space - length


def _touches(building, barrier):
    space = barrier.half + barrier.space
    return building.shape.distance(barrier.geometry) < space * 0.999 if space > 0 \
        else building.shape.intersects(barrier.geometry)


def _align(building, barriers, index, size):
    """Alinea con la barrera orientadora más cercana, si está a menos de dos veces ``size``."""
    short, long, _angle = building.sides()
    if not building.is_point and long > size * 1.001:
        return
    near = [(barriers[i].geometry.distance(building.shape), i) for i in index.near(building.shape, 2 * size)
            if barriers[i].orient]
    near = [pair for pair in near if pair[0] <= 2 * size]
    if not near:
        return
    barrier = barriers[min(near)[1]]
    _d, _near, after, _side = barrier.edge.closestSegmentWithContext(building.center)
    a, b = barrier.edge.vertexAt(after - 1), barrier.edge.vertexAt(after)
    target = math.degrees(math.atan2(b.y() - a.y(), b.x() - a.x()))
    own = main_direction(building.shape.convexHull() if building.is_point else building.geometry)
    if own is not None:
        building.rotate((target - own + 45.0) % 90.0 - 45.0)


def resolve_buildings(buildings, barriers, gap, size, feedback=None):
    """Modifica ``buildings``. ``gap``: separación entre edificios; ``size``: lado mínimo. Devuelve los conflictos que
    quedan entre edificios que no se podían ocultar."""
    index = Index([barrier.geometry for barrier in barriers])
    margin = max((barrier.half + barrier.space for barrier in barriers), default=0.0)
    for building in buildings:
        # Como ArcGIS Pro: si ya está encima de la barrera en el terreno, no se saca de ahí.
        core = building.geometry
        building.on_barrier = any(core.intersects(barriers[i].geometry) for i in index.near(core))
        qualifies = building.is_point or building.sides()[1] <= size * 1.001
        building.enlarge(size)
        if qualifies:
            _align(building, barriers, index, size if size > 0 else building.sides()[1])
        building.start = building.center
        building.limit = 1.5 * max(building.sides()[0], size) + gap + 2 * margin

    def barrier_pushes(building):
        for i in index.near(building.shape, margin):
            if _touches(building, barriers[i]):
                yield barriers[i]

    def step_of(building, dx, dy):
        _step(building, dx, dy, barriers, index)

    def rank(building):
        return building.hierarchy if building.hierarchy is not None else math.inf

    for building in buildings:
        _snap(building, barriers, index, size)
    for turn in range(ROUNDS):
        if feedback is not None:
            if feedback.isCanceled():
                raise ValueError(tr("Se canceló la herramienta."))
            feedback.setProgress(80 * turn / ROUNDS)
        moved = False
        near = Index([building.shape for building in buildings])
        for i, building in enumerate(buildings):
            for j in near.near(building.shape, gap + 1e-9):
                if j <= i:
                    continue
                other = buildings[j]
                step = _separation(building, other, gap)
                if step is None:
                    continue
                moved = True
                # Se mueve más el menos importante.
                share = 0.5 if rank(building) == rank(other) else (0.9 if rank(building) > rank(other) else 0.1)
                step_of(building, step[0] * share, step[1] * share)
                step_of(other, -step[0] * (1 - share), -step[1] * (1 - share))
        for building in buildings:
            if building.on_barrier:
                continue
            for barrier in barrier_pushes(building):
                push = _from_barrier(building, barrier)
                if push is not None and push[2] > 0:
                    moved = True
                    step_of(building, push[0] * push[2], push[1] * push[2])
        if not moved:
            break
    return _hide(buildings, barrier_pushes, gap)


def _step(building, dx, dy, barriers, index):
    """Mueve sin pasar de su límite ni cruzar una barrera: un edificio no debe acabar del otro lado del camino."""
    center = building.center
    x, y = center.x() + dx - building.start.x(), center.y() + dy - building.start.y()
    far = math.hypot(x, y)
    if far > building.limit:
        x, y = x * building.limit / far, y * building.limit / far
    path = QgsGeometry.fromPolylineXY([building.start, QgsPointXY(building.start.x() + x, building.start.y() + y)])
    if not building.on_barrier and any(path.intersects(barriers[i].edge) for i in index.near(path)):
        return
    building.move(building.start.x() + x - center.x(), building.start.y() + y - center.y())


def _snap(building, barriers, index, size):
    """Con separación 0, el edificio cercano se pega a la orilla de la barrera."""
    if building.on_barrier:
        return
    reach = 2 * (size if size > 0 else building.sides()[1])
    near = [(barriers[i].geometry.distance(building.shape), i) for i in index.near(building.shape, reach)
            if barriers[i].gap == 0]
    near = [pair for pair in near if pair[0] - barriers[pair[1]].half <= reach]
    if near:
        push = _from_barrier(building, barriers[min(near)[1]])
        if push is not None:
            building.move(push[0] * push[2], push[1] * push[2])
            building.start = building.center


def _hide(buildings, barrier_pushes, gap):
    """Oculta de uno en uno el menos importante de los que siguen en conflicto."""
    near = Index([building.shape for building in buildings])
    conflicts = {i: set() for i in range(len(buildings))}
    for i, building in enumerate(buildings):
        for j in near.near(building.shape, gap + 1e-9):
            if j > i and _separation(building, buildings[j], gap * 0.98) is not None:
                conflicts[i].add(j)
                conflicts[j].add(i)
        if not building.on_barrier and any(_deep(building, barrier) for barrier in barrier_pushes(building)):
            conflicts[i].add(-1)
    while True:
        rivals = [i for i, found in conflicts.items() if found and buildings[i].hierarchy != KEEP]
        if not rivals:
            break
        worst = max(rivals, key=lambda i: (
            buildings[i].hierarchy if buildings[i].hierarchy is not None else math.inf,
            -1 in conflicts[i], len(conflicts[i]), -buildings[i].importance, i))
        buildings[worst].hidden = True
        for other in conflicts.pop(worst):
            if other >= 0:
                conflicts[other].discard(worst)
    return sum(1 for found in conflicts.values() if found)


def _deep(building, barrier):
    push = _from_barrier(building, barrier)
    return push is not None and push[2] > 0.02 * max(barrier.half + barrier.space, 1e-9)
