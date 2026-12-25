"""Pestaña «Propiedades» del formato de símbolo, como en ArcGIS Pro: Símbolo, Capas y Estructura, con vista previa abajo."""

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QColor, QPixmap
from qgis.PyQt.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QTabWidget, QVBoxLayout, QWidget,
)
from qgis.core import QgsFillSymbol, QgsLineSymbol, QgsLineSymbolLayer, QgsMarkerSymbol, QgsStyle, QgsSymbolLayerUtils, QgsUnitTypes
from qgis.gui import QgsSymbolSelectorWidget, QgsSymbolWidgetContext

from ..core import class_table, halo
from ..core.cim import points_unit
from . import theme
from .class_view import ICON_TABS, DotSplitter, Switch, style_tabs
from .symbol_layers import LayersPage, StructurePage, color_button, form_row, section, spin_box
from ..compat import replace_layer
from ..i18n import tr

PREVIEW = QSize(300, 130)


def symbol_kind(symbol):
    for cls, name in ((QgsMarkerSymbol, tr("punto")), (QgsLineSymbol, tr("línea")), (QgsFillSymbol, tr("polígono"))):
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
        for icon, tip in (("/propertyicons/symbology.svg", tr("Símbolo")), ("/mActionAddLayer.svg", tr("Capas")), ("/propertyicons/settings.svg", tr("Estructura"))):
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
        self.zoom.setToolTip(tr("Ampliación de la vista previa"))
        self.zoom.currentIndexChanged.connect(self.refresh_preview)
        self.auto_apply = Switch(tr("Aplicar automáticamente"))
        self.auto_apply.setChecked(True)
        self.auto_apply.toggled.connect(self._on_auto)
        self.apply_button = QPushButton(tr("Aplicar"))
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
        _box, form = section(layout, tr("Apariencia"))
        symbol = self.symbol
        form_row(form, tr("Color"), self._color_button(symbol.color(), class_table.FILL))
        unit = QgsUnitTypes.toAbbreviatedString(symbol.outputUnit())
        outlines = [] if isinstance(symbol, QgsLineSymbol) else outline_layers(symbol)
        if outlines:
            form_row(form, tr("Color del contorno"), self._color_button(class_table.target_color(symbol, class_table.OUTLINE), class_table.OUTLINE), True)
            width = spin_box(outlines[-1][1](), unit)
            width.valueChanged.connect(lambda value: self._edit(lambda: [put(value) for layer, _, put in outline_layers(self.symbol)
                                                                         if not layer.isLocked() or len(outlines) == 1]))
            form_row(form, tr("Ancho del contorno"), width, True)
        if isinstance(symbol, QgsLineSymbol):
            width = spin_box(symbol.width(), unit)
            width.valueChanged.connect(lambda value: self._edit(lambda: self.symbol.setWidth(value)))
            form_row(form, tr("Ancho"), width)
        elif isinstance(symbol, QgsMarkerSymbol):
            size = spin_box(symbol.size(), unit, low=0.01)
            size.valueChanged.connect(lambda value: self._edit(lambda: self.symbol.setSize(value)))
            form_row(form, tr("Tamaño"), size)
            angle = spin_box(symbol.angle(), "°", -360, 360, 1)
            angle.valueChanged.connect(lambda value: self._edit(lambda: self.symbol.setAngle(value)))
            form_row(form, tr("Ángulo"), angle)
        transparency = spin_box((1 - symbol.opacity()) * 100, "%", 0, 100, 0)
        transparency.valueChanged.connect(lambda value: self._edit(lambda: self.symbol.setOpacity(1 - value / 100)))
        form_row(form, tr("Transparencia"), transparency)
        if isinstance(symbol, QgsMarkerSymbol):
            self._build_halo(layout)
        layout.addStretch(1)
        self.pages[self.SYMBOL].setWidget(page)

    def _build_halo(self, layout):
        """Halo del símbolo de punto. Sin símbolo no hay halo, y lo demás queda apagado, como en ArcGIS Pro."""
        from .panel_base import RendererPanel
        from .widgets import edit_symbol_inline

        box, form = section(layout, tr("Halo"), False)
        self.halo_box = box
        if not halo.available():
            note = QLabel(halo.NEEDS + ".")
            note.setWordWrap(True)
            form.addRow(note)
            return
        border = halo.read(self.symbol)
        fill, size, unit = border or (None, halo.DEFAULT_SIZE, points_unit())
        self.halo_symbol = RendererPanel.make_symbol_button(tr("Símbolo de halo"))
        RendererPanel.set_symbol_type(self.halo_symbol, "polygon")
        self.halo_symbol.setShowNull(True)
        self.halo_symbol.setToolTip(tr("Símbolo de halo. En su menú, «Símbolo nulo» lo quita"))
        self.halo_symbol.setSymbol(fill)
        self.halo_color = color_button(QColor("#ffffff"), lambda color: self._paint_halo(color, class_table.FILL))
        self.halo_outline = color_button(QColor("#ffffff"), lambda color: self._paint_halo(color, class_table.OUTLINE))
        self.halo_width = spin_box(0, "mm")
        self.halo_width.valueChanged.connect(self._halo_outline_width)
        self.halo_size = spin_box(size, QgsUnitTypes.toAbbreviatedString(unit))

        def write():
            symbol = self.halo_symbol.symbol()
            self._edit(lambda: halo.write(self.symbol, symbol, self.halo_size.value(), unit))
            self._show_halo()

        def pick():
            if self.halo_symbol.symbol() is None:
                self.halo_symbol.setSymbol(halo.default_fill())
            edit_symbol_inline(self.halo_symbol.symbol(), self.layer, self, self.halo_symbol.setSymbol, tr("Símbolo de halo"), self.canvas)

        self.halo_symbol.clicked.disconnect()
        self.halo_symbol.clicked.connect(lambda *_: pick())
        self.halo_symbol.changed.connect(write)
        self.halo_size.valueChanged.connect(lambda *_: write())
        form_row(form, tr("Símbolo de halo"), self.halo_symbol)
        form_row(form, tr("Color"), self.halo_color, True)
        form_row(form, tr("Color del contorno"), self.halo_outline, True)
        form_row(form, tr("Ancho del contorno"), self.halo_width, True)
        form_row(form, tr("Tamaño de halo"), self.halo_size)
        self._show_halo()

    def _show_halo(self):
        fill = self.halo_symbol.symbol()
        outlines = outline_layers(fill) if fill is not None else []
        for control, enabled in ((self.halo_color, fill), (self.halo_size, fill), (self.halo_outline, outlines), (self.halo_width, outlines)):
            control.setEnabled(bool(enabled))
        if fill is None:
            return
        values = [(self.halo_color, self.halo_color.setColor, QColor(fill.color()))]
        if outlines:
            values += [(self.halo_outline, self.halo_outline.setColor, QColor(class_table.target_color(fill, class_table.OUTLINE))),
                       (self.halo_width, self.halo_width.setValue, 0 if self._borderless(outlines[-1][0]) else outlines[-1][1]())]
        for control, put, value in values:
            blocked = control.blockSignals(True)
            put(value)
            control.blockSignals(blocked)

    @staticmethod
    def _borderless(layer):
        return hasattr(layer, "strokeStyle") and layer.strokeStyle() == Qt.PenStyle.NoPen

    def _paint_halo(self, color, target):
        self.halo_symbol.setSymbol(class_table.paint(self.halo_symbol.symbol(), color, target))

    def _halo_outline_width(self, width):
        fill = self.halo_symbol.symbol().clone()
        for layer, _read, put in outline_layers(fill):
            if hasattr(layer, "setStrokeStyle"):
                layer.setStrokeStyle(Qt.PenStyle.SolidLine if width else Qt.PenStyle.NoPen)
            put(width)
        self.halo_symbol.setSymbol(fill)

    def _edit(self, action):
        action()
        self._changed(self.SYMBOL)

    def _color_button(self, color, target):
        return color_button(QColor(color), lambda value: self._edit(lambda: self._paint(value, target)))

    def _paint(self, color, target):
        if target == class_table.OUTLINE and isinstance(self.symbol, QgsMarkerSymbol):
            for layer, _read, _write in outline_layers(self.symbol):
                if not layer.isLocked():
                    layer.setStrokeColor(color)
            return
        painted = class_table.paint(self.symbol, color, target)
        for index in range(self.symbol.symbolLayerCount()):
            replace_layer(self.symbol, index, painted.symbolLayer(index).clone())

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
