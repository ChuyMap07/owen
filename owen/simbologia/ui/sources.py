"""Selector de campo numérico reutilizable: campo/expresión, normalización y rango de datos."""

from qgis.PyQt.QtCore import pyqtSignal
from qgis.PyQt.QtWidgets import QComboBox, QHBoxLayout, QLabel, QToolButton, QWidget
from qgis.gui import QgsDoubleSpinBox, QgsFieldExpressionWidget

from ..core import classification as cls
from ..core import data, expressions
from . import theme
from .widgets import numeric_field_filter
from ..i18n import tr


def normalization_key(mode, field=None):
    """Clave de texto para el combo de normalización: ``modo`` o ``modo|campo``."""
    return f"{mode}|{field}" if field else str(mode)


class NumericSource(QWidget):
    """Agrega filas a un ``QFormLayout`` existente.

    Señales:

    * :attr:`sourceChanged` — cambió el campo o la normalización (los valores se recargaron).
    * :attr:`rangeChanged` — el usuario editó el rango de datos.
    """

    sourceChanged = pyqtSignal()
    rangeChanged = pyqtSignal()

    def __init__(self, form, label=tr("Campo"), normalization=True, data_range=False, allow_empty=False, suffix="", range_form=None, parent=None):
        super().__init__(parent)
        self.hide()  # solo agrupa controles que van en ``form``; con padre para que se borre con el panel
        self.layer = None
        self.values = []
        self._quiet = False

        self.field_widget = QgsFieldExpressionWidget()
        self.field_widget.setFilters(numeric_field_filter())
        self.field_widget.setAllowEmptyFieldName(allow_empty)
        self.field_widget.fieldChanged.connect(self._on_source_changed)
        form.addRow(label, self.field_widget)

        self.normalization = None
        if normalization:
            self.normalization = QComboBox()
            self.normalization.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            self.normalization.setMinimumContentsLength(8)
            self.normalization.currentIndexChanged.connect(self._on_source_changed)
            form.addRow(tr("Normalización") + suffix, self.normalization)

        self.minimum = self.maximum = None
        if data_range:
            row = QHBoxLayout()
            self.minimum = self._spin()
            self.maximum = self._spin()
            reset = QToolButton()
            reset.setIcon(theme.tool_icon("/mActionRefresh.svg"))
            reset.setToolTip(tr("Usar el mínimo y el máximo de los datos"))
            reset.clicked.connect(self.reset_range)
            row.addWidget(self.minimum, 1)
            row.addWidget(QLabel("a"))
            row.addWidget(self.maximum, 1)
            row.addWidget(reset)
            (form if range_form is None else range_form).addRow(tr("Rango de datos"), row)

    def _spin(self):
        spin = QgsDoubleSpinBox()
        spin.setDecimals(4)
        spin.setRange(-1e15, 1e15)
        spin.setShowClearButton(False)
        spin.editingFinished.connect(self._on_range_edited)
        return spin

    # -- API -----------------------------------------------------------------------
    def set_layer(self, layer):
        self._quiet = True
        try:
            self.layer = layer
            self.field_widget.setLayer(layer)
            if self.normalization is not None:
                self._populate_normalization(layer)
        finally:
            self._quiet = False

    def set_field(self, name, is_expression=False):
        self._quiet = True
        try:
            if is_expression:
                self.field_widget.setExpression(name or "")
            else:
                self.field_widget.setField(name or "")
        finally:
            self._quiet = False

    def source(self):
        field, is_expression, is_valid = self.field_widget.currentField()
        if not field or not is_valid:
            return None, False
        return field, is_expression

    def normalization_choice(self):
        if self.normalization is None or not self.normalization.currentData():
            return expressions.NORMALIZE_NONE, None
        mode, _, name = str(self.normalization.currentData()).partition("|")
        return mode, (name or None)

    def expression(self):
        source, is_expression = self.source()
        if source is None:
            return None
        mode, field = self.normalization_choice()
        return expressions.normalized_expression(source, is_expression, mode, field)

    def value_expression(self):
        """Expresión siempre evaluable (un campo simple va entre comillas)."""
        source, is_expression = self.source()
        if source is None:
            return None
        mode, field = self.normalization_choice()
        if mode in (None, expressions.NORMALIZE_NONE):
            return expressions.source_expression(source, is_expression)
        return expressions.normalized_expression(source, is_expression, mode, field)

    def load_values(self):
        expression = self.value_expression()
        self.values = cls.clean_values(data.numeric_values(self.layer, expression)) if expression else []
        return self.values

    def data_range(self):
        return self.minimum.value(), self.maximum.value()

    def set_range(self, low, high):
        self.minimum.setValue(float(low))
        self.maximum.setValue(float(high))

    def reset_range(self):
        if self.minimum is None:
            return
        if self.values:
            self.set_range(self.values[0], self.values[-1])
        else:
            self.set_range(0, 0)
        self.rangeChanged.emit()

    def config(self):
        source, is_expression = self.source()
        mode, field = self.normalization_choice()
        result = {"source": source, "is_expression": is_expression, "normalization": [mode, field]}
        if self.minimum is not None:
            result["data_min"], result["data_max"] = self.data_range()
        return result

    def load_config(self, config):
        """Restaura sin emitir señales. No recarga valores (llama :meth:`load_values` después)."""
        self._quiet = True
        try:
            if self.normalization is not None and config.get("normalization"):
                index = self.normalization.findData(normalization_key(*config["normalization"]))
                self.normalization.setCurrentIndex(max(0, index))
            self.set_field(config.get("source"), config.get("is_expression", False))
            self._quiet = True
            if self.minimum is not None and "data_min" in config:
                self.set_range(config["data_min"], config["data_max"])
        finally:
            self._quiet = False

    # -- interno --------------------------------------------------------------------
    def _populate_normalization(self, layer):
        self.normalization.clear()
        for key in (expressions.NORMALIZE_NONE, expressions.NORMALIZE_PERCENT, expressions.NORMALIZE_LOG):
            self.normalization.addItem(expressions.NORMALIZATIONS[key], normalization_key(key))
        self.normalization.insertSeparator(self.normalization.count())
        for field in layer.fields():
            if field.isNumeric():
                self.normalization.addItem(field.name(), normalization_key(expressions.NORMALIZE_FIELD, field.name()))

    def _on_source_changed(self, *_):
        if self._quiet:
            return
        self.sourceChanged.emit()

    def _on_range_edited(self):
        if not self._quiet:
            self.rangeChanged.emit()
