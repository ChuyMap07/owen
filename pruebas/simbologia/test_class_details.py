"""Rango de escala, descripción y parche de leyenda por clase (Valores únicos y Graduados)."""

import pytest

from conftest import HAS_QGIS, make_layer
from test_phase2_dock import apply_now, choose, dock, reload  # noqa: F401

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

PANELS = ["unique_values", "graduated_colors", "graduated_symbols"]


def native_classes(layer):
    renderer = layer.renderer()
    return renderer.categories() if renderer.type() == "categorizedSymbol" else renderer.ranges()


def scales(panel):
    return [(d["min_scale"], d["max_scale"]) for _, _, d in panel.detail_rows()]


def set_scales(panel, row, minimum, maximum):
    table = panel.scales.table
    table.clearSelection()
    table.topLevelItem(row).setSelected(True)
    panel.scales.minimum.setScale(minimum)
    table.topLevelItem(row).setSelected(True)
    panel.scales.maximum.setScale(maximum)


def drawn(layer, scale):
    """Píxeles pintados con el mapa a esa escala (con el contexto del lienzo, como en QGIS)."""
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import (
        QgsExpressionContext, QgsExpressionContextUtils, QgsMapRendererCustomPainterJob, QgsMapSettings,
    )
    from qgis.PyQt.QtGui import QImage, QPainter

    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setDestinationCrs(layer.crs())
    settings.setOutputSize(QSize(200, 120))
    extent = layer.extent()
    extent.scale(1.2)
    settings.setExtent(extent)
    settings.setBackgroundColor(QColor("white"))
    context = QgsExpressionContext()  # con la lista en el constructor se cierra el QGIS 3.28 de Ubuntu
    context.appendScopes([QgsExpressionContextUtils.globalScope(), QgsExpressionContextUtils.mapSettingsScope(settings)])
    context.lastScope().setVariable("map_scale", float(scale))
    settings.setExpressionContext(context)
    image = QImage(200, 120, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    painter = QPainter(image)
    job = QgsMapRendererCustomPainterJob(settings, painter)
    job.renderSynchronously()
    painter.end()
    white = QColor("white").rgb()
    return sum(image.pixel(x, y) != white for x in range(200) for y in range(120))


@pytest.mark.parametrize("geometry", ["Point", "LineString", "Polygon"])
@pytest.mark.parametrize("renderer_id", PANELS)
def test_scale_range_roundtrip(dock, renderer_id, geometry):  # noqa: F811
    from owen.simbologia.core import class_details

    layer = make_layer(geometry)
    dock.set_layer(layer)
    panel = choose(dock, renderer_id)
    before = scales(panel)
    set_scales(panel, 1, 50000, 1000)
    expected = [before[0], (50000.0, 1000.0), *before[2:]]
    assert scales(panel) == expected
    apply_now(dock)
    classes = native_classes(layer)
    assert [class_details.read_scales(c.symbol()) for c in classes] == expected
    panel = reload(dock, layer)
    assert panel.renderer_id == renderer_id and scales(panel) == expected
    # En el panel los símbolos están limpios: editarlos no duplica el límite.
    assert all(class_details.read_scales(symbol) == (0, 0) for symbol, _, _ in panel.detail_rows())
    panel.scales.table.clearSelection()
    panel.scales.clear_limits()
    apply_now(dock)
    classes = native_classes(layer)
    assert all(class_details.read_scales(c.symbol()) == (0, 0) for c in classes)


def test_scale_range_changes_what_is_drawn(dock):  # noqa: F811
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, "unique_values")
    full = drawn(layer, 10000)
    set_scales(panel, 0, 50000, 1000)
    apply_now(dock)
    assert drawn(layer, 10000) == full
    assert 0 < drawn(layer, 100000) < full  # más lejos que la mínima: esa clase no sale
    assert 0 < drawn(layer, 500) < full  # más cerca que la máxima


def test_scale_range_and_display_filter_together(dock):  # noqa: F811
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, "unique_values")
    set_scales(panel, 0, 50000, 1000)
    dock.drawing_panel.filters_box.setChecked(True)
    dock.drawing_panel.add_filter("f", "\"tipo\" = 'A'")
    apply_now(dock)
    assert drawn(layer, 10000) > 0  # solo la clase A, dentro de su rango
    assert drawn(layer, 100000) == 0
    panel = reload(dock, layer)
    assert scales(panel)[0] == (50000.0, 1000.0)
    assert len(dock.drawing_panel.config()["filters"]) == 1
    apply_now(dock)
    assert drawn(layer, 10000) > 0 == drawn(layer, 100000)


