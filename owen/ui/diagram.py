"""Diagrama de Owen: panel junto al mapa donde cada paso es una caja que se puede ver, cambiar, conectar y volver a ejecutar.

Se dibuja solo mientras el chat trabaja (core/diagram.LIVE). Ejecutar pasa siempre por el chat (`ChatDock.run_diagram`): mismas
revisiones, mismo avance y mismo botón de detener. Guardar usa los procedimientos y, si se quiere, el Modelador de QGIS.
"""

import json
from datetime import date

from qgis.PyQt.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QDockWidget, QFileDialog, QFrame, QGraphicsPathItem, QGraphicsScene,
                                 QGraphicsView, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox,
                                 QPushButton, QScrollArea, QSplitter, QToolButton, QVBoxLayout, QWidget)

from ..core import diagram as D, procedures as P
from ..core.i18n import tr, translate_text
from ..core.text import normalize
from ..tools import diagram_fields as F
from ..tools.registry import ToolError
from . import icons, theme
from .diagram_items import BRANCHES, BandItem, EdgeItem, PillItem, StepItem, curve, font, mix, title_of, tool_icon, STATE_TEXT

ROLE = Qt.ItemDataRole.UserRole
D.NAME[0] = title_of
AUTO = "\x00auto"          # «lo decide Owen»: el dato no se escribe


def _run_menu(menu, pos):
    return (getattr(menu, "exec", None) or menu.exec_)(pos)


