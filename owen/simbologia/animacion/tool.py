"""Conexión con QGIS: una acción en el menú y el panel, que se crea la primera vez que se abre."""

from qgis.PyQt.QtCore import Qt
from .i18n import tr

try:  # Qt6 movió QAction a QtGui
    from qgis.PyQt.QtGui import QAction
except ImportError:  # pragma: no cover - Qt5 antiguo
    from qgis.PyQt.QtWidgets import QAction


class AnimationTool:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dock = None
        self.menu = None

    def install(self, menu, icon):
        """``menu``: nombre del menú del complemento dentro de Vectorial."""
        self.menu = menu
        self.action = QAction(icon, tr("Animación de mapas…"), self.iface.mainWindow())
        self.action.setObjectName("mActionAnimacionMapas")
        self.action.triggered.connect(lambda *_: self.show())
        self.iface.addPluginToVectorMenu(menu, self.action)

    def show(self):
        if self.dock is None:
            from .dock import AnimationDock

            self.dock = AnimationDock(self.iface, self.iface.mainWindow())
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.show()
        self.dock.raise_()

    def unload(self):
        if self.dock is not None:
            self.dock.close_down()
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None
        if self.action is not None:
            self.iface.removePluginVectorMenu(self.menu, self.action)
            self.action.deleteLater()
            self.action = None
