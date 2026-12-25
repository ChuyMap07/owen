"""Pestaña "Variar por atributo": transparencia, tamaño, rotación, color y desplazamiento."""

from qgis.PyQt.QtCore import pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import QComboBox, QHBoxLayout, QLabel, QSpinBox, QVBoxLayout, QWidget
from qgis.core import QgsGradientColorRamp
from qgis.gui import QgsDoubleSpinBox, QgsFieldExpressionWidget

from ..core import ramps, variation
from ..core.class_table import COLOR_TARGETS, FILL
from .class_view import FieldSection
from .panel_base import RendererPanel
from .sources import NumericSource
from .widgets import numeric_field_filter
from ..i18n import tr

#: Variaciones que no tienen sentido con cierta simbología primaria (igual que en ArcGIS Pro).
BLOCKED = {
    "proportional_symbols": {variation.SIZE: tr("el tamaño ya lo define Símbolos proporcionales")},
    "graduated_symbols": {variation.SIZE: tr("el tamaño ya lo define Símbolos graduados")},
    "unclassed_colors": {variation.COLOR: tr("el color ya lo define Colores sin clasificar")},
    "bivariate_colors": {variation.COLOR: tr("el color ya lo define Colores bivariantes")},
}
UNSUPPORTED_PRIMARY = {
    "dot_density": tr("Densidad de puntos no admite variaciones por atributo."),
    "heatmap": tr("El mapa de calor no admite variaciones por atributo."),
}

TITLES = {
    variation.TRANSPARENCY: tr("Transparencia"),
    variation.SIZE: tr("Tamaño"),
    variation.ROTATION: tr("Rotación"),
    variation.COLOR: tr("Color"),
    variation.OFFSET: tr("Desplazamiento"),
}