class DiagramView(QGraphicsView):
    """El lienzo: rueda = acercar, arrastrar el fondo = mover, jalar el punto de una caja = conectar."""

    chosen = pyqtSignal()

    def __init__(self, panel):
        super().__init__()
        self.panel, self.t, self.spin = panel, panel.t, 0
        self.scene_ = QGraphicsScene(self)
        self.setScene(self.scene_)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setBackgroundBrush(QColor(self.t["bg_base"]))
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.nodes, self.link, self.follow, self.pressed, self.stale = {}, None, True, False, False
        self.moved = {}
        self.scene_.selectionChanged.connect(self.chosen)
        self.clock = QTimer(self)
        self.clock.setInterval(60)
        self.clock.timeout.connect(self._spin)

    # ------------------------------------------------------------ dibujar
    def layer_name(self, lid):
        from ..core import maps
        layer = self.panel.tools.project.mapLayer(lid) or maps.any_layer(lid)
        return layer.name() if layer is not None else None

    def redraw(self):
        if self.pressed or self.link:             # a media jalada no se cambia el dibujo bajo el ratón
            self.stale = True
            return
        self.stale = False
        live, reg = self.panel.live, self.panel.tools.registry
        keep = {self.key_of(i) for i in self.scene_.selectedItems()}
        try:
            graph = live.graph(lambda b: F.missing(reg, b), F.makes)
        except D.DiagramError as exc:
            self.panel.say(translate_text(str(exc)), True)
            return
        self.scene_.blockSignals(True)
        self.scene_.clear()
        self.nodes = {}
        colors = BRANCHES[self.t["dark"]]
        tint = {turn["id"]: colors[turn["id"] % len(colors) - 1] for turn in live.turns}
        for band in graph["bands"]:
            self.scene_.addItem(BandItem(band, self.t, tint[band["id"]]))
        for key, node in graph["nodes"].items():
            item = (StepItem if node["type"] == "step" else PillItem)(node, self, tint[node["turn"]])
            self.nodes[key] = item
            self.scene_.addItem(item)
        for a, b, path in graph["edges"]:
            dashed = graph["nodes"][a]["type"] == "hole" or getattr(self.nodes[b], "dashed", False)
            edge = EdgeItem(self.nodes[a], self.nodes[b], path if graph["nodes"][a]["type"] != "hole" else None, tint[graph["nodes"][b]["turn"]],
                            self.t, dashed)
            self.scene_.addItem(edge)
        for item in self.scene_.items():
            if self.key_of(item) in keep and self.key_of(item):
                item.setSelected(True)
        self.scene_.blockSignals(False)
        box = self.scene_.itemsBoundingRect()
        self.scene_.setSceneRect(box.adjusted(-400, -300, 400, 300))
        running = any(b["state"] == "run" for b in live.boxes)
        self.clock.start() if running else self.clock.stop()
        if self.follow:
            self.fit()
        self.chosen.emit()

    @staticmethod
    def key_of(item):
        if isinstance(item, EdgeItem):
            return "%s>%s" % (item.a.node["key"], item.b.node["key"])
        return item.node["key"] if hasattr(item, "node") else ""

    def _spin(self):
        self.spin = (self.spin + 20) % 360
        for item in self.nodes.values():
            if isinstance(item, StepItem) and item.box["state"] == "run":
                item.update()

    def fit(self):
        """Todo a la vista; si no cabe con letra legible, lo último que se hizo."""
        bands = [i.r for i in self.scene_.items() if isinstance(i, BandItem)]
        if not bands or self.viewport().width() < 50:
            return
        whole = bands[0]
        for r in bands[1:]:
            whole = whole.united(r)
        size = self.viewport().size()

        def scale(r):
            return min(size.width() / (r.width() + 40.0), size.height() / (r.height() + 30.0))
        target = whole
        chosen = next((i for i in self.scene_.selectedItems() if isinstance(i, StepItem)), None)
        if scale(whole) < 0.7:
            target = max(bands, key=lambda r: r.y())
            if chosen is not None:
                target = next((r for r in bands if r.contains(chosen.pos())), target)
        k = max(0.62, min(1.1, scale(target)))
        self.resetTransform()
        self.scale(k, k)
        if target.height() * k > size.height() or target.width() * k > size.width():      # no cabe: esquina del último paso
            last = chosen or (self.nodes.get("b%d" % self.panel.live.boxes[-1]["id"]) if self.panel.live.boxes else None)
            if last is not None:
                self.centerOn(last)
                return
        self.centerOn(target.center())

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        if self.follow:
            self.fit()

    def drawForeground(self, p, _rect):  # noqa: N802
        if self.panel.live.boxes:
            return
        t, c = self.t, QPointF(self.viewport().rect().center())
        p.save()
        p.resetTransform()
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(mix(t["bg_base"], t["accent"], 0.14))
        p.drawRoundedRect(QRectF(c.x() - 29, c.y() - 84, 58, 58), 16, 16)
        icons.mindmap_icon(t["accent_text"], 30).paint(p, QRectF(c.x() - 15, c.y() - 70, 30, 30).toRect())
        center = int(getattr(Qt.AlignmentFlag.AlignHCenter, "value", Qt.AlignmentFlag.AlignHCenter)) | int(
            getattr(Qt.TextFlag.TextWordWrap, "value", Qt.TextFlag.TextWordWrap))
        wide = min(560.0, self.viewport().width() - 40.0)
        p.setFont(font(15, True))
        p.setPen(QColor(t["text_primary"]))
        p.drawText(QRectF(c.x() - wide / 2, c.y() - 12, wide, 22), center, tr("Aquí se dibujan tus pasos"))
        p.setFont(font(12))
        p.setPen(QColor(t["text_secondary"]))
        p.drawText(QRectF(c.x() - wide / 2, c.y() + 14, wide, 60), center, tr(
            "Pide algo a Owen y cada paso aparecerá como una caja. También puedes armarlo tú con «Agregar paso» o abrir uno guardado."))
        p.restore()

    def drawBackground(self, p, rect):  # noqa: N802
        """Puntos suaves, como papel de cuadrícula: ayudan a acomodar y a notar que el lienzo se mueve."""
        super().drawBackground(p, rect)
        if not self.panel.live.boxes or self.transform().m11() < 0.45:
            return
        step = 24
        pen = QPen(mix(self.t["bg_base"], self.t["text_secondary"], 0.22), 1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        x0, y0 = int(rect.left() // step) * step, int(rect.top() // step) * step
        p.drawPoints(QPolygonF([QPointF(x, y) for x in range(x0, int(rect.right()) + step, step) for y in range(y0, int(rect.bottom()) + step, step)]))

    # ------------------------------------------------------------ ratón y teclado
    def wheelEvent(self, event):  # noqa: N802
        k = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        now = self.transform().m11() * k
        if 0.2 <= now <= 2.5:
            self.follow = False
            self.scale(k, k)

    def mousePressEvent(self, event):  # noqa: N802
        self.pressed = True
        self.moved = {k: QPointF(i.pos()) for k, i in self.nodes.items()}
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):  # noqa: N802
        if self.link:
            at = self.mapToScene(event.pos())
            self.link[1].setPath(curve(self.link[0].right(), at))
            over = self.step_at(at)
            for item in self.nodes.values():
                want = item is over and item is not self.link[0]
                if item.target != want:
                    item.target = want
                    item.update()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):  # noqa: N802
        link, self.link = self.link, None
        super().mouseReleaseEvent(event)
        self.pressed = False
        if link:
            at = self.mapToScene(event.pos())
            self.scene_.removeItem(link[1])
            self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
            over = self.step_at(at)
            for item in self.nodes.values():
                item.target = False
                item.update()
            if over is not None and over is not link[0]:
                self.panel.connect_nodes(link[0].node, over.node, event.globalPos() if hasattr(event, "globalPos") else event.globalPosition().toPoint())
            elif over is None and (at - link[0].right()).manhattanLength() > 40:
                self.panel.add_step(link[0].node, (at.x(), at.y() - D.Diagram.STEP_H / 2.0))
        else:
            for k, i in self.nodes.items():
                if k in self.moved and (i.pos() - self.moved[k]).manhattanLength() > 2:
                    self.panel.live.pos[k] = (i.pos().x(), i.pos().y())
                    self.follow = False
                    self.stale = True
        if self.stale:
            QTimer.singleShot(0, self.redraw)

    def step_at(self, at):
        return next((i for i in self.scene_.items(at) if isinstance(i, StepItem)), None)

    def start_link(self, item):
        path = QGraphicsPathItem(curve(item.right(), item.right()))
        pen = QPen(QColor(self.t["accent"]), 2.4)
        pen.setStyle(Qt.PenStyle.DashLine)
        path.setPen(pen)
        path.setZValue(5)
        self.scene_.addItem(path)
        self.link = (item, path)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)

    def mouseDoubleClickEvent(self, event):  # noqa: N802
        item = self.itemAt(event.pos())
        if isinstance(item, PillItem):
            self.panel.show_layer(item.node)
        elif item is None or isinstance(item, BandItem):
            self.panel.add_step(None, None)
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event):  # noqa: N802
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.panel.delete_chosen()
        elif event.key() == Qt.Key.Key_Z and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.panel.undo()
        elif event.key() == Qt.Key.Key_A and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            for i in self.nodes.values():
                i.setSelected(isinstance(i, StepItem))
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):  # noqa: N802
        item = self.itemAt(event.pos())
        if isinstance(item, (StepItem, PillItem, EdgeItem)):
            if not item.isSelected():
                self.scene_.clearSelection()
                item.setSelected(True)
            self.panel.item_menu(item, event.globalPos())


