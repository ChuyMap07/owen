"""Fase 7 en el panel completo: ráster (discreto, campo vectorial, gamma, transparencia), historial y transferencia."""

import pytest

from conftest import HAS_QGIS, make_layer, make_raster
from test_phase7_raster import field_raster

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


@pytest.fixture
def dock(qgis_app):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    yield widget
    widget.deleteLater()


@pytest.fixture
def raster(qgis_app, tmp_path):
    return make_raster(tmp_path / "prueba.tif", bands=3)


def apply_now(dock):
    dock.apply_timer.stop()
    dock.apply()
    item = dock.message_bar.currentItem()
    assert item is None, item.text()


def choose(dock, renderer_id):
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData(renderer_id))
    apply_now(dock)
    return dock.current_panel()


def reload(dock, layer):
    dock.set_layer(None)
    dock.set_layer(layer)
    return dock.current_panel()


def test_stretch_gamma_invert_equalize_roundtrip(dock, raster):
    dock.set_layer(raster)
    panel = choose(dock, "raster_stretch")
    panel.gamma.setValue(2.0)
    panel.invert.setChecked(True)
    apply_now(dock)
    panel = reload(dock, raster)
    assert panel.gamma.value() == 2.0 and panel.invert.isChecked()
    panel.stretch.setCurrentIndex(panel.stretch.findData("equalize"))
    apply_now(dock)
    assert not panel.gamma.isEnabled()  # la ecualización ya reparte por frecuencia
    assert len(raster.renderer().shader().rasterShaderFunction().colorRampItemList()) > 2


def test_discrete_roundtrip(dock, raster):
    dock.set_layer(raster)
    panel = choose(dock, "raster_discrete")
    panel.colors.setValue(5)
    panel.repeat.setChecked(False)
    apply_now(dock)
    items = raster.renderer().shader().rasterShaderFunction().colorRampItemList()
    assert len(items) == 5
    panel = reload(dock, raster)
    assert panel.renderer_id == "raster_discrete" and panel.colors.value() == 5
    assert panel.minimum.value() == pytest.approx(0) and panel.maximum.value() == pytest.approx(99)


def test_discrete_repeats_colors_like_arcgis(dock, raster):
    """Medido en ArcGIS Pro 3.4: el color es el resto de dividir la parte entera del valor entre el número de colores."""
    dock.set_layer(raster)
    panel = choose(dock, "raster_discrete")
    panel.colors.setValue(8)
    assert panel.repeat.isChecked()
    apply_now(dock)
    function = raster.renderer().shader().rasterShaderFunction()

    def color(value):
        done, *channels = function.shade(value)
        return done, tuple(channels[:3])

    assert color(3.0) == color(3.9) == color(11.0) == color(99.5) and color(3.0) != color(4.0) and color(3.0)[0]
    panel = reload(dock, raster)
    assert panel.repeat.isChecked() and panel.colors.value() == 8


def test_raster_transparency(dock, raster):
    dock.set_layer(raster)
    assert dock.raster_opacity_row.isVisibleTo(dock)
    choose(dock, "raster_stretch")
    dock.raster_transparency.setValue(40)
    apply_now(dock)
    assert raster.renderer().opacity() == pytest.approx(0.6)
    reload(dock, raster)
    assert dock.raster_transparency.value() == 40
    dock.set_layer(make_layer("Point"))
    assert not dock.raster_opacity_row.isVisibleTo(dock)


def test_vector_field_panel_creates_layer_without_touching_raster(dock, qgis_app, tmp_path):
    from qgis.core import QgsProject

    layer = field_raster(tmp_path, 5, 90)
    QgsProject.instance().addMapLayer(layer)
    dock.set_layer(layer)
    before = layer.renderer().type()
    view = dock.renderer_combo.view()
    index = dock.renderer_combo.findData("raster_vector_field")
    assert not view.isRowHidden(index) and dock.renderer_combo.model().item(index).isEnabled()
    panel = choose(dock, "raster_vector_field")  # elegirlo no cambia el ráster
    assert layer.renderer().type() == before
    panel.step.setValue(2)
    created = []
    panel.createRequested.connect(lambda options: created.append(options))
    panel._request()
    assert created and created[0]["step"] == 2
    arrows = dock.create_vector_field(created[0])
    assert arrows is not None and arrows.featureCount() > 0
    assert QgsProject.instance().mapLayer(arrows.id()) is not None
    QgsProject.instance().removeMapLayers([layer.id(), arrows.id()])


