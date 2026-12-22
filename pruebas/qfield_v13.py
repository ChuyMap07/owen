"""Prueba opcional con PySide6. Emula la interfaz de QField sin GPS ni aplicaciones externas."""
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
from PySide6.QtCore import QUrl, QObject
from PySide6.QtGui import QFont, QFontDatabase, QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

app = QGuiApplication([])
if os.name == "nt":
    for font in ("segoeui.ttf", "segoeuib.ttf"):
        QFontDatabase.addApplicationFont(str(Path(os.environ["WINDIR"])/"Fonts"/font))
    app.setFont(QFont("Segoe UI", 11))
engine = QQmlApplicationEngine()
errors = []
engine.warnings.connect(lambda entries: errors.extend(e.toString() for e in entries))
base = Path(__file__).resolve().parents[1]/"integraciones"/"qfield"
engine.loadData(b"""
import QtQuick
import QtQuick.Controls
ApplicationWindow {
    id: win
    visible: true
    width: 390
    height: 660
    color: "#e0eee9"
    property QtObject iface: QtObject {
        property bool active: false
        property real latitude: 26.08
        property real longitude: -98.29
        property var button
        function addItemToPluginsToolbar(item) { button = item }
        function mainWindow() { return win }
        function positioning() { return {active:active, positionInformation:{
            latitudeValid:true, longitudeValid:true, latitude:latitude, longitude:longitude}} }
    }
    Owen { id: owen; objectName: "plugin" }
    function openPanel() { iface.button.clicked() }
    function mockPosition(lat, lon) {
        iface.active = true
        iface.latitude = lat
        iface.longitude = lon
    }
}
""", QUrl.fromLocalFile(str(base/"Prueba.qml")))
assert not errors, errors
window, = engine.rootObjects()
assert isinstance(window, QQuickWindow)
plugin = window.findChild(QObject, "plugin")
window.openPanel()
QTest.qWait(100)
panel = window.findChild(QObject, "owenPanel")
message = window.findChild(QObject, "owenMessage")
bot = window.findChild(QObject, "owenBot")
assert panel.property("visible")
assert not plugin.link("https://example.org", "hola")
for bad in ("", "a\nb", "/vincular 000", "/aprobar 123", "x"*801, "123456:"+"q"*40):
    assert not plugin.link("@PruebaBot", bad)
draft = "¿Qué capas hay? A + B & C #1"
link = urlparse(plugin.link("@PruebaBot", draft))
assert link.scheme == "tg" and link.netloc == "resolve"
assert parse_qs(link.query) == {"domain": ["PruebaBot"], "text": [draft]}
plugin.usePosition(False)
assert plugin.property("error") and not message.property("text")
bot.setProperty("text", "@PruebaBot")
window.mockPosition(26.08, -98.29)
plugin.usePosition(False)
assert message.property("text") == "/utm 26.0800000 -98.2900000"
plugin.usePosition("save")
assert message.property("text") == "/punto 26.0800000 -98.2900000 "
plugin.usePosition(True)
assert plugin.property("startPoint")
window.mockPosition(26.09, -98.30)
plugin.usePosition(True)
assert message.property("text") == "/distancia 26.0800000 -98.2900000 26.0900000 -98.3000000"
assert not plugin.property("startPoint")
window.mockPosition(91, -98)
plugin.usePosition(True)
assert not plugin.property("startPoint")
message.setProperty("text", "Estadísticas del campo poblacion de Alternativas")
QTest.qWait(150)
if os.environ.get("OWEN_CAP"):
    assert window.grabWindow().save(str(Path(os.environ["OWEN_CAP"])/"qfield13.png"))
window.resize(320, 420)
QTest.qWait(100)
assert panel.property("width") <= 320 and panel.property("height") <= 420
scroll = window.findChild(QObject, "owenScroll")
height = scroll.property("contentHeight")
assert height > scroll.property("height")
flick = scroll.property("contentItem")
flick.setProperty("contentY", height-scroll.property("height"))
QTest.qWait(100)
assert flick.property("contentY") > 0
if os.environ.get("OWEN_CAP"):
    assert window.grabWindow().save(str(Path(os.environ["OWEN_CAP"])/"qfield13compact.png"))
panel.close()
QTest.qWait(100)
assert not message.property("text") and not plugin.property("startPoint")
assert not errors, errors
print("OK 1 BAD 0")