class Inspector(QScrollArea):
    """Los datos de la caja elegida. Cada cambio se guarda al momento y la caja queda «por ejecutar»."""

    def __init__(self, panel):
        super().__init__()
        self.panel, self.t = panel, panel.t
        self.shown = None
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMinimumWidth(270)

    def _note(self, text, style="", wrap=True):
        label = QLabel(text)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(wrap)
        label.setStyleSheet(style)
        return label

    def show_box(self, box):
        """Muestra una caja. Si es la misma y no cambió, no se rehace (se perdería el cursor)."""
        sign = json.dumps([box["id"], box["args"], box["state"], box["error"], len(box["made"]), sorted(
            layer.id() + layer.name() for layer in self.panel.layers())], ensure_ascii=False, default=str) if box else None
        if sign == self.shown:
            return
        old = self.verticalScrollBar().value() if box and self.shown and json.loads(self.shown)[0] == box["id"] else 0
        self.shown = sign
        self.setVisible(box is not None)
        page = QWidget()
        page.setObjectName("owenForm")
        lay = QVBoxLayout(page)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(8)
        if box:
            self._fill(lay, box)
        lay.addStretch(1)
        self.setWidget(page)
        QTimer.singleShot(0, lambda: self.verticalScrollBar().setValue(old))

    def _fill(self, lay, box):
        t, reg = self.t, self.panel.tools.registry
        head = QHBoxLayout()
        head.setSpacing(10)
        tile = QLabel()
        tile.setFixedSize(36, 36)
        tile.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tile.setStyleSheet("background: %s; border-radius: 9px;" % t["accent_soft"])
        tile.setPixmap(tool_icon(box["tool"])(t["accent_text"], 19).pixmap(19, 19))
        words = QVBoxLayout()
        words.setSpacing(1)
        words.addWidget(self._note(title_of(box), "font-weight: 600; font-size: 14px;"))
        tone = {"ok": "accent_text", "run": "accent_text", "error": "danger", "warn": "warning", "changed": "warning"}.get(box["state"], "text_secondary")
        words.addWidget(self._note(tr(STATE_TEXT[box["state"]]), "color: %s; font-size: 11px;" % t[tone]))
        head.addWidget(tile, 0, Qt.AlignmentFlag.AlignTop)
        head.addLayout(words, 1)
        lay.addLayout(head)
        if box["error"]:
            color = t["danger"] if box["state"] == "error" else t["warning"]
            lay.addWidget(self._note(translate_text(box["error"])[:700], "color: %s; font-size: 11px;" % color))
        if D.locked(box["tool"]):
            lay.addWidget(self._note(tr("Este paso lleva código, SQL o borra datos. Se ve aquí, pero sólo se repite pidiéndolo en el chat."),
                                     theme.muted(t)))
            return
        rows = F.fields(reg, box)
        first = [r for r in rows if not r["advanced"]]
        self._form(lay, box, first)
        rest = [r for r in rows if r["advanced"]]
        if rest:
            more = QToolButton()
            theme.set_class(more, "ghost")
            more.setText(tr("Más opciones (%d)") % len(rest))
            holder = QWidget()
            inner = QVBoxLayout(holder)
            inner.setContentsMargins(0, 0, 0, 0)
            holder.hide()

            def open_(_=False):
                if not inner.count():
                    self._form(inner, box, rest)
                holder.setVisible(holder.isHidden())
            more.clicked.connect(open_)
            lay.addWidget(more)
            lay.addWidget(holder)
        self.error = self._note("", "color: %s; font-size: 11px;" % t["danger"])
        self.error.hide()
        lay.addWidget(self.error)
        go = QPushButton(" " + tr("Ejecutar desde aquí"))
        theme.set_class(go, "secondary")
        go.setIcon(icons.play_icon(t["accent_text"], 14))
        go.setToolTip(tr("Este paso y los que usan su resultado"))
        go.setEnabled(not self.panel.busy())
        go.clicked.connect(lambda: self.panel.run_from([box["id"]]))
        lay.addWidget(go)

    def _form(self, lay, box, rows):
        for r in rows:
            value = D.get_in(box["args"], r["path"])
            label = self._note(r["label"] + (" *" if r["required"] else ""), theme.muted(self.t, 11))
            label.setToolTip(r["help"])
            field = getattr(self, "_" + r["kind"], self._line)(box, r, value)
            if r["kind"] != "bool":
                lay.addWidget(label)
                label.setBuddy(field)
            field.setToolTip(r["help"])
            field.setAccessibleName(r["label"])
            lay.addWidget(field)

    def _put(self, box, row, value, info=None):
        """Guarda el dato. Si no sirve, lo dice y no cambia nada."""
        try:
            value = F.coerce(self.panel.tools.registry, box, row["path"], value)
            self.panel.live.set(box["id"], row["path"], value, info)
            self.error.hide()
        except (ToolError, D.DiagramError) as exc:
            self.error.setText(translate_text(str(exc)))
            self.error.show()

    # ------------------------------------------------------------ un control por tipo de dato
    def _line(self, box, r, value):
        w = QLineEdit("" if value is None else P.show(value) if isinstance(value, (list, str)) else str(value))
        if r["default"] not in (None, "", []):
            w.setPlaceholderText(P.show(r["default"]) if isinstance(r["default"], (list, str)) else str(r["default"]))
        elif len(r["help"]) < 60 and normalize(r["help"]) != normalize(r["label"]):
            w.setPlaceholderText(r["help"])

        def save():
            text = w.text().strip()
            if text != ("" if value is None else P.show(value) if isinstance(value, (list, str)) else str(value)):
                self._put(box, r, text or None)
        w.editingFinished.connect(save)
        return w

    _number = _text = _line

    def _list(self, box, r, value):
        w = self._line(box, r, value)
        w.editingFinished.disconnect()

        def save():
            items = [x.strip() for x in w.text().split(",") if x.strip()]
            if items != [str(v) for v in value or []]:
                self._put(box, r, items or None)
        w.editingFinished.connect(save)
        return w

    def _json(self, box, r, value):
        w = QLineEdit("" if value is None else json.dumps(value, ensure_ascii=False, default=str))

        def save():
            text = w.text().strip()
            try:
                new = json.loads(text) if text else None
            except ValueError:
                self.error.setText(tr("«%s» no está bien escrito.") % r["label"])
                self.error.show()
                return
            if new != value:
                self._put(box, r, new)
        w.editingFinished.connect(save)
        return w

    def _bool(self, box, r, value):
        w = QCheckBox(r["label"])
        w.setChecked(bool(r["default"] if value is None else value))
        w.toggled.connect(lambda on: self._put(box, r, on))
        return w

    def _enum(self, box, r, value):
        w = self._combo()
        if not r["required"] and value is None:
            text = next((label for v, label in r["options"] if v == r["default"]), None)
            w.addItem(tr("Automático") + (": " + tr(text) if text else ""), AUTO)
        for v, label in r["options"]:
            w.addItem(tr(label), v)
        if value is not None:
            w.setCurrentIndex(max(0, next((i for i in range(w.count()) if w.itemData(i) == value), 0)))
        w.activated.connect(lambda _i: self._put(box, r, None if w.currentData() == AUTO else w.currentData()))
        return w

    def _combo(self):
        w = QComboBox()
        w.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        w.setMinimumContentsLength(8)
        w.wheelEvent = lambda e: e.ignore()             # la rueda mueve el formulario, no cambia el dato
        return w

    def choices(self, box, r):
        """[(texto, valor, ficha)]: capas del proyecto que sirven y resultados de otras cajas."""
        live, out = self.panel.live, []
        for info in self.panel.infos():
            if not r.get("accepts") or info["kind"] in r["accepts"]:
                out.append((info["name"], info["id"], info))
        after = live.descendants([box["id"]]) | {box["id"]}
        for b in live.boxes:
            if b["id"] in after:
                continue
            for k in range(1, max(len(b["made"]), 1 if F.makes(b) or b["made"] else 0) + 1):
                m = b["made"][k - 1] if k <= len(b["made"]) else None
                if m and r.get("accepts") and m["kind"] and m["kind"] not in r["accepts"]:
                    continue
                out.append(("↳ %s%s" % (title_of(b), " · " + m["name"] if m else ""), D.ref(b["id"], k), None))
        made = {m["id"] for b in live.boxes for m in b["made"]}
        return [c for c in out if c[1] not in made]      # el resultado de una caja se elige por su caja: así se actualiza solo

    def _layer(self, box, r, value):
        w = self._combo()
        w.addItem(tr("Elige una capa") if r["required"] else tr("Ninguna"), "")
        rows = self.choices(box, r)
        if value and value not in [c[1] for c in rows]:
            rows.insert(0, ((box["inputs"].get(value) or {}).get("name", value), value, None))
        for text, v, _info in rows:
            w.addItem(text, v)
            if v == value:
                w.setCurrentIndex(w.count() - 1)
        w.activated.connect(lambda i: self._put(box, r, w.currentData() or ("" if r["required"] else None), rows[i - 1][2] if i else None))
        return w

    def _layers(self, box, r, value):
        w = QListWidget()
        rows = self.choices(box, r)
        now = value if isinstance(value, list) else [value] if value else []
        for text, v, info in rows:
            item = QListWidgetItem(text, w)
            item.setData(ROLE, v)
            item.setCheckState(Qt.CheckState.Checked if v in now else Qt.CheckState.Unchecked)
        w.setFixedHeight(min(5, max(2, len(rows))) * 28 + 12)

        def save(_item):
            on = [c for i, c in enumerate(rows) if w.item(i).checkState() == Qt.CheckState.Checked]
            QTimer.singleShot(0, lambda: self._put(box, r, [c[1] for c in on] or None, [c[2] for c in on if c[2]]))
        w.itemChanged.connect(save)
        return w

    def _field(self, box, r, value):
        w = self._combo()
        w.setEditable(True)
        names = self.panel.field_names(box, D.get_in(box["args"], r["of"]) if r.get("of") else None)
        w.addItems(([""] if not r["required"] else []) + names)
        shown = P.show(value) if isinstance(value, list) else str(value or "")
        w.setEditText(shown)

        def save(*_a):
            text = w.currentText().strip()
            if text != shown:
                self._put(box, r, text or None)
        w.activated.connect(save)
        w.lineEdit().editingFinished.connect(save)
        return w


