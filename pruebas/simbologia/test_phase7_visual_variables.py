"""Fase 7: variables visuales (tamaño, color, rotación, transparencia) de los .lyrx."""

import json

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def rgb(r, g, b):
    return {"type": "CIMRGBColor", "values": [r, g, b, 100]}


def marker_ref():
    return {"type": "CIMSymbolReference", "symbol": {"type": "CIMPointSymbol", "symbolLayers": [
        {"type": "CIMVectorMarker", "enable": True, "size": 8, "frame": {"xmin": -5, "ymin": -5, "xmax": 5, "ymax": 5},
         "markerGraphics": [{"type": "CIMMarkerGraphic", "geometry": {"rings": [[[-5, -5], [5, -5], [5, 5], [-5, 5], [-5, -5]]]},
                             "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "color": rgb(0, 0, 0)}]}}]}]}}


def expression(field):
    return {"type": "CIMExpressionInfo", "expression": f"$feature.{field}", "returnType": "Default"}


def write(path, renderer):
    path.write_text(json.dumps({"layerDefinitions": [{"type": "CIMFeatureLayer", "renderer": renderer}]}))
    return str(path)


def test_size_color_rotation_transparency_from_lyrx(qgis_app, tmp_path):
    from owen.simbologia import compat
    from owen.simbologia.core import arcgis_import

    layer = make_layer("Point")
    path = write(tmp_path / "vv.lyrx", {
        "type": "CIMSimpleRenderer", "symbol": marker_ref(),
        "visualVariables": [
            {"type": "CIMSizeVisualVariable", "valueExpressionInfo": expression("pob"), "minValue": 10, "maxValue": 400,
             "minSize": 4, "maxSize": 20, "valueRepresentation": "Diameter"},
            {"type": "CIMColorVisualVariable", "valueExpressionInfo": expression("area"), "minValue": 2, "maxValue": 20,
             "colorRamp": {"type": "CIMLinearContinuousColorRamp", "fromColor": rgb(255, 255, 0), "toColor": rgb(255, 0, 0)}},
            {"type": "CIMRotationVisualVariable", "visualVariableInfoZ": {"valueExpressionInfo": expression("id")}, "rotationTypeZ": "Arithmetic"},
            {"type": "CIMTransparencyVisualVariable", "valueExpressionInfo": expression("pob")},
        ],
    })
    renderer, config, notes = arcgis_import.renderer_from_lyrx(path, layer)
    variations = config["variations"]
    assert set(variations) == {"size", "color", "rotation", "transparency"}
    assert variations["size"]["data_min"] == 10 and variations["size"]["out_max"] == 20
    assert variations["rotation"]["style"] == "arithmetic"
    # CIM real de ArcGIS Pro: la expresión devuelve directamente el % de transparencia (sin rango propio)
    assert (variations["transparency"]["out_min"], variations["transparency"]["out_max"]) == (0, 100)
    assert variations["transparency"]["data_max"] == 100.0 and not any("transparencia" in n for n in notes)
    # Quedan aplicadas a los símbolos del renderizador nativo.
    symbol_layer = renderer.symbol().symbolLayer(0)
    properties = symbol_layer.dataDefinedProperties()
    assert properties.property(compat.symbol_layer_property("Angle")).expressionString() == '90 - ("id")'
    assert properties.property(compat.symbol_layer_property("FillColor")).isActive()


def test_value_representation_does_not_change_the_size(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import

    layer = make_layer("Point")
    for representation, expected_scale, expected_max in (("Radius", "linear", 10), ("Area", "linear", 10), ("Diameter", "linear", 10)):
        path = write(tmp_path / f"{representation}.lyrx", {
            "type": "CIMSimpleRenderer", "symbol": marker_ref(),
            "visualVariables": [{"type": "CIMSizeVisualVariable", "valueExpressionInfo": expression("pob"), "minSize": 2,
                                 "maxSize": 10, "valueRepresentation": representation}],
        })
        _, config, _ = arcgis_import.renderer_from_lyrx(path, layer)
        size = config["variations"]["size"]
        assert size["scale"] == expected_scale and size["out_max"] == expected_max
        assert size["data_min"] == 10 and size["data_max"] == 400  # sin minValue/maxValue: sale de los datos


def test_normalization_and_unsupported_reported(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import

    layer = make_layer("Point")
    path = write(tmp_path / "n.lyrx", {
        "type": "CIMSimpleRenderer", "symbol": marker_ref(),
        "visualVariables": [
            {"type": "CIMSizeVisualVariable", "valueExpressionInfo": expression("pob"), "normalizationType": "ByField",
             "normalizationField": "area", "minSize": 2, "maxSize": 10},
            {"type": "CIMRotationVisualVariable", "valueExpressionInfo": expression("NO_EXISTE")},
            {"type": "CIMFooVisualVariable"},
        ],
    })
    _, config, notes = arcgis_import.renderer_from_lyrx(path, layer)
    size = config["variations"]["size"]
    assert (size["source"], size["is_expression"], size["normalization"]) == ("pob", False, ["field", "area"])
    assert "rotation" not in config["variations"]
    assert any("NO_EXISTE" in n for n in notes) and any("CIMFooVisualVariable" in n for n in notes)


def test_rotation_only_for_points_and_dock_loads_it(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import
    from owen.simbologia.ui.dock import SymbologyDock

    polygons = make_layer("Polygon")
    fill = {"type": "CIMSymbolReference", "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "color": rgb(9, 9, 9)}]}}
    path = write(tmp_path / "p.lyrx", {
        "type": "CIMSimpleRenderer", "symbol": fill,
        "visualVariables": [
            {"type": "CIMRotationVisualVariable", "valueExpressionInfo": expression("id")},
            {"type": "CIMTransparencyVisualVariable", "valueExpressionInfo": expression("pob")},
        ],
    })
    _, config, notes = arcgis_import.renderer_from_lyrx(path, polygons)
    assert list(config["variations"]) == ["transparency"] and any("solo aplica a puntos" in n for n in notes)
    dock = SymbologyDock(None)
    dock.set_layer(polygons)
    assert dock.apply_lyrx(path)
    assert dock.vary_panel.groups["transparency"].isChecked()
    assert dock.vary_panel.transparency_to.value() == 100
    dock.deleteLater()


def test_arithmetic_arcade_expression_from_real_arcgis_cim(qgis_app, tmp_path):
    """Expresión copiada del CIM leído de ArcGIS Pro (``$feature.gid / 5005 * 80``) en la transparencia."""
    from owen.simbologia.core import arcgis_import

    layer = make_layer("Point")
    info = {"type": "CIMExpressionInfo", "title": "Custom", "expression": "$feature.pob / 400 * 80", "returnType": "Default"}
    path = write(tmp_path / "t.lyrx", {"type": "CIMSimpleRenderer", "symbol": marker_ref(),
                                       "visualVariables": [{"type": "CIMTransparencyVisualVariable", "valueExpressionInfo": info,
                                                            "normalizationType": "Nothing"}]})
    _, config, notes = arcgis_import.renderer_from_lyrx(path, layer)
    transparency = config["variations"]["transparency"]
    assert transparency["is_expression"] and transparency["source"] == '"pob" / 400 * 80'
    assert any("convirtió" in n for n in notes)
