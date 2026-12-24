"""Paneles de la fase 3: mapa de calor y gráficos."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import QCheckBox, QComboBox, QFormLayout, QFrame, QHBoxLayout, QLabel, QLineEdit, QScrollArea, QSlider, QVBoxLayout, QWidget
from qgis.core import QgsGradientColorRamp, QgsGradientStop, QgsHeatmapRenderer, QgsSingleSymbolRenderer
from qgis.gui import QgsColorButton, QgsDoubleSpinBox, QgsFieldExpressionWidget

from ..compat import geometry_kind
from ..core import advanced, data, renderers
from ..core.expressions import NORMALIZATIONS, NORMALIZE_FIELD, NORMALIZE_NONE, quote_field, source_expression
from .class_view import FitHeight, RampHistogram, Section, tab_page
from .field_list import FieldListWidget, make_scale_widget
from .panel_base import RendererPanel
from .widgets import numeric_field_filter
from ..i18n import tr

CHART_COLORS = ("#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#9c755f")
SIZE_FIXED, SIZE_SUM, SIZE_FIELD = "fixed", "sum", "field"
SIZE_MODES = {SIZE_FIXED: tr("Tamaño fijo"), SIZE_SUM: tr("Suma de campos seleccionados"), SIZE_FIELD: tr("Campo")}
QUALITY = {1: tr("Mejor"), 2: tr("Alta"), 3: "Normal", 4: tr("Rápida"), 5: tr("Más rápida")}


def default_heat_ramp():
    """Rampa que empieza transparente, como el mapa de calor de ArcGIS Pro."""
    stops = [
        QgsGradientStop(0.25, QColor("#fecc5c")),
        QgsGradientStop(0.5, QColor("#fd8d3c")),
        QgsGradientStop(0.75, QColor("#f03b20")),
    ]
    return QgsGradientColorRamp(QColor(255, 255, 178, 0), QColor("#bd0026"), False, stops)


def _spin(value, decimals=1, maximum=1000.0, step=1.0, unit=""):
    spin = QgsDoubleSpinBox()
    spin.setSuffix(f" {unit}" if unit else "")
    spin.setDecimals(decimals)
    spin.setRange(0.0, maximum)
    spin.setSingleStep(step)
    spin.setValue(value)
    spin.setShowClearButton(False)
    return spin


# ---------------------------------------------------------------------------
# Mapa de calor
# ---------------------------------------------------------------------------

class HeatmapPanel(RendererPanel):
    renderer_id = "heatmap"
    title = tr("Mapa de calor")
    description = tr("Muestra dónde se concentran los puntos, como una superficie continua de densidad.")
    icon_name = "/rendererHeatmapSymbol.svg"
    supports_variations = False
    supports_drawing = False
    has_layer_drawing = False
    supports_cluster = False

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        form = self.form()
        self.method = self.compact(QComboBox())
        self.method.addItem(tr("Dinámico"), False)
        self.method.addItem(tr("Constante"), True)
        self.method.setToolTip(tr("Dinámico: la densidad máxima se ajusta sola a la vista. Constante: usa siempre el valor que escribas."))
        self.method.currentIndexChanged.connect(self._on_method_changed)
        form.addRow(tr("Método"), self.method)
        self.maximum = _spin(0.0, 3, 1e12)
        self.maximum.setSpecialValueText(tr("Automático"))
        self.maximum.valueChanged.connect(self._show_maximum)
        self.maximum.editingFinished.connect(self.emit_changed)
        self.maximum_label = QLabel(tr("Densidad máxima"))
        form.addRow(self.maximum_label, self.maximum)

        self.radius = _spin(10.0, 1, 500.0)
        self.radius.editingFinished.connect(self.emit_changed)
        form.addRow(tr("Radio (mm)"), self.radius)

        self.fixed_radius = QCheckBox(tr("Bloquear radio en escala"))
        self.fixed_radius.setToolTip(tr("Bloquear radio en escala especificada: el radio mide eso en pantalla solo a esa escala; al acercar el mapa crece con él"))
        self.fixed_radius.toggled.connect(self._on_fixed_radius)
        form.addRow(self.fixed_radius)
        self.reference_scale = make_scale_widget(canvas)
        self.reference_scale.scaleChanged.connect(self.emit_changed)
        self.scale_label = QLabel(tr("Escala"))
        form.addRow(self.scale_label, self.reference_scale)

        self.weight = QgsFieldExpressionWidget()
        self.weight.setFilters(numeric_field_filter())
        self.weight.setAllowEmptyFieldName(True)
        self.weight.setToolTip(tr("Sin campo de peso, cada punto cuenta igual"))
        self.weight.fieldChanged.connect(self.emit_changed)
        form.addRow(tr("Campo de peso"), self.weight)

        self.ramp_button = self.make_ramp_button()
        self.ramp_button.setColorRamp(default_heat_ramp())
        self.ramp_button.colorRampChanged.connect(self._on_ramp_changed)
        form.addRow(tr("Esquema de color"), self.ramp_button)

        self.quality = QSlider(Qt.Orientation.Horizontal)  # QGIS: 5 = más rápida, 1 = mejor
        self.quality.setRange(1, 5)
        self.quality.setInvertedAppearance(True)
        self.quality.setInvertedControls(True)
        self.quality.setPageStep(1)
        self.quality.setValue(3)
        self.quality.valueChanged.connect(self._on_quality_changed)
        form.addRow(QLabel(tr("Calidad de renderización")))
        slider = QHBoxLayout()
        slider.addWidget(QLabel(tr("Más rápida")))
        slider.addWidget(self.quality, 1)
        slider.addWidget(QLabel(tr("Mejor")))
        form.addRow(slider)

        self.bar = RampHistogram()
        labels = self.form()
        self.min_label, self.max_label = QLineEdit(), QLineEdit()
        for edit, label, example in ((self.min_label, tr("Etiqueta inferior"), tr("Dispersa")), (self.max_label, tr("Etiqueta superior"), tr("Densa"))):
            edit.setPlaceholderText(example)
            edit.editingFinished.connect(self.emit_changed)
            edit.setEnabled(advanced.heatmap_has_legend())
            if not advanced.heatmap_has_legend():
                edit.setToolTip(tr("Esta versión de QGIS no muestra el mapa de calor en la leyenda"))
            labels.addRow(label, edit)
        page = tab_page(self.bar)
        page.layout().addLayout(labels)
        self.add_split(form, page)
        self._on_fixed_radius()
        self._show_maximum()
        self._on_ramp_changed()
        self._on_quality_changed()

    def _on_ramp_changed(self, *_):
        self.bar.set_range([], 0, 1, ramp=self.ramp_button.colorRamp())
        self.emit_changed()

    def _on_quality_changed(self, *_):
        self.quality.setToolTip(QUALITY[self.quality.value()])
        self.emit_changed()

    def _show_maximum(self, *_):
        """Un máximo escrito es el método Constante; 0 es el Dinámico."""
        if self.maximum.value() > 0 and not self.method.currentData():
            blocked = self.method.blockSignals(True)
            self.method.setCurrentIndex(1)
            self.method.blockSignals(blocked)
        for widget in (self.maximum, self.maximum_label):
            widget.setVisible(bool(self.method.currentData()))

    def _on_method_changed(self, *_):
        if not self.method.currentData():
            self.maximum.setValue(0)
        elif not self.maximum.value():
            self.maximum.setValue(1)
        self._show_maximum()
        self.emit_changed()

    def _on_fixed_radius(self, *_):
        for widget in (self.reference_scale, self.scale_label):
            widget.setVisible(self.fixed_radius.isChecked())
        self.emit_changed()

    def supports(self, layer):
        return geometry_kind(layer) == "point"

    def _prepare(self, layer):
        self._set_layer(layer)
        self.weight.setLayer(layer)

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._prepare(layer)
            self.weight.setField("")
            self.fixed_radius.setChecked(False)
            self.min_label.clear()
            self.max_label.clear()

    def load(self, layer, renderer, config):
        if not isinstance(renderer, QgsHeatmapRenderer):
            return False
        with self.loading():
            self._prepare(layer)
            scale = float(config.get("reference_scale") or 0) if config.get("renderer") == self.renderer_id else 0
            self.radius.setValue(renderer.radius() * 1000.0 / scale if scale else renderer.radius())
            self.fixed_radius.setChecked(bool(scale))
            if scale:
                self.reference_scale.setScale(scale)
            labels = config.get("labels") or ["", ""]
            self.min_label.setText(labels[0] or "")
            self.max_label.setText(labels[1] or "")
            self.weight.setExpression(renderer.weightExpression() or "")
            if renderer.colorRamp() is not None:
                self.ramp_button.setColorRamp(renderer.colorRamp())
            self.method.setCurrentIndex(int(renderer.maximumValue() > 0))
            self.maximum.setValue(renderer.maximumValue())
            self._show_maximum()
            self.quality.setValue(int(renderer.renderQuality()) or 1)  # QGIS lo da con decimales
        return True

    def build(self):
        field, is_expression, valid = self.weight.currentField()
        weight = None
        if field and valid:
            weight = field if is_expression else quote_field(field)
        scale = self.reference_scale.scale() if self.fixed_radius.isChecked() else 0
        labels = [self.min_label.text().strip(), self.max_label.text().strip()]
        renderer = advanced.build_heatmap(
            self.ramp_button.colorRamp(), self.radius.value(), weight, self.maximum.value(), self.quality.value(), scale, labels
        )
        return renderer, {"renderer": self.renderer_id, "reference_scale": scale, "labels": labels}


# ---------------------------------------------------------------------------
# Gráficos
# ---------------------------------------------------------------------------

class _Row(QWidget):
    """Renglón de *Apariencia*: nombre a la izquierda y control a la derecha; se oculta entero."""

    def __init__(self, layout, label, control=None, indent=0):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(indent, 1, 0, 1)
        row.setSpacing(4)
        self.label = QLabel(label) if isinstance(label, str) else label
        if control is None:
            row.addWidget(self.label)
        else:
            row.addWidget(self.label)
            row.addStretch(1)
            if control.maximumWidth() > 1000:  # los de ancho fijo (color, símbolo) se quedan como están
                control.setMinimumWidth(100)
                control.setMaximumWidth(100 if isinstance(control, QgsDoubleSpinBox) else 170)
            row.addWidget(control, 100)
        layout.addRow(self) if isinstance(layout, QFormLayout) else layout.addWidget(self)

    def set_label(self, text):
        self.label.setText(text)


class ChartsPanel(RendererPanel):
    renderer_id = "charts"
    title = tr("Gráficos")
    description = tr("Un gráfico de pastel o de barras en cada entidad, con un color por campo.")
    icon_name = "/propertyicons/diagram.svg"
    supports_cluster = False
    supports_variations = False
    has_layer_drawing = False

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.data_range = None  # [mínimo, máximo] del .lyrx; ``None`` = el de los datos
        form = self.form()
        self.chart_type = self.compact(QComboBox())
        for key, name in advanced.CHART_TYPES.items():
            self.chart_type.addItem(name, key)
        self.chart_type.setCurrentIndex(self.chart_type.findData(advanced.CHART_PIE))
        self.chart_type.currentIndexChanged.connect(self._on_type_changed)
        _Row(form, tr("Tipo de gráfico"), self.chart_type)
        self.field_list = FieldListWidget(CHART_COLORS, expression_button=False)
        self.field_list.changed.connect(self._on_source_changed)
        top = QVBoxLayout()
        top.addLayout(form)
        top.addWidget(self.field_list, 1)

        below = FitHeight()
        bottom = QScrollArea()
        bottom.setWidgetResizable(True)
        bottom.setFrameShape(QFrame.Shape.NoFrame)
        bottom.setWidget(below)
        layout = QVBoxLayout(below)
        layout.setContentsMargins(0, 0, 4, 0)
        self.background_button = self.make_symbol_button(tr("Símbolo de fondo"))
        self.background_button.changed.connect(self.emit_changed)
        self.normalization = self.compact(QComboBox())
        self.normalization.currentIndexChanged.connect(self._on_source_changed)
        self.normalization_row = _Row(layout, tr("Normalización"), self.normalization)
        _Row(layout, tr("Fondo"), self.background_button)
        form = self.section(layout, tr("Apariencia"), collapsed=False)
        self.size_mode = self.compact(QComboBox())
        for key, name in SIZE_MODES.items():
            self.size_mode.addItem(name, key)
        self.size_mode.currentIndexChanged.connect(self._on_source_changed)
        self.size_mode.currentIndexChanged.connect(self._on_options_changed)
        self.size_field = QgsFieldExpressionWidget()
        self.size_field.setFilters(numeric_field_filter())
        self.size_field.fieldChanged.connect(self._on_source_changed)
        self.bar_width = _spin(0.0, 2, 100.0, unit="mm")
        self.bar_width.setSpecialValueText(tr("Auto"))
        self.bar_width.setToolTip(tr("Automático: se reparte según el tamaño y el número de campos"))
        self.size = _spin(8.0, 2, 200.0, unit="mm")
        self.min_size = _spin(4.0, 2, 200.0, unit="mm")
        self.max_size = _spin(16.0, 2, 200.0, unit="mm")
        self.unbounded = QCheckBox(self)  # lo que se guarda; en el panel es la casilla contraria, como en ArcGIS Pro
        self.unbounded.hide()
        self.unbounded.toggled.connect(self._on_options_changed)
        self.limit_size = QCheckBox(tr("Tamaño máximo"))
        self.limit_size.setChecked(True)
        self.limit_size.setToolTip(tr("Sin marcar, el gráfico mínimo corresponde al valor mínimo y los demás crecen en proporción, sin tope"))
        self.limit_size.toggled.connect(lambda checked: self.unbounded.setChecked(not checked))
        self.unbounded.toggled.connect(lambda checked: self.limit_size.setChecked(not checked))
        self.spacing = _spin(0.0, 2, 100.0, unit="mm")
        for spin in (self.size, self.min_size, self.max_size, self.bar_width, self.spacing):
            spin.editingFinished.connect(self.emit_changed)
        self.flannery = QCheckBox(tr("Compensación (Flannery)"))
        self.flannery.setToolTip(tr("Compensación de apariencia: agranda un poco los círculos grandes, que el ojo tiende a ver más chicos"))
        self.flannery.toggled.connect(self._on_options_changed)
        self.outline_color = QgsColorButton()
        self.outline_color.setColor(QColor("#ffffff"))
        self.outline_color.setFixedWidth(58)
        self.outline_color.colorChanged.connect(self.emit_changed)
        self.outline_width = _spin(0.2, 2, 20.0, 0.1, unit="mm")
        self.outline_width.editingFinished.connect(self._show_outline)
        self.outline_width.editingFinished.connect(self.emit_changed)
        self.show_outline = QCheckBox(tr("Mostrar contorno de gráfico"))
        self.show_outline.setChecked(True)
        self.show_outline.toggled.connect(self._on_outline)
        self.axis = QCheckBox(tr("Mostrar ejes"))
        self.axis.toggled.connect(self.emit_changed)
        self.size_mode_row = _Row(form, tr("Tipo de tamaño"), self.size_mode)
        self.size_field_row = _Row(form, tr("Campo"), self.size_field)
        self.bar_width_row = _Row(form, tr("Ancho de barra"), self.bar_width)
        self.size_row = _Row(form, tr("Tamaño"), self.size)
        self.min_size_row = _Row(form, tr("Tamaño mínimo"), self.min_size)
        self.max_size_row = _Row(form, self.limit_size, self.max_size)
        self.flannery_row = _Row(form, self.flannery)
        self.size_legend = QCheckBox(tr("Mostrar leyenda"))
        self.size_legend.setToolTip(tr("Agrega a la leyenda de la capa el tamaño que corresponde a tres valores"))
        self.size_legend.toggled.connect(self._on_options_changed)
        self.legend_outline, self.legend_leader = QgsColorButton(), QgsColorButton()
        self.legend_title = ""  # el del .lyrx; ArcGIS Pro tampoco lo muestra en este panel
        self.legend_row = _Row(form, self.size_legend)
        self.legend_color_rows = []
        for button, name in ((self.legend_outline, tr("Color de contorno de leyenda")), (self.legend_leader, tr("Color de línea directriz"))):
            button.setColor(QColor(advanced.LEGEND_COLOR))
            button.setFixedWidth(58)
            button.colorChanged.connect(self.emit_changed)
            self.legend_color_rows.append(_Row(form, name, button, 10))
        self.spacing_row = _Row(form, tr("Espaciado de barras"), self.spacing)
        _Row(form, self.show_outline)
        self.outline_rows = [_Row(form, tr("Símbolo de contorno"), self.outline_color, 10), _Row(form, tr("Ancho del contorno"), self.outline_width, 10)]
        self.axis_row = _Row(form, self.axis)

        self.use_threshold = QCheckBox(tr("Usar umbral de división en zonas (%)"))
        self.use_threshold.setToolTip(tr("Junta en una sola porción las menores que este porcentaje del gráfico circular"))
        self.threshold = _spin(5.0, 1, 100.0)
        self.threshold_color, self.threshold_label = QgsColorButton(), QLineEdit(advanced.OTHER_SLICES_LABEL)
        self.threshold_color.setColor(QColor(advanced.OTHER_SLICES_COLOR))
        self.show_invalid = QCheckBox(tr("Mostrar valores no válidos"))
        self.show_invalid.setToolTip(tr("Dibuja un círculo liso donde todos los campos son nulos, cero o negativos"))
        self.invalid_color, self.invalid_label = QgsColorButton(), QLineEdit(advanced.INVALID_PIE_LABEL)
        self.invalid_color.setColor(QColor(advanced.INVALID_PIE_COLOR))
        self.advanced_page = QWidget(self)  # el panel principal la pone en «Opciones avanzadas de simbología», como ArcGIS Pro
        self.advanced_page.hide()
        self.slices_box = Section(tr("Gráfico circular"), False)
        slices = self.form()
        slices.setContentsMargins(16, 0, 0, 4)
        self.slices_box.body.setLayout(slices)
        advanced_layout = QVBoxLayout(self.advanced_page)
        advanced_layout.setContentsMargins(0, 0, 0, 0)
        advanced_layout.addWidget(self.slices_box)
        for box, widgets in ((self.use_threshold, (self.threshold, self.threshold_color, self.threshold_label)),
                             (self.show_invalid, (self.invalid_color, self.invalid_label))):
            row = QHBoxLayout()
            for widget in widgets:
                row.addWidget(widget, 1)
                widget.setEnabled(False)
                box.toggled.connect(widget.setEnabled)
                if isinstance(widget, QgsColorButton):
                    widget.setMinimumWidth(50)
                    widget.colorChanged.connect(self.emit_changed)
                else:
                    widget.editingFinished.connect(self.emit_changed)
            box.toggled.connect(self.emit_changed)
            slices.addRow(box)
            slices.addRow(row)  # a todo lo ancho: con la columna de nombres no cabía en QGIS LTR

        form = self.section(layout, tr("Líneas directrices"))
        self.avoid_overlap = QCheckBox(tr("Impedir superposición de gráficos"))
        self.avoid_overlap.setToolTip(tr("Los gráficos que no caben no se dibujan a esa escala"))
        self.avoid_overlap.toggled.connect(self.emit_changed)
        form.addRow(self.avoid_overlap)

        form = self.section(layout, tr("Opciones de visualización"))
        self.direction = self.compact(QComboBox())
        self.direction.addItem(tr("Sentido antihorario"), False)
        self.direction.addItem(tr("Sentido horario"), True)
        self.orientation = self.compact(QComboBox())
        self.orientation.addItem(tr("Columna"), False)
        self.orientation.addItem(tr("Barra"), True)
        self.start = self.compact(QComboBox())
        for angle, name in ((0, tr("Derecha")), (90, tr("Arriba")), (180, tr("Izquierda")), (270, tr("Abajo"))):
            self.start.addItem(name, angle)
        for combo in (self.start, self.direction, self.orientation):
            combo.currentIndexChanged.connect(self.emit_changed)
        self.direction_row = _Row(form, tr("Orientación"), self.direction)
        self.orientation_row = _Row(form, tr("Orientación"), self.orientation)
        self.start_row = _Row(form, tr("Empieza"), self.start)
        layout.addStretch(1)
        self.add_split(top, bottom)
        self.splitter.setSizes([300, 320])
        self._on_options_changed()

    @property
    def fields(self):
        return self.field_list.items

    def _on_source_changed(self, *_):
        """Otro campo de tamaño: el rango importado de ArcGIS ya no vale."""
        if not self._loading:
            self.data_range = None
            self.emit_changed()

    def _on_type_changed(self, *_):
        if not self._loading:  # como ArcGIS Pro: la leyenda viene marcada en las barras y sin marcar en los demás
            blocked = self.size_legend.blockSignals(True)
            self.size_legend.setChecked(self.chart_type.currentData() == advanced.CHART_BAR)
            self.size_legend.blockSignals(blocked)
        self._on_options_changed()

    def _on_options_changed(self, *_):
        chart = self.chart_type.currentData()
        is_bar, is_pie, is_stacked = (chart == kind for kind in (advanced.CHART_BAR, advanced.CHART_PIE, advanced.CHART_STACKED))
        mode = self.size_mode.currentData()
        scaled = mode != SIZE_FIXED
        self.size_mode_row.set_label(tr("Tipo de longitud") if is_stacked else tr("Tipo de tamaño"))
        self.size_mode.setItemText(0, tr("Longitud fija") if is_stacked else SIZE_MODES[SIZE_FIXED])
        self.size_row.set_label(tr("Longitud máxima") if is_bar else tr("Longitud") if is_stacked else tr("Tamaño"))
        self.min_size_row.set_label(tr("Longitud mínima") if is_stacked else tr("Tamaño mínimo"))
        self.limit_size.setText(tr("Longitud máxima") if is_stacked else tr("Tamaño máximo"))
        self.bar_width_row.set_label(tr("Ancho de barra") if is_bar else tr("Ancho"))
        for rows, visible in (
            ((self.size_mode_row,), not is_bar),  # en las barras el largo siempre es proporcional al valor
            ((self.size_row,), is_bar or not scaled),
            ((self.min_size_row, self.max_size_row), scaled and not is_bar),
            ((self.size_field_row,), mode == SIZE_FIELD and not is_bar),
            ((self.flannery_row,), scaled and is_pie),
            ((self.direction_row, self.start_row, self.slices_box), is_pie),
            ((self.orientation_row, self.bar_width_row), not is_pie),
            ((self.axis_row, self.spacing_row), is_bar),
            ((self.normalization_row,), not is_pie),
            ((self.legend_row, *self.legend_color_rows), scaled or is_bar),
        ):
            for row in rows:
                row.setVisible(visible)
        self.max_size.setEnabled(not self.unbounded.isChecked())
        for row in self.legend_color_rows:
            row.setEnabled(self.size_legend.isChecked())
        self.emit_changed()

    def _show_outline(self):
        """Un ancho 0 es lo mismo que no mostrar el contorno."""
        blocked = self.show_outline.blockSignals(True)
        self.show_outline.setChecked(self.outline_width.value() > 0)
        self.show_outline.blockSignals(blocked)
        for row in self.outline_rows:
            row.setEnabled(self.show_outline.isChecked())

    def _on_outline(self, shown):
        self.outline_width.setValue(0.2 if shown else 0)
        self._show_outline()
        self.emit_changed()

    def _prepare(self, layer, background):
        self._set_layer(layer)
        self.field_list.set_layer(layer)
        self.size_field.setLayer(layer)
        self.normalization.clear()
        self.normalization.addItem(NORMALIZATIONS[NORMALIZE_NONE], None)
        for field in layer.fields():
            if field.isNumeric():
                self.normalization.addItem(field.name(), field.name())
        self.legend_title = ""
        self.set_symbol_type(self.background_button, self.kind)
        self.background_button.setLayer(layer)
        self.background_button.setSymbol(background.clone())

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            background = template_symbol if renderers.is_compatible(template_symbol, layer) else renderers.default_symbol(layer)
            if self.kind == "polygon":
                background = renderers.default_background()
            self._prepare(layer, background)
            self.data_range = None
            numeric = [f.name() for f in layer.fields() if f.isNumeric() and f.name().lower() not in ("fid", "id", "objectid")]
            self.field_list.set_items({"field": name, "color": CHART_COLORS[i % len(CHART_COLORS)]} for i, name in enumerate(numeric[:3]))
            self.size_field.setField(numeric[0] if numeric else "")

    def load(self, layer, renderer, config):
        if config.get("renderer") != self.renderer_id or not isinstance(renderer, QgsSingleSymbolRenderer):
            return False
        with self.loading():
            self._prepare(layer, renderer.symbol())
            self.field_list.set_items(config.get("fields", []))
            self.chart_type.setCurrentIndex(max(0, self.chart_type.findData(config.get("chart_type"))))
            size_field = config.get("size_field")
            mode = SIZE_FIXED if not config.get("scaled") else SIZE_FIELD if size_field else SIZE_SUM
            self.size_mode.setCurrentIndex(self.size_mode.findData(mode))
            if size_field and config.get("size_is_expression"):
                self.size_field.setExpression(size_field)
            else:  # sin campo guardado se propone el primero, por si se cambia a "Campo"
                numeric = [f.name() for f in layer.fields() if f.isNumeric() and f.name().lower() not in ("fid", "id", "objectid")]
                self.size_field.setField(size_field or (numeric[0] if numeric else ""))
            self.size.setValue(float(config.get("size", 8)))
            self.min_size.setValue(float(config.get("min_size", 4)))
            self.max_size.setValue(float(config.get("max_size") or 16))
            if config.get("scaled") and config.get("chart_type") == advanced.CHART_BAR:  # hasta la 0.50 el largo podía estar en el máximo
                self.size.setValue(self.max_size.value())
                self.size_mode.setCurrentIndex(0)
            self.data_range = config.get("size_range") or None
            _mode, divisor = config.get("normalization") or (None, None)
            if divisor and self.normalization.findData(divisor) < 0:  # se ve el campo que falta en lugar de quitarlo en silencio
                self.normalization.addItem(tr("{divisor} (no existe)").format(divisor=divisor), divisor)
            self.normalization.setCurrentIndex(self.normalization.findData(divisor) if divisor else 0)
            self.size_legend.setChecked(bool(config.get("size_legend")))
            self.legend_outline.setColor(QColor(config.get("legend_outline") or advanced.LEGEND_COLOR))
            self.legend_leader.setColor(QColor(config.get("legend_leader") or advanced.LEGEND_COLOR))
            self.legend_title = config.get("legend_title") or ""
            self.unbounded.setChecked(bool(config.get("unbounded")))
            self.flannery.setChecked(bool(config.get("flannery")))
            self.start.setCurrentIndex(max(0, self.start.findData(int(config.get("start_angle") or 0))))
            self.direction.setCurrentIndex(1 if config.get("clockwise") else 0)
            self.orientation.setCurrentIndex(1 if config.get("horizontal") else 0)
            self.bar_width.setValue(float(config.get("bar_width") or 0))
            self.spacing.setValue(float(config.get("spacing") or 0))
            self.axis.setChecked(bool(config.get("show_axis")))
            self.outline_color.setColor(QColor(config.get("outline") or "#ffffff"))
            self.outline_width.setValue(float(config.get("outline_width", 0.2)))
            self._show_outline()
            threshold = config.get("slice_threshold")
            self.use_threshold.setChecked(threshold is not None)
            self.threshold.setValue(5.0 if threshold is None else float(threshold))
            self.threshold_color.setColor(QColor(config.get("threshold_color") or advanced.OTHER_SLICES_COLOR))
            self.threshold_label.setText(config.get("threshold_label") or advanced.OTHER_SLICES_LABEL)
            self.show_invalid.setChecked(bool(config.get("show_invalid")))
            self.invalid_color.setColor(QColor(config.get("invalid_color") or advanced.INVALID_PIE_COLOR))
            self.invalid_label.setText(config.get("invalid_label") or advanced.INVALID_PIE_LABEL)
            self.avoid_overlap.setChecked(bool(config.get("avoid_overlap")))
            self._on_options_changed()
        return True

    def _size_source(self):
        """``(campo o expresión, es_expresión)`` del tamaño, o ``(None, False)`` si es la suma de los campos."""
        if self.size_mode.currentData() != SIZE_FIELD or self.chart_type.currentData() == advanced.CHART_BAR:
            return None, False
        field, is_expression, valid = self.size_field.currentField()
        if not field or not valid:
            raise ValueError(tr("Elige el campo que define el tamaño de los gráficos."))
        return field, is_expression

    def _size_range(self, expression):
        """Valores que miden el tamaño mínimo y el máximo: los importados de ArcGIS o los de los datos."""
        values = [v for v in data.numeric_values(self.layer, expression) if v > 0]
        low, high = self.data_range or (None, None)
        if low is None:
            low = min(values) if self.unbounded.isChecked() and values else 0.0
        if high is None:
            high = max(values) if values else 1.0
        return low, high

    def _normalization(self):
        divisor = self.normalization.currentData()
        if not divisor or self.chart_type.currentData() == advanced.CHART_PIE:
            return [NORMALIZE_NONE, None]
        return [NORMALIZE_FIELD, divisor]

    def _normalized_fields(self):
        return advanced.normalized_items(self.fields, self._normalization())

    def _max_value(self):
        values = []
        for item in self._normalized_fields():
            values += data.numeric_values(self.layer, advanced.item_expression(item))
        return max(values) if values else 1.0

    def _style(self):
        """Opciones de dibujo que se guardan tal cual y se pasan a ``build_diagram_renderer``."""
        return {
            "normalization": self._normalization(),
            "size_legend": self.size_legend.isChecked(),
            "legend_outline": self.legend_outline.color().name(),
            "legend_leader": self.legend_leader.color().name(),
            "legend_title": self.legend_title,
            "flannery": self.flannery.isChecked(),
            "start_angle": self.start.currentData(),
            "clockwise": self.direction.currentData(),
            "horizontal": self.orientation.currentData(),
            "bar_width": self.bar_width.value(),
            "spacing": self.spacing.value(),
            "show_axis": self.axis.isChecked(),
            "outline": self.outline_color.color().name(),
            "outline_width": self.outline_width.value(),
            "slice_threshold": self.threshold.value() if self.use_threshold.isChecked() else None,
            "threshold_color": self.threshold_color.color().name(),
            "threshold_label": self.threshold_label.text(),
            "show_invalid": self.show_invalid.isChecked(),
            "invalid_color": self.invalid_color.color().name(),
            "invalid_label": self.invalid_label.text(),
        }

    def diagram_renderer(self):
        if not self.fields:
            raise ValueError(tr("Agrega al menos un campo al gráfico."))
        is_bar = self.chart_type.currentData() == advanced.CHART_BAR
        scaled = self.size_mode.currentData() != SIZE_FIXED and not is_bar
        options = self._style()
        if scaled:
            source, is_expression = self._size_source()
            expression = source_expression(source, is_expression) if source else advanced.sum_expression(self._normalized_fields())
            low, high = self._size_range(expression)
            options.update(size_expression=expression, min_total=low, max_total=high)
        return advanced.build_diagram_renderer(
            self.chart_type.currentData(),
            self.fields,
            size=self.size.value(),
            scaled=scaled,
            min_size=self.min_size.value(),
            max_size=None if self.unbounded.isChecked() else self.max_size.value(),
            max_value=self._max_value() if is_bar else None,
            **options,
        )

    def build(self):
        self.diagram_renderer()  # valida antes de tocar la capa
        renderer = QgsSingleSymbolRenderer(self.background_button.symbol().clone())
        size_field, size_is_expression = self._size_source()
        config = {
            "renderer": self.renderer_id,
            "chart_type": self.chart_type.currentData(),
            "fields": self.fields,
            "scaled": self.size_mode.currentData() != SIZE_FIXED and self.chart_type.currentData() != advanced.CHART_BAR,
            "size_field": size_field,
            "size_is_expression": size_is_expression,
            "size_range": self.data_range,
            "size": self.size.value(),
            "min_size": self.min_size.value(),
            "max_size": self.max_size.value(),
            "unbounded": self.unbounded.isChecked(),
            "avoid_overlap": self.avoid_overlap.isChecked(),
            **self._style(),
        }
        return renderer, config

    def after_apply(self, layer):
        advanced.apply_charts(layer, self.diagram_renderer(), self.avoid_overlap.isChecked())
