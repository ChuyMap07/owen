"""Fase 10: etiquetado Maplex (peso, búfer, duplicados, tamaño mínimo, desbordamiento, repetición,
abreviaturas y numeración de claves)."""

import pytest

from conftest import HAS_QGIS

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


@pytest.fixture
def streets(qgis_app):
    from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer

    layer = QgsVectorLayer("LineString?crs=EPSG:3857&field=nombre:string", "calles", "memory")
    rows = [("Avenida Juárez", (0, 10)), ("Calle Pérez", (0, 0)), ("Avenida Juárez", (5, 20)), ("Calle Avenida", (9, 0))]
    features = []
    for name, (x, y) in rows:
        feature = QgsFeature(layer.fields())
        feature.setAttributes([name])
        feature.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x, y), QgsPointXY(x + 1, y)]))
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    return layer


def evaluate(expression, layer):
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils

    parsed = QgsExpression(expression)
    assert not parsed.hasParserError(), parsed.parserErrorString()
    context = QgsExpressionContext()
    context.appendScopes(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    values = []
    for feature in layer.getFeatures():
        context.setFeature(feature)
        values.append(parsed.evaluate(context))
    return values


def test_parse_abbreviations():
    from owen.simbologia.core import labels

    assert labels.parse_abbreviations("Avenida=Av.\n# comentario\n\nCalle = C.") == [["Avenida", "Av."], ["Calle", "C."]]
    with pytest.raises(labels.LabelError, match="línea 1"):
        labels.parse_abbreviations("Avenida Av.")


def test_abbreviations_whole_words_with_accents(streets):
    from owen.simbologia.core import labels

    expression = labels.abbreviation_expression("nombre", False, [["Avenida", "Av."], ["Calle", "C."], ["Pérez", "Pz."]])
    assert evaluate(expression, streets) == ["Av. Juárez", "C. Pz.", "Av. Juárez", "C. Av."]


def test_key_numbers_order_and_table(streets):
    from owen.simbologia.core import labels

    pairs = labels.key_numbers_for(streets, "nombre", False)
    # De arriba a abajo (y mayor primero) y de izquierda a derecha; un número por texto distinto.
    assert pairs == [[1, "Avenida Juárez"], [2, "Calle Pérez"], [3, "Calle Avenida"]]
    expression = labels.key_number_expression("nombre", False, pairs)
    assert evaluate(expression, streets) == ["1", "2", "1", "3"]
    table = labels.key_table_layer(pairs)
    assert table.featureCount() == 3 and [f["texto"] for f in table.getFeatures()][0] == "Avenida Juárez"


def test_native_settings(streets):
    from owen.simbologia.core import labels

    notes = []
    settings = labels.build_settings({
        "expression": "nombre", "feature_weight": 1000, "label_buffer": 50, "remove_duplicates": 20,
        "min_feature_size": 4, "overrun": 3, "repeat": 60, "priority": 8,
    }, "line", notes)
    assert settings.priority == 8
    assert settings.obstacleSettings().isObstacle() and settings.obstacleSettings().factor() == 2.0
    assert settings.thinningSettings().minimumFeatureSize() == 4
    assert settings.lineSettings().overrunDistance() == 3
    line = settings.lineSettings()
    assert (line.repeatDistance() if hasattr(line, "repeatDistance") else settings.repeatDistance) == 60
    thinning = settings.thinningSettings()
    if hasattr(thinning, "setAllowDuplicateRemoval"):
        assert thinning.allowDuplicateRemoval() and thinning.minimumDistanceToDuplicate() == 20
        assert thinning.labelMarginDistance() == pytest.approx(10 * 0.352778 * 0.5)
        assert notes == []
    else:  # QGIS < 3.38
        assert any("búfer" in n for n in notes) and any("duplicadas" in n for n in notes)
    zero = labels.build_settings({"expression": "nombre", "feature_weight": 0}, "line")
    assert not zero.obstacleSettings().isObstacle()


def test_apply_and_read_keeps_original_expression(streets):
    from owen.simbologia.core import labels

    config = {"expression": "nombre", "abbreviations": [["Avenida", "Av."]], "feature_weight": 250, "min_feature_size": 2}
    labels.apply_labels(streets, config)
    assert "regexp_replace" in streets.labeling().settings().fieldName
    read = labels.read_labels(streets)
    assert read["expression"] == "nombre" and read["is_expression"] is False
    assert read["abbreviations"] == [["Avenida", "Av."]]
    assert read["feature_weight"] == 250 and read["min_feature_size"] == 2
    labels.apply_labels(streets, read)  # reaplicar no envuelve dos veces
    assert streets.labeling().settings().fieldName.count("regexp_replace") == 1
    labels.apply_labels(streets, {"expression": "nombre", "key_numbers": True})
    assert "map_get" in streets.labeling().settings().fieldName
    assert labels.read_labels(streets)["key_numbers"] is True


def test_maplex_from_cim():
    from owen.simbologia.core import labels

    label_class = {
        "expression": "$feature.nombre", "expressionEngine": "Arcade",
        "maplexLabelPlacementProperties": {
            "featureWeight": 800, "labelBuffer": 25, "thinDuplicateLabels": True, "thinningDistance": 10,
            "minimumSizeForLabeling": 5, "minimumFeatureSizeUnit": "Map", "canOverrunFeature": True,
            "maximumLabelOverrun": 6, "repeatLabel": True, "minimumRepetitionInterval": 144, "repetitionIntervalUnit": "Point",
            "neverRemoveLabel": True, "canRemoveOverlappingLabel": True, "canAbbreviateLabel": True, "dictionaryName": "Calles",
            "canKeyNumberLabel": True, "canReduceFontSize": True, "strategyPriorities": {"stacking": 1},
        },
    }
    config, notes = labels.from_cim_label_class(label_class, "line", maplex=True)
    assert config["feature_weight"] == 800 and config["label_buffer"] == 25
    assert config["remove_duplicates"] == pytest.approx(10 * 0.352778)
    assert "min_feature_size" not in config and any("unidades de mapa" in n for n in notes)
    assert config["overrun"] == pytest.approx(6 * 0.352778) and config["repeat"] == pytest.approx(144 * 0.352778)
    assert config["overlap"] is True and config["key_numbers"] is True
    text = " ".join(notes)
    assert "Calles" in text and "reducir tamaño de fuente" in text and "estrategias" not in text


def test_dock_labels_maplex_roundtrip(streets):
    from qgis.core import QgsProject
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    widget.set_layer(streets)
    panel = widget.labels_panel
    assert panel.overrun.isVisibleTo(panel) and panel.repeat.isVisibleTo(panel)
    panel.enabled.setChecked(True)
    panel.expression.setField("nombre")
    panel.weight.setValue(900)
    panel.min_size.setValue(3)
    panel.repeat.setValue(50)
    panel.abbreviations.setPlainText("Avenida=Av.")
    assert widget.message_bar.currentItem() is None or "requiere QGIS 3.38" in widget.message_bar.currentItem().text()
    widget.set_layer(None)
    widget.set_layer(streets)
    assert panel.weight.value() == 900 and panel.min_size.value() == 3 and panel.repeat.value() == 50
    assert panel.abbreviations.toPlainText() == "Avenida=Av."
    assert panel.expression.currentField()[0] == "nombre"
    table = widget.create_key_table()
    assert table is not None and table.featureCount() == 3
    QgsProject.instance().removeMapLayer(table.id())
    panel.abbreviations.setPlainText("sin signo igual")
    item = widget.message_bar.currentItem()
    assert item is not None and "palabra=abreviatura" in item.text()
    widget.deleteLater()
