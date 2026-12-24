"""Líneas centrales: de un polígono de agua y de dos líneas casi paralelas.

Se obtienen del diagrama de Voronoi de puntos tomados sobre los bordes: cada arista equidista de los dos
puntos que la generan, así que también se conoce el ancho en ese lugar.
"""

import math

from qgis.core import QgsGeometry, QgsPointXY

from .geometry import Index, as_multi, boundary, delaunay, line_parts, polygon_parts, polyline
from ..i18n import tr


#: A partir de aquí ya no se afina más el muestreo del contorno.
MAX_SITES = 30000


def voronoi_edges(sites, spacing):
    """``[(extremo, extremo, sitio, sitio)]``; las aristas infinitas no se incluyen.

    Los extremos que distan menos de una millonésima de ``spacing`` se toman como uno solo: en una
    cuadrícula, varios triángulos comparten centro salvo por el redondeo.
    """
    centers, sides, result = {}, {}, []
    snap = _Snapper(spacing * 1e-6)
    for number, triangle in enumerate(delaunay(sites)):
        center = _circumcenter(*(sites[i] for i in triangle))
        if center is None:
            continue
        center = centers[number] = snap(center)
        for k in range(3):
            a, b = triangle[k - 1], triangle[k]
            other = sides.pop(frozenset((a, b)), None)
            if other is None:
                sides[frozenset((a, b))] = number
            elif centers[other] != center:
                result.append((centers[other], center, a, b))
    return result


def _circumcenter(a, b, c):
    bx, by, cx, cy = b[0] - a[0], b[1] - a[1], c[0] - a[0], c[1] - a[1]
    d = 2.0 * (bx * cy - by * cx)
    if abs(d) < 1e-14 * (bx * bx + by * by + cx * cx + cy * cy):
        return None
    b2, c2 = bx * bx + by * by, cx * cx + cy * cy
    return a[0] + (cy * b2 - by * c2) / d, a[1] + (bx * c2 - cx * b2) / d


class _Snapper:
    def __init__(self, size):
        self._size, self._cells = size, {}

    def __call__(self, xy):
        column, row = math.floor(xy[0] / self._size), math.floor(xy[1] / self._size)
        for i in (0, -1, 1):
            for j in (0, -1, 1):
                known = self._cells.get((column + i, row + j))
                if known is not None and math.dist(known, xy) <= self._size:
                    return known
        self._cells[(column, row)] = xy
        return xy


def _sample(line, spacing):
    dense = line.densifyByDistance(spacing)
    return [(vertex.x(), vertex.y()) for vertex in dense.vertices()]


class _Graph:
    def __init__(self, edges):
        self.around = {}
        for a, b in edges:
            if a != b:
                self.around.setdefault(a, set()).add(b)
                self.around.setdefault(b, set()).add(a)

    def is_connected(self):
        if not self.around:
            return False
        pending = [next(iter(self.around))]
        seen = set(pending)
        while pending:
            for near in self.around[pending.pop()]:
                if near not in seen:
                    seen.add(near)
                    pending.append(near)
        return len(seen) == len(self.around)

    def branch(self, leaf):
        """Camino desde un extremo hasta el primer nudo (o el otro extremo)."""
        path = [leaf]
        while True:
            following = [n for n in self.around[path[-1]] if len(path) < 2 or n != path[-2]]
            if len(following) != 1 or (len(path) > 1 and len(self.around[path[-1]]) != 2):
                return path
            path.append(following[0])

    def remove(self, path):
        for a, b in zip(path, path[1:]):
            self.around[a].discard(b)
            self.around[b].discard(a)
        for node in path:
            if node in self.around and not self.around[node]:
                del self.around[node]

    def leaves(self):
        return [node for node, near in self.around.items() if len(near) == 1]

    def prune(self, too_short):
        """Quita las ramas que ``too_short(rama)`` rechaza, hasta que no quede ninguna.

        Si todas las de un nudo son cortas (una forma redonda), se conservan las dos más largas.
        """
        while True:
            short = {}
            for leaf in self.leaves():
                path = self.branch(leaf)
                if len(self.around[path[-1]]) > 2 and too_short(path):
                    short.setdefault(path[-1], []).append(path)
            if not short:
                return
            for node, branches in short.items():
                if len(branches) == len(self.around[node]):
                    branches = sorted(branches, key=lambda path: (_length(path), path))[:-2]
                for path in branches:
                    self.remove(path)

    def lines(self):
        seen, result = set(), []

        def walk(start, following):
            path = [start, following]
            seen.add(frozenset(path))
            while len(self.around[path[-1]]) == 2 and path[-1] != start:
                further = next(n for n in self.around[path[-1]] if n != path[-2])
                if frozenset((path[-1], further)) in seen:
                    break
                seen.add(frozenset((path[-1], further)))
                path.append(further)
            return path

        for only_nodes in (True, False):  # al final quedan los anillos sin nudos
            for node, near in self.around.items():
                if only_nodes and len(near) == 2:
                    continue
                for other in near:
                    if frozenset((node, other)) not in seen:
                        result.append(walk(node, other))
        return result


