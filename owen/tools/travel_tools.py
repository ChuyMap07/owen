"""Bandas de acceso aproximado por una red de calles previamente conectada."""
import math

from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature, QgsFeatureRequest,
                       QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer)
from .registry import Param, RISK_EDIT, ToolError


def _kind(layer):
    if not isinstance(layer, QgsVectorLayer):
        return None
    kind = layer.geometryType()
    return int(getattr(kind, "value", kind))


def _network(point, roads):
    from qgis.analysis import QgsGraphAnalyzer, QgsGraphBuilder, QgsNetworkDistanceStrategy, QgsVectorLayerDirector
    project = QgsProject.instance()
    if _kind(point) != 0 or _kind(roads) != 1:
        raise ToolError("Indica un origen puntual y una red de líneas.")
    sel = point.selectedFeatures() if point.selectedFeatureCount() else list(point.getFeatures(
        QgsFeatureRequest().setLimit(2)))
    if len(sel) != 1 or not sel[0].hasGeometry() or sel[0].geometry().isMultipart():
        raise ToolError("Selecciona un solo punto como origen.")
    origin = sel[0].geometry().asPoint()
    geo = QgsCoordinateTransform(point.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), project).transform(origin)
    zone = min(60, 1 + math.floor((geo.x()+180)/6))
    if not -80 <= geo.y() <= 84:
        raise ToolError("El origen está fuera del ámbito de UTM.")
    crs = QgsCoordinateReferenceSystem("EPSG:%d" % ((32600 if geo.y() >= 0 else 32700) + zone))
    start = QgsCoordinateTransform(point.crs(), crs, project).transform(origin)
    if roads.featureCount() > 100000 or not roads.featureCount():
        raise ToolError("Usa una red local de 1 a 100 000 líneas. Recorta la zona antes de calcular.")
    direction = getattr(QgsVectorLayerDirector, "Direction", QgsVectorLayerDirector)
    director = QgsVectorLayerDirector(roads, -1, "", "", "", direction.DirectionBoth)
    director.addStrategy(QgsNetworkDistanceStrategy())
    builder = QgsGraphBuilder(crs)
    snapped = director.makeGraph(builder, [start])[0]
    graph = builder.graph()
    vertex = graph.findVertex(snapped)
    if vertex < 0 or start.distance(snapped) > 250:
        raise ToolError("El punto debe estar a menos de 250 m de la red de calles.")
    _, cost = QgsGraphAnalyzer.dijkstra(graph, vertex, 0)
    return crs, graph, cost, start.distance(snapped)


def _reachable(graph, costs, limit):
    segments = []
    for i in range(graph.edgeCount()):
        edge = graph.edge(i)
        u, v = edge.fromVertex(), edge.toVertex()
        left = limit-costs[u]
        if left <= 0 or edge.cost(0) <= 0:
            continue
        a, b = graph.vertex(u).point(), graph.vertex(v).point()
        frac = min(1., left/edge.cost(0))
        end = QgsPointXY(a.x()+(b.x()-a.x())*frac, a.y()+(b.y()-a.y())*frac)
        segments.append([a, end])
    if not segments:
        return QgsGeometry()
    return QgsGeometry.fromMultiPolylineXY(segments).buffer(20, 6)


def register(qtools, add):
    @qtools.registry.tool("travel_time_area", "Corredores por intervalos desde un punto en una red vial conectada.",
                          [Param("point", "string", "capa con el punto de partida"),
                           Param("minutes", "array", "límites en minutos, por ejemplo [5,10,15]"),
                           Param("mode", "string", "pie o auto", required=False, default="pie", enum=["pie", "auto"]),
                           Param("network", "string", "capa lineal de calles de OSM o INEGI", required=False)],
                          risk=RISK_EDIT)
    def travel_time_area(point, minutes, mode="pie", network=None):
        if not minutes or len(minutes) > 12 or not all(type(x) in (int, float) and 0 < x <= 240 for x in minutes):
            raise ToolError("Indica hasta 12 límites entre 0 y 240 minutos.")
        if not network:
            import re
            possible = [l.id() for l in QgsProject.instance().mapLayers().values()
                        if _kind(l) == 1 and re.search("calle|carretera|vial|street|highway", l.name().lower())]
            if len(possible) != 1:
                raise ToolError("Indica la capa de calles para el cálculo.")
            network = possible[0]
        speed = 30 if mode == "auto" else 5
        crs, graph, costs, offset = _network(qtools.resolve_layer(point), qtools.resolve_layer(network))
        layer = QgsVectorLayer("MultiPolygon?crs=%s&field=desde_min:double&field=hasta_min:double" % crs.authid(),
                               "Acceso por calles (%s)" % mode, "memory")
        prev, low = QgsGeometry(), 0
        for high in sorted(set(minutes)):
            reach = _reachable(graph, costs, high*speed*1000/60)
            band = reach if prev.isEmpty() else reach.difference(prev)
            if not band.isEmpty():
                band.convertToMultiType()
                f = QgsFeature(layer.fields())
                f.setGeometry(band)
                f.setAttributes([low, high])
                if not layer.dataProvider().addFeature(f):
                    raise ToolError("No pude crear el polígono de acceso.")
            low, prev = high, reach
        if not layer.featureCount():
            raise ToolError("No encuentro tramos conectados al punto.")
        layer.updateExtents()
        add(layer)
        return {"message": "Generé %d bandas de acceso a %d km/h. Inicio ajustado %.1f m a la red. Corredor de "
                           "20 m por lado. Supone cruces conectados y doble sentido, sin tráfico ni restricciones "
                           "de acceso. Los intervalos sin nuevas calles se omiten." % (layer.featureCount(), speed, offset),
                "layers": [layer.name()]}
