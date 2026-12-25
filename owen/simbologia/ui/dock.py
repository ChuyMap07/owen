"""Panel acoplable "Simbología avanzada"."""

from qgis.PyQt.QtCore import QSize, Qt, QTimer
from qgis.PyQt.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QMenu,
    QSpinBox,
    QToolButton,
    QComboBox,
    QGroupBox,
    QLabel,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTabBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)
from qgis.core import Qgis, QgsApplication, QgsGraduatedSymbolRenderer, QgsProject, QgsRenderContext, QgsVectorLayer
from qgis.gui import QgsDockWidget, QgsFieldExpressionWidget, QgsMessageBar, QgsPanelWidget, QgsPanelWidgetStack

from .. import simbologia_3d
from ..compat import QAction, geometry_kind, is_raster
from ..core import advanced, aggregation, drawing, masking, renderers, scale_sizes, transfer, variation
from ..core.state import load_config, save_config
from .panel_advanced import BivariatePanel, DotDensityPanel, ProportionalPanel, UnclassedColorsPanel
from .panel_dictionary import DictionaryPanel
from .panel_gallery import GalleryPanel
from .widgets import symbol_layer_names
from .panel_phase3 import ChartsPanel, HeatmapPanel
from .panel_raster import (
    RasterClassifyPanel,
    RasterColormapPanel,
    RasterDiscretePanel,
    RasterVectorFieldPanel,
    RasterHillshadePanel,
    RasterRgbPanel,
    RasterStretchPanel,
    RasterUniquePanel,
)
from . import theme
from .class_view import ICON_TABS, Section, style_tabs
from .inline import make_page, open_dialog, open_page
from .panel_tabs import AggregationPanel, DrawingPanel
from .panel_graduated import GraduatedColorsPanel, GraduatedSymbolsPanel
from .panel_effects import EffectsPanel
from .panel_labels import LabelsPanel
from .panel_recipes import RecipesPanel
from .panel_terrain import TerrainPanel
from ..core import composite, layer_effects
from ..core import raster as rr
from .panel_scale_mask import MaskingPanel, ScaleSizePanel
from .panel_single import SingleSymbolPanel
from .panel_unique import UniqueValuesPanel
from .panel_vary import VaryPanel
from ..i18n import tr

APPLY_DELAY_MS = 250

#: Tipo de renderizador nativo de QGIS → panel que lo edita cuando la capa no tiene configuración.
NATIVE_TO_PANEL = {
    "singleSymbol": SingleSymbolPanel.renderer_id,
    "categorizedSymbol": UniqueValuesPanel.renderer_id,
    "graduatedSymbol": GraduatedColorsPanel.renderer_id,
    "heatmapRenderer": HeatmapPanel.renderer_id,
    # Rásteres
    "singlebandpseudocolor": RasterStretchPanel.renderer_id,
    "singlebandgray": RasterStretchPanel.renderer_id,
    "paletted": RasterUniquePanel.renderer_id,
    "multibandcolor": RasterRgbPanel.renderer_id,
    "hillshade": RasterHillshadePanel.renderer_id,
}

#: Panel → tipo de renderizador nativo que produce (o una tupla, si depende de sus opciones).
PANEL_NATIVE = {
    SingleSymbolPanel.renderer_id: "singleSymbol",
    ProportionalPanel.renderer_id: ("singleSymbol", "categorizedSymbol"),  # por categorías con valores fuera de rango
    UniqueValuesPanel.renderer_id: "categorizedSymbol",
    BivariatePanel.renderer_id: "categorizedSymbol",
    GraduatedColorsPanel.renderer_id: "graduatedSymbol",
    GraduatedSymbolsPanel.renderer_id: "graduatedSymbol",
    UnclassedColorsPanel.renderer_id: "graduatedSymbol",
    DotDensityPanel.renderer_id: "RuleRenderer",
    HeatmapPanel.renderer_id: "heatmapRenderer",
    ChartsPanel.renderer_id: "singleSymbol",
    DictionaryPanel.renderer_id: "categorizedSymbol",
    RasterStretchPanel.renderer_id: "singlebandpseudocolor",
    RasterClassifyPanel.renderer_id: "singlebandpseudocolor",
    RasterDiscretePanel.renderer_id: "singlebandpseudocolor",
    RasterUniquePanel.renderer_id: "paletted",
    RasterColormapPanel.renderer_id: "paletted",
    RasterRgbPanel.renderer_id: "multibandcolor",
    RasterHillshadePanel.renderer_id: "hillshade",
}


TITLE = tr("Simbología")


class _IconTabBar(QTabBar):
    """Pestañas de solo icono angostas, para que quepan todas sin flechas de desplazamiento."""

    WIDTH = 42
    ICON = 26

    def tabSizeHint(self, index):  # noqa: N802
        return QSize(self.WIDTH, self.ICON + 14)

    def minimumTabSizeHint(self, index):  # noqa: N802
        return self.tabSizeHint(index)


class _Content(QWidget):
    """Contenido del panel. Sin esto Qt reserva el alto de la página más alta, aunque esté oculta, y el panel se desplaza."""

    def heightForWidth(self, _width):  # noqa: N802
        return self.minimumSizeHint().height()


def _message_level(name):
    enum = getattr(Qgis, "MessageLevel", None)
    return getattr(enum, name) if enum is not None else getattr(Qgis, name)


