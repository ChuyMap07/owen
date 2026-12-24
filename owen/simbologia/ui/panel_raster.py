"""Paneles de simbología de rásteres (fase 4)."""

import os

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSlider,
    QSpinBox,
    QTabWidget,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)
from qgis.core import (
    QgsGradientColorRamp,
    QgsHillshadeRenderer,
    QgsMapLayerProxyModel,
    QgsMultiBandColorRenderer,
    QgsPalettedRasterRenderer,
    QgsSingleBandPseudoColorRenderer,
)
from qgis.gui import QgsColorButton, QgsColorDialog, QgsDoubleSpinBox, QgsMapLayerComboBox, QgsRasterBandComboBox

from ..compat import is_raster
from ..core import classification as cls
from ..core import ramps, renderers
from ..core import raster as rr
from . import theme
from .panel_base import RendererPanel
from .class_view import INNER_TABS, ClassHistogram, color_swatch, style_class_table, style_tabs, tab_page
from .widgets import HistogramWidget
from ..i18n import tr

NOT_FOLLOWING = (tr("Con Histograma de nivelación, Especificación, Esri, Ninguno o un valor de fondo, la extensión no sigue al mapa: "
                 "usa el botón de recalcular después de moverlo."))
#: Marca de que la saturación de la capa la puso el plugin.
SATURATION_PROPERTY = "simbologia_avanzada/raster_saturation"


def _number(value=0.0, decimals=4, minimum=-1e15, maximum=1e15):
    spin = QgsDoubleSpinBox()
    spin.setDecimals(decimals)
    spin.setRange(minimum, maximum)
    spin.setValue(value)
    spin.setShowClearButton(False)
    return spin


class RasterPanel(RendererPanel):
    """Base de los paneles de ráster: sin variaciones, filtros ni agregación."""

    supports_variations = False
    supports_drawing = False
    supports_cluster = False
    is_raster_panel = True

    def supports(self, layer):
        return is_raster(layer)

    def _set_layer(self, layer):
        self.layer = layer
        self.kind = "raster"
        for widget in getattr(self, "optional_band", ()):
            widget.setVisible(layer.bandCount() > 1)

    def band_combo(self, form, label=tr("Banda"), only_if_many=False):
        """``only_if_many``: con una sola banda no se muestra, como en Discreto y Relieve con sombra de ArcGIS Pro."""
        combo = self.compact(QgsRasterBandComboBox())  # el nombre de la banda ensanchaba el panel
        combo.bandChanged.connect(self._on_band_changed)
        form.addRow(label, combo)
        if only_if_many:
            self.optional_band = (combo, form.labelForField(combo))
        return combo

    def _on_band_changed(self, *_):
        if not self._loading:
            self.on_band_changed()

    def on_band_changed(self):
        self.emit_changed()

    # -- color de "sin datos" (todas las simbologías ráster) -----------------------
    def mask_form(self):
        """Formulario de la pestaña «Máscara» (fondo y NoData)."""
        form = self.form()
        self.add_nodata_row(form)
        return form

    def add_nodata_row(self, form):
        row = QHBoxLayout()
        self.nodata_check = QCheckBox(tr("Color"))
        self.nodata_color = _color_button(tr("Color de NoData"), "#ffffff")
        self.nodata_check.toggled.connect(self.nodata_color.setEnabled)
        self.nodata_check.toggled.connect(self.emit_changed)
        self.nodata_color.colorChanged.connect(self.emit_changed)
        self.nodata_color.setEnabled(False)
        row.addWidget(self.nodata_check)
        row.addWidget(self.nodata_color, 1)
        form.addRow("NoData", row)

    def load_nodata(self, renderer):
        color = renderer.nodataColor()
        with self.loading():
            self.nodata_check.setChecked(color.isValid())
            if color.isValid():
                self.nodata_color.setColor(color)

    def apply_nodata(self, renderer):
        """Color inválido = sin color (transparente), el valor por defecto de QGIS."""
        renderer.setNodataColor(self.nodata_color.color() if self.nodata_check.isChecked() else QColor())
        return renderer

    def after_apply(self, layer):
        """La saturación es del Compuesto RGB: al cambiar de simbología se quita la que puso el plugin."""
        if layer.customProperty(SATURATION_PROPERTY) is not None:
            layer.hueSaturationFilter().setSaturation(0)
            layer.removeCustomProperty(SATURATION_PROPERTY)


def _color_button(title, color):
    button = QgsColorButton()
    button.setColorDialogTitle(title)
    button.setAllowOpacity(True)
    button.setColor(QColor(color))
    return button


class StretchedRasterPanel(RasterPanel):
    """Tipo de estirado, sus parámetros y de dónde salen las estadísticas (Estirar y Compuesto RGB)."""

    def add_stretch_rows(self, form, methods, statistics_form):
        self.stretch = self.compact(QComboBox())
        for key in methods:
            self.stretch.addItem(rr.STRETCHES[key], key)
        self.stretch.setCurrentIndex(self.stretch.findData(rr.PERCENT_CLIP))  # ArcGIS Pro: PercentMinimumMaximum
        self.stretch.currentIndexChanged.connect(self._on_stretch_changed)
        form.addRow(tr("Tipo de extensión"), self.stretch)

        self.std_factor = _number(2.0, 2, 0.1, 10)
        self.std_factor.editingFinished.connect(self._recompute_and_apply)
        self.std_label = QLabel(tr("Número de desviaciones"))
        form.addRow(self.std_label, self.std_factor)

        clip = QHBoxLayout()
        self.clip_low = _number(0.5, 2, 0, 49)  # ArcGIS Pro: minPercent/maxPercent = 0.5
        self.clip_high = _number(0.5, 2, 0, 49)
        for spin in (self.clip_low, self.clip_high):
            spin.editingFinished.connect(self._recompute_and_apply)
        self.clip_texts = [QLabel("% y"), QLabel("%")]
        clip.addWidget(self.clip_low, 1)
        clip.addWidget(self.clip_texts[0])
        clip.addWidget(self.clip_high, 1)
        clip.addWidget(self.clip_texts[1])
        self.clip_label = QLabel(tr("Recortar abajo / arriba"))
        form.addRow(self.clip_label, clip)

        row = QHBoxLayout()
        self.statistics = self.compact(QComboBox())
        for key, name in rr.STATISTICS.items():
            self.statistics.addItem(name, key)
        self.statistics.setToolTip(
            tr("Dataset: todo el ráster. Extensión actual de la vista: solo lo visible, se recalcula al mover el mapa. "
            "Personalizado: el mínimo y el máximo que escribas.")
        )
        self.statistics.currentIndexChanged.connect(self._on_statistics_changed)
        self.recalculate = QToolButton()
        self.recalculate.setIcon(theme.tool_icon("/mActionRefresh.svg"))
        self.recalculate.setToolTip(tr("Recalcular con la vista actual"))
        self.recalculate.clicked.connect(self._on_statistics_changed)
        row.addWidget(self.statistics, 1)
        row.addWidget(self.recalculate)
        statistics_form.addRow(tr("Estadísticas"), row)

    def _update_widgets(self):
        method = self.stretch.currentData()
        for widget in (self.std_factor, self.std_label):
            widget.setVisible(method == rr.STD_DEV)
        for widget in (self.clip_low, self.clip_high, self.clip_label, *self.clip_texts):
            widget.setVisible(method == rr.PERCENT_CLIP)
        self.recalculate.setVisible(self.statistics.currentData() == rr.VIEW)

    def _select(self, combo, key, default):
        index = combo.findData(key)
        combo.setCurrentIndex(index if index >= 0 else combo.findData(default))

    def _sample(self, band):
        """Valores de la banda en el conjunto de datos o en la vista, según «Estadísticas»."""
        extent = rr.view_extent(self.canvas, self.layer) if self.statistics.currentData() == rr.VIEW else None
        values = rr.sample_values(self.layer, band, extent=extent)
        if extent is not None and not values:
            raise ValueError(tr("La vista actual solo tiene píxeles sin datos."))
        return values

    def _range(self, band, values):
        method = self.stretch.currentData()
        if method == rr.NONE:
            return rr.unstretched_range(self.layer, band, values)
        return rr.stretch_range(values, method, self.std_factor.value(), self.clip_low.value(), self.clip_high.value())

    def _recompute_and_apply(self, *_):
        if self._loading:
            return
        try:
            if self.statistics.currentData() == rr.VIEW:
                self._load_values()  # el mapa pudo moverse
            self._recompute()
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self.emit_changed()

    def _on_stretch_changed(self, *_):
        self._update_widgets()
        self._recompute_and_apply()

    def _on_statistics_changed(self, *_):
        self._update_widgets()
        if not self._loading:
            self._reload_and_apply()

    def _reload_and_apply(self):
        try:
            self._load_values()
            self._recompute()
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self.emit_changed()

    def on_band_changed(self):
        if self.statistics.currentData() == rr.CUSTOM:  # los valores escritos eran de la banda anterior
            with self.loading():
                self._select(self.statistics, rr.DATASET, rr.DATASET)
                self._update_widgets()
        self._reload_and_apply()

    def _on_range_edited(self, *_):
        """Escribir un mínimo o un máximo distinto pasa a estadísticas personalizadas."""
        if self._loading or self._current_range() == self._applied_range:
            return
        with self.loading():
            self._select(self.statistics, rr.CUSTOM, rr.CUSTOM)
            self._update_widgets()
        self._applied_range = self._current_range()
        self.emit_changed()

    def _load_stretch(self, renderer, config):
        self._select(self.stretch, config.get("stretch", rr.MIN_MAX), rr.MIN_MAX)
        self.std_factor.setValue(float(config.get("std_factor", 2)))
        self.clip_low.setValue(float(config.get("clip_low", 0.5)))
        self.clip_high.setValue(float(config.get("clip_high", 0.5)))
        # Un renderizador de QGIS sin configuración trae su propio rango: se respeta.
        default = rr.DATASET if config.get("renderer") == self.renderer_id else rr.CUSTOM
        if rr.follows_view(renderer):
            default = rr.VIEW
        self._select(self.statistics, config.get("statistics", default), default)
        self._update_widgets()

    def _stretch_config(self):
        return {
            "renderer": self.renderer_id,
            "stretch": self.stretch.currentData(),
            "statistics": self.statistics.currentData(),
            "std_factor": self.std_factor.value(),
            "clip_low": self.clip_low.value(),
            "clip_high": self.clip_high.value(),
        }

    def _follows_view(self, background=False):
        return self.statistics.currentData() == rr.VIEW and rr.can_follow_view(self.stretch.currentData(), background)