class StepPicker(QFrame):
    """Lista con buscador para agregar un paso: las herramientas de Owen y los algoritmos de QGIS."""

    picked = pyqtSignal(str, object)
    _CACHE = {}

    def __init__(self, panel):
        super().__init__(panel, Qt.WindowType.Popup)
        t = panel.t
        self.setObjectName("owenPicker")
        self.setStyleSheet("QFrame#owenPicker { background-color: %s; border: 1px solid %s; }" % (t["bg_surface"], t["border_strong"]) + theme.base_qss(t)
                           + "QListWidget { background: transparent; border: none; outline: 0; color: %s; } QListWidget::item { padding: 5px 6px; "
                             "border-radius: 6px; } QListWidget::item:selected { background-color: %s; color: %s; }" % (
                                 t["text_primary"], t["accent_soft"], t["accent_text"]))
        self.tone = (t["accent_text"], t["text_secondary"])          # verde: herramientas de Owen; gris: algoritmos de QGIS
        self.resize(420, 400)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        self.find = QLineEdit()
        self.find.setPlaceholderText(tr("Buscar un paso: buffer, recortar, pendiente…"))
        self.find.textChanged.connect(self._filter)
        self.find.returnPressed.connect(lambda: self._take(self.list.currentItem()))
        self.find.installEventFilter(self)
        lay.addWidget(self.find)
        self.list = QListWidget()
        self.list.setIconSize(QSize(20, 20))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.itemClicked.connect(self._take)
        lay.addWidget(self.list, 1)
        if "rows" not in self._CACHE:
            self._CACHE["rows"] = [(r, normalize(r[0]), normalize("%s %s %s" % (r[0], r[1], r[2]))) for r in F.catalog(panel.tools.registry)]
        self._filter("")
        self.find.setFocus()

    def eventFilter(self, _obj, event):  # noqa: N802
        if event.type() == event.Type.KeyPress and event.key() in (Qt.Key.Key_Down, Qt.Key.Key_Up):
            step = 1 if event.key() == Qt.Key.Key_Down else -1
            self.list.setCurrentRow(max(0, min(self.list.count() - 1, self.list.currentRow() + step)))
            return True
        return False

    def _filter(self, text):
        words = normalize(text).split()
        hits = [(0 if words and (name.startswith(words[0]) or row[2] != "run_processing" and words[0] in name) else
                 1 if words and all(w in name for w in words) else 2, i, row)
                for i, (row, name, hay) in enumerate(self._CACHE["rows"]) if all(w in hay for w in words)]
        self.list.clear()
        for _rank, _i, (title, hint, tool, args) in sorted(hits, key=lambda h: h[:2])[:80]:
            item = QListWidgetItem("%s\n%s" % (title, tr("QGIS") + " · " + hint if tool == "run_processing" else hint.split(".")[0][:90]), self.list)
            item.setIcon(tool_icon(args.get("algorithm") or tool)(self.tone[tool == "run_processing"], 20))
            item.setToolTip(hint)
            item.setData(ROLE, (tool, args))
        self.list.setCurrentRow(0)

    def _take(self, item):
        if item is not None:
            tool, args = item.data(ROLE)
            self.close()
            self.picked.emit(tool, args)


