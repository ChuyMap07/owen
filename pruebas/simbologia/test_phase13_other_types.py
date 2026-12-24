"""Demás tipos: proporcional, sin clasificar, bivariado, densidad de puntos, gráficos y mapa de calor."""

import json

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

RED, BLUE = [255, 0, 0, 100], [0, 0, 255, 100]


def rgb(values):
    return {"type": "CIMRGBColor", "values": values}


def fill_ref(color=RED):
    return {"type": "CIMSymbolReference", "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [
        {"type": "CIMSolidFill", "enable": True, "color": rgb(color)}]}}


def marker_ref(size=6):
    return {"type": "CIMSymbolReference", "symbol": {"type": "CIMPointSymbol", "symbolLayers": [
        {"type": "CIMVectorMarker", "enable": True, "size": size, "frame": {"xmin": -5, "ymin": -5, "xmax": 5, "ymax": 5},
         "markerGraphics": [{"type": "CIMMarkerGraphic", "geometry": {"rings": [[[-5, -5], [5, -5], [5, 5], [-5, 5], [-5, -5]]]},
                             "symbol": fill_ref()["symbol"]}]}]}}


RAMP = {"type": "CIMLinearContinuousColorRamp", "fromColor": rgb([255, 255, 0, 100]), "toColor": rgb(RED)}


def info(field, title=None):
    result = {"type": "CIMExpressionInfo", "expression": f"$feature.{field}", "returnType": "Default"}
    return dict(result, title=title) if title else result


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


def choose(dock, layer, renderer_id):
    dock.set_layer(layer)
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData(renderer_id))
    apply_now(dock)
    return dock.current_panel()


def reload(dock, layer):
    dock.set_layer(None)
    dock.set_layer(layer)
    return dock.current_panel()


def saved(layer):
    from owen.simbologia.core.state import load_config

    return {k: v for k, v in load_config(layer).items() if k != "version"}


def import_and_rebuild(dock, layer, tmp_path, renderer):
    """Aplica un .lyrx y comprueba que el panel reconstruye lo mismo (nada se pierde al tocar otra opción)."""
    path = tmp_path / "capa.lyrx"
    path.write_text(json.dumps({"layerDefinitions": [{"type": "CIMFeatureLayer", "renderer": renderer}]}))
    dock.set_layer(layer)
    assert dock.apply_lyrx(str(path)), dock.message_bar.currentItem().text()
    imported = saved(layer)
    panel = dock.current_panel()
    assert panel.renderer_id == imported["renderer"]
    dock.message_bar.clearWidgets()
    apply_now(dock)
    rebuilt = saved(layer)
    for key, value in imported.items():
        if key not in ("fields", "ramp"):
            expected = pytest.approx(value, abs=0.01) if isinstance(value, float) else value
            assert rebuilt[key] == expected, key
    return panel, imported


def evaluate(expression, layer, feature, **variables):
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextScope, QgsExpressionContextUtils

    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    scope = QgsExpressionContextScope()
    for name, value in variables.items():
        scope.setVariable(name, value)
    context.appendScope(scope)
    context.setFeature(feature)
    parsed = QgsExpression(expression)
    result = parsed.evaluate(context)
    assert not parsed.hasParserError() and not parsed.hasEvalError(), parsed.parserErrorString() + parsed.evalErrorString()
    return result


# -- variar por atributo ---------------------------------------------------------------

def test_vary_normalization_and_outline_target(dock):
    from owen.simbologia import compat

    layer = make_layer("Polygon")
    choose(dock, layer, "single_symbol")
    vary = dock.vary_panel
    vary.groups["color"].setChecked(True)
    vary.color.normalization.setCurrentIndex(vary.color.normalization.findData("field|area"))
    vary.color_target.setCurrentIndex(vary.color_target.findData("Outline"))
    apply_now(dock)
    assert vary.color.data_range() == (5, 20)  # pob / area
    props = layer.renderer().symbol().symbolLayer(0).dataDefinedProperties()
    stroke = props.property(compat.symbol_layer_property("StrokeColor"))
    assert stroke.isActive() and 'nullif("area", 0)' in stroke.expressionString()
    assert not props.property(compat.symbol_layer_property("FillColor")).isActive()
    reload(dock, layer)
    assert vary.color.normalization_choice() == ("field", "area") and vary.color_target.currentData() == "Outline"
    vary.groups["color"].setChecked(False)
    apply_now(dock)
    props = layer.renderer().symbol().symbolLayer(0).dataDefinedProperties()
    assert not props.property(compat.symbol_layer_property("StrokeColor")).isActive()