def test_inverted_scales_are_reported(dock):  # noqa: F811
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, "unique_values")
    panel.entries[0].update(min_scale=1000.0, max_scale=50000.0)
    with pytest.raises(ValueError, match="escala máxima"):
        panel.build()


@pytest.mark.parametrize("renderer_id", PANELS)
def test_description_roundtrip(dock, renderer_id):  # noqa: F811
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, renderer_id)
    label = panel.detail_rows()[0][1]
    assert panel.tree.isColumnHidden(4)
    panel.tree.topLevelItem(0).setSelected(True)
    panel.set_detail("description", "Dato de 2020\nfuente propia")
    assert not panel.tree.isColumnHidden(4)
    apply_now(dock)
    classes = native_classes(layer)
    assert classes[0].label() == f"{label}\nDato de 2020\nfuente propia"
    panel = reload(dock, layer)
    row = panel.detail_rows()[0]
    assert row[1] == label and row[2]["description"] == "Dato de 2020\nfuente propia"


@pytest.fixture
def in_project(qgis_app):
    from qgis.core import QgsProject

    project = QgsProject.instance()

    def add(geometry):
        layer = make_layer(geometry)
        project.addMapLayer(layer)
        return layer, project.layerTreeRoot().findLayer(layer.id())

    yield add
    project.clear()


def patched_nodes(node):
    from qgis.core import QgsMapLayerLegendUtils

    return [i for i in range(12) if not QgsMapLayerLegendUtils.legendNodePatchShape(node, i).isNull()]


