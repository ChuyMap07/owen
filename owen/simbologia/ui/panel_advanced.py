"""Paneles de la fase 2: símbolos proporcionales, colores sin clasificar, bivariantes y densidad de puntos."""

import random
import re

from qgis.PyQt.QtCore import QRectF, QSize, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsGradientColorRamp,
    QgsGraduatedSymbolRenderer,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsProject,
    QgsProperty,
    QgsRuleBasedRenderer,
    QgsSingleSymbolRenderer,
)
from qgis.gui import QgsColorDialog, QgsDoubleSpinBox, QgsMapLayerComboBox

from ..core import advanced, color_schemes
from ..core import classification as cls
from ..core import data, ramps, renderers, variation
from ..core.aggregation import render_unit_millimeters
from ..core.class_table import COLOR_TARGETS, FILL
from . import theme
from .class_view import INNER_TABS, ClassHistogram, RampHistogram, style_tabs, tab_page
from .field_list import FieldListWidget, OutsideSymbol, make_scale_widget
from .panel_base import RendererPanel
from .sources import NumericSource
from .widgets import polygon_layer_filter
from ..i18n import tr


def _size_spin(value, maximum=500.0):
    spin = QgsDoubleSpinBox()
    spin.setDecimals(2)
    spin.setRange(0.0, maximum)
    spin.setSingleStep(0.5)
    spin.setValue(value)
    spin.setShowClearButton(False)
    return spin


def _default_numeric(layer):
    skip = ("fid", "objectid", "id", "ogc_fid", "gid")
    numeric = [f.name() for f in layer.fields() if f.isNumeric()]
    for name in numeric:
        if name.lower() not in skip:
            return name
    return numeric[0] if numeric else None


def _numeric_fields(layer):
    skip = ("fid", "objectid", "id", "ogc_fid", "gid")
    return [f.name() for f in layer.fields() if f.isNumeric() and f.name().lower() not in skip]


# ---------------------------------------------------------------------------
# Símbolos proporcionales
# ---------------------------------------------------------------------------

