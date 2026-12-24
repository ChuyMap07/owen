"""Controles de "Tamaño por escala" (pestaña Variar) y "Enmascaramiento" (pestaña Dibujo)."""

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qgis.core import QgsApplication, QgsMapLayerProxyModel, QgsProject
from qgis.gui import QgsFieldComboBox, QgsMapLayerComboBox

from ..compat import geometry_kind
from ..core import classification as cls
from ..core import masking, scale_sizes
from .class_view import FoldBox
from .panel_base import RendererPanel
from ..i18n import tr


def _number(text):
    """Número escrito por el usuario: admite ``1:50 000``, ``50,000`` como decimal y espacios."""
    text = str(text).strip()
    if ":" in text:
        text = text.split(":", 1)[1]
    text = text.replace(" ", "").replace("\u00a0", "").replace("%", "").replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def _format(value):
    return cls.format_number(value, 4, trim_zeros=True) if value != int(value) else str(int(value))


class _Group(QWidget):
    changed = pyqtSignal()

    def __init__(self, title, hint):
        super().__init__()
        self._loading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.box = FoldBox(title)
        self.box.setCheckable(True)
        self.box.setChecked(False)
        self.box.setCollapsed(True)
        self.box.toggled.connect(self._emit)
        layout.addWidget(self.box)
        self.inner = QVBoxLayout(self.box.body)
        self.inner.addWidget(RendererPanel.hint(hint))

    def _emit(self, *_):
        if not self._loading:
            self.changed.emit()

    @staticmethod
    def _tree(headers, height):
        tree = QTreeWidget()
        tree.setHeaderLabels(headers)
        tree.setRootIsDecorated(False)
        tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        tree.setMinimumHeight(height)
        return tree


class ScaleSizePanel(_Group):
    """Paradas de escala → tamaño."""

    def __init__(self, canvas=None):
        super().__init__(
            tr("Tamaño por escala"),
            tr("El tamaño cambia entre paradas según el logaritmo de la escala, como en ArcGIS Pro. Puntos: tamaño; líneas: ancho; polígonos: "
            "contorno. Doble clic en una celda para editarla."),
        )
        self.canvas = canvas
        self.mode = RendererPanel.compact(QComboBox(), 14)
        for key, title in scale_sizes.MODES.items():
            self.mode.addItem(title, key)
        self.mode.currentIndexChanged.connect(self._emit)
        form = RendererPanel.form()
        form.addRow(tr("Valores"), self.mode)
        self.inner.addLayout(form)
        self.tree = self._tree([tr("Escala 1:"), tr("Tamaño")], 110)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.inner.addWidget(self.tree)
        row = QHBoxLayout()
        self.add_button = QToolButton()
        self.add_button.setIcon(QgsApplication.getThemeIcon("/symbologyAdd.svg"))
        self.add_button.setToolTip(tr("Agregar una parada (en la escala actual del mapa, si no hay otra ahí)"))
        self.add_button.clicked.connect(lambda *_: self.add_stop())
        self.remove_button = QToolButton()
        self.remove_button.setIcon(QgsApplication.getThemeIcon("/symbologyRemove.svg"))
        self.remove_button.setToolTip(tr("Quitar la parada seleccionada (mínimo dos)"))
        self.remove_button.clicked.connect(lambda *_: self.remove_stop())
        self.current_button = QPushButton(tr("Escala actual"))
        self.current_button.setToolTip(tr("Pone la escala actual del mapa en la parada seleccionada"))
        self.current_button.clicked.connect(lambda *_: self._use_current_scale())
        self.current_button.setEnabled(canvas is not None)
        for widget in (self.add_button, self.remove_button, self.current_button):
            row.addWidget(widget)
        row.addStretch(1)
        self.inner.addLayout(row)
        self.load({})

    # -- datos ---------------------------------------------------------------
    def load(self, config):
        config = config or {}
        self._loading = True
        try:
            self.box.setChecked(scale_sizes.is_active(config))
            if scale_sizes.is_active(config):
                self.box.setCollapsed(False)
            self.mode.setCurrentIndex(max(0, self.mode.findData(config.get("mode", scale_sizes.PERCENT))))
            self._fill(config.get("stops") or [[10000, 100], [1000000, 50]])
        finally:
            self._loading = False

    def config(self):
        if not self.box.isChecked():
            return {}
        return {"enabled": True, "mode": self.mode.currentData(), "stops": [list(stop) for stop in self.stops]}

    def _fill(self, stops, select=None):
        self.stops = scale_sizes.sorted_stops({"stops": stops})
        previous, self._loading = self._loading, True
        try:
            self.tree.clear()
            for scale, value in self.stops:
                item = QTreeWidgetItem([_format(scale), _format(value)])
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
                self.tree.addTopLevelItem(item)
                if scale == select:
                    self.tree.setCurrentItem(item)
            self.remove_button.setEnabled(len(self.stops) > 2)
        finally:
            self._loading = previous

    # -- edición ---------------------------------------------------------------
    def _on_item_changed(self, item, column):
        if self._loading:
            return
        index = self.tree.indexOfTopLevelItem(item)
        value = _number(item.text(column))
        others = [scale for i, (scale, _) in enumerate(self.stops) if i != index]
        valid = value is not None and (value >= 0 if column else value > 0 and value not in others)
        if not valid:  # se vuelve al valor anterior
            self._fill(self.stops)
            return
        stop = list(self.stops[index])
        stop[column] = value
        self._replace(index, stop)

    def _replace(self, index, stop):
        stops = [list(s) for s in self.stops]
        stops[index] = stop
        self._fill(stops, stop[0])
        self._emit()

    def add_stop(self, scale=None):
        known = [s for s, _ in self.stops]
        if scale is None and self.canvas is not None and self.canvas.scale() > 0:
            scale = float(round(self.canvas.scale()))
        if scale is None or scale in known:
            scale = float(round((known[0] * known[1]) ** 0.5)) if len(known) > 1 else 1000.0
            while scale in known:
                scale += 1
        value = scale_sizes.value_at({"stops": self.stops}, scale)
        self._fill([*self.stops, (scale, round(value, 4))], scale)
        self._emit()

    def remove_stop(self):
        index = self.tree.indexOfTopLevelItem(self.tree.currentItem()) if self.tree.currentItem() else -1
        if index < 0 or len(self.stops) <= 2:
            return
        self._fill([stop for i, stop in enumerate(self.stops) if i != index])
        self._emit()

    def _use_current_scale(self):
        item = self.tree.currentItem()
        scale = float(round(self.canvas.scale())) if self.canvas is not None else 0
        if item is None or scale <= 0 or scale in [s for s, _ in self.stops]:
            return
        index = self.tree.indexOfTopLevelItem(item)
        self._replace(index, [scale, self.stops[index][1]])


