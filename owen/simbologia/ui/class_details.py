"""Pestaña "Escalas", descripción y parche de leyenda: común a Valores únicos y Graduados."""

import math

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QMenu,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qgis.gui import QgsScaleWidget

from ..core import class_details
from .class_view import ScaleRangeDelegate, style_class_table
from .inline import ask
from .widgets import edit_symbol_inline, symbol_icon
from ..i18n import tr


def scale_text(value):
    return f"1:{value:,.0f}" if value else "—"


class ScalesPage(QWidget):
    """Tabla de rangos de escala. Los dos controles cambian las clases seleccionadas (o todas)."""

    def __init__(self, canvas, on_change, layer, parent=None):
        super().__init__(parent)
        self._on_change = on_change
        self._layer = layer  # función que devuelve la capa actual
        self._canvas = canvas
        self._updating = False
        self._rows = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        self.table = QTreeWidget()
        self.table.setHeaderLabels([tr("Símbolo"), tr("Clase"), tr("Rango de escala")])
        self.table.setRootIsDecorated(False)
        style_class_table(self.table, 0, arrow=False)
        self.range_delegate = ScaleRangeDelegate(self.table)
        self.table.setItemDelegateForColumn(2, self.range_delegate)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        header = self.table.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        for column in (1, 2):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.Stretch)
        self.table.itemSelectionChanged.connect(self._show_selected)
        self.table.itemDoubleClicked.connect(self._on_double_click)
        layout.addWidget(self.table, 1)
        buttons = QHBoxLayout()
        self.add_button = QPushButton(tr("Símbolo alternativo"))
        self.add_button.setToolTip(tr("Usar otro símbolo en parte del rango de la clase seleccionada (doble clic para editarlo)"))
        self.add_button.clicked.connect(self.add_alternate)
        self.remove_button = QPushButton(tr("Quitar"))
        self.remove_button.setToolTip(tr("Quitar los símbolos alternativos seleccionados"))
        self.remove_button.clicked.connect(self.remove_alternates)
        buttons.addWidget(self.add_button)
        buttons.addWidget(self.remove_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
        form = QFormLayout()
        self.minimum, self.maximum = QgsScaleWidget(), QgsScaleWidget()
        for widget, key, text, tip in (
            (self.minimum, "min_scale", tr("Mínima"), tr("La clase no se dibuja si el mapa está más alejado que esta escala")),
            (self.maximum, "max_scale", tr("Máxima"), tr("La clase no se dibuja si el mapa está más cerca que esta escala")),
        ):
            widget.setAllowNull(True)
            widget.setNull()
            widget.setToolTip(tip)
            if canvas is not None:
                widget.setMapCanvas(canvas)
                widget.setShowCurrentScaleButton(True)
            widget.scaleChanged.connect(lambda value, key=key: self._changed(key, value))
            form.addRow(text, widget)
        layout.addLayout(form)
        clear = QPushButton(tr("Quitar límites"))
        clear.setToolTip(tr("Dibujar en todas las escalas las clases seleccionadas (o todas)"))
        clear.clicked.connect(self.clear_limits)
        layout.addWidget(clear)

    def set_rows(self, rows):
        """``rows``: lista de ``(símbolo, etiqueta, detalles)``; cada alternativo ocupa otra fila."""
        selected = self.selected()
        self._rows = []
        for symbol, label, detail in rows:
            self._rows.append((symbol, label, detail, detail))
            for alternate in detail["alternates"]:
                self._rows.append((alternate["symbol"], "    ↳ " + tr("alternativo"), alternate, detail))
        self._updating = True
        try:
            self.table.clear()
            for index, (symbol, label, limits, _) in enumerate(self._rows):
                item = QTreeWidgetItem(["", label])
                item.setIcon(0, symbol_icon(symbol))
                item.setData(2, Qt.ItemDataRole.UserRole, [limits["min_scale"], limits["max_scale"]])
                item.setToolTip(2, tr("Mínima {v} · máxima {v2}").format(v=scale_text(limits['min_scale']), v2=scale_text(limits['max_scale'])))
                self.table.addTopLevelItem(item)
                item.setSelected(index in selected)
        finally:
            self._updating = False
        self._show_selected()

    def selected(self):
        return sorted(self.table.indexOfTopLevelItem(item) for item in self.table.selectedItems())

    def _targets(self):
        return self.selected() or range(len(self._rows))

    def _show_selected(self):
        if self._updating:
            return
        chosen = self.selected()
        self.add_button.setEnabled(len(chosen) == 1)
        self.remove_button.setEnabled(any(self._is_alternate(i) for i in chosen))
        self._updating = True
        try:
            for widget, key in ((self.minimum, "min_scale"), (self.maximum, "max_scale")):
                values = {self._rows[i][2][key] for i in self._targets()}
                value = values.pop() if len(values) == 1 else 0  # valores distintos: en blanco
                widget.setScale(value) if value else widget.setNull()
        finally:
            self._updating = False

    def _is_alternate(self, index):
        return self._rows[index][2] is not self._rows[index][3]

    def _changed(self, key, value):
        if self._updating:
            return
        value = 0.0 if math.isnan(value) or value <= 0 else float(value)
        other = {"min_scale": "max_scale", "max_scale": "min_scale"}[key]
        for i in self._targets():
            _, _, limits, owner = self._rows[i]
            old = limits[key]
            limits[key] = value
            # El rango vecino de la misma clase se mueve con el límite, como los topes de ArcGIS Pro.
            for neighbour in [owner, *owner["alternates"]] if old else []:
                if neighbour is not limits and neighbour[other] == old:
                    neighbour[other] = value
        self._on_change()

    def clear_limits(self):
        """Quita los límites. Una clase con alternativos conserva los suyos: sin ellos se encimarían."""
        for i in self._targets():
            _, _, limits, owner = self._rows[i]
            if not owner["alternates"]:
                limits.update(min_scale=0.0, max_scale=0.0)
        self._on_change()

    def _split_scale(self, limits):
        """Escala donde se parte un rango: la del mapa si cae dentro; si no, un punto intermedio."""
        low, high = limits["max_scale"], limits["min_scale"] or math.inf
        current = self._canvas.scale() if self._canvas is not None else 50000.0
        if low < current < high:
            return float(round(current))
        return math.sqrt(low * high) if low and high < math.inf else low * 2 or high / 2

    def add_alternate(self):
        """Parte en dos el rango de la fila: la parte más alejada usa una copia del símbolo."""
        chosen = self.selected()
        if len(chosen) != 1:
            return
        symbol, _, limits, owner = self._rows[chosen[0]]
        split = self._split_scale(limits)
        owner["alternates"].append({"symbol": symbol.clone(), "min_scale": limits["min_scale"], "max_scale": split})
        limits["min_scale"] = split
        self._on_change()

    def remove_alternates(self):
        """Quita los alternativos elegidos; el rango vecino recupera su parte."""
        for limits, owner in [self._rows[i][2:] for i in self.selected() if self._is_alternate(i)]:
            owner["alternates"] = [a for a in owner["alternates"] if a is not limits]
            for other in [owner, *owner["alternates"]]:
                if limits["max_scale"] and other["min_scale"] == limits["max_scale"]:
                    other["min_scale"] = limits["min_scale"]
                    break
                if limits["min_scale"] and other["max_scale"] == limits["min_scale"]:
                    other["max_scale"] = limits["max_scale"]
                    break
        self.table.clearSelection()
        self._on_change()

    def _on_double_click(self, item, _column):
        index = self.table.indexOfTopLevelItem(item)
        if not self._is_alternate(index):
            return  # el símbolo principal se edita en la pestaña Clases
        alternate = self._rows[index][2]

        def update(symbol):
            alternate["symbol"] = symbol
            self._on_change()

        edit_symbol_inline(alternate["symbol"], self._layer(), self, update, tr("Símbolo alternativo"))


class ClassDetailsMixin:
    """El panel define ``detail_rows()`` → ``[(símbolo, etiqueta, detalles)]`` (los dict se cambian en sitio),
    ``legend_patches()`` (un parche por nodo de la leyenda) y ``refresh_details()`` (redibuja la tabla)."""

    def make_scales_page(self):
        self.scales = ScalesPage(self.canvas, self._details_edited, lambda: self.layer)
        return self.scales

    def _details_edited(self):
        self.refresh_details()
        self.emit_changed()

    def update_scales(self):
        self.scales.set_rows(self.detail_rows())

    def fill_details_menu(self, menu):
        """Agrega "Descripción…" y "Parche de leyenda" para las clases seleccionadas."""
        selected = self._selected_indexes()
        describe = menu.addAction(tr("Descripción…"))
        describe.setEnabled(bool(selected))
        describe.triggered.connect(lambda *_: self._ask_description())
        shapes = class_details.PATCHES.get(self.kind)
        if not shapes:
            return
        for old in menu.findChildren(QMenu, "patches"):  # el menú se rellena cada vez que se abre
            old.deleteLater()
        patches = QMenu(tr("Parche de leyenda"), menu)
        patches.setObjectName("patches")
        patches.setEnabled(bool(selected))
        patches.setToolTipsVisible(True)
        rows = self.detail_rows()
        current = {rows[i][2]["patch"] for i in selected if i < len(rows)}
        for key, name in {"": tr("Predeterminado"), **shapes}.items():
            action = patches.addAction(name)
            action.setCheckable(True)
            action.setChecked(current == {key})
            action.setToolTip(tr("Se ve en la leyenda de las composiciones de impresión"))
            action.triggered.connect(lambda *_, key=key: self.set_detail("patch", key))
        custom = patches.addAction(tr("Desde la entidad seleccionada"))
        custom.setCheckable(True)
        custom.setChecked(len(current) == 1 and next(iter(current)).startswith(class_details.CUSTOM))
        custom.setEnabled(self.layer is not None and self.layer.selectedFeatureCount() == 1)
        custom.setToolTip(tr("Usa la forma de la entidad seleccionada en el mapa (una sola)"))
        custom.triggered.connect(lambda *_: self.patch_from_selection())
        menu.addMenu(patches)

    def patch_from_selection(self):
        geometry = self.layer.selectedFeatures()[0].geometry()
        try:
            self.set_detail("patch", class_details.custom_patch(geometry, self.kind))
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")

    def _ask_description(self):
        rows, selected = self.detail_rows(), self._selected_indexes()
        ask(self, tr("Descripción de la clase"), tr("Aparece debajo de la etiqueta en la leyenda:"),
            lambda text: self.set_detail("description", text.strip()), rows[selected[0]][2]["description"], multiline=True)

    def set_detail(self, key, value):
        rows = self.detail_rows()
        for i in self._selected_indexes():
            rows[i][2][key] = value
        self._details_edited()

    def after_apply(self, layer):
        super().after_apply(layer)
        class_details.apply_legend(layer, self.legend_patches())

    @staticmethod
    def saved_patches(config, count):
        """Parches guardados; si las clases cambiaron fuera del plugin ya no corresponden y se ignoran."""
        patches = config.get("patches") or []
        return patches if len(patches) == count else [""] * count
