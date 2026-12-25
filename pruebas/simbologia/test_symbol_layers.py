"""Pestañas Capas y Estructura del formato de símbolo, y efectos geométricos por capa."""

import pytest

pytest.importorskip("qgis.core")

from conftest import symbol_of  # noqa: E402
from test_phase3_dock import dock, make_layer  # noqa: E402,F401

SYMBOLS = ("Marker", "Line", "Fill")


def make_symbol(kind):
    from qgis.core import QgsFillSymbol, QgsLineSymbol, QgsMarkerSymbol

    return {"Marker": QgsMarkerSymbol, "Line": QgsLineSymbol, "Fill": QgsFillSymbol}[kind].createSimple({})


def make_page(symbol):
    from owen.simbologia.ui.symbol_properties import SymbolProperties

    received = []
    kind = {"QgsMarkerSymbol": "Point", "QgsLineSymbol": "LineString", "QgsFillSymbol": "Polygon"}[type(symbol).__name__]
    page = SymbolProperties(symbol, make_layer(kind), lambda: received.append(symbol.clone()), lambda _panel: None)
    page.tabs.setCurrentIndex(page.LAYERS)
    return page, received


@pytest.fixture(autouse=True)
def first_tab(qgis_app):
    from owen.simbologia.ui.symbol_properties import SymbolProperties

    yield
    SymbolProperties.last_tab = SymbolProperties.SYMBOL


@pytest.mark.parametrize("kind", SYMBOLS)
def test_every_layer_type_opens_and_every_control_writes(kind):
    from qgis.PyQt.QtWidgets import QCheckBox, QComboBox
    from qgis.gui import QgsColorButton, QgsDoubleSpinBox
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import layer_edit

    symbol = make_symbol(kind)
    page, received = make_page(symbol)
    types = [name for _group, names in layer_edit.layer_types(symbol) for name in names]
    assert len(types) >= 5
    for name in types:
        page.layers_page.change_type(0, name)
        assert symbol.symbolLayer(0).layerType() == name
        for label in list(page.layers_page.controls):
            control = page.layers_page.controls[label]
            before = len(received)
            if isinstance(control, QgsDoubleSpinBox):
                value = 7 if control.value() != 7 else 8
                control.setValue(value)
                assert page.layers_page.controls[label] is control and len(received) == before + 1, (name, label)
                page.layers_page.select(0)
                assert page.layers_page.controls[label].value() == value, (name, label)
            elif isinstance(control, QgsColorButton):
                control.setColor(QColor("#12ab34" if control.color().name() != "#12ab34" else "#ab1234"))
                assert len(received) > before
            elif isinstance(control, QCheckBox):
                control.toggle()
                assert len(received) > before
            elif isinstance(control, QComboBox):
                control.setCurrentIndex(control.count() - 1)
                control.activated.emit(control.count() - 1)
                page.layers_page.select(0)
                assert page.layers_page.controls[label].currentIndex() == control.count() - 1, (name, label)
    assert page.minimumSizeHint().width() <= 340


def test_replaced_layers_are_let_go():
    """QGIS reutiliza la memoria de la capa anterior: si Python la conserva, la siguiente sale con el tipo equivocado."""
    import gc

    from qgis.core import QgsSymbolLayer

    symbol = make_symbol("Fill")
    page, _received = make_page(symbol)
    kinds = ("SimpleLine", "MarkerLine", "HashLine", "ArrowLine", "SimpleFill", "GradientFill", "LinePatternFill", "ShapeburstFill")
    gc.collect()
    before = {id(x) for x in gc.get_objects() if isinstance(x, QgsSymbolLayer)}
    for kind in kinds:
        page.layers_page.change_type(0, kind)
    gc.collect()
    kept = [type(x).__name__ for x in gc.get_objects() if isinstance(x, QgsSymbolLayer) and id(x) not in before]
    assert len(kept) <= 2, kept


