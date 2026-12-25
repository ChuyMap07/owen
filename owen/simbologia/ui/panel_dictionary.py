"""Panel "Diccionario" (renderizador Diccionario de ArcGIS Pro, aproximado)."""

from qgis.PyQt.QtWidgets import QComboBox, QLineEdit
from qgis.core import QgsCategorizedSymbolRenderer, QgsStyle
from qgis.gui import QgsFieldComboBox, QgsFieldExpressionWidget

from ..core import dictionary, renderers
from ..core.expressions import source_expression
from .panel_base import RendererPanel
from .widgets import numeric_field_filter
from ..i18n import tr

FIELD_SLOTS = 3


class DictionaryPanel(RendererPanel):
    renderer_id = "dictionary"
    title = tr("Diccionario")
    description = (tr("Símbolos de un estilo elegidos por clave: los valores de los campos dan el nombre del símbolo. "
                   "Importa primero el .stylx del diccionario en la Galería."))
    icon_name = "/rendererCategorizedSymbol.svg"
    supports_variations = False

    def __init__(self, canvas=None, parent=None, style=None):
        super().__init__(canvas, parent)
        self.style = style or QgsStyle.defaultStyle()
        self.report = {"found": [], "missing": {}}
        form = self.form()
        self.fields = []
        for index in range(FIELD_SLOTS):
            combo = QgsFieldComboBox()
            combo.setAllowEmptyFieldName(index > 0)
            combo.fieldChanged.connect(self._on_changed)
            form.addRow(tr("Campo {v}").format(v=index + 1), combo)
            self.fields.append(combo)
        self.mode = self.compact(QComboBox(), 16)
        for key, name in dictionary.MODES.items():
            self.mode.addItem(name, key)
        self.mode.currentIndexChanged.connect(self._on_changed)
        form.addRow(tr("Composición"), self.mode)
        self.separator = QLineEdit("_")
        self.separator.setMaximumWidth(60)
        self.separator.setToolTip(tr("Texto entre los valores de los campos al armar la clave unida (p. ej. Tuberia_PVC)."))
        self.separator.editingFinished.connect(self._on_changed)
        form.addRow(tr("Separador"), self.separator)
        self.scaling = QgsFieldExpressionWidget()
        self.scaling.setFilters(numeric_field_filter())
        self.scaling.setAllowEmptyFieldName(True)
        self.scaling.setToolTip(tr("Campo o expresión que multiplica el tamaño del símbolo: 1 = original, 2 = doble. Vacío = sin cambio."))
        self.scaling.fieldChanged.connect(self._on_changed)
        form.addRow(tr("Escalar por"), self.scaling)
        self.missing_symbol = self.make_symbol_button(tr("Símbolo para claves sin símbolo"))
        self.missing_symbol.changed.connect(self.emit_changed)
        form.addRow(tr("Sin símbolo"), self.missing_symbol)
        self.main_layout.addLayout(form)
        self.summary = self.hint(self.description)
        self.main_layout.addWidget(self.summary)
        self.main_layout.addStretch(1)

    def _on_changed(self, *_):
        self.separator.setEnabled(self.mode.currentData() == dictionary.JOINED)
        self.emit_changed()

    def _prepare(self, layer):
        self._set_layer(layer)
        for combo in self.fields:
            combo.setLayer(layer)
        self.scaling.setLayer(layer)
        self.set_symbol_type(self.missing_symbol, self.kind)
        self.missing_symbol.setLayer(layer)

    def chosen_fields(self):
        return [combo.currentField() for combo in self.fields if combo.currentField()]

    def initialize(self, layer, template_symbol):
        with self.loading():
            self._prepare(layer)
            self.fields[0].setField(layer.fields()[0].name() if layer.fields().count() else "")
            for combo in self.fields[1:]:
                combo.setField("")
            self.scaling.setField("")
            self.mode.setCurrentIndex(0)
            self.separator.setText("_")
            self.missing_symbol.setSymbol(renderers.default_symbol(layer))

    def load(self, layer, renderer, config):
        if not isinstance(renderer, QgsCategorizedSymbolRenderer) or config.get("renderer") != self.renderer_id:
            return False
        with self.loading():
            self._prepare(layer)
            names = list(config.get("fields") or [])
            for index, combo in enumerate(self.fields):
                combo.setField(names[index] if index < len(names) else "")
            self.mode.setCurrentIndex(max(0, self.mode.findData(config.get("mode", dictionary.JOINED))))
            self.separator.setText(config.get("separator", "_"))
            self.separator.setEnabled(self.mode.currentData() == dictionary.JOINED)
            scaling = config.get("scaling") or ""
            if config.get("scaling_is_expression"):
                self.scaling.setExpression(scaling)
            else:
                self.scaling.setField(scaling)
            other = [c for c in renderer.categories() if c.value() in ("", None)]
            self.missing_symbol.setSymbol(dictionary.unscaled(other[0].symbol() if other else renderers.default_symbol(layer)))
        return True

    def build(self):
        fields = self.chosen_fields()
        scaling, scaling_is_expression, valid = self.scaling.currentField()
        if scaling and not valid:
            raise ValueError(tr("La expresión de «Escalar por» no es válida."))
        renderer, self.report = dictionary.build_dictionary(
            self.layer, self.style, fields, self.separator.text(), self.mode.currentData(), self.missing_symbol.symbol(),
            source_expression(scaling, scaling_is_expression) if scaling else None,
        )
        missing = self.report["missing"]
        text = tr("{v} claves con símbolo").format(v=len(self.report['found']))
        if missing:
            sample = ", ".join(sorted(missing)[:5]) + ("…" if len(missing) > 5 else "")
            text += tr(" · {missing} sin símbolo: {sample}").format(missing=len(missing), sample=sample)
        self.summary.setText(text)
        config = {
            "renderer": self.renderer_id,
            "fields": fields,
            "mode": self.mode.currentData(),
            "separator": self.separator.text(),
            "scaling": scaling,
            "scaling_is_expression": scaling_is_expression,
        }
        return renderer, config
