"""Utilidades de geometría que comparten las herramientas de cartografía."""

from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsSpatialIndex

from ..compat import LINE, POLYGON
from ..i18n import tr


def _parts_of_type(geometry, wanted):
    if geometry is None or geometry.isNull():
        return []
    result = []
    for part in geometry.asGeometryCollection():
        if part.type() == wanted and not part.isEmpty():
            result.append(part)
    return result


def polygon_parts(geometry):
    """Polígonos sueltos de una geometría cualquiera (descarta puntos y líneas de una colección)."""
    return [part for part in _parts_of_type(geometry, POLYGON) if part.area() > 0]


def line_parts(geometry):
    return [part for part in _parts_of_type(geometry, LINE) if part.length() > 0]


def as_multi(parts):
    """Junta polígonos sueltos en un multipolígono, o líneas en una multilínea."""
    geometry = QgsGeometry.collectGeometry(list(parts))
    geometry.convertToMultiType()
    return geometry


def polyline(points):
    return QgsGeometry.fromPolylineXY([QgsPointXY(x, y) for x, y in points])


def boundary(geometry):
    """Contorno de un polígono como líneas."""
    return QgsGeometry(geometry.constGet().boundary())


class Index:
    """Índice espacial de una lista de geometrías; responde con posiciones de esa lista."""

    def __init__(self, geometries):
        self._index = QgsSpatialIndex()
        for position, geometry in enumerate(geometries):
            if geometry is None or geometry.isEmpty():
                continue
            feature = QgsFeature(position)
            feature.setGeometry(geometry)
            self._index.addFeature(feature)

    def near(self, geometry, distance=0.0):
        box = geometry.boundingBox()
        return sorted(self._index.intersects(box.buffered(distance) if distance else box))


class Groups:
    """Conjuntos disjuntos: agrupa posiciones que se van uniendo de dos en dos."""

    def __init__(self, count):
        self._parent = list(range(count))

    def find(self, item):
        while self._parent[item] != item:
            self._parent[item] = self._parent[self._parent[item]]
            item = self._parent[item]
        return item

    def join(self, first, second):
        self._parent[self.find(first)] = self.find(second)

    def all(self):
        groups = {}
        for item in range(len(self._parent)):
            groups.setdefault(self.find(item), []).append(item)
        return list(groups.values())


def delaunay(points):
    """Triángulos de Delaunay como ternas de posiciones de ``points`` (tuplas ``(x, y)`` sin repetir)."""
    if len(points) < 3:
        return []
    position = {point: index for index, point in enumerate(points)}
    cloud = QgsGeometry.fromMultiPointXY([QgsPointXY(x, y) for x, y in points])
    triangles = []
    for triangle in cloud.delaunayTriangulation().asGeometryCollection():
        ring = triangle.asPolygon()[0][:3]
        corners = [position.get((corner.x(), corner.y())) for corner in ring]
        if None in corners:
            raise ValueError(tr("La triangulación devolvió un vértice que no estaba en los datos."))
        triangles.append(tuple(corners))
    return triangles
