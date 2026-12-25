"""Editor de símbolos dentro del panel, tamaño por escala y enmascaramiento."""

import pytest

from conftest import HAS_QGIS, make_layer, too_wide

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

SCALE = {"enabled": True, "mode": "percent", "stops": [[100000, 50], [1000, 200], [10000, 100]]}


@pytest.fixture
def dock(qgis_app):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    yield widget
    widget.set_layer(None)
    widget.deleteLater()
    qgis_app.sendPostedEvents(widget, 52)  # la borra ya: su editor de símbolos no debe sobrevivir a la capa


@pytest.fixture
def project(qgis_app):
    from qgis.core import QgsProject

    yield QgsProject.instance()
    QgsProject.instance().clear()


def apply_now(dock):
    dock.apply_timer.stop()
    dock.apply()
    item = dock.message_bar.currentItem()
    assert item is None, item.text()


def reload(dock, layer):
    dock.set_layer(None)
    dock.set_layer(layer)
    return dock.current_panel()


def mask_layer(project, crs="EPSG:4326"):
    """Dos máscaras sobre la primera columna de entidades: clave 1 (x 0.2-0.5) y clave 5 (x 0.6-0.7)."""
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature, QgsGeometry, QgsVectorLayer

    layer = QgsVectorLayer(f"Polygon?crs={crs}&field=clave:string", "máscaras", "memory")
    transform = QgsCoordinateTransform(QgsCoordinateReferenceSystem("EPSG:4326"), layer.crs(), project)
    features = []
    for key, x0, x1 in (("1", 0.2, 0.5), ("5", 0.6, 0.7)):
        geometry = QgsGeometry.fromWkt(f"POLYGON(({x0} -0.1, {x1} -0.1, {x1} 1.95, {x0} 1.95, {x0} -0.1))")
        geometry.transform(transform)
        feature = QgsFeature(layer.fields())
        feature.setGeometry(geometry)
        feature.setAttributes([key])
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    layer.updateExtents()
    project.addMapLayer(layer, False)
    return layer


def render(layer):
    from qgis.core import QgsMapRendererCustomPainterJob, QgsMapSettings, QgsRectangle
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor, QImage, QPainter

    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setExtent(QgsRectangle(-0.2, -0.2, 4, 2))
    settings.setOutputSize(QSize(420, 220))
    settings.setDestinationCrs(layer.crs())
    image = QImage(420, 220, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    QgsMapRendererCustomPainterJob(settings, painter).renderSynchronously()
    painter.end()
    return image


def inked(image, x0, x1, y0, y1):
    """Píxeles dibujados en un recuadro del mapa (1 píxel = 0.01 unidades)."""
    from qgis.PyQt.QtGui import QColor

    count = 0
    for column in range(round((x0 + 0.2) * 100), round((x1 + 0.2) * 100)):
        for row in range(round((2 - y1) * 100), round((2 - y0) * 100)):
            count += QColor(image.pixel(column, row)).green() < 200
    return count


def set_symbol(layer, properties):
    from qgis.core import QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol, QgsSingleSymbolRenderer
    from owen.simbologia.compat import geometry_kind

    kind = {"point": QgsMarkerSymbol, "line": QgsLineSymbol, "polygon": QgsFillSymbol}[geometry_kind(layer)]
    layer.setRenderer(QgsSingleSymbolRenderer(kind.createSimple(properties)))


# -- editor dentro del panel ---------------------------------------------------------------

def test_symbol_button_opens_inside_panel_and_applies_live(dock):
    from qgis.gui import QgsPanelWidget, QgsSymbolSelectorWidget
    from qgis.PyQt import sip
    from qgis.PyQt.QtGui import QColor

    layer = make_layer("Point")
    dock.set_layer(layer)
    button = dock.current_panel().symbol_button
    assert QgsPanelWidget.findParentPanel(button) is dock.main_panel and dock.main_panel.dockMode()
    button.click()  # con una ventana aparte, aquí la prueba se quedaría detenida
    opened = dock.panel_stack.currentPanel()
    assert opened is not dock.main_panel and [opened.tabs.tabText(i) for i in range(2)] == ["Galería", "Propiedades"]
    editor = sip.cast(opened.editor, QgsSymbolSelectorWidget)
    editor.symbol().setColor(QColor("#12ab34"))
    editor.widgetChanged.emit()
    assert dock.apply_timer.isActive()
    apply_now(dock)
    assert layer.renderer().symbol().color().name() == "#12ab34"
    assert dock.panel_stack.currentPanel() is not dock.main_panel  # aplicar no cierra el editor


def test_editor_closes_when_layer_changes(dock):
    dock.set_layer(make_layer("Point"))
    dock.current_panel().symbol_button.click()
    assert dock.panel_stack.currentPanel() is not dock.main_panel
    dock.set_layer(make_layer("LineString"))
    assert dock.panel_stack.currentPanel() is dock.main_panel


def test_edit_symbol_inline_works_on_a_copy(dock):
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.ui.widgets import edit_symbol_inline

    layer = make_layer("Point")
    dock.set_layer(layer)
    original = layer.renderer().symbol().clone()
    before = original.color().name()
    received = []
    editor = edit_symbol_inline(original, layer, dock.current_panel(), received.append)
    assert dock.panel_stack.currentPanel() is editor
    editor = editor.editor
    editor.symbol().setColor(QColor("#0000ff"))
    editor.widgetChanged.emit()
    assert received[-1].color().name() == "#0000ff" and original.color().name() == before


@pytest.mark.parametrize("renderer_id", ["unique_values", "graduated_colors"])
def test_class_symbol_edited_inside_panel(dock, renderer_id):
    from qgis.core import QgsRenderContext
    from qgis.gui import QgsSymbolSelectorWidget
    from qgis.PyQt import sip
    from qgis.PyQt.QtGui import QColor

    layer = make_layer("Point")
    dock.set_layer(layer)
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData(renderer_id))
    panel = dock.current_panel()
    apply_now(dock)
    panel._on_double_click(panel.tree.topLevelItem(0), 0)
    editor = sip.cast(dock.panel_stack.currentPanel().editor, QgsSymbolSelectorWidget)
    for color in ("#12ab34", "#ab1234"):  # el editor sigue abierto entre un cambio y otro
        editor.symbol().setColor(QColor(color))
        editor.widgetChanged.emit()
        apply_now(dock)
        assert color in [symbol.color().name() for symbol in layer.renderer().symbols(QgsRenderContext())]


