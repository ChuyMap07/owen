"""Exportar a .lyrx etiquetas, filtros, densidad de puntos, gráficos, diccionario y rásteres: ida y vuelta con los valores."""

import math

import pytest

pytest.importorskip("qgis.core")

from conftest import make_layer, make_raster  # noqa: E402
from test_lyrx_export import PT, fill, own_notes, roundtrip, set_style  # noqa: E402
from test_phase9_dictionary import layer as valves, style as valve_style  # noqa: E402, F401 (fixtures)
from test_phase13_other_types import apply_now, choose, dock, saved  # noqa: E402, F401 (fixture dock)


def single(layer):
    from qgis.core import QgsSingleSymbolRenderer

    set_style(layer, QgsSingleSymbolRenderer(fill()))


# -- etiquetas ------------------------------------------------------------------------

def text_format(size=10, color="#123456", halo="#ffeecc"):
    from qgis.core import QgsTextBufferSettings, QgsTextFormat
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core.cim import points_unit

    result = QgsTextFormat()
    result.setSize(size)
    result.setSizeUnit(points_unit())
    result.setColor(QColor(color))
    if halo:
        buffer = QgsTextBufferSettings()
        buffer.setEnabled(True)
        buffer.setSize(1.5)
        buffer.setSizeUnit(points_unit())
        buffer.setColor(QColor(halo))
        result.setBuffer(buffer)
    return result


