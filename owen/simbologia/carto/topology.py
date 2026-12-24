"""Generalizar sin romper los bordes compartidos.

Las líneas y los contornos se parten en arcos entre nudos (donde se juntan o se separan). Cada arco se
generaliza **una sola vez**, así dos polígonos vecinos siguen compartiendo exactamente el mismo borde.
Para que un borde cuente como compartido, los vecinos deben tener ahí los mismos vértices.
"""

from qgis.core import QgsGeometry, QgsPointXY

from ..compat import POLYGON
from .geometry import Index

#: Qué hacer con los errores topológicos que aparecen al generalizar.
NO_CHECK, FLAG, RESOLVE = "no_check", "flag", "resolve"


def _clean(points):
    result = []
    for point in points:
        xy = (point.x(), point.y())
        if not result or result[-1] != xy:
            result.append(xy)
    return result


class ArcSet:
    def __init__(self, geometries):
        #: Por geometría: partes → anillos (o una línea) → [(arco, al revés)].
        self.arcs, self.shapes, self.is_polygon = [], [], []
        paths = []
        for geometry in geometries:
            polygon = geometry.type() == POLYGON
            parts = []
            for part in geometry.asGeometryCollection():
                rings = part.asPolygon() if polygon else [part.asPolyline()]
                rings = [ring for ring in (_clean(ring) for ring in rings) if len(ring) > (3 if polygon else 1)]
                if rings:
                    parts.append(rings)
            paths.append(parts)
            self.is_polygon.append(polygon)
        nodes = self._nodes(paths)
        known = {}
        for parts in paths:
            self.shapes.append([[self._cut(ring, nodes, known) for ring in rings] for rings in parts])

    @staticmethod
    def _nodes(paths):
        around, nodes = {}, set()
        for parts in paths:
            for rings in parts:
                for ring in rings:
                    closed = ring[0] == ring[-1]
                    if not closed:
                        nodes.update((ring[0], ring[-1]))
                    count = len(ring) - 1 if closed else len(ring)
                    for i in range(0 if closed else 1, count if closed else count - 1):
                        pair = frozenset((ring[i - 1] if i else ring[-2], ring[i + 1]))
                        if around.setdefault(ring[i], pair) != pair:
                            nodes.add(ring[i])
        return nodes

    def _cut(self, ring, nodes, known):
        if ring[0] == ring[-1]:
            loop = ring[:-1]
            starts = [i for i, point in enumerate(loop) if point in nodes]
            # Sin nudos, el anillo empieza en un vértice fijo para que dos anillos iguales sean el mismo arco.
            first = starts[0] if starts else loop.index(min(loop))
            ring = loop[first:] + loop[:first] + [loop[first]]
        cuts = [0] + [i for i in range(1, len(ring) - 1) if ring[i] in nodes] + [len(ring) - 1]
        result = []
        for start, end in zip(cuts, cuts[1:]):
            arc = tuple(ring[start:end + 1])
            backwards = arc[::-1]
            key = min(arc, backwards)
            if key not in known:
                known[key] = len(self.arcs)
                self.arcs.append(list(key))
            result.append((known[key], key != arc))
        return result

    def used_by(self, position):
        return {arc for rings in self.shapes[position] for ring in rings for arc, _backwards in ring}

    def build(self, position, arcs):
        """Geometría número ``position`` armada con otros arcos (misma numeración)."""
        parts = []
        for rings in self.shapes[position]:
            lines = []
            for ring in rings:
                points = []
                for arc, backwards in ring:
                    piece = arcs[arc][::-1] if backwards else arcs[arc]
                    points += piece[1:] if points else piece
                lines.append([QgsPointXY(x, y) for x, y in points])
            parts.append(lines)
        if self.is_polygon[position]:
            return QgsGeometry.fromMultiPolygonXY(parts)
        return QgsGeometry.fromMultiPolylineXY([lines[0] for lines in parts])


def _collapsed(arc):
    """Un anillo necesita al menos tres vértices distintos y algo de superficie."""
    if len(arc) < 4:
        return True
    x0, y0 = arc[0]
    area = sum((x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0) for (x1, y1), (x2, y2) in zip(arc, arc[1:]))
    return abs(area) < 1e-12 * max(1e-300, max(abs(x - x0) + abs(y - y0) for x, y in arc) ** 2)


