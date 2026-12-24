"""Fase 15: editor de esquemas de color (partes con peso, Lab, HSV) y giro del bivariado."""

import pytest

from conftest import HAS_QGIS, make_layer
from test_phase2_dock import apply_now, choose, dock  # noqa: F401
from test_phase5_arcgis import style  # noqa: F401

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def test_parts_take_their_weight(qgis_app):
    from owen.simbologia.core import color_schemes as cs

    ramp = cs.build_ramp([
        cs.new_part(["#ff0000", "#00ff00"], cs.DISCRETE, 1),
        cs.new_part(["#000000", "#ffffff"], cs.CONTINUOUS, 3),
    ])
    got = {at: ramp.color(at).name() for at in (0.05, 0.2, 0.625, 1.0)}
    assert got[0.05] == "#ff0000" and got[0.2] == "#00ff00" and got[1.0] == "#ffffff"
    assert got[0.625] in ("#7f7f7f", "#808080")


def test_lab_midpoint(qgis_app):
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import color_schemes as cs

    # Valores publicados del rojo sRGB en CIE Lab (D65): 53.24, 80.09, 67.20
    assert cs.rgb_to_lab(QColor("#ff0000")) == pytest.approx((53.24, 80.09, 67.20), abs=0.05)
    middle = cs.build_ramp([cs.new_part(["#000000", "#ffffff"], space=cs.LAB)]).color(0.5)
    assert middle.red() == middle.green() == middle.blue() == pytest.approx(119, abs=1)  # L* = 50


def test_hsv_direction(qgis_app):
    from owen.simbologia.core import color_schemes as cs

    def hue(space):
        return cs.build_ramp([cs.new_part(["#ff0000", "#0000ff"], space=space)]).color(0.5).hsvHue()

    assert hue(cs.HSV) == pytest.approx(300, abs=2)
    assert hue(cs.HSV_CCW) == pytest.approx(120, abs=2)
    reversed_part = cs.reverse_parts([cs.new_part(["#ff0000", "#0000ff"], space=cs.HSV_CCW)])[0]
    assert cs.build_ramp([reversed_part]).color(0.5).hsvHue() == pytest.approx(120, abs=2)


def test_ramp_to_parts_and_back(qgis_app):
    from owen.simbologia.core import color_schemes as cs

    parts = [
        cs.new_part(["#ff0000", "#00ff00", "#0000ff"], cs.CONTINUOUS, 60),
        cs.new_part(["#111111", "#eeeeee"], cs.DISCRETE, 40),
    ]
    ramp = cs.build_ramp(parts)
    read = cs.parts_from_ramp(ramp)
    assert [(p["kind"], [c.name() for c in p["colors"]]) for p in read] == \
        [(p["kind"], [c.name() for c in p["colors"]]) for p in parts]
    assert [p["weight"] for p in read] == pytest.approx([60, 40], abs=0.1)
    again = cs.build_ramp(read)
    for i in range(21):
        a, b = ramp.color(i / 20 * 0.98 + 0.01), again.color(i / 20 * 0.98 + 0.01)
        assert max(abs(a.red() - b.red()), abs(a.green() - b.green()), abs(a.blue() - b.blue())) <= 2


def test_free_positions(qgis_app):
    from owen.simbologia.core import color_schemes as cs

    part = cs.new_part(["#000000", "#ff0000", "#ffffff"])
    cs.move_color(part, 1, 0.8)
    ramp = cs.build_ramp([part])
    assert ramp.color(0.8).name() == "#ff0000" and ramp.color(0.4).red() == pytest.approx(128, abs=1)
    read = cs.parts_from_ramp(ramp)
    assert len(read) == 1 and read[0]["positions"] == pytest.approx([0, 0.8, 1])
    assert cs.build_ramp(cs.reverse_parts([part])).color(0.2).name() == "#ff0000"
    cs.move_color(part, 1, 5)  # no pasa al vecino
    assert 0.99 < part["positions"][1] < 1
    with pytest.raises(ValueError):
        cs.move_color(part, 0, 0.5)
    part["positions"] = [0, 0.8, 1]
    cs.insert_color(part, 0, "#00ff00")
    assert part["positions"] == pytest.approx([0, 0.4, 0.8, 1])
    cs.remove_color(part, 2)
    assert part["positions"] == pytest.approx([0, 0.4, 1])


def test_dialog_moves_a_color(qgis_app, style):  # noqa: F811
    from owen.simbologia.ui.dialog_color_scheme import ColorSchemeDialog

    dialog = ColorSchemeDialog(None, True, style)
    dialog.color_list.setCurrentRow(0)
    assert not dialog.position.isEnabled()
    dialog.add_color("#ff0000")  # queda en medio y seleccionado
    assert dialog.color_list.currentRow() == 1 and dialog.position.value() == 50
    dialog.position.setValue(20)
    assert dialog.ramp().color(0.2).name() == "#ff0000"
    dialog.even_colors()
    assert dialog.ramp().color(0.5).name() == "#ff0000"


def test_dialog_edits_and_saves(qgis_app, style):  # noqa: F811
    from owen.simbologia.core import color_schemes as cs
    from owen.simbologia.ui.dialog_color_scheme import ColorSchemeDialog

    dialog = ColorSchemeDialog(None, False, style)
    dialog.color_list.setCurrentRow(1)
    dialog.add_color("#ff0000")
    dialog.kind.setCurrentIndex(dialog.kind.findData(cs.DISCRETE))
    dialog.add_part()
    dialog.weight.setValue(50)
    assert [len(p["colors"]) for p in dialog.parts] == [3, 2]
    assert dialog.parts[0]["kind"] == cs.DISCRETE and dialog.parts[1]["weight"] == 50
    dialog.accept()
    assert not dialog.saved_name and dialog.notice.text()  # sin panel que lo use, el nombre es necesario
    dialog.name_edit.setText("Mío")
    dialog.accept()
    assert style.colorRamp("Mío").color(0.01).name() == "#ffffcc"
    again = ColorSchemeDialog(None, True, style)
    again.name_edit.setText("Mío")
    again.accept()
    assert "Ya existe" in again.notice.text()  # no reemplaza un esquema guardado


def test_editor_applies_to_the_active_panel(dock):  # noqa: F811
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import color_schemes as cs

    layer = make_layer("Polygon")
    dock.set_layer(layer)
    choose(dock, "unique_values")

    dialog = dock.open_color_scheme_editor()
    assert dock.panel_stack.currentPanel() is not dock.main_panel  # dentro del panel, no en una ventana
    dialog.parts = [cs.new_part(["#ff0000", "#00ff00", "#0000ff", "#ffff00"], cs.DISCRETE)]
    dialog.accept()
    assert dock.panel_stack.currentPanel() is dock.main_panel
    apply_now(dock)
    drawn = {c.symbol().color().name() for c in layer.renderer().categories()}
    assert drawn == {QColor(c).name() for c in ("#ff0000", "#00ff00", "#0000ff", "#ffff00")}


def test_rotate_bivariate(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    panel = choose(dock, "bivariate_colors")
    before = {k: c.name() for k, c in panel.grid.colors.items()}
    n = panel.grid_size.currentData()
    panel.rotate_colors()
    after = {k: c.name() for k, c in panel.grid.colors.items()}
    assert after[(0, n - 1)] == before[(0, 0)] and after[(n - 1, n - 1)] == before[(0, n - 1)]
    for _ in range(3):
        panel.rotate_colors()
    assert {k: c.name() for k, c in panel.grid.colors.items()} == before
    panel.rotate_colors()
    panel.reset_colors()
    assert {k: c.name() for k, c in panel.grid.colors.items()} == before
