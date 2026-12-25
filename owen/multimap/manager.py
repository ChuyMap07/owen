"""Varios mapas en un proyecto, con pestañas de mapas y layouts (complemento Multimap Layout 1.5.3 de Jesús Mora, unido a Owen).

Cada mapa (pestaña) tiene sus propias capas, SRC, encuadre, filtros y simbología. Las capas de los mapas que no se están viendo
salen del registro del proyecto y quedan guardadas en `_hidden`: así Owen y cualquier otro complemento trabajan sólo con el
mapa activo. Al guardar, el proyecto queda en un formato que cualquier QGIS abre completo (`portable.py`).

`core/maps.py` es la puerta de entrada para el resto de Owen: nadie más debería usar esta clase directamente.
"""
from contextlib import contextmanager
import json
import os
import time
import uuid

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsFeature,
    QgsLayerTree,
    QgsLayoutItem,
    QgsLayoutItemLegend,
    QgsLayoutItemMap,
    QgsMapLayer,
    QgsMapLayerStyle,
    QgsMemoryProviderUtils,
    QgsMessageLog,
    QgsPrintLayout,
    QgsProject,
    QgsReadWriteContext,
    QgsRectangle,
    QgsVectorLayer,
    QgsVirtualLayerDefinition,
)
from qgis.PyQt.QtCore import QPoint, QRect, QSize, Qt, QTimer, QUrl
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import (
    QApplication,
    QDockWidget,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

try:
    from qgis.PyQt.QtGui import QAction
except ImportError:  # PyQt5 sin shim
    from qgis.PyQt.QtWidgets import QAction

from .attribute_table import (DOCK as TABLE_DOCK, TAB as TABLE_TAB, WINDOW as TABLE_WINDOW, TableManager,
                              default_mode as table_default_mode, set_default_mode as set_table_default_mode,
                              table_icon)
from .catalog import CatalogDock
from ..core.i18n import tr
from .common import FLAT, KEY, NONE, PROP, SKIP, qenum
from .dialogs import LayoutDialog, TabNameEdit
from .map_window import MapViewWindow, SideMapView
from .scene_page import ScenePage, scene_icon
from .scene_ribbon import RibbonBar
from .portable import GROUP_PROP, make_portable, read_document
from . import layout_links, templates
from .tabbar import (
    ProTabBar,
    StripPlacer,
    retire,
    add_button_stylesheet,
    icon_button_stylesheet,
    strip_icon,
    strip_stylesheet,
    style_colors,
    tab_icon,
)


# ----------------------------------------------------------- compatibilidad
_enum = qenum   # compatibilidad: acceso a enums con y sin ambito (PyQt5 / PyQt6)


def _ref_lower_left():
    """Punto de referencia 'abajo a la izquierda' de un elemento de layout.
    El nombre cambio entre versiones (LowerLeft en 3.x, BottomLeft en Qgis.ReferencePoint)."""
    try:
        from qgis.core import Qgis
        return Qgis.ReferencePoint.BottomLeft
    except Exception:
        pass
    try:
        return QgsLayoutItem.ReferencePoint.LowerLeft
    except Exception:
        pass
    return getattr(QgsLayoutItem, "LowerLeft", None)


def _private_flag():
    try:
        from qgis.core import Qgis
        return Qgis.MapLayerFlag.Private
    except Exception:
        pass
    try:
        return QgsMapLayer.LayerFlag.Private
    except Exception:
        return QgsMapLayer.Private


def _mm_unit():
    try:
        from qgis.core import Qgis
        return Qgis.LayoutUnit.Millimeters
    except Exception:
        from qgis.core import QgsUnitTypes
        return QgsUnitTypes.LayoutMillimeters


def _map_item_type():
    try:
        from qgis.core import Qgis
        return int(Qgis.LayoutItemType.Map)
    except Exception:
        from qgis.core import QgsLayoutItemRegistry
        return int(QgsLayoutItemRegistry.LayoutMap)


def _layer_types():
    out = []
    try:
        from qgis.core import Qgis
        for n in ("Vector", "Raster", "Mesh", "PointCloud", "VectorTile"):
            if hasattr(Qgis.LayerType, n):
                out.append(getattr(Qgis.LayerType, n))
        if out:
            return out
    except Exception:
        pass
    try:
        from qgis.core import QgsMapLayerType
        for n in ("VectorLayer", "RasterLayer", "MeshLayer", "PointCloudLayer", "VectorTileLayer"):
            if hasattr(QgsMapLayerType, n):
                out.append(getattr(QgsMapLayerType, n))
    except Exception:
        pass
    return out


PRIVATE = _private_flag()
SUFFIX = " (Multimap)"            # nombre de los grupos del archivo portable
RELEASED = "Capas de otros mapas" + SUFFIX
OURS = "multimap_private"      # la marca «privada» la puso este módulo
MM = _mm_unit()


def _put_central(win, widget, size):
    """Pone el widget central con el tamaño que tenía el anterior: si no, QGIS reparte ese espacio entre los paneles."""
    low = widget.minimumSize()
    docks = [(d, d.width()) for d in win.findChildren(QDockWidget) if d.isVisible() and not d.isFloating()
             and win.dockWidgetArea(d) in [qenum(Qt, "DockWidgetArea", a) for a in ("LeftDockWidgetArea", "RightDockWidgetArea")]]
    widget.setMinimumSize(size)
    win.setCentralWidget(widget)
    win.layout().activate()

    def release():
        try:
            widget.setMinimumSize(low)
            if any(abs(d.width() - w) > 8 for d, w in docks):
                win.resizeDocks([d for d, _w in docks], [w for _d, w in docks], qenum(Qt, "Orientation", "Horizontal"))
        except RuntimeError:            # ya no existe
            pass
    QTimer.singleShot(0, release)


class _MapsSplitter(QSplitter):
    """Lienzo principal y vistas al lado: a partes iguales mientras la persona no mueva el separador."""

    def __init__(self, orientation):
        super().__init__(orientation)
        self.even = True
        self.splitterMoved.connect(self._moved)

    def _moved(self, *_args):
        self.even = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.even and self.count() > 1 and self.widget(1).isVisible():
            self.setSizes([self.width() // 2] * 2)


class MultiMapPlugin:
    MENU = tr("&Owen")

    def __init__(self, iface):
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.maps = []          # [{id, name, crs, extent:[xmin,ymin,xmax,ymax]}]
        self.active_id = None
        self.stored = {}        # id de mapa inactivo -> estructura de su arbol (lista de dicts)
        self._busy = False      # evita reentradas de senales
        self._loading = False   # True mientras QGIS carga/limpia un proyecto
        self.dock = None
        self.menu_actions = []
        self._seen = {}                 # id(layout) -> uuids de items ya conocidos
        self._watched = set()
        self._layout_dirty_slots = {}
        self._watched_item_slots = {}
        self._restoring_layouts = False
        self._designer_by_layout = {}
        self._layouts_by_key = {}       # nombre actual -> QgsPrintLayout abierto
        self._layout_name_slots = {}    # evita conexiones duplicadas y permite desconectar en unload
        self._view_order = []           # claves "map:<id>" y "layout:<nombre>"
        self._map_windows = {}          # mapa id -> ventana secundaria
        self._syncing_floating = False
        self._patched = {}              # id(layout) -> (accion 'Anadir Mapa', menu)
        self._pending = {}              # id(layout) -> (id de mapa elegido, instante, mapa activo previo)
        self._deferred_layout_binds = {}  # (layout, uuid) -> timer, layout, item, mapa, mapa previo
        self._to_convert = None         # (archivo, grupos) por convertir
        self._surgery_pending = False   # tras guardar: convertir el archivo en proyecto portable
        self._hidden = {}               # id -> capa de un mapa inactivo, FUERA del registro del proyecto
        self._layer_by_map = {}         # id de mapa -> id de su ultima capa activa
        self._quiet_crs = False         # True al abrir un proyecto: ajustar el CRS no lo marca como modificado
        self._legacy_noted = set()      # layouts a los que ya se ofrecio enlazar elementos sueltos
        self._unloaded = False
        self._active_designer = None
        self.on_view_changed = None        # lo pone core/maps.py: avisa qué pestaña se ve
        self.scene_book = None             # lo pone tools/scene_view.py: las escenas 3D del proyecto
        self.scene_pages = {}              # id de la escena -> ScenePage (sólo las que tienen pestaña)
        self._layout_strip_window = None   # diseñador que tiene ahora la barra de pestañas
        self.scene_bar = None              # la cinta de la escena que se ve
        self._side_y = 0                   # donde empieza la barra lateral en la vista de mapas
        self._map_strip_pos = None         # donde estan las pestañas en la vista de mapas
        self._map_page = None              # splitter: lienzo principal | vistas acopladas
        self._side_column = None
        self.link_mode = "none"            # navegacion enlazada: none | center | scale
        self._linking = False
        self._pending_side = []
        self.active_view_key = None
        # QGIS borra las relaciones y los registros de temas de mapa de las capas que salen del
        # registro. Se "estacionan" aqui mientras su mapa esta inactivo y se reponen al volver.
        self._parked_relations = {}     # id de relacion -> XML de la relacion
        self._parked_themes = {}        # nombre del tema -> {id de capa: MapThemeLayerRecord}
        self._main_central = None
        self.view_stack = None
        self._main_chrome_visibility = None
        self._native_new_layout_action = None
        self._native_new_layout_enabled = None
        self._new_layout_proxy = None
        self._new_layout_action_hosts = []
        self.catalog = None
        self._catalog_slots = []
        self.tables = None              # tablas de atributos (abajo o en pestaña)
        self._pending_tables = []
        self._closing_tables = False
        self._group_of = {}             # capa -> grupo «… (Multimap)» del archivo del que salió

    # ------------------------------------------------------------------ GUI
    def initGui(self):
        win = self.iface.mainWindow()
        icon = QIcon(os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "owen.svg"))

        self.tabbar = ProTabBar()
        colors = self.tabbar.colors
        self._tab_icon = tab_icon("map", colors)
        self._layout_icon = tab_icon("layout", colors)
        h = self.tabbar.row_height()

        self.btn_add = QToolButton()
        self.btn_add.setText("+")
        self.btn_add.setToolTip(tr("Nuevo mapa, escena 3D o Layout"))
        self.btn_add.setAutoRaise(True)
        self.btn_add.setFixedSize(h + 6, h)
        self.btn_add.setStyleSheet(add_button_stylesheet(colors))

        w = QWidget()
        w.setObjectName("mmStrip")
        w.setAttribute(qenum(Qt, "WidgetAttribute", "WA_StyledBackground"), True)
        w.setStyleSheet(strip_stylesheet(colors))
        w.setFixedHeight(h)
        lay = QHBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.tabbar)
        lay.addWidget(self.btn_add)
        lay.addStretch(1)
        # Navegacion enlazada entre el lienzo principal y las vistas acopladas / en ventana.
        self.btn_link = self._icon_button("link", tr("Enlazar vistas"), h, colors)
        self.btn_link.setCheckable(True)
        link_menu = QMenu(self.btn_link)
        self._link_actions = {}
        for mode, text in (("none", tr("Sin enlazar")), ("center", tr("Enlazar centro")),
                           ("scale", tr("Enlazar centro y escala"))):
            act = link_menu.addAction(text)
            act.setCheckable(True)
            act.triggered.connect(lambda _c=False, m=mode: self.set_link_mode(m))
            self._link_actions[mode] = act
        self.btn_link.setMenu(link_menu)
        self.btn_link.setPopupMode(qenum(QToolButton, "ToolButtonPopupMode", "InstantPopup"))
        lay.addWidget(self.btn_link)
        self._update_link_button()
        # Ver dos (o mas) mapas a la vez: el mapa elegido se acopla a la derecha del lienzo.
        self.btn_side = self._icon_button("side", tr("Lado a lado: ver otro mapa junto al lienzo principal"), h, colors)
        side_menu = QMenu(self.btn_side)
        side_menu.aboutToShow.connect(lambda m=side_menu: self._fill_side_menu(m))
        self.btn_side.setMenu(side_menu)
        self.btn_side.setPopupMode(qenum(QToolButton, "ToolButtonPopupMode", "InstantPopup"))
        lay.insertWidget(lay.indexOf(self.btn_link), self.btn_side)
        self.btn_scene = self._scene_button(h, colors)
        lay.addWidget(self.btn_scene)

        self.strip = w
        self.placer = None
        self.dock = None
        try:    # lo normal: la barra va dentro del widget central, pegada al lienzo
            self.placer = StripPlacer(w, win.centralWidget(), self.canvas)
        except Exception as e:
            QgsMessageLog.logMessage(
                "No se pudo pegar la barra al lienzo (%s); se usa un panel." % e, "Owen"
            )
            self.placer = None
            self.dock = QDockWidget("Owen", win)
            self.dock.setObjectName("MultiMapLayoutDock")
            self.dock.setTitleBarWidget(QWidget())  # sin barra de titulo
            self.dock.setFeatures(qenum(QDockWidget, "DockWidgetFeature", "NoDockWidgetFeatures"))
            self.dock.setWidget(w)
            self.iface.addDockWidget(qenum(Qt, "DockWidgetArea", "TopDockWidgetArea"), self.dock)

        if self.placer is not None:     # colores definitivos cuando la ventana ya esta pintada
            QTimer.singleShot(300, self._restyle)
        # takeCentralWidget: QMainWindow no debe borrar el widget central original de QGIS
        # (lienzo, barra de mensajes) al poner el contenedor de vistas en su lugar.
        size = win.centralWidget().size()
        self._main_central = win.takeCentralWidget()
        self.view_stack = QStackedWidget(win)
        # Como el lienzo de QGIS: el espacio libre es suyo y no de los paneles que se abran.
        grow = qenum(QSizePolicy, "Policy", "Expanding")
        self.view_stack.setSizePolicy(grow, grow)
        # Pagina de mapas: lienzo principal de QGIS y, a su derecha, las vistas acopladas.
        self._map_page = _MapsSplitter(qenum(Qt, "Orientation", "Horizontal"))
        self._map_page.setObjectName("MultiMapViewsSplitter")
        self._map_page.setChildrenCollapsible(False)
        self._map_page.addWidget(self._main_central)
        self._side_column = QSplitter(qenum(Qt, "Orientation", "Vertical"))
        self._side_column.setChildrenCollapsible(False)
        self._map_page.addWidget(self._side_column)
        self._side_column.hide()
        self.view_stack.addWidget(self._map_page)
        _put_central(win, self.view_stack, size)
        self.tabbar.setContextMenuPolicy(qenum(Qt, "ContextMenuPolicy", "CustomContextMenu"))
        self._connect_tabbar(self.tabbar)
        self._new_menu(self.btn_add)
        self._build_layout_toolbar()
        self._replace_native_new_layout_action()

        # Menu de complementos
        self.act_add = QAction(icon, tr("Nuevo mapa"), win)
        self.act_scene = QAction(scene_icon(), tr("Nueva escena 3D"), win)
        self.act_scene.triggered.connect(lambda *_: self.new_scene())
        self.act_tables = QAction(table_icon(), tr("Al abrir una tabla (F6, menú de la capa…)"), win)
        places = QMenu(win)
        places.aboutToShow.connect(lambda: self._fill_table_places(places))
        self.act_tables.setMenu(places)
        self.act_dup = QAction(icon, tr("Duplicar mapa activo"), win)
        self.act_layout = QAction(icon, tr("Crear layout con todos los mapas…"), win)
        self.act_assign = QAction(icon, tr("Asignar mapa a elementos del layout…"), win)
        self.act_add.triggered.connect(self.add_map)
        self.act_dup.triggered.connect(self.duplicate_map)
        self.act_layout.triggered.connect(self.create_layout)
        self.act_assign.triggered.connect(self.assign_map_to_layout_items)
        self.catalog = CatalogDock(self, win)
        self.iface.addDockWidget(qenum(Qt, "DockWidgetArea", "RightDockWidgetArea"), self.catalog)
        self.act_catalog = self.catalog.toggleViewAction()
        self.act_catalog.setIcon(icon)
        self.act_catalog.setText(tr("Catálogo de mapas y Layouts"))
        self.act_catalog.setToolTip(tr("Catálogo de mapas y Layouts"))
        self.catalog.hide()          # lo abre su pestaña de la barra lateral, donde está la de Owen (plugin.py)
        manager = QgsProject.instance().layoutManager()
        for sig, slot in ((manager.layoutAdded, self._on_layout_added),
                          (manager.layoutRemoved, self._on_layout_removed),
                          (manager.layoutRenamed, lambda *_: self._refresh_catalog())):
            sig.connect(slot)
            self._catalog_slots.append((sig, slot))
        self.menu_actions = [self.act_add, self.act_scene, self.act_dup, self.act_layout, self.act_assign, self.act_catalog, self.act_tables]
        for a in self.menu_actions:
            self.iface.addPluginToMenu(self.MENU, a)

        self.tables = TableManager(self)

        # Menu contextual de las capas: Multimapa > copiar / mover
        self.act_table_dock = QAction(table_icon(), tr("Abrir tabla de atributos (abajo)"), win)
        self.act_table_tab = QAction(table_icon(), tr("Abrir tabla de atributos en pestaña"), win)
        self.act_table_dock.triggered.connect(lambda *_: self.open_table(None, TABLE_DOCK))
        self.act_table_tab.triggered.connect(lambda *_: self.open_table(None, TABLE_TAB))
        types = _layer_types()
        if types:
            for a in (self.act_table_dock, self.act_table_tab):
                try:
                    self.iface.addCustomActionForLayerType(a, "Owen", types[0], True)
                except Exception:
                    pass
        self.act_copy = QAction(tr("Copiar a otro mapa…"), win)
        self.act_move = QAction(tr("Mover a otro mapa…"), win)
        self.act_copy.triggered.connect(self.copy_selected_layers)
        self.act_move.triggered.connect(self.move_selected_layers)
        for t in _layer_types():
            for a in (self.act_copy, self.act_move):
                try:
                    self.iface.addCustomActionForLayerType(a, "Owen", t, True)
                except Exception:
                    pass

        # Disenador de layouts: lista de mapas en "Anadir Mapa" + panel
        try:
            self.iface.layoutDesignerOpened.connect(self._on_designer_opened)
        except Exception:
            pass
        try:
            self.iface.layoutDesignerWillBeClosed.connect(self._on_designer_will_close)
        except Exception:
            pass
        for d in self._designers():
            self._on_designer_opened(d)

        prj = QgsProject.instance()
        prj.layersAdded.connect(self._on_layers_added)
        prj.writeProject.connect(self._on_write)
        prj.cleared.connect(self._on_cleared)
        prj.readProject.connect(self._on_read_project)
        prj.projectSaved.connect(self._after_save)
        try:
            prj.crsChanged.connect(self._on_project_crs_changed)
        except Exception:
            pass
        try:    # las tablas se cierran ANTES de que QGIS borre las capas
            prj.aboutToBeCleared.connect(self._close_all_tables)
        except Exception:
            pass
        self.canvas.destinationCrsChanged.connect(self._on_crs_changed)
        self.canvas.extentsChanged.connect(self._sync_floating_from_main)
        self.canvas.extentsChanged.connect(self._on_main_extent_changed)
        try:
            self._layer_model = self.iface.layerTreeView().model()
            self._layer_model_signals = []
            for signal_name in ("dataChanged", "rowsInserted", "rowsRemoved", "rowsMoved", "layoutChanged"):
                signal = getattr(self._layer_model, signal_name, None)
                if signal is not None:
                    signal.connect(self._on_main_layer_tree_changed)
                    self._layer_model_signals.append(signal)
        except Exception:
            self._layer_model = None
            self._layer_model_signals = []
        self.iface.projectRead.connect(self._load_state)
        self.iface.newProjectCreated.connect(self._on_project_new)

        self._load_state()  # por si ya hay un proyecto abierto

    def unload(self):
        self._unloaded = True
        self.finish_save()               # se guardó al cerrar QGIS: el archivo queda completo antes de salir
        self._show_map_view()
        if self.scene_book is not None:
            self.scene_book.shutdown()
        if self.tables is not None:
            self.tables.shutdown()
            self.tables = None
        if len(self.maps) > 1:
            self._save_view()
            self._persist()
        with self._keeping_layouts():
            self._release_hidden()
        self._restore_native_new_layout_action()
        for designer in self._designers():
            try:
                window = designer.window()
                self._detach_layout_toolbar(window)
                if self.view_stack is not None and self.view_stack.indexOf(window) >= 0:
                    self.view_stack.removeWidget(window)
                window.setParent(self.iface.mainWindow(), qenum(Qt, "WindowType", "Window"))
                window.show()
            except Exception:
                pass
        for window in list(self._map_windows.values()):   # ventanas y vistas acopladas
            try:
                window.close()
            except RuntimeError:
                pass
        self._map_windows.clear()
        if self.view_stack is not None and self._main_central is not None:
            try:
                win = self.iface.mainWindow()
                size = win.centralWidget().size()
                stack = win.takeCentralWidget()
                self._main_central.setParent(win)
                _put_central(win, self._main_central, size)
                if stack is not None:
                    # Se queda escondido en la ventana y se va con ella. QGIS recuerda cómo estaba la ventana al abrir, con
                    # este contenedor en el centro: borrarlo antes hacía que en Windows terminara con un error al cerrar.
                    stack.setParent(win)
                    stack.hide()
                self.view_stack = None
                self._map_page = None
                self._side_column = None
            except Exception:
                pass
        self._detach_layout_toolbar()
        bar, self.layout_toolbar = getattr(self, "layout_toolbar", None), None
        if bar is not None and self._qt_object_alive(bar):
            retire(bar, self.iface.mainWindow())
        if self.scene_bar is not None:
            self._ribbons_home()
            self.iface.mainWindow().removeToolBar(self.scene_bar)
            self.scene_bar.deleteLater()
            self.scene_bar = None
        for signal in self._layer_model_signals:
            try:
                signal.disconnect(self._on_main_layer_tree_changed)
            except Exception:
                pass
        self._layer_model_signals = []
        for layout, slot in list(self._layout_name_slots.values()):
            try:
                layout.nameChanged.disconnect(slot)
            except Exception:
                pass
        self._layout_name_slots.clear()
        for layout, slots in list(self._layout_dirty_slots.values()):
            for signal, slot in slots:
                try:
                    signal.disconnect(slot)
                except Exception:
                    pass
        self._layout_dirty_slots.clear()
        for item, signal, slot in list(self._watched_item_slots.values()):
            try:
                signal.disconnect(slot)
            except Exception:
                pass
        self._watched_item_slots.clear()
        self._pending.clear()
        self._cancel_deferred_layout_binds()
        for action, menu in list(self._patched.values()):
            try:
                action.setMenu(None)
                menu.deleteLater()
            except Exception:
                pass
        self._patched = {}
        prj = QgsProject.instance()
        pairs = [(getattr(owner, name, None), slot) for owner, name, slot in (     # no todas existen en QGIS 3.28
            (prj, "layersAdded", self._on_layers_added),
            (prj, "writeProject", self._on_write),
            (prj, "cleared", self._on_cleared),
            (prj, "readProject", self._on_read_project),
            (prj, "projectSaved", self._after_save),
            (prj, "crsChanged", self._on_project_crs_changed),
            (prj, "aboutToBeCleared", self._close_all_tables),
            (self.canvas, "destinationCrsChanged", self._on_crs_changed),
            (self.canvas, "extentsChanged", self._sync_floating_from_main),
            (self.canvas, "extentsChanged", self._on_main_extent_changed),
            (self.iface, "projectRead", self._load_state),
            (self.iface, "newProjectCreated", self._on_project_new),
            (self.iface, "layoutDesignerOpened", self._on_designer_opened),
            (self.iface, "layoutDesignerWillBeClosed", self._on_designer_will_close))]
        for sig, slot in pairs:
            try:
                sig.disconnect(slot)
            except Exception:
                pass
        for a in self.menu_actions:
            try:
                self.iface.removePluginMenu(self.MENU, a)
            except Exception:
                pass
        for a in (self.act_copy, self.act_move, self.act_table_dock, self.act_table_tab):
            try:
                self.iface.removeCustomActionForLayerType(a)
            except Exception:
                pass
        for d in self._designers():
            try:
                d.layoutMenu().removeAction(self.act_assign)
            except Exception:
                pass
        self._clear_privacy()
        if self.placer is not None:
            self.placer.remove()
            self.placer = None
        if self.dock is not None:
            self.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
            self.dock = None
        for sig, slot in self._catalog_slots:
            try:
                sig.disconnect(slot)
            except Exception:
                pass
        self._catalog_slots = []
        if self.catalog is not None:
            try:
                self.iface.removeDockWidget(self.catalog)
                self.catalog.deleteLater()
            except RuntimeError:
                pass
            self.catalog = None

    # -------------------------------------------------------------- helpers
    def _root(self):
        return QgsProject.instance().layerTreeRoot()

    def _get(self, map_id):
        for m in self.maps:
            if m["id"] == map_id:
                return m
        return None

    def _warn(self, text):
        self.iface.messageBar().pushWarning("Owen", text)

    def _ok(self, text):
        self.iface.messageBar().pushSuccess("Owen", text)

    @staticmethod
    def _crs_str(crs):
        return crs.authid() or ("WKT:" + crs.toWkt())

    @staticmethod
    def _crs_from(s):
        return QgsCoordinateReferenceSystem(s)

    @staticmethod
    def _rect_to_list(r):
        return [r.xMinimum(), r.yMinimum(), r.xMaximum(), r.yMaximum()]

    def _new_map(self, name, crs_str, extent_list):
        return {"id": uuid.uuid4().hex[:8], "name": name, "crs": crs_str, "extent": extent_list,
                "open": True}

    # ------------------------------------------- vistas abiertas / catalogo
    @staticmethod
    def is_map_open(m):
        """Un mapa con la vista cerrada sigue en el proyecto (y en el Catalogo), sin pestaña."""
        return bool(m.get("open", True))

    def is_layout_open(self, layout):
        return any(value is layout for value in self._layouts_by_key.values())

    def is_view_open(self, key):
        if key.startswith("map:"):
            m = self._get(key[4:])
            return m is not None and self.is_map_open(m)
        if key.startswith("layout:"):
            return key[7:] in self._layouts_by_key
        if key.startswith("scene:"):
            return key[6:] in self.scene_pages
        return False

    @staticmethod
    def project_layouts():
        manager = QgsProject.instance().layoutManager()
        try:
            return list(manager.printLayouts())
        except Exception:
            return [l for l in manager.layouts() if isinstance(l, QgsPrintLayout)]

    def _layout_by_name(self, name):
        return QgsProject.instance().layoutManager().layoutByName(name)

    def _refresh_catalog(self):
        if self.catalog is not None and self._qt_object_alive(self.catalog):
            self.catalog.refresh()

    def _next_name(self):
        used = set(m["name"] for m in self.maps)
        n = 1
        while tr("Mapa %d") % n in used:
            n += 1
        return tr("Mapa %d") % n

    def _current_view(self):
        crs = self._crs_str(self.canvas.mapSettings().destinationCrs())
        return crs, self._rect_to_list(self.canvas.extent())

    def _save_view(self):
        m = self._get(self.active_id)
        if m:
            m["crs"], m["extent"] = self._current_view()
            try:
                m["rot"] = float(self.canvas.rotation())
            except Exception:
                pass

    def _persist(self):
        st = {"v": 7, "active": self.active_id, "maps": self.maps, "stored": self.stored,
              "view_order": self._view_order or self._current_view_order(),
              "link": self.link_mode, "side": self._side_ids(),
              "tables": self.tables.state() if self.tables is not None else []}
        QgsProject.instance().writeEntry(KEY, "state", json.dumps(st))

    def _pick_map(self, title, label, exclude=None, default=None):
        """Dialogo para elegir un mapa. Devuelve su id o None."""
        cands = [m for m in self.maps if m["id"] != exclude]
        if not cands:
            self._warn(tr("No hay otro mapa disponible. Crea uno con «+»."))
            return None
        items = ["%d. %s" % (i + 1, m["name"]) for i, m in enumerate(cands)]
        cur = 0
        for i, m in enumerate(cands):
            if m["id"] == default:
                cur = i
        text, ok = QInputDialog.getItem(self.iface.mainWindow(), title, label, items, cur, False)
        if not ok:
            return None
        return cands[items.index(text)]["id"]

    # ---------------------------------------------- arbol: activo vs. inactivo
    @staticmethod
    def _is_flat(node):
        return QgsLayerTree.isLayer(node) and bool(node.customProperty(FLAT, ""))

    def _active_nodes(self):
        """Nodos de la raiz que pertenecen al mapa activo (todo menos los planos)."""
        return [c for c in self._root().children() if not self._is_flat(c)]

    @staticmethod
    def _layer_nodes(node):
        if QgsLayerTree.isLayer(node):
            return [node]
        if QgsLayerTree.isGroup(node):
            return list(node.findLayers())
        return []

    @staticmethod
    def _node_props(n):
        """Propiedades personalizadas del nodo (ajustes de leyenda, conteo de entidades...)."""
        out = {}
        try:
            for k in n.customProperties():
                if k in (FLAT, PROP, SKIP):
                    continue
                v = n.customProperty(k)
                if isinstance(v, (str, int, float, bool)):
                    out[str(k)] = v
        except Exception:
            pass
        return out

    def _capture(self, nodes):
        """Estructura (JSON) de una lista de nodos: grupos, orden, visibilidad y ajustes del nodo."""
        out = []
        for n in nodes:
            if QgsLayerTree.isGroup(n):
                d = {
                    "t": "g", "name": n.name(), "on": bool(n.itemVisibilityChecked()),
                    "exp": bool(n.isExpanded()), "ch": self._capture(n.children()),
                }
                try:
                    if n.isMutuallyExclusive():
                        kids = list(n.children())
                        d["mx"] = next((i for i, k in enumerate(kids) if k.itemVisibilityChecked()), -1)
                except Exception:
                    pass
                props = self._node_props(n)
                if props:
                    d["props"] = props
                out.append(d)
            elif QgsLayerTree.isLayer(n) and n.layer() is not None:
                d = {"t": "l", "id": n.layerId(), "on": bool(n.itemVisibilityChecked()),
                     "exp": bool(n.isExpanded())}
                props = self._node_props(n)
                if props:
                    d["props"] = props
                out.append(d)
        return out

    def _struct_layer_ids(self, items):
        ids = []
        for it in items:
            if it.get("t") == "g":
                ids.extend(self._struct_layer_ids(it.get("ch", [])))
            else:
                ids.append(it.get("id"))
        return ids

    def _remap(self, items, idmap):
        out = []
        for it in items:
            if it.get("t") == "g":
                d = dict(it)
                d["ch"] = self._remap(it.get("ch", []), idmap)
                out.append(d)
            elif it.get("id") in idmap:
                d = dict(it)
                d["id"] = idmap[it["id"]].id()
                out.append(d)
        return out

    def _active_layers(self):
        out, seen = [], set()
        for n in self._active_nodes():
            for ln in self._layer_nodes(n):
                lyr = ln.layer()
                if lyr is not None and lyr.id() not in seen:
                    seen.add(lyr.id())
                    out.append(lyr)
        return out

    def _ask_edit_choice(self, names):
        """Pregunta que hacer con las capas en edicion que se van a ocultar: save | discard | cancel."""
        box = QMessageBox(self.iface.mainWindow())
        box.setWindowTitle(tr("Capas en edición"))
        box.setText(tr("Estas capas tienen cambios sin guardar:\n\n%s\n\nAl cambiar de mapa dejan de estar visibles.") % names)
        b_save = box.addButton(tr("Guardar cambios y continuar"), qenum(QMessageBox, "ButtonRole", "AcceptRole"))
        b_disc = box.addButton(tr("Descartar cambios y continuar"), qenum(QMessageBox, "ButtonRole", "DestructiveRole"))
        b_cancel = box.addButton(tr("Cancelar"), qenum(QMessageBox, "ButtonRole", "RejectRole"))
        box.setDefaultButton(b_cancel)
        (getattr(box, "exec", None) or box.exec_)()
        clicked = box.clickedButton()
        return "save" if clicked is b_save else "discard" if clicked is b_disc else "cancel"

    def _release_edits(self, layers):
        """Antes de ocultar capas: las que estan en edicion se guardan o se descartan (o se cancela).
        Sin cambios pendientes solo se termina la edicion. Devuelve False si hay que cancelar."""
        editable = [l for l in layers if isinstance(l, QgsVectorLayer) and l.isEditable()]
        if not editable:
            return True
        modified = [l for l in editable if l.isModified()]
        choice = "save"
        if modified:
            choice = self._ask_edit_choice(", ".join(l.name() for l in modified))
            if choice == "cancel":
                return False
        for lyr in editable:
            try:
                if lyr.isModified() and choice == "discard":
                    lyr.rollBack()
                elif not lyr.commitChanges():
                    self._warn(tr("No se pudieron guardar los cambios de «%s»: %s") % (lyr.name(), "; ".join(lyr.commitErrors())[:200]))
                    return False
            except Exception as e:
                self._log("No se pudo terminar la edicion de «%s»: %s" % (lyr.name(), e))
        return True

    # ------------------------------------------- aislamiento de capas por mapa
    def _layer(self, lid):
        """Capa por id: del registro del proyecto o, si es de un mapa inactivo, del almacen propio."""
        if not lid:
            return None
        lyr = QgsProject.instance().mapLayer(lid)
        return lyr if lyr is not None else self._hidden.get(lid)

    # ----------------------------- relaciones y temas de mapa de capas ocultas
    @staticmethod
    def _relation_xml(rel):
        from qgis.PyQt.QtXml import QDomDocument
        doc = QDomDocument()
        holder = doc.createElement("relations")
        doc.appendChild(holder)
        rel.writeXml(holder, doc)
        return doc.toString()

    def _park_layer_links(self, lyr):
        """Antes de sacar una capa del registro: guarda sus relaciones y sus registros en temas."""
        lid = lyr.id()
        prj = QgsProject.instance()
        try:
            for rid, rel in prj.relationManager().relations().items():
                if lid in (rel.referencingLayerId(), rel.referencedLayerId()) and rid not in self._parked_relations:
                    self._parked_relations[rid] = self._relation_xml(rel)
        except Exception as e:
            self._log("No se pudo conservar una relación: %s" % e)
        try:
            coll = prj.mapThemeCollection()
            for name in coll.mapThemes():
                for rec in coll.mapThemeState(name).layerRecords():
                    if rec.layer() is lyr:
                        self._parked_themes.setdefault(name, {})[lid] = rec
        except Exception as e:
            self._log("No se pudo conservar un tema de mapa: %s" % e)

    def _restore_layer_links(self):
        """Repone las relaciones y registros de temas cuyas capas vuelven a estar en el registro."""
        prj = QgsProject.instance()
        if self._parked_relations:
            from qgis.PyQt.QtXml import QDomDocument
            from qgis.core import QgsRelation
            for rid, xml in list(self._parked_relations.items()):
                doc = QDomDocument()
                doc.setContent(xml)
                node = doc.documentElement().firstChildElement("relation")
                a, b = node.attribute("referencingLayer"), node.attribute("referencedLayer")
                if prj.mapLayer(a) is None or prj.mapLayer(b) is None:
                    continue
                try:
                    rel = QgsRelation.createFromXml(node, QgsReadWriteContext())
                    if rel.isValid():
                        prj.relationManager().addRelation(rel)
                        del self._parked_relations[rid]
                except Exception as e:
                    self._log("No se pudo reponer la relación %s: %s" % (rid, e))
        if self._parked_themes:
            coll = prj.mapThemeCollection()
            for name, recs in list(self._parked_themes.items()):
                if not coll.hasMapTheme(name):
                    continue
                back = {lid: rec for lid, rec in recs.items() if prj.mapLayer(lid) is not None}
                if not back:
                    continue
                state = coll.mapThemeState(name)
                for lid, rec in back.items():
                    state.addLayerRecord(rec)
                    del recs[lid]
                coll.update(name, state)
                if not recs:
                    del self._parked_themes[name]

    def _forget_layer_links(self, ids):
        ids = set(ids)
        for rid, xml in list(self._parked_relations.items()):
            if any(('"%s"' % i) in xml for i in ids):
                del self._parked_relations[rid]
        for name, recs in list(self._parked_themes.items()):
            for i in ids:
                recs.pop(i, None)
            if not recs:
                del self._parked_themes[name]

    def _inject_layer_links(self, doc):
        """Al guardar: las relaciones y temas de los mapas inactivos se escriben en el proyecto, para
        que el formato portable (y QGIS sin el complemento) los conserve."""
        from qgis.PyQt.QtXml import QDomDocument
        root = doc.documentElement()
        if self._parked_relations:
            rels = root.firstChildElement("relations")
            if rels.isNull():
                rels = doc.createElement("relations")
                root.appendChild(rels)
            for xml in self._parked_relations.values():
                d = QDomDocument()
                d.setContent(xml)
                rels.appendChild(doc.importNode(d.documentElement().firstChildElement("relation"), True))
        if self._parked_themes:
            from qgis.core import QgsMapThemeCollection
            prj = QgsProject.instance()
            coll = prj.mapThemeCollection()
            temp = QgsMapThemeCollection(prj)
            for name in coll.mapThemes():
                state = coll.mapThemeState(name)
                for rec in self._parked_themes.get(name, {}).values():
                    state.addLayerRecord(rec)
                temp.insert(name, state)
            tdoc = QDomDocument()
            tdoc.appendChild(tdoc.createElement("qgis"))
            temp.writeXml(tdoc)
            new = tdoc.documentElement().firstChildElement("visibility-presets")
            if not new.isNull():
                old = root.firstChildElement("visibility-presets")
                imported = doc.importNode(new, True)
                if old.isNull():
                    root.appendChild(imported)
                else:
                    root.replaceChild(imported, old)

    def _park_relations_from_doc(self, doc):
        """Al abrir: QGIS lee las relaciones DESPUES de que se ocultan las capas de los mapas
        inactivos y descartaria las suyas; se estacionan desde el XML del proyecto."""
        rels = doc.documentElement().firstChildElement("relations")
        node = rels.firstChildElement("relation")
        from qgis.PyQt.QtXml import QDomDocument
        while not node.isNull():
            a, b = node.attribute("referencingLayer"), node.attribute("referencedLayer")
            if a in self._hidden or b in self._hidden:
                d = QDomDocument()
                holder = d.createElement("relations")
                d.appendChild(holder)
                holder.appendChild(d.importNode(node, True))
                self._parked_relations[node.attribute("id")] = d.toString()
            node = node.nextSiblingElement("relation")

    @contextmanager
    def _keeping_layouts(self):
        """Mientras entran y salen capas del registro, los layouts conservan mapas, atlas y tablas."""
        try:
            records = layout_links.capture()
        except Exception as e:
            self._log("No se pudieron leer los enlaces de los layouts: %s" % e)
            records = []
        try:
            yield
        finally:
            try:
                layout_links.restore(records, self._layer)
            except Exception as e:
                self._log("No se pudieron reponer los enlaces de los layouts: %s" % e)

    def _hide_layer(self, lyr):
        """La capa sale del registro del proyecto (nadie mas la ve) pero sigue viva en el almacen.
        QGIS quita sola sus nodos del arbol al sacarla del registro."""
        if lyr is None:
            return
        lid = lyr.id()
        if lid in self._hidden:
            return
        self._park_layer_links(lyr)
        taken = QgsProject.instance().takeMapLayer(lyr)
        if taken is not None:
            self._hidden[lid] = taken

    def _show_layer(self, lid):
        """Devuelve una capa oculta al registro (sin nodo en el arbol). Devuelve la capa o None."""
        lyr = self._hidden.pop(lid, None)
        if lyr is not None:
            QgsProject.instance().addMapLayer(lyr, False)
            self._restore_layer_links()
            return lyr
        return QgsProject.instance().mapLayer(lid)

    def _drop_layers(self, ids):
        """Elimina capas definitivamente, esten en el registro o en el almacen."""
        reg = []
        if self.tables is not None:
            self.tables.close_layers(ids)
        self._forget_layer_links(ids)
        for lid in ids:
            if lid in self._hidden:
                self._hidden.pop(lid, None)
            else:
                reg.append(lid)
        if reg:
            QgsProject.instance().removeMapLayers(reg)

    def _add_flat(self, lyr):
        """Capa de un mapa inactivo: sale del registro del proyecto (aislamiento)."""
        self._hide_layer(lyr)
        return None

    def _hidden_order(self):
        """Orden de escritura/lectura: las capas virtuales al final (leen a las demas)."""
        def virtual(lid):
            l = self._hidden[lid]
            return isinstance(l, QgsVectorLayer) and l.providerType() == "virtual"
        return sorted(self._hidden.keys(), key=lambda i: (1 if virtual(i) else 0))

    def _inject_hidden(self, doc):
        """Durante el guardado las capas ocultas se escriben dentro del proyecto."""
        try:
            if doc is None or not self._hidden:
                return
            el = doc.createElement("multimap_hidden_layers")
            ctx = QgsReadWriteContext()
            ctx.setPathResolver(QgsProject.instance().pathResolver())
            for lid in self._hidden_order():
                node = doc.createElement("maplayer")
                if self._hidden[lid].writeLayerXml(node, doc, ctx):
                    el.appendChild(node)
            doc.documentElement().appendChild(el)
            self._surgery_pending = True
        except Exception as e:
            self._log("No se pudieron guardar las capas de los otros mapas: %s" % e)

    def _after_save(self, *_):
        """QGIS acaba de guardar: las capas de los otros mapas pasan de nuestro elemento propio a capas
        y grupos normales, para que cualquier QGIS (sin el complemento) las lea sin perderlas.
        Se hace un instante despues, cuando el archivo ya esta completo en su sitio."""
        if not self._surgery_pending:
            return
        self._surgery_pending = False
        path = QgsProject.instance().fileName()
        groups = []
        for m in self.maps:
            if m["id"] == self.active_id:
                continue
            ids = [i for i in self._struct_layer_ids(self.stored.get(m["id"], [])) if i in self._hidden]
            if ids:
                groups.append(("%s (Multimap)" % m["name"], ids))
        temp = [l.name() for l in self._hidden.values()
                if isinstance(l, QgsVectorLayer) and l.providerType() == "memory" and l.featureCount() > 0]
        if temp:
            self._warn(tr("Capas temporales de otros mapas: sus datos NO se guardan con el proyecto (%s). "
                       "Expórtalas a un archivo.") % ", ".join(temp))
        self._to_convert = (path, groups)
        QTimer.singleShot(250, self.finish_save)

    def finish_save(self):
        """Termina el guardado pendiente. Se llama solo; quien necesite el archivo completo de inmediato puede adelantarlo."""
        pending, self._to_convert = self._to_convert, None
        if pending is not None:
            self._convert_portable(*pending)

    def _convert_portable(self, path, groups):
        try:
            if not path or not os.path.isfile(path) or not path.lower().endswith((".qgz", ".qgs")):
                self._log("El proyecto quedo en el formato propio (no es un archivo .qgz/.qgs): %s" % path)
                return
            if not make_portable(path, groups):
                self._log("El proyecto ya estaba en formato portable o no tenia capas ocultas: %s" % path)
        except Exception as e:
            self._log("El proyecto quedo en el formato propio (no se pudo hacer portable): %s" % e)

    def _on_read_project(self, doc):
        """Al abrir un proyecto: recupera las capas ocultas y las saca otra vez del registro."""
        with self._keeping_layouts():
            self._read_hidden(doc)

    def _read_hidden(self, doc):
        try:
            self._hidden.clear()
            self._group_of.clear()
            prj = QgsProject.instance()
            root = prj.layerTreeRoot()          # 1) formato portable: grupos marcados con las capas
            for g in [c for c in root.children() if QgsLayerTree.isGroup(c) and c.customProperty(GROUP_PROP, "")]:
                for ln in g.findLayers():
                    if ln.layer() is not None:
                        self._group_of[ln.layerId()] = g.name()
                        self._hide_layer(ln.layer())
                root.removeChildNode(g)
            el = doc.documentElement().firstChildElement("multimap_hidden_layers")   # 2) formato propio
            if el.isNull():
                return
            nodes = el.childNodes()
            ids = []
            for i in range(nodes.count()):
                node = nodes.at(i)
                lid = node.firstChildElement("id").text()
                if lid and prj.mapLayer(lid) is None and prj.readLayer(node):
                    ids.append(lid)
            for lid in ids:                     # uniones y capas virtuales entre capas ocultas
                lyr = prj.mapLayer(lid)
                if lyr is not None:
                    lyr.resolveReferences(prj)
            for lid in ids:
                self._hide_layer(prj.mapLayer(lid))
        except Exception as e:
            self._log("No se pudieron recuperar las capas de los otros mapas: %s" % e)
        finally:
            try:
                self._park_relations_from_doc(doc)
            except Exception as e:
                self._log("No se pudieron conservar las relaciones de otros mapas: %s" % e)

    def _absorb_project(self):
        """Con los mapas del proyecto ya leídos: cada capa queda en su mapa aunque el archivo se haya cambiado en un
        QGIS sin Owen, o aunque Owen se acabe de encender con el proyecto abierto. Ninguna capa se pierde de vista."""
        prj = QgsProject.instance()
        inactive = [i for mid, items in self.stored.items() if mid != self.active_id
                    for i in self._struct_layer_ids(items)]
        root = self._root()
        with self._keeping_layouts():
            for lid in inactive:
                lyr = prj.mapLayer(lid)
                if lyr is not None:
                    self._hide_layer(lyr)
            for g in [c for c in root.children() if QgsLayerTree.isGroup(c) and c.name() == RELEASED]:
                if not g.findLayers():
                    root.removeChildNode(g)
        placed = set(inactive)
        for lid in [i for i in self._hidden if i not in placed]:      # capas del archivo que nadie reclama
            group = self._group_of.get(lid, "")
            name = group[:-len(SUFFIX)] if group.endswith(SUFFIX) else group
            target = next((m for m in self.maps if m["name"] == name and m["id"] != self.active_id), None)
            if target is None:
                if not self.maps:
                    self._ensure_init(persist=False)
                crs, extent = self._current_view()
                target = self._new_map(name or self._next_name(), crs, extent)
                self.maps.append(target)
            self.stored.setdefault(target["id"], []).append({"t": "l", "id": lid, "on": True})

    def _recover_from_file(self):
        """Owen se encendió con el proyecto ya abierto: las capas de los otros mapas que QGIS no leyó se toman del archivo."""
        prj = QgsProject.instance()
        wanted = [i for mid, items in self.stored.items() if mid != self.active_id
                  for i in self._struct_layer_ids(items)]
        if all(i in self._hidden or prj.mapLayer(i) is not None for i in wanted):
            return
        path = prj.fileName()
        if path and os.path.isfile(path) and path.lower().endswith((".qgz", ".qgs")):
            try:
                self._on_read_project(read_document(path))
            except Exception as e:
                self._log("No se pudo releer el proyecto: %s" % e)

    def _migrate_flat_nodes(self):
        """Proyectos guardados con versiones anteriores: los nodos planos pasan al almacen."""
        root = self._root()
        for n in [c for c in root.children() if self._is_flat(c)]:
            lyr = n.layer()
            if lyr is not None:
                lyr.setCustomProperty(OURS, True)      # las versiones 0.8.x las marcaban privadas
                self._set_private(lyr, False)
                self._hide_layer(lyr)
            else:
                root.removeChildNode(n)
        for n in [c for c in root.children() if self._is_flat(c)]:
            root.removeChildNode(n)

    def _release_hidden(self):
        """Al descargar el complemento las capas ocultas vuelven al proyecto (no se pierde nada)."""
        if not self._hidden:
            return
        root = self._root()
        group = root.addGroup(RELEASED)
        group.setItemVisibilityChecked(False)
        for lid in list(self._hidden.keys()):
            lyr = self._show_layer(lid)
            if lyr is not None:
                node = group.addLayer(lyr)
                node.setItemVisibilityChecked(False)

    def _stash_active(self):
        """El mapa activo pasa a ser inactivo: guarda su estructura y saca sus capas del registro."""
        root = self._root()
        nodes = self._active_nodes()
        self.stored[self.active_id] = self._capture(nodes)
        m = self._get(self.active_id)
        if m is not None:
            m["order"] = self._capture_layer_order()
        layers, seen = [], set()
        for n in nodes:
            for ln in self._layer_nodes(n):
                lyr = ln.layer()
                if lyr is not None and lyr.id() not in seen:
                    seen.add(lyr.id())
                    layers.append(lyr)
        cur = self.iface.activeLayer()
        if cur is not None and self.active_id:
            self._layer_by_map[self.active_id] = cur.id()
        for lyr in layers:                    # QGIS quita sus nodos del arbol al sacarlas
            self._hide_layer(lyr)
        for n in list(self._active_nodes()):  # grupos que quedaron vacios
            root.removeChildNode(n)

    def _capture_layer_order(self):
        """Orden de renderizado personalizado (panel Orden de capas) del mapa activo."""
        root = self._root()
        try:
            if not root.hasCustomLayerOrder():
                return None
            active = set(l.id() for l in self._active_layers())
            return {"on": True, "ids": [l.id() for l in root.customLayerOrder()
                                        if l is not None and l.id() in active]}
        except Exception:
            return None

    def _apply_layer_order(self, order):
        root = self._root()
        try:
            if order and order.get("ids"):
                layers = [QgsProject.instance().mapLayer(i) for i in order["ids"]]
                root.setCustomLayerOrder([l for l in layers if l is not None])
                root.setHasCustomLayerOrder(bool(order.get("on")))
            else:
                root.setHasCustomLayerOrder(False)
        except Exception as e:
            self._log("No se pudo aplicar el orden de capas del mapa: %s" % e)

    def _build(self, items, parent):
        """Reconstruye nodos reales a partir de la estructura. Devuelve los ids creados."""
        built = set()
        for it in items:
            if it.get("t") == "g":
                g = parent.addGroup(it.get("name", ""))
                g.setItemVisibilityChecked(bool(it.get("on", True)))
                g.setExpanded(bool(it.get("exp", True)))
                for k, v in (it.get("props") or {}).items():
                    g.setCustomProperty(k, v)
                built |= self._build(it.get("ch", []), g)
                if "mx" in it:
                    try:
                        g.setIsMutuallyExclusive(True, int(it["mx"]))
                    except Exception:
                        pass
            else:
                lid = it.get("id", "")
                lyr = self._show_layer(lid) if lid in self._hidden else QgsProject.instance().mapLayer(lid)
                if lyr is None:
                    continue
                self._set_private(lyr, False)     # antes de insertar, para que el panel la muestre
                n = parent.addLayer(lyr)
                n.setItemVisibilityChecked(bool(it.get("on", True)))
                for k, v in (it.get("props") or {}).items():
                    n.setCustomProperty(k, v)
                if "exp" in it:
                    n.setExpanded(bool(it["exp"]))
                built.add(lyr.id())
        return built

    def _restore(self, map_id):
        """Un mapa inactivo pasa a ser el activo: sus capas vuelven al registro y se crean sus nodos."""
        items = self.stored.pop(map_id, [])
        root = self._root()
        flats = [c for c in root.children() if self._is_flat(c)]
        built = self._build(items, root)
        m = self._get(map_id)
        self._apply_layer_order(m.pop("order", None) if m is not None else None)
        for f in flats:                       # restos de versiones anteriores
            if f.layerId() in built:
                root.removeChildNode(f)
        lid = self._layer_by_map.get(map_id)
        lyr = QgsProject.instance().mapLayer(lid) if lid else None
        if lyr is not None:                   # cada mapa recuerda su capa activa
            try:
                self.iface.setActiveLayer(lyr)
            except Exception:
                pass

    # ----------------------------------------------------------- privacidad
    @staticmethod
    def _set_private(lyr, private):
        """Marca o desmarca la capa como privada. Se opera con enteros y se reconstruye el
        tipo de banderas: en QGIS 4 'flags & ~Private' devuelve un int que setFlags rechaza."""
        if not private and not lyr.customProperty(OURS):
            return                 # privada por decisión de la persona (o de Owen): no se toca
        if private:
            lyr.setCustomProperty(OURS, True)
        else:
            lyr.removeCustomProperty(OURS)
        try:
            cur = lyr.flags()
            cur_i, bit = int(cur), int(PRIVATE)
            if bool(cur_i & bit) == private:
                return
            new_i = (cur_i | bit) if private else (cur_i & ~bit)
            try:
                lyr.setFlags(type(cur)(new_i))
            except Exception:
                lyr.setFlags(new_i)
        except Exception as e:
            QgsMessageLog.logMessage(
                "No se pudo cambiar la marca privada de la capa: %s" % e, "Owen"
            )

    def _apply_privacy(self):
        """Capas de mapas inactivos -> privadas y sin marcar; capas del activo -> normales."""
        cur = self.iface.activeLayer()
        hide_current = False
        for n in self._root().findLayers():
            lyr = n.layer()
            if lyr is None:
                continue
            flat = bool(n.customProperty(FLAT, ""))
            self._set_private(lyr, flat)
            if flat:
                if n.itemVisibilityChecked():
                    n.setItemVisibilityChecked(False)
                if cur is not None and cur.id() == lyr.id():
                    hide_current = True
        if hide_current:
            try:
                self.iface.setActiveLayer(None)
            except Exception:
                pass
        self._refresh_panel()

    def _refresh_panel(self):
        """QGIS solo reevalua la fila del primer nodo de una capa cuando cambia su marca
        'privada'; esto fuerza a reevaluar todas las filas del panel de Capas."""
        try:
            view = self.iface.layerTreeView()
            view.setShowPrivateLayers(view.showPrivateLayers())
        except Exception:
            pass

    def _clear_privacy(self):
        for n in self._root().findLayers():
            lyr = n.layer()
            if lyr is not None:
                self._set_private(lyr, False)
        self._refresh_panel()

    # ----------------------------------------------------------------- tabs
    def _tab_key(self, idx, bar=None):
        bar = bar or self.tabbar
        return str(bar.tabData(idx) or "")

    def _connect_tabbar(self, bar):
        bar.setContextMenuPolicy(qenum(Qt, "ContextMenuPolicy", "CustomContextMenu"))
        bar.customContextMenuRequested.connect(lambda pos, b=bar: self._on_tab_context(pos, b))
        bar.currentChanged.connect(lambda idx, b=bar: self._on_tab_changed(idx, b))
        bar.closeClicked.connect(lambda idx, b=bar: self._on_tab_close(idx, b))
        bar.detachRequested.connect(lambda idx, point, b=bar: self._on_tab_detach(idx, point, b))
        bar.tabBarDoubleClicked.connect(lambda idx, b=bar: self._on_tab_rename(idx, b))
        bar.tabMoved.connect(lambda *_args, b=bar: self._on_tab_moved(b))

    @staticmethod
    def _qt_object_alive(widget):
        if widget is None:
            return False
        try:
            widget.objectName()
            return True
        except RuntimeError:
            return False

    @staticmethod
    def _text_button(text, tip, h, colors, icon=None):
        b = QToolButton()
        b.setText(text)
        if icon:
            try:
                from qgis.core import QgsApplication
                b.setIcon(QgsApplication.getThemeIcon(icon))
                b.setIconSize(QSize(h - 8, h - 8))
                b.setToolButtonStyle(qenum(Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon"))
            except Exception:
                pass
        b.setToolTip(tip)
        b.setAutoRaise(True)
        b.setFixedHeight(h)
        b.setStyleSheet(add_button_stylesheet(colors).replace("font-size: 11pt;", "padding: 0px 8px;"))
        return b

    @staticmethod
    def _icon_button(kind, tip, h, colors):
        """Boton solo con icono (el nombre aparece al dejar el cursor encima)."""
        b = QToolButton()
        b.setProperty("mm_icon", kind)
        b.setIcon(strip_icon(kind, colors["text"]))
        b.setIconSize(QSize(16, 16))      # tamaño de la cuadricula del dibujo: lineas nitidas
        b.setToolButtonStyle(qenum(Qt, "ToolButtonStyle", "ToolButtonIconOnly"))
        b.setToolTip(tip)
        b.setAutoRaise(True)
        b.setFixedHeight(h)
        b.setStyleSheet(icon_button_stylesheet(colors))
        return b

    def _restyle_icon_buttons(self, colors):
        for name in ("btn_side", "btn_link", "btn_scene", "layout_scene"):
            b = getattr(self, name, None)
            if b is not None and self._qt_object_alive(b):
                b.setIcon(strip_icon(b.property("mm_icon"), colors["text"]))
                b.setStyleSheet(icon_button_stylesheet(colors))

    @staticmethod
    def catalog_icon(color):
        return strip_icon("catalog", color)

    def show_catalog(self, show=True):
        if self.catalog is not None:
            self.catalog.setVisible(bool(show))
            if show:
                self.catalog.raise_()

    def _fill_side_menu(self, menu):
        menu.clear()
        others = [m for m in self.maps if m["id"] != self.active_id]
        if not others:
            a = menu.addAction(tr("Crea otro mapa con «+» para verlo al lado"))
            a.setEnabled(False)
        side = self._side_ids()
        for m in others:
            a = menu.addAction(m["name"])
            a.setCheckable(True)
            a.setChecked(m["id"] in side)
            a.triggered.connect(lambda checked, mid=m["id"]:
                                self.open_side_map(mid) if checked else self._close_floating_map(mid))
        if side:
            menu.addSeparator()
            menu.addAction(tr("Cerrar todas las vistas al lado")).triggered.connect(
                lambda *_: [self._close_floating_map(mid) for mid in self._side_ids()])

    def _new_menu(self, button):
        """«+» pregunta qué se abre: un mapa, una escena 3D o un Layout, como «Nuevo mapa» en ArcGIS Pro."""
        menu = QMenu(button)
        menu.addAction(self._tab_icon, tr("Nuevo mapa")).triggered.connect(lambda *_: self.add_map())
        menu.addAction(scene_icon(), tr("Nueva escena 3D")).triggered.connect(lambda *_: self.new_scene())
        menu.addAction(self._layout_icon, tr("Nuevo Layout")).triggered.connect(lambda *_: self.new_layout())
        button.setMenu(menu)
        button.setPopupMode(qenum(QToolButton, "ToolButtonPopupMode", "InstantPopup"))

    def _scene_button(self, h, colors):
        b = self._icon_button("scene", tr("Escena 3D: abre la que ya tienes o crea una"), h, colors)
        b.setText(tr("Escena"))
        b.setToolButtonStyle(qenum(Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon"))
        b.setMinimumWidth(0)
        b.setMaximumWidth(16777215)
        b.clicked.connect(lambda *_: self.open_scene())
        return b

    def new_scene(self):
        if self.scene_book is not None:
            self.scene_book.create()
        else:
            self._warn(tr("Esta versión de QGIS no trae vista 3D. Pídele a Owen «muéstrame este mapa en 3D» y la abre en tu navegador."))

    def open_scene(self):
        """La última escena del proyecto; si no hay ninguna, una nueva."""
        items = self.scene_book.items() if self.scene_book is not None else []
        if items and not (self.active_view_key or "").startswith("scene:"):
            self.scene_book.show(items[-1][0])
        elif not items:
            self.new_scene()

    def _ensure_layout_toolbar(self):
        """La barra del Layout vive dentro del diseñador: si QGIS la destruyo junto con una
        ventana de diseñador, se vuelve a crear."""
        if all(self._qt_object_alive(getattr(self, n, None))
               for n in ("layout_toolbar", "layout_tabbar", "_layout_row", "layout_add_map")):
            return
        self._layout_strip_window = None
        self._build_layout_toolbar()

    def _build_layout_toolbar(self):
        """Barra de pestañas de la vista de Layout: una fila debajo de las herramientas del
        diseñador. A la izquierda va un hueco con las herramientas de plantillas, cuyo ancho se
        ajusta para que las pestañas queden en el MISMO lugar que en la vista de mapas."""
        colors = self.tabbar.colors
        self.layout_tabbar = ProTabBar()
        h = self.layout_tabbar.row_height()
        # Sin padre y oculta: no puede aparecer suelta sobre la ventana principal.
        self.layout_toolbar = QToolBar("Owen")
        self.layout_toolbar.setObjectName("MultiMapLayoutViewToolbar")
        self.layout_toolbar.setMovable(False)
        self.layout_toolbar.setFloatable(False)
        self.layout_toolbar.hide()
        self.layout_add_map = QToolButton()
        self.layout_add_map.setText("+")
        self.layout_add_map.setToolTip(tr("Nuevo mapa, escena 3D o Layout"))
        self.layout_add_map.setAutoRaise(True)
        self.layout_add_map.setFixedSize(h + 6, h)

        host = QWidget()
        host.setObjectName("mmStrip")
        host.setAttribute(qenum(Qt, "WidgetAttribute", "WA_StyledBackground"), True)
        vbox = QVBoxLayout(host)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)
        self._layout_vgap = QWidget()
        self._layout_vgap.setFixedHeight(0)
        vbox.addWidget(self._layout_vgap)
        line = QWidget()
        hl = QHBoxLayout(line)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)

        # Hueco izquierdo = herramientas de plantillas (completas si caben, si no un menu).
        self._layout_filler = QWidget()
        fl = QHBoxLayout(self._layout_filler)
        fl.setContentsMargins(4, 0, 4, 0)
        fl.setSpacing(2)
        self._tpl_full = QWidget()
        tf = QHBoxLayout(self._tpl_full)
        tf.setContentsMargins(0, 0, 0, 0)
        tf.setSpacing(2)
        lbl = QLabel("Plantillas:")
        lbl.setContentsMargins(2, 0, 4, 0)
        tf.addWidget(lbl)
        self._tpl_label = lbl
        b_save = self._text_button(tr("Guardar"), tr("Guardar este Layout como plantilla (disponible en todos los proyectos)"),
                                   h, colors, "/mActionFileSave.svg")
        b_save.clicked.connect(lambda *_: self._current_layout() and self.template_save(self._current_layout()))
        b_new = self._text_button(tr("Nueva"), tr("Crear un Layout nuevo desde una plantilla"), h, colors,
                                  "/mActionNewLayout.svg")
        m_new = QMenu(b_new)
        m_new.aboutToShow.connect(lambda m=m_new: self._fill_template_list(m, "new"))
        b_new.setMenu(m_new)
        b_new.setPopupMode(qenum(QToolButton, "ToolButtonPopupMode", "InstantPopup"))
        b_rep = self._text_button(tr("Aplicar"), tr("Reemplazar el contenido de este Layout con una plantilla"),
                                  h, colors, "/mActionFileOpen.svg")
        m_rep = QMenu(b_rep)
        m_rep.aboutToShow.connect(lambda m=m_rep: self._fill_template_list(m, "apply"))
        b_rep.setMenu(m_rep)
        b_rep.setPopupMode(qenum(QToolButton, "ToolButtonPopupMode", "InstantPopup"))
        for b in (b_save, b_new, b_rep):
            tf.addWidget(b)
        self._tpl_buttons = [b_save, b_new, b_rep]
        self.layout_templates = self._text_button(tr("Plantillas \u25be"), tr("Plantillas de Layout"), h, colors)
        tmenu = QMenu(self.layout_templates)
        tmenu.aboutToShow.connect(lambda m=tmenu: self._fill_template_menu(m, current=True))
        self.layout_templates.setMenu(tmenu)
        self.layout_templates.setPopupMode(qenum(QToolButton, "ToolButtonPopupMode", "InstantPopup"))
        fl.addWidget(self._tpl_full)
        fl.addWidget(self.layout_templates)
        fl.addStretch(1)
        self.layout_templates.hide()
        hl.addWidget(self._layout_filler)

        row = QWidget()
        hrow = QHBoxLayout(row)
        hrow.setContentsMargins(0, 0, 0, 0)
        hrow.setSpacing(0)
        hrow.addWidget(self.layout_tabbar)
        hrow.addWidget(self.layout_add_map)
        hrow.addStretch(1)
        self.layout_scene = self._scene_button(h, colors)
        hrow.addWidget(self.layout_scene)
        hl.addWidget(row, 1)
        vbox.addWidget(line)
        self._layout_row = row
        self.layout_toolbar.addWidget(host)
        self._layout_host = host

        self._connect_tabbar(self.layout_tabbar)
        self._new_menu(self.layout_add_map)
        self.layout_tabbar.apply_colors(colors)
        self.layout_toolbar.setStyleSheet(
            "QToolBar#MultiMapLayoutViewToolbar { border: none; padding: 0px; spacing: 0px; margin: 0px; }"
            + strip_stylesheet(colors))
        self.layout_add_map.setStyleSheet(add_button_stylesheet(colors))
        self._set_filler_width(self._tpl_full.sizeHint().width() + 8)

    def _set_filler_width(self, width):
        """Ancho del hueco izquierdo; muestra las plantillas completas si caben, si no un menu."""
        full = self._tpl_full.sizeHint().width() + 8
        compact = self.layout_templates.sizeHint().width() + 8
        width = max(int(width), compact)
        self._tpl_full.setVisible(width >= full)
        self.layout_templates.setVisible(width < full)
        self._layout_filler.setFixedWidth(width)

    def _fill_template_list(self, menu, mode):
        menu.clear()
        layout = self._current_layout()
        found = templates.list_templates()
        for name, path in found:
            if mode == "new":
                menu.addAction(name).triggered.connect(lambda _c=False, p=path: self.template_new(p))
            elif layout is not None:
                menu.addAction(name).triggered.connect(lambda _c=False, p=path: self.template_apply(layout, p))
        if not found:
            a = menu.addAction(tr("(todavía no hay plantillas guardadas)"))
            a.setEnabled(False)
        menu.addSeparator()
        if mode == "new":
            menu.addAction(tr("Otro archivo…")).triggered.connect(lambda *_: self.template_new(None))
        elif layout is not None:
            menu.addAction(tr("Otro archivo…")).triggered.connect(lambda *_: self.template_apply(layout, None))
        menu.addAction(tr("Abrir carpeta de plantillas")).triggered.connect(lambda *_: templates.open_folder())

    def _capture_map_strip_pos(self):
        """Posicion (en la ventana principal) de las pestañas en la vista de mapas."""
        try:
            if (self.view_stack is not None and self.view_stack.currentWidget() is self._map_page
                    and self.strip.isVisible()):
                pt = self.tabbar.mapTo(self.iface.mainWindow(), QPoint(0, 0))
                self._map_strip_pos = (pt.x(), pt.y())
        except RuntimeError:
            pass

    def _align_layout_bar(self, tries=4):
        """Iguala la posicion de las pestañas del Layout con la de la vista de mapas: el hueco
        izquierdo (plantillas) absorbe la diferencia horizontal y un separador la vertical."""
        try:
            if self._layout_strip_window is None or not self._layout_row.isVisible():
                return
            win = self.iface.mainWindow()
            if self._map_strip_pos is None:
                return
            cur = self.layout_tabbar.mapTo(win, QPoint(0, 0))
            dx = self._map_strip_pos[0] - cur.x()
            dy = self._map_strip_pos[1] - cur.y()
            if dx:
                self._set_filler_width(self._layout_filler.width() + dx)
            if dy:
                self._layout_vgap.setFixedHeight(max(0, self._layout_vgap.height() + dy))
            if (dx or dy) and tries > 1:
                QTimer.singleShot(40, lambda: self._align_layout_bar(tries - 1))
        except RuntimeError:
            pass

    def _attach_layout_strip(self, window):
        """Pone la barra de pestañas del Layout en 'window' (debajo de sus herramientas)."""
        self._ensure_layout_toolbar()
        if self._layout_strip_window is not window:
            self._detach_layout_toolbar()
            top = qenum(Qt, "ToolBarArea", "TopToolBarArea")
            window.addToolBarBreak(top)
            window.addToolBar(top, self.layout_toolbar)
            self._layout_strip_window = window
        self.layout_toolbar.show()
        self._layout_host.show()
        QTimer.singleShot(0, self._align_layout_bar)

    def _detach_layout_toolbar(self, window=None):
        """Quita la barra del diseñador y la deja oculta (nunca suelta sobre la ventana principal)."""
        if window is not None and window is not self._layout_strip_window:
            return
        tb = getattr(self, "layout_toolbar", None)
        old = self._layout_strip_window
        if tb is not None and self._qt_object_alive(tb):
            try:
                if old is not None and self._qt_object_alive(old):
                    old.removeToolBar(tb)
                tb.hide()
                tb.setParent(None)
            except RuntimeError:
                pass
        self._layout_strip_window = None

    def _tab_id(self, idx, bar=None):
        key = self._tab_key(idx, bar)
        return key[4:] if key.startswith("map:") else None

    def _current_view_order(self, bar=None):
        bar = bar or self.tabbar
        return [self._tab_key(i, bar) for i in range(bar.count()) if self._tab_key(i, bar)]

    def _index_of_tab(self, map_id, bar=None):
        bar = bar or self.tabbar
        for i in range(bar.count()):
            if self._tab_key(i, bar) == "map:" + str(map_id):
                return i
        return -1

    def _fill_tabbar(self, bar):
        if bar is getattr(self, "layout_tabbar", None) and not self._qt_object_alive(bar):
            self._ensure_layout_toolbar()
            bar = self.layout_tabbar
        if not self._qt_object_alive(bar):
            return
        bar.blockSignals(True)
        while bar.count():
            bar.removeTab(0)
        available = {"map:" + m["id"]: ("map", m) for m in self.maps if self.is_map_open(m)}
        for name, layout in self._layouts_by_key.items():
            if self._qt_object_alive(layout):     # QGIS puede borrar el Layout antes de avisar
                available["layout:" + name] = ("layout", layout)
        for lid in (self.tables.tab_ids() if self.tables is not None else []):
            available["table:" + lid] = ("table", self.tables.panes[lid])
        for sid in self.scene_pages:
            available["scene:" + sid] = ("scene", sid)
        ordered = [key for key in self._view_order if key in available]
        ordered.extend(key for key in available if key not in ordered)
        for key in ordered:
            kind, item = available[key]
            if kind == "map":
                bar.add_map_tab(self._tab_icon, item["name"], item["id"])
            elif kind == "table":
                bar.add_view_tab(table_icon(), item.title(), key, tr("Cerrar tabla"))
            elif kind == "scene":
                bar.add_view_tab(scene_icon(), self.scene_book.name(item), key, tr("Cerrar vista (la escena sigue en el Catálogo)"))
            else:
                bar.add_layout_tab(self._layout_icon, item.name(), item.name())
        selected = self.active_view_key or ("map:" + str(self.active_id) if self.active_id else "")
        i = next((n for n in range(bar.count()) if self._tab_key(n, bar) == selected), -1)
        if i >= 0:
            bar.setCurrentIndex(i)
        bar.blockSignals(False)
        bar.refresh_close_buttons()

    def _refresh_tabs(self):
        self._ensure_layout_toolbar()
        available = {"map:" + m["id"] for m in self.maps if self.is_map_open(m)}
        available.update("layout:" + name for name in self._layouts_by_key)
        if self.tables is not None:
            available.update("table:" + lid for lid in self.tables.tab_ids())
        available.update("scene:" + sid for sid in self.scene_pages)
        # Layouts y tablas que aun no se han reabierto conservan su lugar en el orden.
        ordered = [key for key in self._view_order
                   if key in available or key.startswith(("layout:", "table:", "scene:"))]
        ordered.extend(key for key in available if key not in ordered)
        self._view_order = list(dict.fromkeys(ordered))
        self._fill_tabbar(self.tabbar)
        self._fill_tabbar(self.layout_tabbar)
        self._refresh_catalog()
        self._view_changed()

    def _view_changed(self):
        if callable(self.on_view_changed):
            self.on_view_changed()

    def _sync_tab(self):
        self._fill_tabbar(self.tabbar)
        self._fill_tabbar(self.layout_tabbar)
        self._refresh_catalog()

    def _show_designer_view(self, designer):
        window = designer.window()
        self._return_strip()
        try:
            self._capture_map_strip_pos()
            if self.view_stack.indexOf(window) < 0:
                window.setParent(self.view_stack)
                self.view_stack.addWidget(window)
            self._attach_layout_strip(window)
            self._restore_main_chrome()       # al venir de una escena seguía la barra de menús y bajaba todo el Layout
            self._hide_main_chrome()
            self.view_stack.setCurrentWidget(window)
            window.show()
            self._active_designer = designer
        except RuntimeError:
            pass
        self._view_changed()

    def _show_map_view(self, map_id=None):
        self._return_strip()
        if self.view_stack is not None and self._map_page is not None:
            self.view_stack.setCurrentWidget(self._map_page)
        self._restore_main_chrome()
        self._active_designer = None
        self.iface.mainWindow().show()
        QTimer.singleShot(0, self._capture_map_strip_pos)
        if map_id and map_id != self.active_id and self._get(map_id) is not None:
            self.activate(map_id)
        self._view_changed()

    def _hide_main_chrome(self, menu=False):
        """`menu`: se queda la barra de menús (la escena no trae la suya; el diseñador de Layout sí)."""
        if self._main_chrome_visibility is not None:
            return
        win = self.iface.mainWindow()
        widgets = [win.statusBar()] if menu else [win.menuBar(), win.statusBar()]
        widgets.extend(child for child in win.children()
                       if isinstance(child, (QToolBar, QDockWidget)))
        unique = []
        for widget in widgets:
            if widget in (self.catalog, self.scene_bar) or widget.property("owen_chat"):
                continue               # los paneles de la barra lateral los lleva Owen (plugin.py)
            if widget not in unique:
                unique.append(widget)
        self._main_chrome_visibility = [(widget, widget.isVisible()) for widget in unique]
        if not menu:
            self._hold_side_tabs(True)
        for widget, _visible in self._main_chrome_visibility:
            widget.hide()

    def _restore_main_chrome(self):
        if self._main_chrome_visibility is None:
            return
        for widget, visible in self._main_chrome_visibility:
            try:
                widget.setVisible(visible)
            except RuntimeError:
                pass
        self._main_chrome_visibility = None
        self._hold_side_tabs(False)

    def _hold_side_tabs(self, hold):
        """Con un Layout a la vista la barra lateral empieza hasta arriba: sus pestañas (Owen, Catálogo) se quedan donde estaban."""
        bar = self.iface.mainWindow().findChild(QToolBar, "OwenSideTab")
        if bar is None or not hasattr(bar, "drop"):
            return
        if hold and bar.y() > 0:
            self._side_y = bar.y()
        bar.drop(self._side_y if hold else 0)

    def _replace_native_new_layout_action(self):
        """Conserva el botón/menu normal de QGIS, pero crea Layout con nombre automático."""
        try:
            getter = getattr(self.iface, "actionCreatePrintLayout", None)
            if getter is None:
                getter = getattr(self.iface, "actionNewPrintLayout", None)
            original = getter() if callable(getter) else getter
        except Exception:
            original = None
        if original is None:
            return
        self._native_new_layout_action = original
        self._native_new_layout_enabled = original.isEnabled()
        proxy = QAction(original.icon(), original.text(), self.iface.mainWindow())
        proxy.setToolTip(original.toolTip())
        proxy.setStatusTip(original.statusTip())
        proxy.setShortcut(original.shortcut())
        proxy.setShortcutContext(original.shortcutContext())
        proxy.triggered.connect(self.new_layout)
        self._new_layout_proxy = proxy
        containers = [self.iface.mainWindow().menuBar()]
        containers.extend(self.iface.mainWindow().findChildren(QMenu))
        containers.extend(self.iface.mainWindow().findChildren(QToolBar))
        for container in containers:
            actions = list(container.actions())
            if original not in actions:
                continue
            idx = actions.index(original)
            before = actions[idx + 1] if idx + 1 < len(actions) else None
            container.removeAction(original)
            if before is not None:
                container.insertAction(before, proxy)
            else:
                container.addAction(proxy)
            self._new_layout_action_hosts.append((container, before))
        if not self._new_layout_action_hosts:
            proxy.deleteLater()
            self._new_layout_proxy = None
            self._native_new_layout_action = None
            self._native_new_layout_enabled = None
            return
        original.setEnabled(False)

    def _restore_native_new_layout_action(self):
        original = self._native_new_layout_action
        proxy = self._new_layout_proxy
        if original is None or proxy is None:
            return
        for container, before in self._new_layout_action_hosts:
            try:
                container.removeAction(proxy)
                if before is not None and before in container.actions():
                    container.insertAction(before, original)
                else:
                    container.addAction(original)
            except RuntimeError:
                pass
        original.setEnabled(bool(self._native_new_layout_enabled))
        proxy.deleteLater()
        self._new_layout_action_hosts = []
        self._new_layout_proxy = None
        self._native_new_layout_action = None

    def _on_tab_changed(self, idx, bar=None):
        bar = bar or self.tabbar
        if idx < 0 or self._busy:
            return
        key = self._tab_key(idx, bar)
        self.active_view_key = key
        self._sync_tab()
        if key.startswith("layout:"):
            layout = self._layouts_by_key.get(key[7:])
            designer = self._designer_by_layout.get(id(layout)) if layout is not None else None
            if designer is not None:
                self._show_designer_view(designer)
            return
        if key.startswith("table:"):
            self._show_table_view(key[6:])
            return
        if key.startswith("scene:"):
            self._show_scene_view(key[6:])
            return
        mid = self._tab_id(idx, bar)
        self._show_map_view(mid)

    def _on_tab_detach(self, idx, global_pos, bar=None):
        """Al soltar una pestaña fuera de la barra, abre su vista en esa pantalla."""
        screens = QApplication.screens()
        if not screens:
            return
        screen = QApplication.screenAt(global_pos)
        if screen is None:
            screen = QApplication.primaryScreen() or screens[0]
        screen_index = screens.index(screen)
        key = self._tab_key(idx, bar)
        if key.startswith("layout:"):
            layout = self._layouts_by_key.get(key[7:])
            if layout is not None:
                self._move_layout_to_screen(layout, screen_index)
        elif key.startswith("map:"):
            self._open_floating_map(self._tab_id(idx, bar), screen_index)
        elif key.startswith("table:") and self.tables is not None:
            self.tables.set_mode(key[6:], TABLE_DOCK)
        elif key.startswith("scene:"):
            self.scene_to_window(key[6:], screen_index)

    def _on_tab_moved(self, bar=None):
        order = self._current_view_order(bar)
        map_order = [key[4:] for key in order if key.startswith("map:")]
        self.maps.sort(key=lambda m: map_order.index(m["id"]) if m["id"] in map_order else len(map_order))
        hidden_layouts = [key for key in self._view_order
                          if key.startswith(("layout:", "table:", "scene:")) and key not in order]
        self._view_order = order + hidden_layouts
        self._refresh_tabs()
        self._persist()

    def _on_tab_rename(self, idx, bar=None):
        """Doble clic: editor de texto sobre la pestana (Enter acepta, Esc cancela)."""
        key = self._tab_key(idx, bar) if idx >= 0 else ""
        if key.startswith("scene:"):
            self.catalog_rename(key)
            return
        layout = self._layouts_by_key.get(key[7:]) if key.startswith("layout:") else None
        m = self._get(self._tab_id(idx, bar)) if key.startswith("map:") else None
        if m is None and layout is None:
            return
        target_bar = bar or self.tabbar
        rect = target_bar.tabRect(idx)
        edit = TabNameEdit(target_bar)
        old_name = layout.name() if layout is not None else m["name"]
        edit.setText(old_name)
        edit.setGeometry(rect.adjusted(24, 1, -24, -1))
        state = {"done": False}

        def finish(commit):
            if state["done"]:
                return
            state["done"] = True
            new = edit.text().strip()
            edit.hide()
            edit.deleteLater()
            if commit and new and new != old_name:
                if layout is not None:
                    mgr = QgsProject.instance().layoutManager()
                    other = mgr.layoutByName(new)
                    if other is not None and other is not layout:
                        self._warn(tr("Ya existe un Layout con ese nombre."))
                        return
                    layout.setName(new)
                    return  # nameChanged actualiza pestaña y estado
                m["name"] = new
                floating = self._map_windows.get(m["id"])
                if floating is not None:
                    floating.setWindowTitle(tr("Owen — %s") % new)
                self._refresh_tabs()
                self._persist()
        
        edit.editingFinished.connect(lambda: finish(True))
        edit.cancelled.connect(lambda: finish(False))
        edit.show()
        edit.setFocus()
        edit.selectAll()

    def _restyle(self):
        """Iguala los colores de la barra al fondo real de QGIS (color mas frecuente de la
        fila de pixeles justo encima de la barra, para esquivar los iconos de las barras)."""
        try:
            if self.placer is None:
                return
            win = self.iface.mainWindow()
            origin = self.strip.mapTo(win, QPoint(0, 0))
            img = win.grab(QRect(origin.x(), max(origin.y() - 3, 0), self.strip.width(), 1)).toImage()
            counts = {}
            for x in range(img.width()):
                name = img.pixelColor(x, 0).name()
                counts[name] = counts.get(name, 0) + 1
            if not counts:
                return
            from qgis.PyQt.QtGui import QColor
            sample = QColor(max(counts, key=counts.get))
            if sample.lightness() < 8:      # no se pinto todavia
                return
            colors = style_colors(sample)
            self._tab_icon, self._layout_icon = tab_icon("map", colors), tab_icon("layout", colors)
            self.tabbar.apply_colors(colors)
            self.strip.setStyleSheet(strip_stylesheet(colors))
            self.btn_add.setStyleSheet(add_button_stylesheet(colors))
            self._restyle_icon_buttons(colors)
            self.layout_tabbar.apply_colors(colors)
            self.layout_add_map.setStyleSheet(add_button_stylesheet(colors))
            self.layout_toolbar.setStyleSheet(
                "QToolBar#MultiMapLayoutViewToolbar { border: none; padding: 0px; spacing: 0px; margin: 0px; }"
                + strip_stylesheet(colors))
            tb_style = add_button_stylesheet(colors).replace("font-size: 11pt;", "padding: 0px 8px;")
            for b in self._tpl_buttons + [self.layout_templates]:
                b.setStyleSheet(tb_style)
            self._sync_tab()
        except Exception as e:
            QgsMessageLog.logMessage("No se pudo igualar el color de la barra: %s" % e, "Owen")

    def _on_tab_context(self, pos, bar=None):
        """Menu contextual para pestañas de mapas y Layouts."""
        target_bar = bar or self.tabbar
        idx = target_bar.tabAt(pos)
        if idx < 0:
            return
        key = self._tab_key(idx, target_bar)
        if key.startswith("table:"):
            self._table_tab_context(key[6:], target_bar.mapToGlobal(pos))
            return
        if key.startswith("scene:"):
            self._scene_tab_context(key, target_bar.mapToGlobal(pos))
            return
        menu = QMenu(target_bar)
        a_ren = menu.addAction(tr("Renombrar"))
        a_dup = None
        if key.startswith("map:"):
            a_dup = menu.addAction(tr("Duplicar mapa"))
            close_text = tr("Cerrar vista del mapa")
        else:
            close_text = tr("Cerrar Layout")
        menu.addSeparator()
        a_close = menu.addAction(close_text)
        if key.startswith("layout:"):
            layout = self._layouts_by_key.get(key[7:])
            screens = QApplication.screens()
            if layout is not None and screens:
                screen_menu = menu.addMenu(tr("Mover Layout a pantalla"))
                for screen_index, screen in enumerate(screens):
                    label = "%d: %s" % (screen_index + 1, screen.name() or tr("Pantalla"))
                    action = screen_menu.addAction(label)
                    action.triggered.connect(
                        lambda _checked=False, idx=screen_index, lay=layout:
                            self._move_layout_to_screen(lay, idx)
                    )
                designer = self._designer_by_layout.get(id(layout))
                if designer is not None and self.view_stack.indexOf(designer.window()) < 0:
                    a_back = menu.addAction(tr("Volver a la ventana principal"))
                    a_back.triggered.connect(lambda _checked=False, k=key: self.catalog_open(k))
        elif key.startswith("map:"):
            map_id = self._tab_id(idx, target_bar)
            a_side = menu.addAction(tr("Abrir al lado"))
            a_side.setEnabled(map_id != self.active_id)
            a_side.triggered.connect(lambda _checked=False, mid=map_id: self.open_side_map(mid))
            screens = QApplication.screens()
            screen_menu = menu.addMenu(tr("Abrir mapa en pantalla"))
            for screen_index, screen in enumerate(screens):
                label = "%d: %s" % (screen_index + 1, screen.name() or tr("Pantalla"))
                action = screen_menu.addAction(label)
                action.triggered.connect(
                    lambda _checked=False, n=screen_index, mid=map_id:
                        self._open_floating_map(mid, n)
                )
            floating = self._map_windows.get(map_id)
            if floating is not None:
                a_return = menu.addAction(tr("Volver al mapa principal"))
                a_return.triggered.connect(
                    lambda _checked=False, mid=map_id: self._close_floating_map(mid, activate=True)
                )
        run = getattr(menu, "exec", None) or menu.exec_
        chosen = run(target_bar.mapToGlobal(pos))
        if chosen is None:
            return
        if chosen is a_ren:
            self._on_tab_rename(idx, target_bar)
        elif a_dup is not None and chosen is a_dup:
            mid = self._tab_id(idx, target_bar)
            if mid != self.active_id and self._get(mid) is not None:
                self.activate(mid)
            self.duplicate_map()
        elif chosen is a_close:
            self._on_tab_close(idx, target_bar)

    def _move_layout_to_screen(self, layout, screen_index):
        """Saca el layout a su propia ventana, en esa pantalla. Un clic en su pestaña lo regresa."""
        designer = self._designer_by_layout.get(id(layout))
        screens = QApplication.screens()
        if designer is None or screen_index < 0 or screen_index >= len(screens):
            return
        try:
            window = designer.window()
            if self.view_stack is not None and self.view_stack.indexOf(window) >= 0:
                self._detach_layout_toolbar(window)
                self.view_stack.removeWidget(window)
                window.setParent(self.iface.mainWindow(), qenum(Qt, "WindowType", "Window"))
            window.showNormal()
            frame = window.frameGeometry()
            area = screens[screen_index].availableGeometry()
            frame.moveCenter(area.center())
            window.move(frame.topLeft())
            window.show()
            window.raise_()
            window.activateWindow()
        except RuntimeError:
            return
        if self._active_designer is designer:
            self.active_view_key = "map:" + str(self.active_id) if self.active_id else None
            self._show_map_view()
        self._refresh_tabs()

    def _map_tree_items(self, map_id):
        if map_id == self.active_id:
            return self._capture(self._active_nodes())
        return self.stored.get(map_id, [])

    def _fill_floating_tree(self, items, parent):
        for item in items:
            if item.get("t") == "g":
                group = parent.addGroup(item.get("name", ""))
                group.setItemVisibilityChecked(bool(item.get("on", True)))
                group.setExpanded(bool(item.get("exp", True)))
                self._fill_floating_tree(item.get("ch", []), group)
            else:
                layer = self._layer(item.get("id", ""))
                if layer is not None:
                    node = parent.addLayer(layer)
                    node.setItemVisibilityChecked(bool(item.get("on", True)))

    def _view_root(self, map_id):
        info = self._get(map_id)
        root = QgsLayerTree()
        root.setName(info["name"])
        self._fill_floating_tree(self._map_tree_items(map_id), root)
        return root

    def _open_floating_map(self, map_id, screen_index):
        map_info = self._get(map_id)
        screens = QApplication.screens()
        if map_info is None or not (0 <= screen_index < len(screens)):
            return
        window = self._map_windows.get(map_id)
        if window is not None and getattr(window, "kind", "window") == "side":
            window.close()          # pasa de vista acoplada a ventana propia
            window = None
        if window is not None:
            window.showNormal()
            window.raise_()
            window.activateWindow()
            return
        window = MapViewWindow(self, map_info, self._view_root(map_id),
                               screens[screen_index].availableGeometry())
        self._map_windows[map_id] = window
        window.show()

    def open_side_map(self, map_id, index=-1, persist=True):
        """Abre el mapa en una vista acoplada a la derecha del lienzo principal (lado a lado)."""
        map_info = self._get(map_id)
        if map_info is None or self._side_column is None:
            return None
        if map_id == self.active_id:
            self._warn(tr("«%s» ya se muestra en el lienzo principal. Activa otro mapa para verlos "
                       "lado a lado.") % map_info["name"])
            return None
        window = self._map_windows.get(map_id)
        if window is not None and getattr(window, "kind", "window") == "side":
            window.canvas.setFocus()
            return window
        if window is not None:
            window.close()          # estaba en ventana propia: se acopla
        if not self.is_map_open(map_info):
            map_info["open"] = True
        view = SideMapView(self, map_info, self._view_root(map_id))
        self._map_windows[map_id] = view
        if index < 0 or index > self._side_column.count():
            self._side_column.addWidget(view)
        else:
            self._side_column.insertWidget(index, view)
        if not self._side_column.isVisible():
            self._side_column.show()
            self._map_page.even = True          # mitad y mitad, hasta que la persona mueva el separador
            self._split_evenly()
            QTimer.singleShot(0, self._split_evenly)      # otra vez, ya con el ancho definitivo
        if self.view_stack is not None and self._map_page is not None:
            if self.view_stack.currentWidget() is not self._map_page:
                self.active_view_key = "map:" + str(self.active_id)
                self._show_map_view()
        if persist:
            self._refresh_tabs()
            self._persist()
        return view

    def _split_evenly(self):
        if self._map_page is not None and self._qt_object_alive(self._map_page):
            half = max(self._map_page.width(), 400) // 2
            self._map_page.setSizes([half, half])

    def _side_ids(self):
        if self._side_column is None:
            return []
        out = []
        for i in range(self._side_column.count()):
            w = self._side_column.widget(i)
            mid = getattr(w, "map_info", {}).get("id")
            if mid and self._map_windows.get(mid) is w:
                out.append(mid)
        return out

    def swap_side_map(self, map_id):
        """'Activar' en una vista acoplada: ese mapa pasa al lienzo principal y el que estaba
        activo ocupa su lugar en la vista acoplada."""
        prev = self.active_id
        index = self._side_ids().index(map_id) if map_id in self._side_ids() else -1
        window = self._map_windows.get(map_id)
        if window is not None:
            window.close()
        if not self.open_map(map_id):
            self.open_side_map(map_id, index)      # se cancelo: la vista vuelve a su sitio
            return
        if prev and prev != map_id:
            self.open_side_map(prev, index)

    def side_to_window(self, map_id):
        screen = QApplication.primaryScreen()
        screens = QApplication.screens()
        idx = screens.index(screen) if screen in screens else 0
        self._open_floating_map(map_id, idx)

    def _close_floating_map(self, map_id, activate=False):
        window = self._map_windows.get(map_id)
        if window is not None:
            window.close()
        if activate and self._get(map_id) is not None:
            self.open_map(map_id)

    def _on_floating_map_closed(self, map_id, window):
        if self._map_windows.get(map_id) is window:
            self._map_windows.pop(map_id, None)
        if getattr(window, "kind", "") == "side":
            QTimer.singleShot(0, self._after_side_closed)

    def _after_side_closed(self):
        if self._side_column is None or self._unloaded:
            return
        if not self._side_ids():
            self._side_column.hide()
        if not self._unloaded and not self._loading:
            self._persist()

    # ------------------------------------------------------ navegacion enlazada
    def set_link_mode(self, mode):
        self.link_mode = mode if mode in ("none", "center", "scale") else "none"
        self._update_link_button()
        if self.link_mode != "none":
            self._link_from(self.canvas, force=True)
        self._persist()

    def _update_link_button(self):
        btn = getattr(self, "btn_link", None)
        if btn is None:
            return
        texts = {"none": tr("Enlazar vistas (ahora: sin enlazar)"),
                 "center": tr("Enlazar vistas (ahora: centro)"),
                 "scale": tr("Enlazar vistas (ahora: centro y escala)")}
        btn.setToolTip(texts[self.link_mode])
        btn.setChecked(self.link_mode != "none")
        for mode, act in getattr(self, "_link_actions", {}).items():
            act.setChecked(mode == self.link_mode)

    def _on_main_extent_changed(self, *_):
        self._link_from(self.canvas)

    def _link_from(self, src, force=False):
        """Lleva el centro (y, segun el modo, la escala) de 'src' a las demas vistas abiertas,
        transformando entre los CRS de cada mapa."""
        if self.link_mode == "none" or self._linking:
            return
        if not force and (self._busy or self._loading or self._syncing_floating):
            return
        self._linking = True
        try:
            src_crs = src.mapSettings().destinationCrs()
            center = src.center()
            scale = src.scale()
            targets = [self.canvas] + [w.canvas for w in list(self._map_windows.values())]
            for c in targets:
                if c is src:
                    continue
                try:
                    dst = c.mapSettings().destinationCrs()
                    pt = center
                    if dst.isValid() and src_crs.isValid() and dst != src_crs:
                        pt = QgsCoordinateTransform(src_crs, dst, QgsProject.instance()).transform(center)
                    c.setCenter(pt)
                    if self.link_mode == "scale" and scale > 0:
                        c.zoomScale(scale)
                    c.refresh()
                except Exception as e:
                    self._log("No se pudo enlazar una vista: %s" % e)
        finally:
            self._linking = False

    def _on_floating_tree_changed(self, map_id, root):
        if self._syncing_floating:
            return
        state = self._capture(root.children())
        if map_id == self.active_id:
            # La ventana flotante tiene su propio modelo de árbol. Mantener solo
            # la visibilidad sincronizada dejaba fuera altas, bajas, grupos y orden.
            # Reemplazamos la estructura real del mapa activo y conservamos los
            # nodos privados que mantienen vivas las capas de los otros mapas.
            self._busy = True
            try:
                self._replace_active_tree(state)
                self._apply_privacy()
            finally:
                self._busy = False
        else:
            self.stored[map_id] = state
        self._refresh_bound_layout_items(map_id)
        self._persist()

    def _replace_active_tree(self, state):
        """Aplica al arbol canonico del proyecto toda la estructura de un mapa."""
        with self._keeping_layouts():
            self._replace_active_tree_now(state)

    def _replace_active_tree_now(self, state):
        root = self._root()
        layers, seen = [], set()
        for node in self._active_nodes():
            for layer_node in self._layer_nodes(node):
                layer = layer_node.layer()
                if layer is not None and layer.id() not in seen:
                    seen.add(layer.id())
                    layers.append(layer)
        old_ids = [layer.id() for layer in layers]
        for layer in layers:                  # se sacan del registro (conservan sus datos) mientras se reconstruye
            self._hide_layer(layer)
        for node in list(self._active_nodes()):
            root.removeChildNode(node)
        built = self._build(state, root)
        other_map_ids = set()
        for other_id, items in self.stored.items():
            if other_id != self.active_id:
                other_map_ids.update(self._struct_layer_ids(items))
        # Las capas retiradas del mapa solo se conservan si todavia pertenecen a otro mapa.
        self._drop_layers([i for i in old_ids if i not in built and i not in other_map_ids])

    def _apply_tree_state(self, items, nodes):
        for item, node in zip(items, nodes):
            if item.get("t") == "g" and QgsLayerTree.isGroup(node):
                node.setItemVisibilityChecked(bool(item.get("on", True)))
                self._apply_tree_state(item.get("ch", []), node.children())
            elif item.get("t") == "l" and QgsLayerTree.isLayer(node):
                node.setItemVisibilityChecked(bool(item.get("on", True)))

    def _on_floating_extent_changed(self, map_id, extent):
        map_info = self._get(map_id)
        if map_info is None:
            return
        window = self._map_windows.get(map_id)
        if window is not None:
            self._link_from(window.canvas)
        map_info["extent"] = self._rect_to_list(extent)
        if map_id == self.active_id and not self._syncing_floating:
            self._syncing_floating = True
            try:
                self.canvas.setExtent(extent)
                self.canvas.refresh()
            finally:
                self._syncing_floating = False
        self._persist()

    def _on_floating_crs_changed(self, map_id, crs):
        map_info = self._get(map_id)
        if map_info is None or not crs.isValid():
            return
        if self._syncing_floating:
            return
        # QgsMapCanvas ligado al proyecto puede recibir el CRS global aunque
        # represente un mapa inactivo. Ese cambio pertenece al mapa principal;
        # no debe sobrescribir el CRS propio de esta ventana.
        if map_id != self.active_id and crs == QgsProject.instance().crs():
            for delay in (0, 120, 400):
                QTimer.singleShot(delay, self._restore_floating_map_crs)
            return
        map_info["crs"] = self._crs_str(crs)
        if map_id == self.active_id:
            self._syncing_floating = True
            try:
                self.canvas.setDestinationCrs(crs)
                self.canvas.refresh()
            finally:
                self._syncing_floating = False
        self._refresh_bound_layout_items(map_id)
        self._persist()

    def _on_project_crs_changed(self, *_):
        # El selector CRS estándar de QGIS modifica el CRS global. Deja que el
        # lienzo principal lo procese y luego restaura en cada ventana flotante
        # la proyección guardada para su propio mapa.
        # QGIS propaga el cambio a canvases enlazados al proyecto después de
        # emitir crsChanged; varios intentos escalonados evitan que esa
        # propagación tardía vuelva a pisar el CRS particular de cada ventana.
        for delay in (0, 120, 400):
            QTimer.singleShot(delay, self._restore_floating_map_crs)

    def _restore_floating_map_crs(self):
        if self._syncing_floating:
            return
        self._syncing_floating = True
        try:
            for map_id, window in list(self._map_windows.items()):
                map_info = self._get(map_id)
                if map_info is None:
                    continue
                if map_id == self.active_id:
                    crs = self.canvas.mapSettings().destinationCrs()
                    extent = self.canvas.extent()
                else:
                    crs = self._crs_from(map_info["crs"])
                    extent = QgsRectangle(*map_info["extent"])
                if crs.isValid() and window.canvas.mapSettings().destinationCrs() != crs:
                    window.canvas.setDestinationCrs(crs)
                window.canvas.setExtent(extent)
                window.canvas.refresh()
        finally:
            self._syncing_floating = False

    def _sync_floating_from_main(self):
        if self._syncing_floating:
            return
        window = self._map_windows.get(self.active_id)
        if window is None:
            return
        self._syncing_floating = True
        try:
            extent = self.canvas.extent()
            crs = self.canvas.mapSettings().destinationCrs()
            info = self._get(self.active_id)
            if info is not None:
                info["extent"] = self._rect_to_list(extent)
                info["crs"] = self._crs_str(crs)
            if window.canvas.mapSettings().destinationCrs() != crs:
                window.canvas.setDestinationCrs(crs)
            window.canvas.setExtent(extent)
        finally:
            self._syncing_floating = False

    def _sync_floating_visibility_from_main(self, *_):
        if self._syncing_floating:
            return
        window = self._map_windows.get(self.active_id)
        if window is None:
            return
        self._syncing_floating = True
        try:
            # Sincronizar el árbol completo (incluye capas nuevas, grupos y orden),
            # no solo el check de visibilidad.
            for node in list(window.root.children()):
                window.root.removeChildNode(node)
            self._fill_floating_tree(self._capture(self._active_nodes()), window.root)
            window.bridge.setCanvasLayers()
            window.canvas.refresh()
        finally:
            self._syncing_floating = False

    def _on_main_layer_tree_changed(self, *_):
        if self._busy or self._loading:
            return
        self._sync_floating_visibility_from_main()
        self._refresh_bound_layout_items(self.active_id)

    def _refresh_bound_layout_items(self, map_id=None):
        """Mantiene automáticamente capas y leyendas enlazadas a cada mapa."""
        if not self.maps:
            return
        target_ids = {map_id} if map_id else {m["id"] for m in self.maps}
        manager = QgsProject.instance().layoutManager()
        for layout in manager.layouts():
            for item in self._layout_items(layout):
                mid = str(item.customProperty(PROP, "") or "")
                if mid not in target_ids:
                    continue
                map_info = self._get(mid)
                if map_info is None:
                    continue
                layers = self._visible_layers_of(mid)
                if isinstance(item, QgsLayoutItemMap):
                    current_ids = [layer.id() for layer in item.layers()]
                    wanted_ids = [layer.id() for layer in layers]
                    crs = self._crs_from(map_info["crs"])
                    if current_ids != wanted_ids or (crs.isValid() and item.crs() != crs):
                        self._bind_map_item(item, map_info, zoom=False)
                elif isinstance(item, QgsLayoutItemLegend):
                    root = item.model().rootGroup()
                    current_ids = [node.layerId() for node in root.findLayers()]
                    wanted_ids = [layer.id() for layer in layers]
                    if current_ids != wanted_ids:
                        self._bind_legend(item, map_info)

    def _on_tab_close(self, idx, bar=None):
        key = self._tab_key(idx, bar) if idx >= 0 else ""
        if key.startswith("table:"):
            if self.tables is not None:
                self.tables.close(key[6:])
            return
        if key.startswith("scene:"):
            self.catalog_close(key)
            return
        if key.startswith("layout:"):
            layout = self._layouts_by_key.get(key[7:])
            designer = self._designer_by_layout.get(id(layout)) if layout is not None else None
            if designer is not None:
                try:
                    designer.window().close()
                except RuntimeError:
                    pass
            return  # QGIS quita la pestaña al confirmar el cierre; si se cancela, queda abierta.
        map_id = self._tab_id(idx, bar) if idx >= 0 else None
        if map_id:
            self.close_map_view(map_id)

    # ------------------------------------------------------ tablas de atributos
    def strip_height(self):
        """Alto del hueco para la barra de pestañas en una tabla en pestaña (0 si va en un panel)."""
        return self.tabbar.row_height() if self.placer is not None else 0

    def _close_all_tables(self, *_):
        """Cierre por cambio de proyecto: no es una decision del usuario y no se guarda."""
        if self.tables is not None and self.tables.panes:
            self._closing_tables = True
            try:
                self.tables.close_all()
            finally:
                self._closing_tables = False

    def _persist_soon(self):
        if not self._loading and not self._closing_tables and self.maps:
            self._persist()

    def open_table(self, layer=None, mode=None):
        """Abre la tabla de atributos de QGIS de 'layer' (o de la capa activa): abajo, en pestaña
        o en su ventana normal (por defecto, donde diga «Al abrir una tabla»)."""
        if self.tables is None:
            return None
        layer = layer or self.iface.activeLayer()
        if not isinstance(layer, QgsVectorLayer):
            self._warn(tr("Selecciona una capa vectorial en el panel de capas para abrir su tabla."))
            return None
        pane = self.tables.open(layer, mode)
        self._persist_soon()
        return pane

    @staticmethod
    def _fill_table_places(menu):
        """Dónde se abren las tablas al pedirlas como siempre en QGIS."""
        menu.clear()
        current = table_default_mode()
        for mode, text in ((TABLE_DOCK, tr("Abajo")), (TABLE_TAB, tr("En pestaña")),
                           (TABLE_WINDOW, tr("En ventana normal de QGIS"))):
            a = menu.addAction(text)
            a.setCheckable(True)
            a.setChecked(mode == current)
            a.triggered.connect(lambda _c=False, m=mode: set_table_default_mode(m))

    def _table_tab_context(self, lid, global_pos):
        menu = QMenu(self.iface.mainWindow())
        a_dock = menu.addAction(tr("Llevar abajo (panel de tablas)"))
        a_win = menu.addAction(tr("Abrir en ventana normal de QGIS"))
        menu.addSeparator()
        a_close = menu.addAction(tr("Cerrar tabla"))
        run = getattr(menu, "exec", None) or menu.exec_
        chosen = run(global_pos)
        if chosen is a_dock:
            self.tables.set_mode(lid, TABLE_DOCK)
        elif chosen is a_win:
            self.tables.set_mode(lid, TABLE_WINDOW)
        elif chosen is a_close:
            self.tables.close(lid)

    def add_table_page(self, lid, page, show=True):
        """La tabla pasa a ser una pestaña: su pagina entra en la vista central."""
        key = "table:" + lid
        if self.view_stack is not None:
            self.view_stack.addWidget(page)
        if key not in self._view_order:
            self._view_order.append(key)
        self._refresh_tabs()
        if show:
            self.show_table_tab(lid)
        self._persist_soon()

    def show_table_tab(self, lid):
        self.active_view_key = "table:" + lid
        self._sync_tab()
        self._show_table_view(lid)

    def _show_table_view(self, lid):
        page = self.tables.pages.get(lid) if self.tables is not None else None
        if page is None or self.view_stack is None:
            return
        self._ribbons_home()
        self.active_view_key = "table:" + lid
        self._restore_main_chrome()
        self._active_designer = None
        self.view_stack.setCurrentWidget(page)
        if self.placer is not None:     # la barra de pestañas viaja a la tabla, en el mismo lugar
            self.strip.setParent(page.header)
            page.fit_strip()
            self.strip.show()
            QTimer.singleShot(0, lambda pg=page: self._qt_object_alive(pg) and pg.fit_strip())
        self.iface.mainWindow().show()
        self._view_changed()

    def _return_strip(self):
        """Devuelve la barra de pestañas a su sitio sobre el lienzo."""
        self._ribbons_home()
        if self.placer is None or not self._qt_object_alive(self.strip):
            return
        if self.strip.parent() is not self.placer.host:
            self.strip.setParent(self.placer.host)
            self.placer.place()
            self.strip.show()

    def remove_table_page(self, lid, page):
        if self.view_stack is None:
            return
        if self.strip.parent() is page.header:
            self._return_strip()
        if self.view_stack.currentWidget() is page:
            self.view_stack.setCurrentWidget(self._map_page)
            self._show_map_view()
        try:
            self.view_stack.removeWidget(page)
        except RuntimeError:
            pass

    def table_tab_removed(self, lid):
        key = "table:" + lid
        if key in self._view_order and not self._closing_tables:
            self._view_order.remove(key)
        if self.active_view_key == key:
            self.active_view_key = "map:" + str(self.active_id) if self.active_id else None
            self._show_map_view()
        if not self._unloaded:
            self._refresh_tabs()
            self._persist_soon()

    # ------------------------------------------------------ escenas 3D
    def add_scene_page(self, scene_id):
        """La pestaña de una escena. La vista 3D se le pone aparte (ScenePage.put)."""
        page = self.scene_pages.get(scene_id)
        if page is None:
            page = self.scene_pages[scene_id] = ScenePage(scene_id, self.strip_height(), self.scene_book, self.view_stack)
            if self.view_stack is not None:
                self.view_stack.addWidget(page)
            self._refresh_tabs()
        return page

    def show_scene_tab(self, scene_id):
        self.active_view_key = "scene:" + scene_id
        self._sync_tab()
        self._show_scene_view(scene_id)

    def _show_scene_view(self, scene_id):
        page = self.scene_pages.get(scene_id)
        if page is None or self.view_stack is None:
            return
        self._capture_map_strip_pos()
        self.active_view_key = "scene:" + scene_id
        if self.view_stack.indexOf(page) < 0:       # estaba en su propia ventana
            page.setParent(self.view_stack)
            page.header.show()
            self.view_stack.addWidget(page)
        self._restore_main_chrome()
        self._hide_main_chrome(menu=True)    # sus barras son la cinta y el Contenido de la escena
        self._lend_ribbon(page)
        self._active_designer = None
        self.view_stack.setCurrentWidget(page)
        if self.placer is not None:
            self.strip.setParent(page.header)
            page.fit_strip()
            self.strip.show()
            QTimer.singleShot(0, lambda pg=page: self._align_scene(pg))
        self.iface.mainWindow().show()
        self._view_changed()
        self.scene_book.shown(scene_id)

    def _align_scene(self, page, tries=4):
        """Las pestañas se quedan donde estaban en la vista de mapas: la cinta mide lo que las barras de QGIS que sustituye y el
        Contenido, lo que los paneles de la izquierda."""
        if not self._qt_object_alive(page) or self.strip.parent() is not page.header:
            return
        page.fit_strip()
        if self._map_strip_pos is None:
            return
        now = self.tabbar.mapTo(self.iface.mainWindow(), QPoint(0, 0))
        dx, dy = self._map_strip_pos[0] - now.x(), self._map_strip_pos[1] - now.y()
        if dx or dy:
            page.nudge(dx, dy)
            if tries > 1:
                QTimer.singleShot(30, lambda: self._align_scene(page, tries - 1))

    def _lend_ribbon(self, page):
        self._ribbons_home(but=page)
        if self.scene_bar is None:
            self.scene_bar = RibbonBar(self.iface.mainWindow())
        self.scene_bar.lend(page.ribbon)

    def _ribbons_home(self, but=None):
        for page in self.scene_pages.values():
            if page is not but and self._qt_object_alive(page):
                page.ribbon_home()
        if but is None and self.scene_bar is not None:
            self.scene_bar.hide()

    def scene_to_window(self, scene_id, screen_index=0):
        """Saca la escena a su propia ventana. Cerrarla, o un clic en su pestaña, la regresa."""
        page = self.scene_pages.get(scene_id)
        screens = QApplication.screens()
        if page is None or not 0 <= screen_index < len(screens):
            return
        if self.view_stack is not None and self.view_stack.indexOf(page) >= 0:
            self._show_map_view()
            self.active_view_key = "map:" + str(self.active_id) if self.active_id else None
            self._sync_tab()
            self.view_stack.removeWidget(page)
            page.setParent(self.iface.mainWindow(), qenum(Qt, "WindowType", "Window"))
        page.header.hide()
        page.ribbon.set_room(None)
        page.setWindowTitle(tr("Owen — %s") % self.scene_book.name(scene_id))
        area = screens[screen_index].availableGeometry()
        page.resize(int(area.width() * .7), int(area.height() * .75))
        frame = page.frameGeometry()
        frame.moveCenter(area.center())
        page.move(frame.topLeft())
        page.show()
        page.raise_()
        self.scene_book.shown(scene_id)

    def remove_scene_page(self, scene_id):
        page = self.scene_pages.pop(scene_id, None)
        if page is None:
            return
        page.ribbon_home()
        key = "scene:" + scene_id
        if self.active_view_key == key:
            self.active_view_key = "map:" + str(self.active_id) if self.active_id else None
            self._show_map_view()
        if self.strip.parent() is page.header:
            self._return_strip()
        if self.view_stack is not None and self.view_stack.indexOf(page) >= 0:
            self.view_stack.removeWidget(page)
        retire(page, self.iface.mainWindow())
        if not self._unloaded:
            self._refresh_tabs()

    def _scene_tab_context(self, key, global_pos):
        menu = QMenu(self.iface.mainWindow())
        menu.addAction(tr("Renombrar")).triggered.connect(lambda *_: self.catalog_rename(key))
        sub = menu.addMenu(tr("Abrir en su propia ventana"))
        for n, screen in enumerate(QApplication.screens()):
            sub.addAction("%d: %s" % (n + 1, screen.name() or tr("Pantalla"))).triggered.connect(
                lambda _c=False, n=n: self.scene_to_window(key[6:], n))
        menu.addSeparator()
        menu.addAction(tr("Cerrar vista")).triggered.connect(lambda *_: self.catalog_close(key))
        run = getattr(menu, "exec", None) or menu.exec_
        run(global_pos)

    def _catalog_delete_scene(self, scene_id):
        yes, no = qenum(QMessageBox, "StandardButton", "Yes"), qenum(QMessageBox, "StandardButton", "No")
        if QMessageBox.question(self.iface.mainWindow(), tr("Eliminar escena 3D"),
                                tr("Se quitará la escena «%s» del proyecto. Sus archivos se quedan en la carpeta. ¿Continuar?")
                                % self.scene_book.name(scene_id), yes | no) == yes:
            self.scene_book.delete(scene_id)

    # ------------------------------------------------ abrir / cerrar / eliminar
    def _neighbor_open_map(self, map_id):
        """Mapa abierto mas cercano en la barra (para activarlo al cerrar la vista activa)."""
        order = [k[4:] for k in self._current_view_order() if k.startswith("map:")]
        if map_id in order:
            pos = order.index(map_id)
            for cand in order[pos + 1:] + list(reversed(order[:pos])):
                if cand != map_id and self._get(cand) is not None:
                    return cand
        for m in self.maps:
            if m["id"] != map_id and self.is_map_open(m):
                return m["id"]
        return None

    def close_map_view(self, map_id):
        """Cierra la pestaña del mapa SIN borrarlo: el mapa, sus capas y su vista siguen en el
        proyecto y se reabren desde el Catalogo (como en ArcGIS Pro)."""
        m = self._get(map_id)
        if m is None or not self.is_map_open(m):
            return False
        if map_id == self.active_id:
            neighbor = self._neighbor_open_map(map_id)
            if neighbor is None:
                self._warn(tr("Debe quedar al menos un mapa abierto. Abre otro desde el Catálogo "
                           "antes de cerrar este."))
                return False
            in_map_view = (self.active_view_key or "map:").startswith("map:")
            if not self.activate(neighbor):      # cancelado por capas en edicion
                return False
            if in_map_view:
                self.active_view_key = "map:" + neighbor
        self._close_floating_map(map_id)
        m["open"] = False
        key = "map:" + map_id
        if key in self._view_order:
            self._view_order.remove(key)        # al reabrirlo aparece al final, como en ArcGIS Pro
        self._refresh_tabs()
        self._persist()
        return True

    def open_map(self, map_id):
        """Abre (o trae al frente) la pestaña de un mapa."""
        m = self._get(map_id)
        if m is None:
            return False
        was_open = self.is_map_open(m)
        m["open"] = True
        if map_id != self.active_id and not self.activate(map_id):
            m["open"] = was_open
            self._refresh_tabs()
            return False
        self.active_view_key = "map:" + map_id
        self._show_map_view()
        self._refresh_tabs()
        self._persist()
        return True

    def rename_map(self, map_id, name):
        m = self._get(map_id)
        name = (name or "").strip()
        if m is None or not name or name == m["name"]:
            return False
        m["name"] = name
        view = self._map_windows.get(map_id)
        if view is not None:
            view.setWindowTitle(tr("Owen — %s") % name)
        self._refresh_tabs()
        self._persist()
        return True

    def delete_map(self, map_id, ask=True):
        """Elimina el mapa y sus capas del proyecto (con confirmación, salvo que ya la haya dado la persona)."""
        m = self._get(map_id)
        if m is None:
            return False
        if len(self.maps) <= 1:
            self._warn(tr("No se puede eliminar el único mapa del proyecto."))
            return False
        resp = qenum(QMessageBox, "StandardButton", "Yes") if not ask else QMessageBox.question(
            self.iface.mainWindow(),
            tr("Eliminar mapa"),
            tr("Se eliminará el mapa «%s» y sus capas del proyecto.\n"
            "Esta acción no se puede deshacer. ¿Continuar?") % m["name"],
            qenum(QMessageBox, "StandardButton", "Yes") | qenum(QMessageBox, "StandardButton", "No"),
        )
        if resp != qenum(QMessageBox, "StandardButton", "Yes"):
            return False
        if map_id == self.active_id:
            neighbor = self._neighbor_open_map(map_id)
            if neighbor is None:    # ningun otro abierto: se abre el siguiente mapa del proyecto
                neighbor = next(o["id"] for o in self.maps if o["id"] != map_id)
            in_map_view = (self.active_view_key or "map:").startswith("map:")
            if not self.activate(neighbor, save_view=False):   # 'm' pasa a inactivo
                return False                                   # (cancelo por capas en edicion)
            if in_map_view:
                self.active_view_key = "map:" + neighbor
        self._close_floating_map(map_id)
        ids = [i for i in self._struct_layer_ids(self.stored.pop(map_id, [])) if i]
        self.maps.remove(m)
        key = "map:" + map_id
        if key in self._view_order:
            self._view_order.remove(key)
        self._drop_layers(ids)                                # esten en el registro o en el almacen
        self._refresh_tabs()
        self._refresh_bound_layout_items()
        self._persist()
        return True

    # ---------------------------------------------------------------- plantillas
    def _current_layout(self):
        try:
            return self._active_designer.layout() if self._active_designer is not None else None
        except RuntimeError:
            return None

    def _fill_template_menu(self, menu, current=False):
        """current=True: menu de la barra del Layout (incluye acciones sobre el Layout abierto)."""
        menu.clear()
        found = templates.list_templates()
        layout = self._current_layout() if current else None
        if layout is not None:
            menu.addAction(tr("Guardar este Layout como plantilla…")).triggered.connect(
                lambda *_: self.template_save(layout))
            menu.addSeparator()
        new_menu = menu.addMenu(tr("Nuevo Layout desde plantilla"))
        for name, path in found:
            new_menu.addAction(name).triggered.connect(lambda _c=False, p=path: self.template_new(p))
        if found:
            new_menu.addSeparator()
        new_menu.addAction(tr("Otro archivo…")).triggered.connect(lambda *_: self.template_new(None))
        if layout is not None:
            rep_menu = menu.addMenu(tr("Reemplazar este Layout con plantilla"))
            for name, path in found:
                rep_menu.addAction(name).triggered.connect(
                    lambda _c=False, p=path: self.template_apply(layout, p))
            if found:
                rep_menu.addSeparator()
            rep_menu.addAction(tr("Otro archivo…")).triggered.connect(lambda *_: self.template_apply(layout, None))
        menu.addSeparator()
        menu.addAction(tr("Abrir carpeta de plantillas")).triggered.connect(lambda *_: templates.open_folder())

    def _ask_template_file(self, title):
        from qgis.PyQt.QtWidgets import QFileDialog
        path, _f = QFileDialog.getOpenFileName(self.iface.mainWindow(), title,
                                               templates.user_template_dir(), tr("Plantillas de Layout (*.qpt)"))
        return path or None

    def template_save(self, layout):
        """Siempre en la carpeta general de plantillas de QGIS: queda disponible en CUALQUIER proyecto
        (y en el Administrador de diseños de QGIS)."""
        name, ok = QInputDialog.getText(self.iface.mainWindow(), tr("Guardar como plantilla"),
                                        tr("Nombre de la plantilla (disponible en todos los proyectos):"),
                                        text=layout.name())
        name = name.strip() if ok else ""
        for ch in '<>:"/\\|?*':
            name = name.replace(ch, "_")
        if not name:
            return
        path = os.path.join(templates.user_template_dir(), name + ".qpt")
        if os.path.exists(path):
            resp = QMessageBox.question(
                self.iface.mainWindow(), tr("Guardar como plantilla"),
                tr("Ya existe la plantilla «%s». ¿Reemplazarla?") % name,
                qenum(QMessageBox, "StandardButton", "Yes") | qenum(QMessageBox, "StandardButton", "No"),
            )
            if resp != qenum(QMessageBox, "StandardButton", "Yes"):
                return
        try:
            templates.save_template(layout, path)
            self._ok(tr("Plantilla «%s» guardada; ya está disponible en todos los proyectos.") % name)
        except Exception as e:
            self._warn(tr("No se pudo guardar la plantilla: %s") % e)

    def _clean_template_bindings(self, layout):
        """Los elementos de una plantilla pueden venir enlazados a mapas de OTRO proyecto: se sueltan
        para que el complemento ofrezca enlazarlos a los mapas de este."""
        ids = {m["id"] for m in self.maps}
        for it in self._layout_items(layout):
            mid = str(it.customProperty(PROP, "") or "")
            if mid and mid not in ids:
                it.removeCustomProperty(PROP)

    def template_new(self, path):
        path = path or self._ask_template_file(tr("Nuevo Layout desde plantilla"))
        if not path:
            return
        base = os.path.splitext(os.path.basename(path))[0]
        try:
            layout = templates.new_layout_from(path, self._unique_layout_name(base))
        except Exception as e:
            self._warn(tr("No se pudo crear el Layout desde la plantilla: %s") % e)
            return
        self._clean_template_bindings(layout)
        self._mark_project_dirty()
        self.iface.openLayoutDesigner(layout)

    def template_apply(self, layout, path):
        path = path or self._ask_template_file(tr("Reemplazar con plantilla"))
        if not path:
            return
        resp = QMessageBox.question(
            self.iface.mainWindow(), tr("Reemplazar con plantilla"),
            tr("Se reemplazará todo el contenido de «%s» con la plantilla «%s». ¿Continuar?")
            % (layout.name(), os.path.splitext(os.path.basename(path))[0]),
            qenum(QMessageBox, "StandardButton", "Yes") | qenum(QMessageBox, "StandardButton", "No"),
        )
        if resp != qenum(QMessageBox, "StandardButton", "Yes"):
            return
        name = layout.name()
        try:
            templates.load_into(layout, path, clear=True)
        except Exception as e:
            self._warn(tr("No se pudo aplicar la plantilla: %s") % e)
            return
        if layout.name() != name:
            layout.setName(name)        # la plantilla no cambia el nombre ni la pestaña
        self._clean_template_bindings(layout)
        self._mark_project_dirty()
        self._refresh_bound_layout_items()

    def _unique_layout_name(self, base):
        manager = QgsProject.instance().layoutManager()
        name, n = base, 2
        while manager.layoutByName(name) is not None:
            name = "%s %d" % (base, n)
            n += 1
        return name

    def _on_layout_added(self, name="", *_):
        """Cada layout recuerda en qué mapa se hizo: Owen vuelve a ese mapa cuando hay que cambiarlo."""
        layout = self._layout_by_name(str(name)) if name else None
        if layout is not None and not self._loading and self.active_id and not layout_links.home(layout):
            layout_links.set_home(layout, self.active_id)
        self._refresh_catalog()

    def _on_layout_removed(self, name, *_):
        key = "layout:" + str(name)
        if key in self._view_order and str(name) not in self._layouts_by_key:
            self._view_order.remove(key)
        self._refresh_catalog()

    # ------------------------------------------------------- acciones del Catalogo
    def catalog_open(self, key):
        if key.startswith("map:"):
            self.open_map(key[4:])
            return
        if key.startswith("scene:"):
            self.scene_book.show(key[6:])
            return
        if not key.startswith("layout:"):
            return
        layout = self._layouts_by_key.get(key[7:]) or self._layout_by_name(key[7:])
        if layout is None:
            return
        designer = self._designer_by_layout.get(id(layout))
        if designer is not None:
            self.active_view_key = "layout:" + layout.name()
            self._sync_tab()
            self._show_designer_view(designer)
        else:
            self.iface.openLayoutDesigner(layout)   # _on_designer_opened crea la pestaña

    def catalog_close(self, key):
        if key.startswith("map:"):
            self.close_map_view(key[4:])
        elif key.startswith("scene:"):
            self.scene_book.close(key[6:])
        elif key.startswith("layout:"):
            layout = self._layouts_by_key.get(key[7:])
            designer = self._designer_by_layout.get(id(layout)) if layout is not None else None
            if designer is not None:
                try:
                    designer.window().close()
                except RuntimeError:
                    pass

    def catalog_rename(self, key):
        if key.startswith("map:"):
            m = self._get(key[4:])
            if m is None:
                return
            new, ok = QInputDialog.getText(self.iface.mainWindow(), tr("Renombrar mapa"),
                                           tr("Nombre del mapa:"), text=m["name"])
            new = new.strip() if ok else ""
            self.rename_map(m["id"], new)
        elif key.startswith("scene:"):
            old = self.scene_book.name(key[6:])
            new, ok = QInputDialog.getText(self.iface.mainWindow(), tr("Renombrar escena 3D"), tr("Nombre de la escena:"), text=old)
            if ok and new.strip() and new.strip() != old:
                self.scene_book.rename(key[6:], new.strip())
                self._refresh_tabs()
        elif key.startswith("layout:"):
            layout = self._layout_by_name(key[7:])
            if layout is None:
                return
            new, ok = QInputDialog.getText(self.iface.mainWindow(), tr("Renombrar Layout"),
                                           tr("Nombre del Layout:"), text=layout.name())
            new = new.strip() if ok else ""
            if not new or new == layout.name():
                return
            other = self._layout_by_name(new)
            if other is not None and other is not layout:
                self._warn(tr("Ya existe un Layout con ese nombre."))
                return
            layout.setName(new)
            self._mark_project_dirty()
            self._refresh_catalog()

    def catalog_duplicate(self, key):
        if key.startswith("map:"):
            map_id = key[4:]
            if map_id != self.active_id and not self.open_map(map_id):
                return
            self.duplicate_map()
        elif key.startswith("layout:"):
            layout = self._layout_by_name(key[7:])
            if layout is None:
                return
            name = self._unique_layout_name(layout.name() + tr(" (copia)"))
            dup = QgsProject.instance().layoutManager().duplicateLayout(layout, name)
            if dup is None:
                self._warn(tr("No se pudo duplicar el Layout."))
                return
            self._mark_project_dirty()
            self._refresh_catalog()

    def catalog_delete(self, key):
        if key.startswith("map:"):
            self.delete_map(key[4:])
        elif key.startswith("scene:"):
            self._catalog_delete_scene(key[6:])
        elif key.startswith("layout:"):
            layout = self._layout_by_name(key[7:])
            if layout is None:
                return
            resp = QMessageBox.question(
                self.iface.mainWindow(),
                tr("Eliminar Layout"),
                tr("Se eliminará el Layout «%s» del proyecto. ¿Continuar?") % layout.name(),
                qenum(QMessageBox, "StandardButton", "Yes") | qenum(QMessageBox, "StandardButton", "No"),
            )
            if resp != qenum(QMessageBox, "StandardButton", "Yes"):
                return
            # Primero se cierra su diseñador (si esta abierto): limpia pestaña y estado interno.
            designer = self._designer_by_layout.get(id(layout))
            if designer is not None:
                try:
                    window = designer.window()
                    window.close()
                    if id(layout) in self._designer_by_layout:
                        return      # el cierre se cancelo: no se elimina
                except RuntimeError:
                    pass
            QgsProject.instance().layoutManager().removeLayout(layout)
            self._mark_project_dirty()
            self._refresh_tabs()
            self._persist()

    # --------------------------------------------------------------- maps
    def _ensure_init(self, persist=True):
        """Garantiza que exista al menos 'Mapa 1' (adopta todo lo que haya en el arbol)."""
        if self.maps:
            return
        crs, ext = self._current_view()
        m = self._new_map(tr("Mapa 1"), crs, ext)
        self.maps.append(m)
        self.active_id = m["id"]
        self._refresh_tabs()
        self._apply_privacy()
        if persist:
            self._persist()

    def _free_name(self, name):
        """«Geología» → «Geología 2» si ya hay un mapa con ese nombre."""
        used, base, n = {m["name"] for m in self.maps}, name, 2
        while name in used:
            name, n = "%s %d" % (base, n), n + 1
        return name

    def add_map(self, name=None, *_):
        name = name.strip() if isinstance(name, str) else ""        # el botón manda «checked»
        self._ensure_init()
        self._save_view()
        crs, ext = self._current_view()
        m = self._new_map(self._free_name(name) if name else self._next_name(), crs, ext)
        previous = self.active_id
        self.maps.append(m)
        self.stored[m["id"]] = []
        if not self.activate(m["id"], restore_view=False):      # canceló por capas en edición
            self.maps.remove(m)
            self.stored.pop(m["id"], None)
            self._refresh_tabs()
            return None
        self.active_view_key = "map:" + m["id"]
        self._show_map_view()
        self._refresh_tabs()
        self._persist()
        return m["id"] if m["id"] != previous else None

    # --------------------------------------------------- copia de capas
    @staticmethod
    def _is_memory(lyr):
        return isinstance(lyr, QgsVectorLayer) and lyr.providerType() == "memory"

    def _clone_memory(self, lyr):
        """Capa temporal (memoria): clone() no copia los datos, asi que se copian a mano."""
        pf = lyr.dataProvider().fields()
        try:
            c = QgsMemoryProviderUtils.createMemoryLayer(lyr.name(), pf, lyr.wkbType(), lyr.crs(), False)
        except TypeError:   # versiones sin el parametro loadDefaultStyle
            c = QgsMemoryProviderUtils.createMemoryLayer(lyr.name(), pf, lyr.wkbType(), lyr.crs())
        if c is None or not c.isValid():
            return None
        cf = c.fields()
        names = [cf.at(i).name() for i in range(cf.count())]
        feats = []
        for f in lyr.getFeatures():       # incluye los cambios aun sin guardar
            nf = QgsFeature(cf)
            nf.setGeometry(f.geometry())
            for i, n in enumerate(names):
                nf.setAttribute(i, f.attribute(n))
            feats.append(nf)
        if feats:
            c.dataProvider().addFeatures(feats)
        c.updateExtents()
        keep = lyr.customProperty("skipMemoryLayersCheck", None)
        if keep is not None:              # que no avise al guardar si el original tampoco avisa
            c.setCustomProperty("skipMemoryLayersCheck", keep)
        return c

    @staticmethod
    def _copy_subset(src, dst):
        """Filtro (constructor de consultas) de la capa original."""
        try:
            sub = src.subsetString()
        except AttributeError:
            return      # solo las capas vectoriales tienen filtro
        if sub and dst.subsetString() != sub:
            if not dst.setSubsetString(sub):
                QgsMessageLog.logMessage(
                    "No se pudo copiar el filtro de «%s»: %s" % (src.name(), sub), "Owen"
                )

    def _clone_layer(self, lyr):
        """Copia independiente de una capa: origen (o datos, si es temporal) y filtro.
        Las uniones y el estilo se aplican despues, en _clone_set. Devuelve None si falla."""
        try:
            c = self._clone_memory(lyr) if self._is_memory(lyr) else lyr.clone()
        except Exception as e:
            QgsMessageLog.logMessage("No se pudo copiar «%s»: %s" % (lyr.name(), e), "Owen")
            return None
        if c is None:
            return None
        c.setName(lyr.name())
        self._copy_subset(lyr, c)
        QgsProject.instance().addMapLayer(c, False)
        return c

    @staticmethod
    def _copy_joins(orig, c, idmap):
        """Las uniones de la copia se rehacen desde la original; si la tabla unida tambien
        se copio, la union apunta a SU copia (asi cada mapa queda independiente)."""
        if not (isinstance(orig, QgsVectorLayer) and isinstance(c, QgsVectorLayer)):
            return
        for j in list(c.vectorJoins()):
            c.removeJoin(j.joinLayerId())
        for j in orig.vectorJoins():        # 'j' es una copia: se puede modificar
            tid = j.joinLayerId()
            if tid in idmap:
                j.setJoinLayer(idmap[tid])
            c.addJoin(j)

    @staticmethod
    def _copy_style(orig, c):
        try:
            style = QgsMapLayerStyle()
            style.readFromLayer(orig)
            style.writeToLayer(c)
        except Exception:
            pass

    @staticmethod
    def _is_virtual(lyr):
        return isinstance(lyr, QgsVectorLayer) and lyr.providerType() == "virtual"

    @staticmethod
    def _virtual_refs(lyr):
        """Ids de las capas del proyecto que usa una capa virtual (layer_ref=<id>:<nombre>)."""
        try:
            d = QgsVirtualLayerDefinition.fromUrl(QUrl.fromEncoded(lyr.source().encode("utf-8")))
            return [sl.reference() for sl in d.sourceLayers() if sl.isReferenced()]
        except Exception:
            import re
            return re.findall(r"layer_ref=([^:&]+)", lyr.source())

    def _clone_virtual(self, v, idmap):
        """Capa virtual: se reescriben sus referencias para que apunten a las copias."""
        src = v.source()
        for oid in self._virtual_refs(v):
            if oid in idmap:
                src = src.replace(oid, idmap[oid].id())
        try:
            c = QgsVectorLayer(src, v.name(), "virtual")
        except Exception:
            return None
        if c is None or not c.isValid():
            return None
        QgsProject.instance().addMapLayer(c, False)
        return c

    def _clone_set(self, layers):
        """Clona varias capas a la vez, junto con las tablas de sus uniones y las capas que
        usan las capas virtuales. Devuelve (idmap, extras, fallidas): idmap = id original ->
        copia; extras = copias de capas auxiliares que no estaban en 'layers'."""
        idmap, pairs, extras, failed = {}, [], [], []
        virt = {}               # capas virtuales: se copian al final, cuando ya existen sus capas
        todo = [(lyr, False) for lyr in layers]
        while todo:
            lyr, is_extra = todo.pop(0)
            if lyr.id() in idmap or lyr.id() in virt:
                continue
            if self._is_virtual(lyr):
                virt[lyr.id()] = (lyr, is_extra)
                deps = self._virtual_refs(lyr)
            else:
                c = self._clone_layer(lyr)
                if c is None:
                    failed.append(lyr.name())
                    continue
                idmap[lyr.id()] = c
                pairs.append((lyr, c))
                if is_extra:
                    extras.append(c)
                deps = [j.joinLayerId() for j in lyr.vectorJoins()] if isinstance(lyr, QgsVectorLayer) else []
            for did in deps:
                t = self._layer(did)
                if t is not None and t.id() not in idmap and t.id() not in virt:
                    todo.append((t, True))
        pending = dict(virt)    # cada virtual va despues de las capas (o virtuales) que usa
        while pending:
            ready = [vid for vid, (v, _e) in pending.items()
                     if not any(r in pending for r in self._virtual_refs(v))]
            if not ready:       # dependencia circular
                failed.extend(v.name() for v, _e in pending.values())
                break
            for vid in ready:
                v, is_extra = pending.pop(vid)
                c = self._clone_virtual(v, idmap)
                if c is None:
                    failed.append(v.name())
                    continue
                idmap[vid] = c
                pairs.append((v, c))
                if is_extra:
                    extras.append(c)
        for orig, c in pairs:       # primero las uniones (ya existen todas las copias)...
            self._copy_joins(orig, c, idmap)
        for orig, c in pairs:       # ...y despues el estilo (puede usar campos unidos)
            self._copy_style(orig, c)
        return idmap, extras, failed

    def _report_copy(self, extras, failed):
        if failed:
            self._warn(tr("No se pudieron copiar: %s.") % ", ".join(failed))
        if extras:
            self._ok(
                tr("También se copiaron las tablas de unión: %s (sin marcar en el mapa destino).")
                % ", ".join(c.name() for c in extras)
            )

    def duplicate_map(self, name=None, *_):
        """Copia el mapa activo con sus capas y se pasa a la copia. Devuelve su id."""
        name = name.strip() if isinstance(name, str) else ""
        if not self.active_id:
            self._warn(tr("No hay un mapa activo para duplicar."))
            return None
        src = self._get(self.active_id)
        self._save_view()
        nodes = self._active_nodes()
        struct = self._capture(nodes)
        layers, seen = [], set()
        for n in nodes:
            for ln in self._layer_nodes(n):
                lyr = ln.layer()
                if lyr is not None and lyr.id() not in seen:
                    seen.add(lyr.id())
                    layers.append(lyr)
        self._busy = True
        try:
            idmap, extras, failed = self._clone_set(layers)
            for c in idmap.values():
                self._add_flat(c)
        finally:
            self._busy = False
        new_struct = self._remap(struct, idmap)
        for c in extras:    # tablas de union: pertenecen al mapa nuevo, sin marcar
            new_struct.append({"t": "l", "id": c.id(), "on": False})
        m = self._new_map(self._free_name(name or src["name"] + tr(" (copia)")), src["crs"], list(src["extent"]))
        m["rot"] = float(src.get("rot", 0.0))
        order = self._capture_layer_order()
        if order:
            m["order"] = {"on": order["on"],
                          "ids": [idmap[i].id() for i in order["ids"] if i in idmap]}
        self.maps.append(m)
        self.stored[m["id"]] = new_struct
        self._refresh_tabs()
        if self.activate(m["id"], restore_view=False):
            self.active_view_key = "map:" + m["id"]
            self._show_map_view()
            self._refresh_tabs()
        self._report_copy(extras, failed)
        return m["id"]

    def _set_project_crs(self, crs):
        """El CRS del proyecto sigue al de la pestana activa: asi la barra de estado de QGIS, el
        selector de CRS y el proyecto guardado coinciden siempre con lo que se ve en el lienzo."""
        project = QgsProject.instance()
        try:
            if project.crs() == crs:
                return
            was_dirty = project.isDirty()
            project.setCrs(crs)
            if self._quiet_crs and not was_dirty:   # al abrir un proyecto no debe quedar "modificado"
                project.setDirty(False)
        except Exception as e:
            self._log("No se pudo ajustar el CRS del proyecto: %s" % e)

    def activate(self, map_id, restore_view=True, save_view=True, persist=True, swap=True):
        m = self._get(map_id)
        if m is None:
            return False
        was_open = self.is_map_open(m)
        m["open"] = True      # el mapa activo siempre tiene su pestaña abierta
        if swap and self.active_id and self.active_id != map_id and not self._release_edits(self._active_layers()):
            m["open"] = was_open
            self._refresh_tabs()      # el usuario cancelo: la pestana vuelve al mapa activo
            return False
        self._busy = True
        self.canvas.freeze(True)          # sin redibujados intermedios durante el intercambio
        try:
            if swap and self.active_id and self.active_id != map_id:
                if save_view:
                    self._save_view()
                try:
                    layout_links.settle(self, self.active_id)
                except Exception as e:
                    self._log("No se pudo enlazar un layout a su mapa: %s" % e)
                with self._keeping_layouts():
                    self._stash_active()
                    self._restore(map_id)
            self.active_id = map_id
            self._apply_privacy()
            if restore_view:
                crs = self._crs_from(m["crs"])
                if crs.isValid():
                    # El CRS del proyecto sigue al de la pestana activa; el lienzo lo hereda.
                    self._set_project_crs(crs)
                    if crs != self.canvas.mapSettings().destinationCrs():
                        self.canvas.setDestinationCrs(crs)
                try:
                    self.canvas.setRotation(float(m.get("rot", 0.0)))
                except Exception:
                    pass
                self.canvas.setExtent(QgsRectangle(*m["extent"]))
            self._sync_tab()
        finally:
            self.canvas.freeze(False)
            self.canvas.refresh()
            self._busy = False
        # Al sacar capas del registro QGIS hace que los elementos de layout las suelten: se
        # vuelven a enlazar los de TODOS los mapas (los del recien ocultado quedaron vacios).
        self._refresh_bound_layout_items()
        if self.tables is not None:
            self.tables.refresh_all()
        if persist:
            self._persist()
        return True

    # ----------------------------------------------- copiar / mover capas
    def _selected_layers(self):
        view = self.iface.layerTreeView()
        layers = []
        try:
            layers = list(view.selectedLayersRecursive())
        except Exception:
            try:
                layers = list(view.selectedLayers())
            except Exception:
                layers = []
        if not layers:
            cur = self.iface.activeLayer()
            if cur is not None:
                layers = [cur]
        return layers

    def copy_selected_layers(self, *_):
        self._send_layers(move=False)

    def move_selected_layers(self, *_):
        self._send_layers(move=True)

    def _send_layers(self, move):
        layers = self._selected_layers()
        if not layers or not self.active_id:
            self._warn(tr("Selecciona una o más capas del mapa activo."))
            return
        target_id = self._pick_map(
            tr("Mover capa") if move else tr("Copiar capa"), tr("Mapa de destino:"), exclude=self.active_id
        )
        if not target_id:
            return
        count = self.send_layers(layers, target_id, move)
        if count:
            text = tr("Moví %d capa(s) a «%s».") if move else tr("Copié %d capa(s) a «%s».")
            self._ok(text % (count, self._get(target_id)["name"]))

    def send_layers(self, layers, target_id, move):
        """Mueve o copia capas del mapa activo a otro mapa, arriba de las que ya tenga. Devuelve cuántas pasaron."""
        if self._get(target_id) is None or target_id == self.active_id:
            return 0
        if move and not self._release_edits(layers):
            return 0
        with self._keeping_layouts():
            return self._send_layers_now(layers, target_id, move)

    def _send_layers_now(self, layers, target_id, move):
        target = self.stored.setdefault(target_id, [])
        root = self._root()
        count = 0
        extras, failed = [], []
        self._busy = True
        try:
            if move:
                for lyr in reversed(layers):               # conserva el orden de arriba a abajo
                    self._add_flat(lyr)                    # primero el nodo plano...
                    for n in list(root.findLayers()):      # ...luego se quitan los activos
                        if n.layerId() == lyr.id() and not n.customProperty(FLAT, ""):
                            n.parent().removeChildNode(n)
                    target.insert(0, {"t": "l", "id": lyr.id(), "on": True})
                    count += 1
            else:
                idmap, extras, failed = self._clone_set(layers)
                for c in idmap.values():
                    self._add_flat(c)
                for lyr in reversed(layers):
                    c = idmap.get(lyr.id())
                    if c is not None:
                        target.insert(0, {"t": "l", "id": c.id(), "on": True})
                        count += 1
                for c in extras:    # tablas de union copiadas: sin marcar
                    target.append({"t": "l", "id": c.id(), "on": False})
            self._apply_privacy()
        finally:
            self._busy = False
        self._refresh_bound_layout_items(target_id)
        self._refresh_view(target_id)
        self._persist()
        if not move:
            self._report_copy(extras, failed)
        return count

    def create_empty(self, name):
        """Un mapa nuevo sin capas, con la misma vista que el activo, sin cambiarse a él. Devuelve su id."""
        self._ensure_init()
        crs, extent = self._current_view()
        m = self._new_map(self._free_name(name or self._next_name()), crs, extent)
        self.maps.append(m)
        self.stored[m["id"]] = []
        self._refresh_tabs()
        self._persist()
        return m["id"]

    def take_back(self, map_id, ids, tree=None):
        """Deshace un envío: las capas `ids` de `map_id` vuelven al mapa activo como estaban (`tree`), o se quitan si eran copias."""
        def without(items, gone):
            out = []
            for it in items:
                if it.get("t") == "g":
                    out.append(dict(it, ch=without(it.get("ch", []), gone)))
                elif it.get("id") not in gone:
                    out.append(it)
            return out

        self.stored[map_id] = without(self.stored.get(map_id, []), set(ids))
        self._busy = True
        try:
            if tree is None:
                self._drop_layers(list(ids))
            else:
                known = set(self._struct_layer_ids(tree))      # lo que se agregó después del envío se queda
                newer = [n for n in self._active_nodes()
                         if any(l.layerId() not in known for l in self._layer_nodes(n))]
                self._replace_active_tree(without(self._capture(newer), known) + tree)
            self._apply_privacy()
        finally:
            self._busy = False
        self._refresh_bound_layout_items()
        self._refresh_view(map_id)
        self._persist()

    def _refresh_view(self, map_id):
        """La vista de al lado (o la ventana) de un mapa muestra las capas que acaba de recibir."""
        view = self._map_windows.get(map_id)
        if view is None:
            return
        self._syncing_floating = True
        try:
            for node in list(view.root.children()):
                view.root.removeChildNode(node)
            self._fill_floating_tree(self._map_tree_items(map_id), view.root)
            view.bridge.setCanvasLayers()
            view.canvas.refresh()
        finally:
            self._syncing_floating = False

    # -------------------------------------------------------------- layouts
    def new_layout(self, *_):
        """Crea un Layout vacío, lo registra en el proyecto y abre su diseñador QGIS."""
        project = QgsProject.instance()
        manager = project.layoutManager()
        base, name, n = "Layout", "Layout", 2
        while manager.layoutByName(name) is not None:
            name = "%s %d" % (base, n)
            n += 1
        layout = QgsPrintLayout(project)
        layout.initializeDefaults()
        layout.setName(name)
        if not manager.addLayout(layout):
            self._warn(tr("No se pudo crear el Layout."))
            return
        self._mark_project_dirty()
        self.iface.openLayoutDesigner(layout)

    def _visible_from_nodes(self, nodes):
        out = []
        for c in nodes:
            if QgsLayerTree.isGroup(c):
                if c.itemVisibilityChecked():
                    out.extend(self._visible_from_nodes(c.children()))
            elif QgsLayerTree.isLayer(c):
                if c.itemVisibilityChecked() and c.layer() is not None:
                    out.append(c.layer())
        return out

    def _visible_from_struct(self, items):
        out = []
        for it in items:
            if it.get("t") == "g":
                if it.get("on", True):
                    out.extend(self._visible_from_struct(it.get("ch", [])))
            elif it.get("on", True):
                lyr = self._layer(it.get("id", ""))
                if lyr is not None:
                    out.append(lyr)
        return out

    def _visible_layers_of(self, map_id):
        """Capas visibles de un mapa (activo o inactivo), de arriba hacia abajo."""
        if map_id == self.active_id:
            return self._visible_from_nodes(self._active_nodes())
        return self._visible_from_struct(self.stored.get(map_id, []))

    def _bind_map_item(self, mi, m, zoom=True):
        """Configura un elemento de mapa del layout con las capas/CRS/extension del mapa m."""
        layers = self._visible_layers_of(m["id"])
        crs = self._crs_from(m["crs"])
        # Un mapa que sigue un tema ignora setLayers() y termina mostrando el
        # lienzo/proyecto actual. El enlace del complemento debe ser la única
        # fuente de capas para este elemento.
        for setter_name in ("setFollowVisibilityPreset", "setFollowMapTheme"):
            setter = getattr(mi, setter_name, None)
            if callable(setter):
                try:
                    setter(False)
                except Exception:
                    pass
        if crs.isValid():
            mi.setCrs(crs)
        mi.setKeepLayerSet(True)
        mi.setLayers(layers)
        mi.setCustomProperty(PROP, m["id"])
        mi.removeCustomProperty(SKIP)
        if zoom:
            ext = QgsRectangle(*m["extent"])
            if not ext.isEmpty():
                mi.zoomToExtent(ext)
        try:
            mi.invalidateCache()
        except Exception:
            pass

    def _bind_legend(self, lg, m):
        """Leyenda manual con las capas visibles del mapa m."""
        layers = self._visible_layers_of(m["id"])
        lg.setAutoUpdateModel(False)
        root = lg.model().rootGroup()
        root.removeAllChildren()
        for lyr in layers:
            root.addLayer(lyr)
        lg.setCustomProperty(PROP, m["id"])
        lg.removeCustomProperty(SKIP)
        try:
            lg.adjustBoxSize()
            lg.invalidateCache()
        except Exception:
            pass

    def _bind_item(self, it, m, zoom=True):
        if isinstance(it, QgsLayoutItemMap):
            self._bind_map_item(it, m, zoom)
        elif isinstance(it, QgsLayoutItemLegend):
            self._bind_legend(it, m)

    def _unbind_item(self, it):
        it.removeCustomProperty(PROP)
        it.setCustomProperty(SKIP, "1")
        if isinstance(it, QgsLayoutItemMap):
            it.setKeepLayerSet(False)
            it.setLayers([])
        elif isinstance(it, QgsLayoutItemLegend):
            it.setAutoUpdateModel(True)
        try:
            it.invalidateCache()
        except Exception:
            pass

    def create_layout(self, *_):
        if not self.maps:
            self._warn(tr("Primero crea al menos un mapa."))
            return
        self._save_view()
        default = tr("Mapas del proyecto")
        dlg = LayoutDialog(self.iface.mainWindow(), self.maps, default)
        run = getattr(dlg, "exec", None) or dlg.exec_
        if not run():
            return
        ids = dlg.selected_ids()
        chosen = [m for m in self.maps if m["id"] in ids]
        if not chosen:
            self._warn(tr("No marcaste ningún mapa."))
            return
        from .maps_layout import build
        layout = build(self, chosen, dlg.name() or default, legends=dlg.with_legends(), captions=dlg.with_titles())
        self.iface.openLayoutDesigner(layout)
        self._ok(tr("Layout «%s» creado con %d mapa(s).") % (layout.name(), len(chosen)))

    # ------------------------------------------------- disenador de layouts
    def _designers(self):
        try:
            return list(self.iface.openLayoutDesigners())
        except Exception:
            return []

    @staticmethod
    def _layout_items(layout):
        return [it for it in layout.items() if isinstance(it, QgsLayoutItem)]

    def _on_designer_opened(self, designer):
        try:
            menu = designer.layoutMenu()
            if self.act_assign not in menu.actions():
                menu.addAction(self.act_assign)
        except Exception:
            pass
        try:
            layout = designer.layout()
        except Exception:
            return
        if layout is None:
            return
        self._designer_by_layout[id(layout)] = designer
        key = layout.name()
        self._layouts_by_key[key] = layout
        if id(layout) not in self._layout_name_slots:
            try:
                slot = lambda name, lay=layout: self._on_layout_name_changed(lay, name)
                layout.nameChanged.connect(slot)
                self._layout_name_slots[id(layout)] = (layout, slot)
            except Exception:
                pass
        self._refresh_tabs()
        self.active_view_key = "layout:" + layout.name()
        tab_index = next((i for i in range(self.tabbar.count())
                          if self._tab_key(i, self.tabbar) == self.active_view_key), -1)
        if tab_index >= 0:
            self.tabbar.setCurrentIndex(tab_index)
        self._fill_tabbar(self.layout_tabbar)
        self._show_designer_view(designer)
        self._watch_layout(layout)
        self._patch_add_map(designer, layout)
        self._offer_bind_legacy(designer, layout)

    def _on_layout_name_changed(self, layout, name):
        old_keys = [key for key, value in self._layouts_by_key.items() if value is layout]
        old_key = "layout:" + old_keys[0] if old_keys else None
        for key in old_keys:
            self._layouts_by_key.pop(key, None)
        self._layouts_by_key[name] = layout
        if old_key and old_key in self._view_order:
            self._view_order[self._view_order.index(old_key)] = "layout:" + name
        if old_key:
            if self.active_view_key == old_key:
                self.active_view_key = "layout:" + name
        self._mark_project_dirty()
        self._refresh_tabs()
        self._persist()

    def _on_designer_will_close(self, designer):
        """QGIS solo emite esta señal cuando el cierre, incluido el aviso de guardado, sigue adelante."""
        try:
            layout = designer.layout()
        except RuntimeError:
            return
        if layout is None:
            return
        self._cancel_deferred_layout_binds(layout)
        window = designer.window()
        if self._active_designer is designer:
            self.active_view_key = "map:" + str(self.active_id) if self.active_id else None
            self._show_map_view(self.active_id)
        self._detach_layout_toolbar(window)
        if self.view_stack is not None:
            try:
                self.view_stack.removeWidget(window)
            except RuntimeError:
                pass
        self._designer_by_layout.pop(id(layout), None)
        self._patched.pop(id(layout), None)
        slot_entry = self._layout_name_slots.pop(id(layout), None)
        if slot_entry is not None:
            try:
                slot_entry[0].nameChanged.disconnect(slot_entry[1])
            except Exception:
                pass
        dirty_entry = self._layout_dirty_slots.pop(id(layout), None)
        if dirty_entry is not None:
            for signal, slot in dirty_entry[1]:
                try:
                    signal.disconnect(slot)
                except Exception:
                    pass
        self._watched.discard(id(layout))
        self._seen.pop(id(layout), None)
        try:
            for item in self._layout_items(layout):
                watched = self._watched_item_slots.pop(id(item), None)
                if watched is not None:
                    watched[1].disconnect(watched[2])
        except RuntimeError:
            pass
        keys = [key for key, value in self._layouts_by_key.items() if value is layout]
        for key in keys:
            self._layouts_by_key.pop(key, None)
            view_key = "layout:" + key
            if view_key in self._view_order:
                self._view_order.remove(view_key)
        self._refresh_tabs()
        self._persist()

    # --- "Anadir Mapa" convertido en una lista con los mapas del proyecto
    def _find_add_map_action(self, win):
        try:
            from qgis.gui import QgsGui
            mid = QgsGui.layoutItemGuiRegistry().metadataIdForItemType(_map_item_type())
        except Exception:
            mid = None
        actions = win.findChildren(QAction)
        if mid is not None:
            for a in actions:
                if a.isCheckable() and a.data() is not None and a.data() == mid:
                    return a
        for a in actions:
            if a.text().replace("&", "").strip().lower() in ("add map", "añadir mapa"):
                return a
        return None

    def _patch_add_map(self, designer, layout):
        key = id(layout)
        if key in self._patched:
            return
        try:
            win = designer.window()
            action = self._find_add_map_action(win)
            if action is None:
                return
            menu = QMenu(win)
            menu.aboutToShow.connect(lambda: self._fill_add_map_menu(menu, layout, action))
            action.setMenu(menu)
            self._patched[key] = (action, menu)
        except Exception:
            pass

    def _fill_add_map_menu(self, menu, layout, action):
        menu.clear()
        for m in self.maps:
            label = m["name"] + (tr("  (activo)") if m["id"] == self.active_id else "")
            a = menu.addAction(label)
            a.triggered.connect(lambda _c=False, mid=m["id"]: self._start_add_map(layout, action, mid))
        if self.maps:
            menu.addSeparator()
        a = menu.addAction(tr("Sin enlazar (usar las capas del proyecto)"))
        a.triggered.connect(lambda _c=False: self._start_add_map(layout, action, NONE))

    def _start_add_map(self, layout, action, map_id):
        # La herramienta nativa toma el estado del lienzo al comenzar. Activar
        # temporalmente el mapa elegido hace que el marco nazca con su CRS,
        # extensión y capas, además de la vinculación explícita posterior.
        previous_id = self.active_id
        if map_id != NONE and map_id != previous_id:
            self.activate(map_id)
        self._pending[id(layout)] = (map_id, time.time(), previous_id)
        action.trigger()

    # --- elementos nuevos en un layout
    @staticmethod
    def _log(text):
        QgsMessageLog.logMessage(text, "Owen")

    def _watch_layout(self, layout):
        key = id(layout)
        if key in self._watched:
            return
        self._watched.add(key)
        # Lo que ya existe cuando se abre el disenador no se enlaza ni se pregunta.
        try:
            self._seen[key] = set(it.uuid() for it in self._layout_items(layout))
        except Exception as e:
            self._log("No se pudieron leer los elementos del layout: %s" % e)
        slots = []

        def connect(label, getter, slot):
            # Cada senal por separado: si una falla (cambia entre versiones de QGIS) las demas
            # siguen conectadas, y el error queda en el registro en vez de esconderse.
            try:
                signal = getter()
                signal.connect(slot)
                slots.append((signal, slot))
            except Exception as e:
                self._log("No se pudo vigilar «%s» del layout: %s" % (label, e))

        modified = lambda *_args, lay=layout: self._on_layout_modified(lay)
        connect("changed", lambda: layout.changed, modified)
        try:
            model = layout.itemsModel()
        except Exception as e:
            model = None
            self._log("No se pudo leer el modelo de elementos del layout: %s" % e)
        if model is not None:
            for name in ("rowsInserted", "rowsRemoved", "dataChanged"):
                connect(name, lambda n=name: getattr(model, n), modified)
        item_added_slot = lambda item, lay=layout: QTimer.singleShot(
            0, lambda target=lay, added=item: self._on_layout_item_added(target, added)
        )
        connect("itemAdded", lambda: layout.itemAdded, item_added_slot)
        self._layout_dirty_slots[key] = (layout, slots)
        for item in self._layout_items(layout):
            self._watch_layout_item(item)

    def _watch_layout_item(self, item):
        try:
            item_key = id(item)
            if item_key in self._watched_item_slots:
                return
            signal = getattr(item, "changed", None)
            if signal is None:
                return
            slot = lambda *_args: self._mark_project_dirty()
            signal.connect(slot)
            self._watched_item_slots[item_key] = (item, signal, slot)
        except Exception:
            pass

    def _on_layout_modified(self, layout):
        self._mark_project_dirty()
        # El mapa se crea al empezar el gesto de dibujo; QGIS sigue modificando
        # su extensión hasta soltar el ratón. Reenlazar después de la pausa evita
        # que el propio tool nativo sobrescriba las capas que acabamos de asignar.
        for (layout_key, _uuid), entry in list(self._deferred_layout_binds.items()):
            if layout_key == id(layout):
                entry[0].start(300)
        QTimer.singleShot(0, lambda lay=layout: self._check_new_items(lay))

    def _on_layout_item_added(self, layout, item):
        try:
            if isinstance(item, QgsLayoutItemMap):
                self._watch_layout_item(item)
            elif not isinstance(item, QgsLayoutItemLegend):
                return
            self._seen.setdefault(id(layout), set()).add(item.uuid())
            if item.customProperty(PROP, "") or item.customProperty(SKIP, ""):
                return
            if isinstance(item, QgsLayoutItemMap):
                self._handle_new_map_item(layout, item)
            else:
                self._handle_new_legend_item(layout, item)
        except RuntimeError:
            pass

    @staticmethod
    def _mark_project_dirty():
        project = QgsProject.instance()
        try:
            if not project.isDirty():
                project.setDirty(True)
        except Exception:
            project.setDirty(True)

    def _check_new_items(self, layout):
        if self._unloaded:
            return
        try:
            items = self._layout_items(layout)
            seen = self._seen.setdefault(id(layout), set())
            new = [it for it in items if it.uuid() not in seen]
            for it in items:
                seen.add(it.uuid())
                self._watch_layout_item(it)
            for it in new:
                if it.customProperty(PROP, "") or it.customProperty(SKIP, ""):
                    continue
                if isinstance(it, QgsLayoutItemMap):
                    self._handle_new_map_item(layout, it)
                elif isinstance(it, QgsLayoutItemLegend):
                    self._handle_new_legend_item(layout, it)
        except RuntimeError:
            pass  # el layout ya se cerro

    def _handle_new_map_item(self, layout, it):
        key = id(layout)
        if (key, it.uuid()) in self._deferred_layout_binds:
            return  # el mismo elemento llega por dos caminos (itemAdded y la revision): una sola vez
        pend = self._pending.pop(key, None)
        if pend is not None and time.time() - pend[1] < 180:
            if pend[0] == NONE:
                it.setCustomProperty(SKIP, "1")
                return
            m = self._get(pend[0])
            if m is not None:
                self._defer_new_item_binding(layout, it, m, pend[2], chosen=True)
                return
        # Sin eleccion explicita (boton directo, menu Capa, atajo): con 2+ mapas se enlaza al
        # mapa activo; si no, el elemento seguiria la proyeccion y las capas del lienzo activo.
        if len(self.maps) >= 2:
            m = self._get(self.active_id)
            if m is not None:
                self._defer_new_item_binding(layout, it, m)

    def _handle_new_legend_item(self, layout, it):
        """Leyenda nueva: se enlaza al mapa del elemento de referencia del layout (o al activo)."""
        if len(self.maps) < 2 or (id(layout), it.uuid()) in self._deferred_layout_binds:
            return
        m = None
        try:
            ref = layout.referenceMap()
            if ref is not None:
                m = self._get(ref.customProperty(PROP, ""))
        except Exception:
            pass
        if m is None:
            m = self._get(self.active_id)
        if m is not None:
            self._defer_new_item_binding(layout, it, m)

    def _defer_new_item_binding(self, layout, item, map_info, restore_map_id=None, chosen=False):
        key = (id(layout), item.uuid())
        previous = self._deferred_layout_binds.pop(key, None)
        if previous is not None:
            previous[0].stop()
            previous[0].deleteLater()
        timer = QTimer(self.iface.mainWindow())
        timer.setSingleShot(True)
        timer.timeout.connect(lambda bind_key=key: self._finish_deferred_layout_bind(bind_key))
        self._deferred_layout_binds[key] = (timer, layout, item, map_info["id"], restore_map_id, chosen)
        timer.start(300)

    def _finish_deferred_layout_bind(self, key):
        entry = self._deferred_layout_binds.pop(key, None)
        if entry is None:
            return
        timer, layout, item, map_id, restore_map_id, chosen = entry
        timer.deleteLater()
        try:
            if item not in layout.items() or (not chosen and (item.customProperty(PROP, "") or self._has_own_layers(item))):
                return
        except RuntimeError:
            return
        map_info = self._get(map_id)
        if map_info is not None:
            self._bind_new_item(layout, item, map_info)
        # Volver al mapa que estaba activo antes de abrir la herramienta del
        # Layout. El diseño ya quedó enlazado al mapa seleccionado.
        if restore_map_id and self._get(restore_map_id):
            self.activate(restore_map_id)

    def _cancel_deferred_layout_binds(self, layout=None):
        layout_key = id(layout) if layout is not None else None
        for key, entry in list(self._deferred_layout_binds.items()):
            if layout_key is None or key[0] == layout_key:
                self._deferred_layout_binds.pop(key, None)
                entry[0].stop()
                entry[0].deleteLater()

    def _designer_notice(self, layout, text):
        designer = self._designer_by_layout.get(id(layout))
        try:
            if designer is not None:
                designer.messageBar().pushInfo("Owen", text)
        except Exception:
            pass

    def _bind_new_item(self, layout, it, m):
        self._save_view()
        self._bind_item(it, m)
        self._mark_project_dirty()
        what = tr("Leyenda enlazada") if isinstance(it, QgsLayoutItemLegend) else tr("Mapa enlazado")
        self._designer_notice(layout, tr("%s a «%s». Se cambia con Layout > Asignar mapa…") % (what, m["name"]))
        designer = self._designer_by_layout.get(id(layout))
        if designer is not None:
            try:
                designer.showItemOptions(it, False)
            except Exception:
                pass

    # --- elementos que ya estaban en el layout sin enlazar
    @staticmethod
    def _has_own_layers(it):
        """El elemento ya dice qué capas lleva (los mapas y leyendas que arma Owen): no sigue al lienzo."""
        if isinstance(it, QgsLayoutItemMap):
            return bool(it.keepLayerSet() and it.layers())
        if isinstance(it, QgsLayoutItemLegend):
            linked = it.linkedMap()
            return not it.autoUpdateModel() or bool(linked is not None and linked.keepLayerSet()
                                                    and not linked.customProperty(PROP, ""))
        return False

    def _unbound_items(self, layout):
        return [
            it for it in self._layout_items(layout)
            if isinstance(it, (QgsLayoutItemMap, QgsLayoutItemLegend))
            and not it.customProperty(PROP, "") and not it.customProperty(SKIP, "") and not self._has_own_layers(it)
        ]

    def _offer_bind_legacy(self, designer, layout):
        """Mapas/leyendas sin enlazar siguen el lienzo activo (su proyeccion y capas cambian con
        el): con 2+ mapas se ofrece enlazarlos de un clic."""
        try:
            name = layout.name()
            if len(self.maps) < 2 or name in self._legacy_noted:
                return
            todo = self._unbound_items(layout)
            if not todo:
                return
            self._legacy_noted.add(name)
            bar = designer.messageBar()
            msg = bar.createMessage(
                "Owen",
                tr("%d elemento(s) sin enlazar siguen el lienzo activo (cambian con su proyección y capas).") % len(todo),
            )
            btn = QPushButton(tr("Enlazar al mapa activo"), msg)
            btn.clicked.connect(lambda _c=False: self._bind_legacy(designer, layout))
            msg.layout().addWidget(btn)
            from qgis.core import Qgis
            bar.pushWidget(msg, qenum(Qgis, "MessageLevel", "Warning"), 0)
        except Exception as e:
            self._log("No se pudo ofrecer el enlace de elementos sueltos: %s" % e)

    def _bind_legacy(self, designer, layout):
        m = self._get(self.active_id)
        if m is None:
            return
        self._save_view()
        todo = self._unbound_items(layout)
        for it in todo:
            self._bind_item(it, m)
        self._mark_project_dirty()
        try:
            designer.messageBar().clearWidgets()
        except Exception:
            pass
        self._designer_notice(layout, tr("%d elemento(s) enlazado(s) a «%s».") % (len(todo), m["name"]))

    def assign_map_to_layout_items(self, *_):
        if not self.maps:
            self._warn(tr("Primero crea al menos un mapa."))
            return
        targets = []
        for d in self._designers():
            try:
                for it in d.layout().selectedLayoutItems():
                    if isinstance(it, (QgsLayoutItemMap, QgsLayoutItemLegend)):
                        targets.append(it)
            except Exception:
                pass
        if not targets:
            self._warn(tr("Selecciona un elemento de mapa o leyenda en un layout abierto."))
            return
        mid = self._pick_map(
            tr("Asignar mapa"), tr("Mapa que mostrará el elemento seleccionado:"), default=self.active_id
        )
        if not mid:
            return
        self._save_view()
        m = self._get(mid)
        for it in targets:
            self._bind_item(it, m)
        self._ok(tr("Se asignó «%s» a %d elemento(s).") % (m["name"], len(targets)))

    # -------------------------------------------------------------- signals
    def _on_cleared(self, *_):
        self._loading = True
        self._close_all_tables()
        self._hidden.clear()
        self._parked_relations.clear()
        self._parked_themes.clear()
        self._group_of.clear()
        self._layer_by_map.clear()
        self._pending.clear()
        self._cancel_deferred_layout_binds()
        for window in list(self._map_windows.values()):
            try:
                window.close()
            except RuntimeError:
                pass
        self._map_windows.clear()

    def _on_layers_added(self, layers):
        """Las capas nuevas caen en la raiz (= mapa activo). Solo hay que garantizar un mapa."""
        if self._busy or self._loading:
            return
        if not self.maps:
            self._ensure_init()   # la capa recien agregada queda dentro de 'Mapa 1'

    def _on_crs_changed(self):
        # Al abrir un proyecto QGIS aplica el CRS global al lienzo; eso no es una eleccion
        # del usuario y no debe guardarse en el mapa activo (contagiaria su proyeccion).
        if self._busy or self._loading:
            return
        m = self._get(self.active_id)
        if m:
            m["crs"] = self._crs_str(self.canvas.mapSettings().destinationCrs())
            self._refresh_bound_layout_items(m["id"])
            self._persist()

    def _on_write(self, doc=None, *_):
        if self.maps:
            self._save_view()
            self._persist()
        self._inject_hidden(doc)
        if doc is not None:
            try:
                self._inject_layer_links(doc)
            except Exception as e:
                self._log("No se pudieron guardar relaciones/temas de otros mapas: %s" % e)

    def _on_project_new(self, *_):
        self._loading = False
        self._detach_layout_toolbar()
        self.maps = []
        self.stored = {}
        self.active_id = None
        self._view_order = []
        self._layouts_by_key = {}
        self._refresh_tabs()
        self._ensure_init(persist=False)

    def _restore_project_layouts(self):
        if self._restoring_layouts:
            return
        self._restoring_layouts = True
        try:
            manager = QgsProject.instance().layoutManager()
            layouts = list(manager.layouts())
            opened_names = set()
            for designer in self._designers():
                try:
                    opened_names.add(designer.layout().name())
                except RuntimeError:
                    pass
            preferred = [key[7:] for key in self._view_order if key.startswith("layout:")]
            by_name = {layout.name(): layout for layout in layouts}
            ordered = [by_name[name] for name in preferred if name in by_name]
            ordered.extend(layout for layout in layouts if layout.name() not in preferred)
            for layout in ordered:
                if layout.name() in opened_names:
                    continue
                if layout.name() not in preferred:
                    continue    # cerrado al guardar (o proyecto sin estado): queda en el Catalogo
                try:
                    self.iface.openLayoutDesigner(layout)
                except Exception as e:
                    QgsMessageLog.logMessage(
                        "No se pudo reabrir el Layout «%s»: %s" % (layout.name(), e),
                        "Owen",
                    )
        finally:
            self._restoring_layouts = False

    def _load_state(self, *_):
        self._loading = False
        self.maps = []
        self.stored = {}
        self.active_id = None
        self._view_order = []
        self.link_mode = "none"
        self._pending_side = []
        self._pending_tables = []
        self._close_all_tables()
        raw, ok = QgsProject.instance().readEntry(KEY, "state", "")
        if ok and raw:
            try:
                st = json.loads(raw)
                maps = st.get("maps", [])
                stored = st.get("stored")
                self._view_order = [str(k) for k in st.get("view_order", []) if isinstance(k, str)]
                self.link_mode = st.get("link", "none") if st.get("link") in ("none", "center", "scale") else "none"
                self._pending_side = [str(k) for k in st.get("side", []) if isinstance(k, str)]
                self._pending_tables = [t for t in st.get("tables", []) if isinstance(t, dict)]
                if maps and isinstance(stored, dict):   # formato v0.5
                    self.maps = maps
                    ids = set(m["id"] for m in maps)
                    self.stored = {k: v for k, v in stored.items() if k in ids}
                    active = st.get("active")
                    self.active_id = active if active in ids else maps[0]["id"]
                    for m in maps:
                        if m["id"] != self.active_id:
                            self.stored.setdefault(m["id"], [])
                    self.stored.pop(self.active_id, None)
            except Exception:
                self.maps = []
                self.stored = {}
                self.active_id = None
                self._view_order = []
        self._migrate_flat_nodes()
        self._recover_from_file()
        self._absorb_project()
        m = self._get(self.active_id)
        if m is not None and not self.canvas.extent().isEmpty():
            # El SRC y el encuadre del mapa activo son los del proyecto: si se cambió en un QGIS sin Owen, vale lo nuevo.
            m["crs"], m["extent"] = self._current_view()
        self._refresh_tabs()
        self._restore_project_layouts()
        if self.active_id:
            # El estado guardado por mapa es la referencia para la vista activa: su CRS
            # se aplica al lienzo y al proyecto (sin marcar el proyecto como modificado).
            self._quiet_crs = True
            try:
                self.activate(self.active_id, restore_view=True, save_view=False, persist=False, swap=False)
            finally:
                self._quiet_crs = False
        else:
            # Proyecto sin estado del complemento (proyecto normal de QGIS, o recargar el
            # complemento): todo lo que hay en el arbol pasa a ser «Mapa 1».
            self._ensure_init(persist=False)
        self._refresh_bound_layout_items()
        self._update_link_button()
        side, self._pending_side = self._pending_side, []
        for mid in side:            # vistas acopladas que estaban abiertas al guardar
            if mid != self.active_id and self._get(mid) is not None:
                self.open_side_map(mid, persist=False)
        tables, self._pending_tables = self._pending_tables, []
        if tables and self.tables is not None:   # tablas que estaban abiertas al guardar
            self.tables.restore(tables)
            self._refresh_tabs()