def test_removing_active_layer_from_project_releases_it(dock, project):
    layer = make_layer("LineString")
    project.addMapLayer(layer, False)
    dock.set_layer(layer)
    dock.schedule_apply()
    project.removeMapLayer(layer.id())
    assert dock.layer is None and not dock.apply_timer.isActive()


def test_width_depends_only_on_visible_page(dock):
    from qgis.PyQt.QtWidgets import QWidget

    dock.set_layer(make_layer("Point"))
    assert not too_wide(dock, 400)     # las letras de QGIS 3.28 sin pantalla son algo más anchas
    # Todas las pestañas caben ya: se ensancha una oculta para comprobar que no cuenta.
    hidden = next(i for i in range(dock.tabs.count()) if i != dock.tabs.currentIndex())
    dock.tabs.widget(hidden).layout().addWidget(wide := QWidget())
    wide.setMinimumWidth(900)
    assert dock.tabs.widget(hidden).minimumSizeHint().width() >= 900
    assert dock.tabs.minimumSizeHint().width() < 900
    dock.tabs.setCurrentIndex(hidden)
    assert dock.tabs.minimumSizeHint().width() >= 900


# -- tamaño por escala ----------------------------------------------------------------------

def evaluate_at(layer_property, scale):
    from qgis.core import QgsExpressionContext, QgsExpressionContextScope

    scope = QgsExpressionContextScope()
    if scale is not None:
        scope.setVariable("map_scale", scale)
    context = QgsExpressionContext()  # con la lista en el constructor se cierra el QGIS 3.28 de Ubuntu
    context.appendScope(scope)
    return layer_property.value(context, None)[0]


@pytest.mark.parametrize("scale, percent", [(500, 2.0), (1000, 2.0), (1000 * 10**0.5, 1.5), (10000, 1.0), (10000 * 10**0.5, 0.75), (1e6, 0.5), (None, 1.0)])
def test_scale_factor(qgis_app, scale, percent):
    from qgis.core import QgsLineSymbol
    from owen.simbologia.compat import symbol_layer_property
    from owen.simbologia.core import scale_sizes

    symbol = QgsLineSymbol.createSimple({"width": "2", "offset": "3"})
    scale_sizes.scale_symbol(symbol, SCALE)
    properties = symbol.symbolLayer(0).dataDefinedProperties()
    assert evaluate_at(properties.property(symbol_layer_property("Width")), scale) == pytest.approx(2 * percent)
    assert evaluate_at(properties.property(symbol_layer_property("Offset")), scale) == pytest.approx(3 * percent)
    if scale:
        assert scale_sizes.value_at(SCALE, scale) == pytest.approx(percent * 100)