def _length(path):
    return sum(math.dist(a, b) for a, b in zip(path, path[1:]))


def _point(xy):
    return QgsGeometry.fromPointXY(QgsPointXY(*xy))


def polygon_centerline(polygon, connections=()):
    """Líneas centrales de un polígono de una sola parte.

    ``connections``: puntos ``(x, y)`` sobre el contorno donde llega un río; la línea se prolonga hasta ellos.
    """
    edge = boundary(polygon)
    perimeter = edge.length()
    spacing = max(polygon.area() / perimeter, perimeter / 5000.0)
    engine = QgsGeometry.createGeometryEngine(polygon.constGet())
    engine.prepareGeometry()
    inside = {}

    def covers(geometry):  # la variable mantiene viva la geometría mientras GEOS la usa
        return engine.contains(geometry.constGet())

    def within(xy):
        if xy not in inside:
            inside[xy] = covers(_point(xy))
        return inside[xy]

    # El eje de un polígono es de una pieza. Si salió partido es que hay tramos más angostos que la
    # separación entre muestras: se repite con el doble de muestras.
    while True:
        sites = list(dict.fromkeys(p for part in line_parts(edge) for p in _sample(part, spacing)))
        graph = _Graph([(a, b) for a, b, _i, _j in voronoi_edges(sites, spacing) if within(a) and within(b)
                        and covers(polyline((a, b)))])
        if graph.is_connected() or len(sites) > MAX_SITES:
            break
        spacing /= 2.0
    # Una rama que no sale del círculo inscrito en su nudo solo apunta a una esquina del contorno.
    graph.prune(lambda path: _length(path) < 2.0 * edge.distance(_point(path[-1])) + spacing)
    lines = graph.lines()
    if not lines:
        return []
    targets = [_point(xy) for xy in connections]
    result = [_simplified(path, spacing / 4.0) for path in lines]
    ends = {}
    for number, path in enumerate(result):
        for end in (0, -1):
            ends.setdefault(path[end], []).append((number, end))
    free = [(xy, places[0]) for xy, places in ends.items() if len(places) == 1]
    for target in targets:
        # El extremo libre más cercano se lleva al punto de conexión; si está lejos, se agrega un ramal.
        network = as_multi([polyline(path) for path in result])
        near = [(target.distance(_point(xy)), xy, place) for xy, place in free]
        best = min(near, default=None)
        goal = target.asPoint()
        if best and best[0] <= 2.0 * network.distance(target) + 1e-9:
            _distance, xy, (number, end) = best
            free.remove((xy, (number, end)))
            _attach(result, number, end, (goal.x(), goal.y()))
        else:
            start = network.nearestPoint(target).asPoint()
            result.append([(start.x(), start.y()), (goal.x(), goal.y())])
    for _xy, (number, end) in free:
        reached = _reach_boundary(result[number], end, edge)
        if reached is not None:
            _attach(result, number, end, reached)
    return [polyline(path) for path in result]


def _attach(paths, number, end, xy):
    if end == 0:
        paths[number].insert(0, xy)
    else:
        paths[number].append(xy)


def _simplified(path, tolerance):
    if len(path) < 3 or path[0] == path[-1]:
        return list(path)
    return [(p.x(), p.y()) for p in polyline(path).simplify(tolerance).asPolyline()]


def _reach_boundary(path, end, edge):
    """Punto del contorno al que llega la línea si sigue derecho."""
    tip = path[end]
    gap = edge.distance(_point(tip))
    # Se toma la dirección de un tramo del largo del ancho local, no la del último segmento.
    ordered = path if end == 0 else path[::-1]
    behind = next((xy for xy in ordered[1:] if math.dist(xy, tip) >= gap), ordered[-1])
    size = math.dist(tip, behind)
    if size == 0:
        return None
    reach = 4.0 * gap
    far = (tip[0] + (tip[0] - behind[0]) / size * reach, tip[1] + (tip[1] - behind[1]) / size * reach)
    hit = polyline((tip, far)).intersection(edge)
    if hit.isEmpty():
        return None
    nearest = hit.nearestPoint(_point(tip)).asPoint()
    return nearest.x(), nearest.y()


def widths(line, polygon, spacing):
    """``(mínimo, máximo, promedio)`` del ancho del polígono a lo largo de la línea central."""
    edge = boundary(polygon)
    # Los extremos tocan el contorno (ancho 0): se mide solo por dentro.
    count = max(3, min(200, int(line.length() / spacing)))
    values = [2.0 * edge.distance(line.interpolate(line.length() * (i + 0.5) / count)) for i in range(count)]
    return min(values), max(values), sum(values) / count


