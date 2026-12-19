"""Límites en WGS84 de la cartografía mundial que incluye QGIS."""
import os

from qgis.core import QgsApplication, QgsFeatureRequest, QgsGeometry, QgsVectorLayer

from ..core import quake_regions as regions
from .registry import ToolError


# Mar adentro que se conserva al pedir un país: en Chile, Perú o Japón la mayoría de los sismos caen en el mar.
SEA_KM = 200


def _countries():
    path = os.path.join(QgsApplication.pkgDataPath(), "resources", "data", "world_map.gpkg")
    layer = QgsVectorLayer(path + "|layername=countries", "Países", "ogr")
    if not layer.isValid():
        raise ToolError("No pude abrir la capa mundial de países de QGIS.")
    return layer


def boundary(iso):
    layer = _countries()
    polygons = [f.geometry() for f in layer.getFeatures() if f["iso_a2"] == iso and f.hasGeometry()]
    if not polygons:
        raise ToolError("No encontré el límite de %s en QGIS." % regions.name(iso))
    return QgsGeometry.unaryUnion(polygons)


def with_sea(iso, km=SEA_KM):
    """El país más una franja de mar de `km` (en grados, aprox. 111 km por grado), sin tierra de otros países."""
    layer = _countries()
    land = boundary(iso)
    zone = land.buffer(km / 111.0, 8)
    request = QgsFeatureRequest().setFilterRect(zone.boundingBox())
    others = [f.geometry() for f in layer.getFeatures(request) if f["iso_a2"] != iso and f.hasGeometry()]
    if others:
        zone = zone.difference(QgsGeometry.unaryUnion(others))
    return zone if not zone.isEmpty() else land


def extent(geom):
    b = geom.boundingBox()
    return b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()


def foreign(geom):
    # Un área próxima a la frontera no se decide sólo por su rectángulo.
    return not boundary("MX").intersects(geom)
