"""Punto de entrada: pestaña lateral derecha «Copiloto», menú y panel de chat."""

import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .core import settings

_HERE = os.path.dirname(__file__)


def _right_area():
    value = getattr(Qt, "RightDockWidgetArea", None)
    return value if value is not None else Qt.DockWidgetArea.RightDockWidgetArea


class CopilotoPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dock = None
        self.tools = None
        self.side_tab = None

    def initGui(self):
        from .ui.side_tab import SideTabBar
        icon = QIcon(os.path.join(_HERE, "resources", "icon.svg"))
        self.action = QAction(icon, "Mostrar/ocultar Copiloto", self.iface.mainWindow())
        self.action.triggered.connect(lambda: self.toggle(not self._dock_visible()))
        self.iface.addPluginToMenu("&Copiloto", self.action)
        self.settings_action = QAction("Modelo y configuración…", self.iface.mainWindow())
        self.settings_action.triggered.connect(self.open_settings)
        self.iface.addPluginToMenu("&Copiloto", self.settings_action)
        self.side_tab = SideTabBar(self.iface.mainWindow(), self.toggle)

    def unload(self):
        if self.dock:
            try:
                self.dock.provider.shutdown()
            except Exception:  # noqa: BLE001
                pass
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None
        if self.side_tab:
            self.iface.mainWindow().removeToolBar(self.side_tab)
            self.side_tab.deleteLater()
            self.side_tab = None
        for act in (self.action, getattr(self, "settings_action", None)):
            if act:
                self.iface.removePluginMenu("&Copiloto", act)
        self.action = None
        # Por si quedó un motor iniciado.
        from .providers.llamacpp import SERVER
        SERVER.stop()

    def _dock_visible(self):
        return self.dock is not None and self.dock.isVisible()

    def _ensure_dock(self):
        if self.dock is None:
            from .tools.qgis_tools import QgisTools
            from .ui.chat_dock import ChatDock
            self.tools = QgisTools(self.iface)
            self.dock = ChatDock(self.iface, self.tools, self.open_settings, self.iface.mainWindow())
            self.dock.setAllowedAreas(_right_area())
            self.iface.addDockWidget(_right_area(), self.dock)
            self.dock.visibilityChanged.connect(self._on_dock_visibility)
        return self.dock

    def _on_dock_visibility(self, visible):
        if self.side_tab:
            self.side_tab.set_checked(visible)

    def toggle(self, show):
        dock = self._ensure_dock()
        dock.setVisible(bool(show))
        if show:
            dock.raise_()
            dock.input.setFocus()
            if not settings.first_run_done():
                self.open_settings()
        if self.side_tab:
            self.side_tab.set_checked(bool(show))

    def open_settings(self):
        from .ui.setup_dialog import SetupDialog
        dlg = SetupDialog(self.iface.mainWindow())
        dlg.exec()
        if self.dock is not None:
            self.dock.reload_provider()
