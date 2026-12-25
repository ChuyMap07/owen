"""Exportar colores bivariantes a ``.lyrx`` con la forma de los archivos que instala ArcGIS Pro."""

import pytest

from conftest import make_layer, symbol_of
from test_lyrx_export import own_notes, roundtrip
from test_lyrx_export_more import apply_now, choose, dock, saved  # noqa: F401


@pytest.mark.parametrize("count, codes", [(2, {"LL", "LH", "HL", "HH"}), (3, None), (4, None)])
def test_bivariate_round_trip(dock, tmp_path, count, codes):  # noqa: F811
    layer = make_layer("Polygon")
    panel = choose(dock, layer, "bivariate_colors")
    panel.grid_size.setCurrentIndex(panel.grid_size.findData(count))
    apply_now(dock)
    before, original = saved(layer), layer.renderer()
    definition, notes, renderer, after = roundtrip(layer, tmp_path)
    data = definition["renderer"]
    classes = data["groups"][0]["classes"]
    values = [item["values"][0]["fieldValues"][0] for item in classes]
    assert data["type"] == "CIMUniqueValueRenderer" and len(set(values)) == count * count
    if codes:
        assert set(values) == codes
    assert data["authoringInfo"]["type"] == "CIMBivariateRendererAuthoringInfo"
    assert len(data["colorRamp"]["colors"]) == count * count and "return classCode" in data["valueExpressionInfo"]["expression"]
    assert after["classes"] == count and after["x_breaks"] == pytest.approx(before["x_breaks"])
    first = {c.value(): c.symbol().color().name() for c in original.categories()}
    assert first == {c.value(): c.symbol().color().name() for c in renderer.categories()}
    assert own_notes(notes) == []


def test_bivariate_codes_put_first_field_first(dock, tmp_path):  # noqa: F811
    """Así están en ``Sabre_BivariateColors_Features.lyrx``: ``HL`` = alto en el campo 1 y bajo en el campo 2."""
    layer = make_layer("Polygon")
    choose(dock, layer, "bivariate_colors")
    apply_now(dock)
    colors = {c.value(): c.symbol().color().getRgb()[:3] for c in layer.renderer().categories()}
    data = roundtrip(layer, tmp_path)[0]["renderer"]
    ramp = [tuple(color["values"][:3]) for color in data["colorRamp"]["colors"]]
    assert ramp == [colors[f"{x}-{y}"] for x in (3, 2, 1) for y in (1, 2, 3)]


def test_marker_line_offset_changes_side(qgis_app, tmp_path):
    """Medido en ArcGIS Pro 3.4: el desplazamiento positivo de los marcadores va a la izquierda; en QGIS, a la derecha."""
    from qgis.core import QgsLineSymbol, QgsMarkerLineSymbolLayer, QgsSingleSymbolRenderer
    from test_lyrx_export import PT, set_style

    layer, line = make_layer("LineString"), QgsMarkerLineSymbolLayer(True, 4)
    line.setOffset(2)
    set_style(layer, QgsSingleSymbolRenderer(symbol_of(QgsLineSymbol, [line])))
    definition, _, renderer, _ = roundtrip(layer, tmp_path)
    placement = definition["renderer"]["symbol"]["symbol"]["symbolLayers"][0]["markerPlacement"]
    assert placement["offset"] == pytest.approx(-2 * PT, abs=1e-5)
    assert renderer.symbol().symbolLayer(0).offset() == pytest.approx(2 * PT, abs=1e-5)


def test_hillshade_z_factor_key(qgis_app, tmp_path):
    """``zFactor`` con minúscula: con ``ZFactor`` ArcGIS Pro lo leía como 1."""
    from owen.simbologia.core import raster as rr
    from test_lyrx_export_more import make_raster, raster_roundtrip

    raster = make_raster(tmp_path / "mde.tif", bands=1)
    raster.setRenderer(rr.build_hillshade(raster, 1, z_factor=2.5))
    definition, _, renderer, _ = raster_roundtrip(raster, tmp_path)
    assert definition["colorizer"]["zFactor"] == 2.5 and renderer.zFactor() == 2.5


@pytest.mark.parametrize("kind, mode", [("Base", "base"), ("MinZ", "min"), ("MaxZ", "max"), ("Absolute", "absolute")])
def test_extrusion_written_by_arcgis_pro(kind, mode):
    """La forma en que ArcGIS Pro 3.4 guarda una capa extruida en una escena local."""
    from owen.simbologia.simbologia_3d import lyrx

    options, notes = lyrx.options_from_document({"layerDefinitions": [{
        "type": "CIMFeatureLayer", "renderer": {"type": "CIMSimpleRenderer"}, "layerElevation": {"type": "CIMLayerElevationSurface"},
        "extrusion": {"type": "CIMFeatureExtrusion", "extrusionType": kind, "extrusionUnit": {"uwkid": 9001},
                      "extrusionExpressionInfo": {"type": "CIMExpressionInfo", "expression": "$feature.v * 2", "returnType": "Default"}},
    }]})
    assert (options["extrusion"], options["expression"], options["unit"], notes) == (mode, '"v" * 2', "m", [])