class SymbologyDock(QgsDockWidget):
    VARY_TAB, LEVELS_TAB = 1, 2

    def __init__(self, iface=None, parent=None):
        super().__init__(TITLE, parent)
        self.setObjectName("SimbologiaAvanzadaDock")
        self.iface = iface
        canvas = iface.mapCanvas() if iface is not None else None
        self.layer = None
        self._loading = False
        self._is_applying = False
        self._closing = False
        self.history = transfer.StyleHistory()

        container = _Content()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(6, 6, 6, 6)

        # Fuera de la pila de paneles: los avisos se ven también mientras se edita un símbolo.
        self.message_bar = QgsMessageBar()

        self.more_button = QToolButton()
        self.more_button.setText("☰")
        self.more_button.setStyleSheet("QToolButton { border: none; font-size: 17px; } QToolButton::menu-indicator { image: none; }")
        self.more_button.setToolTip(tr("Menú: importar simbología, etiquetas, efectos y demás herramientas"))
        self.more_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more_menu = QMenu(self.more_button)
        self.import_action = self.more_menu.addAction(tr("Importar simbología de otra capa…"))
        self.import_action.triggered.connect(self.open_transfer_dialog)
        self.multi_action = self.more_menu.addAction(tr("Aplicar esta simbología a otras capas…"))
        self.multi_action.triggered.connect(lambda *_: self.open_multi_transfer_dialog())
        self.scheme_action = self.more_menu.addAction(tr("Editor de esquemas de color…"))
        self.scheme_action.triggered.connect(lambda *_: self.open_color_scheme_editor())
        self.lyrx_action = self.more_menu.addAction(tr("Aplicar capa de ArcGIS Pro (.lyrx)…"))
        self.lyrx_action.triggered.connect(lambda *_: self.open_lyrx_dialog())
        self.export_lyrx_action = self.more_menu.addAction(tr("Exportar simbología a ArcGIS Pro (.lyrx)…"))
        self.export_lyrx_action.triggered.connect(lambda *_: self.open_export_lyrx_dialog())
        self.more_menu.addSeparator()
        # Lo que el panel Simbología de ArcGIS Pro no tiene en sus cinco pestañas se abre como página, con flecha para volver.
        self.tool_menu_end = self.more_menu.addSeparator()
        self.undo_action = self.more_menu.addAction(tr("Deshacer el último cambio"))
        self.undo_action.triggered.connect(self.undo)
        self.reset_action = self.more_menu.addAction(tr("Restablecer al estilo original"))
        self.reset_action.triggered.connect(self.reset_style)
        self.more_menu.aboutToShow.connect(self._update_more_menu)
        self.more_button.setMenu(self.more_menu)
        self.tabs = QTabWidget()
        self.tabs.setTabBar(_IconTabBar())
        self.tabs.setIconSize(QSize(_IconTabBar.ICON, _IconTabBar.ICON))
        style_tabs(self.tabs, ICON_TABS)
        self.tabs.setCornerWidget(self.more_button)
        layout.addWidget(self.tabs, 1)

        # -- Pestaña "Simbología primaria"
        primary_page = QWidget()
        primary_layout = QVBoxLayout(primary_page)
        primary_layout.setContentsMargins(4, 6, 4, 4)
        self.renderer_combo = QComboBox()
        self.renderer_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.renderer_combo.setMinimumContentsLength(10)
        primary_layout.addWidget(self.renderer_combo)

        self.stack = QStackedWidget()
        self.panels = [
            SingleSymbolPanel(canvas),
            UniqueValuesPanel(canvas),
            GraduatedColorsPanel(canvas),
            GraduatedSymbolsPanel(canvas),
            BivariatePanel(canvas),
            UnclassedColorsPanel(canvas),
            ProportionalPanel(canvas),
            DotDensityPanel(canvas),
            ChartsPanel(canvas),
            HeatmapPanel(canvas),
            DictionaryPanel(canvas),
            RasterStretchPanel(canvas),
            RasterClassifyPanel(canvas),
            RasterDiscretePanel(canvas),
            RasterUniquePanel(canvas),
            RasterColormapPanel(canvas),
            RasterRgbPanel(canvas),
            RasterHillshadePanel(canvas),
            RasterVectorFieldPanel(canvas),
        ]
        for panel in self.panels:
            self.renderer_combo.addItem(panel.title, panel.renderer_id)
            self.stack.addWidget(panel)
            panel.changed.connect(self.schedule_apply)
        self.panel_for(RasterVectorFieldPanel.renderer_id).createRequested.connect(self.create_vector_field)
        primary_layout.addWidget(self.stack, 1)

        # Transparencia del ráster (como en ArcGIS Pro); solo se ve con rásteres.
        # ArcGIS Pro las tiene en la cinta, no en este panel: por eso va plegada al final.
        self.raster_opacity_row = Section(tr("Transparencia y tono"))
        opacity_layout = QFormLayout(self.raster_opacity_row.body)
        opacity_layout.setContentsMargins(16, 0, 0, 0)
        self.raster_transparency = QSpinBox()
        self.raster_transparency.setRange(0, 100)
        self.raster_transparency.setSuffix(" %")
        self.raster_transparency.valueChanged.connect(self.schedule_apply)
        opacity_layout.addRow(tr("Transparencia del ráster"), self.raster_transparency)
        self.raster_hue = QSpinBox()
        self.raster_hue.setRange(-360, 360)
        self.raster_hue.setSuffix(" °")
        self.raster_hue.setToolTip(tr("Gira el tono de los colores (efecto Rotar tono de ArcGIS Pro). "
                                   "Solo en rásteres con colores: rampa, clases, valores únicos o mapa de colores."))
        self.raster_hue.valueChanged.connect(self.schedule_apply)
        opacity_layout.addRow(tr("Rotar tono"), self.raster_hue)
        primary_layout.addWidget(self.raster_opacity_row)
        self.raster_opacity_row.setVisible(False)
        self._add_tab(primary_page, "simbologia", tr("Simbología principal"))

        # -- Pestaña "Variar por atributo"
        self.vary_panel = VaryPanel(canvas)
        self.vary_panel.changed.connect(self.schedule_apply)
        vary_page = QWidget()
        vary_layout = QVBoxLayout(vary_page)
        vary_layout.setContentsMargins(4, 6, 4, 4)
        vary_layout.addWidget(self.vary_panel)
        self.scale_panel = ScaleSizePanel(canvas)
        self.scale_panel.changed.connect(self.schedule_apply)
        vary_layout.addWidget(self.scale_panel)
        self._add_tab(vary_page, "variar", tr("Variar la simbología por atributo"), stretch=True,
                      info=tr("Ajusta los símbolos según los valores de un campo, además de la simbología principal."))

        # -- Pestañas "Filtros de visualización", "Dibujo de capa de símbolos" y "Opciones avanzadas"
        self.drawing_panel = DrawingPanel(canvas)
        self.drawing_panel.setParent(self)  # sus páginas van en otras pestañas; así se borra con el panel
        self.drawing_panel.hide()
        self.drawing_panel.changed.connect(self.schedule_apply)
        self.masking_panel = MaskingPanel()
        self.masking_panel.changed.connect(self.schedule_apply)
        self._add_tab(self._page(self.drawing_panel.levels_page), "capas", tr("Dibujo de capa de símbolos"),
                      info=self.drawing_panel.levels_page.property("info"))
        self._add_tab(self._page(self.drawing_panel.filters_page), "filtro", tr("Filtros de visualización"),
                      info=self.drawing_panel.filters_page.property("info"))
        # Cada tipo de simbología aporta sus opciones (formato de etiquetas, exclusión, muestra…).
        self.advanced_stack = QStackedWidget()
        for panel in self.panels:
            self.advanced_stack.addWidget(panel.advanced_page or QWidget())
        self.advanced_stack.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.stack.currentChanged.connect(self._show_advanced_options)
        self._add_tab(self._page(self.advanced_stack, self.masking_panel, self.drawing_panel.order_page), "avanzado",
                      tr("Opciones avanzadas de simbología"), stretch=True)

        # -- Herramientas del menú ≡
        self.tools, self.tool_actions, self.open_tool_key = {}, {}, None
        self.aggregation_panel = AggregationPanel(canvas)
        self.aggregation_panel.changed.connect(self.schedule_apply)
        self.aggregation_panel.binsRequested.connect(self.create_bins)
        self._add_tool("aggregation", self._page(self.aggregation_panel), "/mIconPointLayer.svg", tr("Agrupamiento y bins"))

        self.labels_panel = LabelsPanel(canvas)
        self.labels_panel.changed.connect(self.apply_labels)
        self.labels_panel.keyTableRequested.connect(self.create_key_table)
        self._add_tool("labels", self._page(self.labels_panel), "/mActionLabeling.svg", tr("Etiquetas"))

        self.effects_panel = EffectsPanel()
        self.effects_panel.applyRequested.connect(self.apply_effects)
        self.effects_panel.clearRequested.connect(self.clear_effects)
        self.layer_effects_panel = EffectsPanel(layer_effects.CATALOG, tr("Efectos de capa: sombra, desenfoque, brillo…"))
        self.layer_effects_panel.applyRequested.connect(lambda _effects: self.apply())
        self.layer_effects_panel.clearRequested.connect(self.clear_layer_effects)
        effects_page = QWidget()
        effects_layout = QVBoxLayout(effects_page)
        effects_layout.setContentsMargins(4, 6, 4, 4)
        self.geometry_group = QGroupBox(tr("Efectos geométricos"))
        QVBoxLayout(self.geometry_group).addWidget(self.effects_panel)
        layer_group = QGroupBox(tr("Efectos de capa"))
        QVBoxLayout(layer_group).addWidget(self.layer_effects_panel)
        effects_layout.addWidget(self.geometry_group)
        effects_layout.addWidget(layer_group)
        effects_layout.addStretch(1)
        self._add_tool("effects", effects_page, "/mActionEditNodesItem.svg", tr("Efectos geométricos y de capa"))

        # Terreno (mezcla de capas y recetas de terreno; vale para rásteres y vectores)
        self.terrain_panel = TerrainPanel()
        self.terrain_panel.canvas = canvas
        self.terrain_panel.failed.connect(self._report_text)
        self.terrain_panel.done.connect(lambda text: self.message_bar.pushMessage(
            tr("Terreno y mezcla"), text, level=_message_level("Info"), duration=6))
        self._add_tool("terrain", self._page(self.terrain_panel), "/mActionAddRasterLayer.svg", tr("Terreno y modos de mezcla"))

        self.gallery_panel = GalleryPanel()
        self.gallery_panel.lyrxRequested.connect(self.apply_lyrx)
        if canvas is not None:
            self.gallery_panel.map_center = lambda: (canvas.center(), canvas.mapSettings().destinationCrs())
        self.recipes_panel = RecipesPanel()
        self.recipes_panel.failed.connect(self._report_text)
        self.recipes_panel.done.connect(lambda text: self.message_bar.pushMessage(
            tr("Recetas"), text, level=_message_level("Info"), duration=6))
        self._add_tool("gallery", self._page(self.recipes_panel, self.gallery_panel), "/mActionStyleManager.svg", tr("Galería de símbolos y recetas"))

        # Simbología 3D (paquete aparte; hay instalaciones de QGIS sin el módulo 3D)
        self.panel_3d = None
        if simbologia_3d.available():
            from ..simbologia_3d.panel import Symbology3DPanel

            self.panel_3d = Symbology3DPanel(iface)
            self.panel_3d.aboutToChange.connect(self._remember)
            self.panel_3d.failed.connect(self._report_text)
            self.panel_3d.done.connect(lambda text: self.message_bar.pushMessage(
                tr("Simbología 3D"), text, level=_message_level("Info"), duration=8))
            self.gallery_panel.apply_3d = self.panel_3d.use_gallery
            self._add_tool("3d", self._page(self.panel_3d), "/mActionNew3DMap.svg", tr("Simbología 3D"))

        self.empty_label = QLabel(tr("Selecciona una capa vectorial con geometría en el panel de capas."))
        self.empty_label.setWordWrap(True)
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.empty_label)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)  # mejor un desplazamiento que cortar controles
        scroll.setWidget(container)

        # Panel acoplado con pila, como el de estilo de capas de QGIS: los botones de símbolo, color, rampa y
        # texto abren su editor aquí mismo (con flecha para volver) en vez de una ventana aparte.
        self.main_panel = QgsPanelWidget()
        self.main_panel.setPanelTitle(tr("Simbología avanzada"))
        self.main_panel.setDockMode(True)
        main_layout = QVBoxLayout(self.main_panel)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(scroll)
        self.panel_stack = QgsPanelWidgetStack()
        self.panel_stack.setMainPanel(self.main_panel)
        outer = QWidget()
        outer_layout = QVBoxLayout(outer)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)
        outer_layout.addWidget(self.message_bar)
        outer_layout.addWidget(self.panel_stack, 1)
        self.setWidget(outer)
        self.setTitleBarWidget(theme.TitleBar(self))
        theme.apply(self)
        for button in self.findChildren(QgsFieldExpressionWidget):
            theme.expression_icon(button)
        if hasattr(QgsApplication.instance(), "themeChanged"):
            QgsApplication.instance().themeChanged.connect(self._on_theme_changed)
        self.setMinimumWidth(320)

        self.apply_timer = QTimer(self)
        self.apply_timer.setSingleShot(True)
        self.apply_timer.setInterval(APPLY_DELAY_MS)
        self.apply_timer.timeout.connect(self.apply)

        self.renderer_combo.currentIndexChanged.connect(self._on_renderer_chosen)
        for pages in (self.stack, self.tabs, self.advanced_stack):
            pages.currentChanged.connect(lambda _index, pages=pages: _fit_to_current(pages))
            _fit_to_current(pages)
        QgsProject.instance().layersWillBeRemoved.connect(self._on_layers_leaving)
        self.set_layer(None)

    def _on_theme_changed(self):
        theme.apply(self)

    def _on_layers_leaving(self, layer_ids):
        """Suelta la capa activa antes de que se borre (quitarla del proyecto o cerrar el proyecto)."""
        if self.layer is not None and self.layer.id() in layer_ids:
            self.apply_timer.stop()
            self.set_layer(None)

    def _add_tab(self, page, icon, title, stretch=False, info=""):
        """Pestaña de solo icono, como en ArcGIS Pro: el nombre va en la ayuda emergente y arriba de la página."""
        page.layout().insertWidget(0, theme.heading(title, info))
        if stretch:
            page.layout().addStretch(1)
        index = self.tabs.addTab(page, theme.icon(icon), "")
        self.tabs.setTabToolTip(index, title)

    def _add_tool(self, key, content, icon, title):
        """Página que se abre desde el menú ≡; se conserva al cerrarla."""
        content.layout().addStretch(1)
        content.setParent(self)
        content.hide()
        self.tools[key] = content
        action = QAction(QgsApplication.getThemeIcon(icon), title, self.more_menu)
        action.triggered.connect(lambda *_: self.open_tool(key))
        self.more_menu.insertAction(self.tool_menu_end, action)
        self.tool_actions[key] = action

    def _show_tool(self, key):
        # Página nueva cada vez: la pila de QGIS conecta sus señales en cada apertura y, si se repite la página, al cerrarla
        # se cierran dos y QGIS termina.
        content = self.tools[key]
        page = make_page(self.tool_actions[key].text(), content)

        page.panelAccepted.connect(self._tool_closed)
        self._shown_tool = key
        open_page(self.main_panel, page)
        content.show()

    def _tool_closed(self, *_):
        """Rescata la herramienta antes de que Qt borre su página."""
        key, self._shown_tool = self._shown_tool, None
        if key is None:
            return
        content = self.tools[key]
        content.parentWidget().parentWidget().takeWidget()  # contenido → visor → área de desplazamiento
        content.setParent(self)
        content.hide()
        if self.open_tool_key == key and not self._closing:
            self.open_tool_key = None

    def open_tool(self, key):
        """Abre una herramienta del menú dentro del panel (sobre el panel principal)."""
        self.open_tool_key = None
        self.close_editors()
        self.open_tool_key = key
        self._show_tool(key)

    def _show_advanced_options(self, index):
        self.advanced_stack.setCurrentIndex(index)
        self.advanced_stack.setVisible(self.panels[index].advanced_page is not None)

    @staticmethod
    def _page(*widgets):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(4, 6, 4, 4)
        for widget in widgets:
            layout.addWidget(widget)
        return page

    # -- capa activa -----------------------------------------------------------------
    def current_panel(self):
        return self.stack.currentWidget()

    def panel_for(self, renderer_id):
        for panel in self.panels:
            if panel.renderer_id == renderer_id:
                return panel
        return None

    def close_editors(self):
        """Cierra los editores abiertos dentro del panel (símbolo, color…); si había una herramienta abierta, vuelve a ella."""
        self._closing = True
        try:
            self.panel_stack.acceptAllPanels()
        finally:
            self._closing = False
        key = self.open_tool_key
        if key is not None:
            if self.layer is not None and self.tool_actions[key].isVisible():
                self._show_tool(key)
            else:
                self.open_tool_key = None

    def set_layer(self, layer):
        self.close_editors()  # lo que edita es de la capa anterior
        if self.apply_timer.isActive():
            # Aplicar lo pendiente a la capa anterior antes de cambiar.
            self.apply_timer.stop()
            self.apply()
        if self.layer is not None:
            try:
                self.layer.rendererChanged.disconnect(self._on_external_change)
            except (TypeError, RuntimeError):
                pass

        usable = (isinstance(layer, QgsVectorLayer) and layer.isSpatial()) or is_raster(layer)
        self.layer = layer if usable else None
        self._update_effects_tab()
        if self.panel_3d is not None:
            self.panel_3d.set_layer(self.layer)
        self.tabs.setVisible(usable)
        self.empty_label.setVisible(not usable)
        if not usable:
            self.setWindowTitle(TITLE)
            self.more_button.setEnabled(False)
            self.close_editors()
            return
        raster = is_raster(layer)
        for index in range(1, self.tabs.count()):
            # Las demás pestañas solo aplican a capas vectoriales.
            self.tabs.setTabVisible(index, not raster)
        for key, action in self.tool_actions.items():
            action.setVisible(not raster or key == "terrain")
        self.close_editors()
        if raster:
            self.tabs.setCurrentIndex(0)

        self.setWindowTitle(f"{TITLE} - {layer.name()}")
        self.terrain_panel.set_layer(layer)
        self.recipes_panel.set_layer(layer)
        try:
            self.history.remember_baseline(layer)
        except Exception as error:
            self._report(error)
        self.raster_opacity_row.setVisible(is_raster(layer))
        self.more_button.setEnabled(True)
        self._update_available_panels()
        self.layer.rendererChanged.connect(self._on_external_change)
        self._load_from_layer()

    def _update_available_panels(self):
        model = self.renderer_combo.model()
        view = self.renderer_combo.view()
        raster = is_raster(self.layer)
        for index, panel in enumerate(self.panels):
            item = model.item(index)
            if item is not None:
                item.setEnabled(panel.supports(self.layer))
            # Los tipos de ráster solo se listan para rásteres, y viceversa.
            view.setRowHidden(index, getattr(panel, "is_raster_panel", False) != raster)

    def _resolve_panel(self, renderer, config):
        native = renderer.type() if renderer is not None else ""
        saved = config.get("renderer")
        expected = PANEL_NATIVE.get(saved, ())
        if native in ((expected,) if isinstance(expected, str) else expected):
            return self.panel_for(saved)
        panel_id = NATIVE_TO_PANEL.get(native)
        if native == "graduatedSymbol" and _is_size_graduated(renderer):
            panel_id = GraduatedSymbolsPanel.renderer_id
        return self.panel_for(panel_id)

    def _load_from_layer(self):
        self.close_editors()  # el símbolo que editaba ya no es el de la capa
        if is_raster(self.layer):
            self._load_raster()
            return
        layer = self.layer
        renderer, clustered = aggregation.unwrap(layer.renderer()) if layer.renderer() is not None else (None, False)
        config = load_config(layer)
        panel = self._resolve_panel(renderer, config)
        kind = geometry_kind(layer)
        self.drawing_panel.set_layer(layer)
        self.masking_panel.set_layer(layer)
        self.scale_panel.load({})
        self.masking_panel.load({})
        self._update_symbol_layers(renderer, kind)
        self.effects_panel.set_effects(config.get("line_effects") or [])
        self.labels_panel.set_layer(layer, kind)
        self.layer_effects_panel.set_effects(config.get("layer_effects") or [])

        self._loading = True
        try:
            if panel is None:
                # Renderizador que el plugin aún no edita (reglas, mapa de calor…): no se toca la capa.
                native = renderer.type() if renderer is not None else "?"
                self.message_bar.pushMessage(
                    tr("Aviso"),
                    tr("La capa usa un renderizador '{native}' que este panel todavía no edita. Elige un tipo de simbología "
                       "para reemplazarlo.").format(native=native),
                    level=_message_level("Info"),
                    duration=8,
                )
                self._show_panel(self.panels[0])
                self.stack.setEnabled(False)
                self.vary_panel.set_layer(layer, kind, None)
                self.vary_panel.load({})
                self.drawing_panel.load({})
                self.aggregation_panel.set_layer(layer, False)
                self.aggregation_panel.load({})
                return

            self.stack.setEnabled(True)
            self._show_panel(panel)
            # Quitar las variaciones aplicadas antes, para que el panel vea los símbolos "limpios".
            ours = config.get("renderer") == panel.renderer_id
            previous = config.get("variations") if ours else {}
            drawing_config = config.get("drawing") if ours else {}
            aggregation_config = config.get("aggregation") if ours and clustered else {}
            working = renderer.clone()
            try:
                # En orden inverso al de aplicar: máscaras, tamaño por escala, variaciones y filtros.
                masking.strip_renderer(working)
                scale_sizes.strip_renderer(working)
                if variation.active_kinds(previous):
                    working = variation.strip_renderer(working, variation.active_kinds(previous))
                if drawing.is_active(drawing_config):
                    working = drawing.strip_drawing(working)
            except ValueError:
                pass  # renderizador sin símbolos (p. ej. mapa de calor): no hay nada que limpiar
            try:
                loaded = panel.load(layer, working, config)
            except Exception as error:  # se informa: nunca se oculta un error
                self._report(error)
                loaded = False
            if not loaded:
                panel.initialize(layer, renderers.first_symbol(working))
            self.vary_panel.set_layer(layer, kind, panel.renderer_id)
            self.vary_panel.load(previous or {})
            self.drawing_panel.set_classes(drawing.level_classes(working))
            self.drawing_panel.load(drawing_config or {})
            self.scale_panel.load(config.get("scale_sizes") if ours else {})
            symbols = working.symbols(QgsRenderContext())
            self.masking_panel.set_layer(layer, max([s.symbolLayerCount() for s in symbols if s is not None], default=1))
            self.masking_panel.load(config.get("masking") if ours else {})
            self.aggregation_panel.set_layer(layer, panel.supports_cluster)
            self.aggregation_panel.load(aggregation_config or {})
            self._update_tab_support(panel)
            # Después de cargar: el panel ya conoce el tipo de símbolo de esta capa.
            self.gallery_panel.set_target(*panel.gallery_target())
        finally:
            self._loading = False

    def _load_raster(self):
        layer = self.layer
        renderer = layer.renderer()
        config = load_config(layer)
        panel = self._resolve_panel(renderer, config) or self.panel_for(RasterStretchPanel.renderer_id)
        self._loading = True
        try:
            self.stack.setEnabled(True)
            self.raster_transparency.setValue(int(round((1.0 - renderer.opacity()) * 100)) if renderer is not None else 0)
            hue = float(layer.customProperty(composite.RASTER_HUE_PROPERTY, 0.0) or 0.0)
            self.raster_hue.setValue(int(round(hue)))
            if hue and renderer is not None:
                # El panel lee los colores sin rotar; el giro se vuelve a aplicar al guardar.
                try:
                    renderer = rr.rotate_hue(renderer, -hue)
                except ValueError:
                    pass  # renderizador sin colores propios: no tiene giro que deshacer
            self._show_panel(panel)
            try:
                loaded = panel.load(layer, renderer, config)
            except Exception as error:  # se informa: nunca se oculta un error
                self._report(error)
                loaded = False
            if not loaded:
                try:
                    panel.initialize(layer, None)
                except Exception as error:
                    self._report(error)
        finally:
            self._loading = False

    def _update_tab_support(self, panel):
        if is_raster(self.layer):
            return
        # Como en ArcGIS Pro, cada tipo de simbología muestra solo las pestañas que usa.
        self.tabs.setTabVisible(self.VARY_TAB, panel.supports_variations)
        self.tabs.setTabVisible(self.LEVELS_TAB, panel.has_layer_drawing)
        self.vary_panel.set_primary(panel.renderer_id)
        self.drawing_panel.set_supported(panel.supports_drawing, tr("{title} no admite filtros ni niveles de símbolo.").format(title=panel.title))
        self.aggregation_panel.set_cluster_supported(
            panel.supports_cluster and geometry_kind(self.layer) == "point", geometry_kind(self.layer) == "point"
        )

    def _show_panel(self, panel):
        self.renderer_combo.blockSignals(True)
        self.renderer_combo.setCurrentIndex(self.renderer_combo.findData(panel.renderer_id))
        self.renderer_combo.blockSignals(False)
        self.stack.setCurrentWidget(panel)
        self.renderer_combo.setToolTip(panel.description)

    def _on_renderer_chosen(self, index):
        if self._loading or self.layer is None:
            return
        panel = self.panel_for(self.renderer_combo.itemData(index))
        if panel is None:
            self._report(ValueError(tr("Tipo de simbología desconocido: {itemData!r}").format(itemData=self.renderer_combo.itemData(index))))
            return
        self.stack.setEnabled(True)
        self.stack.setCurrentWidget(panel)
        self.renderer_combo.setToolTip(panel.description)
        self._update_tab_support(panel)
        try:
            template = None if is_raster(self.layer) else renderers.first_symbol(self.layer.renderer())
            if template is not None:
                masking.clear_symbol(template)
                scale_sizes.clear_symbol(template)
                variation.clear_symbol(template)
                drawing.clear_symbol(template)
                if geometry_kind(self.layer) == "polygon":
                    # Los símbolos graduados/proporcionales llevan un marcador en el centroide:
                    # no debe pasar a la plantilla de otro tipo de simbología.
                    template = renderers.background_from(template)
            panel.initialize(self.layer, template)
        except Exception as error:
            self._report(error)
            return
        self.gallery_panel.set_target(*panel.gallery_target())
        if panel.applies_to_layer:
            self.schedule_apply()

    def _on_external_change(self):
        """La simbología cambió desde fuera (p. ej. el panel nativo de QGIS): recargar."""
        if self._is_applying:
            return
        self._load_from_layer()

    # -- aplicar --------------------------------------------------------------------
    def schedule_apply(self):
        if not self._loading:
            self.apply_timer.start()

    def apply(self):
        if self.layer is None or self._loading:
            return
        panel = self.current_panel()
        if is_raster(self.layer):
            self._apply_raster(panel)
            return
        kind = geometry_kind(self.layer)
        try:
            self._remember()
            renderer, config = panel.build()
            variations = self.vary_panel.config() if panel.supports_variations and self.vary_panel.is_supported(panel.renderer_id) else {}
            self.vary_panel.validate(variations)
            variation.apply_to_renderer(renderer, kind, variations)
            scale_config = self.scale_panel.config()
            scale_sizes.apply_to_renderer(renderer, scale_config)
            drawing_config = self.drawing_panel.config() if panel.supports_drawing else {}
            drawing.validate(drawing_config)
            drawing.apply_drawing(renderer, drawing_config)
            aggregation_config = self.aggregation_panel.config() if panel.supports_cluster and kind == "point" else {}
            masking_config = self.masking_panel.config()
            if kind == "point":
                masking.apply_to_renderer(renderer, self.layer, masking_config)
            if aggregation_config.get("mode") == "cluster":
                renderer = aggregation.wrap_cluster(renderer, aggregation_config)
        except Exception as error:
            self._report(error)
            return
        line_effects_config = []
        if kind in ("line", "polygon"):
            from ..core import cim

            line_effects_config = self.effects_panel.effects()
            try:
                skipped = set()
                self._update_symbol_layers(renderer, kind)
                for symbol in renderer.symbols(QgsRenderContext()):
                    skipped.update(cim.apply_line_effects(symbol, line_effects_config))
            except Exception as error:
                self._report(error)
                return
            if skipped:
                self.message_bar.pushMessage(
                    tr("Efectos"), tr("Omitidos: ") + ", ".join(sorted(skipped)), level=_message_level("Info"), duration=8
                )
        if kind != "point":
            try:  # después de los efectos geométricos: se recorta la geometría y luego se aplica el efecto
                masking.apply_to_renderer(renderer, self.layer, masking_config)
            except Exception as error:
                self._report(error)
                return
        layer_effects_config = self.layer_effects_panel.effects()
        try:
            layer_notes = layer_effects.apply_layer_effects(renderer, layer_effects_config)
        except Exception as error:
            self._report(error)
            return
        try:
            invert, hue = layer_effects.color_transform(layer_effects_config)
            layer_notes = list(layer_notes) + composite.apply_color_transform(self.layer, invert, hue, renderer)
        except Exception as error:
            self._report(error)
            return
        if layer_notes:
            self.message_bar.pushMessage(tr("Efectos de capa"), "; ".join(sorted(set(layer_notes))), level=_message_level("Info"), duration=8)
        config["layer_effects"] = layer_effects_config
        config["line_effects"] = line_effects_config
        config["variations"] = variations
        config["drawing"] = drawing_config
        config["scale_sizes"] = scale_config
        config["masking"] = masking_config
        config["aggregation"] = aggregation_config
        self._is_applying = True
        try:
            if panel.renderer_id != ChartsPanel.renderer_id and self.layer.diagramRenderer() is not None \
                    and load_config(self.layer).get("renderer") == ChartsPanel.renderer_id:
                advanced.remove_charts(self.layer)  # se quitan los gráficos que puso el plugin
            self.layer.setRenderer(renderer)
            self.drawing_panel.set_classes(drawing.level_classes(self.layer.renderer()))
            try:
                panel.after_apply(self.layer)
                if panel.renderer_id == ChartsPanel.renderer_id:
                    drawing.apply_to_diagrams(self.layer, drawing_config)
            except Exception as error:
                self._report(error)
            save_config(self.layer, config)
            self.layer.triggerRepaint()
            self.layer.emitStyleChanged()
            if self.iface is not None:
                self.iface.layerTreeView().refreshLayerSymbology(self.layer.id())
        finally:
            self._is_applying = False

    def _apply_raster(self, panel):
        if not panel.applies_to_layer:
            return
        try:
            renderer, config = panel.build()
            renderer.setOpacity(1.0 - self.raster_transparency.value() / 100.0)
            hue = self.raster_hue.value()
            if hue:
                renderer = rr.rotate_hue(renderer, hue)
            config["hue"] = hue
            self._remember()
        except Exception as error:
            self._report(error)
            return
        self._is_applying = True
        try:
            self.layer.setRenderer(renderer)
            self.layer.setCustomProperty(composite.RASTER_HUE_PROPERTY, float(hue))
            try:
                panel.after_apply(self.layer)
            except Exception as error:
                self._report(error)
            save_config(self.layer, config)
            self.layer.triggerRepaint()
            self.layer.emitStyleChanged()
            if self.iface is not None:
                self.iface.layerTreeView().refreshLayerSymbology(self.layer.id())
        finally:
            self._is_applying = False

    def _line_symbols(self):
        layer = self.layer
        if layer is None or is_raster(layer) or geometry_kind(layer) not in ("line", "polygon") or layer.renderer() is None:
            raise ValueError(tr("Los efectos solo se aplican a capas de líneas y polígonos."))
        return layer.renderer().symbols(QgsRenderContext())

    def apply_labels(self):
        if self.layer is None or self._loading or is_raster(self.layer):
            return
        from ..core import labels

        try:
            notes = labels.apply_labels(self.layer, self.labels_panel.config())
        except Exception as error:
            self._report(error)
            return
        if notes:
            self.message_bar.pushMessage(tr("Etiquetas"), "; ".join(sorted(set(notes))), level=_message_level("Info"), duration=8)

    def create_key_table(self):
        """Agrega al proyecto la tabla de claves (número → texto) de la numeración de claves de Maplex."""
        if self.layer is None or is_raster(self.layer):
            return None
        from ..core import labels

        try:
            config = self.labels_panel.config()
            if config is None:
                raise ValueError(tr("Activa las etiquetas para crear la tabla de claves."))
            pairs = labels.key_pairs(self.layer, config)
            table = labels.key_table_layer(pairs, tr("Tabla de claves - {name}").format(name=self.layer.name()))
            QgsProject.instance().addMapLayer(table)
        except Exception as error:
            self._report(error)
            return None
        self.message_bar.pushMessage(tr("Etiquetas"), tr("Tabla de claves creada con {pairs} textos.").format(pairs=len(pairs)),
                                     level=_message_level("Info"), duration=5)
        return table

    def _update_effects_tab(self):
        """Los efectos geométricos solo están activos en líneas y polígonos; en las demás capas se avisa por qué."""
        is_line = self.layer is not None and not is_raster(self.layer) and geometry_kind(self.layer) in ("line", "polygon")
        self.geometry_group.setEnabled(is_line)
        self.effects_panel.show_message(
            tr("Efectos de línea de ArcGIS Pro.") if is_line else tr("Los efectos solo están disponibles en capas de líneas y polígonos.")
        )

    def _update_symbol_layers(self, renderer, kind):
        """Ofrece en Efectos las capas del símbolo con más capas."""
        names = []
        if renderer is not None and kind in ("line", "polygon"):
            symbols = renderer.symbols(QgsRenderContext())
            symbol = max(symbols, key=lambda s: s.symbolLayerCount(), default=None)
            if symbol is not None:
                names = symbol_layer_names(symbol)
        self.effects_panel.set_symbol_layers(names)

    def apply_effects(self, effects):
        """Los efectos se guardan en la configuración y se reaplican en cada ``apply``."""
        try:
            self._line_symbols()  # valida que la capa sea de líneas
        except Exception as error:
            self._report(error)
            return
        self.apply()

    def clear_layer_effects(self):
        self.layer_effects_panel.set_effects([])
        self.apply()

    def clear_effects(self):
        self.effects_panel.set_effects([])
        self.apply()

    def apply_lyrx(self, path):
        """Aplica a la capa activa la simbología de un .lyrx de ArcGIS Pro."""
        from ..core import arcgis_import

        if self.layer is None:
            self._report(ValueError(tr("Selecciona una capa para aplicar un .lyrx.")))
            return False
        if is_raster(self.layer):
            return self._apply_raster_lyrx(path)
        try:
            renderer, config, notes = arcgis_import.renderer_from_lyrx(path, self.layer)
            self._remember()
        except Exception as error:
            self._report(error)
            return False
        if load_config(self.layer).get("renderer") == ChartsPanel.renderer_id:
            advanced.remove_charts(self.layer)
        diagram = config.pop("diagram", None)
        save_config(self.layer, config)
        if diagram is not None:
            advanced.apply_charts(self.layer, diagram)
            drawing.apply_to_diagrams(self.layer, config.get("drawing"))
        self.layer.setRenderer(renderer)  # rendererChanged recarga el panel con la nueva simbología
        self.layer.triggerRepaint()
        self.layer.emitStyleChanged()
        if self.iface is not None:
            self.iface.layerTreeView().refreshLayerSymbology(self.layer.id())
        message = tr("Simbología de ArcGIS aplicada.")
        try:
            imported = arcgis_import.labels_from_lyrx(path, self.layer)
            if imported is not None:
                from ..core import labels

                notes = list(notes) + labels.apply_labels(self.layer, imported[0])
                self.labels_panel.set_layer(self.layer, geometry_kind(self.layer))
                notes = list(notes) + imported[1]
                message += tr(" Etiquetas importadas.")
        except Exception as error:
            self._report(error)
        try:
            notes = list(notes) + arcgis_import.blend_from_lyrx(path, self.layer)
        except Exception as error:
            self._report(error)
        try:
            imported_effects = arcgis_import.layer_effects_from_lyrx(path)
            if imported_effects:
                self.layer_effects_panel.set_effects(imported_effects)
                self.apply()  # guarda los efectos de capa en la configuración y los pone en el renderizador
                message += tr(" Efectos de capa importados.")
        except Exception as error:
            self._report(error)
        if notes:
            message += " " + tr("Aproximaciones:") + " " + "; ".join(sorted(set(notes))[:5])
        self.message_bar.pushMessage(tr("Importado"), message, level=_message_level("Success" if not notes else "Info"), duration=10)
        return True

    def _apply_raster_lyrx(self, path):
        """Aplica a la capa ráster activa la simbología ráster de un .lyrx."""
        from ..core import arcgis_import

        try:
            renderer, config, notes = arcgis_import.raster_renderer_from_lyrx(path, self.layer)
            self._remember()
            save_config(self.layer, config)
            self.layer.setRenderer(renderer)
            notes = list(notes) + arcgis_import.blend_from_lyrx(path, self.layer)
            self.layer.triggerRepaint()
            self.layer.emitStyleChanged()
            if self.iface is not None:
                self.iface.layerTreeView().refreshLayerSymbology(self.layer.id())
        except Exception as error:
            self._report(error)
            return False
        message = tr("Simbología ráster de ArcGIS aplicada.")
        if notes:
            message += " " + tr("Aproximaciones:") + " " + "; ".join(sorted(set(notes))[:5])
        self.message_bar.pushMessage(tr("Importado"), message, level=_message_level("Success" if not notes else "Info"), duration=10)
        return True

    def open_lyrx_dialog(self):
        from qgis.PyQt.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(self, tr("Aplicar capa de ArcGIS Pro"), "", tr("Capas de ArcGIS Pro (*.lyrx)"))
        if path:
            self.apply_lyrx(path)

    def export_lyrx(self, path):
        """Guarda la simbología de la capa activa en un .lyrx y avisa de lo que no se conservó."""
        from ..core import lyrx_export

        if self.layer is None:
            self._report(ValueError(tr("Selecciona una capa para exportar su simbología.")))
            return False
        try:
            notes = lyrx_export.export_lyrx(self.layer, path)
        except Exception as error:
            self._report(error)
            return False
        message = tr("Simbología guardada en {path}.").format(path=path)
        if notes:
            message += tr(" No se conservó igual ({notes}): ").format(notes=len(notes)) + "; ".join(notes)
        self.message_bar.pushMessage(tr("Exportado"), message, level=_message_level("Warning" if notes else "Success"), duration=0 if notes else 8)
        return True

    def open_export_lyrx_dialog(self):
        from qgis.PyQt.QtWidgets import QFileDialog

        if self.apply_timer.isActive():  # hay un cambio del panel sin aplicar
            self.apply_timer.stop()
            self.apply()
        path, _ = QFileDialog.getSaveFileName(self, tr("Exportar a ArcGIS Pro"), f"{self.layer.name()}.lyrx", tr("Capas de ArcGIS Pro (*.lyrx)"))
        if path:
            self.export_lyrx(path if path.lower().endswith(".lyrx") else path + ".lyrx")

    # -- historial e importar simbología ----------------------------------------------
    def _remember(self):
        """Guarda el estilo actual para poder deshacer el cambio que viene."""
        if self.layer is not None:
            self.history.push(self.layer)

    def _update_more_menu(self):
        has_layer = self.layer is not None
        self.import_action.setEnabled(has_layer)
        self.multi_action.setEnabled(has_layer)
        self.lyrx_action.setEnabled(has_layer)
        self.export_lyrx_action.setEnabled(has_layer)
        self.undo_action.setEnabled(has_layer and self.history.can_undo(self.layer))
        self.reset_action.setEnabled(has_layer and self.history.can_reset(self.layer))

    def _after_style_change(self):
        self.layer.triggerRepaint()
        self.layer.emitStyleChanged()
        if self.iface is not None:
            self.iface.layerTreeView().refreshLayerSymbology(self.layer.id())
        self._load_from_layer()

    def _restore(self, action, message):
        if self.layer is None:
            return False
        self.apply_timer.stop()
        try:
            action(self.layer)
        except Exception as error:
            self._report(error)
            return False
        self._after_style_change()
        self.message_bar.pushMessage(tr("Listo"), message, level=_message_level("Success"), duration=4)
        return True

    def undo(self):
        return self._restore(self.history.undo, tr("Se deshizo el último cambio."))

    def reset_style(self):
        return self._restore(self.history.reset, tr("Se restableció el estilo que tenía la capa al abrirla."))

    def open_transfer_dialog(self):
        from .dialog_transfer import TransferDialog

        if self.layer is None:
            return
        candidates = transfer.compatible_layers(self.layer, QgsProject.instance().mapLayers().values())
        if not candidates:
            self._report(ValueError(tr("No hay otra capa del mismo tipo en el proyecto de la que copiar la simbología.")))
            return
        dialog = TransferDialog(self.layer, candidates)

        def accept():
            if dialog.source_layer() is not None:
                self.transfer_from(dialog.source_layer(), dialog.mapping())

        self._open_dialog(dialog, accept)

    def _open_dialog(self, dialog, on_accept):
        """``dialog`` como página del panel, encima del panel principal."""
        self.open_tool_key = None
        self.close_editors()
        return open_dialog(self.tabs, dialog, on_accept)

    def transfer_from(self, source, mapping=None):
        """Copia a la capa activa la simbología de ``source`` (con correspondencia de campos)."""
        if self.layer is None:
            return False
        self.apply_timer.stop()
        try:
            self._remember()
            transfer.transfer_symbology(source, self.layer, mapping)
        except Exception as error:
            self._report(error)
            return False
        self._after_style_change()
        self.message_bar.pushMessage(
            tr("Importado"), tr("Simbología copiada de «{name}».").format(name=source.name()), level=_message_level("Success"), duration=5
        )
        return True

    def open_color_scheme_editor(self):
        """Edita el esquema del panel activo o, si no usa ninguno, crea uno y lo guarda en el estilo."""
        from .dialog_color_scheme import ColorSchemeDialog

        button = getattr(self.current_panel(), "ramp_button", None) if self.layer is not None else None
        dialog = ColorSchemeDialog(button.colorRamp() if button is not None else None, button is not None)

        def accept():
            if button is not None:
                button.setColorRamp(dialog.ramp())  # el botón avisa del cambio y el panel lo aplica
            if dialog.saved_name:
                self.message_bar.pushMessage(tr("Listo"), tr("Esquema «{saved_name}» guardado en el estilo de QGIS.").format(saved_name=dialog.saved_name),
                                             level=_message_level("Success"), duration=5)

        self._open_dialog(dialog, accept)
        return dialog

    def open_multi_transfer_dialog(self):
        from .dialog_transfer import MultiTransferDialog

        if self.layer is None:
            return
        candidates = transfer.compatible_layers(self.layer, QgsProject.instance().mapLayers().values())
        if not candidates:
            self._report(ValueError(tr("No hay otra capa del mismo tipo en el proyecto.")))
            return
        dialog = MultiTransferDialog(self.layer, candidates)
        self._open_dialog(dialog, lambda: self.apply_to_layers(dialog.selected_layers()))

    def apply_to_layers(self, targets):
        """Copia la simbología de la capa activa a ``targets``. Devuelve las capas cambiadas."""
        if self.layer is None:
            return []
        if self.apply_timer.isActive():  # hay un cambio del panel sin aplicar todavía
            self.apply_timer.stop()
            self.apply()
        done, failed = transfer.transfer_to_many(self.layer, targets, self.history.push)
        for layer in done:
            layer.emitStyleChanged()
            if self.iface is not None:
                self.iface.layerTreeView().refreshLayerSymbology(layer.id())
        if failed:
            self._report(ValueError("; ".join(f"{layer.name()}: {reason}" for layer, reason in failed)))
        if done:
            self.message_bar.pushMessage(tr("Listo"), tr("Simbología aplicada a {done} capas.").format(done=len(done)), level=_message_level("Success"), duration=5)
        return done

    def create_vector_field(self, options):
        """Crea la capa de flechas de un campo vectorial y la agrega al proyecto."""
        from ..core import raster as rr

        if self.layer is None or not is_raster(self.layer):
            return None
        try:
            arrows = rr.vector_field_layer(
                self.layer, options["band_a"], options["band_b"], options["mode"], options["step"], options["style"], options["comes_from"],
                **options.get("extra", {}),
            )
        except Exception as error:
            self._report(error)
            return None
        QgsProject.instance().addMapLayer(arrows)
        self.message_bar.pushMessage(
            tr("Flechas creadas"), tr("{featureCount} flechas en la capa «{name}».").format(featureCount=arrows.featureCount(), name=arrows.name()), level=_message_level("Success"), duration=6
        )
        if self.iface is not None:
            self.iface.setActiveLayer(arrows)
        return arrows

    def create_bins(self, options):
        """Crea la capa de bins y la agrega al proyecto, encima de la capa de puntos."""
        if self.layer is None:
            return
        try:
            bins = aggregation.create_bins(self.layer, options["shape"], options["cell_size"], options.get("stat_field"))
        except Exception as error:
            self._report(error)
            return
        QgsProject.instance().addMapLayer(bins)
        self.message_bar.pushMessage(
            tr("Bins creados"), tr("{featureCount} celdas en la capa «{name}».").format(featureCount=bins.featureCount(), name=bins.name()), level=_message_level("Success"), duration=6
        )
        if self.iface is not None:
            self.iface.setActiveLayer(bins)
        return bins

    def _report_text(self, text):
        self.message_bar.pushMessage(tr("Terreno y mezcla"), text, level=_message_level("Warning"), duration=10)

    def _report(self, error):
        self.message_bar.pushMessage(tr("No se pudo aplicar"), str(error), level=_message_level("Warning"), duration=10)


def _fit_to_current(pages):
    """El tamaño mínimo es el de la página visible, no el de la mayor (cortaba el panel angosto y lo hacía desplazarse)."""

    for index in range(pages.count()):
        policy = QSizePolicy.Policy.Preferred if index == pages.currentIndex() else QSizePolicy.Policy.Ignored
        pages.widget(index).setSizePolicy(policy, policy)
    pages.updateGeometry()


def _is_size_graduated(renderer):
    size = getattr(getattr(Qgis, "GraduatedMethod", None), "Size", None)
    if size is None:
        size = getattr(QgsGraduatedSymbolRenderer, "GraduatedSize", None)
    return size is not None and renderer.graduatedMethod() == size
