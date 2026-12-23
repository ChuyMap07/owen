"""Owen dentro de QField: el complemento QML de verdad (en otro proceso) contra el servidor de QGIS."""
import json
import os
import subprocess
import sys
import time
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock

from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsPrintLayout, QgsProject, QgsRectangle, QgsVectorLayer
from qgis.gui import QgsMapCanvas

from owen.core import i18n, qfield_link, settings, win_network
from owen.core.schema import Step
from owen.core.agent import CONFIRM, Decision
from owen.tools.qgis_tools import QgisTools
from owen.ui.chat_dock import ChatDock


class Phone:
    """Un cliente en Python con el mismo protocolo que cripto.js."""
    def __init__(self, bridge, app):
        import re
        import urllib.request
        import zipfile
        import io
        self.app, self.server = app, bridge.server
        url = bridge.server.url("127.0.0.1")
        data = self.wait(lambda: urllib.request.urlopen(url, timeout=5).read())
        z = zipfile.ZipFile(io.BytesIO(data))
        assert {"main.qml", "cripto.js", "metadata.txt", "owen.svg"} <= set(z.namelist())
        self.link = json.loads(re.search(r"var link: \((\{.*\})\)$", z.read("main.qml").decode(), re.M)[1])
        self.base = url.rsplit("/", 2)[0]+"/o"
        self.seq, self.sid = 0, None

    def wait(self, func):
        import threading
        out = {}

        def run():
            try:
                out["ok"] = func()
            except Exception as exc:  # noqa: BLE001
                out["bad"] = exc
        t = threading.Thread(target=run)
        t.start()
        while t.is_alive():
            self.app.processEvents()
            time.sleep(.005)
        if "bad" in out:
            raise out["bad"]
        return out["ok"]

    def raw(self, key, kid, data, replay=None):
        import base64
        import urllib.error
        import urllib.request
        body = replay or dict(qfield_link.seal(key, b"c2s", kid, json.dumps(data).encode()), k=kid)
        self.last = body

        def go():
            try:
                req = urllib.request.Request(self.base, json.dumps(body).encode())
                return 200, json.loads(urllib.request.urlopen(req, timeout=60).read())
            except urllib.error.HTTPError as exc:
                return exc.code, json.loads(exc.read())
        code, answer = self.wait(go)
        if code != 200:
            return dict(answer, code=code)
        plain = qfield_link.unseal(key, b"s2c", kid, answer, base64.b64decode(body["n"]))
        n = 4+int.from_bytes(plain[:4], "big")
        return dict(json.loads(plain[4:n]), blob=plain[n:])

    def pair(self):
        mine = os.urandom(32)
        secret = bytes.fromhex(self.link["secret"])
        pub = qfield_link.x25519(mine)
        a = self.raw(secret, self.link["kid"], {"op": "pair", "pub": pub.hex(), "name": "Prueba <b>"})
        theirs = bytes.fromhex(a["pub"])
        self.key = qfield_link._mac(secret, qfield_link.x25519(mine, theirs), pub, theirs)
        self.kid = qfield_link._mac(self.key, b"owen id")[:8].hex()

    def hello(self):
        a = self.raw(self.key, self.kid, {"op": "hello"})
        self.sid = a.get("sid")
        return a

    def call(self, op, **args):
        self.seq += 1
        return self.raw(self.key, self.kid, dict(args, op=op, sid=self.sid, q=self.seq))


