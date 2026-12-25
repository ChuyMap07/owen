# -*- coding: utf-8 -*-
"""Tablas de atributos al estilo ArcGIS Pro, con la tabla ORIGINAL de QGIS.

Se usa la misma tabla de atributos de QGIS (calculadora de campos, formato condicional,
filtros, formulario, etc.). Multimap solo decide DÓNDE se muestra:

* ``dock``   abajo, en el panel «Tablas de atributos» (una pestaña por tabla, como ArcGIS Pro);
* ``tab``    como pestaña independiente junto a los mapas y Layouts;
* ``window`` en su ventana normal de QGIS, como siempre.

Las tablas que se abren de la forma normal de QGIS (F6, clic derecho en la capa > Abrir tabla
de atributos, botón de la barra de herramientas, otros complementos...) también se reciben y
van al lugar elegido en «Al abrir una tabla» (por defecto, abajo).
"""
import itertools

from qgis.core import QgsProject, QgsSettings, QgsVectorLayer
from qgis.PyQt.QtCore import QEvent, QObject, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QDialog,
    QDockWidget,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..core.i18n import tr
from .common import qenum
from .tabbar import retire

DOCK = "dock"
TAB = "tab"
WINDOW = "window"
MODES = (DOCK, TAB, WINDOW)
NATIVE = "QgsAttributeTableDialog"
SETTING = "multimap_layout/table_mode"


def table_icon():
    from qgis.core import QgsApplication
    return QgsApplication.getThemeIcon("/mActionOpenTable.svg")


def _icon(name):
    from qgis.core import QgsApplication
    return QgsApplication.getThemeIcon(name)


def default_mode():
    mode = QgsSettings().value(SETTING, DOCK)
    return mode if mode in MODES else DOCK


def set_default_mode(mode):
    if mode in MODES:
        QgsSettings().setValue(SETTING, mode)


def _alive(obj):
    if obj is None:
        return False
    try:
        obj.objectName()
        return True
    except RuntimeError:
        return False


def _is_native(widget):
    try:
        return widget.metaObject().className() == NATIVE
    except RuntimeError:
        return False


