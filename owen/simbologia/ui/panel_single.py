"""Panel "Símbolo único"."""

from qgis.PyQt.QtWidgets import QLineEdit
from qgis.core import QgsSingleSymbolRenderer

from ..core import class_details, renderers
from . import theme
from .panel_base import RendererPanel
from ..i18n import tr


class SingleSymbolPanel(RendererPanel):
    renderer_id = "single_symbol"
    title = tr("Símbolo único")
    description = tr("Dibuja todas las entidades con el mismo símbolo.")
    icon_name = "/rendererSingleSymbol.svg"

    def __init__(self, canvas=None, parent=None):
        super().__init__(canvas, parent)
        form = self.form()
        self.symbol_button = self.make_symbol_button(tr("Dar formato al símbolo"))
        if canvas is not None:
            self.symbol_button.setMapCanvas(canvas)
        self.symbol_button.changed.connect(self.emit_changed)
        form.addRow(tr("Símbolo"), self.symbol_button)
        self.label, self.description_text = QLineEdit(), theme.TextBox()
        for title, widget, tip in ((tr("Etiqueta"), self.label, tr("Texto del símbolo en la leyenda")),
                                   (tr("Descripción"), self.description_text, tr("Va debajo de la etiqueta en la leyenda"))):
            widget.setToolTip(tip)
            widget.editingFinished.connect(self.emit_changed)
            form.addRow(title, widget)

        self.main_layout.addLayout(form)
        self.main_layout.addStretch(1)

    def _prepare(self, layer, symbol):
        self._set_layer(layer)
        self.set_symbol_type(self.symbol_button, self.kind)
        self.symbol_button.setLayer(layer)
        self.symbol_button.setSymbol(symbol.clone())

    def initialize(self, layer, template_symbol):
        with self.loading():
            symbol = template_symbol if renderers.is_compatible(template_symbol, layer) else renderers.default_symbol(layer)
            self._prepare(layer, symbol)
            self.label.clear()
            self.description_text.clear()

    def load(self, layer, renderer, config):
        if not isinstance(renderer, QgsSingleSymbolRenderer) or renderer.symbol() is None:
            return False
        with self.loading():
            self._prepare(layer, renderer.symbol())
            ours = config if config.get("renderer") == self.renderer_id else {}
            self.label.setText(ours.get("label", ""))
            self.description_text.setText(ours.get("description", ""))
        return True

    def build(self):
        return renderers.build_single_symbol(self.symbol_button.symbol()), {"renderer": self.renderer_id, **self._legend()}

    def _legend(self):
        texts = {"label": self.label.text().strip(), "description": self.description_text.text().strip()}
        return {key: text for key, text in texts.items() if text}

    def after_apply(self, layer):
        class_details.apply_single_label(layer, self._legend())
