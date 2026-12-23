"""Bandeja de Telegram bajo QGIS con una conexión sustituida, sin cuentas reales."""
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
from owen.tools.app_tools import read_fields
from owen.tools.registry import ToolError
from owen.ui.mobile_dialog import MobileDialog, distance


def test():
    i18n._STATE["lang"] = "es"
    assert "111319.49" in distance("/distancia 0 0 0 1")
    assert "Ejemplo" in distance("/distancia 91 0 0 1")
    project = QgsProject.instance()
    dock = QDialog()
    dock.tools = SimpleNamespace(project=project)
    dock.connect_btn, dock.mobile_action = QToolButton(), QToolButton()
    dock.busy, dock.attachments, dock._checkpoint, dock._recorder = False, [], None, None
    dock.input = QPlainTextEdit()
    received, sent = [], []
    dock._send_text = received.append
    poll = SimpleNamespace(events=Queue(), stop=Event(), send=lambda i, text: sent.append((i, text)) or True)
    dlg = MobileDialog(dock)
    for w in (dlg, dock):
        w.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dlg.show()
    dlg.token.setText("987654"+":"+"a"*32)
    try:
        read_fields(dlg)
        raise AssertionError
    except ToolError:
        pass
    with patch("owen.ui.mobile_dialog.telegram_bot.Poller", return_value=poll):
        dlg.connect_bot()
    assert not dlg.token.text()
    session = dlg.session
    poll.events.put(("ready", "OwenEnsayoBot"))

    def send(i, text, uid=1313):
        message = {"chat": {"type": "private", "id": uid}, "from": {"id": uid, "is_bot": False},
                   "date": session.start, "text": text}
        poll.events.put(("message", {"update_id": i, "message": message}))
        dlg.tick()

    send(1, "/vincular "+session.code)
    assert not sent and dlg.approve.isVisible()
    dlg.counts.setChecked(True)
    dlg.pair()
    send(2, "/capas")
    assert sent[-1] == (1313, "Capas del proyecto · 0")
    send(3, "/estado", uid=1414)
    assert len(sent) == 2
    send(4, "Prioriza sitios para una clínica")
    send(5, "Busca escuelas de OSM en la vista actual")
    assert not received and dlg.inbox.count() == 2 and all("escuelas" not in msg for _, msg in sent)
    QgsApplication.processEvents()
    if os.environ.get("OWEN_CAP"):
        assert dlg.grab().save(str(Path(os.environ["OWEN_CAP"])/"bandeja13.png"))
    dock.input.setPlainText("borrador")
    dlg.take(True)
    assert not received and len(session.orders) == 2
    dock.input.clear()
    with patch.object(dlg, "confirm", return_value=False):
        dlg.take(True)
    assert not received and len(session.orders) == 2
    with patch.object(dlg, "confirm", return_value=True):
        dlg.take(True)
    assert received == ["Prioriza sitios para una clínica"]
    project.clear()
    assert not session.orders and poll.stop.is_set() and dlg.poller is None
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