def test_label_classes(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import, labels

    layer = make_layer("Polygon")
    single(layer)
    labels.apply_labels(layer, [
        {"name": "Grandes", "expression": "tipo", "is_expression": False, "format": text_format(), "filter": '"pob" >= 20', "min_scale": 50000,
         "max_scale": 1000, "overlap": True, "enabled": True},
        {"name": "Resto", "expression": "\"tipo\" || ' (' || \"pob\" || ')'", "is_expression": True, "format": text_format(8, halo=None),
         "filter": "ELSE", "enabled": False},
    ])
    definition, notes, _, _ = roundtrip(layer, tmp_path)
    assert own_notes(notes) == [] and definition["labelVisibility"] is True
    big, rest = definition["labelClasses"]
    assert big["expression"] == "$feature.tipo" and big["whereClause"] == '"pob" >= 20'
    assert (big["minimumScale"], big["maximumScale"], big["visibility"]) == (50000, 1000, True)
    text = big["textSymbol"]["symbol"]
    assert (text["height"], text["haloSize"]) == (10, 1.5)
    assert text["symbol"]["symbolLayers"][0]["color"]["values"] == [0x12, 0x34, 0x56, 100]
    assert text["haloSymbol"]["symbolLayers"][0]["color"]["values"] == [0xFF, 0xEE, 0xCC, 100]
    assert big["standardLabelPlacementProperties"]["allowOverlappingLabels"] is True
    assert rest["expression"] == 'Text($feature.tipo) + " (" + Text($feature.pob) + ")"'
    assert rest["whereClause"] == 'NOT ("pob" >= 20)' and rest["visibility"] is False

    configs, _ = arcgis_import.labels_from_lyrx(str(tmp_path / "capa.lyrx"), layer)
    assert [c["enabled"] for c in configs] == [True, False]
    assert configs[0]["filter"] == '"pob" >= 20' and configs[0]["overlap"]
    assert (configs[0]["min_scale"], configs[0]["max_scale"]) == (50000, 1000)
    back = configs[0]["format"]
    assert back.size() == 10 and back.color().name() == "#123456"
    assert back.buffer().size() == 1.5 and back.buffer().color().name() == "#ffeecc"


def test_maplex_options(qgis_app, tmp_path):
    from owen.simbologia.core import labels

    layer = make_layer("LineString")
    options = {"feature_weight": 300, "label_buffer": 20, "remove_duplicates": 10.0, "min_feature_size": 5.0, "overrun": 3.0, "repeat": 40.0, "overlap": True}
    labels.apply_labels(layer, {"expression": "tipo", "is_expression": False, "format": text_format(), **options})
    definition, _, _, _ = roundtrip(layer, tmp_path)
    maplex = definition["labelClasses"][0]["maplexLabelPlacementProperties"]
    assert maplex["featureType"] == "Line" and maplex["minimumRepetitionInterval"] == pytest.approx(40 * PT, abs=1e-5)
    back, _ = labels.from_cim_label_class(definition["labelClasses"][0], "line", maplex=True)
    before = labels.read_label_classes(layer)[0][0]
    assert {"feature_weight", "overrun", "repeat", "overlap"} <= set(before)
    for key, value in options.items():
        if key not in before:  # esta versión de QGIS no guarda la opción en la capa
            continue
        assert back[key] == (pytest.approx(value, abs=1e-4) if isinstance(value, float) else value), key


def test_labels_that_do_not_convert_are_reported(qgis_app, tmp_path):
    from owen.simbologia.core import labels

    layer = make_layer("Polygon")
    single(layer)
    labels.apply_labels(layer, {"expression": "upper(\"tipo\")", "is_expression": True, "format": text_format()})
    definition, notes, _, _ = roundtrip(layer, tmp_path)
    assert "labelClasses" not in definition
    assert any("Arcade" in note and "upper" in note for note in notes)


# -- filtros --------------------------------------------------------------------------

def test_display_filters(dock, tmp_path):  # noqa: F811
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    apply_now(dock)
    base = saved(layer)

    def export(filters):
        from owen.simbologia.core import drawing

        config = {"filters": filters, "symbol_levels": False, "order": []}
        renderer = layer.renderer().clone()
        drawing.strip_drawing(renderer)
        drawing.apply_drawing(renderer, config)
        set_style(layer, renderer, **{**base, "drawing": config})
        return roundtrip(layer, tmp_path)

    one = {"name": "Grandes", "expression": '"pob" != 20', "enabled": True, "min_scale": 0, "max_scale": 0}
    other = {"name": "Otros", "expression": "\"tipo\" = 'a != b'", "enabled": False, "min_scale": 0, "max_scale": 0}
    definition, notes, _, config = export([one, other])
    assert own_notes(notes) == []
    assert (definition["displayFiltersType"], definition["displayFilterName"]) == ("ByChoice", "Grandes")
    assert [f["whereClause"] for f in definition["displayFilterChoices"]] == ['"pob" <> 20', other["expression"]]
    assert [(f["name"], f["enabled"]) for f in config["drawing"]["filters"]] == [("Grandes", True), ("Otros", False)]

    definition, _, _, _ = export([one, {**other, "enabled": True}])
    assert definition["displayFilterChoices"][0]["whereClause"] == "(\"pob\" <> 20) OR (\"tipo\" = 'a != b')"

    definition, notes, _, config = export([{**one, "min_scale": 50000, "max_scale": 10000}, {**other, "enabled": True, "max_scale": 50000}])
    assert own_notes(notes) == [] and definition["displayFiltersType"] == "ByScale"
    assert [(f["min_scale"], f["max_scale"]) for f in config["drawing"]["filters"]] == [(50000, 10000), (0, 50000)]

    _, notes, _, _ = export([{**one, "expression": "upper(\"tipo\") = 'A'"}])
    assert any("copiad" in note for note in notes)


def test_definition_query(qgis_app, tmp_path):
    layer = make_layer("Polygon")
    single(layer)
    assert layer.setSubsetString('"pob" > 10')
    definition, notes, _, _ = roundtrip(layer, tmp_path)
    assert definition["featureTable"]["definitionExpression"] == '"pob" > 10'
    assert any("consulta de definición" in note for note in notes)


# -- densidad de puntos y gráficos ----------------------------------------------------

def compare(before, after, keys):
    for key in keys:
        expected = before[key]
        assert after[key] == (pytest.approx(expected, abs=1e-4) if isinstance(expected, (int, float)) and not isinstance(expected, bool) else expected), key


def fields_of(config):
    return [(f["field"], f["color"], f.get("label") or f["field"]) for f in config["fields"]]


def test_dot_density(dock, tmp_path):  # noqa: F811
    layer = make_layer("Polygon")
    choose(dock, layer, "dot_density")
    before = saved(layer)
    definition, notes, renderer, after = roundtrip(layer, tmp_path)
    data = definition["renderer"]
    assert own_notes(notes) == [] and data["fieldNames"] == [f["field"] for f in before["fields"]]
    assert data["dotSize"] == pytest.approx(before["dot_size"] * PT, abs=1e-4)
    assert fields_of(after) == fields_of(before)
    compare(before, after, ("dot_value", "dot_size", "seed"))
    root, original = renderer.rootRule(), layer.renderer().rootRule()
    assert root.children()[0].symbol().color().name() == original.children()[0].symbol().color().name()


@pytest.mark.parametrize("chart_type, marker_type", [("pie", "CIMPieChartMarker"), ("bar", "CIMBarChartMarker"), ("stacked", "CIMStackedBarChartMarker")])
def test_charts(dock, tmp_path, chart_type, marker_type):  # noqa: F811
    layer = make_layer("Polygon")
    panel = choose(dock, layer, "charts")
    panel.chart_type.setCurrentIndex(panel.chart_type.findData(chart_type))
    apply_now(dock)
    before = saved(layer)
    definition, _, _, after = roundtrip(layer, tmp_path)
    chart = definition["renderer"]["chartSymbol"]["symbol"]["symbolLayers"][0]
    assert chart["type"] == marker_type and len(chart["parts"]) == len(before["fields"])
    assert after["chart_type"] == chart_type and fields_of(after) == fields_of(before)
    totals = definition["renderer"]["fieldTotals"]
    assert len(totals) == len(before["fields"]) and all(total > 0 for total in totals)
    compare(before, after, ("size", "avoid_overlap", "horizontal"))
    if chart_type != "bar":
        assert (after["outline"], after["outline_width"]) == (before["outline"], pytest.approx(before["outline_width"], abs=0.01))


def test_proportional_pies(dock, tmp_path):  # noqa: F811
    layer = make_layer("Polygon")
    panel = choose(dock, layer, "charts")
    panel.size_mode.setCurrentIndex(1)  # según la suma de los campos
    panel.use_threshold.setChecked(True)
    panel.threshold.setValue(7)
    panel.show_invalid.setChecked(True)
    apply_now(dock)
    before = saved(layer)
    definition, _, _, after = roundtrip(layer, tmp_path)
    options = definition["renderer"]["proportionalPieSizeOptions"]
    assert options["proportionalBySum"] and options["minimumSize"] == pytest.approx(before["min_size"] * PT, abs=1e-4)
    compare(before, after, ("scaled", "min_size", "max_size", "flannery", "slice_threshold", "threshold_color", "threshold_label",
                            "show_invalid", "invalid_color", "invalid_label"))


# -- diccionario ----------------------------------------------------------------------

def test_dictionary_becomes_unique_values(valves, valve_style, tmp_path):  # noqa: F811
    from owen.simbologia.core import dictionary

    renderer, _ = dictionary.build_dictionary(valves, valve_style, ["tipo", "material"])
    set_style(valves, renderer, renderer="dictionary", fields=["tipo", "material"], mode=dictionary.JOINED, separator="_")
    definition, notes, _, _ = roundtrip(valves, tmp_path)
    data = definition["renderer"]
    values = {tuple(c["values"][0]["fieldValues"]) for c in data["groups"][0]["classes"]}
    assert data["fields"] == ["tipo", "material"] and values == {("Valvula", "PVC"), ("Valvula", "Acero")}
    assert data["useDefaultSymbol"] is True
    assert any("valores únicos" in note for note in notes)

    set_style(valves, renderer.clone(), renderer="dictionary", fields=["a", "b", "c", "d"])
    with pytest.raises(ValueError, match="hasta 3 campos"):
        roundtrip(valves, tmp_path)


# -- ráster ---------------------------------------------------------------------------

def raster_roundtrip(layer, tmp_path):
    from owen.simbologia.core import arcgis_import, lyrx_export

    path = str(tmp_path / "raster.lyrx")
    notes = lyrx_export.export_lyrx(layer, path)
    definition = arcgis_import.read_lyrx(path)["layerDefinitions"][0]
    renderer, config, _ = arcgis_import.raster_renderer_from_lyrx(path, layer)
    return definition, notes, renderer, config


def shader_items(renderer):
    shader = renderer.shader()
    return [(item.value, item.color.name(), item.label) for item in shader.rasterShaderFunction().colorRampItemList()]


@pytest.fixture
def raster(qgis_app, tmp_path):
    return make_raster(tmp_path / "prueba.tif", bands=3)


@pytest.mark.parametrize("method", ["minmax", "stddev", "percent_clip", "equalize", "none", "square_root", "logarithm", "esri"])
def test_raster_stretch(dock, raster, tmp_path, method):  # noqa: F811
    panel = choose(dock, raster, "raster_stretch")
    index = panel.stretch.findData(method)
    assert index >= 0, [panel.stretch.itemData(i) for i in range(panel.stretch.count())]
    panel.stretch.setCurrentIndex(index)
    apply_now(dock)
    before = saved(raster)
    definition, notes, renderer, after = raster_roundtrip(raster, tmp_path)
    warned = {"logarithm": "Logarítmico", "esri": "Esri"}.get(method)  # ArcGIS Pro no los dibuja bien en este ráster decimal
    assert (len(notes) >= 1 and all(warned in note for note in notes)) if warned else notes == []
    assert definition["type"] == "CIMRasterLayer"
    assert definition["dataConnection"]["dataset"] == "prueba.tif" and definition["colorizer"]["bandIndex"] == 0
    compare(before, after, ("stretch", "statistics", "gamma", "invert"))
    first, second = shader_items(raster.renderer()), shader_items(renderer)
    assert len(first) == len(second)
    for a, b in zip(first, second):
        assert a[0] == pytest.approx(b[0], abs=1e-3) and a[1] == b[1]


def test_raster_stretch_gamma_invert_background(dock, raster, tmp_path):  # noqa: F811
    panel = choose(dock, raster, "raster_stretch")
    panel.gamma.setValue(2.0)
    panel.invert.setChecked(True)
    apply_now(dock)
    definition, _, renderer, after = raster_roundtrip(raster, tmp_path)
    assert (definition["colorizer"]["gammaValue"], definition["colorizer"]["invert"]) == (2.0, True)
    assert after["gamma"] == 2.0 and after["invert"] is True
    assert [i[1] for i in shader_items(renderer)] == [i[1] for i in shader_items(raster.renderer())]


def test_raster_classify_and_discrete(dock, raster, tmp_path):  # noqa: F811
    choose(dock, raster, "raster_classify")
    definition, notes, renderer, _ = raster_roundtrip(raster, tmp_path)
    breaks = definition["colorizer"]["classBreaks"]
    assert notes == [] and all(math.isfinite(b["upperBound"]) for b in breaks)
    first, second = shader_items(raster.renderer()), shader_items(renderer)
    assert [i[1:] for i in first] == [i[1:] for i in second]
    assert [i[0] for i in first[:-1]] == pytest.approx([i[0] for i in second[:-1]])

    choose(dock, raster, "raster_discrete")
    definition, notes, _, after = raster_roundtrip(raster, tmp_path)
    assert notes == [] and definition["colorizer"]["numColors"] == saved(raster)["colors"] == after["colors"]


@pytest.mark.parametrize("kind", ["raster_unique", "raster_colormap"])
def test_raster_values(raster, tmp_path, kind):
    from owen.simbologia.core import raster as rr

    entries = [{"value": 1.0, "color": "#ff0000", "label": "Uno"}, {"value": 2.0, "color": "#00ff00", "label": "Dos"}]
    set_style(raster, rr.build_unique(raster, 1, entries), renderer=kind)
    _, notes, renderer, _ = raster_roundtrip(raster, tmp_path)
    assert notes == [] and [(c.value, c.color.name(), c.label) for c in renderer.classes()] == [(1.0, "#ff0000", "Uno"), (2.0, "#00ff00", "Dos")]


def test_raster_rgb_and_hillshade(raster, tmp_path):
    from owen.simbologia.core import raster as rr

    set_style(raster, rr.build_rgb(raster, (2, 1, 3), ((1, 2), (10, 60), (0, 100))), renderer="raster_rgb", stretch="minmax", statistics="custom")
    definition, _, renderer, _ = raster_roundtrip(raster, tmp_path)
    data = definition["colorizer"]
    assert (data["redBandIndex"], data["greenBandIndex"], data["blueBandIndex"]) == (1, 0, 2)
    assert (renderer.redBand(), renderer.greenBand(), renderer.blueBand()) == (2, 1, 3)
    green = renderer.greenContrastEnhancement()
    assert (green.minimumValue(), green.maximumValue()) == (10, 60)

    set_style(raster, rr.build_hillshade(raster, 1, 300, 40, 2.5, True), renderer="raster_hillshade")
    _, _, renderer, _ = raster_roundtrip(raster, tmp_path)
    assert (renderer.azimuth(), renderer.altitude(), renderer.zFactor(), renderer.multiDirectional()) == (300, 40, 2.5, True)


def test_raster_made_in_qgis(raster, tmp_path):
    from qgis.core import QgsContrastEnhancement, QgsSingleBandGrayRenderer

    renderer = QgsSingleBandGrayRenderer(raster.dataProvider(), 1)
    enhancement = QgsContrastEnhancement(raster.dataProvider().dataType(1))
    enhancement.setMinimumValue(20)
    enhancement.setMaximumValue(80)
    renderer.setContrastEnhancement(enhancement)
    set_style(raster, renderer)
    definition, _, back, _ = raster_roundtrip(raster, tmp_path)
    data = definition["colorizer"]
    assert (data["customStretchMin"], data["customStretchMax"]) == (20, 80)
    items = shader_items(back)
    assert (items[0][0], items[0][1], items[-1][0], items[-1][1]) == (20, "#000000", 80, "#ffffff")


def test_menu_is_enabled_for_rasters(dock, raster, tmp_path):  # noqa: F811
    choose(dock, raster, "raster_stretch")
    dock._update_more_menu()
    assert dock.export_lyrx_action.isEnabled() and dock.export_lyrx(str(tmp_path / "r.lyrx"))
