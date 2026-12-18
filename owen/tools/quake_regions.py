"""Límites en WGS84 de la cartografía mundial que incluye QGIS."""
import os

from qgis.core import QgsApplication, QgsGeometry, QgsVectorLayer

from ..core import quake_regions as regions
from .registry import ToolError


def boundary(iso):
    path = os.path.join(QgsApplication.pkgDataPath(), "resources", "data", "world_map.gpkg")
    layer = QgsVectorLayer(path + "|layername=countries", "Países", "ogr")
    if not layer.isValid():
        raise ToolError("No pude abrir la capa mundial de países de QGIS.")
    polygons = [f.geometry() for f in layer.getFeatures() if f["iso_a2"] == iso and f.hasGeometry()]
    if not polygons:
        raise ToolError("No encontré el límite de %s en QGIS." % regions.name(iso))
    return QgsGeometry.unaryUnion(polygons)


def extent(geom):
    b = geom.boundingBox()
    return b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()


def foreign(geom):
    # Un área próxima a la frontera no se decide sólo por su rectángulo.
    return not boundary("MX").intersects(geom)
