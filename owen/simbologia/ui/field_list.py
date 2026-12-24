"""Piezas compartidas por los paneles de los demás tipos: lista de campos con color y símbolo para lo que queda fuera."""

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QHBoxLayout,
    QHeaderView,
    QLineEdit,
    QPushButton,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qgis.gui import QgsColorDialog, QgsFieldExpressionWidget

from ..core import advanced, renderers
from . import theme
from .class_view import color_swatch, style_class_table
from .panel_base import RendererPanel
from .widgets import numeric_field_filter


class FieldListWidget(QWidget):
    """Campos o expresiones numéricas, cada uno con su color y su etiqueta de la leyenda.

    ``items`` es la lista ``[{"field", "color", "label", "is_expression"}]`` que se guarda en la capa.
    """

    changed = pyqtSignal()

    def __init__(self, colors, parent=None):
        super().__init__(parent)
        self.colors = colors
        self.items = []
        self._quiet = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        tools = QHBoxLayout()
        self.ramp_button = RendererPanel.make_ramp_button()
        self.ramp_button.setToolTip("Repartir un esquema de color entre los campos")
        self.ramp_button.colorRampChanged.connect(self.apply_ramp)
        tools.addWidget(self.ramp_button, 1)
        for icon, tip, slot in (
            ("/symbologyRemove.svg", "Quitar el campo seleccionado", self.remove_selected),
            ("/mActionArrowUp.svg", "Subir", lambda: self.move_selected(-1)),
            ("/mActionArrowDown.svg", "Bajar", lambda: self.move_selected(1)),
        ):
            button = QToolButton()
            button.setAutoRaise(True)
            button.setIcon(theme.tool_icon(icon))
            button.setToolTip(tip)
            button.clicked.connect(lambda *_, call=slot: call())
            tools.addWidget(button)
        layout.addLayout(tools)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Símbolo", "Campos", "Etiqueta"])
        self.tree.setRootIsDecorated(False)
        style_class_table(self.tree, 0)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tree.setMinimumWidth(120)
        self.tree.setMinimumHeight(90)
        self.tree.setColumnWidth(0, 74)
        self.tree.setColumnWidth(1, 130)
        self.tree.setToolTip("Clic en el símbolo para cambiar su color; doble clic en la etiqueta para editarla")
        header = self.tree.header()
        header.moveSection(1, 0)  # Campos | Símbolo | Etiqueta, como en ArcGIS Pro
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        self.tree.itemClicked.connect(lambda item, column: self._pick_color(item) if column == 0 else None)
        self.tree.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.tree, 1)

        row = QHBoxLayout()
        self.field_widget = QgsFieldExpressionWidget()
        self.field_widget.setFilters(numeric_field_filter())
        add = QPushButton(theme.tool_icon("/symbologyAdd.svg"), "Agregar")
        add.clicked.connect(lambda *_: self.add_current())
        row.addWidget(self.field_widget, 1)
        row.addWidget(add)
        layout.addLayout(row)

    def rows(self):
        """La lista en una disposición, para ponerla arriba de la división del panel."""
        layout = QVBoxLayout()
        layout.addWidget(self)
        return layout

    def set_layer(self, layer):
        self.field_widget.setLayer(layer)

    def set_items(self, items):
        self.items = [dict(item) for item in items]
        self.refresh()

    def refresh(self):
        self._quiet = True
        try:
            self.tree.clear()
            for item in self.items:
                row = QTreeWidgetItem(["", item["field"], advanced.item_label(item)])
                row.setIcon(0, color_swatch(item["color"]))
                row.setToolTip(1, item["field"])
                row.setFlags(row.flags() | Qt.ItemFlag.ItemIsEditable)
                self.tree.addTopLevelItem(row)
        finally:
            self._quiet = False

    def _commit(self):
        self.refresh()
        self.changed.emit()

    def add_current(self):
        name, is_expression, valid = self.field_widget.currentField()
        if not name or not valid or any(item["field"] == name for item in self.items):
            return
        self.items.append({"field": name, "color": self.colors[len(self.items) % len(self.colors)], "is_expression": is_expression})
        self._commit()

    def _selected_index(self):
        item = self.tree.currentItem()
        return self.tree.indexOfTopLevelItem(item) if item is not None else -1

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

    def apply_ramp(self, *_):
        ramp = self.ramp_button.colorRamp()
        if ramp is None or not self.items:
            return
        for item, color in zip(self.items, renderers.ramp_colors(ramp, len(self.items))):
            item["color"] = QColor(color).name()
        self._commit()

    def _on_double_click(self, item, column):
        if column == 2:
            self.tree.editItem(item, 2)

    def _pick_color(self, item):
        index = self.tree.indexOfTopLevelItem(item)
        color = QgsColorDialog.getColor(QColor(self.items[index]["color"]), self, "Color del campo")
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

    def __init__(self, text="Mostrar valores fuera de rango", label=renderers.OUT_OF_RANGE_LABEL, parent=None):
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
        self.button = RendererPanel.make_symbol_button("Símbolo fuera de rango")
        self.button.changed.connect(self.changed)
        self.label = QLineEdit(label)
        self.label.setToolTip("Etiqueta en la leyenda")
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