def test_visual_variables_spec_names_random_and_steps(qgis_app):
    from owen.simbologia.core.visual_variables import variations_from_cim

    layer, notes = make_layer("Point"), []
    result = variations_from_cim([
        {"type": "CIMSizeVisualVariable", "variableType": "Random", "randomMin": 2, "randomMax": 9},
        {"type": "CIMColorVisualVariable", "valueExpressionInfo": info("pob"), "normalizationType": "PercentOfTotal", "colorRamp": RAMP},
        {"type": "CIMTransparencyVisualVariable", "field": "pob", "dataValues": [10, 400], "transparencyValues": [20, 80]},
        {"type": "CIMRotationVisualVariable", "visualVariableInfoZ": {"visualVariableInfoType": "Random", "randomMin": 0, "randomMax": 360}},
    ], layer, "point", notes)
    assert notes == []
    assert result["color"]["normalization"] == ["percent_of_total", None]
    assert result["color"]["data_max"] == pytest.approx(400 / 905 * 100)
    assert [result["transparency"][k] for k in ("data_min", "data_max", "out_min", "out_max")] == [10, 400, 20, 80]
    for key, low, high in (("size", 2, 9), ("rotation", 0, 360)):
        values = [evaluate(result[key]["source"], layer, f) for f in layer.getFeatures()]
        assert all(low <= v <= high for v in values) and len(set(values)) > 1
        assert values == [evaluate(result[key]["source"], layer, f) for f in layer.getFeatures()]  # siempre igual


# -- proporcionales -----------------------------------------------------------------------

@pytest.mark.parametrize("geometry", ["Point", "LineString", "Polygon"])
def test_proportional_outside_symbol_and_unbounded(dock, geometry):
    layer = make_layer(geometry)
    panel = choose(dock, layer, "proportional_symbols")
    panel.source.set_range(20, 200)
    panel.min_size.setValue(1)
    panel.unbounded.setChecked(True)
    panel.outside.check.setChecked(True)
    panel.outside.label.setText("Sin dato")
    apply_now(dock)
    renderer = layer.renderer()
    categories = renderer.categories()
    assert [c.label() for c in categories] == ["Dentro del rango", "Sin dato"]
    classes = [evaluate(renderer.classAttribute(), layer, f) for f in layer.getFeatures()]
    assert classes == [0, 1, 1, 1, 1, 1, 1, 0]  # 10 y 400 quedan fuera de 20–200
    symbol = categories[0].symbol()
    if geometry == "Polygon":
        symbol = symbol.symbolLayer(symbol.symbolLayerCount() - 1).subSymbol()
    prop = symbol.dataDefinedWidth() if geometry == "LineString" else symbol.dataDefinedSize()
    transformer = prop.transformer()
    assert transformer.size(20) == pytest.approx(1) and transformer.size(200) == pytest.approx(10)  # escala lineal
    panel = reload(dock, layer)
    assert panel.renderer_id == "proportional_symbols" and panel.unbounded.isChecked()
    assert panel.outside.value()[1] == "Sin dato" and panel.max_size.isEnabled() is False
    apply_now(dock)
    assert len(layer.renderer().categories()) == 2
    panel.outside.check.setChecked(False)
    apply_now(dock)
    assert layer.renderer().type() == "singleSymbol"


def test_categorized_layers_still_open_in_unique_values(dock):
    """Proporcionales también puede dar categorías: eso no debe robarle las capas a Valores únicos."""
    layer = make_layer("Point")
    panel = choose(dock, layer, "proportional_symbols")
    panel.outside.check.setChecked(True)
    apply_now(dock)
    assert layer.renderer().type() == "categorizedSymbol"
    choose(dock, layer, "unique_values")
    assert reload(dock, layer).renderer_id == "unique_values"
    # Sin configuración del plugin (capa hecha a mano en QGIS) también.
    from owen.simbologia.core.state import clear_config

    clear_config(layer)
    assert reload(dock, layer).renderer_id == "unique_values"


