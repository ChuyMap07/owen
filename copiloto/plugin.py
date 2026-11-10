"""Punto de entrada: pestaña lateral «Owen» en la ventana principal Y en cada diseñador de layouts."""

import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
try:
    from qgis.PyQt.QtGui import QAction  # Qt6 / QGIS 4
except ImportError:
    from qgis.PyQt.QtWidgets import QAction  # Qt5 / QGIS 3

from .core import settings

_HERE = os.path.dirname(__file__)


def _right_area():
    value = getattr(Qt, "RightDockWidgetArea", None)
    return value if value is not None else Qt.DockWidgetArea.RightDockWidgetArea


class _Surface:
    """Una ventana con su pestaña lateral y su panel de chat (lienzo principal o un diseñador)."""

    def __init__(self, plugin, window, add_dock, remove_dock, layout=None):
        from .ui.side_tab import SideTabBar
        self.plugin = plugin
        self.window = window
        self.add_dock = add_dock
        self.remove_dock = remove_dock
        self.layout = layout
        self.dock = None
        self.tab = SideTabBar(window, self.toggle)

    def visible(self):
        return self.dock is not None and self.dock.isVisible()

    def ensure_dock(self):
        if self.dock is None:
            from .ui.chat_dock import ChatDock
            self.dock = ChatDock(self.plugin.iface, self.plugin.get_tools(), self.plugin.open_settings, self.window,
                                 layout=self.layout)
            self.dock.setAllowedAreas(_right_area())
            self.add_dock(_right_area(), self.dock)
            self.dock.visibilityChanged.connect(self.tab.set_checked)
        return self.dock

    def toggle(self, show):
        dock = self.ensure_dock()
        dock.setVisible(bool(show))
        if show:
            dock.raise_()
            dock.input.setFocus()
            if not settings.first_run_done():
                self.plugin.open_settings()
        self.tab.set_checked(bool(show))

    def remove(self):
        if self.dock is not None:
            try:
                self.remove_dock(self.dock)
            except Exception:  # noqa: BLE001 - la ventana puede estar cerrándose
                pass
            self.dock.deleteLater()
            self.dock = None
        try:
            self.window.removeToolBar(self.tab)
        except Exception:  # noqa: BLE001
            pass
        self.tab.deleteLater()


class CopilotoPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.tools = None
        self.main = None
        self.designers = {}  # id(designer) -> _Surface

    # Compatibilidad con código anterior.
    @property
    def dock(self):
        return self.main.dock if self.main else None

    @property
    def side_tab(self):
        return self.main.tab if self.main else None

    def get_tools(self):
        if self.tools is None:
            from .tools.qgis_tools import QgisTools
            self.tools = QgisTools(self.iface)
        return self.tools

    def initGui(self):
        icon = QIcon(os.path.join(_HERE, "resources", "owen.svg"))
        self.action = QAction(icon, "Mostrar/ocultar Owen", self.iface.mainWindow())
        self.action.triggered.connect(lambda: self.toggle(not self.main.visible()))
        self.iface.addPluginToMenu("&Owen", self.action)
        self.settings_action = QAction("Modelo y configuración…", self.iface.mainWindow())
        self.settings_action.triggered.connect(self.open_settings)
        self.iface.addPluginToMenu("&Owen", self.settings_action)
        self.main = _Surface(self, self.iface.mainWindow(), self.iface.addDockWidget, self.iface.removeDockWidget)
        # También en los diseñadores de layout (los ya abiertos y los que se abran).
        for signal, slot in (("layoutDesignerOpened", self.on_designer_opened),
                             ("layoutDesignerWillBeClosed", self.on_designer_closed)):
            sig = getattr(self.iface, signal, None)
            if sig is not None:
                sig.connect(slot)
        for designer in getattr(self.iface, "openLayoutDesigners", lambda: [])():
            self.on_designer_opened(designer)

    def on_designer_opened(self, designer):
        key = id(designer)
        if key in self.designers:
            return
        window = designer.window()
        self.designers[key] = _Surface(self, window, window.addDockWidget, window.removeDockWidget,
                                       layout=designer.layout())

    def on_designer_closed(self, designer):
        surface = self.designers.pop(id(designer), None)
        if surface is not None:
            surface.remove()

    def unload(self):
        for signal, slot in (("layoutDesignerOpened", self.on_designer_opened),
                             ("layoutDesignerWillBeClosed", self.on_designer_closed)):
            sig = getattr(self.iface, signal, None)
            if sig is not None:
                try:
                    sig.disconnect(slot)
                except (TypeError, RuntimeError):
                    pass
        for surface in list(self.designers.values()):
            surface.remove()
        self.designers.clear()
        if self.main is not None:
            if self.main.dock is not None:
                try:
                    self.main.dock.provider.shutdown()
                except Exception:  # noqa: BLE001
                    pass
            self.main.remove()
            self.main = None
        for act in (self.action, getattr(self, "settings_action", None)):
            if act:
                self.iface.removePluginMenu("&Owen", act)
        self.action = None
        from .providers.llamacpp import SERVER
        SERVER.stop()

    def toggle(self, show):
        self.main.toggle(show)

    def open_settings(self):
        from .ui.setup_dialog import SetupDialog
        dlg = SetupDialog(self.iface.mainWindow())
        dlg.exec()
        for surface in [self.main] + list(self.designers.values()):
            if surface is not None and surface.dock is not None:
                surface.dock.reload_provider()
