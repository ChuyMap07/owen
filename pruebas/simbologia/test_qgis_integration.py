"""Pruebas con QGIS real (se omiten si QGIS no está instalado)."""

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def symbol_colors(layer):
    """Color que el renderizador asigna a cada entidad, en orden de id."""
    from qgis.core import QgsExpressionContext, QgsExpressionContextUtils, QgsRenderContext

    renderer = layer.renderer().clone()
    context = QgsRenderContext()
    context.setExpressionContext(QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer)))
    renderer.startRender(context, layer.fields())
    result = {}
    for feature in layer.getFeatures():
        context.expressionContext().setFeature(feature)
        symbol = renderer.symbolForFeature(feature, context)
        result[feature["id"]] = symbol.color().name() if symbol else None
    renderer.stopRender(context)
    return result


# ---------------------------------------------------------------------------
# Compatibilidad
# ---------------------------------------------------------------------------

def test_compat_resolves_enums(qgis_app):
    from owen.simbologia import compat

    for name in ("Opacity", "Size", "Angle", "FillColor", "StrokeColor", "StrokeWidth", "Offset"):
        assert compat.symbol_layer_property(name) is not None
    with pytest.raises(AttributeError):
        compat.symbol_layer_property("NoExiste")
    assert compat.geometry_kind(make_layer("Point")) == "point"
    assert compat.geometry_kind(make_layer("LineString")) == "line"
    assert compat.geometry_kind(make_layer("Polygon")) == "polygon"


# ---------------------------------------------------------------------------
# Datos
# ---------------------------------------------------------------------------

def test_numeric_values_with_normalization(qgis_app):
    from owen.simbologia.core import data, expressions

    layer = make_layer()
    expr = expressions.normalized_expression("pob", False, expressions.NORMALIZE_FIELD, "area")
    assert data.numeric_values(layer, expr) == pytest.approx([5, 5, 6, 9, 10, 12, 20, 20])
    percent = data.numeric_values(layer, expressions.normalized_expression("pob", False, expressions.NORMALIZE_PERCENT))
    assert sum(percent) == pytest.approx(100)


def test_invalid_expression_reports_error(qgis_app):
    from owen.simbologia.core import data

    with pytest.raises(ValueError):
        data.numeric_values(make_layer(), '"pob" +')


def test_unique_value_counts_single_and_multi(qgis_app):
    from owen.simbologia.core import data

    layer = make_layer()
    items, has_nulls = data.unique_value_counts(layer, ["tipo"])
    assert dict(items) == {"A": 3, "B": 2, "C": 2, None: 1}
    assert has_nulls
    items, _ = data.unique_value_counts(layer, ["tipo", "zona"])
    assert dict(items)["A, norte"] == 2
    assert dict(items)["<Nulo>, sur"] == 1
    assert dict(items)["B, <Nulo>"] == 1


# ---------------------------------------------------------------------------
# Renderizadores
# ---------------------------------------------------------------------------

def test_unique_values_renderer_with_null_group_and_other(qgis_app):
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import renderers
    from owen.simbologia.core.expressions import NULL_LABEL, unique_values_expression

    layer = make_layer()
    base = renderers.default_symbol(layer)
    classes = [
        {"values": ["A", "B"], "symbol": renderers.colored(base, QColor("#ff0000")), "label": "A; B"},
        {"values": [NULL_LABEL], "symbol": renderers.colored(base, QColor("#0000ff")), "label": NULL_LABEL},
    ]
    other = (renderers.colored(base, QColor("#00ff00")), "otros")
    layer.setRenderer(renderers.build_unique_values(unique_values_expression(["tipo"], True), classes, other))
    colors = symbol_colors(layer)
    assert colors[1] == colors[2] == "#ff0000"  # A y B agrupados
    assert colors[4] == "#0000ff"  # el nulo tiene su propia clase
    assert colors[5] == colors[8] == "#00ff00"  # C cae en "todos los demás"


