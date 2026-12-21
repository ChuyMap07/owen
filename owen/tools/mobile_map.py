"""Operaciones de campo permitidas por la bandeja de WhatsApp, siempre en el hilo de QGIS."""
import math

from ..core.i18n import tr
from ..core.mobile import coordinates


def utm(text):
    from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsCsException,
                           QgsPointXY, QgsProject)
    try:
        lat, lon = coordinates(text)
        if not -80 <= lat < 84:
            raise ValueError
        zone = min(60, int((lon+180)//6)+1)
        if 56 <= lat < 64 and 3 <= lon < 12:
            zone = 32
        elif 72 <= lat and 0 <= lon < 42:
            zone = 31 + 2*int((lon+3)//12)
        epsg = (32600 if lat >= 0 else 32700) + zone
        crs = QgsCoordinateReferenceSystem
        transform = QgsCoordinateTransform(crs("EPSG:4326"), crs("EPSG:%d" % epsg), QgsProject.instance())
        if not transform.isValid():
            raise ValueError
        p = transform.transform(QgsPointXY(lon, lat))
        if not all(map(math.isfinite, (p.x(), p.y()))):
            raise ValueError
        return tr("UTM %d%s · EPSG:%d · Este %.2f m · Norte %.2f m") % (
            zone, "N" if lat >= 0 else "S", epsg, p.x(), p.y())
    except (ValueError, QgsCsException, RuntimeError, OverflowError):
        return tr("Usa /utm lat lon en grados WGS84. Latitud desde −80 hasta menos de 84.")


def add_points(tools, commands):
    """Una capa y una operación de deshacer, incluso si se aprueban varios puntos."""
    from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer
    from .open_feature_tools import _add
    from ..core.mobile import MAX_ORDERS
    if not 1 <= len(commands) <= MAX_ORDERS or not all(c.startswith("/punto ") for c in commands):
        raise ValueError
    title = tr("Punto de campo" if len(commands) == 1 else "Puntos de campo")
    layer = QgsVectorLayer("Point?crs=EPSG:4326&field=orden:integer&field=latitud:double&field=longitud:double",
                           title, "memory")
    if not layer.isValid():
        raise ValueError
    batch = []
    for index, command in enumerate(commands, 1):
        lat, lon = coordinates(command)
        feature = QgsFeature(layer.fields())
        feature.setAttributes([index, lat, lon])
        feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(lon, lat)))
        batch.append(feature)
    if not layer.dataProvider().addFeatures(batch)[0] or layer.featureCount() != len(batch):
        raise ValueError
    layer.updateExtents()
    _add(tools, layer)
    if len(batch) == 1:
        return tr("Punto añadido a una capa temporal. Puedes deshacerlo en QGIS.")
    return tr("Se añadieron %d puntos a una capa temporal. Puedes deshacerlo en QGIS.") % len(batch)


def run(dock, command):
    """Lista cerrada. No se invoca el chat, el modelo ni la consola de Python."""
    from .registry import ToolError
    if command.startswith("/punto "):
        return add_points(dock.tools, [command])
    if command == "/sitios":
        dock.open_sites()
    elif command == "/fuentes":
        dock.open_sources()
    elif command == "/complementos":
        dock.open_plugins()
    elif command == "/comparar":
        dock.open_data_hub("versions")
    else:
        raise ToolError("Orden desconocida.")
    return tr("Panel abierto en QGIS. Revisa allí los resultados.")
