"""Fase 15: aplicar la simbología de una capa a varias."""

import pytest

from conftest import HAS_QGIS, make_layer
from test_phase2_dock import dock  # noqa: F401
from test_phase7_transfer import categorized, other_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def test_apply_to_many_and_undo_each(dock):  # noqa: F811
    source = make_layer("Polygon")
    categorized(source)
    same, upper, lacking = other_layer(), other_layer(rename="TIPO"), other_layer(rename="clase")
    dock.set_layer(source)
    done = dock.apply_to_layers([same, lacking, upper])
    assert done == [same, upper]  # la que no tiene el campo no detiene a las demás
    assert same.renderer().classAttribute() == "tipo" and upper.renderer().classAttribute() == "TIPO"
    assert lacking.renderer().type() == "singleSymbol"
    dock.set_layer(upper)
    dock.undo()
    assert upper.renderer().type() == "singleSymbol"
    assert same.renderer().type() == "categorizedSymbol"


def test_dialog_blocks_layers_without_the_field(qgis_app):
    from qgis.PyQt.QtCore import Qt
    from owen.simbologia.ui.dialog_transfer import MultiTransferDialog

    source = make_layer("Polygon")
    categorized(source)
    good, bad = other_layer(), other_layer(rename="clase")
    dialog = MultiTransferDialog(source, [good, bad])
    ok = dialog.buttons.button(dialog.buttons.StandardButton.Ok)
    assert not ok.isEnabled()
    dialog.list.item(0).setCheckState(Qt.CheckState.Checked)
    assert dialog.selected_layers() == [good] and ok.isEnabled()
    assert "tipo" in dialog.list.item(1).text()