def test_graduated_symbols_polygon_uses_centroid_marker(qgis_app):
    from qgis.core import QgsCentroidFillSymbolLayer
    from owen.simbologia.core import renderers

    symbol = renderers.sized_symbol(renderers.default_marker(), "polygon", 6.0)
    assert isinstance(symbol.symbolLayer(symbol.symbolLayerCount() - 1), QgsCentroidFillSymbolLayer)
    assert renderers.size_marker_from(symbol).size() == 6.0
    assert renderers.background_from(symbol).symbolLayerCount() == 1


# ---------------------------------------------------------------------------
# Panel completo
# ---------------------------------------------------------------------------

@pytest.fixture
def dock(qgis_app):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    yield widget
    widget.deleteLater()


def choose(dock, renderer_id):
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData(renderer_id))
    dock.apply_timer.stop()
    dock.apply()


def test_dock_without_layer(dock):
    dock.set_layer(None)
    assert dock.empty_label.isVisibleTo(dock)


def test_dock_unique_values_flow(dock):
    layer = make_layer()
    dock.set_layer(layer)
    choose(dock, "unique_values")
    panel = dock.current_panel()
    assert layer.renderer().type() == "categorizedSymbol"
    assert [e["values"] for e in panel.entries] == [["A"], ["B"], ["C"], [None]]
    assert [e["count"] for e in panel.entries] == [3, 2, 2, 1]

    # Agrupar A y B
    panel.tree.topLevelItem(0).setSelected(True)
    panel.tree.topLevelItem(1).setSelected(True)
    panel._group_selected()
    dock.apply_timer.stop()
    dock.apply()
    colors = symbol_colors(layer)
    assert colors[1] == colors[2] == colors[3]
    assert panel.entries[0]["count"] == 5

    # Recarga desde la capa: debe reconstruir el mismo estado.
    dock.set_layer(None)
    dock.set_layer(layer)
    panel = dock.current_panel()
    assert panel.renderer_id == "unique_values"
    assert panel.entries[0]["values"] == ["A", "B"]
    assert panel.entries[0]["count"] == 5
    assert panel.entries[-1]["values"] == [None]


def test_dock_unique_values_too_many_keeps_all_features(dock, monkeypatch):
    """Con más valores que el máximo automático, el resto va a "todos los demás" y se avisa."""
    from owen.simbologia.ui import panel_unique

    monkeypatch.setattr(panel_unique, "MAX_AUTO_CLASSES", 2)
    layer = make_layer()
    dock.set_layer(layer)
    choose(dock, "unique_values")
    panel = dock.current_panel()
    assert len(panel.entries) == 2 and panel.other_check.isChecked()
    assert "2 valores más" in panel.summary.text()
    categories = layer.renderer().categories()
    assert len(categories) == 3 and categories[-1].value() in ("", None)  # "todos los demás valores"
    panel._add_all_values()
    assert len(panel.entries) == 4 and "más" not in panel.summary.text()


def test_dock_unique_values_multi_field(dock):
    layer = make_layer()
    dock.set_layer(layer)
    choose(dock, "unique_values")
    panel = dock.current_panel()
    panel._show_next_field()
    panel.extra_fields[0].setField("zona")  # dispara la reclasificación
    dock.apply_timer.stop()
    dock.apply()
    keys = [e["values"][0] for e in panel.entries]
    assert "A, norte" in keys and "<Nulo>, sur" in keys
    colors = symbol_colors(layer)
    assert colors[1] == colors[7]  # ambos "A, norte"
    assert None not in colors.values()


@pytest.mark.parametrize("method", ["natural_breaks", "equal_interval", "quantile", "geometric_interval", "standard_deviation", "defined_interval"])
def test_dock_graduated_colors_methods(dock, method):
    layer = make_layer()
    dock.set_layer(layer)
    choose(dock, "graduated_colors")
    panel = dock.current_panel()
    panel.field_widget.setField("pob")
    panel.method.setCurrentIndex(panel.method.findData(method))
    dock.apply_timer.stop()
    dock.apply()
    renderer = layer.renderer()
    assert renderer.type() == "graduatedSymbol"
    ranges = renderer.ranges()
    assert ranges[0].lowerValue() == 10
    assert ranges[-1].upperValue() >= 400
    assert None not in symbol_colors(layer).values()  # toda entidad tiene clase


