"""Contenido de la escena 3D, con las tres listas de una escena de ArcGIS Pro: capas 3D, capas 2D y superficies de elevación.

Las capas son las del mapa de la escena: marcar una aquí es marcarla en el panel Capas de QGIS. Arrastrar una capa a «Capas 3D» la levanta.
"""
from qgis.PyQt.QtCore import QSize, Qt, QTimer
from qgis.PyQt.QtWidgets import QAbstractItemView, QLabel, QLineEdit, QMenu, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget

from ..core import symbol3d
from ..core.i18n import tr
from .common import qenum
from .scene_icons import icon

_ROLE = qenum(Qt, "ItemDataRole", "UserRole")
_ON, _OFF = qenum(Qt, "CheckState", "Checked"), qenum(Qt, "CheckState", "Unchecked")


def style(t):
    return """
#sceneContents { background: %(bg_side)s; }
#sceneContents QLabel { color: %(text_primary)s; background: transparent; }
#sceneContents QLineEdit { background: %(bg_field)s; color: %(text_primary)s; border: 1px solid %(border_strong)s; border-radius: 4px; padding: 3px 6px; }
#sceneContents QLineEdit:focus { border-color: %(accent)s; }
#sceneContents QTreeWidget { background: %(bg_side)s; color: %(text_chip)s; border: none; outline: none; }
#sceneContents QTreeWidget::item { padding: 2px 0px; }
#sceneContents QTreeWidget::item:hover { background: %(bg_elevated)s; }
#sceneContents QTreeWidget::item:selected { background: %(accent_soft)s; color: %(text_primary)s; }
""" % t


def is_3d(layer):
    """¿Esta capa se levanta? Los ráster siempre van tendidos sobre el terreno."""
    if not hasattr(layer, "renderer3D"):
        return False
    config = symbol3d.saved(layer)
    return bool(config["enabled"]) if config else layer.renderer3D() is not None


class _Tree(QTreeWidget):
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setHeaderHidden(True)
        self.setIconSize(QSize(18, 18))
        self.setIndentation(16)
        self.setDragDropMode(qenum(QAbstractItemView, "DragDropMode", "InternalMove"))
        self.setContextMenuPolicy(qenum(Qt, "ContextMenuPolicy", "CustomContextMenu"))

    def dropEvent(self, event):
        """Sólo se mueve de una lista a la otra: el árbol se vuelve a armar con lo que quedó en la capa."""
        pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
        item, key = self.itemAt(pos), self.owner.current()
        while item is not None and str(item.data(0, _ROLE) or "") not in ("g3", "g2"):
            item = item.parent()
        event.setDropAction(qenum(Qt, "DropAction", "IgnoreAction"))
        event.accept()
        if item is not None and key:
            up = item.data(0, _ROLE) == "g3"
            QTimer.singleShot(0, lambda: self.owner.page.lift(key, up))