def test_absolute_size_and_original_property_restored(qgis_app):
    from qgis.core import QgsMarkerSymbol, QgsProperty
    from owen.simbologia.compat import symbol_layer_property
    from owen.simbologia.core import scale_sizes

    size = symbol_layer_property("Size")
    symbol = QgsMarkerSymbol.createSimple({"size": "4"})
    absolute = {"enabled": True, "mode": "size", "stops": [[1000, 10], [2000, 6]]}
    scale_sizes.scale_symbol(symbol, absolute)
    assert evaluate_at(symbol.symbolLayer(0).dataDefinedProperties().property(size), 2e6**0.5) == pytest.approx(8)
    scale_sizes.clear_symbol(symbol)
    assert not symbol.symbolLayer(0).dataDefinedProperties().property(size).isActive()

    symbol.symbolLayer(0).setDataDefinedProperty(size, QgsProperty.fromExpression("3 + 4"))
    scale_sizes.scale_symbol(symbol, SCALE)
    assert evaluate_at(symbol.symbolLayer(0).dataDefinedProperties().property(size), 1000) == pytest.approx(14)
    scale_sizes.clear_symbol(symbol)
    assert symbol.symbolLayer(0).dataDefinedProperties().property(size).expressionString() == "3 + 4"
    with pytest.raises(ValueError, match="porcentaje"):
        scale_sizes.scale_symbol(symbol, absolute)


def test_scale_validation(qgis_app):
    from owen.simbologia.core import scale_sizes

    for stops in ([[1000, 1]], [[1000, 1], [1000, 2]], [[0, 1], [10, 2]], [[1, -1], [10, 2]]):
        with pytest.raises(ValueError):
            scale_sizes.validate({"enabled": True, "stops": stops})


@pytest.mark.parametrize("geometry", ["Point", "LineString", "Polygon"])
def test_scale_dock_roundtrip(dock, geometry):
    from owen.simbologia.core import scale_sizes

    layer = make_layer(geometry)
    dock.set_layer(layer)
    dock.scale_panel.box.setChecked(True)
    dock.scale_panel.add_stop(50000.0)
    apply_now(dock)
    marker = scale_sizes.MARK_FIXED
    assert marker in layer.renderer().symbol().symbolLayer(0).dataDefinedProperties().property(_size_key(geometry)).expressionString()
    reload(dock, layer)
    assert [s for s, _ in dock.scale_panel.stops] == [10000, 50000, 1000000]
    dock.scale_panel.box.setChecked(False)
    apply_now(dock)
    assert not layer.renderer().symbol().symbolLayer(0).dataDefinedProperties().property(_size_key(geometry)).isActive()


def _size_key(geometry):
    from owen.simbologia.compat import symbol_layer_property

    return symbol_layer_property({"Point": "Size", "LineString": "Width", "Polygon": "StrokeWidth"}[geometry])


def test_scale_config_from_cim(qgis_app):
    from owen.simbologia.core import scale_sizes

    def reference(size, stops):
        return {"symbol": {"symbolLayers": [{"type": "CIMSolidStroke", "width": size}]},
                "scaleDependentSizeVariation": [{"scale": s, "size": v} for s, v in stops]}

    config, notes = scale_sizes.config_from_cim([reference(2, [(24000, 1), (1000, 4)])])
    assert config["stops"] == [[1000.0, 200.0], [24000.0, 50.0]] and not notes
    config, notes = scale_sizes.config_from_cim([reference(2, [(24000, 1), (1000, 4)]), reference(2, [])])
    assert config and notes
    assert scale_sizes.config_from_cim([{"symbol": {}}]) == (None, [])


# -- enmascaramiento -------------------------------------------------------------------------

