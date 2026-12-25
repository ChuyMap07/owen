"""Clase base de los paneles de simbología primaria."""

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import QFormLayout, QLabel, QMenu, QToolButton, QVBoxLayout, QWidget

from ..compat import geometry_kind
from .class_view import DotSplitter, FitHeight, Section, flat_more_button
from ..i18n import tr


class RendererPanel(QWidget):
    """Un tipo de simbología (Símbolo único, Valores únicos…).

    Ciclo de vida:

    * :meth:`initialize` prepara valores por defecto para una capa recién cambiada a este tipo.
    * :meth:`load` reconstruye el panel a partir del renderizador que ya tiene la capa.
    * :meth:`build` devuelve ``(renderizador, configuración)`` para aplicar a la capa.

    El panel emite :attr:`changed` cuando el usuario modifica algo y hay que volver a aplicar.
    """

    changed = pyqtSignal()

    renderer_id = ""
    title = ""
    description = ""
    icon_name = ""

    #: Qué pestañas adicionales admite esta simbología.
    #: ``False`` si el panel no cambia el renderizador de la capa (p. ej. crea una capa nueva).
    applies_to_layer = True
    supports_variations = True
    supports_drawing = True
    has_layer_drawing = True  # ArcGIS Pro no muestra «Dibujo de capa de símbolos» en algunos tipos
    supports_cluster = True
    #: Controles que van en la pestaña «Opciones avanzadas de simbología».
    advanced_page = None

    def __init__(self, canvas=None, parent=None):
        super().__init__(parent)
        self.canvas = canvas
        self.layer = None
        self.kind = None
        self._loading = False
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setContentsMargins(0, 0, 0, 0)

    # -- API -------------------------------------------------------------------
    def supports(self, layer):
        return geometry_kind(layer) is not None

    def initialize(self, layer, template_symbol):
        raise NotImplementedError

    def load(self, layer, renderer, config):
        """Devuelve ``True`` si pudo cargar el renderizador existente."""
        return False

    def build(self):
        raise NotImplementedError

    def gallery_target(self):
        """``(botón de símbolo, descripción)`` que recibe los símbolos de la galería, o ``(None, "")``."""
        for attribute, description in (
            ("symbol_button", tr("el símbolo")),
            ("template_button", tr("la plantilla de símbolo")),
            ("background_button", tr("el símbolo de fondo")),
        ):
            button = getattr(self, attribute, None)
            if button is not None:
                return button, description
        return None, ""

    def after_apply(self, layer):
        """Ajustes de la capa que no son parte del renderizador (p. ej. los diagramas de Gráficos)."""

    # -- utilidades --------------------------------------------------------------
    def add_more_menu(self, commands, checks=(), place=True):
        """Botón «Más», al final del panel o (``place=False``) donde lo ponga quien llama. ``commands``: ``(texto, función)``; ``checks``: ``(texto, casilla)``."""
        self.more_button = QToolButton()
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_menu = QMenu(self.more_button)
        for text, function in commands:
            self.more_menu.addAction(text).triggered.connect(lambda *_, function=function: function())
        for text, check in checks:
            action = self.more_menu.addAction(text)
            action.setCheckable(True)
            action.setChecked(check.isChecked())
            action.toggled.connect(check.setChecked)
            check.toggled.connect(action.setChecked)
        self.more_button.setMenu(self.more_menu)
        flat_more_button(self.more_button)
        if place:
            self.main_layout.addWidget(self.more_button, 0, Qt.AlignmentFlag.AlignRight)
        return self.more_button

    def _set_layer(self, layer):
        self.layer = layer
        self.kind = geometry_kind(layer)

    def emit_changed(self):
        if not self._loading:
            self.changed.emit()

    def loading(self):
        panel = self

        class _Guard:
            def __enter__(self_inner):
                self_inner.previous = panel._loading
                panel._loading = True

            def __exit__(self_inner, *exc):
                panel._loading = self_inner.previous
                return False

        return _Guard()

    @staticmethod
    def form():
        layout = QFormLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        field_growth = getattr(getattr(QFormLayout, "FieldGrowthPolicy", None), "AllNonFixedFieldsGrow", None)
        if field_growth is not None:
            layout.setFieldGrowthPolicy(field_growth)
        # En un panel angosto la etiqueta pasa arriba del control en vez de ensanchar el panel.
        layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        return layout

    @classmethod
    def section(cls, layout, title, collapsed=True):
        """Sección plegable de «Opciones avanzadas de simbología»; devuelve su formulario."""
        box = Section(title, collapsed)
        form = cls.form()
        form.setContentsMargins(16, 0, 0, 4)
        box.body.setLayout(form)
        layout.addRow(box) if isinstance(layout, QFormLayout) else layout.addWidget(box)
        return form

    def add_split(self, rows, below):
        """Los campos arriba y las pestañas abajo, con la división movible de ArcGIS Pro."""
        top = FitHeight()
        rows.setContentsMargins(0, 0, 0, 4)
        top.setLayout(rows)
        self.splitter = DotSplitter(top, below)
        self.main_layout.addWidget(self.splitter, 1)

    @staticmethod
    def make_symbol_button(title, height=26):
        from .widgets import SymbolButton

        button = SymbolButton()
        button.setDialogTitle(title)
        button.fixed_height = height
        RendererPanel.fit_symbol_button(button)
        # QgsSymbolButton también cambia su tamaño mínimo al recibir un símbolo nuevo.
        button.changed.connect(lambda: RendererPanel.fit_symbol_button(button))
        # El botón nativo abre solo las propiedades; en ArcGIS Pro se abre Galería | Propiedades.
        button.clicked.disconnect()
        button.clicked.connect(lambda *_: RendererPanel.format_button(button))
        return button

    @staticmethod
    def format_button(button):
        from .inline import default_for
        from .widgets import edit_symbol_inline

        symbol = button.symbol() or default_for(button.symbolType())
        return edit_symbol_inline(symbol, button.layer(), button, button.setSymbol, "", button.mapCanvas())

    @staticmethod
    def make_ramp_button(**options):
        from qgis.PyQt.QtWidgets import QSizePolicy
        from qgis.gui import QgsColorRampButton

        from .gallery_ramps import add_gallery_menu

        button = QgsColorRampButton()
        add_gallery_menu(button)
        button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        return button

    @staticmethod
    def set_symbol_type(button, kind):
        """``setSymbolType`` recalcula el tamaño mínimo del botón; se vuelve a ajustar después."""
        from .widgets import symbol_type

        button.setSymbolType(symbol_type(kind))
        RendererPanel.fit_symbol_button(button)

    @staticmethod
    def fit_symbol_button(button):
        from qgis.PyQt.QtWidgets import QSizePolicy

        # Solo la muestra y su flecha, como en ArcGIS Pro, no un botón a todo lo ancho.
        height = getattr(button, "fixed_height", 26)
        button.setMinimumSize(58, height)
        button.setMaximumSize(58, height)
        button.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    @staticmethod
    def compact(combo, characters=8):
        """Permite que un combo se encoja (si no, el ancho de su texto más largo ensancha el panel)."""
        from qgis.PyQt.QtWidgets import QComboBox

        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(characters)
        return combo

    @staticmethod
    def hint(text):
        label = QLabel(text)
        label.setWordWrap(True)
        label.setProperty("tenue", "true")  # el color está en ``theme.SHEET``
        return label