class TablePane(QWidget):
    """Envoltorio de una tabla de QGIS: aviso de mapa inactivo + botones Abajo/En pestaña/Ventana."""

    moveRequested = pyqtSignal(str)

    def __init__(self, manager, uid, native, layer, parent=None):
        super().__init__(parent)
        self.manager = manager
        self.plugin = manager.plugin
        self.uid = uid
        self.native = native
        self.layer = layer
        self.layer_id = layer.id()
        self.container = native.parentWidget()     # dialogo / panel propio de QGIS (se oculta)
        self.mode = None
        self._closed = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        bar = QHBoxLayout()
        bar.setContentsMargins(6, 2, 4, 2)
        bar.setSpacing(2)
        self.banner_label = QLabel(self)
        self.banner_label.setWordWrap(True)
        self.banner_btn = QPushButton(self)
        self.banner_btn.clicked.connect(self._activate_owner)
        bar.addWidget(self.banner_label, 1)
        bar.addWidget(self.banner_btn)
        self.btn_move = QToolButton(self)
        self.btn_move.setAutoRaise(True)
        self.btn_move.setToolButtonStyle(qenum(Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon"))
        self.btn_move.clicked.connect(lambda *_: self.moveRequested.emit(DOCK if self.mode == TAB else TAB))
        bar.addWidget(self.btn_move)
        self.btn_window = QToolButton(self)
        self.btn_window.setAutoRaise(True)
        self.btn_window.setText(tr("Ventana"))
        self.btn_window.setToolButtonStyle(qenum(Qt, "ToolButtonStyle", "ToolButtonTextBesideIcon"))
        self.btn_window.setToolTip(tr("Abrir en la ventana normal de QGIS"))
        self.btn_window.clicked.connect(lambda *_: self.moveRequested.emit(WINDOW))
        bar.addWidget(self.btn_window)
        self.btn_close = QToolButton(self)
        self.btn_close.setAutoRaise(True)
        self.btn_close.setText("✕")
        self.btn_close.setToolTip(tr("Cerrar tabla"))
        self.btn_close.clicked.connect(lambda *_: self.manager.close(self.uid))
        bar.addWidget(self.btn_close)
        self.header = QWidget(self)
        self.header.setLayout(bar)
        lay.addWidget(self.header)
        self.body = QVBoxLayout()
        self.body.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(self.body, 1)
        self.take_native(native)

        self._layer_slots = []
        for sig, slot in ((layer.nameChanged, lambda *_: self.manager.title_changed(self)),
                          (layer.willBeDeleted, lambda *_: self.manager.close(self.uid))):
            try:
                sig.connect(slot)
                self._layer_slots.append((sig, slot))
            except Exception:
                pass

    # ------------------------------------------------------------ tabla nativa
    def take_native(self, native):
        """Mete la tabla de QGIS en el envoltorio y oculta su ventana original."""
        self.native = native
        container = native.parentWidget()
        if container is not None and container is not self:
            self.container = container
        native.setProperty("mm_pane", self.uid)
        self.body.addWidget(native)
        native.show()
        if _alive(self.container) and self.container is not self:
            self.container.hide()
        try:
            native.destroyed.connect(self._on_native_destroyed)
        except Exception:
            pass

    def _on_native_destroyed(self, *_):
        self.manager.forget(self.uid)

    def release(self):
        """Devuelve la tabla a su ventana normal de QGIS."""
        native = self.native
        self.native = None
        if not _alive(native):
            return
        native.setProperty("mm_pane", None)
        native.setProperty("mm_free", True)
        try:
            native.destroyed.disconnect(self._on_native_destroyed)
        except Exception:
            pass
        box = self.container
        if _alive(box) and isinstance(box, QDockWidget):
            box.setWidget(native)
            box.show()
            box.raise_()
        elif _alive(box) and box.layout() is not None:
            box.layout().addWidget(native)
            native.show()
            box.show()
            box.raise_()
        else:
            native.setParent(self.plugin.iface.mainWindow(), qenum(Qt, "WindowType", "Window"))
            native.show()

    # ---------------------------------------------------------------- estado
    def title(self):
        try:
            return self.layer.name()
        except RuntimeError:
            return tr("Tabla")

    def set_mode(self, mode):
        self.mode = mode
        if mode == TAB:
            self.btn_move.setText(tr("Abajo"))
            self.btn_move.setIcon(_icon("/mDockify.svg"))
            self.btn_move.setToolTip(tr("Llevar la tabla al panel de tablas de abajo"))
        else:
            self.btn_move.setText(tr("En pestaña"))
            self.btn_move.setIcon(table_icon())
            self.btn_move.setToolTip(tr("Abrir la tabla como pestaña independiente (junto a mapas y Layouts)"))
        self.btn_close.setVisible(mode == TAB)     # abajo, la pestaña ya tiene su X
        self.refresh()

    def refresh(self, *_):
        if self._closed:
            return
        if QgsProject.instance().mapLayer(self.layer_id) is not None:
            self.banner_label.setText("")
            self.banner_btn.hide()
            return
        m = self.manager.owner_map(self.layer_id)
        name = m["name"] if m else tr("otro mapa")
        self.banner_label.setText(tr("⚠ Esta capa es de «%s», que no está activo: puedes consultarla; "
                                  "para editar o hacer zoom, activa su mapa.") % name)
        self.banner_btn.setText(tr("Activar «%s»") % name)
        self.banner_btn.setVisible(m is not None)

    def _activate_owner(self, *_):
        m = self.manager.owner_map(self.layer_id)
        if m is not None:
            self.plugin.activate(m["id"])
        self.manager.refresh_all()

    def shutdown(self, release=False):
        if self._closed:
            return
        self._closed = True
        for sig, slot in self._layer_slots:
            try:
                sig.disconnect(slot)
            except Exception:
                pass
        self._layer_slots = []
        if release:
            self.release()
        elif _alive(self.native):
            try:
                self.native.destroyed.disconnect(self._on_native_destroyed)
            except Exception:
                pass
            self.native.close()     # QGIS borra la tabla (y su ventana) como si la cerrara el usuario
        self.native = None
        self.layer = None


class AttributeTablesDock(QDockWidget):
    """Panel inferior con una pestaña por tabla."""

    def __init__(self, manager, parent=None):
        super().__init__(tr("Tablas de atributos"), parent)
        self.manager = manager
        self.setObjectName("MultiMapAttributeTables")
        self.tabs = QTabWidget(self)
        self.tabs.setTabsClosable(True)
        self.tabs.setMovable(True)
        self.tabs.setDocumentMode(True)
        self.tabs.tabCloseRequested.connect(self._close_index)
        bar = self.tabs.tabBar()
        bar.setContextMenuPolicy(qenum(Qt, "ContextMenuPolicy", "CustomContextMenu"))
        bar.customContextMenuRequested.connect(self._context)
        self.setWidget(self.tabs)

    def _pane(self, idx):
        w = self.tabs.widget(idx)
        return w if isinstance(w, TablePane) else None

    def _close_index(self, idx):
        pane = self._pane(idx)
        if pane is not None:
            self.manager.close(pane.uid)

    def _context(self, pos):
        pane = self._pane(self.tabs.tabBar().tabAt(pos))
        if pane is None:
            return
        menu = QMenu(self)
        a_tab = menu.addAction(table_icon(), tr("Abrir como pestaña independiente"))
        a_win = menu.addAction(tr("Abrir en ventana normal de QGIS"))
        menu.addSeparator()
        a_close = menu.addAction(tr("Cerrar tabla"))
        a_all = menu.addAction(tr("Cerrar todas las tablas de abajo"))
        run = getattr(menu, "exec", None) or menu.exec_
        chosen = run(self.tabs.tabBar().mapToGlobal(pos))
        if chosen is a_tab:
            self.manager.set_mode(pane.uid, TAB)
        elif chosen is a_win:
            self.manager.set_mode(pane.uid, WINDOW)
        elif chosen is a_close:
            self.manager.close(pane.uid)
        elif chosen is a_all:
            for uid in [p.uid for p in self.panes()]:
                self.manager.close(uid)

    def panes(self):
        return [p for p in (self._pane(i) for i in range(self.tabs.count())) if p is not None]

    def add(self, pane, show=True):
        i = self.tabs.addTab(pane, table_icon(), pane.title())
        pane.show()
        if show:
            self.tabs.setCurrentIndex(i)
            self.show()
            self.raise_()

    def take(self, pane):
        i = self.tabs.indexOf(pane)
        if i >= 0:
            self.tabs.removeTab(i)
        if self.tabs.count() == 0:
            self.hide()

    def retitle(self, pane):
        i = self.tabs.indexOf(pane)
        if i >= 0:
            self.tabs.setTabText(i, pane.title())


class _StripHolder(QWidget):
    """Hueco de la barra de pestañas: la barra que se pone aquí ocupa todo el ancho."""

    def resizeEvent(self, event):
        super().resizeEvent(event)
        for child in self.children():
            if isinstance(child, QWidget):
                child.setGeometry(0, 0, self.width(), self.height())


class TablePage(QWidget):
    """Página de la vista central para una tabla en pestaña. Arriba deja el hueco de la barra
    de pestañas de Multimap (se mueve aquí mientras la tabla está a la vista)."""

    def __init__(self, pane, strip_height, parent=None):
        super().__init__(parent)
        self.pane = pane
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.header = _StripHolder(self)
        self.header.setFixedHeight(strip_height)
        lay.addWidget(self.header)
        lay.addWidget(pane, 1)
        pane.show()

    def fit_strip(self):
        self.layout().activate()
        for child in self.header.children():
            if isinstance(child, QWidget):
                child.setGeometry(0, 0, self.header.width(), self.header.height())


class _OpenWatcher(QObject):
    """Detecta las tablas que QGIS abre por su cuenta (F6, menú de la capa, otros complementos).
    Su ventana no tiene padre, así que se revisa justo después de las acciones «Abrir tabla de
    atributos» de QGIS, cuando la ventana principal pierde el foco (se abrió una ventana) y
    cuando nace un panel hijo de la principal (tablas acopladas por QGIS)."""

    ACTIONS = ("mActionOpenTable", "mActionOpenTableSelected", "mActionOpenTableVisible",
               "mActionOpenTableEdited")

    def __init__(self, manager, iface):
        win = iface.mainWindow()
        super().__init__(win)
        self.manager = manager
        self.win = win
        win.installEventFilter(self)
        self._actions = []
        found = []
        try:
            found.append(iface.actionOpenTable())
        except Exception:
            pass
        try:
            from qgis.PyQt.QtGui import QAction
        except ImportError:
            from qgis.PyQt.QtWidgets import QAction
        found.extend(a for a in win.findChildren(QAction) if a.objectName() in self.ACTIONS)
        for action in found:
            if action is not None and action not in self._actions:
                action.triggered.connect(self.soon)
                self._actions.append(action)

    def soon(self, *_):
        QTimer.singleShot(0, self.manager.scan)
        QTimer.singleShot(150, self.manager.scan)

    def eventFilter(self, obj, event):
        if obj is self.win:
            kind = event.type()
            if kind == qenum(QEvent, "Type", "ChildAdded"):
                if isinstance(event.child(), QDockWidget):
                    self.soon()
            elif kind == qenum(QEvent, "Type", "WindowDeactivate"):
                self.soon()
        return False

    def stop(self):
        for action in self._actions:
            try:
                action.triggered.disconnect(self.soon)
            except Exception:
                pass
        self._actions = []
        try:
            self.win.removeEventFilter(self)
        except RuntimeError:
            pass


class TableManager:
    """Recibe las tablas de atributos de QGIS y las pone abajo, en pestaña o en ventana."""

    def __init__(self, plugin):
        self.plugin = plugin
        self.panes = {}     # uid -> TablePane (abajo o en pestaña)
        self.pages = {}     # uid -> TablePage (solo en pestaña)
        self._ids = itertools.count(1)
        win = plugin.iface.mainWindow()
        self.dock = AttributeTablesDock(self, win)
        plugin.iface.addDockWidget(qenum(Qt, "DockWidgetArea", "BottomDockWidgetArea"), self.dock)
        self.dock.hide()
        self.watcher = _OpenWatcher(self, plugin.iface)

    # ------------------------------------------------------------- consultas
    def owner_map(self, lid):
        p = self.plugin
        if any(l.id() == lid for l in p._active_layers()):
            return p._get(p.active_id)
        for mid, items in p.stored.items():
            if lid in p._struct_layer_ids(items):
                return p._get(mid)
        return None

    def tab_ids(self):
        return [uid for uid, pane in self.panes.items() if pane.mode == TAB]

    def pane_for_layer(self, lid):
        return next((p for p in self.panes.values() if p.layer_id == lid), None)

    def state(self):
        return [{"id": pane.layer_id, "mode": pane.mode} for pane in self.panes.values()]

    # ----------------------------------------------------------------- abrir
    def open(self, layer, mode=None, show=True):
        """Abre (o muestra, si ya está) la tabla de QGIS de 'layer'."""
        if not isinstance(layer, QgsVectorLayer):
            self.plugin._warn(tr("Solo las capas vectoriales tienen tabla de atributos."))
            return None
        mode = mode if mode in MODES else default_mode()
        pane = self.pane_for_layer(layer.id())
        if pane is not None:
            self.set_mode(pane.uid, mode, show=show)
            return pane if mode != WINDOW else None
        native = self.plugin.iface.showAttributeTable(layer)
        if native is None:
            return None
        return self.adopt(native, layer, mode, show=show)

    def scan(self):
        """Busca tablas de QGIS recién abiertas (ventanas sueltas o paneles de la principal)."""
        from qgis.PyQt.QtWidgets import QApplication
        if self.dock is None:
            return
        boxes = [w for w in QApplication.topLevelWidgets()
                 if isinstance(w, QDialog) and w.isVisible()]
        boxes.extend(d for d in self.plugin.iface.mainWindow().findChildren(QDockWidget)
                     if d.isVisible() and d is not self.dock)
        for box in boxes:
            self.check_container(box)

    def check_container(self, container):
        """Ventana nueva hija de la principal: si trae una tabla de QGIS, se recibe."""
        if not _alive(container):
            return
        try:
            natives = [w for w in container.findChildren(QWidget) if _is_native(w)]
        except RuntimeError:
            return
        for native in natives:
            uid = native.property("mm_pane")
            if uid and uid in self.panes:
                # el boton «acoplar» de la propia tabla la saco del envoltorio: vuelve a su sitio
                if native.parentWidget() is not self.panes[uid]:
                    self.panes[uid].take_native(native)
                continue
            if uid or native.property("mm_free"):
                continue
            mode = default_mode()
            if mode == WINDOW:
                native.setProperty("mm_free", True)
                continue
            layer = self._guess_layer(container)
            if layer is None:
                native.setProperty("mm_free", True)
                continue
            self.adopt(native, layer, mode)

    def _guess_layer(self, container):
        """Capa de una tabla abierta por QGIS: la activa (F6 y el menú de la capa abren esa) o,
        si no coincide, la que da nombre a la ventana."""
        title = ""
        try:
            title = (container.windowTitle() or "").strip()
        except RuntimeError:
            pass
        name = title.split(" — ")[0].strip()
        active = self.plugin.iface.activeLayer()
        if isinstance(active, QgsVectorLayer) and (not name or active.name() == name):
            return active
        for lyr in QgsProject.instance().mapLayers().values():
            if isinstance(lyr, QgsVectorLayer) and lyr.name() == name:
                return lyr
        return active if isinstance(active, QgsVectorLayer) else None

    def adopt(self, native, layer, mode, show=True):
        if mode == WINDOW:
            native.setProperty("mm_free", True)
            return None
        # Id estable (el de la capa) para que la pestaña conserve su lugar al guardar y abrir.
        uid = layer.id()
        while uid in self.panes:
            uid = "%s#%d" % (layer.id(), next(self._ids))
        pane = TablePane(self, uid, native, layer)
        pane.moveRequested.connect(lambda m, u=uid: self.set_mode(u, m))
        self.panes[uid] = pane
        self._place(pane, mode, show)
        return pane

    # ---------------------------------------------------------------- mover
    def show(self, uid):
        pane = self.panes.get(uid)
        if pane is None:
            return
        if pane.mode == TAB:
            self.plugin.show_table_tab(uid)
        else:
            self.dock.tabs.setCurrentWidget(pane)
            self.dock.show()
            self.dock.raise_()

    def _place(self, pane, mode, show=True):
        pane.set_mode(mode)
        if mode == TAB:
            page = TablePage(pane, self.plugin.strip_height())
            self.pages[pane.uid] = page
            self.plugin.add_table_page(pane.uid, page, show=show)
        else:
            self.dock.add(pane, show=show)
        self.plugin._persist_soon()

    def _unplace(self, pane):
        if pane.mode == TAB:
            page = self.pages.pop(pane.uid, None)
            if page is not None:
                self.plugin.remove_table_page(pane.uid, page)
                pane.setParent(None)
                page.deleteLater()
            self.plugin.table_tab_removed(pane.uid)
        elif pane.mode == DOCK:
            self.dock.take(pane)

    def set_mode(self, uid, mode, show=True):
        pane = self.panes.get(uid)
        if pane is None or mode not in MODES:
            return
        if pane.mode == mode:
            if show:
                self.show(uid)
            return
        self._unplace(pane)
        if mode == WINDOW:
            self.panes.pop(uid, None)
            pane.shutdown(release=True)
            retire(pane, self.plugin.iface.mainWindow())
            self.plugin._persist_soon()
            return
        self._place(pane, mode, show)

    # ---------------------------------------------------------------- cerrar
    def close(self, uid):
        """Cierra la tabla (como la X de QGIS)."""
        pane = self.panes.pop(uid, None)
        if pane is None:
            return
        self._unplace(pane)
        pane.shutdown()
        retire(pane, self.plugin.iface.mainWindow())
        self.plugin._persist_soon()

    def forget(self, uid):
        """QGIS ya borró la tabla (capa eliminada, etc.): solo se quita su lugar."""
        pane = self.panes.pop(uid, None)
        if pane is None:
            return
        pane.native = None
        self._unplace(pane)
        pane.shutdown()
        retire(pane, self.plugin.iface.mainWindow())
        self.plugin._persist_soon()

    def close_layers(self, ids):
        ids = set(ids)
        for uid in [u for u, p in self.panes.items() if p.layer_id in ids]:
            self.close(uid)

    def close_all(self):
        for uid in list(self.panes):
            self.close(uid)

    def title_changed(self, pane):
        if pane.mode == TAB:
            self.plugin._sync_tab()
        else:
            self.dock.retitle(pane)

    def refresh_all(self):
        for pane in list(self.panes.values()):
            pane.refresh()

    def restore(self, entries):
        for e in entries or []:
            if not isinstance(e, dict) or e.get("mode") not in (DOCK, TAB):
                continue
            lyr = self.plugin._layer(e.get("id"))
            if isinstance(lyr, QgsVectorLayer) and self.pane_for_layer(lyr.id()) is None:
                self.open(lyr, e["mode"], show=False)

    def shutdown(self):
        """Al descargar el complemento las tablas abiertas vuelven a su ventana normal de QGIS."""
        self.watcher.stop()
        for uid in list(self.panes):
            pane = self.panes.pop(uid)
            self._unplace(pane)
            pane.shutdown(release=True)
            retire(pane, self.plugin.iface.mainWindow())
        try:
            self.plugin.iface.removeDockWidget(self.dock)
            self.dock.deleteLater()
        except RuntimeError:
            pass
        self.dock = None
