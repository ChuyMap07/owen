"""0.52.0: halo del símbolo de punto, y normalización y leyenda de tamaño de los gráficos."""

import pytest

pytest.importorskip("qgis.core")

from conftest import make_layer  # noqa: E402
from test_lyrx_export import roundtrip  # noqa: E402
from test_phase13_other_types import apply_now, choose, dock, saved  # noqa: E402, F401 (fixture dock)

from owen.simbologia.core import advanced, cim, cim_export, halo  # noqa: E402

needs_halo = pytest.mark.skipif(not halo.available(), reason=halo.NEEDS)
FILL = {"type": "CIMPolygonSymbol", "symbolLayers": [
    {"type": "CIMSolidStroke", "enable": True, "width": 0.5, "color": {"type": "CIMRGBColor", "values": [255, 0, 0, 100]}},
    {"type": "CIMSolidFill", "enable": True, "color": {"type": "CIMRGBColor", "values": [255, 255, 0, 100]}}]}


def point_cim(**extra):
    from qgis.core import QgsMarkerSymbol

    symbol = QgsMarkerSymbol.createSimple({"color": "#0000ff", "outline_style": "no", "size": "6"})
    return {**cim_export.symbol_to_cim(symbol, []), **extra}


@needs_halo
def test_halo_from_and_to_cim(qgis_app):
    notes = []
    symbol = cim.convert_symbol(point_cim(haloSize=3, haloSymbol=FILL), notes)
    fill, size, _unit = halo.read(symbol)
    assert size == 3 and fill.color().name() == "#ffff00" and not notes
    colors = {symbol.bigSymbolPreviewImage().pixelColor(x, 50).name() for x in range(100)}
    assert {"#0000ff", "#ffff00"} <= colors  # el halo se dibuja alrededor
    result = cim_export.symbol_to_cim(symbol, [])
    assert result["haloSize"] == 3
    assert [layer["color"]["values"][:3] for layer in result["haloSymbol"]["symbolLayers"]] == [[255, 0, 0], [255, 255, 0]]


def test_no_halo_without_symbol(qgis_app):
    """ArcGIS siempre escribe ``haloSize``; sin ``haloSymbol`` no hay halo."""
    data = point_cim()
    assert data["haloSize"] == 1 and "haloSymbol" not in data
    assert halo.read(cim.convert_symbol(data, [])) is None


@pytest.mark.skipif(halo.available(), reason="QGIS con halo")
def test_halo_is_reported_in_older_qgis(qgis_app):
    notes = []
    cim.convert_symbol(point_cim(haloSize=3, haloSymbol=FILL), notes)
    assert any("halo" in note and "3.40" in note for note in notes)


def symbol_page(symbol):
    from owen.simbologia.ui.symbol_properties import SymbolProperties

    SymbolProperties.last_tab = SymbolProperties.SYMBOL
    received = []
    return SymbolProperties(symbol, make_layer("Point"), lambda: received.append(symbol.clone()), lambda _panel: None), received


@needs_halo
def test_halo_section(qgis_app):
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsMarkerSymbol

    symbol = QgsMarkerSymbol.createSimple({"color": "#0000ff"})
    page, received = symbol_page(symbol)
    assert page.halo_symbol.symbol() is None and not page.halo_color.isEnabled() and not page.halo_size.isEnabled()
    page.halo_symbol.setSymbol(halo.default_fill())
    assert page.halo_color.isEnabled() and halo.read(received[-1])[1] == 1
    page.halo_size.setValue(2.5)
    page.halo_color.setColor(QColor("#ffcc00"))
    page.halo_width.setValue(0.4)
    page.halo_outline.setColor(QColor("#123456"))
    fill, size, _unit = halo.read(received[-1])
    layer = fill.symbolLayer(0)
    assert (size, fill.color().name(), layer.strokeColor().name(), layer.strokeWidth()) == (2.5, "#ffcc00", "#123456", 0.4)
    page.halo_symbol.setToNull()
    assert halo.read(received[-1]) is None and not page.halo_color.isEnabled()


@pytest.mark.skipif(halo.available(), reason="QGIS con halo")
def test_halo_section_says_what_it_needs(qgis_app):
    from qgis.PyQt.QtWidgets import QLabel
    from qgis.core import QgsMarkerSymbol

    page, _ = symbol_page(QgsMarkerSymbol.createSimple({}))
    assert any("3.40" in label.text() for label in page.halo_box.findChildren(QLabel))


def set_type(panel, chart):
    panel.chart_type.setCurrentIndex(panel.chart_type.findData(chart))


def divide_by(panel, name):
    panel.normalization.setCurrentIndex(panel.normalization.findData(name))


