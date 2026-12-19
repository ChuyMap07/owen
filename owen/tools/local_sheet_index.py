"""Importa la guía de hojas 1:50 000 del IGN de Costa Rica sin depender de su WFS."""
import json
import os
from pathlib import Path

from ..core import countries as C
from .registry import ToolError


def open_guide(path):
    from qgis.core import QgsVectorLayer
    file = Path(path)
    if file.suffix.lower() not in (".shp", ".geojson", ".gpkg", ".json") or not file.is_file() or "|" in str(file):
        raise ToolError("Elige una guía vectorial local.")
    layer = QgsVectorLayer(str(file), "IGN", "ogr")
    if not layer.isValid() or not layer.crs().isValid():
        raise ToolError("Comprueba la capa y su sistema de coordenadas.")
    return layer


def import_guide(root, layer, field):
    from qgis.core import QgsCoordinateTransform, QgsCoordinateReferenceSystem, QgsProject, QgsGeometry
    if layer.fields().indexOf(field) < 0:
        raise ToolError("Elige la columna de clave de hoja.")
    tx = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
    names = [f for f in layer.fields().names() if f.lower() in ("nombre", "nom_hoja", "nomb_hoja", "name")]
    items, seen = [], set()
    for f in layer.getFeatures():
        codes = C.codes_in("cr", str(f[field]))
        if len(codes) != 1 or codes[0] in seen or len(seen) >= 250:
            raise ToolError("La guía necesita una clave única por hoja, por ejemplo 3345-I.")
        seen.add(codes[0])
        geom = QgsGeometry(f.geometry())
        if geom.isEmpty() or not geom.isGeosValid() or not geom.area():
            raise ToolError("La guía debe contener polígonos válidos.")
        geom.transform(tx)
        b = geom.boundingBox()
        if not (-88 < b.xMinimum() < b.xMaximum() < -82 and 5 < b.yMinimum() < b.yMaximum() < 12
                and b.width() < .6 and b.height() < .6):
            raise ToolError("Comprueba que sea una guía de Costa Rica a escala 1:50 000.")
        items.append(dict(code=codes[0], name=str(f[names[0]]) if names else "", scale="1:50 000",
                          geometry=json.loads(geom.asJson())))
    if not items:
        raise ToolError("La guía está vacía.")
    path = C.index_cache(root, "cr", "1:50 000")
    C.save_index(path+".tmp", items)
    os.replace(path+".tmp", path)
    return len(items)
