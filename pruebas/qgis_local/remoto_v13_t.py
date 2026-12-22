"""Mensajes sintéticos, proveedor de reglas real y un proyecto local transitorio."""
import os
import time
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from qgis.core import QgsApplication, QgsProject, QgsVectorLayer, QgsGeometry, QgsFeature
from qgis.PyQt.QtCore import Qt
from owen.core import i18n, settings, share, remote
from owen.core.schema import Step
from owen.tools.qgis_tools import QgisTools
from owen.ui.chat_dock import ChatDock
from owen.ui.mobile_dialog import MobileDialog


def test(tmp):
    i18n._STATE["lang"] = "es"
    iface = MagicMock()
    iface.mainWindow.return_value = None
    tools = QgisTools(iface)
    project = tools.project
    layer = QgsVectorLayer("Point?crs=EPSG:32614&field=poblacion:integer", "Escuelas", "memory")
    for n in (30, 90):
        f = QgsFeature(layer.fields())
        f.setAttributes([n])
        f.setGeometry(QgsGeometry.fromWkt("POINT (500000 %d)" % n))
        assert layer.dataProvider().addFeatures([f])[0]
    project.addMapLayer(layer)
    iface.activeLayer.return_value = layer
    dock = ChatDock(iface, tools, lambda: None)
    dlg = dock._mobile = MobileDialog(dock)
    for w in (dock, dlg):
        w.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dock.show()
    dock.mobile_action.trigger()
    sent = []
    keys = []
    def record(uid, text, buttons=None):
        if buttons:
            keys.append({b["text"]: b["callback_data"] for b in buttons[0]})
        sent.append((uid, text))
        return True
    poll = SimpleNamespace(events=Queue(), stop=Event(), send=record)
    dlg.token.setText("123456:"+"a"*32)
    with patch("owen.ui.mobile_dialog.telegram_bot.Poller", return_value=poll):
        dlg.connect_bot()
    s = dlg.session
    poll.events.put(("ready", "PruebaLocalBot"))

    def send(text, uid=101):
        msg = {"chat": {"id": uid, "type": "private"}, "from": {"id": uid, "is_bot": False},
               "date": int(s.clock()), "text": text}
        poll.events.put(("message", {"message": msg, "update_id": s.last+1}))
        dlg.tick()

    def tap(data, uid=101):
        msg = {"chat": {"id": 101, "type": "private"}, "date": int(s.clock())}
        cb = {"from": {"id": uid, "is_bot": False}, "message": msg, "data": data}
        poll.events.put(("message", {"callback_query": cb, "update_id": s.last+1}))
        dlg.tick()

    def wait(condition):
        end = time.monotonic()+15
        while time.monotonic() < end:
            QgsApplication.processEvents()
            if condition():
                return
            time.sleep(.015)
        raise AssertionError((sent[-2:], dock.agent.messages[-2:]))

    def propose(command):
        count = len(sent)
        send(command)
        wait(lambda: len(sent) > count)
        assert "/aprobar " in sent[-1][1], (sent[-1], dock.agent.messages[-2:])
        return sent[-1][1].splitlines()[-1]

    send("/vincular "+s.code)
    assert not dlg.remote.isChecked() and not s.remote_until
    dlg.remote.setChecked(True)
    assert not dlg.maps.isChecked()
    with patch("qgis.PyQt.QtWidgets.QFileDialog.getExistingDirectory", return_value=tmp):
        dlg.choose.click()
    assert dlg.folder == os.path.realpath(tmp)
    QgsApplication.processEvents()
    if os.environ.get("OWEN_CAP"):
        assert dlg.grab().save(str(Path(os.environ["OWEN_CAP"])/"control13.png"))
    dlg.approve.click()
    assert s.remote_until and not s.share_answers
    dlg.background.click()
    send("/mapa")
    assert "desactivado" in sent[-1][1] and not dlg.preview.job
    send("/utm 0 -99")
    assert "500000.00" in sent[-1][1]
    send("Lista las capas")
    wait(lambda: not dock.busy)
    assert dock.agent.current_request() == "Lista las capas" and "Escuelas" in sent[-1][1], sent
    send("Estadísticas del campo poblacion de Escuelas")
    wait(lambda: not dock.busy)
    assert "media 60" in sent[-1][1], (sent[-1], dock.agent.messages[-2:])
    token = propose("Crea un buffer de 500 metros alrededor de Escuelas")
    assert len(project.mapLayers()) == 1 and "500" in sent[-1][1]
    send("/cancelar")
    send(token)
    assert len(project.mapLayers()) == 1 and not dock.busy
    node = project.layerTreeRoot().findLayer(layer.id())
    propose("Oculta la capa Escuelas")
    old = keys[-1]
    tap(old["Aceptar"], 102)
    assert node.isVisible() and dock.busy
    tap(old["Modificar"])
    assert node.isVisible() and not dock.busy and "petición completa" in sent[-1][1]
    propose("Oculta la capa Escuelas")
    tap(old["Aceptar"])
    assert node.isVisible() and dock.busy
    tap(keys[-1]["Cancelar"])
    assert node.isVisible() and not dock.busy
    token = propose("Oculta la capa Escuelas")
    assert node.isVisible()
    send(token, uid=102)
    send("/aprobar incorrecto")
    assert node.isVisible() and dock.busy
    send(token)
    wait(lambda: not dock.busy)
    assert not node.isVisible()
    send(token)
    assert "No hay" in sent[-1][1]
    token = propose("Muestra la capa Escuelas")
    layer.setName("Escuelas renombradas")
    send(token)
    assert not node.isVisible() and not dock.busy and sent[-1][1] == remote.STALE
    layer.setName("Escuelas")
    token = propose("Muestra la capa Escuelas")
    layer.dataChanged.emit()
    send(token)
    assert not node.isVisible() and not dock.busy and sent[-1][1] == remote.STALE
    token = propose("Muestra la capa Escuelas")
    send("/cancelar")
    send(token)
    assert not node.isVisible() and not dock.busy
    token = propose("Pinta la capa Escuelas de azul")
    tap(keys[-1]["Aceptar"])
    wait(lambda: not dock.busy)
    assert layer.renderer().symbol().color().blue() > layer.renderer().symbol().color().red()
    token = propose("Exporta la capa Escuelas a GeoPackage")
    assert not list(Path(tmp).glob("owen_*.gpkg"))
    send(token)
    wait(lambda: not dock.busy)
    saved, = Path(tmp).glob("owen_*.gpkg")
    assert QgsVectorLayer(str(saved), "guardada", "ogr").featureCount() == 2
    assert saved.name in sent[-1][1] and tmp not in sent[-1][1]
    for step in [Step("run_pyqgis", {"code": "pass"}), Step("undo_last_change", {}),
                 Step("export_layer", {"layer": layer.id(), "overwrite": True}),
                 Step("export_layer", {"layer": layer.id(), "path": "destino.gpkg"}),
                 Step("count_features", {"layer": layer.id(), "expression": "1=1"})]:
        try:
            remote.Proposal(tools, [Step("list_layers", {}), step], s)
            raise AssertionError
        except ValueError:
            pass
    dock.input.setPlainText("borrador")
    send("Lista las capas")
    assert dock.input.toPlainText() == "borrador" and len(s.orders) == 1
    dock.input.clear()
    send("/cancelar")
    token = propose("Muestra la capa Escuelas")
    dock._remote_turn.proposal.until = 0
    dlg.tick()
    send(token)
    assert not dock.busy and not node.isVisible()
    propose("Muestra la capa Escuelas")
    project.clear()
    assert poll.stop.is_set() and not dock.busy and not dlg.session
    assert all(uid == 101 for uid, _ in sent)
    dock.close()


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        with patch.object(settings, "data_dir", return_value=folder), patch.object(
                settings, "mode", return_value=settings.MODE_RULES), patch.object(share, "flush_async"):
            test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
print("OK 1 BAD 0")
