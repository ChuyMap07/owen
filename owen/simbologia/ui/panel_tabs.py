"""Pestañas "Dibujo" (filtros de visualización y niveles de símbolo) y "Agregación"."""

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qgis.core import QgsExpression
from qgis.gui import (
    QgsColorButton,
    QgsDoubleSpinBox,
    QgsExpressionBuilderDialog,
    QgsFieldComboBox,
    QgsFieldExpressionWidget,
)

from ..compat import dialog_accepted, exec_dialog, geometry_kind
from ..core import aggregation, drawing
from . import theme
from .class_view import FoldBox, Switch, class_icon, style_class_table
from .panel_base import RendererPanel
from .widgets import numeric_field_filter
from ..i18n import tr

COL_NAME, COL_QUERY, COL_MIN, COL_MAX = range(4)


def _scale_text(value):
    value = float(value or 0)
    return "" if value <= 0 else f"{value:,.0f}"


def _scale_value(text):
    text = (text or "").replace(",", "").replace("1:", "").strip()
    if not text:
        return 0.0
    try:
        return max(0.0, float(text))
    except ValueError:
        return 0.0


class DrawingPanel(QWidget):
    """Filtros de visualización + orden de dibujo de entidades + dibujo de capas de símbolo por niveles."""

    changed = pyqtSignal()

    def __init__(self, canvas=None, parent=None):
        super().__init__(parent)
        self.canvas = canvas
        self.layer = None
        self._loading = False
        # Tres páginas, cada una en su pestaña como en ArcGIS Pro: filtros, capas de símbolo y orden (en opciones avanzadas).
        self.filters_page, self.levels_page, self.order_page = pages = [QWidget() for _ in range(3)]
        own_layout = QVBoxLayout(self)
        own_layout.setContentsMargins(0, 0, 0, 0)
        self.notices = []
        for page in pages:
            page_layout = QVBoxLayout(page)
            page_layout.setContentsMargins(0, 0, 0, 0)
            notice = RendererPanel.hint("")
            self.notices.append(notice)
            page_layout.addWidget(notice)
            own_layout.addWidget(page)

        self.filters_box = Switch(tr("Habilitar filtros de visualización"))
        self.filters_box.toggled.connect(self._emit)
        self.filters_page.layout().addWidget(self.filters_box)
        self.filters_body = QWidget()
        self.filters_body.setEnabled(False)
        self.filters_box.toggled.connect(self.filters_body.setEnabled)
        inner = QVBoxLayout(self.filters_body)
        inner.setContentsMargins(0, 0, 0, 0)
        self.filters_page.setProperty("info", tr(
            "Solo se dibujan las entidades que cumplen algún filtro activo. La escala mínima es la más "
            "alejada y la máxima la más cercana (vacío = sin límite). Doble clic en la consulta para editarla."))
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Filtro"), tr("Consulta"), tr("Mín. 1:"), tr("Máx. 1:")])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.tree.header().setSectionResizeMode(COL_QUERY, QHeaderView.ResizeMode.Stretch)
        self.tree.setMinimumHeight(120)
        style_class_table(self.tree, symbol_column=-1)
        self.tree.itemChanged.connect(self._emit)
        self.tree.itemDoubleClicked.connect(self._on_double_click)

        active_row = QHBoxLayout()
        active_row.addWidget(QLabel(tr("Filtro activo:")))
        self.active_filter = RendererPanel.compact(QComboBox())
        self.active_filter.setToolTip(tr("Por escala: cada filtro encendido actúa en su rango. Un nombre: solo ese filtro, los demás se apagan."))
        self.active_filter.addItem(tr("Por escala"))
        self.active_filter.currentIndexChanged.connect(self._choose_active)
        active_row.addWidget(self.active_filter, 1)
        inner.addLayout(active_row)
        self.tree.itemChanged.connect(lambda *_: self._refresh_active())

        buttons = QHBoxLayout()
        add = QPushButton(theme.tool_icon("/mActionFilter2.svg"), tr("Nuevo filtro"))
        add.setToolTip(tr("Agregar un filtro de visualización"))
        add.clicked.connect(lambda: self.add_filter())
        remove = QToolButton()
        remove.setIcon(theme.tool_icon("/symbologyRemove.svg"))
        remove.setToolTip(tr("Quitar filtro"))
        remove.clicked.connect(self._remove_selected)
        self.current_min = QPushButton(tr("Mín."))
        self.current_min.setToolTip(tr("Usar la escala actual del mapa como escala mínima del filtro seleccionado"))
        self.current_min.clicked.connect(lambda: self._use_current_scale(COL_MIN))
        self.current_max = QPushButton(tr("Máx."))
        self.current_max.setToolTip(tr("Usar la escala actual del mapa como escala máxima del filtro seleccionado"))
        self.current_max.clicked.connect(lambda: self._use_current_scale(COL_MAX))
        for widget in (add, remove, self.current_min, self.current_max):
            buttons.addWidget(widget)
        buttons.addStretch(1)
        inner.addLayout(buttons)
        inner.addWidget(self.tree, 1)
        self.current_min.setEnabled(canvas is not None)
        self.current_max.setEnabled(canvas is not None)
        self.filters_page.layout().addWidget(self.filters_body, 1)

        self.order_box = FoldBox(tr("Orden de dibujo de entidades"))
        order_layout = QVBoxLayout(self.order_box.body)
        order_layout.addWidget(
            RendererPanel.hint(
                tr("Qué entidad queda encima cuando se tapan. Los campos siguientes solo desempatan. "
                "Los nulos cuentan como el valor más bajo.")
            )
        )
        self.order_rows = []
        self.order_layout = QVBoxLayout()
        order_layout.addLayout(self.order_layout)
        self.add_order_button = QPushButton(tr("Agregar campo"))
        self.add_order_button.clicked.connect(lambda *_: self.add_order())
        order_layout.addWidget(self.add_order_button)
        self.order_page.layout().addWidget(self.order_box)

        self.symbol_levels = Switch(tr("Habilitar dibujo de capa de símbolos"))
        self.symbol_levels.toggled.connect(self._emit)
        levels_layout = self.levels_page.layout()
        levels_layout.addWidget(self.symbol_levels)
        self.levels_body = QWidget()
        self.levels_body.setEnabled(False)
        self.symbol_levels.toggled.connect(self.levels_body.setEnabled)
        body = QVBoxLayout(self.levels_body)
        body.setContentsMargins(0, 4, 0, 0)
        title = QLabel(tr("Orden de dibujo"))
        title.setStyleSheet("font-weight: bold;")
        tools = QHBoxLayout()
        tools.addWidget(title, 1)
        self.level_buttons = []
        for icon, tip, step in (("/mActionArrowUp.svg", tr("Subir: se dibuja encima"), -1), ("/mActionArrowDown.svg", tr("Bajar: se dibuja debajo"), 1)):
            button = QToolButton()
            button.setAutoRaise(True)
            button.setIcon(theme.tool_icon(icon))
            button.setToolTip(tip)
            button.clicked.connect(lambda *_, step=step: self.move_level(step))
            tools.addWidget(button)
            self.level_buttons.append(button)
        body.addLayout(tools)
        self.levels_tree = QTreeWidget()
        self.levels_tree.setHeaderHidden(True)
        self.levels_tree.setColumnCount(3)
        self.levels_tree.setRootIsDecorated(False)
        style_class_table(self.levels_tree, 0, arrow=False)
        header = self.levels_tree.header()
        header.setStretchLastSection(False)
        for column, mode in enumerate((QHeaderView.ResizeMode.ResizeToContents, QHeaderView.ResizeMode.Stretch, QHeaderView.ResizeMode.Fixed)):
            header.setSectionResizeMode(column, mode)
        header.resizeSection(2, 126)
        body.addWidget(self.levels_tree, 1)
        self.levels_page.setProperty("info", tr(
            "Unir conecta los rellenos de una misma clase: en los cruces, el borde queda debajo. Unir y fusionar la conecta también con la clase "
            "de arriba. Con un «Orden de dibujo de entidades» elegido, QGIS no hace caso de esta lista."))
        self.reset_levels = QPushButton(tr("Restablecer"))
        self.reset_levels.setToolTip(tr("Volver al orden de las clases, con Unir en todas"))
        self.reset_levels.clicked.connect(self._reset_levels)
        body.addWidget(self.reset_levels, 0, Qt.AlignmentFlag.AlignRight)
        levels_layout.addWidget(self.levels_body, 1)
        self.levels = None  # orden guardado; None = todo fusionado, como lo hacía el complemento hasta la 0.43
        self.classes = []

    # -- interno --------------------------------------------------------------------
    def _emit(self, *_):
        if not self._loading:
            self.changed.emit()

    def add_filter(self, name=None, expression="", min_scale=0, max_scale=0, enabled=True, emit=True):
        self._loading = True
        try:
            item = QTreeWidgetItem([name or tr("Filtro {v}").format(v=self.tree.topLevelItemCount() + 1), expression, _scale_text(min_scale), _scale_text(max_scale)])
            item.setFlags(Qt.ItemFlag.ItemIsEditable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(COL_NAME, Qt.CheckState.Checked if enabled else Qt.CheckState.Unchecked)
            self.tree.addTopLevelItem(item)
            self.tree.setCurrentItem(item)
        finally:
            self._loading = False
        self._refresh_active()
        if emit:
            self._emit()
        return item

    def _remove_selected(self):
        item = self.tree.currentItem()
        if item is not None:
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(item))
            self._refresh_active()
            self._emit()

    def _on_double_click(self, item, column):
        if column != COL_QUERY or self.layer is None:
            return
        dialog = QgsExpressionBuilderDialog(self.layer, item.text(COL_QUERY), self, "generic")
        dialog.setWindowTitle(tr("Consulta del filtro"))
        if dialog_accepted(exec_dialog(dialog)):
            item.setText(COL_QUERY, dialog.expressionText())

    def _use_current_scale(self, column):
        item = self.tree.currentItem()
        if item is None or self.canvas is None:
            return
        item.setText(column, _scale_text(self.canvas.scale()))

    def add_order(self, expression="", ascending=True):
        """Agrega un campo al orden. Sin campo elegido todavía no cambia el mapa."""
        row = QWidget()
        line = QHBoxLayout(row)
        line.setContentsMargins(0, 0, 0, 0)
        row.field = QgsFieldExpressionWidget()
        row.field.setLayer(self.layer)
        row.field.setField(expression)
        row.direction = QComboBox()
        row.direction.addItem(tr("Mayor encima"), True)
        row.direction.addItem(tr("Menor encima"), False)
        row.direction.setCurrentIndex(0 if ascending else 1)
        row.direction.setToolTip(tr("Mayor: Z, 9 o la fecha más reciente. Menor: A, 0 o la fecha más antigua."))
        remove = QToolButton()
        remove.setIcon(theme.tool_icon("/symbologyRemove.svg"))
        remove.setToolTip(tr("Quitar campo"))
        remove.clicked.connect(lambda *_: self.remove_order(row))
        line.addWidget(row.field, 1)
        line.addWidget(row.direction)
        line.addWidget(remove)
        self.order_layout.addWidget(row)
        self.order_rows.append(row)
        row.field.fieldChanged.connect(self._emit)
        row.direction.currentIndexChanged.connect(self._emit)
        return row

    def remove_order(self, row, emit=True):
        self.order_rows.remove(row)
        self.order_layout.removeWidget(row)
        row.hide()
        row.deleteLater()
        if emit:
            self._emit()

    def _order(self):
        order = []
        for row in self.order_rows:
            text, is_expression, _ = row.field.currentField()
            text = (text or "").strip()
            if text:
                expression = text if is_expression else QgsExpression.quotedColumnRef(text.strip('"'))
                order.append({"expression": expression, "ascending": bool(row.direction.currentData())})
        return order

    # -- dibujo de capa de símbolos -------------------------------------------------------
    def set_classes(self, classes):
        """Clases del renderizador que tiene la capa, para la lista *Orden de dibujo*."""
        self.classes = [item for item in classes if item["symbol"] is not None and not item["heading"]]
        self._refresh_levels()

    def current_levels(self):
        if self.levels is None:  # todas fusionadas
            return [{"key": item["key"], "join": drawing.MERGE if i else drawing.JOIN} for i, item in enumerate(self.classes)]
        return drawing.resolve_levels(self.levels, self.classes)

    def _refresh_levels(self, select=None):
        if select is None:
            current = self.levels_tree.currentItem()
            select = current.data(0, Qt.ItemDataRole.UserRole) if current is not None else None
        by_key = {item["key"]: item for item in self.classes}
        self.levels_tree.clear()
        for position, level in enumerate(self.current_levels()):
            item = by_key[level["key"]]
            row = QTreeWidgetItem(["", item["label"]])
            row.setIcon(0, class_icon(item["symbol"]))
            row.setData(0, Qt.ItemDataRole.UserRole, level["key"])
            row.setToolTip(1, item["label"])
            self.levels_tree.addTopLevelItem(row)
            combo = QComboBox()
            combo.addItem(tr("Unir"), drawing.JOIN)
            if position:
                combo.addItem(tr("Unir y fusionar"), drawing.MERGE)
            combo.setCurrentIndex(max(0, combo.findData(level["join"])))
            combo.setEnabled(item["symbol"].symbolLayerCount() > 1)
            combo.currentIndexChanged.connect(lambda _index, combo=combo, key=level["key"]: self._set_join(key, combo.currentData()))
            self.levels_tree.setItemWidget(row, 2, combo)
            if level["key"] == select:
                self.levels_tree.setCurrentItem(row)

    def _set_join(self, key, join):
        self.levels = self.current_levels()
        for item in self.levels:
            if item["key"] == key:
                item["join"] = join
        self._emit()

    def move_level(self, step):
        current = self.levels_tree.currentItem()
        if current is None:
            return
        levels, index = self.current_levels(), self.levels_tree.indexOfTopLevelItem(current)
        if not 0 <= index + step < len(levels):
            return
        levels.insert(index + step, levels.pop(index))
        self.levels = drawing.resolve_levels(levels, self.classes)
        self._refresh_levels(self.levels[index + step]["key"])
        self._emit()

    def _reset_levels(self):
        self.levels = []
        self._refresh_levels()
        self._emit()

    # -- filtro activo --------------------------------------------------------------------
    def _filter_items(self):
        return [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]

    def _refresh_active(self):
        """«Por escala»: cuentan todos los filtros encendidos; un nombre: solo ese."""
        items = self._filter_items()
        on = [i for i, item in enumerate(items) if item.checkState(COL_NAME) == Qt.CheckState.Checked]
        blocked = self.active_filter.blockSignals(True)
        self.active_filter.clear()
        self.active_filter.addItem(tr("Por escala"))
        self.active_filter.addItems([item.text(COL_NAME) for item in items])
        self.active_filter.setCurrentIndex(on[0] + 1 if len(on) == 1 and len(items) > 1 else 0)
        self.active_filter.blockSignals(blocked)

    def _choose_active(self, index):
        self._loading = True
        try:
            for position, item in enumerate(self._filter_items(), 1):  # itemChanged rehace la lista; ``index`` ya está leído
                item.setCheckState(COL_NAME, Qt.CheckState.Checked if index in (0, position) else Qt.CheckState.Unchecked)
        finally:
            self._loading = False
        self._emit()

    # -- API -------------------------------------------------------------------------------
    def set_layer(self, layer):
        self.layer = layer

    def set_supported(self, supported, reason=""):
        for page, notice in zip((self.filters_page, self.levels_page, self.order_page), self.notices):
            notice.setText("" if supported else reason)
            notice.setVisible(not supported)
        for widget in (self.filters_box, self.symbol_levels, self.order_box):
            widget.setEnabled(supported)
        self.filters_body.setEnabled(supported and self.filters_box.isChecked())
        self.levels_body.setEnabled(supported and self.symbol_levels.isChecked())
        self.supported = supported

    def config(self):
        filters = []
        if self.filters_box.isChecked():
            for index in range(self.tree.topLevelItemCount()):
                item = self.tree.topLevelItem(index)
                filters.append(
                    {
                        "name": item.text(COL_NAME),
                        "expression": item.text(COL_QUERY),
                        "min_scale": _scale_value(item.text(COL_MIN)),
                        "max_scale": _scale_value(item.text(COL_MAX)),
                        "enabled": item.checkState(COL_NAME) == Qt.CheckState.Checked,
                    }
                )
        return {"filters": filters, "symbol_levels": self.symbol_levels.isChecked(), "levels": self.levels, "order": self._order()}

    def load(self, config):
        config = config or {}
        self._loading = True
        try:
            self.tree.clear()
            self._refresh_active()
            filters = config.get("filters") or []
            self.filters_box.setChecked(bool(filters))
            on = bool(config.get("symbol_levels"))
            self.symbol_levels.setChecked(on)
            self.levels = config.get("levels") if on else []
            self._refresh_levels()
            for row in list(self.order_rows):
                self.remove_order(row, emit=False)
            # El orden se lee del renderizador, no de la configuración: así se conserva el puesto a mano en QGIS.
            order = drawing.read_order(self.layer.renderer()) if self.layer is not None else []
            for item in order:
                self.add_order(item["expression"], item["ascending"])
            self.order_box.setCollapsed(not order)
        finally:
            self._loading = False
        for item in filters:
            self.add_filter(
                item.get("name"), item.get("expression", ""), item.get("min_scale"), item.get("max_scale"),
                item.get("enabled", True), emit=False,
            )


