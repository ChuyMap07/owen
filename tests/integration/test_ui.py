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

    def test_layout_designer_surface(self):
        from qgis.core import QgsPrintLayout
        QgsSettings().setValue("copiloto/first_run_done", "true")
        QgsSettings().setValue("copiloto/mode", "rules")
        QgsProject.instance().clear()
        QgsProject.instance().addMapLayer(make_states())
        layouts = []
        for name in ("Mapa A", "Mapa B"):
            lay = QgsPrintLayout(QgsProject.instance())
            lay.initializeDefaults()
            lay.setName(name)
            QgsProject.instance().layoutManager().addLayout(lay)
            layouts.append(lay)

        class FakeDesigner:
            def __init__(self, layout):
                self._layout = layout
                self._window = QMainWindow()
                self._window.show()

            def window(self):
                return self._window

            def layout(self):
                return self._layout

        iface = UiIface()
        states = QgsProject.instance().mapLayers()
        states = next(iter(states.values()))
        QgsProject.instance().setCrs(states.crs())  # sin interfaz el proyecto no toma el SRC solo
        iface.canvas.setDestinationCrs(states.crs())
        iface.canvas.setExtent(states.extent())
        iface.window.show()
        from copiloto.plugin import CopilotoPlugin
        plugin = CopilotoPlugin(iface)
        plugin.initGui()
        designer = FakeDesigner(layouts[1])
        plugin.on_designer_opened(designer)
        surface = plugin.designers[id(designer)]
        surface.tab.button.click()
        dock = surface.dock
        self.assertTrue(dock.isVisible())
        self.assertIsNot(dock, plugin.dock)
        dock._send_text("agrega una leyenda")
        self.assertTrue(wait_until(lambda: dock.confirm.isVisible()), dock.chat.text())
        dock._plan_card.b_run.click()
        self.assertTrue(wait_until(lambda: not dock.busy), dock.chat.text())
        from qgis.core import QgsLayoutItemLegend
        has_legend = lambda lay: any(isinstance(i, QgsLayoutItemLegend) for i in lay.items())  # noqa: E731
        self.assertTrue(has_legend(layouts[1]))   # el layout del diseñador
        self.assertFalse(has_legend(layouts[0]))
        # Órdenes de diseñador sin decir «layout»: mover, agrandar el mapa y acercarlo a una entidad
        from copiloto.tools.layout_tools import resolve_item

        def run(text):
            dock._send_text(text)
            self.assertTrue(wait_until(lambda: dock.confirm.isVisible() or not dock.busy), dock.chat.text())
            if dock.confirm.isVisible():
                dock._plan_card.b_run.click()
            self.assertTrue(wait_until(lambda: not dock.busy), dock.chat.text())

        dock._send_text("agrega un mapa")  # el layout de prueba empieza sin mapa
        self.assertTrue(wait_until(lambda: dock.confirm.isVisible()), dock.chat.text())
        dock._plan_card.b_run.click()
        self.assertTrue(wait_until(lambda: not dock.busy), dock.chat.text())
        legend = resolve_item(layouts[1], "leyenda")
        run("mueve la leyenda abajo a la derecha")
        self.assertIn("✓ move_layout_item", dock.chat.text())
        self.assertGreater(legend.positionWithUnits().x(), 100)
        mp = resolve_item(layouts[1], "mapa")
        run("pon la escala 1:5,000,000")
        self.assertAlmostEqual(mp.scale(), 5000000, delta=1)
        run("acerca el mapa a jalisco")
        self.assertIn("✓ set_layout_map", dock.chat.text())
        self.assertLess(mp.scale(), 5000000)
        self.assertNotIn("✓ zoom_to_features", dock.chat.text())
        plugin.on_designer_closed(designer)
        self.assertEqual(plugin.designers, {})
        plugin.unload()

    def test_long_plan_progress_and_stop(self):
        """Un plan largo avanza paso a paso sin congelar la interfaz y el botón ■ lo detiene."""
        QgsSettings().setValue("copiloto/first_run_done", "true")
        QgsSettings().setValue("copiloto/mode", "rules")
        QgsProject.instance().clear()
        QgsProject.instance().addMapLayer(make_states())
        iface = UiIface()
        iface.window.show()
        from copiloto.core.schema import Step
        from copiloto.plugin import CopilotoPlugin
        plugin = CopilotoPlugin(iface)
        plugin.initGui()
        plugin.side_tab.button.click()
        dock = plugin.dock
        dock.agent.start_turn("haz buffers")
        steps = [Step("run_processing", {"algorithm": "native:buffer", "parameters": {"INPUT": "estados",
                                                                                      "DISTANCE": d * 1000},
                                         "output_name": "Buffer %d km" % d}) for d in (1, 2, 3)]
        labels = []
        dock.chat.set_thinking_text = lambda text, _orig=dock.chat.set_thinking_text: (labels.append(text),
                                                                                         _orig(text))
        start = dock.chat.start_thinking
        dock.chat.start_thinking = lambda text="Pensando", _s=start: (labels.append(text), _s(text))
        # Detener al terminar el primer paso: el segundo y el tercero no se ejecutan.
        add_step = dock.chat.add_step

        def add_step_and_stop(*a, **k):
            row = add_step(*a, **k)
            dock.stop()
            return row
        dock.chat.add_step = add_step_and_stop
        dock._run_steps(steps)
        self.assertTrue(dock.busy)
        self.assertEqual(dock.btn_send.text(), "■")
        self.assertTrue(wait_until(lambda: not dock.busy), dock.chat.text())
        self.assertIn("Paso 1/3: Ejecutar geoproceso: native:buffer", " | ".join(labels))
        self.assertTrue(QgsProject.instance().mapLayersByName("Buffer 1 km"))
        self.assertFalse(QgsProject.instance().mapLayersByName("Buffer 2 km"))
        self.assertIn("Detenido: se completaron 1 de 3", dock.chat.text())
        self.assertTrue(dock.agent.messages[-1]["content"].startswith("El usuario DETUVO"))
        self.assertEqual(dock.btn_send.text(), "↑")
        # Sin detener: los tres pasos se completan y el turno sigue normalmente
        dock.chat.add_step = add_step
        dock.agent.start_turn("haz buffers")
        steps[0].args["output_name"] = "Buffer 1 km (b)"
        dock._run_steps(steps)
        self.assertTrue(wait_until(lambda: not dock.busy, 30), dock.chat.text())
        for name in ("Buffer 1 km (b)", "Buffer 2 km", "Buffer 3 km"):
            self.assertTrue(QgsProject.instance().mapLayersByName(name), name)
        self.assertIn("Paso 3/3", " | ".join(labels))
        plugin.unload()

    def test_setup_dialog_builds(self):
        from copiloto.ui.setup_dialog import SetupDialog
        dlg = SetupDialog(None)
        self.assertGreater(dlg.cb_model.count(), 0)
        self.assertTrue(dlg.lbl_fail.text())
        from qgis.PyQt.QtWidgets import QLabel
        legal = dlg.findChild(QLabel, "legalLabel")
        self.assertIn("PRIVACIDAD.md", legal.text())
        self.assertTrue(os.path.exists(os.path.join(ROOT, "copiloto", "PRIVACIDAD.md")))
        self.assertTrue(os.path.exists(os.path.join(ROOT, "copiloto", "LICENSE")))
        self.assertEqual(dlg.cb_model.itemData(0), "copiloto-qgis-1.7b")
        dlg.close()


if __name__ == "__main__":
    unittest.main()