@pytest.mark.parametrize("crs", ["EPSG:4326", "EPSG:3857"])
@pytest.mark.parametrize("geometry", ["LineString", "Polygon"])
def test_masks_hide_all_or_only_related(dock, project, geometry, crs):
    layer = make_layer(geometry)
    set_symbol(layer, {"color": "#ff0000", "width": "1", "capstyle": "flat", "outline_color": "#000000", "outline_width": "0.6"})
    project.addMapLayer(layer, False)
    masks = mask_layer(project, crs)
    dock.set_layer(layer)
    clean = render(layer)
    # (x0, x1, y0, y1): entidad 1 abajo y entidad 5 arriba, dentro de cada máscara
    first_1, first_5 = (0.24, 0.46, 0, 0.9), (0.62, 0.68, 0, 0.9)
    fifth_1, fifth_5 = (0.24, 0.46, 1, 1.9), (0.62, 0.68, 1, 1.9)
    assert all(inked(clean, *box) for box in (first_1, first_5, fifth_1, fifth_5))

    panel = dock.masking_panel
    panel.box.setChecked(True)
    panel.load({"enabled": True, "sources": [masks.id()]})
    apply_now(dock)
    image = render(layer)
    assert [inked(image, *box) for box in (first_1, first_5, fifth_1, fifth_5)] == [0, 0, 0, 0]
    assert inked(image, 1, 4, -0.1, 2) == inked(clean, 1, 4, -0.1, 2)  # lo demás no cambia

    panel.load({"enabled": True, "sources": [masks.id()],
                "relation": {"type": "field", "field": "id", "mask_field": "clave"}})
    apply_now(dock)
    image = render(layer)
    assert inked(image, *first_1) == 0 and inked(image, *fifth_5) == 0
    assert inked(image, *first_5) == inked(clean, *first_5) and inked(image, *fifth_1) == inked(clean, *fifth_1)

    # Al recargar vuelve la configuración y al desactivar queda el dibujo original.
    reload(dock, layer)
    assert dock.masking_panel.config()["relation"] == {"type": "field", "field": "id", "mask_field": "clave"}
    dock.masking_panel.box.setChecked(False)
    apply_now(dock)
    assert layer.renderer().symbol().symbolLayerCount() == 1
    assert render(layer) == clean


def test_masks_by_relation_table(dock, project):
    from qgis.core import QgsFeature, QgsVectorLayer

    layer = make_layer("LineString")
    set_symbol(layer, {"color": "#ff0000", "width": "1", "capstyle": "flat"})
    project.addMapLayer(layer, False)
    masks = mask_layer(project)
    table = QgsVectorLayer("None?field=via:integer&field=mascara:string", "relación", "memory")
    rows = []
    for values in ([1, "1"], [1, "5"], [5, "1"]):
        row = QgsFeature(table.fields())
        row.setAttributes(values)
        rows.append(row)
    table.dataProvider().addFeatures(rows)
    project.addMapLayer(table, False)
    dock.set_layer(layer)
    relation = {"type": "table", "field": "id", "mask_field": "clave", "table": table.id(), "table_field": "via",
                "table_mask_field": "mascara"}
    dock.masking_panel.load({"enabled": True, "sources": [masks.id()], "relation": relation})
    assert dock.masking_panel.config()["relation"] == relation
    apply_now(dock)
    image = render(layer)
    assert inked(image, 0.24, 0.46, 0, 0.9) == 0 and inked(image, 0.62, 0.68, 0, 0.9) == 0
    assert inked(image, 0.24, 0.46, 1, 1.9) == 0 and inked(image, 0.62, 0.68, 1, 1.9) > 0


def test_point_hidden_only_when_center_is_masked(project):
    from qgis.core import QgsFeature, QgsGeometry
    from owen.simbologia.core import masking

    layer = make_layer("Point")
    set_symbol(layer, {"color": "#ff0000", "size": "3"})
    feature = QgsFeature(layer.fields())
    feature.setGeometry(QgsGeometry.fromWkt("POINT(0.35 0.5)"))
    layer.dataProvider().addFeatures([feature])
    layer.updateExtents()
    project.addMapLayer(layer, False)
    masks = mask_layer(project)
    assert inked(render(layer), 0.25, 0.45, 0.4, 0.6) > 0
    masking.apply_to_renderer(layer.renderer(), layer, {"enabled": True, "sources": [masks.id()]})
    image = render(layer)
    assert inked(image, 0.25, 0.45, 0.4, 0.6) == 0 and inked(image, 0.9, 1.1, 0.9, 1.1) > 0
    project.removeMapLayer(masks.id())
    assert inked(render(layer), 0.25, 0.45, 0.4, 0.6) > 0  # sin la capa de máscaras se dibuja completo


