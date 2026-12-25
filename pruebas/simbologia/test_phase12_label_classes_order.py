"""Fase 12: varias clases de etiqueta en el panel y orden de dibujo de entidades."""

import json

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


@pytest.fixture
def dock(qgis_app):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    yield widget
    widget.deleteLater()


def rules_of(layer):
    labeling = layer.labeling()
    root = labeling.rootRule()
    return [(r.description(), r.filterExpression(), r.active(), r.settings().fieldName) for r in root.children()]


def reload(dock, layer):
    dock.set_layer(None)
    dock.set_layer(layer)


# -- clases de etiqueta ----------------------------------------------------------------------------

def test_panel_creates_edits_and_removes_label_classes(dock):
    layer = make_layer("Point")
    dock.set_layer(layer)
    panel = dock.labels_panel
    panel.enabled.setChecked(True)
    panel.expression.setField("tipo")
    assert layer.labeling().type() == "simple"  # una clase sin filtro sigue siendo etiquetado simple
    panel.set_filter('"pob" > 100')
    panel.add_class("Resto")
    panel.set_filter("ELSE")
    panel.expression.setField("zona")
    panel.priority.setValue(2)
    assert rules_of(layer) == [("Clase 1", '"pob" > 100', True, "tipo"), ("Resto", "ELSE", True, "zona")]

    reload(dock, layer)
    assert [panel.class_combo.itemText(i) for i in range(panel.class_combo.count())] == ["Clase 1", "Resto"]
    assert panel.expression.currentField()[0] == "tipo" and panel.priority.value() == 5
    panel.class_combo.setCurrentIndex(1)
    assert panel.expression.currentField()[0] == "zona" and panel.priority.value() == 2
    assert panel.filter.text() == "ELSE"
    panel.class_enabled.setChecked(False)
    panel.rename_class("Los demás")
    assert rules_of(layer)[1] == ("Los demás", "ELSE", False, "zona")
    assert rules_of(layer)[0] == ("Clase 1", '"pob" > 100', True, "tipo")

    panel.remove_class()
    panel.set_filter("")
    assert layer.labeling().type() == "simple" and layer.labeling().settings().fieldName == "tipo"


def test_turning_labels_off_keeps_classes(dock):
    layer = make_layer("Point")
    dock.set_layer(layer)
    panel = dock.labels_panel
    panel.enabled.setChecked(True)
    panel.expression.setField("tipo")
    panel.add_class("Otra")
    panel.enabled.setChecked(False)
    assert not layer.labelsEnabled()
    reload(dock, layer)
    assert not panel.enabled.isChecked() and panel.class_combo.count() == 2
    panel.enabled.setChecked(True)
    assert layer.labelsEnabled() and len(rules_of(layer)) == 2


def test_each_class_keeps_its_text_options(dock):
    layer = make_layer("Point")
    dock.set_layer(layer)
    panel = dock.labels_panel
    panel.enabled.setChecked(True)
    panel.expression.setField("tipo")
    panel.abbreviations.setPlainText("Avenida=Av.")
    panel.add_class("Otra")
    panel.abbreviations.setPlainText("")
    reload(dock, layer)
    assert panel.abbreviations.toPlainText() == "Avenida=Av." and panel.expression.currentField()[0] == "tipo"
    panel.class_combo.setCurrentIndex(1)
    assert panel.abbreviations.toPlainText() == ""
    panel.abbreviations.setPlainText("sin signo igual")
    panel.class_combo.setCurrentIndex(0)  # no deja salir con un dato no válido
    assert panel.class_combo.currentIndex() == 1 and "palabra=abreviatura" in panel.note.text()


def test_key_numbers_continue_between_classes(qgis_app):
    from owen.simbologia.core import labels

    layer = make_layer("Point")
    config = [
        {"name": "a", "expression": "tipo", "filter": '"zona" = \'norte\'', "key_numbers": True},
        {"name": "b", "expression": "tipo", "filter": '"zona" = \'este\'', "key_numbers": True},
    ]
    pairs = labels.key_pairs(layer, config)
    assert [number for number, _ in pairs] == [1, 2, 3]
    assert sorted(text for _, text in pairs[:2]) == ["A", "B"] and pairs[2] == [3, "C"]
    labels.apply_labels(layer, config)
    assert "'C', '3'" in rules_of(layer)[1][3]
    classes, _ = labels.read_label_classes(layer)
    assert [c["expression"] for c in classes] == ["tipo", "tipo"] and classes[1]["key_numbers"] is True


def test_invalid_filter_is_reported(qgis_app):
    from owen.simbologia.core import labels

    notes = labels.apply_labels(make_layer("Point"), [{"name": "Mala", "expression": "tipo", "filter": '"pob" >'}])
    assert any("Mala" in note and "no es válida" in note for note in notes)


def test_nested_qgis_rules_are_not_edited(dock):
    from qgis.core import QgsPalLayerSettings, QgsRuleBasedLabeling

    layer = make_layer("Point")
    root = QgsRuleBasedLabeling.Rule(None)
    parent = QgsRuleBasedLabeling.Rule(QgsPalLayerSettings())
    parent.appendChild(QgsRuleBasedLabeling.Rule(QgsPalLayerSettings()))
    root.appendChild(parent)
    layer.setLabeling(QgsRuleBasedLabeling(root))
    layer.setLabelsEnabled(True)
    dock.set_layer(layer)
    assert not dock.labels_panel.enabled.isChecked() and "anidadas" in dock.labels_panel.note.text()
    assert layer.labelsEnabled() and layer.labeling().type() == "rule-based"  # solo mirar no cambia nada


