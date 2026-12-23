"""El complemento de QField (main.qml) con PySide6, conectado de verdad al servidor. Lo lanza qgis_local/qfield_t.py."""
import io
import os
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_QUICK_BACKEND"] = "software"
os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
from PySide6.QtCore import QObject, QPointF, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtQml import QQmlApplicationEngine  # noqa: E402
from PySide6.QtQuick import QQuickItem, QQuickWindow  # noqa: E402,F401
from PySide6.QtTest import QTest  # noqa: E402

HOST = b"""
import QtQuick
import QtQuick.Controls
ApplicationWindow {
    id: win
    visible: true; width: 390; height: 780; color: "#dfe8e4"
    property string toast: ""
    function displayToast(t) { toast = t }
    property QtObject iface: QtObject {
        property var button
        function addItemToPluginsToolbar(item) { button = item; item.parent = bar }
        function mainWindow() { return win }
        function positioning() { return {active: true, positionInformation: {latitudeValid: true, longitudeValid: true,
            latitude: 25.5, longitude: -98.5, haccValid: true, hacc: 4}} }
    }
    Item { anchors.fill: parent; Row { id: bar; anchors { right: parent.right; top: parent.top; margins: 8 } }
        Rectangle { objectName: "inicio"; anchors.fill: parent; visible: false; color: "#1c1b20" } }
    Loader { id: plugin; objectName: "loader"; source: "main.qml" }
}
"""


def run(url):
    app = QGuiApplication([])
    app.setOrganizationName("Owen")
    app.setApplicationName("prueba")
    folder = Path(tempfile.mkdtemp())
    os.environ["XDG_CONFIG_HOME"] = str(folder)
    zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(url).read())).extractall(folder)
    text = (folder/"main.qml").read_text(encoding="utf-8")
    text = text.replace('"hosts": [', '"hosts": ["127.0.0.1", ', 1)
    (folder/"main.qml").write_text(text, encoding="utf-8")
    engine = QQmlApplicationEngine()
    errors = []
    engine.warnings.connect(lambda ws: errors.extend(w.toString() for w in ws))
    engine.loadData(HOST, QUrl.fromLocalFile(str(folder/"Prueba.qml")))
    assert engine.rootObjects(), errors
    window = engine.rootObjects()[0]
    plugin = window.findChild(QObject, "loader").property("item")
    assert plugin, errors

    def shot(name):
        if os.environ.get("OWEN_CAP"):
            QTest.qWait(250)
            window.grabWindow().save(os.path.join(os.environ["OWEN_CAP"], "qf_%s.png" % name))

    def until(test, seconds=20):
        end = time.time()+seconds
        while time.time() < end:
            QTest.qWait(20)
            value = test()
            if value:
                return value
        raise AssertionError((plugin.property("phase"), plugin.property("notice"), errors))

    def find(name):
        found = [o for o in window.contentItem().findChildren(QObject, name) if o.property("visible")]
        if not found:                           # los delegados no siempre cuelgan del árbol de QObject
            stack = [window.contentItem()]
            while stack:
                item = stack.pop()
                if item.objectName() == name and item.isVisible():
                    return item
                stack += item.childItems()
        return found[0] if found else None

    def tap(name):
        item = until(lambda: find(name))
        p = item.mapToScene(QPointF(item.width()/2, item.height()/2)).toPoint()
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, p)

    # Recién instalado abre solo, enseña el número y entra cuando se autoriza en QGIS.
    until(lambda: plugin.property("number"))
    shot("numero")
    until(lambda: plugin.property("phase") == "online")
    until(lambda: plugin.property("epoch"))
    shot("vacio")
    find("owenInput").setProperty("text", "Pinta Parcelas de azul")
    tap("owenSend")
    until(lambda: find("planYes"))
    shot("plan")
    assert not find("owenInput").property("text")
    tap("planYes")
    chat = find("owenChat")
    until(lambda: chat.property("count") >= 5)
    shot("respuesta")
    # El mapa y el layout llegan como imagen.
    tabs = find("owenTabs")
    tabs.setProperty("currentIndex", 1)
    canvas = until(lambda: find("owenCanvas"))
    until(lambda: str(canvas.property("source").toString()).startswith("data:image/jpeg") and not canvas.property("loading"))
    shot("mapa")
    before = canvas.property("source").toString()
    canvas.zoom(2)
    until(lambda: canvas.property("source").toString() != before)
    shot("mapa_cerca")
    tabs.setProperty("currentIndex", 2)
    sheet = until(lambda: find("owenSheet"))
    until(lambda: str(sheet.property("source").toString()).startswith("data:image/jpeg"))
    shot("layout")
    tabs.setProperty("currentIndex", 0)
    find("owenInput").setProperty("text", "Pozo")
    tap("owenPoint")
    until(lambda: "Puntos del tel" in plugin.property("notice"))
    # En la pantalla de inicio, que tapa la barra, sale el botón propio; sobre el mapa sólo queda el de la barra.
    tap("owenClose")
    until(lambda: not plugin.property("away") and not find("owenHome"))
    window.findChild(QObject, "inicio").setProperty("visible", True)
    until(lambda: find("owenHome"))
    shot("inicio")
    tap("owenHome")
    until(lambda: find("owenTabs"))
    window.findChild(QObject, "inicio").setProperty("visible", False)
    # Al volver a abrir QField se conecta con la clave guardada, sin escanear.
    assert plugin.property("store") is not None
    plugin.setProperty("phase", "off")
    plugin.begin()
    until(lambda: plugin.property("phase") == "online")
    assert not plugin.property("number")
    assert not errors, errors
    print("OK qfield_app")
    sys.stdout.flush()
    os._exit(0)


run(sys.argv[1])
