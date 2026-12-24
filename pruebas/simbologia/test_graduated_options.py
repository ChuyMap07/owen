"""Graduados: insertar y combinar cortes, corte crítico, fuera de rango, exclusión y muestra."""

import json

import pytest
from conftest import HAS_QGIS, make_layer

from owen.simbologia.core import classification as cls
from owen.simbologia.core import expressions as ex

needs_qgis = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


# -- motor (Python puro) -------------------------------------------------------------
def test_insert_and_merge_breaks():
    base = cls.Classification(0.0, [10.0, 20.0, 30.0])
    split, index = cls.insert_break(base, 15)
    assert (split.minimum, split.breaks, index) == (0.0, [10.0, 15.0, 20.0, 30.0], 1)
    for wrong in (0, 10, 30, 99):
        with pytest.raises(ValueError):
            cls.insert_break(base, wrong)
    assert cls.merge_classes(split, 1, 2).breaks == base.breaks
    assert cls.merge_classes(base, 0, 2).breaks == [30.0]
    with pytest.raises(ValueError):
        cls.merge_classes(base, 2, 3)


def test_custom_breaks_do_not_extend_and_count_outside():
    classification = cls.custom_breaks(5, [20, 10])
    assert classification.breaks == [10, 20]
    assert cls.class_counts_and_outside([1, 5, 10, 11, 20, 21], classification) == ([2, 2], 2)
    with pytest.raises(ValueError):
        cls.custom_breaks(15, [10, 20])


def test_ramp_positions_with_critical_break():
    assert cls.ramp_positions(4, 1) == pytest.approx(cls.ramp_positions(4))  # simétrico: igual que sin corte
    assert cls.ramp_positions(4, 0) == pytest.approx([0, 0.6, 0.8, 1])
    assert cls.ramp_positions(4, 3) == cls.ramp_positions(4)  # el último corte no puede ser crítico
    assert cls.ramp_positions(1) == [0.0]


def test_sample_keeps_extremes():
    sample = cls.sample_values(range(100000), 1000)
    assert (len(sample), sample[0], sample[-1]) == (1000, 0, 99999)
    assert len(cls.sample_values(range(100), 0)) == 100


def test_guarded_expression():
    assert ex.guarded_expression('"a"') == '"a"'
    assert ex.guarded_expression('"a"', '"a" = 0') == 'CASE WHEN ("a" = 0) THEN NULL ELSE "a" END'


# -- panel -----------------------------------------------------------------------------
@pytest.fixture
def dock(qgis_app):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    yield widget
    widget.deleteLater()


def open_panel(dock, layer, renderer_id="graduated_colors"):
    dock.set_layer(layer)
    combo = dock.renderer_combo
    combo.setCurrentIndex(combo.findData(renderer_id))
    panel = dock.current_panel()
    assert panel.renderer_id == renderer_id
    panel.field_widget.setField("pob")
    panel.method.setCurrentIndex(panel.method.findData("equal_interval"))
    panel.classes.setValue(3)  # 10 – 140 – 270 – 400
    return panel


def apply(dock):
    dock.apply_timer.stop()
    dock.apply()


def drawn_labels(layer):
    """``{pob: etiqueta de la clase que QGIS le asigna}`` (``None`` = no se dibuja)."""
    from qgis.core import QgsExpressionContext, QgsExpressionContextUtils, QgsRenderContext

    renderer = layer.renderer().clone()
    context = QgsRenderContext()
    expression_context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    context.setExpressionContext(expression_context)
    renderer.startRender(context, layer.fields())
    ranges = {r.symbol().color().name(): r.label() for r in renderer.ranges()}
    result = {}
    for feature in layer.getFeatures():
        context.expressionContext().setFeature(feature)
        symbol = renderer.symbolForFeature(feature, context)
        value = feature["pob"]
        result[value if isinstance(value, float) else None] = ranges[symbol.color().name()] if symbol else None
    renderer.stopRender(context)
    return result


@needs_qgis
def test_panel_insert_merge_keeps_edits(dock):
    layer = make_layer()
    panel = open_panel(dock, layer)
    panel.tree.topLevelItem(2).setText(2, "Alta")
    panel.tree.topLevelItem(2).setCheckState(0, _unchecked())
    panel.insert_break(75)
    assert panel.method.currentData() == "manual"
    assert panel.classification.breaks == pytest.approx([75, 140, 270, 400])
    assert panel.labels[3] == "Alta"
    assert panel._visible_flags() == [True, True, True, False]
    apply(dock)
    assert [r.upperValue() for r in layer.renderer().ranges()] == pytest.approx([75, 140, 270, 400])

    panel.tree.topLevelItem(0).setSelected(True)
    panel.tree.topLevelItem(2).setSelected(True)
    assert panel._merge_span() is None  # no son contiguas
    panel.tree.topLevelItem(1).setSelected(True)
    panel._merge_selected()
    assert panel.classification.breaks == pytest.approx([270, 400])
    assert panel.labels == ["≤ 270.00", "Alta"]
    assert panel._visible_flags() == [True, False]


