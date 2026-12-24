"""Fase 2 en el panel completo: nuevos tipos de simbología y "Variar por atributo"."""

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
    assert dock.message_bar.currentItem() is None, dock.message_bar.currentItem().text()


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


@pytest.mark.parametrize("geometry", ["Point", "LineString", "Polygon"])
def test_proportional_roundtrip(dock, geometry):
    layer = make_layer(geometry)
    dock.set_layer(layer)
    panel = choose(dock, "proportional_symbols")
    assert layer.renderer().type() == "singleSymbol"
    assert panel.source.data_range() == (10, 400)
    panel.scale.setCurrentIndex(panel.scale.findData("flannery"))
    panel.max_size.setValue(20)
    apply_now(dock)
    panel = reload(dock, layer)
    assert panel.renderer_id == "proportional_symbols"
    assert panel.scale.currentData() == "flannery"
    assert panel.max_size.value() == 20
    assert panel.source.source() == ("pob", False)


def test_unclassed_roundtrip_with_custom_range(dock):
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, "unclassed_colors")
    panel.source.set_range(0, 100)
    panel.stops.setValue(3)
    apply_now(dock)
    labels = [r.label() for r in layer.renderer().ranges()]
    assert labels == ["0.00", "50.00", "100.00"]
    panel = reload(dock, layer)
    assert panel.renderer_id == "unclassed_colors"
    assert panel.source.data_range() == (0, 100)
    assert panel.stops.value() == 3


def test_bivariate_roundtrip(dock):
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, "bivariate_colors")
    assert panel.x_source.source()[0] == "pob" and panel.y_source.source()[0] == "area"
    assert len(layer.renderer().categories()) == 9
    assert sum(panel.grid.counts.values()) == 8
    panel.grid_size.setCurrentIndex(panel.grid_size.findData(2))
    apply_now(dock)
    assert len(layer.renderer().categories()) == 4
    panel = reload(dock, layer)
    assert panel.renderer_id == "bivariate_colors"
    assert panel.grid_size.currentData() == 2


def test_dot_density_only_for_polygons(dock):
    points = make_layer("Point")
    dock.set_layer(points)
    index = dock.renderer_combo.findData("dot_density")
    assert not dock.renderer_combo.model().item(index).isEnabled()

    polygons = make_layer("Polygon")
    dock.set_layer(polygons)
    assert dock.renderer_combo.model().item(index).isEnabled()
    panel = choose(dock, "dot_density")
    assert polygons.renderer().type() == "RuleRenderer"
    panel.field_list.field_widget.setField("area")
    panel.field_list.add_current()
    apply_now(dock)
    assert len(polygons.renderer().rootRule().children()) == 3
    panel = reload(dock, polygons)
    assert panel.renderer_id == "dot_density"
    assert [f["field"] for f in panel.fields] == ["pob", "area"]


def test_vary_transparency_on_unique_values_and_turn_off(dock):
    from owen.simbologia import compat

    layer = make_layer("Polygon")
    dock.set_layer(layer)
    choose(dock, "unique_values")
    vary = dock.vary_panel
    vary.groups["transparency"].setChecked(True)
    apply_now(dock)
    opacity_key = compat.symbol_property("Opacity")
    categories = layer.renderer().categories()
    assert all(c.symbol().dataDefinedProperties().property(opacity_key).isActive() for c in categories)
    assert config(layer)["variations"]["transparency"]["source"] == "pob"

    # Recargar conserva la variación; desactivarla la quita de los símbolos.
    reload(dock, layer)
    assert dock.vary_panel.groups["transparency"].isChecked()
    dock.vary_panel.groups["transparency"].setChecked(False)
    apply_now(dock)
    categories = layer.renderer().categories()
    assert not any(c.symbol().dataDefinedProperties().property(opacity_key).isActive() for c in categories)
    assert config(layer)["variations"] == {}


def test_vary_all_on_points(dock):
    from owen.simbologia import compat

    layer = make_layer("Point")
    dock.set_layer(layer)
    choose(dock, "single_symbol")
    vary = dock.vary_panel
    for key in ("transparency", "size", "rotation", "color", "offset"):
        assert vary.groups[key].isEnabled(), key
        vary.groups[key].setChecked(True)
    vary.offset_x.setExpression("1.5")
    vary.offset_y.setField("area")
    apply_now(dock)
    variations = config(layer)["variations"]
    assert set(variations) == {"transparency", "size", "rotation", "color", "offset"}
    layer_symbol = layer.renderer().symbol().symbolLayer(0)
    props = layer_symbol.dataDefinedProperties()
    for name in ("Size", "Angle", "FillColor", "Offset"):
        assert props.property(compat.symbol_layer_property(name)).isActive(), name
    assert props.property(compat.symbol_layer_property("Offset")).expressionString() == 'array(coalesce((1.5), 0), coalesce(("area"), 0))'

    # Al cambiar de simbología primaria se conservan las variaciones.
    choose(dock, "unique_values")
    for category in layer.renderer().categories():
        assert category.symbol().symbolLayer(0).dataDefinedProperties().property(compat.symbol_layer_property("Angle")).isActive()


def test_vary_blocked_by_primary(dock):
    layer = make_layer("Point")
    dock.set_layer(layer)
    choose(dock, "proportional_symbols")
    assert not dock.vary_panel.groups["size"].isEnabled()
    assert dock.vary_panel.groups["transparency"].isEnabled()
    choose(dock, "unclassed_colors")
    assert not dock.vary_panel.groups["color"].isEnabled()
    assert dock.vary_panel.groups["size"].isEnabled()


def test_rotation_only_for_points(dock):
    dock.set_layer(make_layer("Polygon"))
    choose(dock, "single_symbol")
    assert not dock.vary_panel.groups["rotation"].isEnabled()


def test_vary_with_proportional_keeps_primary_size(dock):
    layer = make_layer("Point")
    dock.set_layer(layer)
    choose(dock, "proportional_symbols")
    dock.vary_panel.groups["transparency"].setChecked(True)
    apply_now(dock)
    reload(dock, layer)
    apply_now(dock)
    size = layer.renderer().symbol().dataDefinedSize()
    assert size.isActive() and size.transformer() is not None


def test_invalid_range_is_reported(dock):
    layer = make_layer("Point")
    dock.set_layer(layer)
    choose(dock, "single_symbol")
    vary = dock.vary_panel
    vary.groups["size"].setChecked(True)
    vary.size.set_range(5, 5)
    dock.apply_timer.stop()
    dock.apply()
    assert dock.message_bar.currentItem() is not None


@pytest.mark.parametrize("target", ["unclassed_colors", "bivariate_colors", "unique_values", "graduated_colors", "single_symbol"])
def test_switching_from_proportional_polygons_drops_centroid_marker(dock, target):
    from qgis.core import QgsCentroidFillSymbolLayer

    layer = make_layer("Polygon")
    dock.set_layer(layer)
    choose(dock, "proportional_symbols")
    choose(dock, target)
    renderer = layer.renderer()
    symbols = [renderer.symbol()] if hasattr(renderer, "symbol") else [s for s in renderer.symbols(__import__("qgis.core", fromlist=["QgsRenderContext"]).QgsRenderContext())]
    for symbol in symbols:
        kinds = [type(symbol.symbolLayer(i)) for i in range(symbol.symbolLayerCount())]
        assert QgsCentroidFillSymbolLayer not in kinds, target
