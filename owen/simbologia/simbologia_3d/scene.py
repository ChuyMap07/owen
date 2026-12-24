"""Vista 3D: relieve del proyecto, exageración vertical, luz del sol y realce de bordes."""

import math

from qgis._3d import QgsDirectionalLightSettings
from qgis.core import Qgis, QgsProject, QgsRasterDemTerrainProvider, QgsVector3D
from .i18n import tr

VIEW_NAME = tr("Escena 3D")

DEFAULTS = {
    "scale": 1.0,  # exageración vertical del relieve
    "azimuth": 315.0,  # de dónde viene la luz, en grados desde el norte
    "altitude": 45.0,  # altura del sol sobre el horizonte
    "outline": True,  # realce de bordes (eye dome lighting)
}


#: Owen pone aquí la función que abre su escena en una pestaña; ``None`` = la vista 3D de QGIS.
OPENER = None


def set_terrain(raster, scale=1.0, offset=0.0, project=None):
    """Usa un MDE como relieve del proyecto; todas las vistas 3D nuevas lo toman de ahí."""
    provider = QgsRasterDemTerrainProvider()
    provider.setLayer(raster)
    provider.setScale(float(scale))
    provider.setOffset(float(offset))
    (project or QgsProject.instance()).elevationProperties().setTerrainProvider(provider)


def terrain_layer(project=None):
    """Capa ráster que el proyecto usa como relieve, o ``None``."""
    provider = (project or QgsProject.instance()).elevationProperties().terrainProvider()
    return provider.layer() if isinstance(provider, QgsRasterDemTerrainProvider) else None


def sun_direction(azimuth, altitude, version=None):
    """Hacia dónde viaja la luz (la escena de QGIS tiene Z hacia arriba desde 3.42; antes, Y)."""
    version = Qgis.QGIS_VERSION_INT if version is None else version
    a, h = math.radians(azimuth), math.radians(altitude)
    east, north, up = -math.cos(h) * math.sin(a), -math.cos(h) * math.cos(a), -math.sin(h)
    return (east, up, -north) if version < 34200 else (east, north, up)


def configure(settings, options):
    """Aplica la luz y el realce de bordes a un ``Qgs3DMapSettings``."""
    options = {**DEFAULTS, **options}
    light = QgsDirectionalLightSettings()
    light.setDirection(QgsVector3D(*sun_direction(options["azimuth"], options["altitude"])))
    light.setIntensity(1.0)
    settings.setLightSources([light])
    settings.setEyeDomeLightingEnabled(bool(options["outline"]))


def can_open_view(iface):
    """El complemento solo puede abrir la vista 3D ya configurada desde QGIS 3.36."""
    return iface is not None and hasattr(iface, "createNewMapCanvas3D")


def open_view(iface, options):
    """Abre una vista 3D nueva con el relieve del proyecto y la luz elegida."""
    taken = {canvas.objectName() for canvas in iface.mapCanvases3D()}
    name, number = VIEW_NAME, 2
    while name in taken:
        name, number = f"{VIEW_NAME} {number}", number + 1
    canvas = iface.createNewMapCanvas3D(name)
    if canvas is None:
        raise RuntimeError(tr("QGIS no pudo abrir la vista 3D. Revisa que el proyecto use coordenadas proyectadas."))
    configure(canvas.mapSettings(), options)
    return canvas
