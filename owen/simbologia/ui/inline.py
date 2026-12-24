"""Editores dentro del panel, con flecha para volver, en vez de ventanas (como el panel Simbología de ArcGIS Pro)."""

from functools import partial

from qgis.PyQt import sip
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QLabel, QLineEdit, QPlainTextEdit, QScrollArea, QTabWidget, QVBoxLayout,
)
from qgis.core import QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol
from qgis.gui import QgsPanelWidget

from ..compat import dialog_accepted, exec_dialog
from ..i18n import tr

#: Con más símbolos, la galería abre en Favoritos: dibujarlos todos tarda.
MANY_SYMBOLS = 600


def panel_stack(widget):
    """``QgsPanelWidget`` acoplado que contiene a ``widget`` (o ``None`` si está en una ventana normal)."""
    panel = QgsPanelWidget.findParentPanel(widget) if widget is not None else None
    return panel if panel is not None and panel.dockMode() else None


def make_page(title, content):
    """Página de la pila con desplazamiento propio."""
    page = QgsPanelWidget()
    page.setPanelTitle(title)
    page.setDockMode(True)
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setWidget(content)
    layout.addWidget(scroll)
    return page


_OPEN = {}


def _forget(key, *_):
    _OPEN.pop(key, None)


def open_page(host, page):
    """Abre ``page`` en la pila de ``host``.

    La página pasa a ser de Qt, que la borra al cerrarla, y se guarda en ``_OPEN`` mientras exista. Sin lo primero, el recolector
    de basura de Python podía borrarla abierta, con las herramientas de dentro; sin lo segundo, dejaba Aceptar sin efecto.
    """
    _OPEN[id(page)] = page
    page.destroyed.connect(partial(_forget, id(page)))
    host.openPanel(page)
    sip.transferto(page, None)


def open_dialog(parent, dialog, on_accept):
    """Muestra ``dialog`` como una página del panel de ``parent``; ``on_accept()`` corre al aceptar.

    La flecha de volver equivale a Cancelar. Si ``parent`` no está en un panel acoplado se abre como ventana.
    """
    host = panel_stack(parent)
    if host is None:
        if dialog_accepted(exec_dialog(dialog)):
            on_accept()
        return None
    title = dialog.windowTitle()
    dialog.setWindowFlags(Qt.WindowType.Widget)
    for label in dialog.findChildren(QLabel):
        label.setWordWrap(True)  # el panel es más angosto que una ventana
    page = make_page(title, dialog)

    def accepted():
        on_accept()  # antes de cerrar: al cerrar la página se destruye el contenido
        page.acceptPanel()

    dialog.accepted.connect(accepted)
    dialog.rejected.connect(page.acceptPanel)
    open_page(host, page)
    dialog.show()
    return page


def ask(parent, title, label, on_accept, value="", choices=None, decimals=None, multiline=False):
    """Pide un dato dentro del panel: texto, un número (``decimals``) o una opción (``choices``)."""
    dialog = QDialog()
    dialog.setWindowTitle(title)
    layout = QVBoxLayout(dialog)
    text = QLabel(label)
    text.setWordWrap(True)
    layout.addWidget(text)
    if choices is not None:
        editor = QComboBox()
        editor.addItems(choices)
        editor.setCurrentText(value)
        editor.setMinimumContentsLength(10)
        editor.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        read = editor.currentText
    elif decimals is not None:
        editor = QDoubleSpinBox()
        editor.setDecimals(decimals)
        editor.setRange(-1e15, 1e15)
        editor.setMinimumWidth(80)
        editor.setValue(float(value))
        read = editor.value
    elif multiline:
        editor = QPlainTextEdit(value)
        read = editor.toPlainText
    else:
        editor = QLineEdit(value)
        read = editor.text
    editor.setObjectName("value")
    layout.addWidget(editor)
    buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    layout.addStretch(1)
    page = open_dialog(parent, dialog, lambda: on_accept(read()))
    editor.setFocus()
    return page


