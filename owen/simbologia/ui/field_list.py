"""Piezas compartidas por los paneles de los demás tipos: lista de campos con color y símbolo para lo que queda fuera."""

from qgis.PyQt.QtCore import QEvent, QSize, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QMenu,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qgis.core import QgsPresetSchemeColorRamp
from qgis.gui import QgsColorDialog, QgsFieldExpressionWidget

from ..core import advanced, renderers
from . import theme
from .class_view import color_swatch, flat_more_button, style_class_table
from .panel_base import RendererPanel
from .widgets import numeric_field_filter
from ..i18n import tr


class FieldListWidget(QWidget):
    """Tabla *Campos | Símbolo | Etiqueta* de ArcGIS Pro: el campo se elige en la propia fila y la última, vacía, agrega otro.

    ``items`` es la lista ``[{"field", "color", "label", "is_expression"}]`` que se guarda en la capa.
    """

    changed = pyqtSignal()

    def __init__(self, colors, expression_button=True, parent=None):
        """``expression_button=False``: solo la lista de campos, como en *Gráficos*; la expresión se abre desde «Más»."""
        super().__init__(parent)
        self.colors = colors
        self.expression_button = expression_button
        self.items = []
        self.layer = None
        self.field_widget = None  # el de la última fila
        self._quiet = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        tools = QHBoxLayout()
        self.ramp_button = RendererPanel.make_ramp_button()
        self.ramp_button.setToolTip(tr("Repartir un esquema de color entre los campos"))
        self.ramp_button.colorRampChanged.connect(self.apply_ramp)
        tools.addWidget(self.ramp_button, 1)
        self.more_button = QToolButton()
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.more_button)
        for text, slot in ((tr("Quitar campo"), self.remove_selected), (tr("Subir"), lambda: self.move_selected(-1)),
                           (tr("Bajar"), lambda: self.move_selected(1)), (tr("Invertir el orden"), self.reverse), (tr("Expresión…"), self.open_expression)):
            menu.addAction(text).triggered.connect(lambda *_, call=slot: call())
        self.more_button.setMenu(menu)
        flat_more_button(self.more_button)
        tools.addWidget(self.more_button)
        layout.addLayout(tools)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Símbolo"), tr("Campos"), tr("Etiqueta")])
        self.tree.setRootIsDecorated(False)
        style_class_table(self.tree, 0, arrow=False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.tree.setMinimumWidth(120)
        self.tree.setMinimumHeight(90)
        self.tree.setColumnWidth(0, 72)
        self.tree.setColumnWidth(1, 138)
        self.tree.setToolTip(tr("Elige el campo en su fila (la última agrega otro); clic en el símbolo para cambiar su color y "
                             "doble clic en la etiqueta para editarla"))
        header = self.tree.header()
        header.moveSection(1, 0)  # Campos | Símbolo | Etiqueta, como en ArcGIS Pro
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        self.tree.itemClicked.connect(lambda item, column: self._pick_color(item) if column == 0 else None)
        self.tree.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.tree, 1)
        self._later = QTimer(self)  # la fila se rehace cuando el control que avisó ya terminó
        self._later.setSingleShot(True)
        self._later.setInterval(0)
        self._later.timeout.connect(self.add_current)
        self.refresh()

    def rows(self):
        """La lista en una disposición, para ponerla arriba de la división del panel."""
        layout = QVBoxLayout()
        layout.addWidget(self)
        return layout

    def set_layer(self, layer):
        self.layer = layer
        self.refresh()

    def set_items(self, items):
        self.items = [dict(item) for item in items]
        self.refresh()

    def _field_widget(self, item=None):
        widget = QgsFieldExpressionWidget()
        widget.setFilters(numeric_field_filter())
        widget.setAllowEmptyFieldName(item is None)
        widget.setLayer(self.layer)
        if item is None:
            widget.setField("")
        elif item.get("is_expression"):
            widget.setExpression(item["field"])
        else:
            widget.setField(item["field"])
        widget.setContentsMargins(2, 1, 2, 1)
        theme.expression_icon(widget)
        for child in widget.findChildren(QWidget):
            child.setMinimumWidth(0)
            child.installEventFilter(self)
        for button in widget.findChildren(QToolButton):
            button.setVisible(self.expression_button)
        for edit in widget.findChildren(QLineEdit):
            edit.setCursorPosition(0)  # un nombre largo se lee desde el principio
        return widget

    def eventFilter(self, child, event):  # noqa: N802
        """Al entrar al control se selecciona su fila; la rueda solo desplaza la tabla, no cambia el campo."""
        kind = event.type()
        if kind == QEvent.Type.FocusIn:
            for row in range(self.tree.topLevelItemCount()):
                item = self.tree.topLevelItem(row)
                widget = self.tree.itemWidget(item, 1)
                if widget is not None and widget.isAncestorOf(child):
                    self.tree.setCurrentItem(item)
        elif kind == QEvent.Type.Wheel:
            event.ignore()
            return True
        return super().eventFilter(child, event)

    def refresh(self):
        self._quiet = True
        try:
            self.tree.clear()
            for index, item in enumerate(self.items):
                row = QTreeWidgetItem(["", "", advanced.item_label(item)])
                row.setIcon(0, color_swatch(item["color"]))
                row.setToolTip(1, item["field"])
                row.setFlags(row.flags() | Qt.ItemFlag.ItemIsEditable)
                self._add_row(row, self._field_widget(item)).fieldChanged.connect(lambda *_, index=index: self._on_field(index))
            empty = QTreeWidgetItem(["", "", ""])
            empty.setIcon(0, color_swatch("#737373"))
            self.field_widget = self._add_row(empty, self._field_widget())
            self.field_widget.setToolTip(tr("Elige un campo para agregarlo"))
            self.field_widget.fieldChanged.connect(lambda *_: None if self._quiet else self._later.start())
            self._show_colors()
        finally:
            self._quiet = False

    def _show_colors(self):
        """El botón del esquema muestra los colores que tienen ahora los campos."""
        blocked = self.ramp_button.blockSignals(True)
        self.ramp_button.setColorRamp(QgsPresetSchemeColorRamp([QColor(item["color"]) for item in self.items] or [QColor("#737373")]))
        self.ramp_button.blockSignals(blocked)

    def _add_row(self, row, widget):
        row.setSizeHint(1, QSize(100, widget.sizeHint().height() + 2))
        self.tree.addTopLevelItem(row)
        self.tree.setItemWidget(row, 1, widget)
        return widget

    def _commit(self):
        self.refresh()
        self.changed.emit()

    def _on_field(self, index):
        """Otro campo en una fila que ya existe: conserva su color; la etiqueta vuelve a ser el nombre."""
        if self._quiet:
            return
        row = self.tree.topLevelItem(index)
        name, is_expression, valid = self.tree.itemWidget(row, 1).currentField()
        item = self.items[index]
        if not name or not valid or name == item["field"] or any(other["field"] == name for other in self.items):
            return
        item.update(field=name, is_expression=is_expression)
        item.pop("label", None)
        self._quiet = True
        row.setText(2, name)
        self._quiet = False
        self.changed.emit()

    def add_current(self):
        name, is_expression, valid = self.field_widget.currentField()
        if not name or not valid or any(item["field"] == name for item in self.items):
            return
        used = {item["color"] for item in self.items}
        color = next((color for color in self.colors if color not in used), self.colors[len(self.items) % len(self.colors)])
        self.items.append({"field": name, "color": color, "is_expression": is_expression})
        self._commit()

    def _selected_index(self):
        """Fila elegida, o -1 si no hay o es la última, que está vacía."""
        item = self.tree.currentItem()
        index = self.tree.indexOfTopLevelItem(item) if item is not None else -1
        return index if index < len(self.items) else -1

    def remove_selected(self):
        index = self._selected_index()
        if index >= 0:
            del self.items[index]
            self._commit()

    def move_selected(self, step):
        index = self._selected_index()
        target = index + step
        if index < 0 or not 0 <= target < len(self.items):
            return
        self.items[index], self.items[target] = self.items[target], self.items[index]
        self._commit()
        self.tree.setCurrentItem(self.tree.topLevelItem(target))

    def open_expression(self):
        """Constructor de expresiones para la fila elegida, o para agregar otra."""
        index = self._selected_index()
        widget = self.field_widget if index < 0 else self.tree.itemWidget(self.tree.topLevelItem(index), 1)
        widget.findChild(QToolButton).click()

    def reverse(self):
        if len(self.items) > 1:
            self.items.reverse()
            self._commit()

    def apply_ramp(self, *_):
        ramp = self.ramp_button.colorRamp()
        if ramp is None or not self.items:
            return
        for item, color in zip(self.items, renderers.ramp_colors(ramp, len(self.items))):
            item["color"] = QColor(color).name()
        self._commit()

    def _on_double_click(self, item, column):
        if column == 2 and self.tree.indexOfTopLevelItem(item) < len(self.items):
            self.tree.editItem(item, 2)

    def _pick_color(self, item):
        index = self.tree.indexOfTopLevelItem(item)
        if index >= len(self.items):  # la última fila todavía no tiene campo
            return
        color = QgsColorDialog.getColor(QColor(self.items[index]["color"]), self, tr("Color del campo"))
        if color.isValid():
            self.items[index]["color"] = color.name()
            self._commit()

    def _on_item_changed(self, item, column):
        if self._quiet or column != 2:
            return
        index = self.tree.indexOfTopLevelItem(item)
        text = item.text(2).strip()
        if text and text != self.items[index]["field"]:
            self.items[index]["label"] = text
        else:
            self.items[index].pop("label", None)
        self._commit()