class AggregationPanel(QWidget):
    """Agrupamiento de puntos (se aplica al renderizador) y creación de capas de bins."""

    changed = pyqtSignal()
    binsRequested = pyqtSignal(dict)

    def __init__(self, canvas=None, parent=None):
        super().__init__(parent)
        self.layer = None
        self._loading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.notice = RendererPanel.hint("")
        layout.addWidget(self.notice)

        # Agrupamiento
        self.cluster_box = FoldBox(tr("Agrupamiento (clustering)"))
        self.cluster_box.setCheckable(True)
        self.cluster_box.setChecked(False)
        self.cluster_box.toggled.connect(self._emit)
        form = RendererPanel.form()
        self.cluster_box.body.setLayout(form)
        self.tolerance = self._spin(6.0)
        form.addRow(tr("Distancia (mm)"), self.tolerance)
        sizes = QHBoxLayout()
        self.min_size = self._spin(5.0)
        self.max_size = self._spin(12.0)
        sizes.addWidget(self.min_size, 1)
        sizes.addWidget(QLabel("a"))
        sizes.addWidget(self.max_size, 1)
        form.addRow(tr("Tamaño del grupo (mm)"), sizes)
        self.color = QgsColorButton()
        self.color.setColor(QColor("#3a6ea5"))
        self.color.colorChanged.connect(self._emit)
        form.addRow(tr("Color"), self.color)
        self.show_count = QCheckBox(tr("Mostrar el número de puntos"))
        self.show_count.setChecked(True)
        self.show_count.toggled.connect(self._emit)
        form.addRow(self.show_count)
        form.addRow(RendererPanel.hint(tr("Los puntos cercanos se dibujan como un solo símbolo; al acercarte se separan.")))
        layout.addWidget(self.cluster_box)

        # Bins
        self.bins_box = FoldBox(tr("Bins"))
        form = RendererPanel.form()
        self.bins_box.body.setLayout(form)
        self.shape = RendererPanel.compact(QComboBox())
        for key, name in aggregation.SHAPES.items():
            self.shape.addItem(name, key)
        form.addRow(tr("Forma"), self.shape)
        cell_row = QHBoxLayout()
        self.cell_size = QgsDoubleSpinBox()
        self.cell_size.setDecimals(4)
        self.cell_size.setRange(0.0001, 1e12)
        self.cell_size.setShowClearButton(False)
        suggest = QToolButton()
        suggest.setIcon(theme.tool_icon("/mActionRefresh.svg"))
        suggest.setToolTip(tr("Sugerir según la extensión de la capa"))
        suggest.clicked.connect(self._suggest_cell)
        cell_row.addWidget(self.cell_size, 1)
        cell_row.addWidget(suggest)
        self.cell_label = QLabel(tr("Tamaño de celda"))
        form.addRow(self.cell_label, cell_row)
        self.stat_field = QgsFieldComboBox()
        self.stat_field.setFilters(numeric_field_filter())
        self.stat_field.setAllowEmptyFieldName(True)
        form.addRow(tr("Sumar y promediar"), self.stat_field)
        create = QPushButton(theme.tool_icon("/mActionNewVectorLayer.svg"), tr("Crear capa de bins"))
        create.clicked.connect(self._request_bins)
        form.addRow(create)
        form.addRow(
            RendererPanel.hint(
                tr("Crea una capa nueva con el número de puntos de cada celda, ya simbolizada. "
                "Si cambian los puntos, vuelve a crearla.")
            )
        )
        layout.addWidget(self.bins_box)
        layout.addStretch(1)

    def _spin(self, value):
        spin = QgsDoubleSpinBox()
        spin.setDecimals(1)
        spin.setRange(0.1, 200.0)
        spin.setValue(value)
        spin.setShowClearButton(False)
        spin.editingFinished.connect(self._emit)
        return spin

    def _emit(self, *_):
        if not self._loading:
            self.changed.emit()

    def _suggest_cell(self):
        if self.layer is not None:
            self.cell_size.setValue(aggregation.suggested_cell_size(self.layer))

    def _request_bins(self):
        self.binsRequested.emit(
            {"shape": self.shape.currentData(), "cell_size": self.cell_size.value(), "stat_field": self.stat_field.currentField() or None}
        )

    # -- API -------------------------------------------------------------------------------
    def set_layer(self, layer, cluster_supported):
        self.layer = layer
        is_point = geometry_kind(layer) == "point"
        self.stat_field.setLayer(layer)
        self._loading = True
        try:
            self.cell_size.setValue(aggregation.suggested_cell_size(layer))
        finally:
            self._loading = False
        units = layer.crs().mapUnits() if layer.crs().isValid() else None
        from qgis.core import QgsUnitTypes

        unit_name = QgsUnitTypes.toString(units) if units is not None else tr("unidades del mapa")
        self.cell_label.setText(tr("Tamaño de celda ({unit_name})").format(unit_name=unit_name))
        self.set_cluster_supported(cluster_supported and is_point, is_point)
        self.bins_box.setEnabled(is_point)

    def set_cluster_supported(self, supported, is_point=True):
        self.cluster_box.setEnabled(supported)
        if not is_point:
            self.notice.setText(tr("La agregación solo está disponible para capas de puntos."))
        elif not supported:
            self.notice.setText(tr("Esta simbología primaria no admite agrupamiento."))
        else:
            self.notice.setText(tr("Reduce el número de símbolos cuando hay muchos puntos."))

    def config(self):
        if not (self.cluster_box.isChecked() and self.cluster_box.isEnabled()):
            return {}
        return {
            "mode": "cluster",
            "tolerance": self.tolerance.value(),
            "min_size": self.min_size.value(),
            "max_size": self.max_size.value(),
            "color": self.color.color().name(),
            "show_count": self.show_count.isChecked(),
        }

    def load(self, config):
        config = config or {}
        self._loading = True
        try:
            active = config.get("mode") == "cluster"
            self.cluster_box.setChecked(active)
            self.cluster_box.setCollapsed(not active)
            self.tolerance.setValue(float(config.get("tolerance", 6.0)))
            self.min_size.setValue(float(config.get("min_size", 5.0)))
            self.max_size.setValue(float(config.get("max_size", 12.0)))
            self.color.setColor(QColor(config.get("color", "#3a6ea5")))
            self.show_count.setChecked(bool(config.get("show_count", True)))
        finally:
            self._loading = False