def _unchecked():
    from qgis.PyQt.QtCore import Qt

    return Qt.CheckState.Unchecked


@needs_qgis
def test_panel_critical_break(dock):
    layer = make_layer()
    panel = open_panel(dock, layer)
    ramp = panel.ramp_button.colorRamp()
    panel.set_critical(0)
    expected = [ramp.color(p).name() for p in (0, 2 / 3, 1)]
    assert [s.color().name() for s in panel.symbols] == expected
    panel.insert_break(75)  # el corte crítico sigue siendo 140
    assert panel.critical == 1
    apply(dock)
    dock.set_layer(None)
    dock.set_layer(layer)
    panel = dock.current_panel()
    assert panel.critical == 1
    panel.merge_classes(1, 2)  # se quita el propio corte crítico
    assert panel.critical is None


@needs_qgis
@pytest.mark.parametrize("renderer_id,geometry", [("graduated_colors", "Point"), ("graduated_symbols", "Polygon")])
def test_panel_out_of_range_and_exclusion(dock, renderer_id, geometry):
    rows = [(1, "A", "n", 10, 1), (2, "B", "n", 100, 1), (3, "A", "s", 400, 1), (4, "A", "s", None, 1), (5, "X", "s", 9999, 1)]
    layer = make_layer(geometry, rows)
    panel = open_panel(dock, layer, renderer_id)
    panel.exclusion.setText("\"tipo\" = 'X'")
    panel.exclusion.editingFinished.emit()
    assert panel.classification.breaks == pytest.approx([140, 270, 400])  # el 9999 ya no cuenta
    assert (panel.null_count, panel.excluded_count) == (1, 1)
    assert "1 nulos" in panel.summary.text() and "1 excluidos" in panel.summary.text()
    apply(dock)
    assert len(layer.renderer().ranges()) == 3

    panel.show_excluded.setChecked(True)
    panel.show_outside.setChecked(True)
    panel.set_minimum(50)  # deja fuera el 10
    assert "1 fuera de rango" in panel.summary.text()
    apply(dock)
    assert len(layer.renderer().ranges()) == 5
    if renderer_id == "graduated_colors":
        labels = drawn_labels(layer)
        assert labels[9999.0] == "<excluidos>"
        assert labels[10.0] == labels[None] == "<fuera de rango>"
        assert labels[100.0] == "≤ 140.00" and labels[400.0] == "270.01 - 400.00"

    dock.set_layer(None)
    dock.set_layer(layer)
    panel = dock.current_panel()
    assert panel.classification.class_count == 3 and panel.classification.minimum == 50
    assert panel.exclusion.text() == "\"tipo\" = 'X'"
    assert panel.show_excluded.isChecked() and panel.show_outside.isChecked()


@needs_qgis
def test_special_classes_survive_saving_the_style(dock):
    from qgis.PyQt.QtXml import QDomDocument
    from owen.simbologia.core import renderers

    layer = make_layer()
    panel = open_panel(dock, layer)
    panel.show_outside.setChecked(True)
    apply(dock)
    document = QDomDocument("qgis")
    layer.exportNamedStyle(document)
    copy = make_layer()
    copy.importNamedStyle(document)
    normal, excluded, outside = renderers.split_special_ranges(copy.renderer().ranges())
    assert len(normal) == 3 and excluded is None and outside is not None


@needs_qgis
def test_invalid_exclusion_is_reported(dock):
    layer = make_layer()
    panel = open_panel(dock, layer)
    for text in ('"pob" >', '"no_existe" = 1'):
        panel.exclusion.setText(text)
        panel.exclusion.editingFinished.emit()
        assert panel.summary.text().startswith("⚠")
        with pytest.raises(ValueError, match="Exclusión de datos"):
            panel.build()


@needs_qgis
def test_lowering_the_last_break_leaves_values_out(dock):
    layer = make_layer()
    panel = open_panel(dock, layer)
    panel.tree.topLevelItem(2).setText(1, "300")
    assert panel.classification.breaks == pytest.approx([140, 270, 300])
    assert "1 fuera de rango" in panel.summary.text()
    panel.tree.topLevelItem(0).setText(1, "1")  # menor que el mínimo: se rechaza
    assert panel.classification.breaks[0] == pytest.approx(140)
    assert panel.summary.text().startswith("⚠")


