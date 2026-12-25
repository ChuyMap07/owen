"""Fase 15: igualar a un estilo, y esquemas de color y colores de un .stylx."""

import json
import sqlite3
import zlib

import pytest

from conftest import HAS_QGIS, make_layer
from test_phase2_dock import apply_now, choose, dock  # noqa: F401
from test_phase5_arcgis import style  # noqa: F401

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def fill(color):
    from qgis.core import QgsFillSymbol

    return QgsFillSymbol.createSimple({"color": color})


def colors(panel):
    return {e["values"][0]: e["symbol"].color().name() for e in panel.entries}


def rgb(*values):
    return {"type": "CIMRGBColor", "values": list(values)}


@pytest.fixture
def unique(dock):  # noqa: F811
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    return layer, choose(dock, "unique_values")


def test_match_by_name_and_keep_the_rest(dock, unique, style):  # noqa: F811
    layer, panel = unique
    before = colors(panel)
    style.addSymbol("A", fill("#ff0000"), True)
    style.addSymbol("b", fill("#00ff00"), True)  # solo cambia la mayúscula
    missing = panel.match_to_style(style=style)
    after = colors(panel)
    assert (after["A"], after["B"]) == ("#ff0000", "#00ff00")
    assert after["C"] == before["C"] and after[None] == before[None]
    assert {e["values"][0] for e in missing} == {"C", None}
    apply_now(dock)
    drawn = {c.value(): c.symbol().color().name() for c in layer.renderer().categories()}
    assert drawn["A"] == "#ff0000" and drawn["B"] == "#00ff00"


def test_match_skips_other_geometry_and_uses_the_copy(unique, style):  # noqa: F811
    from qgis.core import QgsLineSymbol

    _, panel = unique
    style.addSymbol("A", QgsLineSymbol.createSimple({"color": "#0000ff"}), True)
    style.addSymbol("A (2)", fill("#ff0000"), True)  # así queda al importar un .stylx
    panel.match_to_style(style=style)
    assert colors(panel)["A"] == "#ff0000"


def test_match_only_in_a_tag(unique, style):  # noqa: F811
    from owen.simbologia.core.style_match import symbol_entity

    _, panel = unique
    for name, color in (("A", "#ff0000"), ("B", "#00ff00")):
        style.addSymbol(name, fill(color), True)
    style.tagSymbol(symbol_entity(), "B", ["ArcGIS: Suelos"])
    missing = panel.match_to_style("ArcGIS: Suelos", style)
    assert colors(panel)["B"] == "#00ff00"
    assert "A" in {e["values"][0] for e in missing}


def test_match_uses_value_map_descriptions(unique, style):  # noqa: F811
    from qgis.core import QgsEditorWidgetSetup

    layer, panel = unique
    index = layer.fields().lookupField("tipo")
    layer.setEditorWidgetSetup(index, QgsEditorWidgetSetup("ValueMap", {"map": [{"Bosque": "A"}, {"Agua": "B"}]}))
    panel.field_widget.setField("tipo")
    style.addSymbol("Bosque", fill("#ff0000"), True)
    style.addSymbol("C", fill("#0000ff"), True)  # C no está en el mapa de valores: se busca por el valor
    panel.match_to_style(style=style)
    assert colors(panel)["A"] == "#ff0000"
    assert colors(panel)["C"] == "#0000ff"


def test_number_names():
    from owen.simbologia.core.style_match import names_for

    assert names_for(3.0) == ["3", "3.0"]
    assert names_for(None) == []


def make_stylx(path):
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE DATA (ID INTEGER PRIMARY KEY, KEY TEXT UNIQUE, CONTENT BLOB, SIZE INTEGER)")
    rows = [
        ("Dos tonos_Rampas_2", {"type": "CIMLinearContinuousColorRamp", "fromColor": rgb(255, 0, 0, 100), "toColor": rgb(0, 0, 255, 100)}),
        ("Lista_Rampas_2", {"type": "CIMFixedColorRamp", "colors": [rgb(255, 0, 0, 100), rgb(0, 255, 0, 100), rgb(0, 0, 255, 100)]}),
        ("Azar_Rampas_2", {"type": "CIMRandomHSVColorRamp", "minH": 100, "maxH": 140, "minS": 40, "maxS": 60, "minV": 80, "maxV": 100}),
        ("Rojo quemado_Colores_1", rgb(200, 50, 10, 100)),
        ("Etiqueta_Otros_9", {"type": "CIMStandardLabelPlacementProperties"}),
    ]
    for key, data in rows:
        blob = zlib.compress(json.dumps(data).encode("utf-8"))
        connection.execute("INSERT INTO DATA (KEY, CONTENT, SIZE) VALUES (?, ?, ?)", (key, blob, len(blob)))
    connection.commit()
    connection.close()


def test_stylx_ramps_and_colors(qgis_app, tmp_path, style):  # noqa: F811
    from owen.simbologia.core import arcgis_import, renderers

    make_stylx(tmp_path / "Paleta.stylx")
    report = arcgis_import.import_stylx(str(tmp_path / "Paleta.stylx"), style)
    assert sorted(report["ramps"]) == ["Azar", "Dos tonos", "Lista"]
    assert report["imported"] == [] and report["failed"] == [] and report["skipped"] == 1
    assert [(c.name(), n) for c, n in report["colors"]] == [("#c8320a", "Rojo quemado")]
    ramp = style.colorRamp("Lista")
    assert [c.name() for c in renderers.ramp_colors(ramp, 3)] == ["#ff0000", "#00ff00", "#0000ff"]
    for color in renderers.ramp_colors(style.colorRamp("Azar"), 20):
        assert 99 <= color.hsvHue() <= 141
        assert 101 <= color.hsvSaturation() <= 154 and color.value() >= 203
    assert "ArcGIS: Paleta" in style.tags()


def test_palette_is_saved_and_replaced(qgis_app, tmp_path):
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsColorSchemeRegistry

    from owen.simbologia.core.arcgis_import import save_palette

    registry = QgsColorSchemeRegistry()
    save_palette("ArcGIS: Paleta", [(QColor("#ff0000"), "Rojo")], str(tmp_path), registry)
    path = save_palette("ArcGIS: Paleta", [(QColor("#0000ff"), "Azul")], str(tmp_path), registry)
    schemes = registry.schemes()
    assert [s.schemeName() for s in schemes] == ["ArcGIS: Paleta"]
    with open(path, encoding="utf-8") as file:
        text = file.read()
    assert "Azul" in text and "Rojo" not in text