class SpecificationWidget(QWidget):
    """Especificación de histograma: puntos entrada → salida, o el histograma de otro ráster."""

    changed = pyqtSignal()
    failed = pyqtSignal(str)

    POINTS, REFERENCE = "points", "reference"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._loading = False
        self.quantiles = None
        self.name = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.source = RendererPanel.compact(QComboBox())
        self.source.addItem(tr("Puntos (entrada → salida)"), self.POINTS)
        self.source.addItem(tr("Histograma de otro ráster"), self.REFERENCE)
        self.source.currentIndexChanged.connect(self._on_source_changed)
        layout.addWidget(self.source)

        self.points_box = QWidget()
        box = QVBoxLayout(self.points_box)
        box.setContentsMargins(0, 0, 0, 0)
        self.table = QTreeWidget()
        self.table.setHeaderLabels([tr("Valor de entrada"), tr("Salida (0 a 255)")])
        self.table.setRootIsDecorated(False)
        self.table.setMaximumHeight(130)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.table.itemChanged.connect(self._on_points_edited)
        box.addWidget(self.table)
        row = QHBoxLayout()
        self.add_button, self.remove_button = QToolButton(), QToolButton()
        self.add_button.setIcon(theme.tool_icon("/symbologyAdd.svg"))
        self.add_button.setToolTip(tr("Agregar un punto en el tramo más ancho"))
        self.add_button.clicked.connect(self.add_point)
        self.remove_button.setIcon(theme.tool_icon("/symbologyRemove.svg"))
        self.remove_button.setToolTip(tr("Quitar el punto elegido"))
        self.remove_button.clicked.connect(self.remove_point)
        self.smooth = QCheckBox(tr("Curva suave"))
        self.smooth.toggled.connect(self._emit)
        for widget in (self.add_button, self.remove_button, self.smooth):
            row.addWidget(widget)
        row.addStretch(1)
        box.addLayout(row)
        layout.addWidget(self.points_box)

        self.reference_box = QWidget()
        box = QVBoxLayout(self.reference_box)
        box.setContentsMargins(0, 0, 0, 0)
        self.reference_layer = QgsMapLayerComboBox()
        self.reference_layer.setMinimumContentsLength(8)
        self.reference_layer.setFilters(getattr(QgsMapLayerProxyModel, "Filter", QgsMapLayerProxyModel).RasterLayer)
        self.reference_layer.setAllowEmptyLayer(True)
        self.reference_layer.setLayer(None)
        self.reference_band = QgsRasterBandComboBox()
        self.reference_layer.layerChanged.connect(self._on_reference_layer)
        self.reference_band.bandChanged.connect(self._read_reference)
        self.reference_label = RendererPanel.hint("")
        for widget in (self.reference_layer, self.reference_band, self.reference_label):
            box.addWidget(widget)
        layout.addWidget(self.reference_box)
        self._show_source()

    def _emit(self, *_):
        if not self._loading:
            self.changed.emit()

    def _show_source(self):
        points = self.source.currentData() == self.POINTS
        self.points_box.setVisible(points)
        self.reference_box.setVisible(not points)
        self.reference_label.setText(tr("Referencia: {name}").format(name=self.name) if self.quantiles else tr("Elige el ráster de referencia."))

    def _on_source_changed(self, *_):
        self._show_source()
        if self.is_ready():
            self._emit()

    def is_ready(self):
        return self.source.currentData() == self.POINTS or bool(self.quantiles)

    # -- puntos --
    def points(self):
        root = self.table.invisibleRootItem()
        try:
            return [tuple(float(root.child(i).text(c).replace(",", ".")) for c in (0, 1)) for i in range(root.childCount())]
        except ValueError:
            raise ValueError(tr("Los puntos de la especificación deben ser números.")) from None

    def set_points(self, points):
        self.table.blockSignals(True)
        self.table.clear()
        for point in sorted(points):
            item = QTreeWidgetItem([cls.format_number(value, 4, trim_zeros=True).replace(",", "") for value in point])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsEditable)
            self.table.addTopLevelItem(item)
        self.table.blockSignals(False)

    def _on_points_edited(self, *_):
        try:
            points = rr.clean_points(self.points())
        except ValueError as error:
            self.failed.emit(str(error))
            return
        self.set_points(points)
        self._emit()

    def add_point(self, *_):
        try:
            points = rr.clean_points(self.points())
        except ValueError as error:
            self.failed.emit(str(error))
            return
        left, right = max(zip(points, points[1:]), key=lambda pair: pair[1][0] - pair[0][0])
        self.set_points(points + [((left[0] + right[0]) / 2, (left[1] + right[1]) / 2)])
        self._emit()

    def remove_point(self, *_):
        index = self.table.indexOfTopLevelItem(self.table.currentItem()) if self.table.currentItem() else -1
        if index < 0 or self.table.topLevelItemCount() <= 2:
            self.failed.emit(tr("Elige un punto; siempre deben quedar al menos dos."))
            return
        self.table.takeTopLevelItem(index)
        self._emit()

    # -- otro ráster --
    def _on_reference_layer(self, layer):
        if self._loading or layer is None:
            return
        self._loading = True
        self.reference_band.setLayer(layer)
        self.reference_band.setBand(1)
        self._loading = False
        self._read_reference()

    def _read_reference(self, *_):
        layer = self.reference_layer.currentLayer()
        if self._loading or layer is None:
            return
        band = self.reference_band.currentBand()
        try:
            self.quantiles = rr.reference_quantiles(rr.sample_values(layer, band))
        except ValueError as error:
            self.failed.emit(str(error))
            return
        self.name = tr("{layer}, banda {band}").format(layer=layer.name(), band=band)
        self._show_source()
        self._emit()

    # -- configuración --
    def config(self):
        if self.source.currentData() == self.POINTS:
            return {"points": [list(point) for point in rr.clean_points(self.points())], "smooth": self.smooth.isChecked()}
        if not self.quantiles:
            raise ValueError(tr("Elige el ráster de referencia de la especificación de histograma."))
        return {"reference": self.quantiles, "name": self.name}

    def load(self, config):
        """``None`` deja los puntos vacíos: el panel propone la diagonal."""
        config = config or {}
        self._loading = True
        try:
            reference = config.get("reference")
            self.quantiles = [float(q) for q in reference] if reference else None
            self.name = str(config.get("name") or "")
            self.set_points(config.get("points") or [])
            self.smooth.setChecked(bool(config.get("smooth", False)))
            self.reference_layer.setLayer(None)
            self.source.setCurrentIndex(self.source.findData(self.REFERENCE if reference else self.POINTS))
            self._show_source()
        finally:
            self._loading = False

    def mapping(self, values):
        config = self.config()
        if "points" in config:
            return rr.mapping_from_points(config["points"], config["smooth"])
        return rr.mapping_from_reference(values, config["reference"])


