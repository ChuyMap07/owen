"""Control completo desde Telegram con mensajes simulados: planes, cola, archivos, campo, voz y reconexión."""
import os
import time
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from threading import Event
from unittest.mock import MagicMock, patch

from qgis.core import (QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsRectangle, QgsSettings,
                       QgsVectorLayer)
from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QImage
from qgis.PyQt.QtWidgets import QDialog

from owen.core import i18n, phone_link, settings, share
from owen.tools.qgis_tools import QgisTools
from owen.ui.chat_dock import ChatDock
from owen.ui.mobile_dialog import MobileDialog

TOKEN = "123456:"+"a"*32
ME = 101


class FakePoller:
    def __init__(self, token, persistent=False):
        self.events, self.stop, self.persistent, self.protect = Queue(), Event(), persistent, True
        self.sent, self.maps, self.files, self.menus, self.fetches, self.typed = [], [], [], [], [], 0

    def send(self, uid, text, keyboard=None):
        assert uid == ME
        self.sent.append((text, {b["text"]: b["callback_data"] for row in keyboard or [] for b in row}))
        return True

    def send_map(self, uid, jpeg, caption=""):
        assert jpeg[:2] == b"\xff\xd8" and len(jpeg) < 2_000_000
        self.maps.append(caption)
        return True

    def send_file(self, uid, path, caption=""):
        assert os.path.isfile(path)
        self.files.append(path)
        return True

    def typing(self, _uid):
        self.typed += 1
        return True

    def menu(self, _uid, commands):
        assert all(c.islower() and 1 <= len(d) <= 256 for c, d in commands)
        self.menus.append(commands)

    def fetch(self, uid, file_id, tag):
        self.fetches.append((file_id, tag))


