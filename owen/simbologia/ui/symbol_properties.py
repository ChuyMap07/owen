"""Pestaña «Propiedades» del formato de símbolo, como en ArcGIS Pro: Símbolo, Capas y Estructura, con vista previa abajo."""

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QColor, QPixmap
from qgis.PyQt.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)
from qgis.core import QgsFillSymbol, QgsLineSymbol, QgsLineSymbolLayer, QgsMarkerSymbol, QgsStyle, QgsSymbolLayerUtils, QgsUnitTypes
from qgis.gui import QgsSymbolSelectorWidget, QgsSymbolWidgetContext

from ..core import class_table
from . import theme
from .class_view import ICON_TABS, DotSplitter, Switch, style_tabs
from .symbol_layers import LayersPage, StructurePage, color_button, form_row, section, spin_box

PREVIEW = QSize(300, 130)


def symbol_kind(symbol):
    for cls, name in ((QgsMarkerSymbol, "punto"), (QgsLineSymbol, "línea"), (QgsFillSymbol, "polígono")):
        if isinstance(symbol, cls):
            return name
    return ""


def outline_layers(symbol):
    """Capas de un símbolo de polígono que dibujan el contorno: ``[(capa, leer ancho, poner ancho)]``."""
    found = []
    for layer in symbol.symbolLayers():
        if isinstance(layer, QgsLineSymbolLayer):
            found.append((layer, layer.width, layer.setWidth))
        elif hasattr(layer, "strokeWidth") and hasattr(layer, "setStrokeWidth"):
            found.append((layer, layer.strokeWidth, layer.setStrokeWidth))
    return found