class DiagramPanel(QWidget):
    def __init__(self, chat):
        super().__init__()
        self.chat, self.tools, self.live = chat, chat.tools, D.LIVE
        t = self.t = theme.tokens(chat)
        self.setObjectName("owenDiagram")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setStyleSheet(theme.base_qss(t) + "QWidget#owenDiagram, QWidget#owenForm, QWidget#owenDiagram QScrollArea { background-color: %s; color: %s; }"
                           "QWidget#owenDiagram QLabel, QWidget#owenDiagram QListWidget { color: %s; }"
                           "QWidget#owenDiagram QListWidget { background-color: %s; border: 1px solid %s; border-radius: 8px; }"
                           "QSplitter::handle { background-color: %s; }" % (t["bg_base"], t["text_primary"], t["text_primary"], t["bg_field"],
                                                                            t["border_subtle"], t["border_subtle"]))
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        bar = QHBoxLayout()
        bar.setContentsMargins(10, 7, 10, 7)
        bar.setSpacing(6)
        self.b_run = QPushButton()
        theme.set_class(self.b_run, "primary")
        self.b_run.clicked.connect(lambda _=False: self.run_main())
        bar.addWidget(self.b_run)
        self.b_which = self._tool(icons.chevron_down_icon, tr("Qué ejecutar"), None)
        menu = QMenu(self.b_which)
        self.a_all = menu.addAction(tr("Ejecutar todo"), lambda: self.run([b["id"] for b in self.live.boxes if not D.locked(b["tool"])]))
        self.a_from = menu.addAction(tr("Ejecutar desde la caja elegida"), lambda: self.run_from(self.chosen_boxes()))
        self.a_one = menu.addAction(tr("Ejecutar sólo la caja elegida"), lambda: self.run(self.chosen_boxes()))
        menu.addSeparator()
        self.a_replace = menu.addAction(tr("Sustituir los resultados anteriores"))
        self.a_replace.setCheckable(True)
        self.a_replace.setToolTip(tr("Al terminar quita del proyecto las capas que esas cajas dieron antes. Se puede deshacer."))
        menu.setToolTipsVisible(True)
        menu.aboutToShow.connect(self._menu_state)
        self.b_which.setMenu(menu)
        self.b_which.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_which.setStyleSheet("QToolButton::menu-indicator { image: none; }")
        bar.addWidget(self.b_which)
        self.b_add = theme.outline(QPushButton(tr("Agregar paso")), icons.plus_icon, t)
        self.b_add.clicked.connect(lambda: self.add_step(None, None))
        bar.addWidget(self.b_add)
        self.b_undo = self._tool(icons.undo_icon, tr("Deshacer el último cambio del diagrama (Ctrl+Z)"), self.undo)
        bar.addWidget(self.b_undo)
        bar.addWidget(self._tool(icons.fit_icon, tr("Ordenar y ver todo"), self.tidy))
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setStyleSheet(theme.muted(t, 11))
        self.status.setMinimumWidth(10)
        bar.addWidget(self.status, 1)
        self.b_open = theme.outline(QPushButton(tr("Abrir")), icons.folder_icon, t)
        self.b_open.clicked.connect(self.open_menu)
        bar.addWidget(self.b_open)
        self.b_save = theme.outline(QPushButton(tr("Guardar")), icons.bookmark_icon, t)
        self.b_save.setToolTip(tr("Guárdalo con nombre para abrirlo en otro proyecto o con otras capas. En este proyecto se guarda solo, junto con él."))
        self.b_save.clicked.connect(self.save)
        bar.addWidget(self.b_save)
        self.b_more = self._tool(None, tr("Más"), None)
        self.b_more.setText("⋯")
        more = QMenu(self.b_more)
        more.addAction(icons.page_icon(t["text_secondary"], 16), tr("Guardar como imagen…"), self.export_image)
        more.addAction(icons.flow_icon(t["text_secondary"], 16), tr("Abrir en el Modelador de QGIS…"), self.to_modeler)
        more.addSeparator()
        more.addAction(icons.trash_icon(t["text_secondary"], 16), tr("Vaciar el diagrama"), self.live.clear)
        self.b_more.setMenu(more)
        self.b_more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.b_more.setStyleSheet("QToolButton::menu-indicator { image: none; }")
        bar.addWidget(self.b_more)
        root.addLayout(bar)
        line = QFrame()
        line.setProperty("class", "divider")
        root.addWidget(line)
        self.split = QSplitter(Qt.Orientation.Horizontal)
        self.split.setHandleWidth(1)
        self.view = DiagramView(self)
        self.form = Inspector(self)
        self.split.addWidget(self.view)
        self.split.addWidget(self.form)
        self.split.setStretchFactor(0, 1)
        self.split.setStretchFactor(1, 0)
        self.split.setSizes([900, 290])
        self.form.hide()
        root.addWidget(self.split, 1)
        self.view.chosen.connect(self._selection)
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.setInterval(40)
        self._wait.timeout.connect(self.refresh)
        self._seen = None
        self.live.listeners.append(self._later)
        project = self.tools.project
        for name in ("layersAdded", "layersRemoved"):
            getattr(project, name).connect(self._later)
        self.refresh()

    def _tool(self, icon, tip, slot):
        b = QToolButton()
        theme.set_class(b, "ghost")
        if icon:
            b.setIcon(icon(self.t["text_secondary"], 18, self.t["text_primary"]))
            b.setIconSize(QSize(18, 18))
        b.setToolTip(tip)
        b.setAccessibleName(tip)
        if slot:
            b.clicked.connect(lambda _=False: slot())
        return b

    def detach(self):
        """Antes de destruir el panel: deja de escuchar."""
        self._wait.stop()
        self.view.clock.stop()
        if self._later in self.live.listeners:
            self.live.listeners.remove(self._later)
        for name in ("layersAdded", "layersRemoved"):
            try:
                getattr(self.tools.project, name).disconnect(self._later)
            except (TypeError, RuntimeError):
                pass

    def _later(self, *_a):
        last = self.live._undo[-1] if self.live._undo else None
        if last is not None and last is not self._seen:      # un cambio a mano: QGIS preguntará si se guarda el proyecto
            self._seen = last
            self.tools.project.setDirty(True)
        if not self._wait.isActive():
            self._wait.start()

    # ------------------------------------------------------------ estado
    def refresh(self):
        if not self.isVisible() and self.view.nodes:
            self.view.stale = True
            return
        self.view.redraw()
        dirty, t = len(self.live.dirty()), self.t
        self.b_run.setText(" " + (tr("Ejecutar cambios (%d)") % dirty if dirty else tr("Ejecutar todo")))
        self.b_run.setIcon(icons.play_icon(t["on_accent"], 14))
        self.b_run.setEnabled(bool(self.live.boxes) and not self.busy())
        self.b_which.setEnabled(bool(self.live.boxes) and not self.busy())
        self.b_save.setEnabled(bool(self.live.boxes))
        self.b_undo.setEnabled(self.live.can_undo())

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._later()

    def busy(self):
        return bool(self.chat.busy)

    def say(self, text, bad=False):
        self.status.setText(text)
        self.status.setToolTip(text)
        self.status.setStyleSheet("color: %s; font-size: 11px;" % (self.t["danger"] if bad else self.t["text_secondary"]))

    def layers(self):
        from ..tools.qgis_tools import own_layers
        return sorted(own_layers(self.tools.project), key=lambda x: x.name().lower())

    def infos(self):
        from ..tools.procedure_tools import layer_info
        return [x for x in map(layer_info, self.layers()) if x]

    def info(self, lid):
        return next((x for x in self.infos() if x["id"] == lid), None)

    def field_names(self, box, ref):
        m = D.REF.match(ref) if isinstance(ref, str) else None
        if m:
            src = self.live.box(int(m[1]))
            k = int(m[2] or 0)
            ref = src["made"][k - 1]["id"] if src and 0 < k <= len(src["made"]) else None
            if ref is None and src:                  # aún no existe: suele llevar los campos de la capa de la que sale
                names = []
                for lid in src["inputs"]:
                    names += [n for n in (self.info(lid) or {}).get("fields", []) if n not in names]
                return names
        return (self.info(ref) or box["inputs"].get(ref) or {}).get("fields", [])

    def chosen_boxes(self):
        out = []
        for i in self.view.scene_.selectedItems():
            node = getattr(i, "node", None)
            if node:
                out.append(node["box"]["id"] if node["type"] == "step" else node.get("from") or node.get("for"))
        return [i for i in dict.fromkeys(out) if i]

    def _selection(self):
        items = self.view.scene_.selectedItems()
        node = getattr(items[0], "node", None) if len(items) == 1 else None
        box = None
        if node:
            box = node["box"] if node["type"] == "step" else self.live.box(node["for"]) if node["type"] == "hole" else None
        self.form.show_box(self.live.box(box["id"]) if box else None)

    def _menu_state(self):
        some = bool(self.chosen_boxes())
        self.a_from.setEnabled(some)
        self.a_one.setEnabled(some)

    # ------------------------------------------------------------ cambiar
    def undo(self):
        self.live.undo()

    def tidy(self):
        self.live.pos.clear()
        self.view.follow = True
        self.live.changed()

    def delete_chosen(self):
        items = self.view.scene_.selectedItems()
        boxes = [i.node["box"]["id"] for i in items if isinstance(i, StepItem)]
        if self.busy():
            self.say(tr("Espera a que Owen termine."), True)
        elif boxes:
            self.live.remove(boxes)
            self.say(tr("Quité %d cajas del diagrama. Tus capas siguen en el proyecto.") % len(boxes))
        else:
            for i in [i for i in items if isinstance(i, EdgeItem) and i.path is not None]:
                box = i.b.node["box"]
                self.live.set(box["id"], i.path, None if isinstance(i.path[-1], int) else "")

    def add_step(self, node, at):
        """Buscador de pasos. `node`: caja o capa de la que se jaló; se conecta sola a lo nuevo."""
        if node is None:
            chosen = self.view.scene_.selectedItems()
            node = getattr(chosen[0], "node", None) if len(chosen) == 1 else None
        self.picker = StepPicker(self)
        self.picker.picked.connect(lambda tool, args: self._added(tool, args, node, at))
        corner = self.view.mapToGlobal(self.view.mapFromScene(QPointF(*at))) if at else self.b_add.mapToGlobal(self.b_add.rect().bottomLeft())
        screen = self.screen().availableGeometry() if hasattr(self, "screen") else self.window().geometry()
        self.picker.move(max(screen.left(), min(corner.x(), screen.right() - 430)), max(screen.top(), min(corner.y() + 4, screen.bottom() - 410)))
        self.picker.show()

    def _added(self, tool, args, node, at):
        box_id = self.live.add(tool, args, tr("Tus pasos"), at)
        if node:
            slots = self._slots(node, self.live.box(box_id))
            if slots:
                self._connect(node, self.live.box(box_id), slots[0])
        self.view.redraw()
        self.view.scene_.clearSelection()
        item = self.view.nodes.get("b%d" % box_id)
        if item is not None:
            item.setSelected(True)
            self.view.ensureVisible(item, 40, 40)

    def _slots(self, node, box):
        """Datos de la caja que aceptan lo que se jaló; primero los que faltan."""
        if node["type"] == "layout":
            return [r for r in F.fields(self.tools.registry, box) if r["path"] == ("layout",)]
        kind = node.get("kind") or None
        rows = [r for r in F.fields(self.tools.registry, box) if r["kind"] in ("layer", "layers") and (not kind or not r.get("accepts")
                                                                                                         or kind in r["accepts"])]
        empty = [r for r in rows if D.get_in(box["args"], r["path"]) in (None, "", [])]
        return [r for r in empty if r["required"]] + [r for r in empty if not r["required"]] + [r for r in rows if r not in empty]

    def _connect(self, node, box, row):
        if node["type"] == "step":
            value, info = D.ref(node["box"]["id"], 1), None
        elif node.get("from"):
            value, info = D.ref(node["from"], node["k"]), None
        else:
            value, info = node["layer"], self.info(node["layer"])
        if row["kind"] == "layers":
            now = D.get_in(box["args"], row["path"]) or []
            value = list(now) + [value] if value not in now else now
        try:
            self.live.set(box["id"], row["path"], value, info)
            self.say("")
        except D.DiagramError as exc:
            self.say(translate_text(str(exc)), True)

    def connect_nodes(self, node, target, where):
        box = self.live.box(target["box"]["id"])
        if D.locked(box["tool"]):
            self.say(tr("Ese paso sólo se cambia desde el chat."), True)
            return
        slots = self._slots(node, box)
        if not slots:
            self.say(tr("«%s» no usa ese tipo de capa.") % title_of(box), True)
            return
        waiting = [r for r in slots if r["required"] and D.get_in(box["args"], r["path"]) in (None, "", [])]
        if len(waiting) == 1 or len(slots) == 1:
            self._connect(node, box, (waiting or slots)[0])
            return
        menu = QMenu(self)
        for r in slots[:12]:
            menu.addAction(tr("Usar como: %s") % r["label"], lambda r=r: self._connect(node, box, r))
        _run_menu(menu, where)

    def item_menu(self, item, where):
        menu, t = QMenu(self), self.t
        ink = t["text_secondary"]
        idle = not self.busy()
        if isinstance(item, StepItem):
            box = item.box
            if not D.locked(box["tool"]):
                menu.addAction(icons.play_icon(ink, 16), tr("Ejecutar desde aquí"), lambda: self.run_from([box["id"]])).setEnabled(idle)
                menu.addAction(tr("Ejecutar sólo esta caja"), lambda: self.run([box["id"]])).setEnabled(idle)
                menu.addAction(icons.copy_icon(ink, 16), tr("Duplicar"), lambda: self.live.duplicate(box["id"]))
                menu.addSeparator()
            menu.addAction(icons.trash_icon(ink, 16), tr("Quitar del diagrama"), self.delete_chosen).setEnabled(idle)
        elif isinstance(item, EdgeItem) and item.path is not None:
            menu.addAction(icons.trash_icon(ink, 16), tr("Quitar la conexión"), self.delete_chosen).setEnabled(idle)
        elif isinstance(item, PillItem) and item.node["type"] == "layer" and item.node["layer"] and item.alive:
            menu.addAction(icons.eye_icon(ink, 16), tr("Ver en el mapa"), lambda: self.show_layer(item.node))
            menu.addAction(icons.plus_icon(ink, 16), tr("Agregar un paso con esta capa"), lambda: self.add_step(item.node, None))
        if menu.actions():
            _run_menu(menu, where)

    def show_layer(self, node):
        """Doble clic en una capa: la activa y acerca el mapa; en un layout, lo abre."""
        project = self.tools.project
        if node["type"] == "layout":
            layout = project.layoutManager().layoutByName(node["name"])
            if layout is not None and hasattr(self.tools.iface, "openLayoutDesigner"):
                self.tools.iface.openLayoutDesigner(layout)
            return
        layer = project.mapLayer(node.get("layer") or "")
        if layer is None:
            return
        tree = project.layerTreeRoot().findLayer(layer.id())
        if tree is not None:
            tree.setItemVisibilityCheckedParentRecursive(True)
        self.tools.iface.setActiveLayer(layer)
        self.tools._canvas_extent_for(layer, layer.extent())

    # ------------------------------------------------------------ ejecutar
    def run_main(self, everything=False, said=""):
        """Lo que falta o, si no falta nada, todo. `said`: lo que se escribió en el chat. Devuelve "" o por qué no empezó."""
        if not self.live.boxes:
            return tr("El diagrama está vacío. Agrega un paso o pídeme algo y aparecerá ahí.")
        return self.run((not everything and self.live.dirty()) or [b["id"] for b in self.live.boxes if not D.locked(b["tool"])], said)

    def run_from(self, boxes):
        if boxes:
            self.run(set(boxes) | {i for i in self.live.descendants(boxes) if not D.locked(self.live.box(i)["tool"])})

    def run(self, boxes, said=""):
        boxes = list(boxes)
        focus = self.focusWidget()
        if isinstance(focus, QLineEdit):
            focus.clearFocus()                   # guarda el dato que se estaba escribiendo
        for i in boxes:
            box = self.live.box(i)
            if box and F.missing(self.tools.registry, dict(box, state="new")):
                self.view.scene_.clearSelection()
                item = self.view.nodes.get("b%d" % i)
                if item is not None:
                    item.setSelected(True)
                    self.view.ensureVisible(item, 40, 40)
                problem = tr("A «%s» le falta una capa.") % title_of(box)
                self.say(problem, True)
                return problem
        title = said or tr("Ejecutar el diagrama (%d pasos)") % len(boxes) if said or len(boxes) != 1 else tr("Repetir «%s»") % title_of(self.live.box(boxes[0]))
        problem = self.chat.run_diagram(boxes, title, self.a_replace.isChecked(), bool(said))
        self.say(problem, bool(problem))
        self._later()
        return problem

    # ------------------------------------------------------------ guardar y abrir
    def save(self, name=""):
        """Guarda las cajas elegidas (o todas) con nombre. Devuelve qué pasó, para decirlo también en el chat."""
        from ..core import plugin_update
        from ..tools.procedure_tools import lean
        chosen = [i.node["box"]["id"] for i in self.view.scene_.selectedItems() if isinstance(i, StepItem)]
        boxes = chosen if len(chosen) > 1 else [b["id"] for b in self.live.boxes]
        if not boxes:
            return tr("El diagrama está vacío. Agrega un paso o pídeme algo y aparecerá ahí.")
        if not name:
            name, ok = QInputDialog.getText(self, "Owen", tr("Se guardan %d cajas. Nombre del diagrama:") % len(boxes),
                                            text=self.live.turns[0]["title"][:60] if self.live.turns else "")
            if not ok:
                return tr("No guardé el diagrama.")
        reg = self.tools.registry
        try:
            proc = P.build(lean(reg, self.live.records(self.info, boxes)), name, "", "", plugin_update.version(), date.today().isoformat())
            proc["grupos"] = self.live.groups(boxes)
            proc = P.check(proc, set(reg.names()))
            try:
                P.save(proc)
            except P.ProcedureError as exc:
                if not any(normalize(p["nombre"]) == normalize(proc["nombre"]) for _f, p in P.library()):
                    raise exc
                Y = QMessageBox.StandardButton
                if QMessageBox.question(self, "Owen", tr("Ya tienes un procedimiento con ese nombre. ¿Reemplazarlo?"), Y.Yes | Y.No, Y.No) != Y.Yes:
                    return tr("No guardé el diagrama.")
                P.save(proc, None, True)
        except (P.ProcedureError, D.DiagramError, OSError) as exc:
            self.say(translate_text(str(exc)), True)
            return translate_text(str(exc))
        done = tr("Guardé el diagrama «%s». Lo encuentras en Abrir, en cualquier proyecto.") % proc["nombre"]
        self.say(done)
        return done

    def open_menu(self):
        items = P.library()
        if not items:
            self.say(tr("Todavía no tienes diagramas guardados. Arma uno aquí y pulsa Guardar."))
            return
        menu = QMenu(self)
        for _path, p in items[:40]:
            menu.addAction(icons.mindmap_icon(self.t["text_secondary"], 16), "%s (%s)" % (p["nombre"], tr("%d pasos") % len(p["pasos"])), lambda p=p: self.open_procedure(p["nombre"]))
        _run_menu(menu, self.b_open.mapToGlobal(self.b_open.rect().bottomLeft()))

    def open_procedure(self, name):
        from ..core import plugin_update
        _path, proc = P.find(name)
        proc = P.check(proc, set(self.tools.registry.names()), plugin_update.version())
        infos, used = self.infos(), set()

        def match(e):
            fits = [x for x in infos if x["kind"] == e["clase"] and x["id"] not in used
                    and {normalize(c) for c in e["campos"]} <= {normalize(c) for c in x["fields"]}]
            same = [x for x in fits if normalize(x["name"]) == normalize(e["nombre"])]
            pick = same[0] if same else fits[0] if len(fits) == 1 else None
            if pick:
                used.add(pick["id"])
            return pick
        ids = self.live.load(proc, match)
        self.view.follow = True
        self.say(tr("Abrí «%s». Revisa las capas y pulsa Ejecutar.") % proc["nombre"])
        return ids

    def export_image(self):
        path, _f = QFileDialog.getSaveFileName(self, "Owen", "diagrama.png", "PNG (*.png)")
        if path:
            path = path if path.lower().endswith(".png") else path + ".png"
            done = tr("Guardé la imagen en %s.") % path if self.picture().save(path) else tr("No pude guardar la imagen en %s.") % path
            self.say(done)
            return done
        return tr("No guardé la imagen.")

    def picture(self, scale=2.0):
        self.view.scene_.clearSelection()
        area = self.view.scene_.itemsBoundingRect().adjusted(-16, -16, 16, 16)
        k = min(scale, 12000.0 / max(area.width(), area.height(), 1))
        image = QImage(max(1, int(area.width() * k)), max(1, int(area.height() * k)), QImage.Format.Format_ARGB32)
        image.fill(QColor(self.t["bg_base"]))
        p = QPainter(image)
        self.view.scene_.render(p, QRectF(image.rect()), area)
        p.end()
        return image

    def to_modeler(self):
        """Pasa los geoprocesos ya ejecutados a un modelo de QGIS (.model3) y lo abre en el Modelador."""
        boxes = self.live.order()
        flow = [e for b in boxes for e in b["flow"]]
        if not flow:
            self.say(tr("El Modelador de QGIS sólo admite geoprocesos ya ejecutados y aquí no hay ninguno."), True)
            return
        name, ok = QInputDialog.getText(self, "Owen", tr("Nombre del modelo:"), text=tr("Flujo de Owen"))
        if not ok or not name.strip():
            return
        try:
            path, _inputs, steps = self.tools.registry.build_model(flow, name.strip(), "Owen")
        except ToolError as exc:
            self.say(translate_text(str(exc)), True)
            return
        left = sum(1 for b in boxes if not b["flow"])
        text = tr("Guardé el modelo «%s» con %d geoprocesos.") % (name.strip(), steps)
        if left:
            text += " " + tr("%d cajas no pasan: descargas, estilos y mapas sólo los hace Owen.") % left
        self.say(text + ("" if open_modeler(path, self.tools.iface) else " " + tr("Lo encuentras en la caja de herramientas › Modelos.")))


