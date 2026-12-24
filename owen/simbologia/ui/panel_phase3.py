"""Paneles de la fase 3: mapa de calor y gráficos."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QSlider, QVBoxLayout, QWidget
from qgis.core import QgsGradientColorRamp, QgsGradientStop, QgsHeatmapRenderer, QgsSingleSymbolRenderer
from qgis.gui import QgsColorButton, QgsDoubleSpinBox, QgsFieldExpressionWidget

from ..compat import geometry_kind
from ..core import advanced, data, renderers
from ..core.expressions import quote_field, source_expression
from .class_view import RampHistogram, tab_page
from .field_list import FieldListWidget, make_scale_widget
from .panel_base import RendererPanel
from .widgets import numeric_field_filter

CHART_COLORS = ("#4e79a7", "#f28e2b", "#e15759", "#76b7b2", "#59a14f", "#edc948", "#b07aa1", "#9c755f")
SIZE_FIXED, SIZE_SUM, SIZE_FIELD = "fixed", "sum", "field"
SIZE_MODES = {SIZE_FIXED: "Tamaño fijo", SIZE_SUM: "Suma de campos seleccionados", SIZE_FIELD: "Campo"}
QUALITY = {1: "Mejor", 2: "Alta", 3: "Normal", 4: "Rápida", 5: "Más rápida"}


def default_heat_ramp():
    """Rampa que empieza transparente, como el mapa de calor de ArcGIS Pro."""
    stops = [
        QgsGradientStop(0.25, QColor("#fecc5c")),
        QgsGradientStop(0.5, QColor("#fd8d3c")),
        QgsGradientStop(0.75, QColor("#f03b20")),
    ]
    return QgsGradientColorRamp(QColor(255, 255, 178, 0), QColor("#bd0026"), False, stops)


def _spin(value, decimals=1, maximum=1000.0, step=1.0):
    spin = QgsDoubleSpinBox()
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
    title = "Mapa de calor"
    description = "Muestra dónde se concentran los puntos, como una superficie continua de densidad."
    icon_name = "/rendererHeatmapSymbol.svg"
    supports_variations = False
    supports_drawing = False
    supports_cluster = False

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        form = self.form()
        self.method = self.compact(QComboBox())
        self.method.addItem("Dinámico", False)
        self.method.addItem("Constante", True)
        self.method.setToolTip("Dinámico: la densidad máxima se ajusta sola a la vista. Constante: usa siempre el valor que escribas.")
        self.method.currentIndexChanged.connect(self._on_method_changed)
        form.addRow("Método", self.method)
        self.maximum = _spin(0.0, 3, 1e12)
        self.maximum.setSpecialValueText("Automático")
        self.maximum.valueChanged.connect(self._show_maximum)
        self.maximum.editingFinished.connect(self.emit_changed)
        self.maximum_label = QLabel("Densidad máxima")
        form.addRow(self.maximum_label, self.maximum)

        self.radius = _spin(10.0, 1, 500.0)
        self.radius.editingFinished.connect(self.emit_changed)
        form.addRow("Radio (mm)", self.radius)

        self.fixed_radius = QCheckBox("Bloquear radio en escala")
        self.fixed_radius.setToolTip("Bloquear radio en escala especificada: el radio mide eso en pantalla solo a esa escala; al acercar el mapa crece con él")
        self.fixed_radius.toggled.connect(self._on_fixed_radius)
        form.addRow(self.fixed_radius)
        self.reference_scale = make_scale_widget(canvas)
        self.reference_scale.scaleChanged.connect(self.emit_changed)
        self.scale_label = QLabel("Escala")
        form.addRow(self.scale_label, self.reference_scale)

        self.weight = QgsFieldExpressionWidget()
        self.weight.setFilters(numeric_field_filter())
        self.weight.setAllowEmptyFieldName(True)
        self.weight.setToolTip("Sin campo de peso, cada punto cuenta igual")
        self.weight.fieldChanged.connect(self.emit_changed)
        form.addRow("Campo de peso", self.weight)

        self.ramp_button = self.make_ramp_button()
        self.ramp_button.setColorRamp(default_heat_ramp())
        self.ramp_button.colorRampChanged.connect(self._on_ramp_changed)
        form.addRow("Esquema de color", self.ramp_button)

        self.quality = QSlider(Qt.Orientation.Horizontal)  # QGIS: 5 = más rápida, 1 = mejor
        self.quality.setRange(1, 5)
        self.quality.setInvertedAppearance(True)
        self.quality.setInvertedControls(True)
        self.quality.setPageStep(1)
        self.quality.setValue(3)
        self.quality.valueChanged.connect(self._on_quality_changed)
        form.addRow(QLabel("Calidad de renderización"))
        slider = QHBoxLayout()
        slider.addWidget(QLabel("Más rápida"))
        slider.addWidget(self.quality, 1)
        slider.addWidget(QLabel("Mejor"))
        form.addRow(slider)

        self.bar = RampHistogram()
        labels = self.form()
        self.min_label, self.max_label = QLineEdit(), QLineEdit()
        for edit, label, example in ((self.min_label, "Etiqueta inferior", "Dispersa"), (self.max_label, "Etiqueta superior", "Densa")):
            edit.setPlaceholderText(example)
            edit.editingFinished.connect(self.emit_changed)
            edit.setEnabled(advanced.heatmap_has_legend())
            if not advanced.heatmap_has_legend():
                edit.setToolTip("Esta versión de QGIS no muestra el mapa de calor en la leyenda")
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

class ChartsPanel(RendererPanel):
    renderer_id = "charts"
    title = "Gráficos"
    description = "Un gráfico de pastel o de barras en cada entidad, con un color por campo."
    icon_name = "/propertyicons/diagram.svg"
    supports_cluster = False

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.data_range = None  # [mínimo, máximo] del .lyrx; ``None`` = el de los datos
        form = self.form()
        self.chart_type = self.compact(QComboBox())
        for key, name in advanced.CHART_TYPES.items():
            self.chart_type.addItem(name, key)
        self.chart_type.currentIndexChanged.connect(self._on_options_changed)
        form.addRow("Tipo de gráfico", self.chart_type)
        self.field_list = FieldListWidget(CHART_COLORS)
        self.field_list.changed.connect(self._on_source_changed)
        top = QVBoxLayout()
        top.addLayout(form)
        top.addWidget(self.field_list, 1)

        bottom = QWidget()
        layout = QVBoxLayout(bottom)
        layout.setContentsMargins(0, 0, 0, 0)
        form = self.form()
        self.background_button = self.make_symbol_button("Símbolo de fondo")
        self.background_button.changed.connect(self.emit_changed)
        form.addRow("Fondo", self.background_button)
        layout.addLayout(form)
        form = self.section(layout, "Apariencia", collapsed=False)
        self.size_mode = self.compact(QComboBox())
        for key, name in SIZE_MODES.items():
            self.size_mode.addItem(name, key)
        self.size_mode.currentIndexChanged.connect(self._on_source_changed)
        self.size_mode.currentIndexChanged.connect(self._on_options_changed)
        form.addRow("Tipo de tamaño", self.size_mode)
        self.size_field = QgsFieldExpressionWidget()
        self.size_field.setFilters(numeric_field_filter())
        self.size_field.fieldChanged.connect(self._on_source_changed)
        self.size_field_label = QLabel("Campo del tamaño")
        form.addRow(self.size_field_label, self.size_field)
        self.size = _spin(8.0, 2, 200.0)
        self.size.editingFinished.connect(self.emit_changed)
        self.size_label = QLabel("Tamaño (mm)")
        form.addRow(self.size_label, self.size)
        sizes = QHBoxLayout()
        self.min_size = _spin(4.0, 2, 200.0)
        self.max_size = _spin(16.0, 2, 200.0)
        for spin in (self.min_size, self.max_size):
            spin.editingFinished.connect(self.emit_changed)
        self.to_label = QLabel("a")
        sizes.addWidget(self.min_size, 1)
        sizes.addWidget(self.to_label)
        sizes.addWidget(self.max_size, 1)
        self.range_label = QLabel("De (mm)")
        form.addRow(self.range_label, sizes)

        self.unbounded = QCheckBox("Sin tamaño máximo")
        self.unbounded.setToolTip("El gráfico mínimo corresponde al valor mínimo y los demás crecen en proporción, sin tope")
        self.flannery = QCheckBox("Compensación (Flannery)")
        for box in (self.unbounded, self.flannery):
            box.toggled.connect(self._on_options_changed)
            form.addRow("", box)

        self.start = self.compact(QComboBox())
        for angle, name in ((0, "Derecha"), (90, "Arriba"), (180, "Izquierda"), (270, "Abajo")):
            self.start.addItem(name, angle)
        self.direction = self.compact(QComboBox())
        self.direction.addItem("Sentido antihorario", False)
        self.direction.addItem("Sentido horario", True)
        self.orientation = self.compact(QComboBox())
        self.orientation.addItem("Vertical", False)
        self.orientation.addItem("Horizontal", True)
        for combo in (self.start, self.direction, self.orientation):
            combo.currentIndexChanged.connect(self.emit_changed)
        self.bar_width = _spin(0.0, 2, 100.0)
        self.bar_width.setSpecialValueText("Automático")
        self.spacing = _spin(0.0, 2, 100.0)
        for spin in (self.bar_width, self.spacing):
            spin.editingFinished.connect(self.emit_changed)
        self.axis = QCheckBox("Mostrar ejes")
        self.axis.toggled.connect(self.emit_changed)
        self.pie_rows, self.bar_rows = [], []
        for rows, label, widget in (
            (self.pie_rows, "Empieza", self.start), (self.pie_rows, "Sentido", self.direction),
            (self.bar_rows, "Orientación", self.orientation), (self.bar_rows, "Ancho de barra (mm)", self.bar_width),
            (self.bar_rows, "Espaciado entre barras (mm)", self.spacing), (self.bar_rows, "", self.axis),
        ):
            title = QLabel(label)
            form.addRow(title, widget)
            rows += [title, widget]

        self.use_threshold = QCheckBox("Umbral de división (%)")
        self.use_threshold.setToolTip("Junta en una sola porción las menores que este porcentaje del pastel")
        self.threshold = _spin(5.0, 1, 100.0)
        self.threshold_color, self.threshold_label = QgsColorButton(), QLineEdit(advanced.OTHER_SLICES_LABEL)
        self.threshold_color.setColor(QColor(advanced.OTHER_SLICES_COLOR))
        self.show_invalid = QCheckBox("Mostrar valores no válidos")
        self.show_invalid.setToolTip("Dibuja un pastel liso donde todos los campos son nulos, cero o negativos")
        self.invalid_color, self.invalid_label = QgsColorButton(), QLineEdit(advanced.INVALID_PIE_LABEL)
        self.invalid_color.setColor(QColor(advanced.INVALID_PIE_COLOR))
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
            form.addRow(box)
            form.addRow(row)  # a todo lo ancho: con la columna de nombres no cabía en QGIS LTR
            self.pie_rows += [box, *widgets]

        outline = QHBoxLayout()
        self.outline_color = QgsColorButton()
        self.outline_color.setColor(QColor("#ffffff"))
        self.outline_color.setMinimumWidth(50)
        self.outline_color.colorChanged.connect(self.emit_changed)
        self.outline_width = _spin(0.2, 2, 20.0, 0.1)
        self.outline_width.setToolTip("Ancho en mm; 0 = sin contorno")
        self.outline_width.editingFinished.connect(self.emit_changed)
        outline.addWidget(self.outline_color, 1)
        outline.addWidget(self.outline_width, 1)
        form.addRow("Contorno de gráfico", outline)

        self.avoid_overlap = QCheckBox("Impedir superposición de gráficos")
        self.avoid_overlap.setToolTip("Los gráficos que no caben no se dibujan a esa escala")
        self.avoid_overlap.toggled.connect(self.emit_changed)
        self.section(layout, "Opciones de visualización").addRow(self.avoid_overlap)
        layout.addStretch(1)
        self.add_split(top, bottom)
        self._on_options_changed()

    @property
    def fields(self):
        return self.field_list.items

    def _on_source_changed(self, *_):
        """Otro campo de tamaño: el rango importado de ArcGIS ya no vale."""
        if not self._loading:
            self.data_range = None
            self.emit_changed()

    def _on_options_changed(self, *_):
        chart = self.chart_type.currentData()
        is_bar, is_pie = chart == advanced.CHART_BAR, chart == advanced.CHART_PIE
        mode = self.size_mode.currentData()
        scaled = mode != SIZE_FIXED
        for widgets, visible in (
            ((self.size, self.size_label), not scaled),
            ((self.min_size, self.max_size, self.range_label, self.to_label), scaled),
            ((self.size_field, self.size_field_label), mode == SIZE_FIELD and not is_bar),
            ((self.unbounded,), scaled and not is_bar),
            ((self.flannery,), scaled and is_pie),
            (self.pie_rows, is_pie),
            (self.bar_rows, not is_pie),
        ):
            for widget in widgets:
                widget.setVisible(visible)
        self.min_size.setEnabled(not is_bar)  # en las barras el largo parte de cero
        self.max_size.setEnabled(is_bar or not self.unbounded.isChecked())
        self.emit_changed()

    def _prepare(self, layer, background):
        self._set_layer(layer)
        self.field_list.set_layer(layer)
        self.size_field.setLayer(layer)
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
            self.data_range = config.get("size_range") or None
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
        if self.size_mode.currentData() != SIZE_FIELD:
            return None, False
        field, is_expression, valid = self.size_field.currentField()
        if not field or not valid:
            raise ValueError("Elige el campo que define el tamaño de los gráficos.")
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

    def _max_value(self):
        values = []
        for item in self.fields:
            values += data.numeric_values(self.layer, advanced.item_expression(item))
        return max(values) if values else 1.0

    def _style(self):
        """Opciones de dibujo que se guardan tal cual y se pasan a ``build_diagram_renderer``."""
        return {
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
            raise ValueError("Agrega al menos un campo al gráfico.")
        scaled = self.size_mode.currentData() != SIZE_FIXED
        is_bar = self.chart_type.currentData() == advanced.CHART_BAR
        options = self._style()
        if scaled and not is_bar:
            source, is_expression = self._size_source()
            expression = source_expression(source, is_expression) if source else advanced.sum_expression(self.fields)
            low, high = self._size_range(expression)
            options.update(size_expression=expression, min_total=low, max_total=high)
        return advanced.build_diagram_renderer(
            self.chart_type.currentData(),
            self.fields,
            size=self.size.value(),
            scaled=scaled,
            min_size=self.min_size.value(),
            max_size=None if self.unbounded.isChecked() and not is_bar else self.max_size.value(),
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
            "scaled": self.size_mode.currentData() != SIZE_FIXED,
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
