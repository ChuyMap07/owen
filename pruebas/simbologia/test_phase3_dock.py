"""Fase 3 en el panel completo: mapa de calor, gráficos, pestañas Dibujo y Agregación."""

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


@pytest.fixture
def dock(qgis_app):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    yield widget
    widget.deleteLater()


def apply_now(dock):
    dock.apply_timer.stop()
    dock.apply()
    item = dock.message_bar.currentItem()
    assert item is None, item.text()


def choose(dock, renderer_id):
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData(renderer_id))
    apply_now(dock)
    return dock.current_panel()


def reload(dock, layer):
    dock.set_layer(None)
    dock.set_layer(layer)
    return dock.current_panel()


def config(layer):
    from owen.simbologia.core.state import load_config

    return load_config(layer)


def test_heatmap_only_points_and_roundtrip(dock):
    dock.set_layer(make_layer("Polygon"))
    index = dock.renderer_combo.findData("heatmap")
    assert not dock.renderer_combo.model().item(index).isEnabled()
    layer = make_layer("Point")
    dock.set_layer(layer)
    panel = choose(dock, "heatmap")
    panel.radius.setValue(25)
    panel.weight.setField("pob")
    apply_now(dock)
    assert layer.renderer().type() == "heatmapRenderer"
    assert layer.renderer().weightExpression() == '"pob"'
    # Las pestañas que no aplican quedan desactivadas.
    assert not dock.vary_panel.groups["size"].isEnabled()
    assert not dock.drawing_panel.filters_box.isEnabled()
    assert not dock.aggregation_panel.cluster_box.isEnabled()
    panel = reload(dock, layer)
    assert panel.renderer_id == "heatmap" and panel.radius.value() == 25


def test_charts_apply_and_removed_when_switching(dock):
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, "charts")
    assert [f["field"] for f in panel.fields] == ["pob", "area"]
    assert layer.diagramRenderer() is not None
    panel.size_mode.setCurrentIndex(1)
    apply_now(dock)
    assert layer.diagramRenderer().rendererName() == "LinearlyInterpolated"
    panel = reload(dock, layer)
    assert panel.renderer_id == "charts" and panel.size_mode.currentData() == "sum"
    choose(dock, "single_symbol")
    assert layer.diagramRenderer() is None


def test_display_filters_tab_roundtrip(dock):
    from owen.simbologia import compat

    layer = make_layer("Polygon")
    dock.set_layer(layer)
    choose(dock, "graduated_colors")
    drawing_panel = dock.drawing_panel
    drawing_panel.filters_box.setChecked(True)
    drawing_panel.add_filter("Grandes", '"pob" >= 100', 0, 0)
    drawing_panel.symbol_levels.setChecked(True)
    apply_now(dock)
    renderer = layer.renderer()
    assert renderer.usingSymbolLevels()
    key = compat.symbol_layer_property("LayerEnabled")
    ranges = renderer.ranges()
    assert all(r.symbol().symbolLayer(0).dataDefinedProperties().property(key).isActive() for r in ranges)
    assert config(layer)["drawing"]["filters"][0]["expression"] == '"pob" >= 100'

    reload(dock, layer)
    assert dock.drawing_panel.tree.topLevelItemCount() == 1
    assert dock.current_panel().renderer_id == "graduated_colors"
    # Desactivar los filtros los quita de los símbolos.
    dock.drawing_panel.filters_box.setChecked(False)
    dock.drawing_panel.symbol_levels.setChecked(False)
    apply_now(dock)
    ranges = layer.renderer().ranges()
    assert not any(r.symbol().symbolLayer(0).dataDefinedProperties().property(key).isActive() for r in ranges)
    assert not layer.renderer().usingSymbolLevels()


def test_display_filters_also_hide_charts(dock):
    from qgis.core import QgsDiagramLayerSettings

    show = getattr(getattr(QgsDiagramLayerSettings, "Property", QgsDiagramLayerSettings), "Show")
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    choose(dock, "charts")
    dock.drawing_panel.filters_box.setChecked(True)
    dock.drawing_panel.add_filter("Grandes", '"pob" >= 100', 0, 0)
    apply_now(dock)
    prop = layer.diagramLayerSettings().dataDefinedProperties().property(show)
    assert prop.isActive() and '"pob" >= 100' in prop.expressionString()
    dock.drawing_panel.filters_box.setChecked(False)
    apply_now(dock)
    assert not layer.diagramLayerSettings().dataDefinedProperties().property(show).isActive()


