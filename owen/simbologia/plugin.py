"""Punto de entrada del plugin en QGIS.

Como en ArcGIS Pro, el panel se abre desde donde están las capas:

* un botón en la barra del panel **Capas**, junto al de "Abrir el panel de estilo de capas";
* "Simbología avanzada…" en el menú del **clic derecho** sobre una capa vectorial o ráster.

Las herramientas de cartografía (máscaras, refinamiento y generalización) están en la Caja de
herramientas de Procesos y en Vectorial → Simbología avanzada → Herramientas de cartografía.

Si la barra del panel Capas no existe (otra versión o configuración de QGIS), el botón se
pone en la barra de complementos.
"""

import os

from qgis.core import QgsApplication
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QDockWidget, QMenu, QToolBar

from .carto.provider import CartographyProvider, fill_menu
from .animacion import AnimationTool
from .compat import QAction
from .ui.dock import SymbologyDock
from .i18n import tr

MENU = tr("&Simbología avanzada")
TITLE = tr("Simbología avanzada")
#: objectName del panel de capas y de la acción "Abrir el panel de estilo de capas" en QGIS.
LAYERS_DOCK = "Layers"
STYLE_DOCK_ACTION = "mActionStyleDock"


def plugin_icon():
    return QIcon(os.path.join(os.path.dirname(__file__), "icon.svg"))


def _layer_types():
    from qgis.core import Qgis, QgsMapLayer

    enum = getattr(Qgis, "LayerType", None)
    if enum is not None and hasattr(enum, "Vector"):
        return [enum.Vector, enum.Raster]
    return [QgsMapLayer.VectorLayer, QgsMapLayer.RasterLayer]


class SimbologiaAvanzadaPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.dock = None
        self._front = False
        self.on_dock = None          # Owen: se llama con el panel recién creado, para darle su pestaña lateral
        self.action = None
        self.context_action = None
        self.layers_toolbar = None
        self.provider = None
        self.tools_menu = None
        self.tools_action = None
        self.animation = None

    # -- instalación ---------------------------------------------------------------
    def initGui(self):  # noqa: N802 - API de QGIS
        main = self.iface.mainWindow()
        self.action = QAction(plugin_icon(), TITLE, main)
        self.action.setObjectName("mActionSimbologiaAvanzada")
        self.action.setCheckable(True)
        self.action.setToolTip(tr("Simbología avanzada (al estilo ArcGIS Pro)"))
        self.action.toggled.connect(self._toggle)

        if not self._install_in_layers_panel():
            self.iface.addToolBarIcon(self.action)
        self.iface.addPluginToVectorMenu(MENU, self.action)

        # Clic derecho sobre una capa → Simbología avanzada…
        self.context_action = QAction(plugin_icon(), TITLE + "…", main)
        self.context_action.triggered.connect(self.show_for_active_layer)
        for layer_type in _layer_types():
            self.iface.addCustomActionForLayerType(self.context_action, "", layer_type, True)
        self._install_tools(main)
        self.animation = AnimationTool(self.iface)
        self.animation.install(MENU, plugin_icon())

    # -- herramientas de cartografía ---------------------------------------------------
    def initProcessing(self):  # noqa: N802 - API de QGIS (también la llama qgis_process)
        self.provider = CartographyProvider(plugin_icon())
        QgsApplication.processingRegistry().addProvider(self.provider)

    def _install_tools(self, main):
        self.initProcessing()
        self.tools_menu = fill_menu(QMenu(tr("Herramientas de cartografía"), main), self._run_tool)
        self.tools_action = self.tools_menu.menuAction()
        self.iface.addPluginToVectorMenu(MENU, self.tools_action)

    def _run_tool(self, algorithm_id):
        try:
            import processing
        except ImportError:
            self.iface.messageBar().pushWarning(
                TITLE, tr("Activa el complemento «Procesos» de QGIS para usar las herramientas de cartografía."))
            return
        processing.execAlgorithmDialog(algorithm_id, {})

    def _install_in_layers_panel(self):
        """Pone el botón en la barra del panel Capas, después del de estilo de capas."""
        main = self.iface.mainWindow()
        layers_dock = main.findChild(QDockWidget, LAYERS_DOCK) if main is not None else None
        if layers_dock is None:
            return False
        toolbars = layers_dock.findChildren(QToolBar)
        if not toolbars:
            return False
        toolbar = toolbars[0]
        actions = toolbar.actions()
        style_action = main.findChild(QAction, STYLE_DOCK_ACTION)
        if style_action in actions:
            index = actions.index(style_action)
            following = actions[index + 1] if index + 1 < len(actions) else None
            if following is not None:
                toolbar.insertAction(following, self.action)
            else:
                toolbar.addAction(self.action)
        else:
            toolbar.addAction(self.action)
        self.layers_toolbar = toolbar
        return True

    # -- panel ------------------------------------------------------------------------
    def _ensure_dock(self):
        if self.dock is None:
            self.dock = SymbologyDock(self.iface, self.iface.mainWindow())
            self._place_dock()
            self.dock.visibilityChanged.connect(self._sync_button)
            self.iface.currentLayerChanged.connect(self.dock.set_layer)
            self.dock.set_layer(self.iface.activeLayer())
            if self.on_dock is not None:
                self.on_dock(self.dock)
        return self.dock

    def _place_dock(self):
        """A la derecha. Si ahí ya hay otro panel abierto (el chat de Owen), en pestañas con él: apilados no caben."""
        area, main = Qt.DockWidgetArea.RightDockWidgetArea, self.iface.mainWindow()
        others = [d for d in main.findChildren(QDockWidget) if d is not self.dock and d.window() is main
                  and not d.isHidden() and not d.isFloating() and main.dockWidgetArea(d) == area]
        self.iface.addDockWidget(area, self.dock)
        if others:
            main.tabifyDockWidget(max(others, key=lambda d: d.height()), self.dock)
        if self.dock.width() < 420 and main.width() >= 1500:          # sus controles se cortan en un panel angosto
            main.resizeDocks([self.dock], [420], Qt.Orientation.Horizontal)

    def _sync_button(self, front):
        """El botón queda pulsado mientras el panel esté abierto, aunque otra pestaña lo tape."""
        self._front = bool(front)
        blocked = self.action.blockSignals(True)
        self.action.setChecked(not self.dock.isHidden())
        self.action.blockSignals(blocked)

    def _toggle(self, checked):
        if checked:
            dock = self._ensure_dock()
            dock.show()
            dock.raise_()
        elif self.dock is not None and not self._front and not self.dock.isHidden():
            self.action.setChecked(True)          # estaba detrás de otra pestaña: pasa al frente
        elif self.dock is not None:
            self.dock.close()                     # como con su X: también se va su pestaña lateral

    def show_for_active_layer(self):
        """Abre el panel con la capa activa (la del clic derecho)."""
        dock = self._ensure_dock()
        dock.set_layer(self.iface.activeLayer())
        if not self.action.isChecked():
            self.action.setChecked(True)
        dock.show()
        dock.raise_()

    # -- desinstalación ----------------------------------------------------------------
    def unload(self):
        if self.animation is not None:
            self.animation.unload()
            self.animation = None
        if self.dock is not None:
            try:
                self.iface.currentLayerChanged.disconnect(self.dock.set_layer)
            except (TypeError, RuntimeError):
                pass
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None
        if self.tools_action is not None:
            self.iface.removePluginVectorMenu(MENU, self.tools_action)
            self.tools_menu.deleteLater()
            self.tools_menu = self.tools_action = None
        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None
        if self.context_action is not None:
            self.iface.removeCustomActionForLayerType(self.context_action)
            self.context_action.deleteLater()
            self.context_action = None
        if self.action is not None:
            self.iface.removePluginVectorMenu(MENU, self.action)
            if self.layers_toolbar is not None:
                self.layers_toolbar.removeAction(self.action)
                self.layers_toolbar = None
            else:
                self.iface.removeToolBarIcon(self.action)
            self.action.deleteLater()
            self.action = None
