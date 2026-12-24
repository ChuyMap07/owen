"""Fase 9: renderizador Diccionario (símbolos de un estilo elegidos por clave)."""

import pytest

from conftest import HAS_QGIS

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


@pytest.fixture
def style(qgis_app, tmp_path):
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsMarkerSymbol, QgsStyle

    style = QgsStyle()
    style.createDatabase(str(tmp_path / "dic.db"))
    for name, color in (("Valvula_PVC", "#ff0000"), ("Valvula_Acero", "#0000ff"), ("Valvula", "#00ff00"), ("PVC", "#000000")):
        symbol = QgsMarkerSymbol()
        symbol.setColor(QColor(color))
        assert style.addSymbol(name, symbol, True)
    return style


@pytest.fixture
def layer(qgis_app):
    from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsVectorLayer

    layer = QgsVectorLayer("Point?crs=EPSG:4326&field=tipo:string&field=material:string", "red", "memory")
    features = []
    for i, (tipo, material) in enumerate((("Valvula", "PVC"), ("Valvula", "Acero"), ("Valvula", "Cobre"), ("Valvula", "PVC"))):
        feature = QgsFeature(layer.fields())
        feature.setAttributes([tipo, material])
        feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(i, 0)))
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    return layer


def test_key_expression():
    from owen.simbologia.core import dictionary

    assert dictionary.key_expression(["a", "b"], "-") == "coalesce(to_string(\"a\"), '') || '-' || coalesce(to_string(\"b\"), '')"
    assert "';'" in dictionary.key_expression(["a", "b"], "-", dictionary.OVERLAY)
    with pytest.raises(ValueError):
        dictionary.key_expression([])


def test_joined_keys(layer, style):
    from owen.simbologia.core import dictionary

    renderer, report = dictionary.build_dictionary(layer, style, ["tipo", "material"])
    assert report["found"] == ["Valvula_PVC", "Valvula_Acero"]
    assert report["missing"] == {"Valvula_Cobre": ["Valvula_Cobre"]}
    colors = {c.value(): c.symbol().color().name() for c in renderer.categories()}
    assert colors["Valvula_PVC"] == "#ff0000" and colors["Valvula_Acero"] == "#0000ff"
    assert [c.label() for c in renderer.categories()][-1] == dictionary.MISSING_LABEL


def test_overlay_stacks_symbols(layer, style):
    from owen.simbologia.core import dictionary

    renderer, report = dictionary.build_dictionary(layer, style, ["tipo", "material"], mode=dictionary.OVERLAY)
    assert report["found"] == ["Valvula;PVC"]
    assert sorted(report["missing"]) == ["Valvula;Acero", "Valvula;Cobre"]
    category = [c for c in renderer.categories() if c.value() == "Valvula;PVC"][0]
    assert category.label() == "Valvula + PVC"
    assert category.symbol().symbolLayerCount() == 2  # verde (Valvula) + negro (PVC)


def test_no_symbol_found_reports(layer, style):
    from owen.simbologia.core import dictionary

    with pytest.raises(ValueError, match="Galería"):
        dictionary.build_dictionary(layer, style, ["material", "tipo"], separator="_")


def test_dock_dictionary_roundtrip(layer, style):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    panel = widget.panel_for("dictionary")
    panel.style = style
    widget.set_layer(layer)
    widget.renderer_combo.setCurrentIndex(widget.renderer_combo.findData("dictionary"))
    panel.fields[0].setField("tipo")
    panel.fields[1].setField("material")
    widget.apply_timer.stop()
    widget.apply()
    assert widget.message_bar.currentItem() is None
    assert layer.renderer().type() == "categorizedSymbol"
    assert "1 sin símbolo" in panel.summary.text()
    widget.set_layer(None)
    widget.set_layer(layer)
    assert widget.current_panel().renderer_id == "dictionary"
    assert panel.chosen_fields() == ["tipo", "material"]
    widget.deleteLater()


def test_scaling_expression_multiplies_each_feature(layer, style):
    """``scalingExpressionInfo``: 1 = tamaño original; sin valor o sin entidad (leyenda), tampoco cambia."""
    from qgis.core import QgsExpressionContext, QgsExpressionContextUtils
    from owen.simbologia import compat
    from owen.simbologia.core import dictionary

    scaling = "CASE WHEN \"material\" = 'PVC' THEN 3 WHEN \"material\" = 'Acero' THEN -1 END"
    renderer, _ = dictionary.build_dictionary(layer, style, ["tipo", "material"], scaling=scaling)
    categories = renderer.categories()
    symbol = categories[0].symbol()
    base = style.symbol("Valvula_PVC").size()
    prop = symbol.symbolLayer(0).dataDefinedProperties().property(compat.symbol_layer_property("Size"))
    sizes = []
    for feature in [*layer.getFeatures(), None]:
        context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
        if feature is not None:
            context.setFeature(feature)
        sizes.append(prop.valueAsDouble(context, -1)[0])
    assert sizes == pytest.approx([3 * base, 0, base, 3 * base, base])
    assert not dictionary.unscaled(symbol).symbolLayer(0).dataDefinedProperties().property(compat.symbol_layer_property("Size")).isActive()
    with pytest.raises(ValueError, match="escala"):
        dictionary.build_dictionary(layer, style, ["tipo", "material"], scaling='"tipo" +')


def test_scaling_in_panel_does_not_accumulate(layer, style):
    from owen.simbologia import compat
    from owen.simbologia.core.state import load_config
    from owen.simbologia.ui.dock import SymbologyDock

    dock = SymbologyDock(None)
    dock.set_layer(layer)
    panel = dock.panel_for("dictionary")
    panel.style = style
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("dictionary"))
    panel.fields[0].setField("tipo")
    panel.fields[1].setField("material")
    panel.scaling.setExpression('length("material")')
    dock.scale_panel.load({"enabled": True, "mode": "percent", "stops": [[1000, 200], [5000, 100]]})
    key = compat.symbol_layer_property("Size")
    texts = []
    for _ in range(3):
        dock.apply_timer.stop()
        dock.apply()
        assert dock.message_bar.currentItem() is None, dock.message_bar.currentItem().text()
        categories = layer.renderer().categories()
        symbol = categories[-1].symbol()
        texts.append(symbol.symbolLayer(0).dataDefinedProperties().property(key).expressionString())
        dock.set_layer(None)
        dock.set_layer(layer)
        assert panel.scaling.currentField()[0] == 'length("material")'
    assert texts[0].count("sa_factor'") == 1 and texts[0] == texts[1] == texts[2]
    assert load_config(layer)["scaling_is_expression"] is True
    dock.deleteLater()