def test_dock_graduated_normalization_and_manual_edit(dock):
    layer = make_layer()
    dock.set_layer(layer)
    choose(dock, "graduated_colors")
    panel = dock.current_panel()
    panel.field_widget.setField("pob")
    panel.normalization.setCurrentIndex(panel.normalization.findData("field|area"))
    panel.method.setCurrentIndex(panel.method.findData("equal_interval"))
    panel.classes.setValue(3)
    dock.apply_timer.stop()
    dock.apply()
    assert layer.renderer().classAttribute() == '"pob" / nullif("area", 0)'
    assert [r.upperValue() for r in layer.renderer().ranges()] == pytest.approx([10, 15, 20])

    # Editar el límite de la primera clase en la tabla → pasa a manual.
    panel.tree.topLevelItem(0).setText(1, "7")
    dock.apply_timer.stop()
    dock.apply()
    assert panel.method.currentData() == "manual"
    assert layer.renderer().ranges()[0].upperValue() == 7
    assert layer.renderer().ranges()[0].label() == "≤ 7.00"

    # Etiqueta personalizada y recarga: se conserva.
    panel.tree.topLevelItem(1).setText(2, "Media densidad")
    dock.apply_timer.stop()
    dock.apply()
    dock.set_layer(None)
    dock.set_layer(layer)
    panel = dock.current_panel()
    assert panel.labels[1] == "Media densidad"
    assert panel.normalization.currentData() == "field|area"
    assert panel.method.currentData() == "manual"


def test_dock_histogram_drag_switches_to_manual(dock):
    layer = make_layer()
    dock.set_layer(layer)
    choose(dock, "graduated_colors")
    panel = dock.current_panel()
    panel.field_widget.setField("pob")
    breaks = list(panel.classification.breaks)
    breaks[0] = breaks[0] + 1
    panel.histogram.breaksEdited.emit(breaks)
    dock.apply_timer.stop()
    dock.apply()
    assert panel.method.currentData() == "manual"
    assert layer.renderer().ranges()[0].upperValue() == breaks[0]


@pytest.mark.parametrize("geometry", ["Point", "LineString", "Polygon"])
def test_dock_graduated_symbols(dock, geometry):
    layer = make_layer(geometry)
    dock.set_layer(layer)
    choose(dock, "graduated_symbols")
    dock.apply_timer.stop()
    dock.apply()
    renderer = layer.renderer()
    assert renderer.type() == "graduatedSymbol"
    from owen.simbologia.ui.panel_graduated import _symbol_size

    kind = {"Point": "point", "LineString": "line", "Polygon": "polygon"}[geometry]
    sizes = [_symbol_size(r.symbol(), kind) for r in renderer.ranges()]
    assert sizes == sorted(sizes) and sizes[0] < sizes[-1]
    # Al recargar se reconoce como "Símbolos graduados", no como colores.
    dock.set_layer(None)
    dock.set_layer(layer)
    assert dock.current_panel().renderer_id == "graduated_symbols"


def test_dock_single_symbol_and_switching_keeps_template(dock):
    from qgis.PyQt.QtGui import QColor

    layer = make_layer("Polygon")
    dock.set_layer(layer)
    choose(dock, "single_symbol")
    panel = dock.current_panel()
    symbol = panel.symbol_button.symbol().clone()
    symbol.setColor(QColor("#123456"))
    panel.symbol_button.setSymbol(symbol)
    dock.apply_timer.stop()
    dock.apply()
    assert layer.renderer().symbol().color().name() == "#123456"


def test_dock_reloads_after_external_change(dock):
    from qgis.core import QgsSingleSymbolRenderer, QgsSymbol

    layer = make_layer()
    dock.set_layer(layer)
    choose(dock, "unique_values")
    layer.setRenderer(QgsSingleSymbolRenderer(QgsSymbol.defaultSymbol(layer.geometryType())))
    assert dock.current_panel().renderer_id == "single_symbol"


def test_dock_errors_are_reported_not_hidden(dock):
    layer = make_layer()
    dock.set_layer(layer)
    choose(dock, "graduated_colors")
    panel = dock.current_panel()
    panel.field_widget.setExpression('"pob" +')  # expresión inválida
    dock.apply_timer.stop()
    dock.apply()
    assert dock.message_bar.currentItem() is not None or "⚠" in panel.summary.text()