@needs_qgis
def test_sample_size_and_field_with_spaces(dock):
    from qgis.core import QgsFeature, QgsVectorLayer

    layer = QgsVectorLayer("Point?crs=EPSG:4326&field=mi campo:double", "x", "memory")
    features = []
    for value in range(500):
        feature = QgsFeature(layer.fields())
        feature.setAttributes([float(value)])
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    dock.set_layer(layer)
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("graduated_colors"))
    panel = dock.current_panel()
    panel.field_widget.setField("mi campo")
    assert len(panel.values) == 500
    panel.sample_size.setValue(100)
    assert (len(panel.values), panel.values[0], panel.values[-1]) == (100, 0, 499)
    assert sum(int(panel.tree.topLevelItem(i).text(3)) for i in range(5)) == 500  # el recuento es de todos
    assert "muestra de 100 de 500" in panel.summary.text()


# -- importación de .lyrx ----------------------------------------------------------------
@needs_qgis
def test_lyrx_exclusion_default_symbol_and_normalization(dock, tmp_path):
    from test_phase5_arcgis import polygon, rgb, write_lyrx

    from owen.simbologia.core import arcgis_import
    from owen.simbologia.core.state import save_config

    layer = make_layer("Polygon")
    definition = {
        "type": "CIMClassBreaksRenderer",
        "field": "pob",
        "classBreakType": "GraduatedColor",
        "normalizationType": "Field",
        "normalizationField": "area",
        "minimumBreak": 6,
        "sampleSize": 2500,
        "breaks": [
            {"upperBound": 10, "label": "Baja", "criticalBreak": True, "symbol": polygon(rgb(255, 255, 200))},
            {"upperBound": 20, "label": "Alta", "symbol": polygon(rgb(200, 0, 0))},
        ],
        "exclusionClause": "tipo = 'C'",
        "useExclusionSymbol": True,
        "exclusionLabel": "sin C",
        "exclusionSymbol": polygon(rgb(1, 2, 3)),
        "useDefaultSymbol": True,
        "defaultLabel": "resto",
        "defaultSymbol": polygon(rgb(4, 5, 6)),
    }
    renderer, config, _ = arcgis_import.renderer_from_lyrx(write_lyrx(tmp_path / "a.lyrx", definition), layer)
    layer.setRenderer(renderer)
    save_config(layer, config)
    labels = drawn_labels(layer)
    assert labels[80.0] == labels[400.0] == "sin C"
    assert labels[10.0] == "resto"  # 10 / 2 = 5, menor que el mínimo
    assert labels[45.0] == "Baja" and labels[200.0] == "Alta"
    dock.set_layer(layer)
    panel = dock.current_panel()
    assert (panel.critical, panel.sample_size.value(), panel.labels) == (0, 2500, ["Baja", "Alta"])
    assert panel.normalization.currentData() == "field|area"
    assert panel.build()[0].classAttribute() == renderer.classAttribute()

    definition["exclusionClause"] = "EXTRACT(YEAR FROM tipo) = 1"
    _, config, notes = arcgis_import.renderer_from_lyrx(write_lyrx(tmp_path / "b.lyrx", definition), layer)
    assert config["exclusion"] == "" and any("exclusión" in note for note in notes)


@needs_qgis
def test_transfer_remaps_exclusion_field(qgis_app):
    from owen.simbologia.core.transfer import remap_fields

    raw = json.dumps({"exclusion": '"pob" = 0'}).replace('"', "&quot;")
    assert "habitantes" in remap_fields(raw, {"pob": "habitantes"})


@needs_qgis
@pytest.mark.parametrize("renderer_id", ["graduated_colors", "graduated_symbols"])
def test_reverse_symbols(dock, renderer_id):
    layer = make_layer()
    panel = open_panel(dock, layer, renderer_id)

    def look():
        return [(s.color().name(), round(s.size(), 3)) for s in panel.symbols]

    before = look()
    panel.reverse_symbols()
    assert look() == before[::-1] != before
    apply(dock)
    dock.set_layer(None)
    dock.set_layer(layer)
    panel = dock.current_panel()
    panel.set_minimum(5)  # regenera los símbolos: siguen invertidos
    assert look() == before[::-1]


@needs_qgis
def test_color_target_outline(dock):
    layer = make_layer("Polygon")
    panel = open_panel(dock, layer)
    fill = panel.symbols[0].color().name()
    panel.color_target.setCurrentIndex(panel.color_target.findData("Outline"))
    template = panel.template_button.symbol()
    assert panel.symbols[0].symbolLayer(0).strokeColor().name() == fill
    assert panel.symbols[0].color().name() == template.color().name()
    apply(dock)
    dock.set_layer(None)
    dock.set_layer(layer)
    assert dock.current_panel().color_target.currentData() == "Outline"
    dock.set_layer(make_layer())