class ProportionalPanel(RendererPanel):
    renderer_id = "proportional_symbols"
    has_layer_drawing = False
    title = tr("Símbolos proporcionales")
    description = tr("El tamaño del símbolo crece de forma continua con el valor, sin clases.")
    icon_name = "/rendererGraduatedSymbol.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        form = self.form()
        classes = self.form()
        self.source = NumericSource(form, data_range=True, range_form=classes, parent=self)
        self.source.sourceChanged.connect(self._on_source_changed)
        self.source.rangeChanged.connect(self._on_range_changed)

        self.unit = self.compact(QComboBox())
        self.unit.addItem(tr("<Desconocido>"), None)
        for key, (name, _) in advanced.REAL_UNITS.items():
            self.unit.addItem(name, key)
        self.unit.setToolTip(tr("Si el dato es una medida del terreno, el símbolo se dibuja con ese tamaño real"))
        self.unit.currentIndexChanged.connect(self._on_mode_changed)
        form.addRow(tr("Unidad"), self.unit)
        self.representation = self.compact(QComboBox())
        self.representation.currentIndexChanged.connect(self.emit_changed)
        self.representation_label = QLabel(tr("Los datos representan"))
        form.addRow(self.representation_label, self.representation)

        self.template_button = self.make_symbol_button(tr("Plantilla de símbolo"))
        self.template_button.changed.connect(self._on_template_changed)
        form.addRow(tr("Plantilla"), self.template_button)

        self.min_size = _size_spin(2.0)
        self.max_size = _size_spin(12.0)
        for spin in (self.min_size, self.max_size):
            spin.editingFinished.connect(self.emit_changed)
        self.size_label = QLabel(tr("Tamaño mínimo (mm)"))
        form.addRow(self.size_label, self.min_size)
        self.unbounded = QCheckBox(self)  # lo que se guarda; en el panel es la casilla contraria, como en ArcGIS Pro
        self.unbounded.hide()
        self.unbounded.toggled.connect(self._on_mode_changed)
        self.limit_size = QCheckBox(tr("Tamaño máximo (mm)"))
        self.limit_size.setChecked(True)
        self.limit_size.setToolTip(tr("Sin marcar, el símbolo mínimo corresponde al valor mínimo y los demás crecen en proporción, sin tope"))
        self.limit_size.toggled.connect(lambda checked: self.unbounded.setChecked(not checked))
        self.unbounded.toggled.connect(lambda checked: self.limit_size.setChecked(not checked))
        form.addRow(self.limit_size, self.max_size)

        self.scale = self.compact(QComboBox())
        for key, name in variation.SCALE_TYPES.items():
            self.scale.addItem(name, key)
        self.scale.setToolTip(tr("Lineal: el diámetro es proporcional al valor. Proporcional al área: el área lo es. "
                              "Flannery compensa la tendencia a subestimar los círculos grandes."))
        self.scale.currentIndexChanged.connect(self.emit_changed)
        form.addRow(tr("Apariencia"), self.scale)

        self.background_button = self.make_symbol_button(tr("Símbolo de fondo"))
        self.background_button.changed.connect(self.emit_changed)
        self.background_label = QLabel(tr("Fondo"))
        form.addRow(self.background_label, self.background_button)

        self.legend_count = QSpinBox()
        self.legend_count.setRange(0, 10)
        self.legend_count.setSpecialValueText(tr("Automático"))
        self.legend_count.valueChanged.connect(self.emit_changed)
        self.legend_label = QLabel(tr("Recuento de leyendas"))
        classes.addRow(self.legend_label, self.legend_count)
        self.outside = OutsideSymbol()
        self.outside.changed.connect(self.emit_changed)
        classes.addRow(self.outside)
        self.summary = self.hint("")
        classes.addRow(self.summary)

        self.histogram = RampHistogram(wedge=True)
        self.histogram.rangeEdited.connect(self._on_histogram_edited)
        more = self.add_more_menu([(tr("Refrescar valores"), self._on_source_changed)], [(tr("Mostrar valores nulos"), self.outside.check)], place=False)
        self.tabs = QTabWidget()
        style_tabs(self.tabs, INNER_TABS)
        self.tabs.addTab(tab_page(classes), tr("Clases"))
        self.tabs.addTab(tab_page(self.histogram, more), tr("Histograma"))
        self.tabs.setCurrentIndex(1)
        self.add_split(form, self.tabs)

    def _refresh_histogram(self):
        symbol = self.template_button.symbol()
        self.histogram.set_range(self.source.values, *self.source.data_range(), color=symbol.color() if symbol is not None else None)

    def _on_template_changed(self):
        self._refresh_histogram()
        self.emit_changed()

    def _on_range_changed(self):
        self._refresh_histogram()
        self.emit_changed()

    def _on_histogram_edited(self, low, high):
        self.source.set_range(low, high)
        self.emit_changed()

    def _on_mode_changed(self, *_):
        real = self.unit.currentData() is not None
        for widget in (self.min_size, self.scale, self.unbounded):
            widget.setEnabled(not real)
        self.max_size.setEnabled(not real and not self.unbounded.isChecked())
        self.limit_size.setEnabled(not real)
        self.legend_count.setEnabled(not real)
        self.representation.setEnabled(real)
        self.emit_changed()

    def _prepare(self, layer, template, background=None, outside=None):
        self._set_layer(layer)
        self.source.set_layer(layer)
        template_kind = "point" if self.kind == "polygon" else self.kind
        self.set_symbol_type(self.template_button, template_kind)
        self.template_button.setLayer(layer)
        self.template_button.setSymbol(template.clone())
        is_polygon = self.kind == "polygon"
        self.background_button.setVisible(is_polygon)
        self.background_label.setVisible(is_polygon)
        self.set_symbol_type(self.background_button, "polygon")
        self.background_button.setSymbol((background or renderers.default_background()).clone())
        self.size_label.setText(tr("Ancho mínimo (mm)") if self.kind == "line" else tr("Tamaño mínimo (mm)"))
        self.limit_size.setText(tr("Ancho máximo (mm)") if self.kind == "line" else tr("Tamaño máximo (mm)"))
        self.representation.clear()
        for key, name in advanced.REPRESENTATIONS["line" if self.kind == "line" else "point"].items():
            self.representation.addItem(name, key)
        for widget in (self.legend_count, self.legend_label):
            widget.setVisible(self.kind == "point")  # QGIS solo tiene leyenda de tamaños para puntos
        self.outside.prepare(layer, self.kind, *(outside or (None, None)))

    def _default_template(self, symbol):
        if self.kind == "polygon":
            return symbol if isinstance(symbol, QgsMarkerSymbol) else renderers.default_marker()
        return symbol if renderers.is_compatible(symbol, self.layer) else renderers.default_symbol(self.layer)

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            self._prepare(layer, self._default_template(template_symbol))
            low, high = (0.3, 4.0) if self.kind == "line" else (2.0, 12.0)
            self.min_size.setValue(low)
            self.max_size.setValue(high)
            self.unbounded.setChecked(False)
            self.unit.setCurrentIndex(0)
            self.legend_count.setValue(0)
            self._on_mode_changed()
            self.source.set_field(_default_numeric(layer) or "")
            self._reload()

    def _reload(self):
        try:
            self.source.load_values()
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self.source.reset_range()
        self._update_summary()

    def _on_source_changed(self):
        if self._loading:
            return
        with self.loading():
            self._reload()
        self.emit_changed()

    def _update_summary(self):
        self._refresh_histogram()
        stats = cls.statistics(self.source.values)
        if stats["count"]:
            fmt = lambda v: cls.format_number(v, 2, trim_zeros=True)  # noqa: E731
            self.summary.setText(tr("{v} valores · mín. {v2} · máx. {v3}").format(v=stats['count'], v2=fmt(stats['minimum']), v3=fmt(stats['maximum'])))
        else:
            self.summary.setText(tr("El campo no tiene valores numéricos."))

    def load(self, layer, renderer, config):
        if config.get("renderer") != self.renderer_id or not isinstance(
            renderer, (QgsSingleSymbolRenderer, QgsCategorizedSymbolRenderer)
        ):
            return False
        outside = None
        if isinstance(renderer, QgsCategorizedSymbolRenderer):
            categories = renderer.categories()
            if len(categories) != 2:
                return False
            symbol = categories[0].symbol().clone()
            outside = (categories[1].symbol().clone(), categories[1].label())
        else:
            symbol = renderer.symbol().clone()
        self._set_layer(layer)
        background = None
        if self.kind == "polygon":
            template = renderers.size_marker_from(symbol) or renderers.default_marker()
            background = renderers.background_from(symbol)
        else:
            template = symbol.clone()
        if isinstance(template, QgsMarkerSymbol):
            template.setDataDefinedSize(QgsProperty())
        if config.get("unit"):  # el botón muestra la plantilla en milímetros, no en metros del terreno
            for reset in ("setSizeUnit", "setWidthUnit"):
                if hasattr(template, reset):
                    getattr(template, reset)(render_unit_millimeters())
        if isinstance(template, QgsLineSymbol):
            template.setDataDefinedWidth(QgsProperty())
        with self.loading():
            self._prepare(layer, template, background, outside)
            self.source.load_config(config)
            self.min_size.setValue(float(config.get("min_size", 2)))
            self.max_size.setValue(float(config.get("max_size") or 12))
            self.unbounded.setChecked(bool(config.get("unbounded")))
            self.unit.setCurrentIndex(max(0, self.unit.findData(config.get("unit"))))
            self.representation.setCurrentIndex(max(0, self.representation.findData(config.get("representation"))))
            self.legend_count.setValue(int(config.get("legend_count") or 0))
            self._on_mode_changed()
            self.scale.setCurrentIndex(max(0, self.scale.findData(config.get("scale", variation.SCALE_LINEAR))))
            try:
                self.source.load_values()
            except ValueError:
                self.source.values = []
            self._update_summary()
        return True

    def build(self):
        expression = self.source.value_expression()
        if expression is None:
            raise ValueError(tr("Elige un campo numérico."))
        data_min, data_max = self.source.data_range()
        if data_max <= data_min:
            raise ValueError(tr("El máximo del rango de datos debe ser mayor que el mínimo."))
        unit = self.unit.currentData()
        unbounded = self.unbounded.isChecked()
        renderer = advanced.build_proportional(
            self.kind,
            self.template_button.symbol(),
            expression,
            data_min,
            data_max,
            self.min_size.value(),
            None if unbounded else self.max_size.value(),
            self.scale.currentData(),
            self.background_button.symbol() if self.kind == "polygon" else None,
            advanced.legend_values(data_min, data_max, self.legend_count.value()),
            (unit, self.representation.currentData()) if unit else None,
            self.outside.value(),
        )
        config = {"renderer": self.renderer_id, "min_size": self.min_size.value(), "max_size": self.max_size.value(), "scale": self.scale.currentData(),
                  "unbounded": unbounded, "unit": unit, "representation": self.representation.currentData() if unit else None,
                  "legend_count": self.legend_count.value()}
        config.update(self.source.config())
        return renderer, config