def open_modeler(path, iface):
    """Abre un .model3 en el Modelador; el de QGIS 4.4 es otro que el de las versiones anteriores."""
    try:
        if hasattr(iface, "openModelDesigner"):
            from qgis.core import QgsProcessingModelAlgorithm
            model = QgsProcessingModelAlgorithm()
            if not model.fromFile(path):
                return False
            iface.openModelDesigner(model)
            return True
        from processing.modeler.ModelerDialog import ModelerDialog
        dialog = ModelerDialog.create()
        dialog.loadModel(path)
        dialog.show()
        return True
    except Exception:  # noqa: BLE001 - el modelo ya quedó guardado
        return False


# --------------------------------------------------------------------------- panel
_DOCK = {"dock": None}


def _alive(dock):
    try:
        return dock is not None and dock.panel is not None and dock.isVisible() is not None
    except RuntimeError:                         # QGIS ya lo destruyó
        return False


def ensure(chat):
    dock = _DOCK["dock"]
    if _alive(dock) and dock.panel.chat is chat:
        return dock
    close()
    window = chat.iface.mainWindow()
    dock = QDockWidget(tr("Diagrama de Owen"), window)
    dock.setObjectName("OwenDiagramDock")
    dock.panel = DiagramPanel(chat)
    dock.setWidget(dock.panel)
    dock.setMinimumHeight(230)
    chat.iface.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, dock)
    if hasattr(window, "resizeDocks"):
        window.resizeDocks([dock], [370], Qt.Orientation.Vertical)
    _DOCK["dock"] = dock
    return dock


def show_diagram(chat, procedure=None):
    dock = ensure(chat)
    if procedure:
        dock.panel.open_procedure(procedure)
    dock.show()
    dock.raise_()
    return dock


def shown():
    dock = _DOCK["dock"]
    return _alive(dock) and dock.isVisible()


def toggle(chat):
    dock = _DOCK["dock"]
    if _alive(dock) and dock.isVisible():
        dock.hide()
    else:
        show_diagram(chat)


def close():
    dock, _DOCK["dock"] = _DOCK["dock"], None
    if not _alive(dock):
        return
    dock.panel.detach()
    try:
        dock.panel.chat.iface.removeDockWidget(dock)
    except (AttributeError, RuntimeError):
        pass
    dock.deleteLater()