def test_invalid_filter_reported(dock):
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    choose(dock, "single_symbol")
    dock.drawing_panel.filters_box.setChecked(True)
    dock.drawing_panel.add_filter("Malo", '"pob" >', 0, 0)
    dock.apply_timer.stop()
    dock.apply()
    assert dock.message_bar.currentItem() is not None


def test_cluster_roundtrip_keeps_primary(dock):
    layer = make_layer("Point")
    dock.set_layer(layer)
    choose(dock, "unique_values")
    dock.aggregation_panel.cluster_box.setChecked(True)
    apply_now(dock)
    assert layer.renderer().type() == "pointCluster"
    assert layer.renderer().embeddedRenderer().type() == "categorizedSymbol"
    panel = reload(dock, layer)
    assert panel.renderer_id == "unique_values"
    assert dock.aggregation_panel.cluster_box.isChecked()
    # Cambiar de simbología conserva el agrupamiento.
    choose(dock, "graduated_colors")
    assert layer.renderer().type() == "pointCluster"
    assert layer.renderer().embeddedRenderer().type() == "graduatedSymbol"
    dock.aggregation_panel.cluster_box.setChecked(False)
    apply_now(dock)
    assert layer.renderer().type() == "graduatedSymbol"


def test_cluster_not_for_polygons(dock):
    dock.set_layer(make_layer("Polygon"))
    choose(dock, "single_symbol")
    assert not dock.aggregation_panel.cluster_box.isEnabled()
    assert not dock.aggregation_panel.bins_box.isEnabled()


def test_create_bins_from_dock(dock):
    from qgis.core import QgsProject

    layer = make_layer("Point")
    QgsProject.instance().addMapLayer(layer)
    dock.set_layer(layer)
    choose(dock, "single_symbol")
    bins = dock.create_bins({"shape": "hexagon", "cell_size": 1.5, "stat_field": "pob"})
    assert bins is not None and QgsProject.instance().mapLayer(bins.id()) is not None
    assert sum(f["conteo"] for f in bins.getFeatures()) == 8
    # La capa de bins se abre en el panel como colores graduados sobre "conteo".
    dock.set_layer(bins)
    panel = dock.current_panel()
    assert panel.renderer_id == "graduated_colors"
    assert panel.field_widget.currentField()[0] == "conteo"
    QgsProject.instance().removeMapLayers([bins.id(), layer.id()])


def test_everything_together_on_points(dock):
    """Primaria + variación + filtro + agrupamiento en la misma capa."""
    layer = make_layer("Point")
    dock.set_layer(layer)
    choose(dock, "proportional_symbols")
    dock.vary_panel.groups["transparency"].setChecked(True)
    dock.drawing_panel.filters_box.setChecked(True)
    dock.drawing_panel.add_filter("Con tipo", '"tipo" IS NOT NULL', 0, 0)
    dock.aggregation_panel.cluster_box.setChecked(True)
    apply_now(dock)
    assert layer.renderer().type() == "pointCluster"
    panel = reload(dock, layer)
    assert panel.renderer_id == "proportional_symbols"
    assert dock.vary_panel.groups["transparency"].isChecked()
    assert dock.drawing_panel.tree.topLevelItemCount() == 1
    assert dock.aggregation_panel.cluster_box.isChecked()
    apply_now(dock)
    inner = layer.renderer().embeddedRenderer()
    symbol = inner.symbol()
    # Con información de diagnóstico: en QGIS 4.3 (desarrollo) este objeto llegó a ser un símbolo de relleno.
    assert hasattr(symbol, "dataDefinedSize"), (
        f"símbolo={type(symbol).__name__} embebido={type(inner).__name__}/{inner.type()} "
        f"capa={layer.geometryType()} renderer={layer.renderer().type()} "
        f"config={dock.layer.customProperty('simbologia_avanzada/config')[:200]}"
    )
    size = symbol.dataDefinedSize()
    assert size.isActive()