# ---------------------------------------------------------------------------
# Colores sin clasificar
# ---------------------------------------------------------------------------

DEFAULT_CONTINUOUS = ("#fff5d6", "#9e2a2b")


class UnclassedColorsPanel(RendererPanel):
    renderer_id = "unclassed_colors"
    title = tr("Colores sin clasificar")
    description = tr("El color cambia de forma continua con el valor, sin clases.")
    icon_name = "/rendererGraduatedSymbol.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        form = self.form()
        bottom = self.form()
        self.source = NumericSource(form, data_range=True, range_form=bottom, parent=self)
        self.source.sourceChanged.connect(self._on_source_changed)
        self.source.rangeChanged.connect(self._on_look_changed)

        self.ramp_button = self.make_ramp_button()
        self.ramp_button.setColorRamp(QgsGradientColorRamp(QColor(DEFAULT_CONTINUOUS[0]), QColor(DEFAULT_CONTINUOUS[1])))
        self.ramp_button.colorRampChanged.connect(self._on_look_changed)
        form.addRow(tr("Esquema de color"), self.ramp_button)

        self.color_target = self.compact(QComboBox())
        for key, name in COLOR_TARGETS.items():
            self.color_target.addItem(name, key)
        self.color_target.setToolTip(tr("Parte del polígono que recibe el esquema de color"))
        self.color_target.currentIndexChanged.connect(self.emit_changed)
        self.target_label = QLabel(tr("Aplicar a"))
        form.addRow(self.target_label, self.color_target)

        self.template_button = self.make_symbol_button(tr("Plantilla de símbolo"))
        self.template_button.changed.connect(self.emit_changed)
        form.addRow(tr("Plantilla"), self.template_button)

        self.outside = OutsideSymbol()
        self.outside.setToolTip(tr("Los valores fuera del rango toman el color del extremo, salvo que les pongas un símbolo"))
        self.outside.changed.connect(self.emit_changed)
        self.section(form, tr("Valores nulos")).addRow(self.outside)

        self.stops = QSpinBox()
        self.stops.setRange(2, 10)
        self.stops.setValue(5)
        self.stops.valueChanged.connect(self.emit_changed)
        bottom.addRow(tr("Valores en la leyenda"), self.stops)
        self.decimals = QSpinBox()
        self.decimals.setRange(0, 10)
        self.decimals.setValue(2)
        self.decimals.valueChanged.connect(self.emit_changed)
        bottom.addRow(tr("Decimales"), self.decimals)
        self.summary = self.hint("")
        bottom.addRow(self.summary)

        self.histogram = RampHistogram()
        self.histogram.rangeEdited.connect(self._on_histogram_edited)
        more = self.add_more_menu([(tr("Invertir esquema de colores"), self._reverse_ramp), (tr("Refrescar valores"), self._on_source_changed)],
                                  [(tr("Mostrar valores nulos"), self.outside.check)], place=False)
        page = tab_page(self.histogram, more)
        page.layout().addLayout(bottom)
        self.add_split(form, page)

    def _refresh_histogram(self):
        self.histogram.set_range(self.source.values, *self.source.data_range(), ramp=self.ramp_button.colorRamp())

    def _on_look_changed(self, *_):
        self._refresh_histogram()
        self.emit_changed()

    def _on_histogram_edited(self, low, high):
        self.source.set_range(low, high)
        self.emit_changed()

    def _reverse_ramp(self):
        ramp = self.ramp_button.colorRamp().clone()
        ramp.invert()
        self.ramp_button.setColorRamp(ramp)  # avisa con colorRampChanged

    def _prepare(self, layer, template, outside=None):
        self._set_layer(layer)
        self.source.set_layer(layer)
        self.set_symbol_type(self.template_button, self.kind)
        self.template_button.setLayer(layer)
        self.template_button.setSymbol(template.clone())
        for widget in (self.color_target, self.target_label):
            widget.setVisible(self.kind == "polygon")
        self.outside.prepare(layer, self.kind, *(outside or (None, None)))

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            template = template_symbol if renderers.is_compatible(template_symbol, layer) else renderers.default_symbol(layer)
            template = template.clone()
            variation.clear_symbol(template, [variation.COLOR])
            self._prepare(layer, template)
            self.source.set_field(_default_numeric(layer) or "")
            self._reload()

    def _reload(self):
        try:
            self.source.load_values()
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self.source.reset_range()
        self._refresh_histogram()
        self.summary.setText(tr("{values} valores numéricos").format(values=len(self.source.values)))

    def _on_source_changed(self):
        if self._loading:
            return
        with self.loading():
            self._reload()
        self.emit_changed()

    def load(self, layer, renderer, config):
        if config.get("renderer") != self.renderer_id or not isinstance(renderer, QgsGraduatedSymbolRenderer):
            return False
        all_ranges = renderer.ranges()
        ranges, _, special = renderers.split_special_ranges(all_ranges)
        if not ranges:
            return False
        outside = (special.symbol().clone(), special.label()) if special is not None else None
        template = ranges[0].symbol().clone()
        variation.clear_symbol(template, [variation.COLOR])
        with self.loading():
            self._prepare(layer, template, outside)
            self.color_target.setCurrentIndex(max(0, self.color_target.findData(config.get("target", FILL))))
            self.source.load_config(config)
            ramp = ramps.ramp_from_config(config.get("ramp")) or renderer.sourceColorRamp()
            if ramp is not None:
                self.ramp_button.setColorRamp(ramp)
            self.stops.setValue(int(config.get("legend_stops", len(ranges))))
            self.decimals.setValue(int(config.get("decimals", 2)))
            try:
                self.source.load_values()
                self.summary.setText(tr("{values} valores numéricos").format(values=len(self.source.values)))
            except ValueError as error:
                self.summary.setText(f"⚠ {error}")
            self._refresh_histogram()
        return True

    def build(self):
        expression = self.source.value_expression()
        if expression is None:
            raise ValueError(tr("Elige un campo numérico."))
        data_min, data_max = self.source.data_range()
        ramp = self.ramp_button.colorRamp()
        if data_max < data_min or (data_max == data_min and self.outside.value()):
            raise ValueError(tr("El máximo del rango de datos debe ser mayor que el mínimo."))
        target = self.color_target.currentData() if self.kind == "polygon" else FILL
        renderer = advanced.build_unclassed(
            self.template_button.symbol(), expression, data_min, data_max, ramp, self.stops.value(), self.decimals.value(), self.kind,
            target, self.outside.value(),
        )
        config = {
            "renderer": self.renderer_id,
            "ramp": ramps.ramp_to_config(ramp),
            "legend_stops": self.stops.value(),
            "decimals": self.decimals.value(),
            "target": target,
        }
        config.update(self.source.config())
        return renderer, config