class MaskingPanel(_Group):
    """Capas de máscara, relación por entidad y capas de símbolo enmascaradas."""

    ALL = ""

    def __init__(self):
        super().__init__(
            tr("Enmascaramiento"),
            tr("Oculta el símbolo donde hay polígonos de las capas de máscara. Puedes apagar esas capas, "
            "pero deben seguir en el proyecto. Un punto se oculta entero si su centro cae en la máscara."),
        )
        self.layer = None
        self.sources = self._tree([tr("Capas de máscara")], 80)
        self.sources.itemChanged.connect(self._on_sources_changed)
        self.inner.addWidget(self.sources)

        self.form = RendererPanel.form()
        self.relation = RendererPanel.compact(QComboBox(), 14)
        self.relation.addItem(tr("Todas las entidades"), self.ALL)
        self.relation.addItem(tr("Por entidad: campo en común"), masking.BY_FIELD)
        self.relation.addItem(tr("Por entidad: tabla de relación"), masking.BY_TABLE)
        self.relation.currentIndexChanged.connect(self._on_relation_changed)
        self.form.addRow(tr("Aplicar a"), self.relation)
        self.field = RendererPanel.compact(QgsFieldComboBox())
        self.mask_field = RendererPanel.compact(QgsFieldComboBox())
        self.table = RendererPanel.compact(QgsMapLayerComboBox())
        proxy = getattr(QgsMapLayerProxyModel, "Filter", QgsMapLayerProxyModel)
        self.table.setFilters(proxy.VectorLayer)
        self.table_field = RendererPanel.compact(QgsFieldComboBox())
        self.table_mask_field = RendererPanel.compact(QgsFieldComboBox())
        self.rows = {}
        for key, title, widget in (
            ("field", tr("Clave de esta capa"), self.field),
            ("mask_field", tr("Clave de la máscara"), self.mask_field),
            ("table", tr("Tabla de relación"), self.table),
            ("table_field", tr("Clave de la capa en la tabla"), self.table_field),
            ("table_mask_field", tr("Clave de la máscara en la tabla"), self.table_mask_field),
        ):
            label = QLabel(title)
            self.form.addRow(label, widget)
            self.rows[key] = (label, widget)
        self.table.layerChanged.connect(self._on_table_changed)
        for widget in (self.field, self.mask_field, self.table_field, self.table_mask_field):
            widget.fieldChanged.connect(self._emit)
        self.inner.addLayout(self.form)

        self.symbol_layers = self._tree([tr("Capas de símbolo que se ocultan")], 70)
        self.symbol_layers.itemChanged.connect(self._emit)
        self.inner.addWidget(self.symbol_layers)
        self._on_table_changed()
        self._update_rows()
        # Las capas de máscara pueden agregarse o quitarse con el panel abierto.
        project = QgsProject.instance()
        project.layersAdded.connect(self._on_project_layers)
        project.layersWillBeRemoved.connect(self._on_layers_leaving)
        project.layersRemoved.connect(self._on_project_layers)

    # -- datos ---------------------------------------------------------------
    def set_layer(self, layer, symbol_layer_count=1):
        self.layer = layer
        self._loading = True
        try:
            self.field.setLayer(layer)
            self._fill_sources([])
            self._fill_symbol_layers(symbol_layer_count, None)
        finally:
            self._loading = False

    def load(self, config):
        config = config or {}
        relation = config.get("relation") or {}
        self._loading = True
        try:
            self.box.setChecked(bool(config.get("enabled")))
            if config.get("enabled"):
                self.box.setCollapsed(False)
            self._fill_sources(config.get("sources") or [])
            self.relation.setCurrentIndex(max(0, self.relation.findData(relation.get("type", self.ALL))))
            if relation:
                self.field.setField(relation.get("field") or "")
                self.mask_field.setField(relation.get("mask_field") or "")
            if relation.get("type") == masking.BY_TABLE:
                self.table.setLayer(QgsProject.instance().mapLayer(relation.get("table") or ""))
                self._on_table_changed()
                self.table_field.setField(relation.get("table_field") or "")
                self.table_mask_field.setField(relation.get("table_mask_field") or "")
            self._fill_symbol_layers(self.symbol_layers.topLevelItemCount(), config.get("symbol_layers"))
            self._update_rows()
        finally:
            self._loading = False

    def config(self):
        if not self.box.isChecked():
            return {}
        kind = self.relation.currentData()
        relation = None
        if kind:
            relation = {"type": kind, "field": self.field.currentField(), "mask_field": self.mask_field.currentField()}
        if kind == masking.BY_TABLE:
            table = self.table.currentLayer()
            relation.update(table=table.id() if table is not None else "", table_field=self.table_field.currentField(),
                            table_mask_field=self.table_mask_field.currentField())
        chosen = self._checked(self.symbol_layers)
        everything = len(chosen) == self.symbol_layers.topLevelItemCount()
        return {"enabled": True, "sources": self._checked(self.sources), "relation": relation,
                "symbol_layers": None if everything else sorted(chosen)}

    # -- interno ---------------------------------------------------------------
    @staticmethod
    def _checked(tree):
        items = [tree.topLevelItem(i) for i in range(tree.topLevelItemCount())]
        return [item.data(0, Qt.ItemDataRole.UserRole) for item in items if item.checkState(0) == Qt.CheckState.Checked]

    @staticmethod
    def _add(tree, text, data, checked):
        item = QTreeWidgetItem([text])
        item.setData(0, Qt.ItemDataRole.UserRole, data)
        item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsUserCheckable)
        item.setCheckState(0, Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked)
        tree.addTopLevelItem(item)

    def _fill_sources(self, checked):
        previous, self._loading = self._loading, True
        try:
            self.sources.clear()
            project = QgsProject.instance()
            candidates = [layer for layer in project.mapLayers().values() if geometry_kind(layer) == "polygon"]
            own = self.layer.id() if self.layer is not None else None
            for layer in sorted(candidates, key=lambda item: item.name().lower()):
                if layer.id() != own:
                    self._add(self.sources, layer.name(), layer.id(), layer.id() in checked)
            # Una máscara que ya no está se conserva marcada: al aplicar se avisa, no se pierde en silencio.
            for layer_id in checked:
                if project.mapLayer(layer_id) is None:
                    self._add(self.sources, tr("(capa que ya no está en el proyecto)"), layer_id, True)
            self._update_mask_fields()
        finally:
            self._loading = previous

    def _fill_symbol_layers(self, count, checked):
        self.symbol_layers.clear()
        for index in range(max(1, count)):
            name = tr("Capa de símbolo {v}").format(v=index + 1) + (tr(" (la de abajo)") if index == 0 and count > 1 else "")
            self._add(self.symbol_layers, name, index, checked is None or index in checked)
        self.symbol_layers.setVisible(count > 1)

    def _on_layers_leaving(self, layer_ids):
        """Suelta las capas antes de que se borren (después ya no se pueden consultar)."""
        previous, self._loading = self._loading, True
        try:
            for combo in (self.field, self.mask_field, self.table_field, self.table_mask_field):
                if combo.layer() is not None and combo.layer().id() in layer_ids:
                    combo.setLayer(None)
            if self.layer is not None and self.layer.id() in layer_ids:
                self.layer = None
        finally:
            self._loading = previous

    def _on_project_layers(self, *_):
        if self.layer is None:
            return
        self._fill_sources(self._checked(self.sources))

    def _on_sources_changed(self, *_):
        if self._loading:
            return
        self._update_mask_fields()
        self._emit()

    def _update_mask_fields(self):
        checked = self._checked(self.sources)
        mask = QgsProject.instance().mapLayer(checked[0]) if checked else None
        if self.mask_field.layer() != mask:
            previous, self._loading = self._loading, True
            try:
                self.mask_field.setLayer(mask)
            finally:
                self._loading = previous

    def _on_table_changed(self, *_):
        table = self.table.currentLayer()
        previous, self._loading = self._loading, True
        try:
            for widget in (self.table_field, self.table_mask_field):
                widget.setLayer(table)
        finally:
            self._loading = previous
        self._emit()

    def _on_relation_changed(self, *_):
        self._update_rows()
        self._emit()

    def _update_rows(self):
        kind = self.relation.currentData()
        for key, widgets in self.rows.items():
            for widget in widgets:
                widget.setVisible(kind == masking.BY_TABLE or (kind == masking.BY_FIELD and not key.startswith("table")))
