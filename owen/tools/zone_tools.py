"""Resuelve la zona en el hilo de QGIS y consulta únicamente el servicio elegido."""
from ..core import zone_sources as data
from ..core.text import normalize
from .registry import Param, RISK_EDIT, ToolError
from .source_tools import _in_thread


def zone(tools, area=None, bbox=None):
    from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry,
                           QgsRectangle, QgsVectorLayer)
    from .open_feature_tools import _area
    if bool(area) == (bbox is not None):
        raise ToolError("Elige una capa, la vista del mapa o un rectángulo WGS84.")
    if area == "canvas":
        canvas = tools.iface.mapCanvas() if tools.iface else None
        if not canvas or not canvas.mapSettings().destinationCrs().isValid():
            raise ToolError("El mapa necesita un SRC válido.")
        tr = QgsCoordinateTransform(canvas.mapSettings().destinationCrs(),
                                    QgsCoordinateReferenceSystem("EPSG:4326"), tools.project)
        b = tr.transformBoundingBox(canvas.extent())
        bbox = [b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()]
    elif area:
        layer = tools.project.mapLayer(area)
        if layer is None:
            matches = [l for l in tools.project.mapLayers().values() if normalize(l.name()) == normalize(area)]
            layer = matches[0] if len(matches) == 1 else None
        if not isinstance(layer, QgsVectorLayer) or not layer.crs().isValid():
            raise ToolError("Elige una sola capa de polígonos con SRC válido.")
        geom, box = _area(tools, layer.id())
        return geom, data.bounds(box)
    box = data.bounds(bbox)
    return QgsGeometry.fromRect(QgsRectangle(*box)), box


def preview(tools, source, area=None, bbox=None, topic="", days=30):
    from .geocode_tools import _get
    from .open_feature_tools import _clip
    try:
        shape, box = zone(tools, area, bbox)
        rows, note = _in_thread(lambda: data.fetch(source, box, _get, topic, days))
        return list(_clip(rows, shape)), note
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, OverflowError) as exc:
        raise ToolError("%s · %s" % (data.SOURCES.get(source, source), exc)) from exc


def save(tools, source, rows, note, root, load=True):
    from .open_feature_tools import _write
    if not rows:
        return {"message": "Sin resultados en la zona. Amplía el área o cambia de tema.", "count": 0, "layers": []}
    return _write(tools, root(), source.upper(), rows, None, note, load)


def register(qtools, root):
    @qtools.registry.tool("search_zone",
        "Busca en una sola fuente por vista, capa o rectángulo. Envía los límites WGS84, "
        "recorta localmente y guarda GeoJSON. EONET son eventos, METAR observaciones recientes.",
        [Param("source", "string", "servicio", enum=list(data.SOURCES)),
         Param("area", "string", "canvas para la vista o ID de capa de polígonos (prioriza la selección)", required=False),
         Param("bbox", "array", "en lugar de area, [oeste,sur,este,norte] WGS84", required=False),
         Param("topic", "string", "EONET " + ", ".join(data.CATEGORIES) + ", GBIF taxón u OSM un tema",
               required=False, default=""),
         Param("days", "integer", "sólo EONET, 1 a 90", required=False, default=30),
         Param("load", "boolean", "abrir en el mapa", required=False, default=True)], risk=RISK_EDIT)
    def search_zone(source, area=None, bbox=None, topic="", days=30, load=True):
        rows, note = preview(qtools, source, area, bbox, topic, days)
        return save(qtools, source, rows, note, root, load)