# ---------------------------------------------------------------------------
# Colores bivariantes
# ---------------------------------------------------------------------------

BIVARIATE_METHODS = (cls.QUANTILE, cls.EQUAL_INTERVAL, cls.NATURAL_BREAKS, cls.GEOMETRIC_INTERVAL, cls.MANUAL)


class BivariateGrid(QWidget):
    """Vista previa de la leyenda en cuadrícula, con el recuento de entidades por celda."""

    cellClicked = pyqtSignal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.colors = {}
        self.counts = {}
        self.count = 3
        self.x_name = tr("Campo 1")
        self.y_name = tr("Campo 2")

    def set_data(self, colors, counts, count, x_name, y_name):
        self.colors, self.counts, self.count = colors, counts, count
        self.x_name, self.y_name = x_name, y_name
        self.update()

    def _geometry(self):
        """``(izquierda, arriba, lado)`` de la cuadrícula."""
        side = min(self.height() - 40, self.width() - 60)
        return (self.width() - side) / 2 + 10, 8, side

    def cell_at(self, px, py):
        left, top, side = self._geometry()
        if side <= 0 or not (left <= px < left + side and top <= py < top + side):
            return None
        cell = side / self.count
        return int((px - left) / cell), self.count - 1 - int((py - top) / cell)

    def mouseReleaseEvent(self, event):  # noqa: N802
        position = event.position() if hasattr(event, "position") else event.pos()
        cell = self.cell_at(position.x(), position.y())
        if cell is not None and event.button() == Qt.MouseButton.LeftButton:
            self.cellClicked.emit(*cell)

    def paintEvent(self, event):  # noqa: N802
        painter = QPainter(self)
        palette = self.palette()
        text = palette.color(QPalette.ColorRole.WindowText)
        left, top, side = self._geometry()
        if side <= 0 or not self.colors:
            return
        cell = side / self.count
        for (x, y), color in self.colors.items():
            rect = QRectF(left + x * cell, top + (self.count - 1 - y) * cell, cell - 2, cell - 2)
            painter.fillRect(rect, color)
            count = self.counts.get((x, y))
            if count is not None:
                painter.setPen(QColor("#000000") if color.lightness() > 140 else QColor("#ffffff"))
                painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, str(count))
        painter.setPen(text)
        painter.drawText(QRectF(left, top + side + 4, side, 18), Qt.AlignmentFlag.AlignCenter, f"{self.x_name} →")
        painter.save()
        painter.translate(left - 6, top + side / 2)
        painter.rotate(-90)
        painter.drawText(QRectF(-side / 2, -18, side, 18), Qt.AlignmentFlag.AlignCenter, f"{self.y_name} →")
        painter.restore()


def _breaks_text(breaks):
    return "; ".join(repr(float(b))[:-2] if float(b).is_integer() else repr(float(b)) for b in breaks)


def parse_breaks(text):
    """``"30; 120; 400"`` → límites superiores. Admite espacios o punto y coma; el decimal es el punto."""
    try:
        breaks = [float(part) for part in re.split(r"[;\s]+", text.strip()) if part]
    except ValueError as error:
        raise ValueError(tr("Cortes no válidos «{text}»: escribe números separados por punto y coma.").format(text=text)) from error
    if any(b <= a for a, b in zip(breaks, breaks[1:])):
        raise ValueError(tr("Los cortes «{text}» deben ir de menor a mayor.").format(text=text))
    return breaks