class Contents(QWidget):
    def __init__(self, page, tokens):
        super().__init__(page)
        self.page, self.t, self.loading, self.closed = page, tokens, False, set()
        self.setObjectName("sceneContents")
        self.setAttribute(qenum(Qt, "WidgetAttribute", "WA_StyledBackground"), True)
        self.setStyleSheet(style(tokens))
        self.setMinimumWidth(170)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 6, 6, 6)
        head = QLabel("<b>%s</b>" % tr("Contenido"))
        lay.addWidget(head)
        self.find = QLineEdit()
        self.find.setPlaceholderText(tr("Buscar capa"))
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(self._filter)
        lay.addWidget(self.find)
        lay.addWidget(QLabel(tr("Orden de dibujo")))
        self.tree = _Tree(self)
        self.tree.itemChanged.connect(self._checked)
        self.tree.currentItemChanged.connect(self._current)
        self.tree.itemDoubleClicked.connect(self._double)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemCollapsed.connect(lambda i: None if self.loading else self.closed.add(i.data(0, _ROLE)))
        self.tree.itemExpanded.connect(lambda i: None if self.loading else self.closed.discard(i.data(0, _ROLE)))
        lay.addWidget(self.tree, 1)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(60)
        self.timer.timeout.connect(self.refresh)

    def _current(self, *_):
        """La capa elegida aquí es también la activa de QGIS: «Identificar» contesta sobre ella, igual que en el mapa."""
        if self.loading:
            return
        key = self.current()
        layer = self.page.layer(key) if key else None
        if layer is not None:
            self.page.book.iface.setActiveLayer(layer)
        self.page.picked(key)

    def later(self, *_):
        self.timer.start()

    def current(self):
        """El id de la capa elegida."""
        item = self.tree.currentItem()
        key = str(item.data(0, _ROLE) or "") if item is not None else ""
        return key[6:] if key.startswith("layer:") else ""

    # ------------------------------------------------------ contenido
    def _node(self, parent, text, key, drawing=None, bold=False, check=None, flags=()):
        item = QTreeWidgetItem(parent, [text])
        item.setData(0, _ROLE, key)
        item.setToolTip(0, text)
        if isinstance(drawing, str):
            item.setIcon(0, icon(drawing, self.t["text_chip"], self.t["accent_text"]))
        elif drawing is not None:
            item.setIcon(0, drawing)
        if bold:
            font = item.font(0)
            font.setBold(True)
            item.setFont(0, font)
        keep = [qenum(Qt, "ItemFlag", "ItemIsEnabled"), qenum(Qt, "ItemFlag", "ItemIsSelectable")] + [qenum(Qt, "ItemFlag", f) for f in flags]
        if check is not None:
            keep.append(qenum(Qt, "ItemFlag", "ItemIsUserCheckable"))
        total = keep[0]
        for f in keep[1:]:
            total |= f
        item.setFlags(total)
        if check is not None:
            item.setCheckState(0, _ON if check else _OFF)
        return item

    def refresh(self):
        from qgis.core import QgsIconUtils
        state = self.page.state()
        if state is None:
            return
        keep, self.loading = self.current(), True
        try:
            self.tree.clear()
            root = self._node(self.tree, state["name"], "scene", "escena", bold=True)
            up = self._node(root, tr("Capas 3D"), "g3", bold=True, flags=("ItemIsDropEnabled",))
            flat = self._node(root, tr("Capas 2D"), "g2", bold=True, flags=("ItemIsDropEnabled",))
            for layer, on in state["layers"]:
                item = self._node(up if is_3d(layer) else flat, layer.name(), "layer:" + layer.id(), QgsIconUtils.iconForLayer(layer), check=on,
                                  flags=("ItemIsDragEnabled",) if hasattr(layer, "renderer3D") else ())
                if layer.id() == keep:
                    self.tree.setCurrentItem(item)
            ground = self._node(self._node(root, tr("Superficies de elevación"), "ge", bold=True), tr("Suelo"), "ground", "suelo")
            if state["dem"]:
                self._node(ground, state["dem"], "dem")
                self._node(ground, tr("Paredes"), "walls", check=state["walls"])
            self.tree.expandAll()
            it = [self.tree.topLevelItem(0)]
            while it:
                node = it.pop()
                it += [node.child(i) for i in range(node.childCount())]
                if node.data(0, _ROLE) in self.closed:
                    node.setExpanded(False)
        finally:
            self.loading = False
        self._filter(self.find.text())
        self.page.picked(self.current())

    def _filter(self, text):
        from ..core.text import normalize
        want = normalize(text)

        def walk(item):
            inside = [walk(item.child(i)) for i in range(item.childCount())]
            leaf = str(item.data(0, _ROLE) or "").startswith("layer:")
            show = not want or any(inside) or leaf and want in normalize(item.text(0))
            item.setHidden(not show)
            return show
        for i in range(self.tree.topLevelItemCount()):
            walk(self.tree.topLevelItem(i))

    # ------------------------------------------------------ acciones
    def _checked(self, item, _col):
        if self.loading:
            return
        key, on = str(item.data(0, _ROLE) or ""), item.checkState(0) == _ON
        if key == "walls":
            self.page.book.change(self.page.scene_id, walls=on)
        elif key.startswith("layer:"):
            self.page.show_layer(key[6:], on)

    def _double(self, item, _col):
        key = str(item.data(0, _ROLE) or "")
        if key.startswith("layer:"):
            self.page.symbology(key[6:])
        elif key in ("ground", "dem"):
            self.page.new_zone()

    def _menu(self, pos):
        item = self.tree.itemAt(pos)
        key = str(item.data(0, _ROLE) or "") if item is not None else ""
        menu, page = QMenu(self), self.page
        if key.startswith("layer:"):
            lid = key[6:]
            layer = page.layer(lid)
            if layer is None:
                return
            vector = hasattr(layer, "renderer3D")
            menu.addAction(tr("Acercar a la capa")).triggered.connect(lambda *_: page.zoom_layer(lid))
            if vector:
                up = is_3d(layer)
                menu.addAction(tr("Pasar a Capas 2D") if up else tr("Pasar a Capas 3D")).triggered.connect(lambda *_: page.lift(lid, not up))
                menu.addAction(tr("Simbología 3D")).triggered.connect(lambda *_: page.symbology(lid))
                menu.addAction(tr("Tabla de atributos")).triggered.connect(lambda *_: page.book.iface.showAttributeTable(layer))
            menu.addAction(tr("Propiedades")).triggered.connect(lambda *_: page.book.iface.showLayerProperties(layer))
        elif key in ("ground", "dem"):
            menu.addAction(tr("Cambiar la zona o el terreno…")).triggered.connect(lambda *_: page.new_zone())
        elif key == "scene":
            menu.addAction(tr("Renombrar")).triggered.connect(lambda *_: page.book.manager().catalog_rename("scene:" + page.scene_id))
            menu.addAction(tr("Ver la escena completa")).triggered.connect(lambda *_: page.act("todo"))
        elif key in ("g2", "g3"):
            menu.addAction(tr("Agregar datos…")).triggered.connect(lambda *_: page.add_data())
        else:
            return
        run = getattr(menu, "exec", None) or menu.exec_
        run(self.tree.viewport().mapToGlobal(pos))
