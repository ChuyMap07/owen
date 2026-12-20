"""Guardar y reabrir un proyecto real, con perfil temporal y sin acceso al modelo."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from qgis.core import QgsApplication, QgsProject, QgsVectorLayer
from qgis.PyQt.QtCore import Qt
from owen.core import session_pause as P, settings, i18n, share
from owen.core.schema import Step
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError
from owen.ui.automations import Automations
from owen.ui.chat_dock import ChatDock


def test(folder):
    project = QgsProject.instance()
    assert not P.key(project)
    i18n._STATE["lang"] = "es"
    source = folder/"sitios.geojson"
    source.write_text(json.dumps(dict(type="FeatureCollection", features=[
        dict(type="Feature", properties={"nota": "dato privado"},
             geometry=dict(type="Point", coordinates=[-98, 25]))])), encoding="utf-8")
    path = str(folder/"proyecto.qgz")
    layer = QgsVectorLayer(str(source), "Privada", "ogr")
    assert layer.isValid()
    project.addMapLayer(layer)
    lid = layer.id()
    project.setCrs(layer.crs())
    assert project.write(path)
    db = {}
    tools = QgisTools(None)
    read = settings.get

    def pref(k, default=None):
        return db.get(k, default) if k.startswith("pause/") else read(k, default)

    def finish():
        for _ in range(35):
            QgsApplication.processEvents()
        assert not dock.busy

    with patch.object(settings, "get", side_effect=pref), patch.object(settings, "set_", side_effect=db.__setitem__):
        dock = ChatDock(None, tools, lambda: None)
        dock.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
        dock.resize(465, 715)
        dock.show()
        dock.chat.clear()
        title = "Lista las capas y revisa los sitios"
        dock.chat.add_user(title)
        dock.agent.start_turn(title)
        execute = tools.registry.execute

        def stop(tool, args):
            if tool == "inspect_layer":
                raise ToolError("Lectura interrumpida")
            return execute(tool, args)

        with patch.object(tools.registry, "execute", side_effect=stop), patch.object(dock, "_log_failure"):
            dock._run_steps([Step("list_layers", {}), Step("inspect_layer", {"layer": lid})])
            finish()
        assert dock.save_pause.isVisible()
        dock.save_pause.click()
        k = P.key(project)
        raw = db[k]
        assert all(s not in raw for s in ("dato privado", "Privada", "sitios", lid, path, title))
        assert P.decode(raw, tools).done == 1
        if os.environ.get("OWEN_CAP"):
            QgsApplication.processEvents()
            dock.grab().save(str(Path(os.environ["OWEN_CAP"])/"sesion.png"))
        project.clear()
        assert not dock._checkpoint
        assert project.read(path)
        assert k == P.key(project)
        dlg = Automations(tools)
        dlg.restore.click()
        assert dlg.recovered.done == 1 and len(dlg.proposal) == 1
        dock._prepare_automation(dlg.proposal, dlg.recovered, dlg.pause_data)
        assert dock._pending[0].tool == "inspect_layer"
        dock._plan_card.b_cancel.click()
        assert db[k] == raw
        dock._prepare_automation(dlg.proposal, dlg.recovered, dlg.pause_data)
        with patch.object(tools.registry, "execute", wraps=execute) as actual, patch.object(dock, "_ask_model") as model:
            dock._plan_card.b_run.click()
            finish()
            assert actual.call_count == 1 and not model.called and not db[k]
        db[k] = raw
        dlg = Automations(tools)
        dlg.restore.click()
        dock._prepare_automation(dlg.proposal, dlg.recovered, dlg.pause_data)
        stamp = source.stat().st_mtime_ns
        os.utime(source, ns=(stamp, stamp+10000000000))
        with patch.object(tools.registry, "execute") as actual:
            dock._plan_card.b_run.click()
            finish()
            assert not actual.called and db[k] == raw
        dlg = Automations(tools)
        dlg.restore.click()
        assert not dlg.recovered
        with patch.object(dlg, "confirm", return_value=True):
            dlg.erase.click()
        assert not db[k]
        dock.close()
    print("OK pausa sin texto ni URI, reapertura, cancelación, consumo y caducidad")


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    try:
        with patch.object(settings, "data_dir", return_value=tmp), patch.object(
                settings,"mode",return_value=settings.MODE_RULES), patch.object(share,"flush_async"):
            test(Path(tmp))
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