def _scheme_icon(scheme, count=3, side=42):
    """Cuadrícula de 3 x 3 del esquema, como en la lista de ArcGIS Pro."""
    pixmap = QPixmap(side, side)
    painter = QPainter(pixmap)
    cell = side / count
    for x in range(count):
        for y in range(count):
            painter.fillRect(QRectF(x * cell, (count - 1 - y) * cell, cell + 1, cell + 1), advanced.bivariate_color(scheme, x, y, count))
    painter.end()
    return QIcon(pixmap)


class BivariatePanel(RendererPanel):
    renderer_id = "bivariate_colors"
    title = tr("Colores bivariantes")
    description = tr("Combina dos campos numéricos en una cuadrícula de colores para ver cómo se relacionan.")
    icon_name = "/rendererCategorizedSymbol.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.x_values, self.y_values, self.pairs = [], [], []
        form = self.form()
        self.x_source = NumericSource(form, label=tr("Campo 1"), suffix=" 1", parent=self)
        self.y_source = NumericSource(form, label=tr("Campo 2"), suffix=" 2", parent=self)
        for source in (self.x_source, self.y_source):
            source.sourceChanged.connect(self._on_source_changed)

        self.method = self.compact(QComboBox())
        for key in BIVARIATE_METHODS:
            self.method.addItem(cls.METHODS[key], key)
        self.method.currentIndexChanged.connect(self._refresh_and_apply)
        form.addRow(tr("Método"), self.method)

        self.grid_size = self.compact(QComboBox())
        for n in (2, 3, 4):
            self.grid_size.addItem(f"{n} x {n}", n)
        self.grid_size.setCurrentIndex(1)
        self.grid_size.currentIndexChanged.connect(self._refresh_and_apply)
        form.addRow(tr("Tamaño de cuadrícula"), self.grid_size)

        self.scheme = self.compact(QComboBox())
        self.scheme.setIconSize(QSize(42, 42))
        for key, (name, _) in advanced.BIVARIATE_SCHEMES.items():
            self.scheme.addItem(_scheme_icon(key), name, key)
        self.scheme.currentIndexChanged.connect(self._on_scheme_changed)
        form.addRow(tr("Esquema de color"), self.scheme)

        self.template_button = self.make_symbol_button(tr("Plantilla de símbolo"))
        self.template_button.changed.connect(self.emit_changed)
        form.addRow(tr("Plantilla"), self.template_button)

        self.tabs = QTabWidget()
        style_tabs(self.tabs, INNER_TABS)
        self.x_breaks, self.y_breaks = QLineEdit(), QLineEdit()
        self.histograms = []
        for index, edit in enumerate((self.x_breaks, self.y_breaks)):
            edit.setToolTip(tr("Límite superior de cada clase, separados por punto y coma. Al editarlos el método pasa a Manual."))
            edit.textEdited.connect(self._on_breaks_typed)
            edit.editingFinished.connect(self._on_breaks_edited)
            histogram = ClassHistogram()
            histogram.breaksEdited.connect(lambda breaks, edit=edit: self._on_histogram_edited(edit, breaks))
            self.histograms.append(histogram)
            page = tab_page(histogram)
            row = self.form()
            row.addRow(tr("Valores superiores"), edit)
            page.layout().addLayout(row)
            self.tabs.addTab(page, tr("Histograma {v}").format(v=index + 1))
            self.tabs.setTabToolTip(index, tr("Campo {v} Histograma").format(v=index + 1))
        self._breaks_typed = False

        legend = QWidget()
        legend_layout = QVBoxLayout(legend)
        legend_layout.setContentsMargins(0, 0, 0, 0)
        fields = self.section(legend_layout, tr("Campos"), collapsed=False)
        self.x_label, self.y_label = QLineEdit(), QLineEdit()
        for edit, label in ((self.x_label, tr("Campo 1 →")), (self.y_label, tr("Campo 2 ↑"))):
            edit.setPlaceholderText(tr("Nombre del campo"))
            edit.setToolTip(tr("Nombre del campo en la leyenda"))
            edit.editingFinished.connect(self._refresh_and_apply)
            fields.addRow(label, edit)
        self.custom_colors = {}
        self.grid = BivariateGrid()
        self.grid.setToolTip(tr("Clic en una celda para cambiar su color"))
        self.grid.cellClicked.connect(self._edit_cell)
        legend_layout.addWidget(self.grid)
        self.summary = self.hint("")
        legend_layout.addWidget(self.summary)
        self.outside = OutsideSymbol(tr("Mostrar entidades sin datos"), tr("<sin datos>"))
        self.outside.changed.connect(self.emit_changed)
        legend_layout.addWidget(self.outside)
        legend_layout.addStretch(1)
        more = self.add_more_menu(
            [(tr("Girar los colores 90°"), self.rotate_colors), (tr("Restablecer los colores"), self.reset_colors), (tr("Refrescar valores"), self._on_source_changed)],
            [(tr("Mostrar entidades sin datos"), self.outside.check)], place=False,
        )
        self.tabs.addTab(tab_page(legend, more), tr("Leyenda"))
        self.tabs.setCurrentIndex(2)
        self.add_split(form, self.tabs)

    def _on_histogram_edited(self, edit, breaks):
        edit.setText(_breaks_text(breaks))
        self._breaks_typed = True
        self._on_breaks_edited()

    def _refresh_histograms(self, x_breaks, y_breaks):
        """Cada corte lleva el color de su campo: la fila o la columna de la cuadrícula donde el otro es el más bajo."""
        n = self.grid_size.currentData()
        scheme = self.scheme.currentData()
        for index, (histogram, values, breaks) in enumerate(zip(self.histograms, (self.x_values, self.y_values), (x_breaks, y_breaks))):
            colors = [advanced.bivariate_color(scheme, *((i, 0) if index == 0 else (0, i)), n) for i in range(n)]
            histogram.set_data(values, cls.Classification(values[0] if values else 0.0, list(breaks)), colors)

    def _prepare(self, layer, template, outside=None):
        self._set_layer(layer)
        self.x_source.set_layer(layer)
        self.y_source.set_layer(layer)
        self.set_symbol_type(self.template_button, self.kind)
        self.template_button.setLayer(layer)
        self.template_button.setSymbol(template.clone())
        self.outside.prepare(layer, self.kind, *(outside or (None, None)))

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            template = template_symbol if renderers.is_compatible(template_symbol, layer) else renderers.default_symbol(layer)
            self._prepare(layer, template)
            fields = _numeric_fields(layer)
            self.x_source.set_field(fields[0] if fields else "")
            self.y_source.set_field(fields[1] if len(fields) > 1 else (fields[0] if fields else ""))
            self.custom_colors = {}
            self.x_label.clear()
            self.y_label.clear()
            if self.method.currentData() == cls.MANUAL:
                self.method.setCurrentIndex(0)
            self._reload()

    def load(self, layer, renderer, config):
        if config.get("renderer") != self.renderer_id or not isinstance(renderer, QgsCategorizedSymbolRenderer):
            return False
        categories = renderer.categories()
        template = categories[0].symbol().clone() if categories else renderers.default_symbol(layer)
        outside = next(((c.symbol().clone(), c.label()) for c in categories if str(c.value() or "") == ""), None)
        with self.loading():
            self._prepare(layer, template, outside)
            self.x_source.load_config(config.get("x", {}))
            self.y_source.load_config(config.get("y", {}))
            self.grid_size.setCurrentIndex(max(0, self.grid_size.findData(config.get("classes", 3))))
            self.method.setCurrentIndex(max(0, self.method.findData(config.get("method", cls.QUANTILE))))
            self.scheme.setCurrentIndex(max(0, self.scheme.findData(config.get("scheme"))))
            self.custom_colors = {tuple(int(i) for i in key.split("-")): color for key, color in (config.get("colors") or {}).items()}
            self.x_label.setText(config.get("x_label") or "")
            self.y_label.setText(config.get("y_label") or "")
            self.x_breaks.setText(_breaks_text(config.get("x_breaks") or []))
            self.y_breaks.setText(_breaks_text(config.get("y_breaks") or []))
            self._reload()
        return True

    def _reload(self):
        try:
            self.x_values = self.x_source.load_values()
            self.y_values = self.y_source.load_values()
            x_expr, y_expr = self.x_source.value_expression(), self.y_source.value_expression()
            self.pairs = data.paired_values(self.layer, x_expr, y_expr) if x_expr and y_expr else []
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self._refresh_preview()

    def _on_source_changed(self):
        if self._loading:
            return
        self._reload()
        self.emit_changed()

    def _refresh_and_apply(self, *_):
        if self._loading:
            return
        self._refresh_preview()
        self.emit_changed()

    def _on_scheme_changed(self, *_):
        if self._loading:
            return
        self.custom_colors = {}
        self._refresh_and_apply()

    def _on_breaks_typed(self, *_):
        self._breaks_typed = True

    def _on_breaks_edited(self):
        if self._loading or not self._breaks_typed:
            return
        self._breaks_typed = False
        with self.loading():
            self.method.setCurrentIndex(self.method.findData(cls.MANUAL))
        self._refresh_and_apply()

    def _edit_cell(self, x, y):
        current = self.grid.colors.get((x, y))
        color = QgsColorDialog.getColor(QColor(current), self, tr("Color de la clase"))
        if color.isValid():
            self.set_cell_color(x, y, color.name())

    def rotate_colors(self):
        rotated = color_schemes.rotate_cells(self.grid.colors, self.grid_size.currentData())
        self.custom_colors = {key: QColor(color).name() for key, color in rotated.items()}
        self._refresh_and_apply()

    def reset_colors(self):
        self.custom_colors = {}
        self._refresh_and_apply()

    def set_cell_color(self, x, y, color):
        self.custom_colors[(x, y)] = color
        self._refresh_and_apply()

    def _breaks(self):
        n = self.grid_size.currentData()
        method = self.method.currentData()
        if method == cls.MANUAL:
            x, y = parse_breaks(self.x_breaks.text()), parse_breaks(self.y_breaks.text())
            if len(x) != n or len(y) != n:
                raise ValueError(tr("Escribe {n} cortes en cada campo (el último es el máximo).").format(n=n))
            return x, y
        x = cls.classify(self.x_values, method, n).breaks
        y = cls.classify(self.y_values, method, n).breaks
        return x, y

    def _names(self):
        x_source, _ = self.x_source.source()
        y_source, _ = self.y_source.source()
        return self.x_label.text().strip() or x_source or tr("Campo 1"), self.y_label.text().strip() or y_source or tr("Campo 2")

    def _refresh_preview(self):
        n = self.grid_size.currentData()
        scheme = self.scheme.currentData()
        colors = {(x, y): advanced.bivariate_color(scheme, x, y, n) for x in range(n) for y in range(n)}
        colors.update({key: QColor(color) for key, color in self.custom_colors.items() if key in colors})
        counts = {}
        message = tr("{pairs} entidades con ambos valores").format(pairs=len(self.pairs))
        if self.x_values and self.y_values:
            try:
                x_breaks, y_breaks = self._breaks()
            except ValueError as error:
                x_breaks = y_breaks = []
                message = f"⚠ {error}"
            if len(x_breaks) == n and len(y_breaks) == n:
                if self.method.currentData() != cls.MANUAL:
                    self.x_breaks.setText(_breaks_text(x_breaks))
                    self.y_breaks.setText(_breaks_text(y_breaks))
                for x, y in self.pairs:
                    key = (cls.class_index(x, x_breaks), cls.class_index(y, y_breaks))
                    counts[key] = counts.get(key, 0) + 1
                counts = {key: counts.get(key, 0) for key in colors}
            elif not message.startswith("⚠"):
                message = tr("⚠ Algún campo no tiene valores distintos suficientes para esa cuadrícula.")
        else:
            x_breaks = y_breaks = []
        self._refresh_histograms(x_breaks, y_breaks)
        x_name, y_name = self._names()
        self.grid.set_data(colors, counts, n, x_name, y_name)
        self.summary.setText(message)

    def build(self):
        x_expr, y_expr = self.x_source.value_expression(), self.y_source.value_expression()
        if not x_expr or not y_expr:
            raise ValueError(tr("Elige los dos campos numéricos."))
        n = self.grid_size.currentData()
        x_breaks, y_breaks = self._breaks()
        if len(x_breaks) != n or len(y_breaks) != n:
            raise ValueError(tr("Algún campo no tiene valores distintos suficientes para esa cuadrícula. Usa una cuadrícula menor."))
        x_name, y_name = self._names()
        renderer = advanced.build_bivariate(
            self.template_button.symbol(), x_expr, x_breaks, y_expr, y_breaks, self.scheme.currentData(), x_name, y_name,
            self.custom_colors, self.outside.value(),
        )
        config = {
            "renderer": self.renderer_id,
            "x": self.x_source.config(),
            "y": self.y_source.config(),
            "classes": n,
            "method": self.method.currentData(),
            "scheme": self.scheme.currentData(),
            "colors": {f"{x}-{y}": color for (x, y), color in self.custom_colors.items() if x < n and y < n},
            "x_label": self.x_label.text().strip(),
            "y_label": self.y_label.text().strip(),
        }
        config.update(x_breaks=x_breaks, y_breaks=y_breaks)
        return renderer, config