def test(tmp):
    from qgis.analysis import QgsNativeAlgorithms
    registry = QgsApplication.processingRegistry()
    if not registry.providerById("native"):
        assert registry.addProvider(QgsNativeAlgorithms())
    i18n._STATE["lang"] = "es"
    down = os.path.join(tmp, "Descargas")
    os.makedirs(down)
    settings.set_download_dir(down)
    iface = MagicMock()
    iface.mainWindow.return_value = None
    tools = QgisTools(iface)
    project = tools.project

    def schools():
        layer = QgsVectorLayer("Point?crs=EPSG:32614&field=poblacion:integer", "Escuelas", "memory")
        for n in (30, 90):
            f = QgsFeature(layer.fields())
            f.setAttributes([n])
            f.setGeometry(QgsGeometry.fromWkt("POINT (50000%d %d)" % (n, n)))
            assert layer.dataProvider().addFeatures([f])[0]
        layer.updateExtents()
        project.addMapLayer(layer)
        iface.activeLayer.return_value = layer
        return layer
    layer = schools()
    from qgis.gui import QgsMapCanvas
    canvas = QgsMapCanvas()
    canvas.resize(400, 300)
    canvas.setLayers([layer])
    canvas.setDestinationCrs(layer.crs())
    canvas.setExtent(QgsRectangle(5000000, -100, 5000200, 200))
    iface.mapCanvas.return_value = canvas
    dock = ChatDock(iface, tools, lambda: None)
    dlg = dock._mobile = MobileDialog(dock)
    for w in (dock, dlg):
        w.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dock.show()
    dlg.show()
    made = []

    def poller(*args, **kw):
        made.append(FakePoller(*args, **kw))
        return made[-1]
    patcher = patch("owen.ui.mobile_dialog.telegram_bot.Poller", poller)
    patcher.start()
    dlg.token.setText(TOKEN)
    dlg.connect_bot()
    poll, s = made[-1], dlg.session
    counter = [0]
    poll.events.put(("ready", "PruebaLocalBot"))
    dlg.tick()
    assert dlg.qr.isVisible() and not dlg.qr.pixmap().isNull()

    def raw(uid=ME, **extra):
        counter[0] += 1
        msg = {"chat": {"id": uid, "type": "private"}, "from": {"id": uid, "is_bot": False},
               "date": int(time.time())}
        msg.update(extra)
        made[-1].events.put(("message", {"message": msg, "update_id": counter[0]}))
        dlg.tick()

    def send(text, uid=ME):
        raw(uid, text=text)

    def tap(data, uid=ME):
        counter[0] += 1
        msg = {"chat": {"id": ME, "type": "private"}, "date": int(time.time())}
        made[-1].events.put(("message", {"callback_query": {"from": {"id": uid, "is_bot": False}, "message": msg,
                                                            "data": data}, "update_id": counter[0]}))
        dlg.tick()

    def wait(condition, seconds=40):
        end = time.monotonic()+seconds
        while time.monotonic() < end:
            QgsApplication.processEvents()
            if condition():
                return
            time.sleep(.01)
        raise AssertionError((made[-1].sent[-3:], dock.agent.messages[-3:]))

    def ask(command):
        """Manda la orden y espera la respuesta: plan por aprobar o resultado."""
        n = len(made[-1].sent)
        send(command)
        wait(lambda: len(made[-1].sent) > n and (not dock.busy or "Aceptar" in made[-1].sent[-1][1]))
        return made[-1].sent[-1]

    # Vincular con el enlace del QR. Un extraño con el código equivocado no entra.
    send("/start "+"0"*12, uid=55)
    assert s.candidate is None
    send("/start "+s.code)
    assert s.candidate == ME and not dlg.qr.isVisible()
    assert not dlg.full.isChecked() and not dlg.keep.isChecked()       # nada activado de antemano
    dlg.remote.setChecked(True)
    dlg.full.setChecked(True)
    assert dlg.keep.isChecked() and dlg.files.isChecked() and dlg.field.isVisible() and not dlg.answers.isVisible()
    if os.environ.get("OWEN_CAP"):
        QgsApplication.processEvents()
        assert dlg.grab().save(str(Path(os.environ["OWEN_CAP"])/"celular_permisos.png"))
    dlg.approve.click()
    assert s.full and s.keep and s.field and s.share_files and poll.menus and not poll.protect and poll.persistent
    saved = (Path(settings.data_dir())/phone_link.FILE)
    record = phone_link.load(settings.data_dir())
    assert record["owner"] == ME and record["token"] == TOKEN and record["full"] and saved.is_file()
    if os.name != "nt":
        assert saved.stat().st_mode & 0o077 == 0
    dlg.reject()                                  # cerrar la ventana no corta el teléfono recordado
    assert dlg.session is s
    print("OK vinculación")

    # Consulta: corre sola. Cambio: espera Aceptar y nadie más puede pulsarlo.
    text, _ = ask("Lista las capas")
    assert "Escuelas" in text, text
    dock.input.setPlainText("borrador mío")
    text, keys = ask("Crea un buffer de 500 metros alrededor de Escuelas")
    assert dock.input.toPlainText() == "borrador mío"
    dock.input.clear()
    assert "500" in text and set(keys) == {"Aceptar", "Modificar", "Cancelar"} and len(project.mapLayers()) == 1, text
    tap(keys["Aceptar"], uid=55)
    assert len(project.mapLayers()) == 1 and dock._exec is None
    tap(keys["Aceptar"])
    wait(lambda: not dock.busy)
    text, keys = poll.sent[-1]
    assert len(project.mapLayers()) == 2 and {"Ver el mapa", "Deshacer"} == set(keys), (text, keys)
    tap(keys["Ver el mapa"])
    wait(lambda: poll.maps)
    tap(keys["Deshacer"])
    assert len(project.mapLayers()) == 1 and "Restaurado" in poll.sent[-1][0]
    ask("Crea un buffer de 200 metros alrededor de Escuelas")
    send("No")                                    # contestar escribiendo
    assert not dock.busy and len(project.mapLayers()) == 1
    ask("Crea un buffer de 200 metros alrededor de Escuelas")
    send("Sí, hazlo")
    wait(lambda: not dock.busy)
    assert len(project.mapLayers()) == 2, poll.sent[-1]
    ask("Crea un buffer de 300 metros alrededor de Escuelas")
    old = poll.sent[-1][1]["Aceptar"]
    ask("Pinta la capa Escuelas de rojo")         # otra petición descarta el plan anterior
    assert "Aceptar" in poll.sent[-1][1] and any("Descarté" in t for t, _k in poll.sent[-3:])
    tap(old)
    assert dock._exec is None and len(project.mapLayers()) == 2
    send("ok")
    wait(lambda: not dock.busy)
    assert layer.renderer().symbol().color().red() > 150
    print("OK planes")

    # Lo que no se puede hacer desde lejos.
    from owen.core import remote_full
    from owen.core.agent import AUTO, Decision
    from owen.core.schema import Step
    for step in (Step("run_pyqgis", {"code": "1"}), Step("delete_layout", {"layout": "x"}),
                 Step("add_layer_from_file", {"path": "https://example.org/x.zip"}),
                 Step("add_layer_from_file", {"path": "\\\\servidor\\x.shp"}),
                 Step("export_layer", {"layer": "Escuelas", "overwrite": True})):
        try:
            remote_full.check(tools.registry, step)
            raise AssertionError(step)
        except remote_full.DeskOnly:
            pass
    from owen.ui.remote_turn import RemoteTurn
    turn = dock._remote_turn = RemoteTurn(dlg)
    turn.decision(Decision(AUTO, steps=[Step("list_layers", {}), Step("run_pyqgis", {"code": "1"})]))
    assert dock._remote_turn is None and "frente a QGIS" in poll.sent[-1][0]
    names = set(tools.registry.names())
    # Si una herramienta cambia de nombre hay que cambiarlo también en DESK_ONLY.
    assert not {n for n in remote_full.DESK_ONLY if n not in names}, remote_full.DESK_ONLY - names
    print("OK límites")

    # Archivos: la capa en KML y un layout, que además llega como imagen al crearlo.
    send("Mándame la capa Escuelas en KML")
    assert poll.files[-1].endswith("Escuelas.kml"), poll.sent[-1]
    maps = len(poll.maps)
    text, keys = ask("Crea un layout")
    assert "Aceptar" in keys, text
    tap(keys["Aceptar"])
    wait(lambda: not dock.busy)
    assert project.layoutManager().layoutByName("Mapa") is not None and len(poll.maps) == maps+1, poll.sent[-1]
    send("Mándame el layout Mapa en PDF")
    assert poll.files[-1].endswith("Mapa.pdf") and tmp not in str(poll.sent)
    send("Mándame el layout que no existe jamás")
    assert "No encontré" in poll.sent[-1][0], poll.sent[-1]
    print("OK archivos")

    # Cola: lo que llega con Owen ocupado corre al terminar.
    from owen.ui import remote_turn
    with patch.object(remote_turn, "occupied", return_value=True):
        send("Cuenta las entidades de Escuelas")
        n = len(poll.sent)
        dlg.tick()
        dlg.tick()
        assert "fila" in poll.sent[-1][0] and len(poll.sent) == n and len(s.orders) == 1
    dlg.tick()
    wait(lambda: not dock.busy)
    assert not s.orders and "2" in poll.sent[-1][0], poll.sent[-1]
    dock._pending = [Step("list_layers", {})]     # un plan que quedó sin contestar en el escritorio
    send("Lista las capas")
    assert "/cancelar" in poll.sent[-1][0]
    send("/cancelar")
    assert dock._pending is None and not s.orders
    print("OK cola")

    # Campo: ubicación, foto y nota.
    raw(location={"latitude": 26.08, "longitude": -98.29, "horizontal_accuracy": 8.5})
    pts = next(l for l in project.mapLayers().values() if l.name() == "Puntos del teléfono")
    assert pts.featureCount() == 1 and "Punto guardado" in poll.sent[-1][0]
    raw(location={"latitude": 26.08, "longitude": -98.29, "live_period": 60})
    assert pts.featureCount() == 1
    raw(photo=[{"file_id": "chica", "width": 90}, {"file_id": "grande", "width": 1280}], caption="Pozo  norte")
    file_id, tag = poll.fetches[-1]
    assert file_id == "grande"
    img = QImage(QSize(64, 48), getattr(QImage, "Format", QImage).Format_RGB32)
    img.fill(0xFF228844)
    from owen.ui.mobile_preview import jpeg
    poll.events.put(("file", (tag, jpeg(img))))
    dlg.tick()
    f = next(pts.getFeatures())
    assert f["nota"] == "Pozo norte" and Path(f["foto"]).is_file() and f["precision_m"] == 8.5
    send("/nota Pozo seco")
    assert next(pts.getFeatures())["nota"] == "Pozo seco"
    send("/punto 26.1, -98.3 Entrada")
    assert pts.featureCount() == 2 and sorted(f["nota"] for f in pts.getFeatures()) == ["Entrada", "Pozo seco"]
    poll.events.put(("file", (tag, b"no es una imagen")))
    dlg.tick()
    assert "No pude" in poll.sent[-1][0]
    dlg.spot = None                                # la foto primero y la ubicación después
    poll.events.put(("file", (dict(tag, note="Bordo"), jpeg(img))))
    dlg.tick()
    raw(location={"latitude": 26.2, "longitude": -98.4})
    assert any(f["nota"] == "Bordo" and f["foto"] for f in pts.getFeatures()) and pts.featureCount() == 3
    print("OK campo")

    # Voz: la transcripción se hace en el equipo y entra como cualquier orden.
    from owen.core import voice
    raw(voice={"file_id": "v", "duration": 4})
    if not voice.dictation_ready():
        assert "dictado" in poll.sent[-1][0]
    with patch.object(voice, "dictation_ready", return_value=True), \
            patch.object(voice, "model_downloaded", return_value=True), \
            patch.object(voice, "transcribe_bytes", return_value="Lista las capas."):
        raw(voice={"file_id": "v", "duration": 4})
        poll.events.put(("file", (poll.fetches[-1][1], b"ogg")))
        dlg.tick()
        wait(lambda: "Capas" in poll.sent[-1][0] or "Escuelas" in poll.sent[-1][0]
             and "Entendí" not in poll.sent[-1][0])
    assert any("Entendí: «Lista las capas.»" in t for t, _k in poll.sent)
    wait(lambda: not dock.busy)
    print("OK voz")

    # Una ventana de QGIS que nadie puede contestar: se avisa y se cierra desde el teléfono.
    dialog = QDialog()
    dialog.setWindowTitle("Seleccionar transformación")
    with patch("qgis.PyQt.QtWidgets.QApplication.activeModalWidget", return_value=dialog):
        dock._remote_turn = RemoteTurn(dlg)
        dlg.tick()
        dlg.modal_since -= 5
        dlg.tick()
        text, keys = poll.sent[-1]
        assert "Seleccionar transformación" in text
        with patch.object(dialog, "reject") as reject:
            tap(keys["Cerrar esa ventana"])
            assert reject.called
    dock._remote_turn.cancel()
    print("OK ventanas")

    # Cambiar de proyecto no corta al teléfono recordado; un proyecto con cambios no se cierra solo.
    path = os.path.join(tmp, "Visita.qgz")
    other = QgsProject()
    assert other.write(path)
    q = QgsSettings()
    q.setValue("UI/recentProjects/1/path", path)
    q.setValue("UI/recentProjects/2/path", os.path.join(tmp, "borrado.qgz"))
    send("/proyectos")
    text, keys = poll.sent[-1]
    assert set(keys) == {"Visita"}
    project.setDirty(True)
    tap(keys["Visita"])
    assert "sin guardar" in poll.sent[-1][0] and not iface.addProject.called
    project.setDirty(False)
    tap(keys["Visita"])
    wait(lambda: iface.addProject.called)
    project.clear()
    QgsApplication.processEvents()
    assert dlg.session is s and s.owner == ME
    print("OK proyectos")

    # Reabrir QGIS: vuelve solo, no ejecuta lo atrasado y sigue sin hacer caso a otros.
    dock.disconnect_mobile()
    assert dlg.session is None and saved.is_file()
    dlg.deleteLater()
    dock._mobile = None
    dock.resume_mobile()
    dlg = dock._mobile
    poll, s = made[-1], dlg.session
    assert poll.persistent and s.owner == ME and s.full
    poll.events.put(("ready", "PruebaLocalBot"))
    counter[0] = 0
    dlg.tick()
    assert "te escucho" in poll.sent[-1][0]
    raw(text="Lista las capas", date=int(time.time())-4000)
    raw(text="Lista las capas", date=int(time.time())-3000)
    dlg.tick()
    assert "mensajes mientras" in poll.sent[-1][0] and not s.orders and not dock.busy
    send("Lista las capas", uid=55)
    assert not s.orders and not dock.busy
    schools()
    text, _ = ask("Lista las capas")
    assert "Escuelas" in text
    send("/desconectar")
    assert dlg.session is None and not saved.exists()
    assert phone_link.load(settings.data_dir()) is None
    print("OK reconexión")
    dock.close()
    canvas.deleteLater()
    patcher.stop()


with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        with patch.object(settings, "data_dir", return_value=os.path.join(folder, "perfil")), patch.object(
                settings, "mode", return_value=settings.MODE_RULES), patch.object(share, "flush_async"):
            test(folder)
    finally:
        import gc
        QgsProject.instance().clear()
        gc.collect()
        app.exitQgis()
print("RESULTADO 10/10")