def test_unbounded_needs_positive_minimum(qgis_app):
    from owen.simbologia.core import advanced

    with pytest.raises(ValueError, match="mayor que cero"):
        advanced.unbounded_max_size(0, 100, 2)


def test_proportional_real_units(dock, tmp_path):
    from qgis.core import QgsUnitTypes

    layer = make_layer("Point")
    panel, config = import_and_rebuild(dock, layer, tmp_path, {
        "type": "CIMProportionalRenderer", "field": "pob", "minDataValue": 10, "maxDataValue": 400, "minSymbol": marker_ref(),
        "unitSymbolization": {"valueRepresentation": "Area", "valueUnit": {"uwkid": 9036}, "symbolShape": "Circle"}})
    assert (config["unit"], config["representation"]) == ("km", "Area")
    symbol = layer.renderer().symbol()
    assert QgsUnitTypes.encodeUnit(symbol.sizeUnit()) == "RenderMetersInMapUnits"
    first = next(layer.getFeatures())
    size = evaluate(symbol.dataDefinedSize().expressionString(), layer, first)
    assert size == pytest.approx(2 * (10 / 3.141592653589793) ** 0.5 * 1000)  # diámetro de un círculo de 10 km²
    assert not panel.min_size.isEnabled()


def test_proportional_lyrx_keeps_outside_and_legend(dock, tmp_path):
    layer = make_layer("Point")
    panel, config = import_and_rebuild(dock, layer, tmp_path, {
        "type": "CIMProportionalRenderer", "field": "pob", "minDataValue": 10, "maxDataValue": 400, "minSymbol": marker_ref(2),
        "legendSymbolCount": 3, "useDefaultSymbol": True, "defaultSymbol": marker_ref(), "defaultLabel": "Otro"})
    assert config["unbounded"] and config["scale"] == "area" and panel.outside.value()[1] == "Otro"
    legend = layer.renderer().dataDefinedSizeLegend()
    assert [c.label for c in legend.classes()] == ["10", "205", "400"]


# -- sin clasificar ----------------------------------------------------------------------

def test_unclassed_lyrx_outline_and_outside(dock, tmp_path):
    from owen.simbologia import compat

    layer = make_layer("Polygon")
    panel, config = import_and_rebuild(dock, layer, tmp_path, {
        "type": "CIMClassBreaksRenderer", "classBreakType": "UnclassedColor", "field": "pob",
        "breaks": [{"upperBound": 400, "symbol": fill_ref()}], "useDefaultSymbol": True, "defaultSymbol": fill_ref(BLUE),
        "visualVariables": [{"type": "CIMColorVisualVariable", "valueExpressionInfo": info("pob"), "minValue": 20, "maxValue": 200,
                             "colorRamp": RAMP, "polygonSymbolColorTarget": "Outline"}]})
    assert config["renderer"] == "unclassed_colors" and "variations" not in config
    assert panel.source.data_range() == (20, 200) and panel.color_target.currentData() == "Outline"
    renderer = layer.renderer()
    ranges = renderer.ranges()
    assert len(ranges) == 6 and ranges[5].symbol().color().name() == "#0000ff"
    key = compat.symbol_layer_property("StrokeColor")
    assert ranges[0].symbol().symbolLayer(0).dataDefinedProperties().property(key).isActive()
    assert not ranges[5].symbol().symbolLayer(0).dataDefinedProperties().property(key).isActive()
    values = [evaluate(renderer.classAttribute(), layer, f) for f in layer.getFeatures()]
    inside = [any(r.lowerValue() <= v <= r.upperValue() for r in ranges[:5]) for v in values]
    assert inside == [False, True, True, True, True, True, True, False]


# -- bivariado ----------------------------------------------------------------------------

def bivariate_cim(values):
    classes = [{"values": [{"fieldValues": [value]}], "symbol": fill_ref([10 * i, 0, 0, 100]), "label": value} for i, value in enumerate(values)]
    return {"type": "CIMUniqueValueRenderer", "groups": [{"classes": classes}], "authoringInfo": {
        "type": "CIMBivariateRendererAuthoringInfo", "gridSize": "TwoByTwo", "templateSymbol": fill_ref(), "fieldInfos": [
            {"field": "pob", "upperBounds": [45, 400], "defaultLabel": "Población"}, {"field": "area", "upperBounds": [5, 20]}]}}


