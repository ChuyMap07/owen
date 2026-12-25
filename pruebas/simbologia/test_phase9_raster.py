"""Fase 9: mapa de colores y rotar tono en rásteres."""

import pytest

from conftest import HAS_QGIS, make_raster
from test_phase4_raster import apply_now, choose, dock, reload  # noqa: F401 (fixture dock)

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def paletted_tif(path):
    """GeoTIFF Byte 10 × 10 con tabla de colores: valores 1 (rojo) y 2 (azul)."""
    from osgeo import gdal
    from qgis.core import QgsRasterLayer

    dataset = gdal.GetDriverByName("GTiff").Create(str(path), 10, 10, 1, gdal.GDT_Byte)
    dataset.SetGeoTransform((0, 1, 0, 10, 0, -1))
    band = dataset.GetRasterBand(1)
    table = gdal.ColorTable()
    table.SetColorEntry(1, (255, 0, 0, 255))
    table.SetColorEntry(2, (0, 0, 255, 255))
    band.SetRasterColorTable(table)  # antes de escribir: después GDAL ya no deja cambiar la interpretación
    band.WriteArray(__import__("numpy").array([[1] * 5 + [2] * 5] * 10, dtype="uint8"))
    band = None
    dataset = None
    layer = QgsRasterLayer(str(path), "paletado")
    assert layer.isValid()
    return layer


def test_colormap_from_band(qgis_app, tmp_path):
    from owen.simbologia.core import raster as rr

    layer = paletted_tif(tmp_path / "pal.tif")
    entries = {e["value"]: e["color"] for e in rr.colormap_from_band(layer, 1)}
    assert entries[1.0] == "#ff0000" and entries[2.0] == "#0000ff"


def test_colormap_without_table_reports(qgis_app, tmp_path):
    from owen.simbologia.core import raster as rr

    layer = make_raster(tmp_path / "sin.tif")
    with pytest.raises(ValueError, match="tabla de colores"):
        rr.colormap_from_band(layer, 1)


def test_clr_roundtrip(qgis_app, tmp_path):
    from owen.simbologia.core import raster as rr

    path = tmp_path / "mapa.clr"
    path.write_text("1 255 0 0\n2 0 128 0\n3 0 0 255\n", encoding="utf-8")
    entries = rr.colormap_from_file(path)
    assert [(e["value"], e["color"]) for e in entries] == [(1.0, "#ff0000"), (2.0, "#008000"), (3.0, "#0000ff")]
    copy = tmp_path / "copia.clr"
    rr.write_clr(copy, entries)
    assert copy.read_text(encoding="utf-8").splitlines() == ["1 255 0 0", "2 0 128 0", "3 0 0 255"]


def test_rotate_hue_paletted_and_pseudocolor(qgis_app, tmp_path):
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import raster as rr

    assert rr.rotate_color(QColor("#ff0000"), 120).name() == "#00ff00"
    assert rr.rotate_color(QColor("#808080"), 90).name() == "#808080"  # gris: sin tono
    layer = paletted_tif(tmp_path / "pal.tif")
    renderer = rr.build_unique(layer, 1, rr.colormap_from_band(layer, 1))
    rotated = rr.rotate_hue(renderer, 120)
    assert [c.color.name() for c in rotated.classes()] == ["#00ff00", "#ff0000"]
    assert [c.color.name() for c in renderer.classes()] == ["#ff0000", "#0000ff"]  # el original no cambia
    grid = make_raster(tmp_path / "rampa.tif")
    from qgis.core import QgsGradientColorRamp

    stretch = rr.build_stretch(grid, 1, QgsGradientColorRamp(QColor("#ff0000"), QColor("#ff0000")), 0, 99)
    rotated_stretch = rr.rotate_hue(stretch, 240)  # guardar el padre antes de usar sus hijos
    shader = rotated_stretch.shader()
    function = shader.rasterShaderFunction()
    assert {item.color.name() for item in function.colorRampItemList()} == {"#0000ff"}


def test_rotate_hue_rejects_gray(qgis_app, tmp_path):
    from qgis.core import QgsSingleBandGrayRenderer
    from owen.simbologia.core import raster as rr

    layer = make_raster(tmp_path / "g.tif")
    with pytest.raises(ValueError, match="Rotar tono"):
        rr.rotate_hue(QgsSingleBandGrayRenderer(layer.dataProvider(), 1), 90)


def test_dock_colormap_and_hue(dock, tmp_path):  # noqa: F811
    from owen.simbologia.core import composite

    layer = paletted_tif(tmp_path / "pal.tif")
    dock.set_layer(layer)
    panel = choose(dock, "raster_colormap")
    assert [c.color.name() for c in layer.renderer().classes()] == ["#ff0000", "#0000ff"]
    clr = tmp_path / "otro.clr"
    clr.write_text("1 0 255 0\n2 255 255 0\n", encoding="utf-8")
    assert panel.load_file(str(clr))
    apply_now(dock)
    assert [c.color.name() for c in layer.renderer().classes()] == ["#00ff00", "#ffff00"]
    dock.raster_hue.setValue(120)
    apply_now(dock)
    assert [c.color.name() for c in layer.renderer().classes()] == ["#0000ff", "#00ffff"]
    assert layer.customProperty(composite.RASTER_HUE_PROPERTY) == 120
    panel = reload(dock, layer)
    assert panel.renderer_id == "raster_colormap"
    assert panel.source_path == str(clr)
    assert dock.raster_hue.value() == 120
    assert [e["color"] for e in panel.entries] == ["#00ff00", "#ffff00"]  # el panel ve los colores sin rotar
    apply_now(dock)  # reaplicar no acumula el giro
    assert [c.color.name() for c in layer.renderer().classes()] == ["#0000ff", "#00ffff"]


def test_color_transform_on_raster_layer_uses_difference(qgis_app, tmp_path):
    from owen.simbologia.core import composite
    from owen.simbologia.core import raster as rr

    layer = paletted_tif(tmp_path / "pal.tif")
    layer.setRenderer(rr.build_unique(layer, 1, rr.colormap_from_band(layer, 1)))
    assert composite.apply_color_transform(layer, hue=120) == []
    assert composite.apply_color_transform(layer, hue=120) == []  # mismo ángulo: no gira otra vez
    assert [c.color.name() for c in layer.renderer().classes()] == ["#00ff00", "#ff0000"]
    gray = make_raster(tmp_path / "g.tif")
    notes = composite.apply_color_transform(gray, hue=90)
    assert notes and "rotar tono no aplicado" in notes[0]


def test_dock_vector_invert_survives_apply(qgis_app):
    """Antes se invertían los colores del renderizador viejo, que el nuevo reemplazaba al instante."""
    from conftest import make_layer
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    layer = make_layer("Point")
    widget.set_layer(layer)
    widget.layer_effects_panel.set_effects([{"type": "CIMInvertEffect", "strength": 100}])
    widget.apply_timer.stop()
    widget.apply()
    symbol_layer = layer.renderer().symbol().symbolLayer(0)
    props = symbol_layer.dataDefinedProperties()
    assert any("/*sa:" in props.property(k).expressionString() for k in props.propertyKeys() if props.property(k).isActive())
    widget.deleteLater()
