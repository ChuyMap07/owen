"""El plugin se instala en la barra del panel Capas y en el menú contextual de las capas."""

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


class FakeIface:
    """Lo mínimo de ``QgisInterface`` con una ventana real que imita la de QGIS."""

    def __init__(self, with_layers_panel=True):
        from qgis.PyQt.QtCore import pyqtSignal, QObject
        from qgis.PyQt.QtWidgets import QDockWidget, QMainWindow, QToolBar

        from owen.simbologia.compat import QAction

        class Signals(QObject):
            currentLayerChanged = pyqtSignal(object)

        self.signals = Signals()
        self.currentLayerChanged = self.signals.currentLayerChanged
        self.window = QMainWindow()
        self.toolbar_icons, self.custom_actions, self.docks = [], [], []
        self.active = None
        if with_layers_panel:
            layers = QDockWidget("Capas", self.window)
            layers.setObjectName("Layers")
            toolbar = QToolBar(layers)
            self.style_action = QAction("Estilo de capas", self.window)
            self.style_action.setObjectName("mActionStyleDock")
            self.other_action = QAction("Filtrar", self.window)
            toolbar.addAction(self.style_action)
            toolbar.addAction(self.other_action)
            self.layers_toolbar = toolbar

    def mainWindow(self):  # noqa: N802
        return self.window

    def addToolBarIcon(self, action):  # noqa: N802
        self.toolbar_icons.append(action)

    def removeToolBarIcon(self, action):  # noqa: N802
        self.toolbar_icons.remove(action)

    def addPluginToVectorMenu(self, menu, action):  # noqa: N802
        pass

    def removePluginVectorMenu(self, menu, action):  # noqa: N802
        pass

    def addCustomActionForLayerType(self, action, menu, layer_type, all_layers):  # noqa: N802
        self.custom_actions.append((action, layer_type))

    def removeCustomActionForLayerType(self, action):  # noqa: N802
        self.custom_actions = [item for item in self.custom_actions if item[0] is not action]
        return True

    def addDockWidget(self, area, dock):  # noqa: N802
        self.docks.append(dock)
        self.window.addDockWidget(area, dock)

    def removeDockWidget(self, dock):  # noqa: N802
        self.window.removeDockWidget(dock)

    def activeLayer(self):  # noqa: N802
        return self.active

    def mapCanvas(self):  # noqa: N802
        return None

    def layerTreeView(self):  # noqa: N802
        return None


def test_button_goes_next_to_layer_styling(qgis_app):
    from owen.simbologia.plugin import SimbologiaAvanzadaPlugin

    iface = FakeIface()
    plugin = SimbologiaAvanzadaPlugin(iface)
    plugin.initGui()
    actions = iface.layers_toolbar.actions()
    assert actions == [iface.style_action, plugin.action, iface.other_action]
    assert iface.toolbar_icons == []  # no se duplica en la barra de complementos
    assert len(iface.custom_actions) == 2  # menú contextual de vectores y rásteres
    plugin.unload()
    assert iface.layers_toolbar.actions() == [iface.style_action, iface.other_action]
    assert iface.custom_actions == []


def test_falls_back_to_plugins_toolbar(qgis_app):
    from owen.simbologia.plugin import SimbologiaAvanzadaPlugin

    iface = FakeIface(with_layers_panel=False)
    plugin = SimbologiaAvanzadaPlugin(iface)
    plugin.initGui()
    assert iface.toolbar_icons == [plugin.action]
    plugin.unload()
    assert iface.toolbar_icons == []


def test_button_and_context_menu_open_the_panel(qgis_app):
    from owen.simbologia.plugin import SimbologiaAvanzadaPlugin

    iface = FakeIface()
    iface.active = make_layer("Polygon")
    plugin = SimbologiaAvanzadaPlugin(iface)
    plugin.initGui()
    plugin.action.setChecked(True)  # botón de la barra de Capas
    assert plugin.dock is not None and plugin.dock.layer is iface.active
    plugin.action.setChecked(False)
    other = make_layer("Point")
    iface.active = other
    plugin.context_action.trigger()  # clic derecho → Simbología avanzada…
    assert plugin.action.isChecked() and plugin.dock.layer is other
    plugin.unload()
