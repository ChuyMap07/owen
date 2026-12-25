"""Fase 12: tabla de clases de Valores únicos (menú Más, encabezados, color a relleno o contorno)."""

import pytest

from conftest import HAS_QGIS, make_layer
from test_phase2_dock import apply_now, choose, dock, reload  # noqa: F401

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def values(panel):
    return [e["values"][0] for e in panel.entries]


def select(panel, *indexes):
    from owen.simbologia.ui.panel_unique import INDEX_ROLE

    panel.tree.clearSelection()
    for row in range(panel.tree.topLevelItemCount()):
        item = panel.tree.topLevelItem(row)
        if item.data(0, INDEX_ROLE) in indexes:
            item.setSelected(True)


def drawn_pixels(symbol):
    from qgis.PyQt.QtCore import QSize

    image = symbol.asImage(QSize(24, 24))
    return sum(image.pixelColor(x, y).alpha() > 0 for x in range(24) for y in range(24))


@pytest.fixture
def unique(dock):  # noqa: F811
    def start(geometry="Polygon"):
        layer = make_layer(geometry)
        dock.set_layer(layer)
        return layer, choose(dock, "unique_values")

    return start


def test_sort_by_value_label_and_count(unique):
    _, panel = unique()
    panel._sort("value", True)
    assert values(panel) == ["C", "B", "A", None]  # los nulos siempre al final
    panel._sort("count")
    assert [e["count"] for e in panel.entries] == [1, 2, 2, 3]
    panel.entries[0]["label"] = "10"
    panel.entries[1]["label"] = "9"
    panel._sort("label")
    assert [e["label"] for e in panel.entries][:2] == ["9", "10"]  # orden numérico, no de texto


def test_reverse_and_regenerate_symbols(unique):
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsGradientColorRamp

    _, panel = unique()
    panel.ramp_button.setColorRamp(QgsGradientColorRamp(QColor("#000000"), QColor("#ffffff")))
    panel._recolor()
    before = [e["symbol"].color().name() for e in panel.entries]
    order = values(panel)
    panel._reverse_symbols()
    assert [e["symbol"].color().name() for e in panel.entries] == before[::-1]
    assert values(panel) == order
    panel._regenerate()
    assert [e["symbol"].color().name() for e in panel.entries] == before


def test_ramp_only_recolors_selected_classes(unique):
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsGradientColorRamp

    _, panel = unique()
    before = [e["symbol"].color().name() for e in panel.entries]
    select(panel, 1, 2)
    panel.ramp_button.setColorRamp(QgsGradientColorRamp(QColor("#ff0000"), QColor("#0000ff")))
    panel._recolor()
    assert [e["symbol"].color().name() for e in panel.entries] == [before[0], "#ff0000", "#0000ff", before[3]]


def test_add_unlisted_values(unique, dock, monkeypatch):  # noqa: F811
    layer, panel = unique()
    select(panel, 0, 1)
    panel._remove_selected()
    seen = []
    monkeypatch.setattr(panel, "_ask_values", lambda missing, accept: seen.extend(missing) or accept(missing[:1]))
    panel._add_unlisted()
    assert seen == [("A", 3), ("B", 2)]
    assert sorted(values(panel), key=str) == ["A", "C", None]
    apply_now(dock)
    assert len(layer.renderer().categories()) == 3


def test_typed_value_is_cast_to_the_field(unique):
    _, panel = unique()
    assert panel._typed_value("Z", [], []) == [("Z", 0)]
    with pytest.raises(ValueError, match="ya tiene clase"):
        panel._typed_value("A", [], [])
    panel.field_widget.setField("pob")
    assert panel._typed_value("55.5", [], []) == [(55.5, 0)]
    with pytest.raises(ValueError, match="no es un número"):
        panel._typed_value("abc", [], [])


@pytest.mark.parametrize("geometry", ["Point", "LineString", "Polygon"])
def test_headings_roundtrip_and_native_legend(unique, dock, geometry):  # noqa: F811
    layer, panel = unique(geometry)
    select(panel, 1)
    panel._set_heading("Uno")
    select(panel, 0)
    panel._set_heading("Dos")
    apply_now(dock)
    # Sin encabezado primero; después cada grupo con su título en la leyenda nativa.
    expected = ["C", "<Nulo>", "Dos", "A", "Uno", "B"]
    assert [i.label() for i in layer.renderer().legendSymbolItems()] == expected
    categories = layer.renderer().categories()
    assert drawn_pixels(categories[2].symbol()) == 0 < drawn_pixels(categories[3].symbol())

    panel = reload(dock, layer)
    assert [(e["label"], e["heading"]) for e in panel.entries] == [("C", ""), ("<Nulo>", ""), ("A", "Dos"), ("B", "Uno")]
    assert panel.tree.topLevelItemCount() == 6
    apply_now(dock)
    assert [i.label() for i in layer.renderer().legendSymbolItems()] == expected