def test_nested_marker_and_gradient_fields():
    """El marcador de una trama se edita en el mismo panel, y los dos colores del gradiente van juntos."""
    from qgis.PyQt.QtGui import QColor

    symbol = make_symbol("Fill")
    page, _received = make_page(symbol)
    page.layers_page.change_type(0, "PointPatternFill")
    controls = page.layers_page.controls
    controls["Apariencia/Tamaño"].setValue(5)
    controls["Apariencia/Color del contorno"].setColor(QColor("#102030"))
    controls["Ubicación de marcador/Paso X"].setValue(9)
    controls["Ubicación de marcador/Cambiar las filas impares"].setChecked(True)
    layer = symbol.symbolLayer(0)
    inner = layer.subSymbol()
    assert inner.size() == 5 and inner.symbolLayer(0).strokeColor().name() == "#102030"
    assert (layer.distanceX(), layer.displacementX()) == (9, 4.5)
    page.layers_page.change_type(0, "GradientFill")
    controls = page.layers_page.controls
    controls["Apariencia/Colores"].buttons[1].setColor(QColor("#00ff00"))
    assert symbol.symbolLayer(0).color2().name() == "#00ff00"
    choose = controls["Patrón/Dirección"]
    choose.activated.emit(1)
    page.layers_page.select(0)
    assert page.layers_page.controls["Patrón/Dirección"].currentText() == "Circular"


def test_ellipse_marker_uses_its_own_shapes():
    from qgis.core import QgsEllipseSymbolLayer

    page, _received = make_page(make_symbol("Marker"))
    page.layers_page.change_type(0, "EllipseMarker")
    combo = page.layers_page.controls["Apariencia/Forma"]
    combo.activated.emit(combo.findText("Estrella"))
    assert QgsEllipseSymbolLayer.encodeShape(page.symbol.symbolLayer(0).shape()) == "star"


def test_marker_outline_in_symbol_tab():
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import class_table

    symbol = make_symbol("Marker")
    fill = symbol.color().name()
    page, received = make_page(symbol)
    page.tabs.setCurrentIndex(page.SYMBOL)
    page._edit(lambda: page._paint(QColor("#ff0000"), class_table.OUTLINE))
    assert symbol.symbolLayer(0).strokeColor().name() == "#ff0000" and symbol.color().name() == fill and received


def test_dash_template_and_bad_text():
    page, _received = make_page(make_symbol("Line"))
    box = page.layers_page.controls["Efecto Guión/Plantilla de guiones"]
    box.setText("5, 2")
    box.editingFinished.emit()  # la coma es decimal: «5.» y «2»
    layer = page.symbol.symbolLayer(0)
    assert layer.useCustomDashPattern() and layer.customDashVector() == [5, 2]
    box.setText("cinco")
    box.editingFinished.emit()
    assert page.symbol.symbolLayer(0).customDashVector() == [5, 2] and box.styleSheet()
    box.setText("")
    box.editingFinished.emit()
    assert not page.symbol.symbolLayer(0).useCustomDashPattern()


def test_structure_adds_moves_and_removes_layers_and_effects():
    from owen.simbologia.ui.panel_effects import EFFECTS

    symbol = make_symbol("Fill")
    page, received = make_page(symbol)
    page.tabs.setCurrentIndex(page.STRUCTURE)
    page.structure_page.add_layer("SimpleLine")
    assert [symbol.symbolLayer(i).layerType() for i in range(2)] == ["SimpleFill", "SimpleLine"]
    page.structure_page.duplicate(1)
    assert symbol.symbolLayerCount() == 3
    page.structure_page.remove(2)
    page.structure_page.move(1, 0)
    assert symbol.symbolLayer(0).layerType() == "SimpleLine"
    page.structure_page.move(0, 1)

    page.structure_page.add_native([1], "dashes")
    page.structure_page.add_native([1], "offset")
    page.structure_page.add_effect([1], next(entry for entry in EFFECTS if entry[1] == "CIMGeometricEffectWave"))
    names = [name for name, _clear in page.structure_page.blocks[1].effect_rows]
    assert names == ["Desplazamiento", "Guión", "Onda"]
    assert symbol.symbolLayer(1).layerType() == "GeometryGenerator"

    page.tabs.setCurrentIndex(page.LAYERS)
    assert page.current_layer == 1 and page.layers_page.rows[1].kind.currentData() == "SimpleLine"
    page.layers_page.controls["Onda/Amplitud"].setValue(6)
    assert "3.0)" in symbol.symbolLayer(1).geometryExpression()  # la mitad de la amplitud
    page.layers_page.rows[1].lock.setChecked(True)
    assert symbol.symbolLayer(1).isLocked()

    page.tabs.setCurrentIndex(page.STRUCTURE)
    page.structure_page.blocks[1].effect_rows[2][1]()  # quitar la onda
    assert symbol.symbolLayer(1).layerType() == "SimpleLine" and symbol.symbolLayer(1).isLocked()
    assert symbol.symbolLayer(1).useCustomDashPattern() and symbol.symbolLayer(1).offset() == -1
    while symbol.symbolLayerCount() > 1:
        page.structure_page.remove(1)
    page.structure_page.remove(0)
    assert symbol.symbolLayerCount() == 1 and received