def test_bivariate_lyrx_colors_and_breaks(dock, tmp_path):
    layer = make_layer("Polygon")
    panel, config = import_and_rebuild(dock, layer, tmp_path, bivariate_cim(["LL", "HL", "LH", "HH"]))
    assert config["colors"] == {"0-0": "#000000", "1-0": "#0a0000", "0-1": "#140000", "1-1": "#1e0000"}
    colors = {c.value(): c.symbol().color().name() for c in layer.renderer().categories()}
    assert colors == {"1-1": "#000000", "2-1": "#0a0000", "1-2": "#140000", "2-2": "#1e0000"}
    assert panel.x_breaks.text() == "45; 400" and panel.method.currentData() == "manual"
    assert any("Población alto" in c.label() for c in layer.renderer().categories())


def test_bivariate_lyrx_unknown_classes_are_reported(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import

    path = tmp_path / "b.lyrx"
    path.write_text(json.dumps({"layerDefinitions": [{"renderer": bivariate_cim(["a", "b", "c", "d"])}]}))
    _, config, notes = arcgis_import.renderer_from_lyrx(str(path), make_layer("Polygon"))
    assert config["colors"] == {} and any("bivariantes" in note for note in notes)


def test_bivariate_custom_colors_breaks_and_nulls(dock):
    from qgis.PyQt.QtCore import QPoint

    rows = [(1, "A", "n", 10, 2), (2, "A", "n", 100, 4), (3, "A", "n", None, 5), (4, "A", "n", 400, 20)]
    layer = make_layer("Polygon", rows)
    panel = choose(dock, layer, "bivariate_colors")
    panel.grid_size.setCurrentIndex(panel.grid_size.findData(2))
    panel.x_breaks.setText("50; 400")
    panel._on_breaks_typed()
    panel._on_breaks_edited()
    panel.set_cell_color(1, 1, "#123456")
    panel.outside.check.setChecked(True)
    apply_now(dock)
    renderer = layer.renderer()
    colors = {c.value(): c.symbol().color().name() for c in renderer.categories()}
    assert colors["2-2"] == "#123456" and "" in colors
    assert [evaluate(renderer.classAttribute(), layer, f) for f in layer.getFeatures()][2] not in ("1-1", "1-2", "2-1", "2-2")
    panel = reload(dock, layer)
    assert panel.method.currentData() == "manual" and panel.x_breaks.text() == "50; 400"
    assert panel.custom_colors == {(1, 1): "#123456"} and panel.outside.value()[1] == "<sin datos>"
    panel.grid.resize(300, 190)
    left, top, side = panel.grid._geometry()
    corner = QPoint(int(left + side - 5), int(top + 5))
    assert panel.grid.cell_at(corner.x(), corner.y()) == (1, 1) and panel.grid.cell_at(0, 0) is None
    panel.scheme.setCurrentIndex(1)  # otro esquema descarta los colores propios
    assert panel.custom_colors == {}


def test_bivariate_bad_breaks_reported(qgis_app):
    from owen.simbologia.ui.panel_advanced import parse_breaks

    assert parse_breaks("30; 120.5 400") == [30, 120.5, 400]
    for text in ("3; 2", "a; b"):
        with pytest.raises(ValueError):
            parse_breaks(text)


# -- densidad de puntos -------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["size", "value", "both"])
def test_density_keeps_ink_when_zooming(qgis_app, mode):
    """Tinta = cantidad × tamaño²; al acercar al doble, el polígono ocupa 4 veces más y la tinta también."""
    from owen.simbologia import compat
    from owen.simbologia.core import advanced

    rows = [(1, "A", "n", 40000, 2)]
    layer = make_layer("Polygon", rows)
    dots = advanced.dot_layer("pob", "#ff0000", 10, 1.0, 1, density=mode, reference_scale=10000)
    count = dots.dataDefinedProperties().property(compat.symbol_layer_property("PointCount")).expressionString()
    size = dots.subSymbol().dataDefinedSize().expressionString() if mode != "value" else "1.0"
    feature = next(layer.getFeatures())

    def ink(scale):
        return evaluate(count, layer, feature, map_scale=scale) * evaluate(size, layer, feature, map_scale=scale) ** 2

    assert ink(10000) == pytest.approx(4000) and ink(5000) == pytest.approx(16000, rel=1e-3)


def test_dot_count_is_bounded(qgis_app):
    from owen.simbologia import compat
    from owen.simbologia.core import advanced

    layer = make_layer("Polygon", [(1, "A", "n", 1e9, -5)])
    feature = next(layer.getFeatures())
    for field, expected in (("pob", advanced.MAX_DOTS), ("area", 0)):
        dots = advanced.dot_layer(field, "#000000", 1, 1, 1)
        properties = dots.dataDefinedProperties()
        prop = properties.property(compat.symbol_layer_property("PointCount"))
        assert evaluate(prop.expressionString(), layer, feature) == expected


def test_dot_density_lyrx_expressions_labels_and_scale(dock, tmp_path):
    layer = make_layer("Polygon")
    panel, config = import_and_rebuild(dock, layer, tmp_path, {
        "type": "CIMDotDensityRenderer", "dotValue": 5, "dotSize": 2, "colorRamp": RAMP, "randomSeed": 77,
        "valueExpressionInfos": [info("pob"), {"expression": "$feature.area * 2"}], "fieldLabels": ["Población", "Doble"],
        "symbolLabel": "punto", "unitLabel": "personas", "maintainDensity": True, "referenceScale": 25000})
    assert [f["field"] for f in panel.fields] == ["pob", '"area" * 2'] and panel.fields[1]["is_expression"]
    assert (config["density"], config["reference_scale"], config["seed"]) == ("size", 25000, 77)
    labels = [rule.label() for rule in layer.renderer().rootRule().children()]
    assert labels[1:] == ["Población (1 punto = 5 personas)", "Doble (1 punto = 5 personas)"]


def test_field_list_edit_order_and_ramp(dock):
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsGradientColorRamp

    layer = make_layer("Polygon")
    panel = choose(dock, layer, "charts")
    widget = panel.field_list
    widget.tree.topLevelItem(1).setText(2, "Superficie")
    assert widget.items[1]["label"] == "Superficie"
    widget.tree.setCurrentItem(widget.tree.topLevelItem(1))
    widget.move_selected(-1)
    assert [f["field"] for f in panel.fields] == ["area", "pob"]
    widget.ramp_button.setColorRamp(QgsGradientColorRamp(QColor("#ff0000"), QColor("#0000ff")))
    assert [f["color"] for f in panel.fields] == ["#ff0000", "#0000ff"]
    widget.field_widget.setExpression('"pob" / 2')
    widget.add_current()
    apply_now(dock)
    settings = layer.diagramRenderer().diagramSettings()[0]
    assert list(settings.categoryLabels) == ["Superficie", "pob", '"pob" / 2']
    assert list(settings.categoryAttributes) == ['"area"', '"pob"', '("pob" / 2)']


def test_field_list_rows_choose_and_add_fields(dock):
    """El campo se cambia en su fila y la última, vacía, agrega otro."""
    from qgis.PyQt.QtCore import QCoreApplication

    layer = make_layer("Polygon")
    panel = choose(dock, layer, "charts")
    widget = panel.field_list
    widget.set_items([{"field": "pob", "color": "#111111", "label": "Población"}])
    assert widget.tree.topLevelItemCount() == 2 and not widget.field_widget.currentField()[0]
    row = widget.tree.topLevelItem(0)
    widget.tree.itemWidget(row, 1).setField("area")
    assert widget.items == [{"field": "area", "color": "#111111", "is_expression": False}] and row.text(2) == "area"
    widget.field_widget.setField("area")  # repetido: no se agrega
    QCoreApplication.processEvents()
    assert len(widget.items) == 1
    widget.field_widget.setField("pob")
    QCoreApplication.processEvents()
    assert [item["field"] for item in widget.items] == ["area", "pob"] and widget.tree.topLevelItemCount() == 3
    widget.tree.setCurrentItem(widget.tree.topLevelItem(2))
    widget.remove_selected()  # la fila vacía no se quita
    assert len(widget.items) == 2
    widget.reverse()
    assert [item["field"] for item in widget.items] == ["pob", "area"]


def test_chart_sections_and_tabs_like_arcgis(dock):
    from owen.simbologia.core import advanced

    layer = make_layer("Polygon")
    panel = choose(dock, layer, "charts")
    assert not dock.tabs.isTabVisible(dock.VARY_TAB) and not dock.tabs.isTabVisible(dock.LEVELS_TAB)
    panel.chart_type.setCurrentIndex(panel.chart_type.findData(advanced.CHART_BAR))
    assert panel.size_mode_row.isHidden() and not panel.axis_row.isHidden() and panel.start_row.isHidden()
    assert panel.size_row.label.text() == "Longitud máxima"
    panel.chart_type.setCurrentIndex(panel.chart_type.findData(advanced.CHART_STACKED))
    assert panel.size_mode_row.label.text() == "Tipo de longitud" and panel.axis_row.isHidden()
    panel.show_outline.setChecked(False)
    apply_now(dock)
    settings = layer.diagramRenderer().diagramSettings()[0]
    assert panel.outline_width.value() == 0 and settings.penColor.alpha() == 0
    choose(dock, layer, "single_symbol")
    assert dock.tabs.isTabVisible(dock.VARY_TAB) and dock.tabs.isTabVisible(dock.LEVELS_TAB)


# -- gráficos -----------------------------------------------------------------------------

def pie(**options):
    return {"type": "CIMChartRenderer", "fieldNames": ["pob", "area"], "fieldLabels": ["Población", "Área"], "colorRamp": RAMP,
            "baseSymbol": fill_ref(), "preventChartOverlap": True, "proportionalPieSizeOptions": options or None,
            "chartSymbol": {"symbol": {"type": "CIMPointSymbol", "symbolLayers": [
                {"type": "CIMPieChartMarker", "size": 30, "clockwise": True, "showOutline": False}]}}}


@pytest.mark.parametrize("flannery, exponent", [(False, 0.5), (True, 0.57)])
def test_pie_size_by_field_without_maximum(dock, tmp_path, flannery, exponent):
    layer = make_layer("Polygon")
    panel, config = import_and_rebuild(dock, layer, tmp_path, pie(
        proportionalFieldName="pob", minimumSize=10, minimumValue=10, flanneryCompensation=flannery))
    assert panel.size_mode.currentData() == "field" and panel.size_field.currentField()[0] == "pob" and config["unbounded"]
    renderer = layer.diagramRenderer()
    # Tamaño en milímetros: 10 pt en el valor 10 y (400/10)^exponente veces más en 400.
    assert renderer.upperSize().width() == pytest.approx(10 * 0.352778 * 40 ** exponent, rel=1e-3)  # el panel redondea a 0.01 mm
    assert not layer.diagramLayerSettings().showAllDiagrams()
    settings = renderer.diagramSettings()[0]
    assert settings.scaleByArea is (not flannery) and settings.penColor.alpha() == 0
    direction = getattr(type(settings), "Direction", type(settings))
    assert settings.direction() == direction.Clockwise


def test_pie_size_by_sum_and_reset_range(dock, tmp_path):
    layer = make_layer("Polygon")
    panel, config = import_and_rebuild(dock, layer, tmp_path, pie(
        proportionalBySum=True, minimumSize=10, minimumValue=12, maximumSize=40, maximumValue=420))
    assert panel.size_mode.currentData() == "sum" and config["size_range"] == [12, 420]
    assert layer.diagramRenderer().lowerValue() == 12 and layer.diagramRenderer().upperValue() == 420
    panel.size_mode.setCurrentIndex(panel.size_mode.findData("field"))
    assert panel.data_range is None  # con otro campo, el rango sale de los datos
    apply_now(dock)
    assert layer.diagramRenderer().upperValue() == 400


def test_bar_chart_lyrx_orientation_and_axes(dock, tmp_path):
    layer = make_layer("Polygon")
    renderer = pie()
    renderer["chartSymbol"]["symbol"]["symbolLayers"] = [
        {"type": "CIMBarChartMarker", "size": 30, "verticalBars": False, "showAxes": True, "width": 5, "spacing": 2}]
    _, config = import_and_rebuild(dock, layer, tmp_path, renderer)
    settings = layer.diagramRenderer().diagramSettings()[0]
    assert settings.barWidth == pytest.approx(1.76) and settings.spacing() == pytest.approx(0.71) and settings.showAxis()
    assert config["horizontal"] is True


# -- mapa de calor -------------------------------------------------------------------------

def test_heatmap_reference_scale(dock, tmp_path):
    from qgis.core import QgsUnitTypes

    layer = make_layer("Point")
    panel, _ = import_and_rebuild(dock, layer, tmp_path, {
        "type": "CIMHeatMapRenderer", "colorScheme": RAMP, "searchRadius": 20, "referenceScale": 50000, "minLabel": "Poco", "maxLabel": "Mucho"})
    renderer = layer.renderer()
    assert QgsUnitTypes.encodeUnit(renderer.radiusUnit()) == "RenderMetersInMapUnits"
    assert renderer.radius() == pytest.approx(20 * 0.352778 / 1000 * 50000, rel=0.01)
    assert panel.fixed_radius.isChecked() and panel.min_label.text() == "Poco"
    panel.fixed_radius.setChecked(False)
    apply_now(dock)
    assert layer.renderer().radius() == pytest.approx(7.06, abs=0.1)


# -- ancho del panel y dibujo ---------------------------------------------------------------

@pytest.mark.parametrize("renderer_id", ["proportional_symbols", "unclassed_colors", "bivariate_colors", "dot_density", "charts"])
def test_panels_fit_and_render(dock, renderer_id):
    from qgis.PyQt.QtCore import QSize
    from qgis.core import QgsMapRendererParallelJob, QgsMapSettings

    layer = make_layer("Polygon")
    panel = choose(dock, layer, renderer_id)
    assert panel.minimumSizeHint().width() <= 380
    if hasattr(panel, "outside"):
        panel.outside.check.setChecked(True)
        assert panel.minimumSizeHint().width() <= 380
    if renderer_id == "charts":
        for key in ("bar", "stacked", "pie"):
            panel.chart_type.setCurrentIndex(panel.chart_type.findData(key))
            assert panel.minimumSizeHint().width() <= 380
    if renderer_id == "dot_density":
        panel.density.setCurrentIndex(panel.density.findData("both"))
        assert panel.minimumSizeHint().width() <= 380
    apply_now(dock)
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setExtent(layer.extent())
    settings.setOutputSize(QSize(200, 100))
    job = QgsMapRendererParallelJob(settings)
    job.start()
    job.waitForFinished()
    image = job.renderedImage()
    assert len({image.pixel(x, y) for x in range(0, 200, 3) for y in range(0, 100, 3)}) > 1


def ink_share(layer, renderer, width):
    """Fracción de píxeles rojos al dibujar la capa a ``width`` píxeles (más ancho = más cerca)."""
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsExpressionContext, QgsExpressionContextUtils, QgsMapRendererSequentialJob, QgsMapSettings

    layer.setRenderer(renderer)
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setExtent(layer.extent())
    settings.setOutputSize(QSize(width, width))
    context = QgsExpressionContext()  # como hace el lienzo de QGIS: aquí vive @map_scale
    context.appendScope(QgsExpressionContextUtils.mapSettingsScope(settings))
    settings.setExpressionContext(context)
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    image = job.renderedImage()
    reds = sum(1 for x in range(0, width, 2) for y in range(0, width, 2)
               if QColor(image.pixel(x, y)).red() > 200 and QColor(image.pixel(x, y)).green() < 80)
    return reds / (width / 2) ** 2, settings.scale()


@pytest.mark.parametrize("mode, constant", [("fixed", False), ("size", True), ("value", True), ("both", True)])
def test_density_drawn_on_the_map(qgis_app, mode, constant):
    from qgis.core import QgsFillSymbol
    from owen.simbologia.core import advanced

    layer = make_layer("Polygon", [(1, "A", "n", 300, 2)])
    background = QgsFillSymbol.createSimple({"color": "#ffffff", "outline_style": "no"})

    def renderer(scale):
        return advanced.build_dot_density([{"field": "pob", "color": "#ff0000"}], 1, 1.5, background, density=mode, reference_scale=scale)

    _, scale = ink_share(layer, renderer(1), 200)
    far, _ = ink_share(layer, renderer(scale), 200)
    near, _ = ink_share(layer, renderer(scale), 400)
    assert far > 0.05, far
    assert (abs(near - far) < 0.25 * far) if constant else (near < 0.6 * far), (far, near)


# -- máscara de la densidad de puntos -----------------------------------------------------

@pytest.fixture
def lake(qgis_app):
    """Capa de máscara: la mitad izquierda del polígono de prueba (x de 0 a 0.45)."""
    from qgis.core import QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer

    mask = QgsVectorLayer("Polygon?crs=EPSG:4326", "Lagos", "memory")
    feature = QgsFeature(mask.fields())
    feature.setGeometry(QgsGeometry.fromWkt("POLYGON((-1 -1, 0.45 -1, 0.45 2, -1 2, -1 -1))"))
    mask.dataProvider().addFeatures([feature])
    mask.updateExtents()
    QgsProject.instance().addMapLayer(mask)
    yield mask
    QgsProject.instance().removeMapLayer(mask.id())


def red_halves(layer):
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor, QImage, QPainter
    from qgis.core import QgsMapRendererCustomPainterJob, QgsMapSettings

    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setExtent(layer.extent())
    settings.setOutputSize(QSize(200, 200))
    image = QImage(200, 200, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(QColor("#ffffff"))
    painter = QPainter(image)
    # Síncrono: overlay_intersects consulta la capa en el hilo principal, y esperar otro hilo lo bloquearía.
    QgsMapRendererCustomPainterJob(settings, painter).renderSynchronously()
    painter.end()
    red = [x for x in range(200) for y in range(200)
           if QColor(image.pixel(x, y)).red() > 200 and QColor(image.pixel(x, y)).green() < 80]
    return sum(x < 95 for x in red), sum(x > 105 for x in red)


def test_dot_mask_moves_the_dots(dock, lake):
    layer = make_layer("Polygon", [(1, "A", "n", 300, 2)])
    panel = choose(dock, layer, "dot_density")
    panel.field_list.items[0]["color"] = "#ff0000"
    panel.dot_value.setValue(1)
    apply_now(dock)
    left, right = red_halves(layer)
    assert left > 100 and right > 100
    panel.mask.setLayer(lake)
    apply_now(dock)
    outside = red_halves(layer)
    assert outside[0] == 0 and outside[1] > right * 1.3  # los mismos puntos en la mitad del área
    panel = reload(dock, layer)
    assert panel.mask.currentLayer().id() == lake.id() and panel.mask_mode.currentData() == "outside"
    panel.mask_mode.setCurrentIndex(panel.mask_mode.findData("inside"))
    apply_now(dock)
    inside = red_halves(layer)
    assert inside[1] == 0 and inside[0] > left * 1.3
    assert panel.minimumSizeHint().width() <= 380
    panel.mask.setLayer(None)
    apply_now(dock)
    assert red_halves(layer) == (left, right)


def test_dot_mask_without_overlap(dock, lake):
    """Sin máscara encima: fuera = todos los puntos; dentro = ninguno."""
    from owen.simbologia.core import advanced
    from qgis.core import QgsGeometry

    layer = make_layer("Polygon", [(1, "A", "n", 300, 2)])
    lake.dataProvider().changeGeometryValues({f.id(): QgsGeometry.fromWkt("POLYGON((50 50, 51 50, 51 51, 50 50))") for f in lake.getFeatures()})
    feature = next(layer.getFeatures())
    whole = evaluate(advanced.dot_mask_expression(layer, lake.id(), "outside"), layer, feature)
    assert whole.area() == pytest.approx(feature.geometry().area())
    assert not evaluate(advanced.dot_mask_expression(layer, lake.id(), "inside"), layer, feature)


def test_dot_mask_from_lyrx_is_named(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import

    path = tmp_path / "d.lyrx"
    path.write_text(json.dumps({"layerDefinitions": [{"renderer": {
        "type": "CIMDotDensityRenderer", "fieldNames": ["pob"], "dotValue": 5, "useMasking": True, "excludeDotsFromMaskedArea": False,
        "maskingLayer": "CIMPATH=Mapa/lagos.json"}}]}))
    _, config, notes = arcgis_import.renderer_from_lyrx(str(path), make_layer("Polygon"))
    assert config["mask_mode"] == "inside" and any("«lagos»" in note for note in notes)
