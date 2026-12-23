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
# La pregunta por la transformación se calla sólo mientras trabaja la herramienta.
from qgis.core import QgsSettings
KEY, seen = "app/projections/promptWhenMultipleTransformsExist", []
QgsSettings().setValue(KEY, True)
tools.registry.tool("mira_el_ajuste", "Lee.", [])(lambda: seen.append(QgsSettings().value(KEY, type=bool)) or 1 / 0)
try:
    tools.registry.execute("mira_el_ajuste", {})
except Exception:  # noqa: BLE001 - falla a propósito: el ajuste vuelve igual
    pass
assert seen == [False] and QgsSettings().value(KEY, type=bool) is True, seen
# Volver a bajar lo mismo con su capa abierta: se quita la capa y, si otro programa tiene el archivo, se usa otro nombre.
import tempfile
from owen.tools import background
from qgis.core import QgsProject, QgsVectorFileWriter, QgsVectorLayer
path = os.path.join(tempfile.mkdtemp(), "censo.gpkg")
opts = QgsVectorFileWriter.SaveVectorOptions()
QgsVectorFileWriter.writeAsVectorFormatV3(QgsVectorLayer("Point?crs=EPSG:4326&field=a:int", "p", "memory"), path,
                                          QgsProject.instance().transformContext(), opts)
lyr = QgsVectorLayer(path + "|layername=censo", "Censo", "ogr")
assert lyr.isValid()
QgsProject.instance().addMapLayer(lyr)
lid = lyr.id()
assert background.free_file(path) == path and QgsProject.instance().mapLayer(lid) is None
background._in_use = lambda p: p == path          # otra ventana de QGIS lo tiene abierto
assert background.free_file(path) == path[:-5] + "_2.gpkg"
print("OK 7 BAD 0", flush=True)
os._exit(0)
