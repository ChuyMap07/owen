"""Etiquetado al estilo de ArcGIS Pro."""

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

LABEL_CLASS = {
    "expression": "$feature.tipo",
    "expressionEngine": "Arcade",
    "minimumScale": 50000,
    "textSymbol": {"symbol": {"fontFamilyName": "Tahoma", "fontStyleName": "Bold", "height": 12, "haloSize": 1, "haloSymbol": {"type": "x"},
                              "symbol": {"symbolLayers": [{"type": "CIMSolidFill", "color": {"values": [10, 20, 30, 100]}}]}}},
}


@pytest.mark.parametrize("geometry", ["Point", "LineString", "Polygon"])
def test_cim_label_class_roundtrip(qgis_app, geometry):
    from owen.simbologia.compat import geometry_kind
    from owen.simbologia.core import labels

    layer = make_layer(geometry)
    config, notes = labels.from_cim_label_class(LABEL_CLASS, geometry_kind(layer))
    assert notes == []
    labels.apply_labels(layer, config)
    read = labels.read_labels(layer)
    assert read["expression"] == '"tipo"' and not read["is_expression"]
    assert read["min_scale"] == 50000
    text = read["format"]
    assert text.size() == 12 and text.font().family() == "Tahoma" and text.font().bold()
    assert text.buffer().enabled() and text.color().red() == 10
    labels.apply_labels(layer, None)
    assert labels.read_labels(layer) is None


def test_arcade_conversion_and_missing_expression(qgis_app):
    from owen.simbologia.core import labels

    assert labels.arcade_to_qgis('$feature["Nombre"]') == ('"Nombre"', True)
    assert labels.arcade_to_qgis("Upper($feature.a)")[1] is False
    with pytest.raises(labels.LabelError):
        labels.build_settings({"expression": ""}, "point")


def test_labels_tab_through_dock(qgis_app):
    from owen.simbologia.ui.dock import SymbologyDock
    from owen.simbologia.core import labels

    dock = SymbologyDock(None)
    layer = make_layer("Point")
    dock.set_layer(layer)
    dock.labels_panel.enabled.setChecked(True)
    dock.labels_panel.expression.setField("tipo")
    assert labels.read_labels(layer)["expression"] == "tipo"
    dock.labels_panel.enabled.setChecked(False)
    assert labels.read_labels(layer) is None
    dock.deleteLater()


def test_labels_from_lyrx(qgis_app, tmp_path):
    import json
    from owen.simbologia.core import arcgis_import

    path = tmp_path / "capa.lyrx"
    path.write_text(json.dumps({"layerDefinitions": [{
        "renderer": {"type": "CIMSimpleRenderer", "symbol": {"type": "CIMSymbolReference", "symbol": {"type": "CIMPointSymbol", "symbolLayers": []}}},
        "labelClasses": [dict(LABEL_CLASS, visibility=True)]}]}), encoding="utf-8")
    config, notes = arcgis_import.labels_from_lyrx(str(path), make_layer("Point"))
    assert config["expression"] == '"tipo"' and notes == []


def test_maplex_stacking_multiple_classes_and_callout(qgis_app, tmp_path):
    """Valores por defecto leídos del CIM de ArcGIS Pro: apilado 3 líneas × 24 caracteres, ``whereClause`` por clase."""
    import json
    from qgis.core import QgsRuleBasedLabeling
    from owen.simbologia.core import arcgis_import, labels

    maplex = {"canStackLabel": True, "canTruncateLabel": True,
              "labelStackingProperties": {"maximumNumberOfLines": 3, "maximumNumberOfCharsPerLine": 24}}
    simple_callout = {"type": "CIMSimpleLineCallout"}
    classes = [
        {"name": "Activas", "expression": "$feature.tipo", "whereClause": "pob > 100", "visibility": True,
         "maplexLabelPlacementProperties": maplex, "textSymbol": {"symbol": {"callout": simple_callout}}},
        {"name": "Resto", "expression": "$feature.zona", "whereClause": "pob <= 100", "visibility": True},
    ]
    path = tmp_path / "m.lyrx"
    path.write_text(json.dumps({"layerDefinitions": [{
        "labelEngine": "Maplex",
        "renderer": {"type": "CIMSimpleRenderer", "symbol": {"type": "CIMSymbolReference", "symbol": {"type": "CIMPointSymbol", "symbolLayers": []}}},
        "labelClasses": classes}]}), encoding="utf-8")
    layer = make_layer("Point")
    configs, notes = arcgis_import.labels_from_lyrx(str(path), layer)
    assert isinstance(configs, list) and len(configs) == 2
    assert configs[0]["stack"] == {"lines": 3, "chars": 24} and configs[0]["callout"]
    assert any("truncado" in n for n in notes)
    labels.apply_labels(layer, configs)
    labeling = layer.labeling()
    assert isinstance(labeling, QgsRuleBasedLabeling)
    rules = labeling.rootRule().children()
    assert [r.filterExpression() for r in rules] == ["pob > 100", "pob <= 100"]
    assert "wordwrap" in rules[0].settings().fieldName and rules[0].settings().callout().enabled()
    assert "wordwrap" not in rules[1].settings().fieldName  # sin Maplex en la segunda clase


def test_stacking_only_with_maplex(qgis_app):
    from owen.simbologia.core import labels

    label_class = {"expression": "$feature.tipo", "maplexLabelPlacementProperties": {"canStackLabel": True}}
    assert "stack" not in labels.from_cim_label_class(label_class, "point", maplex=False)[0]
    assert labels.from_cim_label_class(label_class, "point", maplex=True)[0]["stack"] == {"lines": 3, "chars": 24}


def test_stacking_expression_breaks_into_at_most_n_lines(qgis_app):
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsFeature, QgsField, QgsFields
    from owen.simbologia.core import labels

    settings = labels.build_settings({"expression": "t", "stack": {"lines": 3, "chars": 10}}, "point")
    fields = QgsFields()
    fields.append(QgsField("t"))
    feature = QgsFeature(fields)
    feature.setAttributes(["Mina de carbón a cielo abierto de gran escala numero uno dos tres"])
    context = QgsExpressionContext()
    context.appendScope(QgsExpressionContextUtils.globalScope())
    context.setFields(fields)
    context.setFeature(feature)
    expression = QgsExpression(settings.fieldName)
    lines = expression.evaluate(context).split("\n")
    assert not expression.hasEvalError() and len(lines) == 3 and all(len(line) <= 10 for line in lines)