@pytest.mark.parametrize("renderer_id", PANELS)
def test_patch_reaches_the_native_legend(dock, in_project, renderer_id):  # noqa: F811
    from qgis.core import QgsLayerTreeModel, QgsProject

    layer, node = in_project("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, renderer_id)
    panel.tree.topLevelItem(1).setSelected(True)
    panel.set_detail("patch", "AreaCircle")
    apply_now(dock)
    assert patched_nodes(node) == [1]
    model = QgsLayerTreeModel(QgsProject.instance().layerTreeRoot())
    legend = model.layerLegendNodes(node)
    assert [i for i, n in enumerate(legend) if hasattr(n, "patchShape") and not n.patchShape().isNull()] == [1]
    panel = reload(dock, layer)
    assert panel.legend_patches()[1] == "AreaCircle"
    choose(dock, "unique_values" if renderer_id != "unique_values" else "graduated_colors")
    assert patched_nodes(node) == []


def test_patch_follows_headings_and_order(dock, in_project):  # noqa: F811
    from owen.simbologia.ui.panel_unique import INDEX_ROLE

    layer, node = in_project("LineString")
    dock.set_layer(layer)
    panel = choose(dock, "unique_values")
    panel.tree.topLevelItem(0).setSelected(True)
    panel.set_detail("patch", "LineZigZag")
    panel._set_heading("Grupo")  # A pasa al final, después de su encabezado
    apply_now(dock)
    assert panel.tree.topLevelItem(4).data(0, INDEX_ROLE) == 3
    assert patched_nodes(node) == [4]


def test_foreign_patches_are_kept(dock, in_project):  # noqa: F811
    from qgis.core import QgsMapLayerLegendUtils

    from owen.simbologia.core import class_details

    layer, node = in_project("Polygon")
    QgsMapLayerLegendUtils.setLegendNodePatchShape(node, 0, class_details.patch_shape("AreaSquare"))
    dock.set_layer(layer)
    choose(dock, "unique_values")
    assert patched_nodes(node) == [0]


@pytest.mark.parametrize("geometry", ["Point", "LineString", "Polygon"])
@pytest.mark.parametrize("renderer_id", PANELS)
def test_alternate_symbol_roundtrip(dock, renderer_id, geometry):  # noqa: F811
    from qgis.PyQt.QtGui import QColor

    layer = make_layer(geometry)
    dock.set_layer(layer)
    panel = choose(dock, renderer_id)
    count = panel.detail_rows()[0][0].symbolLayerCount()
    size = getattr(panel, "max_size", None) and panel.max_size.value()
    panel.scales.table.topLevelItem(0).setSelected(True)
    panel.scales.add_alternate()
    detail = panel.detail_rows()[0][2]
    assert (detail["min_scale"], detail["max_scale"]) == (50000.0, 0.0)
    alternate = detail["alternates"][0]
    assert (alternate["min_scale"], alternate["max_scale"]) == (0.0, 50000.0)
    alternate["symbol"].setColor(QColor("#123456"))
    alternate["symbol"].setOpacity(0.5)
    apply_now(dock)
    classes = native_classes(layer)
    assert classes[0].symbol().symbolLayerCount() == 2 * count
    panel = reload(dock, layer)
    symbol, _, detail = panel.detail_rows()[0]
    assert symbol.symbolLayerCount() == count and len(detail["alternates"]) == 1
    alternate = detail["alternates"][0]
    assert (alternate["min_scale"], alternate["max_scale"]) == (0.0, 50000.0)
    assert alternate["symbol"].color().name() == "#123456"
    assert alternate["symbol"].color().alpha() in (127, 128)  # la opacidad pasa al color
    assert size is None or panel.max_size.value() == size
    apply_now(dock)
    panel = reload(dock, layer)  # aplicar otra vez no acumula capas
    assert len(panel.detail_rows()[0][2]["alternates"]) == 1
    choose(dock, "single_symbol")
    assert layer.renderer().symbol().symbolLayerCount() <= count


def test_alternate_draws_only_in_its_range(dock):  # noqa: F811
    from qgis.PyQt.QtGui import QColor

    layer = make_layer("Point")
    dock.set_layer(layer)
    panel = choose(dock, "unique_values")
    small = drawn(layer, 10000)
    panel.scales.table.topLevelItem(0).setSelected(True)
    panel.scales.add_alternate()
    panel.entries[0]["alternates"][0]["symbol"].setSize(8)
    panel.entries[0]["alternates"][0]["symbol"].setColor(QColor("#123456"))
    apply_now(dock)
    assert drawn(layer, 10000) == drawn(layer, 50000 - 1) == small > 0
    assert drawn(layer, 50001) == drawn(layer, 1e6) > small
    dock.drawing_panel.filters_box.setChecked(True)
    dock.drawing_panel.add_filter("f", "\"pob\" > 1000")
    apply_now(dock)
    assert drawn(layer, 10000) == drawn(layer, 1e6) == 0


def test_layout_legend_shows_only_the_main_symbol(dock, in_project):  # noqa: F811
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsLayerTreeModel, QgsProject

    layer, node = in_project("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, "unique_values")
    panel.scales.table.topLevelItem(1).setSelected(True)
    panel.scales.add_alternate()
    panel.entries[1]["alternates"][0]["symbol"].setColor(QColor("#123456"))
    apply_now(dock)

    def custom():
        model = QgsLayerTreeModel(QgsProject.instance().layerTreeRoot())
        nodes = model.layerLegendNodes(node)
        return {i: n.customSymbol().color().name() for i, n in enumerate(nodes) if n.customSymbol() is not None}

    main = panel.entries[1]["symbol"].color().name()
    assert custom() == {1: main}
    QgsProject.instance().setDirty(False)
    panel = reload(dock, layer)
    assert not QgsProject.instance().isDirty()  # abrir el panel no modifica el proyecto
    panel.scales.table.topLevelItem(2).setSelected(True)
    panel.scales.remove_alternates()
    apply_now(dock)
    assert custom() == {}


def test_masks_and_levels_follow_the_layers_of_each_symbol(qgis_app):
    from qgis.core import QgsLineSymbol, QgsSimpleLineSymbolLayer, QgsSingleSymbolRenderer

    from owen.simbologia.core import class_details, drawing, masking

    road = QgsLineSymbol.createSimple({"color": "#000000"})
    road.appendSymbolLayer(QgsSimpleLineSymbolLayer())
    alternate = {"symbol": road.clone(), "min_scale": 0.0, "max_scale": 5000.0}
    symbol = class_details.set_scales(road, 5000, 0, [alternate])
    assert class_details.layer_positions(symbol) == [0, 1, 0, 1]
    renderer = QgsSingleSymbolRenderer(symbol.clone())
    drawing.enable_symbol_levels(renderer)
    result = renderer.symbol()
    assert [result.symbolLayer(i).renderingPass() for i in range(4)] == [0, 1, 0, 1]
    masking.mask_symbol(symbol, "geom_from_wkt('POLYGON((0 0, 1 0, 1 1, 0 0))')", only=[1])
    kinds = [symbol.symbolLayer(i).layerType() for i in range(4)]
    assert kinds == ["SimpleLine", "GeometryGenerator"] * 2


def test_alternate_ranges_stay_joined(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    panel = choose(dock, "unique_values")
    page = panel.scales

    def ranges():
        entry = panel.entries[0]
        return [(d["min_scale"], d["max_scale"]) for d in (entry, *entry["alternates"])]

    page.table.topLevelItem(0).setSelected(True)
    page.add_alternate()
    page.minimum.setScale(20000)  # el tope común se mueve en los dos
    assert ranges() == [(20000.0, 0.0), (0.0, 20000.0)]
    page.table.clearSelection()
    page.table.topLevelItem(1).setSelected(True)
    page.add_alternate()
    assert ranges() == [(20000.0, 0.0), (50000.0, 20000.0), (0.0, 50000.0)]
    page.remove_alternates()
    assert ranges() == [(50000.0, 0.0), (0.0, 50000.0)]
    page.table.topLevelItem(1).setSelected(True)
    page.remove_alternates()
    assert ranges() == [(0.0, 0.0)]


def test_overlapping_ranges_are_reported(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    panel = choose(dock, "unique_values")
    entry = panel.entries[0]
    entry["alternates"] = [{"symbol": entry["symbol"].clone(), "min_scale": 0.0, "max_scale": 1000.0}]
    with pytest.raises(ValueError, match="se enciman"):
        panel.build()


@pytest.mark.parametrize("geometry", ["LineString", "Polygon"])
def test_custom_patch_from_selected_feature(dock, in_project, geometry):  # noqa: F811
    layer, node = in_project(geometry)
    dock.set_layer(layer)
    panel = choose(dock, "unique_values")
    panel.tree.topLevelItem(0).setSelected(True)
    layer.selectByIds([next(layer.getFeatures()).id()])
    panel.patch_from_selection()
    apply_now(dock)
    assert patched_nodes(node) == [0]
    panel = reload(dock, layer)
    assert panel.legend_patches()[0].startswith("Custom:")
    assert patched_nodes(node) == [0]


def shape_bytes(x=0.0):
    import struct

    points = [(x, 0), (x, 5), (x + 10, 5), (x, 0)]
    return struct.pack("<i4d2ii", 5, x, 0, x + 10, 5, 1, 4, 0) + b"".join(struct.pack("<2d", *p) for p in points)


@pytest.mark.parametrize("data, readable", [(shape_bytes(), True), (shape_bytes()[:-3], False), (b"otro formato", False)])
def test_lyrx_alternates_and_custom_patch(qgis_app, tmp_path, data, readable):
    import base64
    import json

    from owen.simbologia.core import arcgis_import, class_details
    from test_phase5_arcgis import polygon, rgb, write_lyrx

    item = {
        "label": "Uno", "values": [{"fieldValues": ["A"]}], "patch": "Custom",
        "customPatch": {"type": "CIMAreaLegendPatch", "geometryURI": "CIMPATH=x.bin"},
        "symbol": {**polygon(rgb(200, 0, 0)), "minScale": 5000},
        "alternateSymbols": [{**polygon(rgb(0, 0, 200)), "maxScale": 5000}],
    }
    path = write_lyrx(tmp_path / "a.lyrx", {"type": "CIMUniqueValueRenderer", "fields": ["tipo"],
                                            "groups": [{"heading": "tipo", "classes": [item]}]})
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    document["binaryReferences"] = [{"URI": "CIMPATH=x.bin", "data": base64.b64encode(data).decode()}]
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(document, handle)
    renderer, config, notes = arcgis_import.renderer_from_lyrx(path, make_layer("Polygon"))
    categories = renderer.categories()
    alternates = class_details.read_alternates(categories[0].symbol())
    assert [(a["min_scale"], a["max_scale"], a["symbol"].color().name()) for a in alternates] == [(0, 5000, "#0000c8")]
    assert class_details.without_scales(categories[0].symbol()).color().name() == "#c80000"
    assert ("patches" in config) == readable
    assert any("personalizado" in note for note in notes) != readable
    if readable:
        assert not class_details.patch_shape(config["patches"][0]).isNull()


def test_every_patch_is_a_valid_shape(qgis_app):
    from owen.simbologia.core import class_details

    for keys in class_details.PATCHES.values():
        for key in keys:
            geometry = class_details.patch_shape(key).geometry()
            assert geometry.isGeosValid() and not geometry.isEmpty(), key


def test_details_survive_table_operations(dock):  # noqa: F811
    layer = make_layer("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, "unique_values")
    panel.entries[0]["patch"] = "AreaCircle"
    panel._sort("value", True)
    assert [e["patch"] for e in panel.entries if e["values"] == ["A"]] == ["AreaCircle"]

    panel = choose(dock, "graduated_colors")
    panel.details[2].update(min_scale=5000.0, description="media")
    panel.merge_classes(0, 1)
    assert panel.details[1]["min_scale"] == 5000.0 and panel.details[1]["description"] == "media"
    panel.classes.setValue(7)
    assert len(panel.details) == panel.classification.class_count
    apply_now(dock)


def test_details_menu(dock):  # noqa: F811
    dock.set_layer(make_layer("Polygon"))
    panel = choose(dock, "graduated_colors")
    panel.tree.topLevelItem(0).setSelected(True)
    for _ in range(2):  # abrirlo otra vez no repite las opciones
        panel._update_class_menu()
    texts = [action.text() for action in panel.class_menu.actions()]
    assert texts.count("Descripción…") == texts.count("Parche de leyenda") == 1


@pytest.mark.parametrize("kind", ["unique", "breaks"])
def test_lyrx_class_details(qgis_app, tmp_path, kind):
    from owen.simbologia.core import arcgis_import, class_details
    from test_phase5_arcgis import polygon, rgb, write_lyrx

    symbol = {**polygon(rgb(200, 0, 0)), "minScale": 50000, "maxScale": 1000}
    item = {"label": "Uno", "description": "detalle", "patch": "AreaCircle", "symbol": symbol}
    if kind == "unique":
        item["values"] = [{"fieldValues": ["A"]}]
        data = {"type": "CIMUniqueValueRenderer", "fields": ["tipo"], "groups": [{"heading": "tipo", "classes": [item]}]}
    else:
        item["upperBound"] = 100
        data = {"type": "CIMClassBreaksRenderer", "field": "pob", "classBreakType": "GraduatedColor", "breaks": [item]}
    layer = make_layer("Polygon")
    renderer, config, _ = arcgis_import.renderer_from_lyrx(write_lyrx(tmp_path / "a.lyrx", data), layer)
    layer.setRenderer(renderer)
    classes = native_classes(layer)
    assert classes[0].label() == "Uno\ndetalle"
    assert class_details.read_scales(classes[0].symbol()) == (50000.0, 1000.0)
    assert config["patches"] == ["AreaCircle"]


@pytest.mark.parametrize("geometry", ["LineString", "Polygon"])
def test_scale_range_with_effects_sizes_and_masks(dock, in_project, geometry):  # noqa: F811
    layer, _ = in_project(geometry)
    other, _ = in_project("Polygon")
    dock.set_layer(layer)
    panel = choose(dock, "unique_values")
    for row in range(len(panel.entries)):
        set_scales(panel, row, 50000, 1000)
    dock.effects_panel.set_effects([{"type": "CIMGeometricEffectOffset", "offset": 1}])
    dock.scale_panel.box.setChecked(True)
    apply_now(dock)
    assert drawn(layer, 10000) > 0 == drawn(layer, 100000)
    panel = reload(dock, layer)
    assert set(scales(panel)) == {(50000.0, 1000.0)}
    dock.masking_panel.load({"enabled": True, "sources": [other.id()]})
    apply_now(dock)
    assert drawn(layer, 100000) == 0
    panel = reload(dock, layer)
    assert set(scales(panel)) == {(50000.0, 1000.0)}
    apply_now(dock)
    assert drawn(layer, 100000) == 0
