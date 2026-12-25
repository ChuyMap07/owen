"""Fase 15: efectos geométricos por capa de símbolo."""

import pytest

from conftest import HAS_QGIS, make_layer
from test_phase2_dock import apply_now, choose, dock, reload  # noqa: F401

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

WAVE = {"type": "CIMGeometricEffectWave", "period": 8, "amplitude": 3}


def two_lines():
    from qgis.core import QgsLineSymbol, QgsMarkerLineSymbolLayer

    symbol = QgsLineSymbol.createSimple({"color": "#ff0000", "width": "2"})
    symbol.appendSymbolLayer(QgsMarkerLineSymbolLayer(True, 7.5))
    return symbol


def generators(symbol):
    return [symbol.symbolLayer(i).layerType() == "GeometryGenerator" for i in range(symbol.symbolLayerCount())]


def test_effect_on_one_layer_keeps_its_options(qgis_app):
    from owen.simbologia.core import cim

    symbol = two_lines()
    before = [symbol.symbolLayer(i).properties() for i in range(2)]
    assert cim.apply_line_effects(symbol, [dict(WAVE, symbolLayer=1)]) == []
    assert generators(symbol) == [False, True]
    assert symbol.symbolLayer(1).subSymbol().symbolLayer(0).layerType() == "MarkerLine"
    cim.clear_line_effects(symbol)
    assert [symbol.symbolLayer(i).properties() for i in range(2)] == before


def test_general_and_layer_effects_keep_their_order(qgis_app):
    from owen.simbologia.core import cim, line_effects

    move = {"type": "CIMGeometricEffectMove", "offsetX": 3, "offsetY": 0}
    symbol = two_lines()
    cim.apply_line_effects(symbol, [move, dict(WAVE, symbolLayer=1)])
    assert symbol.symbolLayer(0).geometryExpression().endswith(line_effects.build_expression([move])[0])
    assert symbol.symbolLayer(1).geometryExpression().endswith(line_effects.build_expression([move, WAVE])[0])


def outline_pixels(symbol):
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor, QImage, QPainter
    from qgis.core import QgsFeature, QgsFields, QgsGeometry, QgsMapSettings, QgsRectangle, QgsRenderContext

    settings = QgsMapSettings()
    settings.setOutputSize(QSize(100, 100))
    settings.setExtent(QgsRectangle(0, 0, 100, 100))
    image = QImage(100, 100, QImage.Format.Format_ARGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    context = QgsRenderContext.fromMapSettings(settings)
    context.setPainter(painter)
    feature = QgsFeature()
    feature.setGeometry(QgsGeometry.fromWkt("POLYGON((20 20, 80 20, 80 80, 20 80, 20 20))"))
    context.expressionContext().setFeature(feature)
    symbol.startRender(context, QgsFields())
    symbol.renderFeature(feature, context)
    symbol.stopRender(context)
    painter.end()
    return sum(image.pixelColor(x, y).name() == "#ff0000" for x in range(100) for y in range(100))


def test_cut_on_polygon_outline_leaves_the_fill(qgis_app):
    from qgis.core import QgsFillSymbol, QgsSimpleLineSymbolLayer
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import cim

    symbol = QgsFillSymbol.createSimple({"color": "#0000ff", "outline_style": "no"})
    symbol.appendSymbolLayer(QgsSimpleLineSymbolLayer(QColor("#ff0000"), 0.8))
    full = outline_pixels(symbol)
    cim.apply_line_effects(symbol, [{"type": "CIMGeometricEffectCut", "beginCut": 90, "endCut": 0, "symbolLayer": 1}])
    assert generators(symbol) == [False, True]
    cut = outline_pixels(symbol)
    assert full * 0.35 < cut < full * 0.65  # 90 pt son 120 de los 240 px del perímetro
    cim.clear_line_effects(symbol)
    assert outline_pixels(symbol) == full


def test_panel_targets_edits_and_reorders(dock):  # noqa: F811
    layer = make_layer("LineString")
    layer.renderer().setSymbol(two_lines())
    dock.set_layer(layer)
    choose(dock, "single_symbol")
    panel = dock.effects_panel
    names = [panel.target.itemText(i) for i in range(panel.target.count())]
    assert len(names) == 3 and names[1].startswith("Capa 2") and names[2].startswith("Capa 1")
    panel.target.setCurrentIndex(1)
    panel.add_effect()
    panel.target.setCurrentIndex(0)
    panel.combo.setCurrentIndex(panel.combo.findText("Mover"))
    panel.add_effect()
    assert [e.get("symbolLayer") for e in panel.effects()] == [1, None]
    panel.list.setCurrentRow(0)
    assert panel.combo.currentText() == "Onda" and panel.target.currentData() == 1
    panel.spins["amplitude"].setValue(7)
    panel.change_selected()
    panel.move_selected(1)
    assert [e["type"] for e in panel.effects()] == ["CIMGeometricEffectMove", "CIMGeometricEffectWave"]
    assert panel.effects()[1]["amplitude"] == 7
    saved = panel.effects()
    dock.apply_effects(saved)
    assert generators(layer.renderer().symbol()) == [True, True]
    dock.set_layer(None)
    dock.set_layer(layer)
    assert dock.effects_panel.effects() == saved
    assert dock.effects_panel.target.count() == 3
    dock.clear_effects()
    assert generators(layer.renderer().symbol()) == [False, False]