def _new_conflict(old, new, other_old, other_new):
    """``new`` cruza, encima o toca a su vecino y antes no lo hacía."""
    if not new.intersects(other_new):
        return False
    if not old.intersects(other_old):
        return True
    return ((new.crosses(other_new) and not old.crosses(other_old))
            or (new.overlaps(other_new) and not old.overlaps(other_old))
            or (new.within(other_new) and not old.within(other_old))
            or (new.contains(other_new) and not old.contains(other_old)))


def _broken(geometry, polygon):
    if polygon:
        return geometry.isEmpty() or geometry.area() <= 0 or not geometry.isGeosValid()
    return geometry.isEmpty() or not geometry.isSimple()


def generalize(geometries, function, tolerance, handling=NO_CHECK, barriers=(), feedback=None):
    """Aplica ``function(puntos, cerrado, tolerancia)`` a cada arco.

    Devuelve ``[(geometría, tolerancia mínima usada, tolerancia máxima usada, error)]``. Con ``RESOLVE``
    los arcos con error se repiten con la mitad de la tolerancia hasta que no lo tengan (al final, sin
    generalizar). Un polígono que se colapsaría o quedaría inválido se corrige siempre, en cualquier modo.
    """
    arcs = ArcSet(geometries)
    used = [tolerance] * len(arcs.arcs)
    rounds = [0] * len(arcs.arcs)
    current = [None] * len(arcs.arcs)

    def halve(arc):
        rounds[arc] += 1
        used[arc] = used[arc] / 2.0 if rounds[arc] < 8 else 0.0

    def compute(arc):
        points = arcs.arcs[arc]
        closed = points[0] == points[-1]
        while used[arc] > 0:
            result = function(points, closed, used[arc])
            if not closed or not _collapsed(result):
                current[arc] = result
                return
            halve(arc)
        current[arc] = points

    for arc in range(len(arcs.arcs)):
        if feedback is not None and feedback.isCanceled():
            return []
        compute(arc)
    count = len(geometries)
    arcs_of = [arcs.used_by(i) for i in range(count)]
    original = [arcs.build(i, arcs.arcs) for i in range(count)]
    result = [arcs.build(i, current) for i in range(count)]
    check = handling != NO_CHECK
    was_broken = [_broken(original[i], arcs.is_polygon[i]) for i in range(count)]
    barrier_index = Index(barriers) if check and barriers else None
    # Generalizar puede sacar la forma de su rectángulo original: se busca con ese margen.
    index = Index(original) if check else None

    def errors(suspects):
        """``(errores que se corrigen siempre, errores topológicos)`` entre las geometrías ``suspects``."""
        fatal, soft = set(), set()
        for i in suspects:
            polygon = arcs.is_polygon[i]
            if not was_broken[i] and (polygon or check) and _broken(result[i], polygon):
                (fatal if polygon else soft).add(i)
            if not check:
                continue
            for j in index.near(original[i], 2 * tolerance):
                if j != i and _new_conflict(original[i], result[i], original[j], result[j]):
                    soft.update((i, j))
            if barrier_index is not None:
                for j in barrier_index.near(result[i]):
                    if _new_conflict(original[i], result[i], barriers[j], barriers[j]):
                        soft.add(i)
        return fatal, soft

    users = {}
    for i, members in enumerate(arcs_of):
        for arc in members:
            users.setdefault(arc, set()).add(i)
    suspects, soft = set(range(count)), set()
    while suspects:
        if feedback is not None and feedback.isCanceled():
            return []
        fatal, found = errors(suspects)
        soft = (soft - suspects) | found
        wrong = fatal | (found if handling == RESOLVE else set())
        pending = {arc for i in wrong for arc in arcs_of[i] if used[arc] > 0}
        if not pending:
            break
        for arc in pending:
            halve(arc)
            compute(arc)
        changed = {i for arc in pending for i in users[arc]}
        for i in changed:
            result[i] = arcs.build(i, current)
        suspects = set(changed)
        if check:
            for i in changed:
                suspects.update(index.near(original[i], 2 * tolerance))
    output = []
    for i in range(count):
        tolerances = [used[arc] for arc in arcs_of[i]] or [0.0]
        output.append((result[i], min(tolerances), max(tolerances), i in soft))
    return output