def test_move_rename_and_remove_heading(unique, dock, qgis_app):  # noqa: F811
    layer, panel = unique()
    select(panel, 0, 1)
    panel._set_heading("Uno")
    select(panel, 0, 1)  # las que quedaron sin encabezado, que van primero
    panel._set_heading("Dos")
    first, second = panel.entries[0]["heading"], panel.entries[-1]["heading"]
    assert {first, second} == {"Uno", "Dos"}
    select(panel, second)
    panel._move_selected(-1)
    assert [e["heading"] for e in panel.entries] == [second, second, first, first]
    assert panel._selected_headings() == [second]
    select(panel, 1)
    before = values(panel)
    panel._move_selected(1)  # una clase no salta de encabezado con las flechas
    assert values(panel) == before
    panel._rename_heading("Uno", "")
    panel._rename_heading("Dos", "Nuevo")
    assert [e["heading"] for e in panel.entries] == ["", "", "Nuevo", "Nuevo"]
    qgis_app.processEvents()  # la tabla se rehace al terminar la edición
    assert panel.tree.topLevelItemCount() == 5
    apply_now(dock)
    assert len(layer.renderer().categories()) == 5


def test_heading_symbol_stays_off_with_effects_and_filters(unique, dock):  # noqa: F811
    from owen.simbologia.core import cim, class_table, drawing

    layer, panel = unique("LineString")
    select(panel, 0)
    panel._set_heading("Grupo")
    renderer, _ = panel.build()
    drawing.apply_drawing(renderer, {"filters": [{"name": "f", "expression": "TRUE"}]})
    categories = renderer.categories()
    symbol = [c for c in categories if class_table.is_heading(c.value())][0].symbol().clone()
    cim.apply_line_effects(symbol, [{"type": "CIMGeometricEffectOffset", "offset": 2}])
    assert drawn_pixels(symbol) == 0


def test_heading_is_never_the_template_of_another_symbology(unique, dock):  # noqa: F811
    layer, panel = unique()
    select(panel, 0, 1, 2, 3)
    panel._set_heading("Todo")
    apply_now(dock)
    choose(dock, "single_symbol")
    assert panel is not dock.current_panel()
    assert drawn_pixels(layer.renderer().symbol()) > 0


def test_color_target_outline(unique, dock):  # noqa: F811
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsGradientColorRamp

    layer, panel = unique()
    fill = panel.template_button.symbol().color().name()
    panel.color_target.setCurrentIndex(panel.color_target.findData("Outline"))
    panel.ramp_button.setColorRamp(QgsGradientColorRamp(QColor("#ff0000"), QColor("#0000ff")))
    panel._recolor()
    apply_now(dock)
    categories = layer.renderer().categories()
    layers = [c.symbol().symbolLayer(0) for c in categories]
    assert layers[0].strokeColor().name() == "#ff0000" and layers[-1].strokeColor().name() == "#0000ff"
    assert {x.color().name() for x in layers} == {fill}

    panel = reload(dock, layer)
    assert panel.color_target.currentData() == "Outline"
    panel.color_target.setCurrentIndex(panel.color_target.findData("FillOutline"))
    first = panel.entries[0]["symbol"].symbolLayer(0)
    assert first.color().name() == first.strokeColor().name() == "#ff0000"


def test_color_target_only_for_polygons(unique):
    _, panel = unique("LineString")
    assert panel.color_target.isHidden()


def test_menus_build(unique):
    from qgis.PyQt.QtWidgets import QMenu

    _, panel = unique()
    select(panel, 0)
    panel._set_heading("A & B")
    menu = QMenu()
    panel._fill_menu(menu, context=True)
    assert "Agrupar valores" in [a.text() for a in menu.actions()]
    panel._fill_menu(menu)
    texts = [a.text() for a in menu.actions()]
    assert "Regenerar todos los símbolos" in texts and "Agrupar valores" not in texts


def test_lyrx_groups_become_headings(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import
    from test_phase5_arcgis import polygon, rgb, write_lyrx

    def group(heading, value):
        item = {"label": value, "symbol": polygon(rgb(200, 0, 0)), "values": [{"fieldValues": [value]}]}
        return {"heading": heading, "classes": [item]}

    def labels(name, groups):
        data = {"type": "CIMUniqueValueRenderer", "fields": ["tipo"], "groups": groups}
        renderer, _, _ = arcgis_import.renderer_from_lyrx(write_lyrx(tmp_path / name, data), make_layer("Polygon"))
        return [c.label() for c in renderer.categories()]

    assert labels("a.lyrx", [group("Uno", "A"), group("Dos", "B")]) == ["Uno", "A", "Dos", "B"]
    assert labels("b.lyrx", [group("tipo", "A")]) == ["A"]  # encabezado automático de ArcGIS