def test_line_effects_survive_symbol_changes_and_reload(dock):
    from qgis.core import QgsGeometryGeneratorSymbolLayer

    layer = make_layer("LineString")
    dock.set_layer(layer)
    choose(dock, "single_symbol")
    dock.effects_panel.set_effects([{"type": "CIMGeometricEffectWave", "period": 8, "amplitude": 3}])
    dock.apply_effects(dock.effects_panel.effects())
    assert isinstance(layer.renderer().symbol().symbolLayer(0), QgsGeometryGeneratorSymbolLayer)
    dock.schedule_apply()  # cualquier otro cambio reconstruye el símbolo
    apply_now(dock)
    assert isinstance(layer.renderer().symbol().symbolLayer(0), QgsGeometryGeneratorSymbolLayer)
    reload(dock, layer)
    assert dock.effects_panel.effects()[0]["type"] == "CIMGeometricEffectWave"
    dock.clear_effects()
    assert not isinstance(layer.renderer().symbol().symbolLayer(0), QgsGeometryGeneratorSymbolLayer)


def test_effects_tab_only_for_lines(dock):
    dock.set_layer(make_layer("LineString"))
    assert dock.tool_actions["effects"].isVisible() and dock.geometry_group.isEnabled()
    dock.set_layer(make_layer("Point"))
    # los efectos de capa sirven en cualquier vector; los geométricos solo en líneas y polígonos
    assert dock.tool_actions["effects"].isVisible() and not dock.geometry_group.isEnabled()


def test_clear_only_removes_plugin_generators_and_restores_width(qgis_app):
    from qgis.core import QgsGeometryGeneratorSymbolLayer, QgsLineSymbol, QgsSimpleLineSymbolLayer
    from owen.simbologia.core import cim

    manual = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": "$geometry", "SymbolType": "Line"})
    manual.setSubSymbol(QgsLineSymbol())
    symbol = QgsLineSymbol()
    symbol.appendSymbolLayer(manual)
    cim.clear_line_effects(symbol)
    assert isinstance(symbol.symbolLayer(1), QgsGeometryGeneratorSymbolLayer)  # el del usuario se conserva

    wide = QgsLineSymbol.createSimple({"width": "2.5"})
    cim.apply_line_effects(wide, [{"type": "CIMGeometricEffectBuffer", "size": 1}])
    assert cim.is_plugin_effect(wide.symbolLayer(0))
    cim.clear_line_effects(wide)
    layer = wide.symbolLayer(0)
    assert isinstance(layer, QgsSimpleLineSymbolLayer) and layer.width() == 2.5


def test_polygon_effects_apply_survive_and_clear(dock):
    from qgis.core import QgsGeometryGeneratorSymbolLayer, QgsSimpleFillSymbolLayer
    from owen.simbologia.core import cim

    layer = make_layer("Polygon")
    dock.set_layer(layer)
    assert dock.tool_actions["effects"].isVisible()
    choose(dock, "single_symbol")
    dock.effects_panel.set_effects([{"type": "CIMGeometricEffectDonut", "width": 2}])
    dock.apply_effects(dock.effects_panel.effects())
    symbol = layer.renderer().symbol()
    wrapped = [symbol.symbolLayer(i) for i in range(symbol.symbolLayerCount()) if cim.is_plugin_effect(symbol.symbolLayer(i))]
    assert wrapped and "difference(" in wrapped[0].geometryExpression()
    dock.clear_effects()
    symbol = layer.renderer().symbol()
    assert not any(isinstance(symbol.symbolLayer(i), QgsGeometryGeneratorSymbolLayer) for i in range(symbol.symbolLayerCount()))
    assert any(isinstance(symbol.symbolLayer(i), QgsSimpleFillSymbolLayer) for i in range(symbol.symbolLayerCount()))


def test_import_polygon_fill_with_effects(qgis_app):
    from owen.simbologia.core import cim

    notes = []
    symbol = cim.convert_symbol(
        {"type": "CIMPolygonSymbol", "symbolLayers": [
            {"type": "CIMSolidFill", "enable": True, "color": {"type": "CIMRGBColor", "values": [255, 0, 0, 100]},
             "effects": [{"type": "CIMGeometricEffectBuffer", "size": -2}]}]}, notes)
    generator = symbol.symbolLayer(0)
    assert "buffer(" in generator.geometryExpression() and not notes
    cim.clear_line_effects(symbol)  # el efecto es parte del símbolo importado: el panel no lo quita
    assert "buffer(" in symbol.symbolLayer(0).geometryExpression()
