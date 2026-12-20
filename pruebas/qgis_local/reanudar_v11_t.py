"""Reanudación en un chat real, sin servidor, usando señales de los botones."""
import os
from tempfile import TemporaryDirectory
from unittest.mock import patch
from qgis.core import QgsApplication, QgsProject, QgsVectorLayer, Qgis
from qgis.PyQt.QtCore import Qt
from owen.core import settings, share, i18n
from owen.core.schema import Step
from owen.tools import background
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError
from owen.ui.chat_dock import ChatDock


def test():
    i18n._STATE["lang"] = "es"
    tools = QgisTools(None)
    project = QgsProject.instance()
    layer = QgsVectorLayer("Point?crs=EPSG:4326", "Estaciones", "memory")
    project.addMapLayer(layer)
    dock = ChatDock(None, tools, lambda: None)
    dock.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dock.resize(420, 630)
    dock.show()
    dock.chat.clear()
    dock.chat.add_user("Revisa las capas, sus sistemas de coordenadas y los campos de Estaciones")
    dock.agent.start_turn("Revisa las capas y sus sistemas de coordenadas")
    plan = [Step("list_layers", {}), Step("crs_report", {}), Step("inspect_layer", {"layer": layer.id()})]
    run = tools.registry.execute
    calls = []

    def execute(name, args):
        calls.append(name)
        if len(calls) == 2:
            raise ToolError("Lectura interrumpida")
        return run(name, args)

    def finish():
        for _ in range(30):
            QgsApplication.processEvents()
            if dock._exec is None:
                return
        raise AssertionError("El plan no se detuvo")

    with patch.object(tools.registry, "execute", side_effect=execute), patch.object(
            dock, "_ask_model") as model, patch.object(dock, "_log_failure"):
        dock._run_steps(plan)
        finish()
        assert dock._checkpoint.done == 1 and dock.resume_row.isVisible()
        assert calls == ["list_layers", "crs_report"]
        if os.environ.get("OWEN_V11_SNAPSHOT"):
            for _ in range(4):
                QgsApplication.processEvents()
            dock.grab().save(os.environ["OWEN_V11_SNAPSHOT"])
        dock.review_button.click()
        assert [s.tool for s in dock._pending] == ["crs_report", "inspect_layer"] and len(calls) == 2
        if os.environ.get("OWEN_V11_SNAPSHOT"):
            for _ in range(4):
                QgsApplication.processEvents()
            dock.grab().save(os.environ["OWEN_V11_SNAPSHOT"] + ".plan.png")
        dock._plan_card.b_run.click()
        finish()
        assert calls == ["list_layers", "crs_report", "crs_report", "inspect_layer"]
        assert dock._checkpoint is None and not dock.busy and not model.called
        assert "3 de 3" in dock.agent.messages[-1]["content"]
        assert "Estaciones" in dock.agent.messages[-1]["content"]
        dock._run_steps(plan)
        background.cancel_current()
        finish()
        assert dock._checkpoint.done == 0
        dock.review_button.click()
        layer.setName("Estaciones nuevas")
        dock._plan_card.b_run.click()
        assert not dock.busy and dock._checkpoint is None and len(calls) == 4
        dock._run_steps(plan)
        background.cancel_current()
        finish()
        dock.discard_button.click()
        assert not dock._checkpoint and not dock.resume_row.isVisible()
        dock._run_steps(plan)
        background.cancel_current()
        finish()
        dock.review_button.click()
        dock._plan_card.b_cancel.click()
        assert not dock.busy and not dock._checkpoint
        with patch("owen.core.checks.post_check", return_value="Capa sin datos"):
            dock._run_steps(plan)
            finish()
        assert not dock._checkpoint and len(calls) == 5 and not model.called
        dock._run_steps(plan)
        background.cancel_current()
        finish()
        project.clear()
        assert not dock._checkpoint and not dock.agent.messages
    dock.close()
    print("OK", Qgis.QGIS_VERSION, "error, reanudación, pausa, descarte, caducidad y aviso")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        with patch.object(settings, "data_dir", return_value=folder), patch.object(
                settings, "mode", return_value=settings.MODE_RULES), patch.object(share, "flush_async"):
            test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
