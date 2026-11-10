"""Prueba de humo de la interfaz con QGIS real (offscreen): pestaña lateral, chat y flujo completo."""

import os
import sys
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

try:
    from qgis.core import QgsApplication, QgsProject, QgsSettings
    from qgis.PyQt.QtCore import QCoreApplication, Qt
    from qgis.PyQt.QtGui import QKeyEvent
    from qgis.PyQt.QtWidgets import QMainWindow
    from test_qgis_tools import FakeIface, make_states, setUpModule  # noqa: F401
    HAVE_QGIS = True
except ImportError:  # pragma: no cover
    HAVE_QGIS = False


class UiIface(FakeIface if HAVE_QGIS else object):
    def __init__(self):
        super().__init__()
        self.window = QMainWindow()
        self.menus = []

    def mainWindow(self):
        return self.window

    def addDockWidget(self, area, dock):
        self.window.addDockWidget(area, dock)

    def removeDockWidget(self, dock):
        self.window.removeDockWidget(dock)

    def addPluginToMenu(self, menu, action):
        self.menus.append(action)

    def removePluginMenu(self, menu, action):
        self.menus.remove(action)


def wait_until(cond, timeout=10):
    end = time.time() + timeout
    while time.time() < end:
        QCoreApplication.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


@unittest.skipUnless(HAVE_QGIS, "PyQGIS no disponible")
class UiTest(unittest.TestCase):
    def test_plugin_flow(self):
        QgsSettings().setValue("copiloto/first_run_done", "true")
        QgsSettings().setValue("copiloto/mode", "rules")
        QgsProject.instance().clear()
        layer = make_states()
        QgsProject.instance().addMapLayer(layer)
        iface = UiIface()
        iface.canvas.setDestinationCrs(layer.crs())
        from copiloto.plugin import CopilotoPlugin
        plugin = CopilotoPlugin(iface)
        iface.window.show()
        plugin.initGui()
        tab = plugin.side_tab.button
        self.assertGreater(tab.sizeHint().height(), tab.sizeHint().width())  # pestaña vertical
        tab.grab()  # pinta el texto girado sin errores
        tab.click()
        dock = plugin.dock
        self.assertTrue(dock.isVisible())
        # Enter envía
        dock.input.setPlainText("pinta la ciudad de mexico color azul")
        QCoreApplication.sendEvent(dock.input, QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Return, Qt.NoModifier))
        self.assertEqual(dock.input.toPlainText(), "")
        self.assertTrue(wait_until(lambda: dock.confirm.isVisible()), dock.chat.text())
        self.assertIn("color_features", dock.chat.text())
        dock._plan_card.b_run.click()  # botón «Aplicar» de la tarjeta del plan
        self.assertTrue(wait_until(lambda: not dock.busy), dock.chat.text())
        self.assertIn("✓ color_features", dock.chat.text())
        dock.chat.grab()  # se dibuja sin errores
        self.assertEqual(type(layer.renderer()).__name__, "QgsRuleBasedRenderer")
        # Cancelar un plan queda registrado como caso para mejorar el modelo
        from copiloto.core import settings
        settings.failures().clear()
        dock.input.setPlainText("pinta jalisco de verde")
        dock._on_send_clicked()
        self.assertTrue(wait_until(lambda: dock.confirm.isVisible()), dock.chat.text())
        dock._reject_plan()
        items = settings.failures().items()
        self.assertEqual([i["kind"] for i in items], ["plan_cancelado"])
        self.assertIn("jalisco", items[0]["request"])
        self.assertIn("Estados de Mexico", items[0]["context"])
        # Shift+Enter no envía
        dock.input.setPlainText("hola")
        QCoreApplication.sendEvent(dock.input, QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Return, Qt.ShiftModifier))
        self.assertIn("hola", dock.input.toPlainText())
        tab.click()
        self.assertFalse(dock.isVisible())
        plugin.unload()

    def test_setup_dialog_builds(self):
        from copiloto.ui.setup_dialog import SetupDialog
        dlg = SetupDialog(None)
        self.assertGreater(dlg.cb_model.count(), 0)
        self.assertTrue(dlg.lbl_fail.text())
        self.assertEqual(dlg.cb_model.itemData(0), "copiloto-qgis-1.7b")
        dlg.close()


if __name__ == "__main__":
    unittest.main()
