"""Valores reales de las capas en las expresiones, rampa de altitud, color de líneas, deshacer lo oculto y rutas (2.81.0)."""
import os
import sys
import tempfile
from types import SimpleNamespace

sys.path.insert(0, os.environ.get("OWEN_PLUGINS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
import numpy as np
from osgeo import gdal, osr
from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsVectorLayer
from qgis.gui import QgsMapCanvas

app = QgsApplication([], True)
app.initQgis()
from qgis.PyQt.QtWidgets import QMainWindow
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

win, canvas = QMainWindow(), QgsMapCanvas()
tools = QgisTools(SimpleNamespace(mainWindow=lambda: win, mapCanvas=lambda: canvas, mapCanvases=lambda: [canvas], activeLayer=lambda: None))
run, project = tools.registry.execute, QgsProject.instance()


def layer(kind, name, fields, rows):
    lyr = QgsVectorLayer("%s?crs=EPSG:32614&%s" % (kind, "&".join("field=" + f for f in fields)), name, "memory")
    for wkt, attrs in rows:
        f = QgsFeature(lyr.fields())
        f.setAttributes(attrs)
        f.setGeometry(QgsGeometry.fromWkt(wkt))
        lyr.dataProvider().addFeatures([f])
    project.addMapLayer(lyr)
    return lyr


trees = layer("Point", "Arbolado", ["Especie:string", "altura:double"],
              [("Point(%d 0)" % i, ["Álamo" if i % 2 else "Pino", 3.0 + i]) for i in range(10)])
roads = layer("LineString", "Calles", ["jerarquia:string"], [("LineString(0 0, 9 9)", ["Primaria"])])

# «especie = 'alamo'» encuentra el campo «Especie» y el valor «Álamo».
assert run("count_features", {"layer": "Arbolado", "expression": "\"especie\" = 'alamo'"})["count"] == 5
assert run("count_features", {"layer": "Arbolado", "expression": "\"ESPECIE\" = 'pino' AND \"Altura\" > 4"})["count"] == 4
try:
    run("count_features", {"layer": "Arbolado", "expression": "\"Especie\" > 3"})
    raise SystemExit("comparó un texto con mayor que")
except ToolError as exc:
    assert "texto" in str(exc), exc
lines = tools.values_context()
assert "VALORES [%s] Especie: Pino | Álamo" % trees.id() in lines or "Especie: Álamo | Pino" in lines, lines

# El color de contorno de una línea es el color de la línea.
run("set_layer_style", {"layer": "Calles", "stroke_color": "rojo"})
assert roads.renderer().symbol().color().red() > 180 and roads.renderer().symbol().color().blue() < 90

# Ocultar una capa se puede deshacer.
node = project.layerTreeRoot().findLayer(roads.id())
run("set_layer_visibility", {"layer": "Calles", "visible": False})
assert not node.itemVisibilityChecked()
run("undo_last_change", {})
assert node.itemVisibilityChecked()

# La rampa de altitud no viene en QGIS: la pone Owen.
path = os.path.join(tempfile.mkdtemp(), "terreno.tif")
ds = gdal.GetDriverByName("GTiff").Create(path, 20, 20, 1, gdal.GDT_Float32)
ds.SetGeoTransform((0, 1, 0, 20, 0, -1))
srs = osr.SpatialReference()
srs.ImportFromEPSG(32614)
ds.SetProjection(srs.ExportToWkt())
ds.GetRasterBand(1).WriteArray(np.arange(400, dtype="float32").reshape(20, 20))
ds = None
dem = QgsRasterLayer(path, "Terreno")
project.addMapLayer(dem)
run("set_raster_style", {"layer": "Terreno", "ramp": "terreno"})
items = dem.renderer().shader().rasterShaderFunction().colorRampItemList()
first, last = items[0].color, items[-1].color
assert first.green() > first.red() and min(last.red(), last.green(), last.blue()) > 240, (first.name(), last.name())
print("OK")
