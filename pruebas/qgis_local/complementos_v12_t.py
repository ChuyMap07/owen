"""Complemento de ensayo añadido durante la sesión. Menú Qt y algoritmo reales, sin tocar el perfil."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from qgis import utils
from qgis.core import (QgsApplication, QgsProcessingProvider, QgsProcessingAlgorithm,
                       QgsProcessingOutputNumber, QgsProcessingParameterNumber, QgsProject)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPixmap
from qgis.PyQt.QtWidgets import QMainWindow
from owen.core import i18n
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError
from owen.ui.plugins_dialog import PluginsDialog, plugin_icon


class Distance(QgsProcessingAlgorithm):
    def name(self):
        return "metros"

    def displayName(self):
        return "Convertir distancia a metros"

    def createInstance(self):
        return Distance()

    def initAlgorithm(self, config=None):
        self.addParameter(QgsProcessingParameterNumber("KM", "Kilómetros"))
        self.addOutput(QgsProcessingOutputNumber("M", "Metros"))

    def processAlgorithm(self, parameters, context, feedback):
        return {"M": 1000 * self.parameterAsDouble(parameters, "KM", context)}


class Provider(QgsProcessingProvider):
    def id(self):
        return "ensayo"

    def name(self):
        return "Unidades"

    def loadAlgorithms(self):
        self.addAlgorithm(Distance())


def test():
    i18n._STATE["lang"] = "es"
    tools = QgisTools(None)
    run = tools.registry.execute
    assert tools.registry.risk_of("list_plugins") == "read"
    assert tools.registry.risk_of("open_plugin_tool") == "edit"
    main = QMainWindow()
    menu = main.menuBar().addMenu("Complementos")
    action = menu.addMenu("Control de campo").addAction("Abrir libreta")
    other = menu.addMenu("Otro complemento").addAction("Publicar")
    fired = []
    action.triggered.connect(lambda: fired.append("ok"))
    other.triggered.connect(lambda: fired.append("bad"))
    provider = Provider()
    registry = QgsApplication.processingRegistry()
    assert registry.addProvider(provider)
    names = {"campo": "Control de campo", "off": "Análisis de relieve", "otro": "Otro complemento"}
    active = ["otro"]
    plugins = {"otro": SimpleNamespace(action=other)}
    def meta(key, field):
        return {"name": names[key], "version": "1.0", "description": "Herramientas de prueba para el proyecto.",
                "icon": {"campo": "icono.png", "off": "../ajeno.png"}.get(key, "")}[field]
    home = TemporaryDirectory()
    pix = QPixmap(32, 32)
    pix.fill(QColor("#cc2200"))
    for key in names:
        (Path(home.name)/key).mkdir()
    assert pix.save(str(Path(home.name)/"campo"/"icono.png")) and pix.save(str(Path(home.name)/"ajeno.png"))
    action.setIcon(QIcon(pix))
    try:
        with patch.multiple(utils, plugins=plugins, available_plugins=list(names), active_plugins=active,
                            pluginMetadata=meta, plugin_paths=[home.name], iface=SimpleNamespace(mainWindow=lambda: main)):
            dlg = PluginsDialog(tools)
            dlg.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
            dlg.show()
            assert not run("list_plugins", dict(plugin="campo"))["plugins"][0]["active"]
            active.append("campo")
            plugins["campo"] = SimpleNamespace(actions=[action], provider=provider)
            dlg.refresh()
            assert dlg.options and {t["kind"] for t in dlg.options} == {"menu", "processing"}, dlg.options
            # iconos: el propio del complemento, nunca un archivo de fuera de su carpeta, y uno genérico para los demás
            assert plugin_icon("campo") and plugin_icon("off") is None and plugin_icon("otro") is None
            assert all(not dlg.plugins.item(i).icon().isNull() for i in range(dlg.plugins.count()))
            shown = [dlg.actions.item(i).icon().pixmap(20, 20).toImage() for i in range(dlg.actions.count())]
            red = [im.pixelColor(im.width()//2, im.height()//2).name() == "#cc2200" for im in shown]
            assert red == [t["kind"] == "menu" for t in dlg.options], (red, dlg.options)
            dlg.query.setText("metros")
            assert dlg.plugins.count() == 1 and dlg.actions.count() == 1
            dlg.query.clear()
            QgsApplication.processEvents()
            if os.environ.get("OWEN_CAP"):
                assert dlg.grab().save(str(Path(os.environ["OWEN_CAP"])/"plugins12.png"))
            p = run("list_plugins", {"plugin": "Control de campo"})["plugins"][0]
            alg, act = p["tools"]
            assert alg["id"] == "ensayo:metros" and act["name"] == "Abrir libreta", p
            assert run("describe_algorithm", {"algorithm": alg["id"]})["parameters"][0]["name"] == "KM"
            result = run("run_processing", {"algorithm": alg["id"], "parameters": {"KM": 7}})
            assert result["values"]["M"] == 7000, result
            opened = []
            stub = SimpleNamespace(execAlgorithmDialog=lambda k, params: opened.append(k))
            with patch.dict("sys.modules", {"processing": stub}):
                run("open_plugin_tool", {"plugin": "campo", "option": alg["id"]})
                assert opened == [alg["id"]]
            dlg.actions.setCurrentRow(1)
            with patch.object(dlg, "confirm_action", return_value=False):
                dlg.activate()
            QgsApplication.processEvents()
            assert not fired
            action.setEnabled(False)
            for tool, args in [("run_app_action", {"plugin": "campo", "action": "Publicar"}),
                               ("open_plugin_tool", {"plugin": "off", "option": alg["id"]}),
                               ("open_plugin_tool", {"plugin": "campo", "option": act["id"]})]:
                try:
                    run(tool, args)
                    raise AssertionError
                except ToolError:
                    pass
            action.setEnabled(True)
            with patch.object(dlg, "confirm_action", return_value=True):
                dlg.activate()
            QgsApplication.processEvents()
            assert fired == ["ok"], dlg.info.text()
            active.remove("campo")
            assert not run("list_plugins", {"plugin": "campo"})["plugins"][0]["tools"]
            dlg.close()
    finally:
        registry.removeProvider(provider)
        main.close()


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    try:
        test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
print("OK 1 BAD 0")