def test_every_effect_draws_something():
    """Cada efecto que se ofrece para un trazo o un relleno da una geometría."""
    from qgis.core import QgsExpression, QgsExpressionContext, QgsFeature, QgsFillSymbol, QgsGeometry, QgsLineSymbol
    from owen.simbologia.core import layer_edit
    from owen.simbologia.ui.panel_effects import EFFECTS

    shapes = {"Line": "LineString(0 0, 100 0, 100 60)", "Fill": "Polygon((0 0, 100 0, 100 60, 0 60, 0 0))"}
    cases = [(QgsLineSymbol.createSimple({}), "Line"), (QgsFillSymbol.createSimple({}), "Fill"),
             (symbol_of(QgsFillSymbol, [layer_edit.new_layer("SimpleLine")]), "Fill")]
    for symbol, shape in cases:
        original = symbol.symbolLayer(0).layerType()
        for name, kind, params in layer_edit.effects_for(symbol.symbolLayer(0), EFFECTS):
            effect = {"type": kind, **{p[0]: p[2] for p in params}}
            layer_edit.set_effects(symbol, 0, lambda _layer, effects: effects.append(effect))
            feature = QgsFeature()
            feature.setGeometry(QgsGeometry.fromWkt(shapes[shape]))
            context = QgsExpressionContext()
            context.setFeature(feature)
            context.setGeometry(feature.geometry())
            result = QgsExpression(symbol.symbolLayer(0).geometryExpression()).evaluate(context)
            assert result is not None and not result.isEmpty(), (original, name)
            layer, effects = layer_edit.unwrap(symbol.symbolLayer(0))
            assert layer.layerType() == original and effects == [effect]
            layer_edit.set_effects(symbol, 0, lambda _layer, effects: effects.clear())
            assert symbol.symbolLayer(0).layerType() == original


def test_effects_survive_the_trip_to_arcgis():
    from qgis.core import QgsLineSymbol
    from owen.simbologia.core import cim, cim_export, layer_edit

    symbol = QgsLineSymbol.createSimple({"line_width": "2"})
    effect = {"type": "CIMGeometricEffectScale", "XScaleFactor": 2.0, "YScaleFactor": 3.0}
    layer_edit.set_effects(symbol, 0, lambda _layer, effects: effects.append(effect))
    notes = []
    exported = cim_export.symbol_to_cim(symbol, notes)
    assert exported["symbolLayers"][0]["effects"][-1] == effect and not notes
    back = cim.convert_symbol(exported)
    layer, effects = layer_edit.unwrap(back.symbolLayer(0))
    assert effects == [effect] and layer.layerType() == "SimpleLine"
    assert "scale($geometry, 2.0, 3.0)" in back.symbolLayer(0).geometryExpression()


def test_native_editors_open_on_demand(dock):  # noqa: F811
    symbol = make_symbol("Line")
    page, _received = make_page(symbol)
    page.layers_page.native_box.header.setChecked(True)
    assert page.layers_page.native is not None
    page.layers_page.native.changed.emit()
    page.tabs.setCurrentIndex(page.STRUCTURE)
    page.editor.widgetChanged.emit()
    assert sorted(page.structure_page.blocks) == [0]