def test_only_chosen_symbol_layers_are_masked(qgis_app):
    from qgis.core import QgsFillSymbol, QgsGeometryGeneratorSymbolLayer, QgsLineSymbol, QgsSimpleLineSymbolLayer
    from owen.simbologia.core import masking

    symbol = QgsLineSymbol.createSimple({"width": "3"})
    symbol.appendSymbolLayer(QgsSimpleLineSymbolLayer())
    masking.mask_symbol(symbol, "NULL", [0])
    assert isinstance(symbol.symbolLayer(0), QgsGeometryGeneratorSymbolLayer)
    assert isinstance(symbol.symbolLayer(1), QgsSimpleLineSymbolLayer)
    masking.clear_symbol(symbol)
    assert symbol.symbolLayer(0).width() == 3

    fill = QgsFillSymbol.createSimple({"outline_style": "dash", "outline_color": "#00ff00", "outline_width": "2"})
    original = fill.clone()
    masking.mask_symbol(fill, "NULL")
    assert fill.symbolLayerCount() == 2  # relleno y contorno por separado
    masking.clear_symbol(fill)
    assert fill.symbolLayerCount() == 1
    assert fill.symbolLayer(0).properties() == original.symbolLayer(0).properties()


def test_missing_mask_layer_is_reported(dock, project):
    layer = make_layer("LineString")
    project.addMapLayer(layer, False)
    dock.set_layer(layer)
    dock.masking_panel.load({"enabled": True, "sources": ["no_existe"]})
    dock.apply()
    assert "máscaras" in dock.message_bar.currentItem().text()


def test_masks_with_line_effect_and_scale(dock, project):
    layer = make_layer("LineString")
    set_symbol(layer, {"color": "#ff0000", "width": "0.5"})  # el color inicial de QGIS es al azar y puede ser muy claro
    project.addMapLayer(layer, False)
    masks = mask_layer(project)
    dock.set_layer(layer)
    dock.effects_panel.set_effects([{"type": "CIMGeometricEffectWave", "period": 4, "amplitude": 2, "waveform": "Sinus"}])
    dock.scale_panel.box.setChecked(True)
    dock.masking_panel.load({"enabled": True, "sources": [masks.id()]})
    apply_now(dock)
    image = render(layer)
    assert inked(image, 0.24, 0.46, 0, 0.9) == 0 and inked(image, 1, 1.8, 0, 0.9) > 0
    reload(dock, layer)
    assert dock.masking_panel.config()["sources"] == [masks.id()] and dock.scale_panel.config()
    for panel in (dock.masking_panel, dock.scale_panel):
        panel.box.setChecked(False)
    dock.effects_panel.set_effects([])
    apply_now(dock)
    layer_type = layer.renderer().symbol().symbolLayer(0).layerType()
    assert layer_type == "SimpleLine"


def test_edited_symbol_is_released_after_its_editor(dock):
    from qgis.PyQt.QtCore import QCoreApplication, QEvent

    from owen.simbologia.ui import widgets

    layer = make_layer("Polygon")
    dock.set_layer(layer)

    def edit():
        return widgets.edit_symbol_inline(layer.renderer().symbol(), layer, dock.current_panel(), lambda _symbol: None).editor

    first = edit()
    assert first in [editor for editor, _symbol in widgets._EDITED_SYMBOLS]
    first.deleteLater()
    QCoreApplication.sendPostedEvents(first, QEvent.Type.DeferredDelete)
    second = edit()
    editors = [editor for editor, _symbol in widgets._EDITED_SYMBOLS]
    assert second in editors and first not in editors


def test_scale_sizes_as_measured_in_arcgis_pro():
    """Lados de un marcador medidos en ArcGIS Pro 3.4 (±0.5 pt por el dibujo en píxeles)."""
    from owen.simbologia.core import scale_sizes

    config = {"enabled": True, "mode": "size", "stops": [[1000, 8], [10000, 40], [20000, 20]]}
    for scale, size in ((400, 8), (3250, 24), (5500, 31.5), (7750, 36.25), (15000, 28), (50000, 20)):
        assert scale_sizes.value_at(config, scale) == pytest.approx(size, abs=0.5)