class OutsideSymbol(QWidget):
    """Casilla, símbolo y etiqueta para las entidades nulas o fuera de rango (``useDefaultSymbol`` de ArcGIS Pro)."""

    changed = pyqtSignal()

    def __init__(self, text=tr("Mostrar valores fuera de rango"), label=renderers.OUT_OF_RANGE_LABEL, parent=None):
        super().__init__(parent)
        self.default_label = label
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.check = QCheckBox(text)
        self.check.toggled.connect(self._on_toggled)
        layout.addWidget(self.check)
        self.details = QWidget()
        row = QHBoxLayout(self.details)
        row.setContentsMargins(0, 0, 0, 0)
        self.button = RendererPanel.make_symbol_button(tr("Símbolo fuera de rango"))
        self.button.changed.connect(self.changed)
        self.label = QLineEdit(label)
        self.label.setToolTip(tr("Etiqueta en la leyenda"))
        self.label.editingFinished.connect(self.changed)
        row.addWidget(self.button, 1)
        row.addWidget(self.label, 1)
        self.details.setVisible(False)
        layout.addWidget(self.details)

    def _on_toggled(self, checked):
        self.details.setVisible(checked)
        self.changed.emit()

    def prepare(self, layer, kind, symbol=None, label=None):
        """``symbol``/``label``: los que ya tiene la capa, o ``None`` si no se muestran."""
        RendererPanel.set_symbol_type(self.button, kind)
        self.button.setLayer(layer)
        shown = symbol is not None
        if symbol is None:
            symbol = renderers.default_symbol(layer)
            symbol.setColor(QColor("#cccccc"))
        self.button.setSymbol(symbol.clone())
        self.label.setText(label or self.default_label)
        self.check.setChecked(shown)
        self.details.setVisible(shown)

    def value(self):
        """``(símbolo, etiqueta)`` o ``None``."""
        if not self.check.isChecked():
            return None
        return self.button.symbol().clone(), self.label.text().strip() or self.default_label


def make_scale_widget(canvas, scale=0.0):
    """Selector de escala con el botón de la escala actual del mapa."""
    from qgis.gui import QgsScaleWidget

    widget = QgsScaleWidget()
    if canvas is not None:
        widget.setMapCanvas(canvas)
        widget.setShowCurrentScaleButton(True)
        scale = scale or canvas.scale()
    widget.setScale(scale or 50000.0)
    widget.setMinimumWidth(90)
    return widget