# ---------------------------------------------------------------------------
# Estirar
# ---------------------------------------------------------------------------

class RasterStretchPanel(StretchedRasterPanel):
    renderer_id = "raster_stretch"
    title = tr("Extender")
    description = tr("Colorea los valores de forma continua con una rampa, estirada entre un mínimo y un máximo.")
    icon_name = "/mIconRaster.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.values = []
        form = self.form()
        self.band = self.band_combo(form)
        self.ramp_button = self.make_ramp_button()
        self.ramp_button.setColorRamp(QgsGradientColorRamp(QColor("#000000"), QColor("#ffffff")))
        self.ramp_button.colorRampChanged.connect(self.emit_changed)
        form.addRow(tr("Esquema de color"), self.ramp_button)
        self.invert = QCheckBox(tr("Invertir"))
        self.invert.setToolTip(tr("Invertir esquema de colores"))
        self.invert.toggled.connect(self.emit_changed)
        form.addRow("", self.invert)

        statistics = self.form()
        self.add_stretch_rows(form, rr.STRETCHES, statistics)
        self.specification = SpecificationWidget()
        self.specification.changed.connect(self.emit_changed)
        self.specification.failed.connect(lambda text: self.summary.setText(f"⚠ {text}"))
        form.addRow(self.specification)
        self.gamma = _number(1.0, 2, 0.1, 5)
        self.gamma.setSingleStep(0.1)
        self.gamma.editingFinished.connect(self.emit_changed)
        self.gamma_label = QLabel(tr("Gamma"))
        form.addRow(self.gamma_label, self.gamma)

        # Los valores que reciben el primer y el último color; escribirlos pasa a estadísticas personalizadas.
        self.minimum = _number()
        self.maximum = _number()
        for label, spin in ((tr("Mínimo del color"), self.minimum), (tr("Máximo del color"), self.maximum)):
            spin.editingFinished.connect(self._on_range_edited)
            statistics.addRow(label, spin)
        self.statistic_values = {}
        for key, label in (("minimum", tr("Mínimo")), ("maximum", tr("Máximo")), ("mean", tr("Media")), ("std_dev", tr("Desviación estándar"))):
            edit = QLineEdit()
            edit.setReadOnly(True)
            edit.setEnabled(False)
            statistics.addRow(label, edit)
            self.statistic_values[key] = edit
        self.summary = self.hint("")
        statistics.addRow(self.summary)

        background = QHBoxLayout()
        self.background_check = QCheckBox(tr("Valor"))
        self.background_check.setToolTip(tr("Mostrar valor del fondo"))
        self.background_value = _number(0.0)
        self.background_color = _color_button(tr("Color de fondo"), "#ffffff")
        self.background_check.toggled.connect(self._on_background_toggled)
        self.background_value.editingFinished.connect(self.emit_changed)
        self.background_color.colorChanged.connect(self.emit_changed)
        for widget, factor in ((self.background_check, 0), (self.background_value, 1), (self.background_color, 1)):
            background.addWidget(widget, factor)
        mask = self.form()
        mask.addRow(tr("Fondo"), background)
        self.add_nodata_row(mask)
        self._enable_background()

        self.histogram = HistogramWidget()
        self.tabs = QTabWidget()
        style_tabs(self.tabs, INNER_TABS)
        self.tabs.addTab(tab_page(statistics), tr("Estadísticas"))
        self.tabs.addTab(tab_page(mask), tr("Máscara"))
        self.tabs.addTab(tab_page(self.histogram), tr("Histograma"))
        self.add_split(form, self.tabs)
        self._update_widgets()

    def _update_widgets(self):
        super()._update_widgets()
        method = self.stretch.currentData()
        self.gamma.setEnabled(method not in (rr.EQUALIZE, rr.SPECIFICATION))  # ya reparten los colores
        self.specification.setVisible(method == rr.SPECIFICATION)

    def _enable_background(self):
        for widget in (self.background_value, self.background_color):
            widget.setEnabled(self.background_check.isChecked())

    def _on_background_toggled(self, *_):
        self._enable_background()
        self.emit_changed()

    def _current_range(self):
        return self.minimum.value(), self.maximum.value()

    def _load_values(self):
        self.values = self._sample(self.band.currentBand())
        stats = cls.statistics(self.values)
        if stats["count"]:
            place = tr("Vista actual: muestra de") if self.statistics.currentData() == rr.VIEW else tr("Muestra de")
            self.summary.setText(tr("{place} {v} píxeles").format(place=place, v=stats['count']))
        for key, edit in self.statistic_values.items():
            edit.setText(cls.format_number(stats[key], 4, trim_zeros=True) if stats["count"] else "")

    def _recompute(self):
        if self.statistics.currentData() != rr.CUSTOM:
            low, high = self._range(self.band.currentBand(), self.values)
            with self.loading():
                self.minimum.setValue(low)
                self.maximum.setValue(high)
        self._applied_range = self._current_range()
        self._propose_points()
        self._refresh_histogram()

    def _propose_points(self):
        """Punto de partida de la especificación: la diagonal, del mínimo al máximo."""
        if self.stretch.currentData() == rr.SPECIFICATION and not self.specification.table.topLevelItemCount():
            self.specification.set_points([(self.minimum.value(), 0.0), (self.maximum.value(), 255.0)])

    def on_band_changed(self):
        self.specification.set_points([])  # los puntos eran valores de la banda anterior
        super().on_band_changed()

    def _refresh_histogram(self):
        classification = cls.Classification(self.minimum.value(), [self.minimum.value(), self.maximum.value()])
        self.histogram.set_data(self.values, classification, ["#9aa5b1", "#4e79a7"])

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            self.band.setLayer(layer)
            self.band.setBand(1)
            self._load_values()
            self._recompute()

    def load(self, layer, renderer, config):
        # Acepta un pseudocolor creado por este panel o uno nativo de QGIS (sin configuración).
        if not isinstance(renderer, QgsSingleBandPseudoColorRenderer) or config.get("renderer") not in (None, self.renderer_id):
            return False
        with self.loading():
            self._set_layer(layer)
            self.specification.load(config.get("specification"))
            self.band.setLayer(layer)
            self.band.setBand(renderer.band() if hasattr(renderer, "band") else renderer.inputBand())
            function = renderer.shader().rasterShaderFunction()
            ramp = ramps.ramp_from_config(config.get("ramp")) or (function.sourceColorRamp() if function else None)
            if ramp is not None:
                self.ramp_button.setColorRamp(ramp)
            self._load_stretch(renderer, config)
            self.invert.setChecked(bool(config.get("invert", False)))
            self.gamma.setValue(float(config.get("gamma", 1.0)))
            background = config.get("background")
            self.background_check.setChecked(background is not None)
            if background is not None:
                self.background_value.setValue(float(background[0]))
                self.background_color.setColor(QColor(background[1]))
            self._enable_background()
            self.load_nodata(renderer)
            try:
                self._load_values()
            except ValueError as error:  # la vista puede no cubrir el ráster: se avisa y se conserva el estirado
                self.values = []
                self.summary.setText(f"⚠ {error}")
            self.minimum.setValue(renderer.classificationMin())
            self.maximum.setValue(renderer.classificationMax())
            self._applied_range = self._current_range()
            self._refresh_histogram()
        return True

    def build(self):
        ramp = self.ramp_button.colorRamp()
        method = self.stretch.currentData()
        background = None
        if self.background_check.isChecked():
            background = (self.background_value.value(), self.background_color.color())
        if method in (rr.EQUALIZE, rr.ESRI, rr.SPECIFICATION) and not self.values:
            self._load_values()
        mean = sum(self.values) / len(self.values) if method == rr.ESRI else None
        gamma, invert = self.gamma.value(), self.invert.isChecked()
        renderer = rr.build_stretch(
            self.layer, self.band.currentBand(), ramp, self.minimum.value(), self.maximum.value(),
            gamma=gamma, invert=invert, equalize_values=self.values if method == rr.EQUALIZE else None,
            curve=method if method in rr.CURVES else None, mean=mean, background=background,
            mapping=self.specification.mapping(self.values) if method == rr.SPECIFICATION else None,
        )
        if self._follows_view(background is not None):
            rr.follow_view(renderer, method, self.std_factor.value(), self.clip_low.value(), self.clip_high.value(), ramp, gamma, invert)
        elif self.statistics.currentData() == rr.VIEW:
            self.summary.setText(NOT_FOLLOWING)
        self.apply_nodata(renderer)
        config = self._stretch_config()
        config.update(gamma=gamma, invert=invert, ramp=ramps.ramp_to_config(ramp))
        if method == rr.SPECIFICATION:
            config["specification"] = self.specification.config()
        if background is not None:
            config["background"] = [background[0], background[1].name(rr.COLOR_ARGB)]
        return renderer, config