# ---------------------------------------------------------------------------
# Densidad de puntos
# ---------------------------------------------------------------------------

DOT_COLORS = ("#d7191c", "#2c7bb6", "#1a9641", "#fdae61", "#7b3294", "#636363")


class DotDensityPanel(RendererPanel):
    renderer_id = "dot_density"
    title = tr("Densidad de puntos")
    supports_variations = False
    has_layer_drawing = False
    supports_cluster = False
    description = tr("Dibuja puntos al azar dentro de cada polígono: cada punto representa una cantidad.")
    icon_name = "/mIconPointLayer.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.field_list = FieldListWidget(DOT_COLORS)
        self.field_list.changed.connect(self._on_fields_changed)

        form = self.form()
        self.dot_size = _size_spin(0.8, 20)
        self.dot_size.editingFinished.connect(self.emit_changed)
        form.addRow(tr("Tamaño de puntos (mm)"), self.dot_size)
        value_row = QHBoxLayout()
        self.dot_value = QgsDoubleSpinBox()
        self.dot_value.setDecimals(4)
        self.dot_value.setRange(0.0001, 1e12)
        self.dot_value.setValue(1)
        self.dot_value.setShowClearButton(False)
        self.dot_value.editingFinished.connect(self._on_dot_changed)
        suggest = QToolButton()
        suggest.setIcon(theme.tool_icon("/mActionRefresh.svg"))
        suggest.setToolTip(tr("Sugerir un valor según los datos"))
        suggest.clicked.connect(lambda: self._suggest_value())
        value_row.addWidget(self.dot_value, 1)
        value_row.addWidget(suggest)
        form.addRow(tr("Valor de puntos"), value_row)

        self.density = self.compact(QComboBox())
        for key, name in advanced.DENSITY_MODES.items():
            self.density.addItem(name, key)
        self.density.setToolTip(tr("Qué cambia al acercar o alejar el mapa para que la densidad se vea igual"))
        self.density.currentIndexChanged.connect(self._on_density_changed)
        form.addRow(tr("Mantener densidad"), self.density)
        self.reference_scale = make_scale_widget(canvas)
        self.reference_scale.scaleChanged.connect(self.emit_changed)
        self.scale_label = QLabel(tr("Escala de referencia"))
        form.addRow(self.scale_label, self.reference_scale)

        self.background_button = self.make_symbol_button(tr("Símbolo de fondo"))
        self.background_button.changed.connect(self.emit_changed)
        form.addRow(tr("Fondo"), self.background_button)

        bottom = QWidget()
        layout = QVBoxLayout(bottom)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(form)
        labels = self.section(layout, tr("Etiquetas"), collapsed=False)
        self.dot_name = QLineEdit(tr("punto"))
        self.unit = QLineEdit()
        self.unit.setPlaceholderText(tr("por ejemplo: personas"))
        for edit, label in ((self.dot_name, tr("Símbolo")), (self.unit, tr("Unidad"))):
            edit.setToolTip(tr("Texto de la leyenda: 1 punto = 100 personas"))
            edit.editingFinished.connect(self._on_dot_changed)
            labels.addRow(label, edit)
        self.preview = QLabel()
        labels.addRow(tr("Vista previa"), self.preview)

        placement = self.section(layout, tr("Colocación de puntos"), collapsed=False)
        self.seed = QSpinBox()
        self.seed.setRange(1, 999999)
        self.seed.setValue(1000)
        self.seed.setToolTip(tr("Otro número reparte los puntos de otra manera; con el mismo, siempre igual"))
        self.seed.valueChanged.connect(self.emit_changed)
        again = QToolButton()
        again.setIcon(theme.tool_icon("/mActionRefresh.svg"))
        again.setToolTip(tr("Regenerar colocación de puntos"))
        again.clicked.connect(lambda *_: self.seed.setValue(random.randint(1, 9999)))
        seed_row = QHBoxLayout()
        seed_row.addWidget(self.seed, 1)
        seed_row.addWidget(again)
        placement.addRow(tr("Valor de inicialización"), seed_row)

        self.advanced_page = QWidget(self)  # el panel principal la pone en «Opciones avanzadas de simbología», como ArcGIS Pro
        self.advanced_page.hide()
        advanced_layout = QVBoxLayout(self.advanced_page)
        advanced_layout.setContentsMargins(0, 0, 0, 0)
        masking = self.section(advanced_layout, tr("Enmascaramiento"), collapsed=False)
        self.mask = self.compact(QgsMapLayerComboBox())
        self.mask.setFilters(polygon_layer_filter())
        self.mask.setAllowEmptyLayer(True)
        self.mask.setLayer(None)
        self.mask.setToolTip(tr("Los polígonos de esta capa limitan dónde caen los puntos (p. ej. lagos o zona urbana)"))
        self.mask.layerChanged.connect(self._on_mask_changed)
        masking.addRow(tr("Capa de control"), self.mask)
        self.mask_mode = self.compact(QComboBox())
        for key, name in advanced.MASK_MODES.items():
            self.mask_mode.addItem(name, key)
        self.mask_mode.currentIndexChanged.connect(self.emit_changed)
        self.mask_label = QLabel(tr("Puntos"))
        masking.addRow(self.mask_label, self.mask_mode)

        self.summary = self.hint("")
        layout.addWidget(self.summary)
        layout.addStretch(1)
        self.add_split(self.field_list.rows(), bottom)
        self._on_density_changed()
        self._on_mask_changed()
        self._update_preview()

    def _update_preview(self):
        value = cls.format_number(self.dot_value.value(), 4, trim_zeros=True)
        self.preview.setText(f"1 {self.dot_name.text().strip() or tr('punto')} = {value} {self.unit.text().strip()}".rstrip())

    def _on_dot_changed(self):
        self._update_preview()
        self.emit_changed()

    def _on_mask_changed(self, *_):
        for widget in (self.mask_mode, self.mask_label):
            widget.setVisible(self.mask.currentLayer() is not None)
        self.emit_changed()

    @property
    def fields(self):
        return self.field_list.items

    def _on_fields_changed(self):
        self._update_summary()
        self.emit_changed()

    def _update_summary(self):
        self.summary.setText("" if self.fields else tr("Agrega al menos un campo."))
        self._update_preview()

    def _on_density_changed(self, *_):
        scaled = self.density.currentData() != advanced.DENSITY_FIXED
        for widget in (self.reference_scale, self.scale_label):
            widget.setVisible(scaled)
        self.emit_changed()

    def supports(self, layer):
        return super().supports(layer) and self.kind_of(layer) == "polygon"

    @staticmethod
    def kind_of(layer):
        from ..compat import geometry_kind

        return geometry_kind(layer)

    def _prepare(self, layer, background):
        self._set_layer(layer)
        self.field_list.set_layer(layer)
        self.mask.setExceptedLayerList([layer])
        self.set_symbol_type(self.background_button, "polygon")
        self.background_button.setLayer(layer)
        self.background_button.setSymbol(background.clone())

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._prepare(layer, renderers.default_background())
            first = _default_numeric(layer)
            self.field_list.set_items([{"field": first, "color": DOT_COLORS[0]}] if first else [])
            self.mask.setLayer(None)
            self._on_mask_changed()
            self._update_summary()
            self._suggest_value(emit=False)

    def load(self, layer, renderer, config):
        if config.get("renderer") != self.renderer_id or not isinstance(renderer, QgsRuleBasedRenderer):
            return False
        children = renderer.rootRule().children()
        background = children[0].symbol() if children and children[0].symbol() is not None else renderers.default_background()
        with self.loading():
            self._prepare(layer, background)
            self.field_list.set_items(config.get("fields", []))
            self.dot_value.setValue(float(config.get("dot_value", 1)))
            self.dot_size.setValue(float(config.get("dot_size", 0.8)))
            self.dot_name.setText(config.get("dot_name") or tr("punto"))
            self.unit.setText(config.get("unit") or "")
            self.seed.setValue(int(config.get("seed") or 1000))
            self.density.setCurrentIndex(max(0, self.density.findData(config.get("density"))))
            if config.get("reference_scale"):
                self.reference_scale.setScale(float(config["reference_scale"]))
            self._on_density_changed()
            mask_id = config.get("mask")
            mask = QgsProject.instance().mapLayer(mask_id) if mask_id else None
            self.mask.setLayer(mask)
            self.mask_mode.setCurrentIndex(max(0, self.mask_mode.findData(config.get("mask_mode"))))
            self._on_mask_changed()
            self._update_summary()
            if mask_id and mask is None:
                self.summary.setText(tr("⚠ La capa de máscara ya no está en el proyecto."))
        return True

    def _suggest_value(self, emit=True):
        values = []
        for item in self.fields:
            try:
                values += data.numeric_values(self.layer, advanced.item_expression(item))
            except ValueError as error:
                self.summary.setText(f"⚠ {error}")
                return
        with self.loading():
            self.dot_value.setValue(advanced.suggested_dot_value(values))
        self._update_preview()
        if emit:
            self.emit_changed()

    def build(self):
        options = {
            "dot_name": self.dot_name.text().strip(),
            "unit": self.unit.text().strip(),
            "seed": self.seed.value(),
            "density": self.density.currentData(),
            "reference_scale": self.reference_scale.scale() if self.density.currentData() != advanced.DENSITY_FIXED else 0,
        }
        mask = self.mask.currentLayer()
        confine = advanced.dot_mask_expression(self.layer, mask.id(), self.mask_mode.currentData()) if mask is not None else None
        renderer = advanced.build_dot_density(
            self.fields, self.dot_value.value(), self.dot_size.value(), self.background_button.symbol(), confine=confine, **options
        )
        config = {
            "renderer": self.renderer_id,
            "fields": self.fields,
            "dot_value": self.dot_value.value(),
            "dot_size": self.dot_size.value(),
            "mask": mask.id() if mask is not None else None,
            "mask_mode": self.mask_mode.currentData(),
            **options,
        }
        return renderer, config
