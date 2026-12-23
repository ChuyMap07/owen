"""Prueba la ventana de WhatsApp y sus órdenes en QGIS sin credenciales ni tráfico."""
import os
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

from qgis.core import QgsProject, QgsApplication
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import QDialog, QPlainTextEdit, QToolButton
from owen.core import i18n
from owen.tools.qgis_tools import QgisTools
from owen.tools.mobile_map import add_points, utm
from owen.ui.mobile_dialog import MobileDialog, WA_HELP, WA_LOCATION


def test():
    i18n._STATE["lang"] = "es"
    assert "500000.00" in utm("/utm 0 -99")
    for lat, lon, epsg in [(60, 4, 32632), (72, 10, 32633), (73, 21, 32635), (80, 33, 32637),
                           (-34, -58, 32721), (0, 180, 32660), (0, -180, 32601)]:
        assert "EPSG:%d" % epsg in utm("/utm %s %s" % (lat, lon))
    for value in ("84 1", "-81 1", "0 181", "NaN 0", "0 0 0", "1,2 1"):
        assert "Usa" in utm("/utm "+value)
    dock = QDialog()
    dock.tools = QgisTools(None)
    project = dock.tools.project
    dock.connect_btn, dock.whatsapp_action = QToolButton(), QToolButton()
    dock.busy, dock.attachments, dock._checkpoint, dock._recorder = False, [], None, None
    dock.input = QPlainTextEdit()
    received, sent, panels = [], [], []
    dock._send_text = received.append
    dock.open_sites = lambda: panels.append("sitios")
    dock.open_plugins = lambda: panels.append("complementos")
    dock.open_sources = lambda: panels.append("fuentes")
    dock.open_data_hub = panels.append
    poll = SimpleNamespace(events=Queue(), stop=Event(), send=lambda i, text: sent.append((i, text)) or True)
    dlg = MobileDialog(dock, whatsapp=True)
    for w in (dlg, dock):
        w.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dlg.show()

    def capture(name):
        QgsApplication.processEvents()
        if os.environ.get("OWEN_CAP"):
            assert dlg.grab().save(str(Path(os.environ["OWEN_CAP"])/(name+".png")))

    capture("wa13inicio")
    dlg.address.setText("http://invalido.example.org")
    dlg.token.setText("z"*43)
    dlg.connect_bot()
    assert not dlg.session and not dlg.token.text()
    dlg.address.setText("https://owen.example.org")
    dlg.token.setText("z"*43)
    with patch("owen.core.whatsapp.Poller", return_value=poll):
        dlg.connect_bot()
    assert not dlg.token.text() and not dlg.address.text()
    session = dlg.session
    poll.events.put(("ready", "0246"))

    def send(text):
        poll.events.put(("message", {"update_id": session.last+1, "date": session.start, "text": text}))
        dlg.tick()

    send("/sitios")
    send("/vincular "+session.code)
    assert not sent and dlg.approve.isVisible() and "0246" in dlg.status.text()
    dlg.pair()
    send("/capas")
    assert "desactivados" in sent[-1][1]
    send("/utm 0 -99")
    assert "500000.00" in sent[-1][1]
    send("/distancia 0 0 0 1")
    assert "111319.49" in sent[-1][1]
    for cmd in ("/owen elimina la capa", "Prioriza sitios", "/sitios extra", "/python"):
        send(cmd)
        assert sent[-1] == ("whatsapp", WA_HELP+" "+WA_LOCATION)
    send("/punto -93 14")
    assert "Ejemplo" in sent[-1][1] and not session.orders
    send("/punto 26.081 -98.295")
    send("/sitios")
    assert not project.mapLayers() and not panels and dlg.inbox.count() == 2
    capture("wa13")
    with patch.object(dlg, "confirm", return_value=False):
        dlg.take(True)
    assert not project.mapLayers() and len(session.orders) == 2
    with patch.object(dlg, "confirm", return_value=True):
        dlg.take(True)
        layer, = project.mapLayers().values()
        p = next(layer.getFeatures()).geometry().asPoint()
        assert layer.crs().authid() == "EPSG:4326" and (p.x(), p.y()) == (-98.295, 26.081)
        dock.tools._undo[-1][1]()
        assert not project.mapLayers()
        dlg.take(True)
        for cmd in ("/fuentes", "/complementos", "/comparar"):
            send(cmd)
            dlg.take(True)
    send("/punto 10 20")
    with patch.object(dlg, "confirm", side_effect=lambda _: send("/cancelar") or True):
        dlg.take(True)
    assert not project.mapLayers() and not session.orders
    try:
        add_points(dock.tools, ["/punto 0 0", "/punto 90 181"])
        raise AssertionError
    except ValueError:
        pass
    assert not project.mapLayers()
    dlg.show()
    send("/punto 26.08155000 -98.29500000")
    assert not dlg.batch.isVisible()
    send("/sitios")
    send("/punto 26.09413700 -98.31249200")
    assert dlg.batch.isVisible() and "2 puntos" in dlg.batch.text()
    capture("campo13")
    with patch.object(dlg, "confirm_text", return_value=False):
        dlg.batch.click()
    assert len(session.orders) == 3 and not project.mapLayers()

    def while_reviewing(prompt):
        assert "26.08155000" in prompt and "26.09413700" in prompt and "/sitios" not in prompt
        send("/punto 1 2")
        return True

    with patch.object(dlg, "confirm_text", side_effect=while_reviewing):
        dlg.batch.click()
    layer, = project.mapLayers().values()
    attrs = sorted(f.attributes() for f in layer.getFeatures())
    assert attrs == [[1, 26.08155, -98.295], [2, 26.094137, -98.312492]], attrs
    assert [o.text for o in session.orders] == ["/sitios", "/punto 1 2"]
    dock.tools._undo[-1][1]()
    send("/punto 3 4")
    with patch.object(dlg, "confirm_text", side_effect=lambda _: send("/cancelar") or True):
        dlg.batch.click()
    assert not project.mapLayers() and not session.orders
    assert not received and panels == ["sitios", "fuentes", "complementos", "versions"]
    assert all(owner == "whatsapp" and "26.081" not in msg for owner, msg in sent)
    send("/desconectar")
    assert poll.stop.is_set() and dlg.poller is None
    dlg.close()
    dock.close()


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    try:
        test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
print("OK 1 BAD 0")