@pytest.mark.parametrize("chart", ["bar", "stacked"])
def test_normalization(dock, tmp_path, chart):  # noqa: F811
    layer = make_layer("Polygon")
    panel = choose(dock, layer, "charts")
    assert panel.normalization_row.isHidden()  # ArcGIS Pro no la ofrece en el circular
    set_type(panel, chart)
    assert not panel.normalization_row.isHidden()
    divide_by(panel, "area")
    apply_now(dock)
    config = saved(layer)
    assert config["normalization"] == ["field", "area"]
    settings = layer.diagramRenderer().diagramSettings()[0]
    assert settings.categoryAttributes[0] == '("pob" / nullif("area", 0))'
    assert settings.categoryLabels[0] == "pob"
    if chart == "bar":
        ratios = [f["pob"] / f["area"] for f in layer.getFeatures() if f["area"]] + [1]
        assert layer.diagramRenderer().upperValue() == pytest.approx(max(ratios))
    definition, _, _, after = roundtrip(layer, tmp_path)
    infos = definition["renderer"]["valueExpressionInfos"]
    assert infos[0]["expression"] == "IIf($feature.area == 0, null, $feature.pob / $feature.area)"
    assert after["normalization"] == ["field", "area"]
    assert [(f["field"], f["is_expression"]) for f in after["fields"]] == [(f["field"], bool(f.get("is_expression"))) for f in config["fields"]]


def test_simple_division_is_read_as_normalization(qgis_app):
    from owen.simbologia.core.lyrx_vector import _chart_fields

    layer, notes = make_layer("Polygon"), []
    data = {"valueExpressionInfos": [{"expression": "$feature.pob / $feature.area"}]}
    fields, normalization = _chart_fields(data, layer, notes, True)
    assert (fields[0]["field"], normalization, notes) == ("pob", ["field", "area"], [])
    fields, normalization = _chart_fields(data, layer, notes, False)  # en el circular queda la expresión
    assert fields[0]["is_expression"] and normalization == ["none", None]


@pytest.mark.parametrize("chart", ["pie", "bar", "stacked"])
def test_size_legend(dock, tmp_path, chart):  # noqa: F811
    from qgis.PyQt.QtGui import QColor

    layer = make_layer("Polygon")
    panel = choose(dock, layer, "charts")
    assert panel.legend_row.isHidden()  # tamaño fijo: no hay nada que explicar
    set_type(panel, chart)
    assert panel.size_legend.isChecked() == (chart == "bar")
    panel.size_mode.setCurrentIndex(1)
    assert not panel.legend_row.isHidden()
    assert panel.legend_color_rows[0].isEnabled() == (chart == "bar")
    panel.size_legend.setChecked(True)
    assert panel.legend_color_rows[0].isEnabled()
    panel.legend_outline.setColor(QColor("#ff0000"))
    panel.legend_leader.setColor(QColor("#0000ff"))
    apply_now(dock)
    legend = layer.diagramRenderer().dataDefinedSizeLegend()
    symbol, line = legend.symbol(), legend.lineSymbol()
    assert symbol.symbolLayer(0).strokeColor().name() == "#ff0000" and line.color().name() == "#0000ff"
    assert symbol.symbolLayer(0).layerType() == ("SimpleMarker" if chart == "pie" else "EllipseMarker")
    assert 1 <= len(legend.classes()) <= 3
    definition, _, _, after = roundtrip(layer, tmp_path)
    renderer = definition["renderer"]
    assert renderer["showSizeLegend"] and renderer["sizeLegendOutlineColor"]["values"][:3] == [255, 0, 0]
    assert (after["size_legend"], after["legend_outline"], after["legend_leader"]) == (True, "#ff0000", "#0000ff")
    panel.size_legend.setChecked(False)
    apply_now(dock)
    assert layer.diagramRenderer().dataDefinedSizeLegend() is None


def test_legend_values_are_round_and_true_with_flannery(qgis_app):
    assert [text for _, text in advanced.legend_steps(0, 4567)] == ["4,500", "2,250", "900"]
    assert [value for value, _ in advanced.legend_steps(3, 4)] == [4]
    assert [text for _, text in advanced.legend_steps(0, 0.0376)] == ["0.037", "0.0185", "0.0074"]
    fields = [{"field": "pob", "color": "#ff0000"}]
    renderer = advanced.build_diagram_renderer("pie", fields, scaled=True, max_size=None, min_size=4, min_total=10, max_total=100,
                                               flannery=True, size_legend=True)
    legend = renderer.dataDefinedSizeLegend()
    first = legend.classes()[0]
    assert first.label == "100" and first.size == pytest.approx(renderer.upperValue())  # en la escala compensada, con su valor real