class _GalleryTarget:
    """Lo que la galería necesita de un botón de símbolo."""

    def __init__(self, panel):
        self.panel = panel

    def symbolType(self):  # noqa: N802
        return self.panel.symbol().type()

    def symbol(self):
        return self.panel.symbol()

    def setSymbol(self, symbol):  # noqa: N802
        self.panel.replace_symbol(symbol)


def format_title(symbol, label=""):
    from .symbol_properties import symbol_kind

    title = tr("Formato de símbolo de {symbol}").format(symbol=symbol_kind(symbol))
    return f"{title} - {label if len(label) <= 24 else label[:23] + '…'}" if label else title


class FormatSymbolPanel(QgsPanelWidget):
    """«Formato de símbolo» de ArcGIS Pro: pestañas Galería y Propiedades; cada cambio llama a ``on_change(símbolo)``."""

    GALLERY, PROPERTIES = 0, 1
    last_tab = GALLERY  # se abre donde se quedó la última vez

    def __init__(self, symbol, layer, on_change, title, canvas=None):
        super().__init__()
        self.setPanelTitle(title)
        self.setDockMode(True)
        self.layer, self.on_change, self.canvas = layer, on_change, canvas
        self.gallery = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        from .class_view import TEXT_TABS, style_tabs

        self.tabs = QTabWidget()
        style_tabs(self.tabs, TEXT_TABS)
        layout.addWidget(self.tabs)
        self.pages = [QScrollArea(), QScrollArea()]
        for page, name in zip(self.pages, (tr("Galería"), tr("Propiedades"))):
            page.setWidgetResizable(True)
            self.tabs.addTab(page, name)
        self._edit(symbol.clone())
        self.tabs.setCurrentIndex(FormatSymbolPanel.last_tab)
        self._show_tab(self.tabs.currentIndex())
        self.tabs.currentChanged.connect(self._show_tab)

    def symbol(self):
        return self.working

    def _edit(self, symbol):
        from .symbol_properties import SymbolProperties

        self.working = symbol
        self.properties = SymbolProperties(symbol, self.layer, lambda: self.on_change(symbol.clone()), self.openPanel, self.canvas)
        self.property_tabs = self.properties.tabs
        self.pages[self.PROPERTIES].setWidget(self.properties)  # destruye el anterior

    @property
    def editor(self):
        """Editor nativo de QGIS (pestaña Estructura)."""
        return self.properties.editor

    def replace_symbol(self, symbol):
        self._edit(symbol.clone())
        self.on_change(symbol.clone())

    def _show_tab(self, index):
        FormatSymbolPanel.last_tab = index
        if index == self.GALLERY and self.gallery is None:  # se llena al verla: puede tener miles de símbolos
            from .panel_gallery import FAVORITES, GalleryPanel

            self.gallery = GalleryPanel()
            self.gallery.lyrx_button.hide()  # aplica a la capa entera, no a este símbolo
            for widget in (self.gallery.apply_button, self.gallery.hint, self.gallery.notice):
                widget.hide()  # aquí basta un clic
            many = len(self.gallery.style.symbolNames()) > MANY_SYMBOLS
            if many and self.gallery.library() is None and self.gallery.style.symbolsOfFavorite(_symbol_entity()):
                self.gallery.group.blockSignals(True)
                self.gallery.group.setCurrentIndex(self.gallery.group.findData(FAVORITES))
                self.gallery.group.blockSignals(False)
            self.gallery.set_target(_GalleryTarget(self), tr("este símbolo"))
            self.gallery.list.itemClicked.connect(lambda *_: self.gallery.apply_selected())
            self.pages[self.GALLERY].setWidget(self.gallery)


def _symbol_entity():
    from .panel_gallery import symbol_entity

    return symbol_entity()


def default_for(symbol_type):
    """Símbolo inicial de un botón que aún no tiene ninguno."""
    for kind in (QgsMarkerSymbol, QgsLineSymbol, QgsFillSymbol):
        symbol = kind.createSimple({})
        if symbol.type() == symbol_type:
            return symbol
    raise ValueError(tr("Este botón no tiene un símbolo que editar."))