def test_vector_field_needs_two_bands(dock, tmp_path):
    single = make_raster(tmp_path / "una.tif", bands=1)
    dock.set_layer(single)
    index = dock.renderer_combo.findData("raster_vector_field")
    assert not dock.renderer_combo.model().item(index).isEnabled()


def test_undo_and_reset_in_dock(dock):
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    original = layer.renderer().type()
    choose(dock, "unique_values")
    choose(dock, "graduated_colors")
    assert layer.renderer().type() == "graduatedSymbol"
    assert dock.undo()
    assert layer.renderer().type() == "categorizedSymbol" and dock.current_panel().renderer_id == "unique_values"
    assert dock.reset_style()
    assert layer.renderer().type() == original and dock.current_panel().renderer_id == "single_symbol"
    assert not dock.undo()  # no queda nada que deshacer: se avisa
    assert dock.message_bar.currentItem() is not None


def test_more_menu_state(dock):
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    dock._update_more_menu()
    assert not dock.undo_action.isEnabled() and not dock.reset_action.isEnabled()
    choose(dock, "unique_values")
    dock._update_more_menu()
    assert dock.undo_action.isEnabled() and dock.reset_action.isEnabled()
    dock.set_layer(None)
    assert not dock.more_button.isEnabled()


def test_transfer_from_another_layer_with_mapping(dock):
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer

    source = make_layer("Polygon")
    dock.set_layer(source)
    panel = choose(dock, "unique_values")
    panel.entries[0]["label"] = "Etiqueta propia"
    dock.apply_timer.stop()
    dock.apply()
    target = QgsVectorLayer("Polygon?crs=EPSG:4326&field=categoria:string", "destino", "memory")
    feature = QgsFeature(target.fields())
    feature.setAttributes(["A"])
    feature.setGeometry(QgsGeometry.fromWkt("POLYGON((0 0,1 0,1 1,0 1,0 0))"))
    target.dataProvider().addFeatures([feature])
    dock.set_layer(target)
    assert not dock.transfer_from(source)  # sin correspondencia de campos: se pide
    assert "tipo" in dock.message_bar.currentItem().text()
    assert dock.transfer_from(source, {"tipo": "categoria"})
    attribute = target.renderer().classAttribute()  # la origen tiene nulos: coalesce("categoria", '<Nulo>')
    assert '"categoria"' in attribute and "tipo" not in attribute
    assert dock.current_panel().renderer_id == "unique_values"
    assert dock.current_panel().entries[0]["label"] == "Etiqueta propia"
    assert dock.undo()  # se puede deshacer la importación


def test_transfer_dialog_requires_all_mappings(qgis_app):
    from qgis.core import QgsVectorLayer
    from owen.simbologia.ui.dialog_transfer import TransferDialog
    from test_phase7_transfer import categorized

    source = make_layer("Polygon")
    categorized(source)
    target = QgsVectorLayer("Polygon?crs=EPSG:4326&field=categoria:string", "destino", "memory")
    dialog = TransferDialog(target, [source])
    from qgis.PyQt.QtWidgets import QDialogButtonBox

    ok = dialog.buttons.button(QDialogButtonBox.StandardButton.Ok)
    assert "tipo" in dialog.mapping_combos and not ok.isEnabled()
    combo = dialog.mapping_combos["tipo"]
    combo.setCurrentIndex(combo.findData("categoria"))
    assert ok.isEnabled() and dialog.mapping() == {"tipo": "categoria"}
    empty = TransferDialog(target, [])
    assert not empty.buttons.button(QDialogButtonBox.StandardButton.Ok).isEnabled()


def test_unknown_renderer_id_reports_instead_of_raising(dock, qgis_app):
    dock.set_layer(make_layer("Polygon"))
    dock.renderer_combo.addItem("Desconocido", "no_existe")
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.count() - 1)  # no debe lanzar
    item = dock.message_bar.currentItem()
    assert item is not None and "desconocido" in item.text().lower()