def split_by_width(polygon, width, tolerance_percent=20.0):
    """Parte del polígono más ancha que ``width``.

    Para no alternar en tramos de ancho parecido, un tramo ancho se extiende hasta donde baja de
    ``width`` menos la tolerancia, siempre que en algún lugar supere ``width`` más la tolerancia.
    """
    def opened(size):
        return polygon.buffer(-size / 2.0, 12).buffer(size / 2.0, 12).intersection(polygon)

    sure = opened(width * (1 + tolerance_percent / 100.0))
    loose = opened(width * (1 - tolerance_percent / 100.0))
    return [part for part in polygon_parts(loose) if not sure.isEmpty() and part.intersects(sure)]


def collapse_polygon(polygon, connections=(), width=0.0, tolerance_percent=20.0, min_length=0.0):
    """``([(línea, colapsada)], [polígonos que se conservan])``."""
    lines = polygon_centerline(polygon, connections)
    if width <= 0:
        return [(line, True) for line in lines], []
    wide = split_by_width(polygon, width, tolerance_percent)
    if wide and lines:
        network = as_multi(lines)
        wide = [part for part in wide if min_length <= 0 or network.intersection(part).length() >= min_length]
    if not wide:
        return ([(line, True) for line in lines], []) if lines else ([], [polygon])
    keep = QgsGeometry.unaryUnion(wide)
    # Abrir redondea las esquinas: los recortes por donde no pasa la línea central vuelven al polígono.
    rest, extra = polygon.difference(keep), []
    for piece in polygon_parts(rest):
        if not lines or as_multi(lines).intersection(piece).length() < width:
            extra.append(piece)
    if extra:
        keep = QgsGeometry.unaryUnion([keep] + extra)
    result = []
    for line in lines:
        result += [(part, False) for part in line_parts(line.intersection(keep))]
        result += [(part, True) for part in line_parts(line.difference(keep))]
    return result, polygon_parts(keep)


# -- líneas dobles --------------------------------------------------------------------------

def dual_centerlines(lines, max_width, min_width=0.0):
    """Líneas centrales entre pares de líneas y tramos sin pareja.

    ``lines``: geometrías de una sola parte. Devuelve ``([(línea, izquierda, derecha)], [(tramo, posición)])``.
    """
    if max_width <= 0 or not 0 <= min_width < max_width:
        raise ValueError(tr("El ancho máximo debe ser mayor que cero y mayor que el mínimo."))
    spacing = max_width / 10.0
    owner = {}
    for number, line in enumerate(lines):
        for xy in _sample(line, spacing):
            owner.setdefault(xy, number)
    sites = list(owner)
    index = Index(lines)
    pairs, paired = {}, set()
    for a, b, i, j in voronoi_edges(sites, spacing):
        first, second = owner[sites[i]], owner[sites[j]]
        gap = math.dist(sites[i], sites[j])
        if first == second or gap > max_width or gap < min_width:
            continue
        piece = polyline((a, b))
        # Fuera del corredor (más allá de los extremos) la arista se aleja de las dos líneas.
        middle = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        if math.dist(middle, sites[i]) > max_width * 0.75 or math.dist(a, b) > max_width:
            continue
        if any(lines[k].intersects(piece) for k in index.near(piece)):
            continue
        pairs.setdefault(tuple(sorted((first, second))), []).append((a, b))
        paired.update((sites[i], sites[j]))
    graph = _Graph([edge for edges in pairs.values() for edge in edges])
    graph.prune(lambda path: _length(path) < max_width)
    alive = {frozenset((a, b)) for a, near in graph.around.items() for b in near}
    centers = []
    for (first, second), edges in sorted(pairs.items()):
        own = _Graph([edge for edge in edges if frozenset(edge) in alive])
        for path in own.lines():
            line = polyline(_simplified(path, spacing / 4.0))
            left, right = _sides(line, lines, first, second)
            centers.append((line, left, right))
    alone = []
    for number, line in enumerate(lines):
        run = []
        for xy in _sample(line, spacing) + [None]:
            if xy is not None and xy not in paired:
                run.append(xy)
                continue
            if len(run) > 1 and _length(run) >= max_width:
                alone.append((polyline(run), number))
            run = []
    return centers, alone


def _sides(line, lines, first, second):
    """Cuál de las dos líneas queda a la izquierda en el sentido de la línea central."""
    length = line.length()
    start, end = line.interpolate(length * 0.45).asPoint(), line.interpolate(length * 0.55).asPoint()
    middle = line.interpolate(length / 2.0)
    near = lines[first].nearestPoint(middle).asPoint()
    cross = (end.x() - start.x()) * (near.y() - start.y()) - (end.y() - start.y()) * (near.x() - start.x())
    return (first, second) if cross > 0 else (second, first)