# ---------------------------------------------------------------------------
# Clasificar
# ---------------------------------------------------------------------------

COL_COLOR, COL_UPPER, COL_LABEL = range(3)


class RasterClassifyPanel(RasterPanel):
    renderer_id = "raster_classify"
    title = tr("Clasificar")
    description = tr("Agrupa los valores en clases con los mismos métodos que las capas vectoriales.")
    icon_name = "/rendererGraduatedSymbol.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.values = []
        self.classification = cls.Classification(0.0, [])
        self.labels = []
        self.custom_labels = set()
        form = self.form()
        self.band = self.band_combo(form)
        self.method = self.compact(QComboBox())
        for key, name in cls.METHODS.items():
            self.method.addItem(name, key)
        self.method.setCurrentIndex(self.method.findData(cls.NATURAL_BREAKS))
        self.method.currentIndexChanged.connect(self._reclassify)
        form.addRow(tr("Método"), self.method)
        self.classes = QSpinBox()
        self.classes.setRange(1, cls.MAX_CLASSES)
        self.classes.setValue(5)
        self.classes.valueChanged.connect(self._reclassify)
        self.classes_label = QLabel(tr("Clases"))
        form.addRow(self.classes_label, self.classes)
        self.interval = _number(10.0, 4, 1e-9, 1e15)
        self.interval.editingFinished.connect(self._reclassify)
        self.interval_label = QLabel(tr("Tamaño del intervalo"))
        form.addRow(self.interval_label, self.interval)
        self.std_fraction = self.compact(QComboBox())
        for value, name in cls.STD_DEV_FRACTIONS.items():
            self.std_fraction.addItem(name, value)
        self.std_fraction.currentIndexChanged.connect(self._reclassify)
        self.std_label = QLabel(tr("Tamaño del intervalo"))
        form.addRow(self.std_label, self.std_fraction)
        self.ramp_button = self.make_ramp_button()
        self.ramp_button.setColorRamp(QgsGradientColorRamp(QColor("#f7fcb9"), QColor("#006837")))
        self.ramp_button.colorRampChanged.connect(self._regenerate_and_apply)
        form.addRow(tr("Esquema de color"), self.ramp_button)
        self.decimals = QSpinBox()
        self.decimals.setRange(0, 10)
        self.decimals.setValue(3)
        self.decimals.valueChanged.connect(self._regenerate_and_apply)

        self.tabs = QTabWidget()
        style_tabs(self.tabs, INNER_TABS)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Color"), tr("Valor superior"), tr("Etiqueta")])
        style_class_table(self.tree, COL_COLOR, COL_UPPER)
        self.tree.setRootIsDecorated(False)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.tree.header().setSectionResizeMode(COL_LABEL, QHeaderView.ResizeMode.Stretch)
        self.tree.itemChanged.connect(self._on_item_changed)
        classes_page = tab_page(self.tree)
        tools = QHBoxLayout()
        tools.addStretch(1)
        for text, tip, step in (("+ 0.0", tr("Más decimales en las etiquetas"), 1), ("− 0.0", tr("Menos decimales en las etiquetas"), -1)):
            button = QPushButton(text)
            button.setToolTip(tip)
            button.clicked.connect(lambda *_, step=step: self.decimals.stepBy(step))
            tools.addWidget(button)
        classes_page.layout().insertLayout(0, tools)
        self.decimals.setParent(classes_page)  # el número lo cambian los dos botones, como en ArcGIS Pro
        self.decimals.hide()
        self.tabs.addTab(classes_page, tr("Clases"))
        self.tabs.addTab(tab_page(self.mask_form()), tr("Máscara"))
        self.histogram = ClassHistogram()
        self.histogram.breaksEdited.connect(self._to_manual)
        self.tabs.addTab(self.histogram, tr("Histograma"))
        self.add_split(form, self.tabs)
        self.summary = self.hint("")
        self.main_layout.addWidget(self.summary)
        self._update_widgets()

    def _update_widgets(self):
        method = self.method.currentData()
        uses_classes = method in (cls.NATURAL_BREAKS, cls.EQUAL_INTERVAL, cls.QUANTILE, cls.GEOMETRIC_INTERVAL, cls.MANUAL)
        for widget in (self.classes, self.classes_label):
            widget.setVisible(uses_classes)
        for widget in (self.interval, self.interval_label):
            widget.setVisible(method == cls.DEFINED_INTERVAL)
        for widget in (self.std_fraction, self.std_label):
            widget.setVisible(method == cls.STANDARD_DEVIATION)

    def _classify(self):
        method = self.method.currentData()
        if method == cls.MANUAL and self.classification.breaks and len(self.classification.breaks) == self.classes.value():
            self.classification = cls.manual(self.values, self.classification.breaks)
        elif method == cls.MANUAL:
            self.classification = cls.equal_interval(self.values, self.classes.value())
        else:
            self.classification = cls.classify(
                self.values, method, self.classes.value(), self.interval.value(), self.std_fraction.currentData()
            )
            with self.loading():
                self.classes.setValue(max(1, self.classification.class_count))
        self.custom_labels.clear()

    def _colors(self):
        return [c.name() for c in renderers.ramp_colors(self.ramp_button.colorRamp(), self.classification.class_count)]

    def _regenerate(self):
        auto = cls.range_labels(self.classification, self.decimals.value(), first_as_range=True)
        if self.method.currentData() == cls.STANDARD_DEVIATION and self.classification.labels:
            auto = list(self.classification.labels)
        self.labels = [self.labels[i] if i in self.custom_labels and i < len(self.labels) else auto[i] for i in range(len(auto))]
        colors = self._colors()
        with self.loading():
            self.tree.clear()
            for color, upper, label in zip(colors, self.classification.breaks, self.labels):
                item = QTreeWidgetItem(["", cls.format_number(upper, self.decimals.value()), label])
                item.setFlags(Qt.ItemFlag.ItemIsEditable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                item.setIcon(COL_COLOR, color_swatch(color))
                self.tree.addTopLevelItem(item)
        self.histogram.set_data(self.values, self.classification, colors)
        self.summary.setText(tr("{class_count} clases · muestra de {values} píxeles").format(class_count=self.classification.class_count, values=len(self.values)))

    def _reclassify(self, *_):
        self._update_widgets()
        if self._loading:
            return
        try:
            self._classify()
            self._regenerate()
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self.emit_changed()

    def _regenerate_and_apply(self, *_):
        if self._loading:
            return
        self._regenerate()
        self.emit_changed()

    def _to_manual(self, breaks):
        with self.loading():
            self.method.setCurrentIndex(self.method.findData(cls.MANUAL))
        self._update_widgets()
        keep = set(self.custom_labels)
        self.classification = cls.manual(self.values, breaks)
        self.custom_labels = keep
        self._regenerate()
        self.emit_changed()

    def _on_item_changed(self, item, column):
        if self._loading:
            return
        index = self.tree.indexOfTopLevelItem(item)
        if column == COL_LABEL:
            self.labels[index] = item.text(COL_LABEL)
            self.custom_labels.add(index)
            self.emit_changed()
        elif column == COL_UPPER:
            try:
                value = float(item.text(COL_UPPER).replace(",", ""))
            except ValueError:
                self._regenerate()
                return
            breaks = list(self.classification.breaks)
            breaks[index] = value
            self._to_manual(breaks)

    def on_band_changed(self):
        try:
            self.values = rr.sample_values(self.layer, self.band.currentBand())
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self._reclassify()

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            self.band.setLayer(layer)
            self.band.setBand(1)
            self.values = rr.sample_values(layer, 1)
            self.interval.setValue(cls.suggested_interval(self.values, 5))
            self._classify()
            self._regenerate()

    def load(self, layer, renderer, config):
        if not isinstance(renderer, QgsSingleBandPseudoColorRenderer) or config.get("renderer") != self.renderer_id:
            return False
        function = renderer.shader().rasterShaderFunction()
        items = function.colorRampItemList()
        if not items:
            return False
        with self.loading():
            self._set_layer(layer)
            self.load_nodata(renderer)
            self.band.setLayer(layer)
            self.band.setBand(renderer.band() if hasattr(renderer, "band") else renderer.inputBand())
            self.values = rr.sample_values(layer, self.band.currentBand())
            self.method.setCurrentIndex(max(0, self.method.findData(config.get("method", cls.MANUAL))))
            self.decimals.setValue(int(config.get("decimals", 2)))
            ramp = ramps.ramp_from_config(config.get("ramp"))
            if ramp is not None:
                self.ramp_button.setColorRamp(ramp)
            breaks = [float(item.value) for item in items]
            breaks[-1] = float(config.get("last_break", breaks[-1])) if breaks[-1] == float("inf") else breaks[-1]
            self.classification = cls.Classification(float(config.get("minimum", renderer.classificationMin())), breaks)
            self.classes.setValue(len(breaks))
            self._update_widgets()
            auto = cls.range_labels(self.classification, self.decimals.value(), first_as_range=True)
            self.labels = [item.label for item in items]
            self.custom_labels = {i for i, label in enumerate(self.labels) if i >= len(auto) or label != auto[i]}
            self._regenerate()
        return True

    def build(self):
        renderer = rr.build_classified(self.layer, self.band.currentBand(), self.classification, self._colors(), self.labels)
        config = {
            "renderer": self.renderer_id,
            "method": self.method.currentData(),
            "decimals": self.decimals.value(),
            "ramp": ramps.ramp_to_config(self.ramp_button.colorRamp()),
            "minimum": self.classification.minimum,
            "last_break": self.classification.breaks[-1],
        }
        return self.apply_nodata(renderer), config


# ---------------------------------------------------------------------------
# Valores únicos
# ---------------------------------------------------------------------------

class RasterUniquePanel(RasterPanel):
    renderer_id = "raster_unique"
    title = tr("Valores únicos")
    description = tr("Un color por cada valor de la banda (para rásteres de categorías, como usos de suelo).")
    icon_name = "/mIconColorBox.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.entries = []
        form = self.form()
        self.band = self.band_combo(form)
        self.ramp_button = self.make_ramp_button()
        self.ramp_button.setShowRandomColorRamp(True)
        self.ramp_button.setRandomColorRamp()
        self.ramp_button.colorRampChanged.connect(self._recolor)
        form.addRow(tr("Esquema de color"), self.ramp_button)

        reload = QToolButton()
        reload.setIcon(theme.tool_icon("/mActionRefresh.svg"))
        reload.setText(tr("Volver a leer los valores"))
        reload.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        reload.clicked.connect(self.on_band_changed)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels([tr("Color"), tr("Valor"), tr("Etiqueta")])
        style_class_table(self.tree, 0, arrow=False)
        self.tree.setRootIsDecorated(False)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed)
        self.tree.header().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.tree.itemChanged.connect(self._on_item_changed)
        self.tree.itemDoubleClicked.connect(self._on_double_click)
        self.tabs = QTabWidget()
        style_tabs(self.tabs, INNER_TABS)
        self.tabs.addTab(tab_page(self.tree, reload), tr("Valores"))
        self.tabs.addTab(tab_page(self.mask_form()), tr("Máscara"))
        self.add_split(form, self.tabs)
        self.summary = self.hint(tr("Doble clic en un color para cambiarlo y en una etiqueta para editarla."))
        self.main_layout.addWidget(self.summary)

    def _read(self):
        values = rr.unique_raster_values(self.layer, self.band.currentBand())
        colors = renderers.ramp_colors(self.ramp_button.colorRamp(), len(values))
        self.entries = [
            {"value": v, "color": c.name(), "label": rr._value_label(v)} for v, c in zip(values, colors)
        ]
        self.summary.setText(tr("{values} valores · doble clic en un color para cambiarlo y en una etiqueta para editarla.").format(values=len(values)))
        self._refresh()

    def _refresh(self):
        with self.loading():
            self.tree.clear()
            for entry in self.entries:
                item = QTreeWidgetItem(["", rr._value_label(entry["value"]), entry["label"]])
                item.setFlags(Qt.ItemFlag.ItemIsEditable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                item.setIcon(0, color_swatch(entry["color"]))
                self.tree.addTopLevelItem(item)

    def _recolor(self):
        if self._loading:
            return
        colors = renderers.ramp_colors(self.ramp_button.colorRamp(), len(self.entries))
        for entry, color in zip(self.entries, colors):
            entry["color"] = color.name()
        self._refresh()
        self.emit_changed()

    def _on_item_changed(self, item, column):
        if self._loading or column != 2:
            return
        self.entries[self.tree.indexOfTopLevelItem(item)]["label"] = item.text(2)
        self.emit_changed()

    def _on_double_click(self, item, column):
        if column != 0:
            return
        entry = self.entries[self.tree.indexOfTopLevelItem(item)]
        color = QgsColorDialog.getColor(QColor(entry["color"]), self, tr("Color del valor"))
        if color.isValid():
            entry["color"] = color.name()
            self._refresh()
            self.emit_changed()

    def on_band_changed(self, *_):
        try:
            self._read()
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self.emit_changed()

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            self.band.setLayer(layer)
            self.band.setBand(1)
            try:
                self._read()
            except ValueError as error:
                self.entries = []
                self._refresh()
                self.summary.setText(f"⚠ {error}")

    def load(self, layer, renderer, config):
        if not isinstance(renderer, QgsPalettedRasterRenderer):
            return False
        with self.loading():
            self._set_layer(layer)
            self.load_nodata(renderer)
            self.band.setLayer(layer)
            self.band.setBand(renderer.band() if hasattr(renderer, "band") else renderer.inputBand())
            self.entries = [{"value": c.value, "color": c.color.name(), "label": c.label} for c in renderer.classes()]
            self._refresh()
            if len(self.entries) > 1 and len({entry["color"] for entry in self.entries}) == 1:
                # QGIS lo hace con las tablas .vat.dbf de ArcGIS, que solo traen Value y Count
                self.summary.setText(tr("⚠ Todos los valores tienen el mismo color. Pulsa «Volver a leer los valores» para darles colores y etiquetas."))
            else:
                self.summary.setText(tr("Doble clic en un color para cambiarlo y en una etiqueta para editarla."))
        return True

    def build(self):
        return self.apply_nodata(rr.build_unique(self.layer, self.band.currentBand(), self.entries)), {"renderer": self.renderer_id}


class RasterColormapPanel(RasterUniquePanel):
    """Mapa de colores de ArcGIS Pro: colores fijos por valor, de la tabla de la banda o de un archivo ``.clr``."""

    renderer_id = "raster_colormap"
    title = tr("Mapa de color")
    description = tr("Colores fijos por valor: la tabla de colores del ráster o un archivo .clr de ArcGIS.")
    icon_name = "/mIconColorBox.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.source_path = ""
        self.ramp_button.setEnabled(False)
        self.ramp_button.setToolTip(tr("Los colores vienen del mapa de colores; doble clic en uno para cambiarlo."))
        rows = QVBoxLayout()
        from_band = QPushButton(tr("Tabla de la banda"))
        from_band.setToolTip(tr("Usa la tabla de colores guardada en el ráster (GeoTIFF paletado)."))
        from_band.clicked.connect(self._use_band_table)
        from_file = QPushButton(tr("Cargar .clr…"))
        from_file.setToolTip(tr("Archivo de mapa de colores de ArcGIS (valor R G B por línea) o de QGIS (.txt)."))
        from_file.clicked.connect(self._choose_file)
        save = QPushButton(tr("Guardar .clr…"))
        save.clicked.connect(self._save_file)
        files = QHBoxLayout()
        files.addWidget(from_file)
        files.addWidget(save)
        rows.addWidget(from_band)
        rows.addLayout(files)
        self.main_layout.insertLayout(1, rows)

    def _read(self):
        if self.source_path:
            self.entries = rr.colormap_from_file(self.source_path)
            origin = os.path.basename(self.source_path)
        else:
            self.entries = rr.colormap_from_band(self.layer, self.band.currentBand())
            origin = tr("tabla de la banda")
        self.summary.setText(tr("{entries} colores ({origin}) · doble clic en un color para cambiarlo.").format(entries=len(self.entries), origin=origin))
        self._refresh()

    def _recolor(self):
        """Los colores del mapa son fijos: el esquema de color no los cambia."""

    def _use_band_table(self):
        self.source_path = ""
        self.on_band_changed()

    def _choose_file(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Mapa de color"), "", tr("Mapa de color (*.clr *.txt);;Todos (*)"))
        if path:
            self.load_file(path)

    def load_file(self, path):
        previous = self.source_path
        self.source_path = path
        try:
            self._read()
        except (OSError, ValueError) as error:
            self.source_path = previous
            self.summary.setText(f"⚠ {error}")
            return False
        self.emit_changed()
        return True

    def _save_file(self):
        if not self.entries:
            self.summary.setText(tr("⚠ No hay colores que guardar."))
            return
        path, _ = QFileDialog.getSaveFileName(self, tr("Exportar mapa de color"), "", tr("Mapa de color de ArcGIS (*.clr)"))
        if path:
            try:
                rr.write_clr(path if path.lower().endswith(".clr") else path + ".clr", self.entries)
            except OSError as error:
                self.summary.setText(tr("⚠ No se pudo guardar: {error}").format(error=error))

    def initialize(self, layer, template_symbol):
        self.source_path = ""
        super().initialize(layer, template_symbol)

    def load(self, layer, renderer, config):
        loaded = super().load(layer, renderer, config)
        if loaded:
            self.source_path = config.get("colormap_file", "") if config.get("renderer") == self.renderer_id else ""
        return loaded

    def build(self):
        renderer, config = super().build()
        config["colormap_file"] = self.source_path
        return renderer, config


# ---------------------------------------------------------------------------
# Compuesto RGB
# ---------------------------------------------------------------------------

class RasterRgbPanel(StretchedRasterPanel):
    renderer_id = "raster_rgb"
    title = "RGB"
    description = tr("Combina tres bandas como rojo, verde y azul (por ejemplo, color natural o falso color).")
    icon_name = "/mIconRasterLayer.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.values = []
        form = self.form()
        channels = (tr("Rojo"), tr("Verde"), tr("Azul"))
        self.bands = [self.band_combo(form, name) for name in channels]
        statistics = self.form()
        self.add_stretch_rows(form, rr.RGB_STRETCHES, statistics)
        self.ranges = []
        for name in channels:
            row = QHBoxLayout()
            pair = (_number(), _number())
            for spin in pair:
                spin.setMinimumWidth(60)
                spin.editingFinished.connect(self._on_range_edited)
            row.addWidget(pair[0], 1)
            row.addWidget(QLabel("a"))
            row.addWidget(pair[1], 1)
            statistics.addRow(tr("{name}: mín. / máx.").format(name=name), row)
            self.ranges.append(pair)

        row = QHBoxLayout()
        self.saturation = QSlider(Qt.Orientation.Horizontal)
        self.saturation.setRange(-100, 100)
        self.saturation_value = QSpinBox()
        self.saturation_value.setRange(-100, 100)
        self.saturation.valueChanged.connect(self.saturation_value.setValue)
        self.saturation_value.valueChanged.connect(self.saturation.setValue)
        self.saturation_value.valueChanged.connect(self.emit_changed)
        row.addWidget(self.saturation, 1)
        row.addWidget(self.saturation_value)
        form.addRow(tr("Saturación"), row)

        background = QHBoxLayout()
        self.background_check = QCheckBox()
        self.background_check.setToolTip(tr("Hace transparentes los píxeles con estos valores de rojo, verde y azul."))
        self.background_check.toggled.connect(self._on_background_toggled)
        background.addWidget(self.background_check)
        self.background_values = [_number(0.0, 2) for _ in channels]
        for spin in self.background_values:
            spin.setMinimumWidth(50)
            spin.editingFinished.connect(self.emit_changed)
            background.addWidget(spin, 1)
        mask = self.form()
        mask.addRow(tr("Fondo transparente"), background)
        self.add_nodata_row(mask)
        self._enable_background()
        self.summary = self.hint("")
        statistics.addRow(self.summary)
        mask.addRow(
            self.hint(tr("QGIS solo estira de forma lineal las tres bandas y no puede pintar el fondo de un color: lo deja "
                      "transparente, junto con los píxeles que acaben con ese mismo color."))
        )
        self.tabs = QTabWidget()
        style_tabs(self.tabs, INNER_TABS)
        self.tabs.addTab(tab_page(statistics), tr("Estadísticas"))
        self.tabs.addTab(tab_page(mask), tr("Máscara"))
        self.add_split(form, self.tabs)
        self._update_widgets()

    def supports(self, layer):
        return is_raster(layer) and layer.bandCount() >= 1

    def _enable_background(self):
        for spin in self.background_values:
            spin.setEnabled(self.background_check.isChecked())

    def _on_background_toggled(self, *_):
        self._enable_background()
        self.emit_changed()

    def _current_range(self):
        return tuple((low.value(), high.value()) for low, high in self.ranges)

    def _load_values(self):
        self.values = [self._sample(combo.currentBand()) for combo in self.bands]
        self.summary.setText("")

    def _recompute(self):
        if self.statistics.currentData() != rr.CUSTOM:
            ranges = [self._range(combo.currentBand(), values) for combo, values in zip(self.bands, self.values)]
            with self.loading():
                self._set_ranges(ranges)
        self._applied_range = self._current_range()

    def _recompute_and_apply(self, *_):
        if not self._loading and not self.values:  # al cargar un proyecto no se leen los píxeles
            self._reload_and_apply()
            return
        super()._recompute_and_apply()

    def _set_ranges(self, ranges):
        for spins, values in zip(self.ranges, ranges):
            for spin, value in zip(spins, values):
                spin.setValue(value)

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            count = layer.bandCount()
            for index, combo in enumerate(self.bands):
                combo.setLayer(layer)
                combo.setBand(min(index + 1, count))
            self.saturation_value.setValue(layer.hueSaturationFilter().saturation())
            self._load_values()
            self._recompute()

    def load(self, layer, renderer, config):
        if not isinstance(renderer, QgsMultiBandColorRenderer):
            return False
        enhancements = (renderer.redContrastEnhancement(), renderer.greenContrastEnhancement(), renderer.blueContrastEnhancement())
        with self.loading():
            self._set_layer(layer)
            self.values = []
            bands = (renderer.redBand(), renderer.greenBand(), renderer.blueBand())
            for index, (combo, band) in enumerate(zip(self.bands, bands)):
                combo.setLayer(layer)
                # Con menos de 3 bandas QGIS deja canales sin banda (-1): se propone la misma que en initialize.
                combo.setBand(band if band >= 1 else min(index + 1, layer.bandCount()))
            self._load_stretch(renderer, config)
            if all(item is not None for item in enhancements):
                self._set_ranges([(item.minimumValue(), item.maximumValue()) for item in enhancements])
            else:  # QGIS sin realce de contraste: los valores se dibujan tal cual
                self._select(self.stretch, rr.NONE, rr.NONE)
                self._select(self.statistics, rr.DATASET, rr.DATASET)
                self._update_widgets()
                self._load_values()
                self._recompute()
            self._applied_range = self._current_range()
            self.saturation_value.setValue(layer.hueSaturationFilter().saturation())
            background = config.get("background") if config.get("renderer") == self.renderer_id else None
            self.background_check.setChecked(background is not None)
            for spin, value in zip(self.background_values, background or ()):
                spin.setValue(float(value))
            self._enable_background()
            self.load_nodata(renderer)
        return True

    def build(self):
        renderer = rr.build_rgb(self.layer, [combo.currentBand() for combo in self.bands], self._current_range())
        background = self.background_check.isChecked()
        if self._follows_view(background):
            rr.follow_view(renderer, self.stretch.currentData(), self.std_factor.value(), self.clip_low.value(), self.clip_high.value())
        elif self.statistics.currentData() == rr.VIEW:
            self.summary.setText(NOT_FOLLOWING)
        config = self._stretch_config()
        if background:
            config["background"] = [spin.value() for spin in self.background_values]
            rr.set_rgb_background(renderer, config["background"])
        self.apply_nodata(renderer)
        return renderer, config

    def after_apply(self, layer):
        layer.hueSaturationFilter().setSaturation(self.saturation_value.value())
        layer.setCustomProperty(SATURATION_PROPERTY, self.saturation_value.value())


# ---------------------------------------------------------------------------
# Relieve sombreado
# ---------------------------------------------------------------------------

class RasterHillshadePanel(RasterPanel):
    renderer_id = "raster_hillshade"
    title = tr("Relieve con sombra")
    description = tr("Simula la luz del sol sobre un modelo de elevación para resaltar el relieve.")
    icon_name = "/mIconRaster.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        form = self.form()
        self.band = self.band_combo(form, only_if_many=True)
        self.azimuth = _number(315.0, 1, 0, 360)
        self.altitude = _number(45.0, 1, 0, 90)
        self.z_factor = _number(1.0, 4, 0.0001, 100000)
        for spin in (self.azimuth, self.altitude, self.z_factor):
            spin.editingFinished.connect(self.emit_changed)
        self.multi = QCheckBox(self)  # lo que se guarda; en el panel es «Tipo sombreado», como en ArcGIS Pro
        self.multi.hide()
        self.multi.toggled.connect(self.emit_changed)
        self.hillshade_type = self.compact(QComboBox())
        self.hillshade_type.addItem(tr("Tradicional"), False)
        self.hillshade_type.addItem(tr("Multidireccional"), True)
        self.hillshade_type.currentIndexChanged.connect(lambda index: self.multi.setChecked(index == 1))
        self.multi.toggled.connect(lambda checked: self.hillshade_type.setCurrentIndex(int(checked)))
        shade = self.form()
        shade.addRow(tr("Tipo sombreado"), self.hillshade_type)
        shade.addRow(tr("Acimut"), self.azimuth)
        shade.addRow(tr("Altitud"), self.altitude)
        shade.addRow(tr("Factor Z"), self.z_factor)
        self.z_factor.setToolTip(tr("Si las coordenadas están en grados y la elevación en metros, usa un factor Z cercano a 0.00001."))
        self.tabs = QTabWidget()
        style_tabs(self.tabs, INNER_TABS)
        self.tabs.addTab(tab_page(shade), tr("Sombreado"))
        self.tabs.addTab(tab_page(self.mask_form()), tr("Máscara"))
        self.main_layout.addLayout(form)
        self.main_layout.addWidget(self.tabs, 1)

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            self.band.setLayer(layer)
            self.band.setBand(1)
            geographic = layer.crs().isValid() and layer.crs().isGeographic()
            self.z_factor.setValue(0.00001 if geographic else 1.0)

    def load(self, layer, renderer, config):
        if not isinstance(renderer, QgsHillshadeRenderer):
            return False
        with self.loading():
            self._set_layer(layer)
            self.load_nodata(renderer)
            self.band.setLayer(layer)
            self.band.setBand(renderer.band() if hasattr(renderer, "band") else renderer.inputBand())
            self.azimuth.setValue(renderer.azimuth())
            self.altitude.setValue(renderer.altitude())
            self.z_factor.setValue(renderer.zFactor())
            self.multi.setChecked(renderer.multiDirectional())
        return True

    def build(self):
        renderer = rr.build_hillshade(
            self.layer, self.band.currentBand(), self.azimuth.value(), self.altitude.value(), self.z_factor.value(), self.multi.isChecked()
        )
        return self.apply_nodata(renderer), {"renderer": self.renderer_id}


# ---------------------------------------------------------------------------
# Discreto
# ---------------------------------------------------------------------------

class RasterDiscretePanel(RasterPanel):
    renderer_id = "raster_discrete"
    title = tr("Discreto")
    description = tr("Da a cada valor entero un color de la rampa y repite los colores, como ArcGIS Pro.")
    icon_name = "/mIconRaster.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        self.values = []
        form = self.form()
        self.band = self.band_combo(form, only_if_many=True)
        self.main_layout.addLayout(form)
        colors = self.form()
        self.ramp_button = self.make_ramp_button()
        self.ramp_button.setColorRamp(QgsGradientColorRamp(QColor("#2b83ba"), QColor("#d7191c")))
        self.ramp_button.colorRampChanged.connect(self.emit_changed)
        colors.addRow(tr("Esquema de color"), self.ramp_button)
        self.colors = QSpinBox()
        self.colors.setRange(2, rr.MAX_DISCRETE_COLORS)
        self.colors.setValue(8)
        self.colors.valueChanged.connect(self.emit_changed)
        colors.addRow(tr("Número de colores"), self.colors)
        self.repeat = QCheckBox(tr("Repetir los colores"))
        self.repeat.setToolTip(tr("Como ArcGIS Pro: el color es el resto de dividir el valor entre el número de colores.\n"
                               "Sin marcar, el rango se parte en intervalos iguales, uno por color."))
        self.repeat.setChecked(True)
        self.repeat.toggled.connect(self.emit_changed)
        colors.addRow("", self.repeat)
        self.stretch = self.compact(QComboBox())
        for key in (rr.MIN_MAX, rr.STD_DEV, rr.PERCENT_CLIP):
            self.stretch.addItem(rr.STRETCHES[key], key)
        self.stretch.currentIndexChanged.connect(self._recompute_and_apply)
        colors.addRow(tr("Rango de valores"), self.stretch)
        values_row = QHBoxLayout()
        self.minimum, self.maximum = _number(), _number()
        for spin in (self.minimum, self.maximum):
            spin.editingFinished.connect(self.emit_changed)
        values_row.addWidget(self.minimum, 1)
        values_row.addWidget(QLabel("a"))
        values_row.addWidget(self.maximum, 1)
        colors.addRow(tr("Mínimo / máximo"), values_row)
        self.decimals = QSpinBox()
        self.decimals.setRange(0, 10)
        self.decimals.setValue(2)
        self.decimals.valueChanged.connect(self.emit_changed)
        colors.addRow(tr("Decimales"), self.decimals)
        self.summary = self.hint("")
        colors.addRow(self.summary)
        self.tabs = QTabWidget()
        style_tabs(self.tabs, INNER_TABS)
        self.tabs.addTab(tab_page(colors), tr("Colores"))
        self.tabs.addTab(tab_page(self.mask_form()), tr("Máscara"))
        self.main_layout.addWidget(self.tabs, 1)

    def _load_values(self):
        self.values = rr.sample_values(self.layer, self.band.currentBand())

    def _recompute(self):
        low, high = rr.stretch_range(self.values, self.stretch.currentData())
        with self.loading():
            self.minimum.setValue(low)
            self.maximum.setValue(high)
        self.summary.setText(tr("Muestra de {values} píxeles · de {format_number} a {format_number2}").format(values=len(self.values), format_number=cls.format_number(low, 2), format_number2=cls.format_number(high, 2)))

    def _recompute_and_apply(self, *_):
        if self._loading:
            return
        try:
            self._recompute()
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self.emit_changed()

    def on_band_changed(self):
        try:
            self._load_values()
            self._recompute()
        except ValueError as error:
            self.summary.setText(f"⚠ {error}")
            return
        self.emit_changed()

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            self.band.setLayer(layer)
            self.band.setBand(1)
            self._load_values()
            self._recompute()
            # Un rango enorme daría una parada por valor: se empieza por intervalos.
            self.repeat.setChecked(self.maximum.value() - self.minimum.value() < rr.MAX_REPEATED_VALUES - 1)

    def load(self, layer, renderer, config):
        if not isinstance(renderer, QgsSingleBandPseudoColorRenderer) or config.get("renderer") != self.renderer_id:
            return False
        with self.loading():
            self._set_layer(layer)
            self.load_nodata(renderer)
            self.band.setLayer(layer)
            self.band.setBand(renderer.inputBand() if hasattr(renderer, "inputBand") else renderer.band())
            self.stretch.setCurrentIndex(max(0, self.stretch.findData(config.get("stretch", rr.MIN_MAX))))
            self.colors.setValue(int(config.get("colors", 8)))
            self.decimals.setValue(int(config.get("decimals", 2)))
            self.repeat.setChecked(bool(config.get("repeat")))
            ramp = ramps.ramp_from_config(config.get("ramp"))
            if ramp is not None:
                self.ramp_button.setColorRamp(ramp)
            self._load_values()
            self.minimum.setValue(float(config.get("minimum", renderer.classificationMin())))
            self.maximum.setValue(float(config.get("maximum", renderer.classificationMax())))
            self.summary.setText(tr("Muestra de {values} píxeles").format(values=len(self.values)))
        return True

    def build(self):
        ramp = self.ramp_button.colorRamp()
        renderer = rr.build_discrete(
            self.layer, self.band.currentBand(), ramp, self.minimum.value(), self.maximum.value(), self.colors.value(), self.decimals.value(), self.repeat.isChecked()
        )
        config = {
            "renderer": self.renderer_id,
            "stretch": self.stretch.currentData(),
            "colors": self.colors.value(),
            "decimals": self.decimals.value(),
            "repeat": self.repeat.isChecked(),
            "minimum": self.minimum.value(),
            "maximum": self.maximum.value(),
            "ramp": ramps.ramp_to_config(ramp),
        }
        return self.apply_nodata(renderer), config


# ---------------------------------------------------------------------------
# Campo vectorial
# ---------------------------------------------------------------------------

class RasterVectorFieldPanel(RasterPanel):
    """Genera una capa de flechas; no cambia la simbología del ráster."""

    renderer_id = "raster_vector_field"
    title = tr("Campo vectorial")
    description = tr("Dibuja flechas según la magnitud y la dirección (o las componentes U y V) de dos bandas.")
    icon_name = "/mIconRaster.svg"
    applies_to_layer = False

    #: Se emite con las opciones cuando el usuario pide crear la capa de flechas.
    createRequested = pyqtSignal(dict)

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        form = self.form()
        self.mode = self.compact(QComboBox())
        self.mode.addItem(tr("Magnitud y dirección"), rr.MAGNITUDE_DIRECTION)
        self.mode.addItem(tr("Componentes U (este) y V (norte)"), rr.U_V)
        self.mode.currentIndexChanged.connect(self._update_labels)
        form.addRow(tr("Datos de las bandas"), self.mode)
        self.band_a = QgsRasterBandComboBox()
        self.band_b = QgsRasterBandComboBox()
        self.label_a, self.label_b = QLabel(tr("Magnitud")), QLabel(tr("Dirección"))
        form.addRow(self.label_a, self.band_a)
        form.addRow(self.label_b, self.band_b)
        self.style = self.compact(QComboBox())
        self.style.addItem(tr("Geográfica (desde el norte, horario)"), rr.GEOGRAPHIC)
        self.style.addItem(tr("Aritmética (desde el este, antihorario)"), rr.ARITHMETIC)
        self.style_label = QLabel(tr("Sistema de referencia angular"))
        form.addRow(self.style_label, self.style)
        self.comes_from = QCheckBox(tr("Invertir símbolos"))
        self.comes_from.setToolTip(tr("Actívalo si la dirección indica de dónde sopla (como el viento meteorológico) y no hacia dónde va."))
        form.addRow(self.comes_from)
        self.step = QSpinBox()
        self.step.setRange(1, 5000)
        self.step.setValue(10)
        form.addRow(tr("Una flecha cada (píxeles)"), self.step)
        self.symbol = self.compact(QComboBox())
        for key, name in rr.VECTOR_SYMBOLS.items():
            self.symbol.addItem(name, key)
        self.symbol.currentIndexChanged.connect(self._update_labels)
        form.addRow(tr("Tipo de símbolo"), self.symbol)
        self.unit, self.legend_unit = self.compact(QComboBox()), self.compact(QComboBox())
        for key, (name, _factor) in rr.SPEED_UNITS.items():
            self.unit.addItem(name, key)
            self.legend_unit.addItem(name, key)
        self.unit_label, self.legend_unit_label = QLabel(tr("Unidad de los datos")), QLabel(tr("Unidad de la leyenda"))
        form.addRow(self.unit_label, self.unit)
        form.addRow(self.legend_unit_label, self.legend_unit)
        self.limits = QLineEdit()
        self.limits_label = QLabel(tr("Límites de velocidad"))
        self.limits.setToolTip(tr("Velocidades que separan las clases, en la unidad de la leyenda y separadas por punto y coma."))
        form.addRow(self.limits_label, self.limits)
        self.limits_hint = self.hint(tr("Estos límites son una propuesta del plugin, no los de ArcGIS Pro, que no encontramos publicados. Cámbialos si los conoces."))
        form.addRow(self.limits_hint)
        self._limits_unit = self.legend_unit.currentData()
        self._set_limits([v * rr.SPEED_UNITS["m/s"][1] / rr.SPEED_UNITS[self._limits_unit][1] for v in rr.OCEAN_LIMITS])
        self.legend_unit.currentIndexChanged.connect(self._convert_limits)
        self.main_layout.addLayout(form)
        create = QPushButton(theme.tool_icon("/mActionNewVectorLayer.svg"), tr("Crear capa de flechas"))
        create.clicked.connect(self._request)
        self.main_layout.addWidget(create)
        self.main_layout.addWidget(
            self.hint(
                tr("QGIS no dibuja campos vectoriales sobre rásteres, así que se crea una capa de puntos con una flecha por "
                "celda, girada según la dirección. Las barbas marcan 5, 10 y 50 nudos (hemisferio norte). No cambia la simbología del ráster.")
            )
        )
        self.main_layout.addStretch(1)
        self._update_labels()

    def _set_limits(self, limits):
        self.limits.setText("; ".join(f"{limit:.4g}" for limit in limits))

    def _read_limits(self):
        try:
            limits = [float(text.replace(",", ".")) for text in self.limits.text().split(";") if text.strip()]
        except ValueError:
            raise ValueError(tr("Escribe los límites de velocidad como números separados por punto y coma.")) from None
        return rr.clean_limits(limits)

    def _convert_limits(self, *_):
        """Al cambiar la unidad de la leyenda, los límites se convierten (si no son válidos, se dejan como están)."""
        previous, self._limits_unit = self._limits_unit, self.legend_unit.currentData()
        try:
            limits = self._read_limits()
        except ValueError as error:
            self.limits_hint.setText(f"⚠ {error}")
            return
        factor = rr.SPEED_UNITS[previous][1] / rr.SPEED_UNITS[self._limits_unit][1]
        self._set_limits([limit * factor for limit in limits])

    def _update_labels(self, *_):
        uv = self.mode.currentData() == rr.U_V
        self.label_a.setText(tr("U (este)") if uv else tr("Magnitud"))
        self.label_b.setText(tr("V (norte)") if uv else tr("Dirección"))
        for widget in (self.style, self.style_label):
            widget.setVisible(not uv)
        symbol = self.symbol.currentData()
        for widget in (self.unit, self.unit_label):
            widget.setVisible(symbol in (rr.WIND_BARBS, rr.BEAUFORT, rr.OCEAN))
        for widget in (self.legend_unit, self.legend_unit_label):
            widget.setVisible(symbol in (rr.BEAUFORT, rr.OCEAN))
        for widget in (self.limits, self.limits_label, self.limits_hint):
            widget.setVisible(symbol == rr.OCEAN)

    def options(self):
        ocean = self.symbol.currentData() == rr.OCEAN
        return {
            "mode": self.mode.currentData(),
            "band_a": self.band_a.currentBand(),
            "band_b": self.band_b.currentBand(),
            "style": self.style.currentData(),
            "comes_from": self.comes_from.isChecked(),
            "step": self.step.value(),
            "extra": {
                "symbol": self.symbol.currentData(),
                "unit": self.unit.currentData(),
                "legend_unit": self.legend_unit.currentData(),
                "limits": self._read_limits() if ocean else None,
            },
        }

    def _request(self):
        try:
            options = self.options()
        except ValueError as error:
            QMessageBox.warning(self, tr("Campo vectorial"), str(error))
            return
        if options["band_a"] == options["band_b"]:
            QMessageBox.warning(self, tr("Campo vectorial"), tr("Elige dos bandas distintas."))
            return
        self.createRequested.emit(options)

    def supports(self, layer):
        return is_raster(layer) and layer.bandCount() >= 2

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._set_layer(layer)
            self.band_a.setLayer(layer)
            self.band_b.setLayer(layer)
            self.band_a.setBand(1)
            self.band_b.setBand(2 if layer.bandCount() >= 2 else 1)
            self.step.setValue(max(1, max(layer.width(), layer.height()) // 40))

    def load(self, layer, renderer, config):
        return False

    def build(self):
        raise ValueError(tr("El campo vectorial crea una capa nueva: usa «Crear capa de flechas»."))
