"""Punto de entrada del complemento: menú, barra de herramientas y panel."""

import os

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction

from .core import settings

_HERE = os.path.dirname(__file__)


class CopilotoPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dock = None
        self.tools = None

    def initGui(self):
        icon = QIcon(os.path.join(_HERE, "resources", "icon.svg"))
        self.action = QAction(icon, "Copiloto (asistente IA)", self.iface.mainWindow())
        self.action.setCheckable(True)
        self.action.triggered.connect(self.toggle)
        self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToMenu("&Copiloto", self.action)

    def unload(self):
        if self.dock:
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None
        if self.action:
            self.iface.removePluginMenu("&Copiloto", self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action = None

    def _ensure_dock(self):
        if self.dock is None:
            from .tools.qgis_tools import QgisTools
            from .ui.chat_dock import ChatDock
            self.tools = QgisTools(self.iface)
            self.dock = ChatDock(self.iface, self.tools, self.open_settings, self.iface.mainWindow())
            self.dock.visibilityChanged.connect(self.action.setChecked)
            area = getattr(Qt, "RightDockWidgetArea", None) or Qt.DockWidgetArea.RightDockWidgetArea
            self.iface.addDockWidget(area, self.dock)
        return self.dock

    def toggle(self, checked=None):
        dock = self._ensure_dock()
        show = not dock.isVisible() if checked is None else checked
        dock.setVisible(show)
        if show and not settings.first_run_done():
            self.open_settings()

    def open_settings(self):
        from .ui.setup_dialog import SetupDialog
        dlg = SetupDialog(self.iface.mainWindow())
        dlg.exec()
        if self.dock is not None:
            self.dock.reload_provider()
