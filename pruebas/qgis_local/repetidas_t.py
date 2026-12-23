"""Capas con el mismo nombre: gana la última que cargó una herramienta; si las puso la persona, se pregunta."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.environ.get("OWEN_PLUGINS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
from qgis.core import QgsApplication, QgsProject, QgsVectorLayer
from qgis.gui import QgsMapCanvas

app = QgsApplication([], True)
app.initQgis()
from qgis.PyQt.QtWidgets import QMainWindow
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError

win, canvas = QMainWindow(), QgsMapCanvas()
tools = QgisTools(SimpleNamespace(mainWindow=lambda: win, mapCanvas=lambda: canvas, mapCanvases=lambda: [canvas], activeLayer=lambda: None))
project = QgsProject.instance()


def layer():
    lyr = QgsVectorLayer("Point?crs=EPSG:4326", "Censo 2020 por municipio, Colima", "memory")
    project.addMapLayer(lyr)
    return lyr.id()


@tools.registry.tool("carga_de_prueba", "Agrega una capa.", [])
def load():
    return {"id": layer()}


layer(), layer()
try:
    tools.resolve_layer("Censo 2020 por municipio, Colima")
    raise SystemExit("eligió sin preguntar entre dos capas de la persona")
except ToolError as exc:
    assert "Varias capas" in str(exc), exc
tools.registry.execute("carga_de_prueba", {})
last = tools.registry.execute("carga_de_prueba", {})["id"]
assert tools.resolve_layer("Censo 2020 por municipio, Colima").id() == last
layer()
assert tools.resolve_layer("Censo 2020 por municipio, Colima").id() == last
print("OK 3 BAD 0", flush=True)
os._exit(0)