def test(tmp, app):
    i18n._STATE["lang"] = "es"
    down = os.path.join(tmp, "Descargas")
    os.makedirs(down)
    settings.set_download_dir(down)
    canvas = QgsMapCanvas()
    canvas.resize(400, 300)
    iface = MagicMock()
    iface.mainWindow.return_value = None
    iface.mapCanvas.return_value = canvas
    tools = QgisTools(iface)
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326&field=n:integer", "Parcelas", "memory")
    f = QgsFeature(layer.fields())
    f.setGeometry(QgsGeometry.fromRect(QgsRectangle(-99, 25, -98, 26)))
    layer.dataProvider().addFeatures([f])
    layer.updateExtents()
    QgsProject.instance().addMapLayer(layer)
    canvas.setDestinationCrs(layer.crs())
    canvas.setLayers([layer])
    canvas.setExtent(layer.extent())
    layout = QgsPrintLayout(QgsProject.instance())
    layout.initializeDefaults()
    layout.setName("Lámina 1")
    QgsProject.instance().layoutManager().addLayout(layout)

    dock = ChatDock(iface, tools, lambda: None)
    dock.chat.add_user("Antes de conectar")
    qfield_link.addresses = lambda: ["192.168.1.20", "100.90.1.2"]
    dialog = dock.qfield()
    # La primera vez Windows bloquea: antes de escuchar se pide el permiso con un botón, y no se enseña un código que no sirve.
    def cap(name):
        if os.environ.get("OWEN_CAP"):
            for _ in range(5):
                app.processEvents()
            assert dialog.qr.isHidden() or dialog.pairing.isHidden() or dialog.qr.height() >= dialog.qr.pixmap().height()/dialog.qr.pixmap().devicePixelRatio()
            dialog.grab().save(os.path.join(os.environ["OWEN_CAP"], name))

    def answer(value):
        win_network.allow_phone = lambda _program, ports, _window: value if ports[0] == 47811 else None
        dialog.fix.click()
        until = time.time()+5
        while dialog._answer is None and time.time() < until:
            app.processEvents()
        dialog.refresh()
    win_network.unknown = lambda _p: True
    dialog.open()
    assert dialog.bridge.server is None and dialog.waits and not dialog.warn.isHidden() and dialog.pairing.isHidden()
    cap("qfield_permiso_windows.png")
    answer(False)                                       # dijo que no: se explica y el código queda a la vista
    assert dialog.bridge.server and dialog.waits and "no dio el permiso" in dialog.warn_text.text() and not dialog.pairing.isHidden()
    cap("qfield_negado.png")
    answer(True)
    assert not dialog.waits and dialog.warn.isHidden() and not dialog.pairing.isHidden()
    cap("qfield_codigo.png")
    # Revisión periódica: red bloqueada, con el nombre de cada red; una respuesta de otra red no cuenta.
    dialog._result = (dialog.host(), (False, {"192.168.1.20": ("Wi-Fi", "public")}))
    dialog.refresh()
    assert dialog.waits and dialog.pairing.isHidden() and dialog.network.itemText(0) == "192.168.1.20 · Wi-Fi"
    dialog._result = ("10.9.9.9", (True, {}))
    dialog.refresh()
    assert dialog.waits and dialog.host() == "192.168.1.20"
    dialog._result = (dialog.host(), (True, {}))
    dialog.refresh()
    assert not dialog.waits and dialog.address.text().startswith("http://192.168.1.20:")
    bridge = dialog.bridge
    assert bridge.server and bridge.server.link, dialog.status.text()
    assert not dialog.qr.pixmap().isNull() and dialog.address.text().endswith("/owen.zip")

    # Emparejar: sin autorizar no hay nada; con el número, sí.
    p = Phone(bridge, app)
    p.pair()
    dialog.refresh()
    assert dialog.number.text() == qfield_link.check_number(p.key) and "Prueba b" in dialog.who.text()
    assert p.hello() == {"state": "pending", "blob": b""}
    assert p.call("say", text="hola")["state"] == "pending"
    if os.environ.get("OWEN_CAP"):
        dialog.grab().save(os.path.join(os.environ["OWEN_CAP"], "qfield_permiso.png"))
    dialog.accept_phone()
    assert p.hello()["sid"]
    assert bridge.server.link is None and p.kid in qfield_link.Phones(settings.data_dir()).items
    stored = open(os.path.join(settings.data_dir(), "qfield.json"), encoding="utf-8").read()
    assert p.link["secret"] not in stored
    assert oct(os.stat(os.path.join(settings.data_dir(), "qfield.json")).st_mode)[-3:] == "600" or os.name == "nt"

    # Lo que ya había en el chat, el estado y lo que se escribe en cualquiera de los dos lados.
    a = p.call("sync", since=0, epoch="")
    assert a["fresh"] and a["items"][0]["text"] == "Antes de conectar" and a["state"]["layouts"] == ["Lámina 1"]
    again = p.last
    body = p.raw(p.key, p.kid, None, replay=again)
    assert body["e"] == "replay", body
    dock.chat.add_assistant("Guardé **el mapa** en D:/Descargas/mapa.pdf <script> ![x](http://a.b/c.png)")
    b = p.call("sync", since=a["rev"], epoch=a["epoch"], wait=True)
    text = b["items"][-1]["text"]
    assert "**el mapa**" in text and "Descargas" not in text and "\\<script>" in text and "![" not in text, text
    sent = []
    dock._ask_model = lambda: sent.append(dock.agent.current_request())
    dock.input.setPlainText("borrador del escritorio")
    assert p.call("say", text="Pinta Parcelas de verde")["ok"] and sent == ["Pinta Parcelas de verde"]
    assert dock._phone_turn and dock.input.toPlainText() == "borrador del escritorio"

    # Plan: se ve con sus pasos, el teléfono lo acepta y QGIS lo ejecuta.
    dock._show_plan(Decision(CONFIRM, "Pinto la capa", [Step("set_layer_color", {"layer": layer.id(), "color": "#00ff00"})]))
    assert p.call("say", text="otra cosa")["e"] == "busy"
    b = p.call("sync", since=b["rev"], epoch=b["epoch"])
    plan = [e for e in b["items"] if e["kind"] == "plan"][-1]
    assert plan["steps"][0]["title"] and not plan["desk"] and b["state"]["pending"]
    assert p.call("plan", id=plan["id"]+99, ok=True)["e"] == "stale"
    assert p.call("plan", id=plan["id"], ok=True)["ok"]
    end = time.time()+10
    while dock._exec is not None and time.time() < end:
        app.processEvents()
    assert layer.renderer().symbol().color().name() == "#00ff00"
    b = p.call("sync", since=b["rev"], epoch=b["epoch"])
    assert any(e["kind"] == "plan" and e["done"] == "yes" for e in b["items"])
    assert any(e["kind"] == "step" and e["ok"] for e in b["items"])
    dock._worker = dock._pending = None

    # Lo que ejecuta código o borra se queda en el escritorio, aunque el teléfono insista.
    dock._show_plan(Decision(CONFIRM, "", [Step("delete_layout", {"layout": "Lámina 1"})]))
    b = p.call("sync", since=b["rev"], epoch=b["epoch"])
    plan = [e for e in b["items"] if e["kind"] == "plan"][-1]
    assert plan["desk"] and p.call("plan", id=plan["id"], ok=True)["e"] == "desk" and dock._pending
    assert p.call("plan", id=plan["id"], ok=False)["ok"] and dock._pending is None
    assert dock._desk_only([Step("run_pyqgis", {"code": "1"})])

    # Mapa, posición y layout.
    from qgis.PyQt.QtGui import QImage
    m = p.call("map", w=400, h=300, view=None)
    image = QImage.fromData(m["blob"])
    assert (image.width(), image.height()) == (400, 300) and image.pixelColor(200, 150).green() > 200
    assert m["extent"][0] < -98.9 and m["extent"][2] > -98.1
    z = p.call("map", w=400, h=300, view=[-98.6, 25.4, -98.4, 25.6])
    assert z["extent"][2]-z["extent"][0] < 0.4
    assert canvas.extent().width() > 0.9                    # el mapa del escritorio no se mueve
    s = p.call("map", w=400, h=300, view=None, at=[25.5, -98.5])
    assert QImage.fromData(s["blob"]).pixelColor(200, 150).blue() > 180
    assert p.call("map", w=9000, h=1, view=None)["e"] == "bad"
    y = p.call("layout", name="Lámina 1", page=0)
    assert y["pages"] == 1 and not QImage.fromData(y["blob"]).isNull()
    assert p.call("layout", name="Lámina 1", page=7)["e"] == "gone"

    # Punto con nota.
    r = p.call("point", lat=25.5, lon=-98.5, acc=3.2, note="Pozo  nuevo")
    assert r["ok"], r
    spots = QgsProject.instance().mapLayersByName("Puntos del teléfono")[0]
    assert next(spots.getFeatures())["nota"] == "Pozo nuevo"
    assert p.call("point", lat=95, lon=0)["e"] == "bad"

    # Conversación nueva: el teléfono empieza limpio.
    dock.new_conversation()
    c = p.call("sync", since=b["rev"], epoch=b["epoch"])
    assert c["fresh"] and not c["items"]

    # Clave ajena, teléfono quitado, y tope de intentos.
    assert p.raw(b"x"*32, p.kid, {"op": "hello"})["e"] == "key"
    if os.environ.get("OWEN_CAP"):
        dialog.refresh()
        dialog.grab().save(os.path.join(os.environ["OWEN_CAP"], "qfield_listo.png"))

    # El complemento de verdad, si hay PySide6 en otro Python.
    qml = os.environ.get("OWEN_QML_PYTHON")
    if qml:
        dialog.new_code()
        if os.environ.get("OWEN_CAP"):
            app.processEvents()
            dialog.grab().save(os.path.join(os.environ["OWEN_CAP"], "qfield_codigo.png"))
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "LD_LIBRARY_PATH", "PYTHONHOME", "QT_PLUGIN_PATH")}
        layer.setName("Parcelas")
        proc = subprocess.Popen([qml, os.path.join(os.path.dirname(os.path.dirname(__file__)), "qfield_app.py"),
                                 bridge.server.url("127.0.0.1")], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        answered = []

        def fake():
            answered.append(dock.agent.current_request())
            if len(answered) > 1:           # después de los pasos, la respuesta final
                dock._set_busy(False)
                dock.chat.add_assistant("Listo, **Parcelas** quedó azul.")
                return
            dock.chat.add_step("set_layer_color", "Parcelas", True)
            dock._show_plan(Decision(CONFIRM, "Pinto «Parcelas» de azul.",
                                     [Step("set_layer_color", {"layer": layer.id(), "color": "#0000ff"})]))
        dock._ask_model = fake
        end = time.time()+90
        while proc.poll() is None and time.time() < end:
            app.processEvents()
            dialog.refresh()
            if dialog.shown:
                dialog.accept_phone()
            time.sleep(.004)
        out = proc.communicate()[0].decode() if proc.poll() is not None else proc.kill() or "tardó demasiado"
        print(out)
        assert proc.returncode == 0 and answered[0] == "Pinta Parcelas de azul", answered
        assert layer.renderer().symbol().color().name() == "#0000ff"

    dialog.forget(p.kid)
    assert p.hello()["e"] == "unknown"
    dock.disconnect_mobile()
    assert bridge.server is None
    dock.deleteLater()


if __name__ == "__main__":
    app = QgsApplication([], True)
    app.initQgis()
    with TemporaryDirectory() as tmp:
        test(tmp, app)
    print("OK qfield_t")
    sys.stdout.flush()
    os._exit(0)