class SymbolProperties(QWidget):
    """Edita ``symbol`` en sitio y llama a ``on_change()``.

    Las tres pestañas trabajan sobre el mismo símbolo, así que al cambiar de pestaña se rehace la que quedó atrasada.
    """

    SYMBOL, LAYERS, STRUCTURE = range(3)
    last_tab = SYMBOL

    def __init__(self, symbol, layer, on_change, open_panel, canvas=None):
        super().__init__()
        self.symbol, self.layer, self.on_change, self.open_panel, self.canvas = symbol, layer, on_change, open_panel, canvas
        self._editor = None
        self.stale = {self.SYMBOL, self.LAYERS}
        self.current_layer = symbol.symbolLayerCount() - 1
        self.tabs = QTabWidget()
        style_tabs(self.tabs, ICON_TABS)
        self.tabs.setIconSize(QSize(20, 20))
        self.pages = []
        for icon, tip in (("/propertyicons/symbology.svg", "Símbolo"), ("/mActionAddLayer.svg", "Capas"), ("/propertyicons/settings.svg", "Estructura")):
            page = QScrollArea()
            page.setWidgetResizable(True)
            page.setFrameShape(QFrame.Shape.NoFrame)
            self.tabs.setTabToolTip(self.tabs.addTab(page, theme.tool_icon(icon), ""), tip)
            self.pages.append(page)

        bottom = QWidget()
        below = QVBoxLayout(bottom)
        below.setContentsMargins(0, 2, 0, 0)
        self.preview = QLabel()
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet("background: #ececec; border: 1px solid rgba(128, 128, 128, 120);")
        self.preview.setMinimumSize(120, 90)
        below.addWidget(self.preview, 1)
        zoom_row = QHBoxLayout()
        self.zoom = QComboBox()
        for percent in (50, 100, 200, 400):
            self.zoom.addItem(f"{percent}%", percent / 100)
        self.zoom.setCurrentIndex(1)
        self.zoom.setToolTip("Ampliación de la vista previa")
        self.zoom.currentIndexChanged.connect(self.refresh_preview)
        self.auto_apply = Switch("Aplicar automáticamente")
        self.auto_apply.setChecked(True)
        self.auto_apply.toggled.connect(self._on_auto)
        self.apply_button = QPushButton("Aplicar")
        self.apply_button.clicked.connect(lambda *_: self._apply())
        self.apply_button.hide()
        zoom_row.addStretch(1)
        zoom_row.addWidget(self.zoom)
        zoom_row.addStretch(1)
        below.addLayout(zoom_row)
        apply_row = QHBoxLayout()
        apply_row.addWidget(self.auto_apply)
        apply_row.addWidget(self.apply_button)
        apply_row.addStretch(1)
        below.addLayout(apply_row)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 0, 8, 6)
        splitter = DotSplitter(self.tabs, bottom)
        splitter.setSizes([420, 250])
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 0)
        layout.addWidget(splitter)
        self._build_structure()
        self.tabs.setCurrentIndex(SymbolProperties.last_tab)
        self._show(self.tabs.currentIndex())
        self.tabs.currentChanged.connect(self._show)
        self.refresh_preview()

    # -- cambios ---------------------------------------------------------------------
    def _changed(self, source):
        self.stale = {self.SYMBOL, self.LAYERS, self.STRUCTURE} - {source}
        self.refresh_preview()
        if self.auto_apply.isChecked():
            self._apply()
        else:
            self.apply_button.setEnabled(True)

    def _apply(self):
        self.apply_button.setEnabled(False)
        self.on_change()

    def _on_auto(self, automatic):
        self.apply_button.setVisible(not automatic)
        if automatic and self.apply_button.isEnabled():
            self._apply()
        self.apply_button.setEnabled(False)

    def _show(self, index):
        SymbolProperties.last_tab = index
        if index in self.stale:
            self.stale.discard(index)
            (self._build_symbol, self._build_layers, self._build_structure)[index]()

    def refresh_preview(self, *_):
        zoom = self.zoom.currentData()
        size = QSize(int(PREVIEW.width() / zoom), int(PREVIEW.height() / zoom))
        if isinstance(self.symbol, QgsMarkerSymbol):
            pixmap = QPixmap.fromImage(self.symbol.bigSymbolPreviewImage())
        else:
            pixmap = QgsSymbolLayerUtils.symbolPreviewPixmap(self.symbol, QSize(max(20, size.width() // 3), max(16, size.height() // 3)))
        if zoom != 1 or not isinstance(self.symbol, QgsMarkerSymbol):
            factor = zoom
            pixmap = pixmap.scaled(int(pixmap.width() * factor), int(pixmap.height() * factor), Qt.AspectRatioMode.KeepAspectRatio,
                                   Qt.TransformationMode.SmoothTransformation)
        self.preview.setPixmap(pixmap.copy(pixmap.rect().intersected(self._centered(pixmap))))

    @staticmethod
    def _centered(pixmap):
        rect = pixmap.rect()
        rect.setSize(QSize(min(rect.width(), PREVIEW.width()), min(rect.height(), PREVIEW.height())))
        rect.moveCenter(pixmap.rect().center())
        return rect

    # -- Símbolo -----------------------------------------------------------------------
    def _build_symbol(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 0, 0)
        _box, form = section(layout, "Apariencia")
        layout.addStretch(1)
        symbol = self.symbol
        form_row(form, "Color", self._color_button(symbol.color(), class_table.FILL))
        unit = QgsUnitTypes.toAbbreviatedString(symbol.outputUnit())
        if isinstance(symbol, QgsFillSymbol):
            outlines = outline_layers(symbol)
            if outlines:
                form_row(form, "Color de contorno", self._color_button(class_table.target_color(symbol, class_table.OUTLINE), class_table.OUTLINE))
                width = spin_box(outlines[-1][1](), unit)
                width.valueChanged.connect(lambda value: self._edit(lambda: [put(value) for layer, _, put in outline_layers(self.symbol)
                                                                             if not layer.isLocked() or len(outlines) == 1]))
                form_row(form, "Ancho de contorno", width)
        elif isinstance(symbol, QgsLineSymbol):
            width = spin_box(symbol.width(), unit)
            width.valueChanged.connect(lambda value: self._edit(lambda: self.symbol.setWidth(value)))
            form_row(form, "Ancho", width)
        else:
            size = spin_box(symbol.size(), unit, low=0.01)
            size.valueChanged.connect(lambda value: self._edit(lambda: self.symbol.setSize(value)))
            form_row(form, "Tamaño", size)
            angle = spin_box(symbol.angle(), "°", -360, 360, 1)
            angle.valueChanged.connect(lambda value: self._edit(lambda: self.symbol.setAngle(value)))
            form_row(form, "Ángulo", angle)
        transparency = spin_box((1 - symbol.opacity()) * 100, "%", 0, 100, 0)
        transparency.valueChanged.connect(lambda value: self._edit(lambda: self.symbol.setOpacity(1 - value / 100)))
        form_row(form, "Transparencia", transparency)
        self.pages[self.SYMBOL].setWidget(page)

    def _edit(self, action):
        action()
        self._changed(self.SYMBOL)

    def _color_button(self, color, target):
        return color_button(QColor(color), lambda value: self._edit(lambda: self._paint(value, target)))

    def _paint(self, color, target):
        painted = class_table.paint(self.symbol, color, target)
        for index in range(self.symbol.symbolLayerCount()):
            self.symbol.changeSymbolLayer(index, painted.symbolLayer(index).clone())

    # -- Capas y Estructura --------------------------------------------------------------
    def _build_layers(self):
        self.layers_page = LayersPage(self)
        self.pages[self.LAYERS].setWidget(self.layers_page)  # destruye la anterior

    def _build_structure(self):
        # Se rehace desde sus propios botones: la página vieja se borra cuando terminan.
        old = self.pages[self.STRUCTURE].takeWidget()
        if old is not None:
            old.hide()
            old.deleteLater()
        self._editor = None
        self.structure_page = StructurePage(self)
        self.pages[self.STRUCTURE].setWidget(self.structure_page)

    def layers_edited(self):
        self._changed(self.LAYERS)

    def structure_edited(self):
        self._build_structure()
        self._changed(self.STRUCTURE)

    def _native_edited(self):
        self.structure_page.refresh_blocks()
        self._changed(self.STRUCTURE)

    def context(self):
        context = QgsSymbolWidgetContext()
        if self.canvas is not None:
            context.setMapCanvas(self.canvas)
        return context

    @property
    def editor(self):
        """Editor nativo de QGIS (al final de Estructura); se crea la primera vez que se pide."""
        from .widgets import keep_symbol

        if self.STRUCTURE in self.stale:
            self.stale.discard(self.STRUCTURE)
            self._build_structure()
        if self._editor is None or sip.isdeleted(self._editor):
            editor = QgsSymbolSelectorWidget(self.symbol, QgsStyle.defaultStyle(), self.layer, None)
            # El editor no es dueño del símbolo y puede vivir más que su objeto de Python.
            keep_symbol(editor, self.symbol)
            editor.setDockMode(True)  # color, rampa y capas de símbolo se abren también en el panel
            editor.showPanel.connect(self.open_panel)
            if self.canvas is not None:
                editor.setContext(self.context())
            editor.widgetChanged.connect(self._native_edited)
            box = self.structure_page.native_box
            box.body.layout().setContentsMargins(0, 0, 0, 0)
            box.body.layout().addRow(editor)
            self._editor = editor
            box.header.setChecked(True)
        return self._editor