class VaryPanel(QWidget):
    changed = pyqtSignal()

    def __init__(self, canvas=None, parent=None):
        super().__init__(parent)
        self.layer = None
        self.kind = None
        self._loading = False
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        self.notice = RendererPanel.hint("")
        layout.addWidget(self.notice)

        self.groups = {}
        self.blocked_labels = {}

        # Transparencia
        form = self._group(layout, variation.TRANSPARENCY)
        self.transparency = NumericSource(form, data_range=True, allow_empty=True, parent=self)
        row = QHBoxLayout()
        self.transparency_from = self._percent(0)
        self.transparency_to = self._percent(70)
        row.addWidget(self.transparency_from, 1)
        row.addWidget(QLabel("a"))
        row.addWidget(self.transparency_to, 1)
        form.addRow(tr("Transparencia (%)"), row)

        # Tamaño
        form = self._group(layout, variation.SIZE)
        self.size = NumericSource(form, data_range=True, allow_empty=True, parent=self)
        row = QHBoxLayout()
        self.size_from = self._mm(1.0)
        self.size_to = self._mm(8.0)
        row.addWidget(self.size_from, 1)
        row.addWidget(QLabel("a"))
        row.addWidget(self.size_to, 1)
        self.size_label = QLabel(tr("Tamaño (mm)"))
        form.addRow(self.size_label, row)
        self.size_scale = RendererPanel.compact(QComboBox())
        for key, name in variation.SCALE_TYPES.items():
            self.size_scale.addItem(name, key)
        self.size_scale.currentIndexChanged.connect(self._emit)
        form.addRow(tr("Escala"), self.size_scale)

        # Rotación
        form = self._group(layout, variation.ROTATION)
        self.rotation_field = QgsFieldExpressionWidget()
        self.rotation_field.setFilters(numeric_field_filter())
        self.rotation_field.fieldChanged.connect(self._emit)
        form.addRow(tr("Campo"), self.rotation_field)
        self.rotation_style = RendererPanel.compact(QComboBox())
        self.rotation_style.addItem(tr("Geográfica (desde el norte, horario)"), variation.GEOGRAPHIC)
        self.rotation_style.addItem(tr("Aritmética (desde el este, antihorario)"), variation.ARITHMETIC)
        self.rotation_style.currentIndexChanged.connect(self._emit)
        form.addRow(tr("Estilo"), self.rotation_style)

        # Color
        form = self._group(layout, variation.COLOR)
        self.color = NumericSource(form, data_range=True, allow_empty=True, parent=self)
        self.color_ramp = RendererPanel.make_ramp_button()
        self.color_ramp.setColorRamp(QgsGradientColorRamp(QColor("#ffffb2"), QColor("#bd0026")))
        self.color_ramp.colorRampChanged.connect(self._emit)
        form.addRow(tr("Esquema de color"), self.color_ramp)
        self.color_target = RendererPanel.compact(QComboBox())
        for key, name in COLOR_TARGETS.items():
            self.color_target.addItem(name, key)
        self.color_target.setToolTip(tr("Parte del polígono que recibe el esquema de color"))
        self.color_target.currentIndexChanged.connect(self._emit)
        self.color_target_label = QLabel(tr("Aplicar a"))
        form.addRow(self.color_target_label, self.color_target)

        # Desplazamiento
        form = self._group(layout, variation.OFFSET)
        self.offset_x = QgsFieldExpressionWidget()
        self.offset_y = QgsFieldExpressionWidget()
        for widget in (self.offset_x, self.offset_y):
            widget.setFilters(numeric_field_filter())
            widget.fieldChanged.connect(self._emit)
        form.addRow("X (mm)", self.offset_x)
        self.offset_y_label = QLabel(tr("Y (mm)"))
        form.addRow(self.offset_y_label, self.offset_y)
        self.offset_hint = RendererPanel.hint(tr("Puede ser un campo, una expresión o un número fijo."))
        form.addRow(self.offset_hint)

        for widget in (self.rotation_field, self.offset_x, self.offset_y):
            widget.setAllowEmptyFieldName(True)
        self.rotation_field.fieldChanged.connect(lambda *_: self._follow_field(variation.ROTATION))
        for widget in (self.offset_x, self.offset_y):
            widget.fieldChanged.connect(lambda *_: self._follow_field(variation.OFFSET))
        for source in (self.transparency, self.size, self.color):
            source.sourceChanged.connect(lambda s=source: self._on_source_changed(s))
            source.rangeChanged.connect(self._emit)
        layout.addStretch(1)

    # -- construcción ------------------------------------------------------------------
    def _group(self, layout, key):
        box = FieldSection(TITLES[key])
        box.on_clear = lambda k=key: self._clear_fields(k)
        box.toggled.connect(lambda checked, k=key: self._on_toggled(k, checked))
        inner = QVBoxLayout(box.body)
        inner.setContentsMargins(16, 0, 0, 4)
        blocked = RendererPanel.hint("")
        blocked.setVisible(False)
        inner.addWidget(blocked)
        form = RendererPanel.form()
        inner.addLayout(form)
        layout.addWidget(box)
        self.groups[key] = box
        self.blocked_labels[key] = blocked
        return form

    def _percent(self, value):
        spin = QSpinBox()
        spin.setRange(0, 100)
        spin.setSuffix(" %")
        spin.setValue(value)
        spin.valueChanged.connect(self._emit)
        return spin

    def _mm(self, value):
        spin = QgsDoubleSpinBox()
        spin.setDecimals(2)
        spin.setRange(0.0, 500.0)
        spin.setSingleStep(0.5)
        spin.setValue(value)
        spin.setShowClearButton(False)
        spin.editingFinished.connect(self._emit)
        return spin

    # -- capa y simbología primaria -------------------------------------------------------
    def set_layer(self, layer, kind, primary_id):
        self._loading = True
        try:
            self.layer, self.kind = layer, kind
            for source in (self.transparency, self.size, self.color):
                source.set_layer(layer)
            for widget in (self.rotation_field, self.offset_x, self.offset_y):
                widget.setLayer(layer)
            self.size_label.setText(tr("Ancho (mm)") if kind == "line" else (tr("Ancho de contorno (mm)") if kind == "polygon" else tr("Tamaño (mm)")))
            for widget in (self.color_target, self.color_target_label):
                widget.setVisible(kind == "polygon")
            is_line = kind == "line"
            self.offset_y.setVisible(not is_line)
            self.offset_y_label.setVisible(not is_line)
            self.offset_hint.setText(
                tr("En líneas el desplazamiento es perpendicular a la línea.") if is_line
                else tr("Puede ser un campo, una expresión o un número fijo.")
            )
            self.set_primary(primary_id)
        finally:
            self._loading = False

    def set_primary(self, primary_id):
        unsupported = UNSUPPORTED_PRIMARY.get(primary_id)
        self.notice.setText(unsupported or "")
        self.notice.setVisible(bool(unsupported))
        blocked = BLOCKED.get(primary_id, {})
        for key, box in self.groups.items():
            reason = blocked.get(key)
            if key == variation.ROTATION and self.kind != "point":
                reason = tr("la rotación solo aplica a capas de puntos")
            label = self.blocked_labels[key]
            label.setText(tr("No disponible: {reason}.").format(reason=reason) if reason else "")
            label.setVisible(bool(reason))
            box.setEnabled(not unsupported and not reason)

    def is_supported(self, primary_id):
        return primary_id not in UNSUPPORTED_PRIMARY

    # -- eventos ---------------------------------------------------------------------
    def _emit(self, *_):
        if not self._loading:
            self.changed.emit()

    def _on_toggled(self, key, checked):
        if self._loading:
            return
        if checked:
            self.groups[key].setCollapsed(False)
            self._ensure_defaults(key)
        self.changed.emit()

    def _field_widgets(self, key):
        return {variation.TRANSPARENCY: [self.transparency.field_widget], variation.SIZE: [self.size.field_widget],
                variation.COLOR: [self.color.field_widget], variation.ROTATION: [self.rotation_field],
                variation.OFFSET: [self.offset_x, self.offset_y]}[key]

    def _follow_field(self, key):
        """La variación está activa mientras tenga campo, como en ArcGIS Pro."""
        if not self._loading:
            self.groups[key].setChecked(any(widget.currentField()[0] for widget in self._field_widgets(key)))

    def _clear_fields(self, key):
        loading, self._loading = self._loading, True
        try:
            for widget in self._field_widgets(key):
                blocked = widget.blockSignals(True)
                widget.setField("")
                widget.blockSignals(blocked)
        finally:
            self._loading = loading

    def _ensure_defaults(self, key):
        """Al activar una variación por primera vez, elegir un campo y su rango."""
        source = {variation.TRANSPARENCY: self.transparency, variation.SIZE: self.size, variation.COLOR: self.color}.get(key)
        first = next((f.name() for f in self.layer.fields() if f.isNumeric() and f.name().lower() not in ("fid", "id", "objectid")), None)
        if source is not None and source.source()[0] is None and first:
            source.set_field(first)
            self._on_source_changed(source, emit=False)
        if key == variation.ROTATION and not self.rotation_field.currentField()[0] and first:
            self.rotation_field.setField(first)

    def _on_source_changed(self, source, emit=True):
        if self._loading:
            return
        try:
            source.load_values()
        except ValueError:
            source.values = []
        self._loading = True
        try:
            source.reset_range()
        finally:
            self._loading = False
        if emit:
            key = {id(self.transparency): variation.TRANSPARENCY, id(self.size): variation.SIZE, id(self.color): variation.COLOR}[id(source)]
            self._follow_field(key)
            self.changed.emit()

    # -- configuración -------------------------------------------------------------------
    def _active(self, key):
        box = self.groups[key]
        return box.isChecked() and box.isEnabled()

    def config(self):
        result = {}
        if self._active(variation.TRANSPARENCY):
            item = self.transparency.config()
            item.update(enabled=True, out_min=self.transparency_from.value(), out_max=self.transparency_to.value())
            result[variation.TRANSPARENCY] = item
        if self._active(variation.SIZE):
            item = self.size.config()
            item.update(enabled=True, out_min=self.size_from.value(), out_max=self.size_to.value(), scale=self.size_scale.currentData())
            result[variation.SIZE] = item
        if self._active(variation.ROTATION):
            field, is_expression, valid = self.rotation_field.currentField()
            if field and valid:
                result[variation.ROTATION] = {
                    "enabled": True, "source": field, "is_expression": is_expression, "style": self.rotation_style.currentData()
                }
        if self._active(variation.COLOR):
            item = self.color.config()
            item.update(enabled=True, ramp=ramps.ramp_to_config(self.color_ramp.colorRamp()),
                        target=self.color_target.currentData() if self.kind == "polygon" else FILL)
            result[variation.COLOR] = item
        if self._active(variation.OFFSET):
            result[variation.OFFSET] = {"enabled": True, "x": _expression_text(self.offset_x), "y": _expression_text(self.offset_y)}
        # Las variaciones incompletas no se aplican (por ejemplo, sin campo elegido).
        return {k: v for k, v in result.items() if k == variation.OFFSET or v.get("source")}

    def validate(self, config):
        for key, item in config.items():
            if "data_min" in item and float(item["data_max"]) <= float(item["data_min"]):
                raise ValueError(tr("{v}: el máximo del rango de datos debe ser mayor que el mínimo.").format(v=TITLES[key]))
            if key == variation.COLOR:
                ramps.ramp_stops(ramps.ramp_from_config(item["ramp"]))

    def load(self, config):
        self._loading = True
        try:
            for key, box in self.groups.items():
                item = (config or {}).get(key) or {}
                box.setChecked(bool(item.get("enabled")))
                box.setCollapsed(not item.get("enabled"))
            item = (config or {}).get(variation.TRANSPARENCY) or {}
            if item:
                self.transparency.load_config(item)
                self.transparency_from.setValue(int(item.get("out_min", 0)))
                self.transparency_to.setValue(int(item.get("out_max", 70)))
            item = (config or {}).get(variation.SIZE) or {}
            if item:
                self.size.load_config(item)
                self.size_from.setValue(float(item.get("out_min", 1)))
                self.size_to.setValue(float(item.get("out_max", 8)))
                self.size_scale.setCurrentIndex(max(0, self.size_scale.findData(item.get("scale", variation.SCALE_LINEAR))))
            item = (config or {}).get(variation.ROTATION) or {}
            if item:
                if item.get("is_expression"):
                    self.rotation_field.setExpression(item["source"])
                else:
                    self.rotation_field.setField(item["source"])
                self.rotation_style.setCurrentIndex(max(0, self.rotation_style.findData(item.get("style"))))
            item = (config or {}).get(variation.COLOR) or {}
            if item:
                self.color.load_config(item)
                ramp = ramps.ramp_from_config(item.get("ramp"))
                if ramp is not None:
                    self.color_ramp.setColorRamp(ramp)
                self.color_target.setCurrentIndex(max(0, self.color_target.findData(item.get("target", FILL))))
            item = (config or {}).get(variation.OFFSET) or {}
            if item:
                self.offset_x.setExpression(item.get("x", ""))
                self.offset_y.setExpression(item.get("y", ""))
            for source in (self.transparency, self.size, self.color):
                try:
                    source.load_values()
                except ValueError:
                    source.values = []
        finally:
            self._loading = False

    def reset(self):
        self.load({})


def _expression_text(widget):
    """Texto de expresión del widget: un campo simple se protege con comillas dobles."""
    from ..core.expressions import quote_field

    field, is_expression, valid = widget.currentField()
    if not field or not valid:
        return ""
    return field if is_expression else quote_field(field)