def test_curved_and_callout_survive_reading(qgis_app):
    from owen.simbologia.core import labels

    layer = make_layer("LineString")
    labels.apply_labels(layer, {"expression": "tipo", "curved": True, "callout": {"type": "line"}})
    read = labels.read_labels(layer)
    assert read["curved"] is True and read["callout"] == {"type": "line"}


def write_lyrx(tmp_path, **extra):
    symbol = {"type": "CIMSymbolReference", "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [
        {"type": "CIMSolidFill", "enable": True, "color": {"type": "CIMRGBColor", "values": [255, 0, 0, 100]}}]}}
    path = tmp_path / "capa.lyrx"
    path.write_text(json.dumps({"layerDefinitions": [
        {"renderer": {"type": "CIMSimpleRenderer", "symbol": symbol}, **extra}]}), encoding="utf-8")
    return str(path)


def test_lyrx_single_class_keeps_filter_and_hidden_classes(dock, tmp_path):
    visible = {"name": "Grandes", "expression": "$feature.tipo", "whereClause": "pob > 100", "visibility": True}
    hidden = {"name": "Resto", "expression": "$feature.zona", "visibility": False}
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    assert dock.apply_lyrx(write_lyrx(tmp_path, labelClasses=[visible]))
    assert [r[:3] for r in rules_of(layer)] == [("Grandes", "pob > 100", True)]
    assert dock.apply_lyrx(write_lyrx(tmp_path, labelClasses=[visible, hidden]))
    assert [r[2] for r in rules_of(layer)] == [True, False]
    assert dock.labels_panel.class_combo.count() == 2


# -- orden de dibujo -------------------------------------------------------------------------------

def overlapping():
    """Dos polígonos iguales, uno encima del otro: ``pob`` 5 y 9 (y uno nulo si se pide)."""
    from qgis.core import QgsGeometry

    layer = make_layer("Polygon", [(1, "alto", "z", 9, 1), (2, "bajo", "z", 5, 1), (3, "nulo", "z", None, 1)])
    square = QgsGeometry.fromWkt("POLYGON((0 0, 4 0, 4 2, 0 2, 0 0))")
    layer.dataProvider().changeGeometryValues({f.id(): square for f in layer.getFeatures()})
    return layer


def by_type():
    from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory

    colors = {"alto": "#ff0000", "bajo": "#00ff00", "nulo": "#0000ff"}
    return QgsCategorizedSymbolRenderer("tipo", [
        QgsRendererCategory(name, QgsFillSymbol.createSimple({"color": color, "outline_style": "no"}), name)
        for name, color in colors.items()])


@pytest.mark.parametrize("ascending, top", [(True, "#ff0000"), (False, "#0000ff")])
def test_order_decides_which_feature_is_on_top(qgis_app, ascending, top):
    from owen.simbologia.core import drawing
    from test_phase3_core import color_at, render

    layer = overlapping()
    renderer = by_type()
    drawing.apply_drawing(renderer, {"order": [{"expression": '"pob"', "ascending": ascending}]})
    layer.setRenderer(renderer)
    image, _ = render(layer)
    assert color_at(image, 0) == top  # los nulos cuentan como el valor más bajo


def test_order_through_dock(dock):
    from owen.simbologia.core import drawing

    layer = make_layer("Polygon")
    dock.set_layer(layer)
    panel = dock.drawing_panel
    row = panel.add_order()
    row.field.setField("pob")
    row.direction.setCurrentIndex(1)
    panel.add_order().field.setField("tipo")
    dock.apply()
    expected = [{"expression": '"pob"', "ascending": False}, {"expression": '"tipo"', "ascending": True}]
    assert drawing.read_order(layer.renderer()) == expected
    reload(dock, layer)
    assert panel.config()["order"] == expected
    for row in list(panel.order_rows):
        panel.remove_order(row)
    dock.apply()
    assert not layer.renderer().orderByEnabled()


def test_order_set_in_qgis_is_kept(dock):
    from owen.simbologia.core import drawing
    from test_phase3_core import red_fill

    layer = make_layer("Polygon")
    layer.setRenderer(drawing.apply_order(red_fill(), [{"expression": '"pob" * 2', "ascending": True}]))
    dock.set_layer(layer)
    dock.apply()
    assert drawing.read_order(layer.renderer()) == [{"expression": '"pob" * 2', "ascending": True}]


def test_order_from_lyrx(dock, tmp_path):
    from owen.simbologia.core import arcgis_import, drawing

    layer = make_layer("Polygon")
    dock.set_layer(layer)
    path = write_lyrx(tmp_path, featureSortInfos=[
        {"type": "CIMFeatureSortInfo", "fieldName": "POB", "sortDirection": "Descending"},
        {"type": "CIMFeatureSortInfo", "fieldName": "falta", "sortDirection": "Ascending"}])
    assert dock.apply_lyrx(path)
    assert drawing.read_order(layer.renderer()) == [{"expression": '"pob"', "ascending": False}]
    dock.apply()  # editar después de importar no pierde el orden
    assert drawing.read_order(layer.renderer()) == [{"expression": '"pob"', "ascending": False}]
    assert any("falta" in note for note in arcgis_import.renderer_from_lyrx(path, layer)[2])


def test_invalid_order_is_rejected(qgis_app):
    from owen.simbologia.core import drawing

    with pytest.raises(ValueError, match="Orden de dibujo"):
        drawing.validate({"order": [{"expression": '"pob" +'}]})


@pytest.mark.parametrize("geometry", ["Point", "LineString", "Polygon"])
def test_labels_and_effects_tabs_fit_a_narrow_panel(dock, geometry):
    dock.set_layer(make_layer(geometry))
    for tool in ("labels", "effects"):
        assert dock.tools[tool].minimumSizeHint().width() <= 360  # 380 menos la barra de desplazamiento
