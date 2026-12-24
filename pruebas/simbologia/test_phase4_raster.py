"""Fase 4: simbología de rásteres."""

import pytest

from conftest import HAS_QGIS, make_raster

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


@pytest.fixture
def raster(qgis_app, tmp_path):
    return make_raster(tmp_path / "prueba.tif", bands=3)


def render(layer):
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsMapRendererSequentialJob, QgsMapSettings

    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setDestinationCrs(layer.crs())
    settings.setExtent(layer.extent())
    settings.setOutputSize(QSize(100, 50))
    settings.setBackgroundColor(QColor("white"))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    return job.renderedImage()


def gradient():
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsGradientColorRamp

    return QgsGradientColorRamp(QColor("#000000"), QColor("#ffffff"))


def test_sample_values_skip_nodata(raster):
    from owen.simbologia.core import raster as r

    values = r.sample_values(raster, 1)
    assert len(values) == 100 * 50 - 4
    assert values[0] == 0 and values[-1] == 99
    with pytest.raises(ValueError):
        r.sample_values(raster, 9)


def test_sample_is_reduced_for_big_rasters(raster):
    from owen.simbologia.core import raster as r

    values = r.sample_values(raster, 1, max_pixels=500)
    assert 300 < len(values) <= 500


def test_stretch_ranges():
    from owen.simbologia.core import raster as r

    values = list(range(101))
    assert r.stretch_range(values, r.MIN_MAX) == (0, 100)
    low, high = r.stretch_range(values, r.PERCENT_CLIP, clip_low=5, clip_high=10)
    assert low == pytest.approx(5) and high == pytest.approx(90)
    low, high = r.stretch_range(values, r.STD_DEV, std_factor=1)
    assert low == pytest.approx(50 - 29.15, abs=0.1) and high == pytest.approx(50 + 29.15, abs=0.1)


def test_stretch_renders_gradient(raster):
    from owen.simbologia.core import raster as r

    raster.setRenderer(r.build_stretch(raster, 1, gradient(), 0, 99))
    image = render(raster)
    left, middle, right = (image.pixelColor(x, 25).lightness() for x in (1, 50, 98))
    assert left < 15 and right > 240 and 100 < middle < 160


def test_classified_renders_classes(raster):
    from owen.simbologia.core import classification as cls
    from owen.simbologia.core import raster as r

    classification = cls.equal_interval(r.sample_values(raster, 1), 3)
    renderer = r.build_classified(raster, 1, classification, ["#ff0000", "#00ff00", "#0000ff"], ["a", "b", "c"])
    raster.setRenderer(renderer)
    image = render(raster)
    assert image.pixelColor(10, 25).name() == "#ff0000"
    assert image.pixelColor(50, 25).name() == "#00ff00"
    assert image.pixelColor(95, 25).name() == "#0000ff"
    assert [label for label, _ in renderer.legendSymbologyItems()] == ["a", "b", "c"]


def test_unique_values(raster, monkeypatch):
    from owen.simbologia.core import raster as r

    assert r.unique_raster_values(raster, 2) == [1.0, 2.0, 3.0]
    monkeypatch.setattr(r, "MAX_UNIQUE_VALUES", 10)
    with pytest.raises(ValueError):
        r.unique_raster_values(raster, 1)  # 100 valores distintos: "parece continua"
    monkeypatch.undo()
    entries = [{"value": 1, "color": "#ff0000"}, {"value": 2, "color": "#00ff00"}, {"value": 3, "color": "#0000ff", "label": "Tres"}]
    renderer = r.build_unique(raster, 2, entries)
    raster.setRenderer(renderer)
    image = render(raster)
    assert image.pixelColor(10, 25).name() == "#ff0000"
    assert image.pixelColor(90, 25).name() == "#0000ff"
    assert [c.label for c in renderer.classes()] == ["1", "2", "Tres"]


def test_rgb_and_hillshade(raster):
    from owen.simbologia.core import raster as r

    raster.setRenderer(r.build_rgb(raster, (1, 3, 3), [(0, 99), (0, 100), (0, 100)]))
    image = render(raster)
    assert image.pixelColor(95, 25).red() > 230 and image.pixelColor(2, 25).red() < 20
    raster.setRenderer(r.build_hillshade(raster, 1, 270, 30, 2, True))
    assert raster.renderer().type() == "hillshade"
    assert raster.renderer().zFactor() == 2 and raster.renderer().multiDirectional()


# ---------------------------------------------------------------------------
# Panel completo
# ---------------------------------------------------------------------------

@pytest.fixture
def dock(qgis_app):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    yield widget
    widget.deleteLater()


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


def test_dock_shows_only_raster_types(dock, raster):
    dock.set_layer(raster)
    view = dock.renderer_combo.view()
    visible = [dock.renderer_combo.itemData(i) for i in range(dock.renderer_combo.count()) if not view.isRowHidden(i)]
    assert visible == [
        "raster_stretch", "raster_classify", "raster_discrete", "raster_unique", "raster_colormap", "raster_rgb", "raster_hillshade", "raster_vector_field"
    ]
    assert not dock.tabs.isTabVisible(1) and not dock.tabs.isTabVisible(3)


def test_dock_vector_hides_raster_types(dock):
    from conftest import make_layer

    dock.set_layer(make_layer("Point"))
    view = dock.renderer_combo.view()
    assert view.isRowHidden(dock.renderer_combo.findData("raster_stretch"))
    assert dock.tabs.isTabVisible(1)


def test_dock_raster_stretch_roundtrip(dock, raster):
    dock.set_layer(raster)
    panel = choose(dock, "raster_stretch")
    assert raster.renderer().type() == "singlebandpseudocolor"
    panel.stretch.setCurrentIndex(panel.stretch.findData("percent_clip"))
    apply_now(dock)
    assert raster.renderer().classificationMin() == pytest.approx(0.5, abs=1)
    panel = reload(dock, raster)
    assert panel.renderer_id == "raster_stretch"
    assert panel.stretch.currentData() == "percent_clip"


def test_dock_raster_classify_roundtrip(dock, raster):
    dock.set_layer(raster)
    panel = choose(dock, "raster_classify")
    panel.method.setCurrentIndex(panel.method.findData("equal_interval"))
    panel.classes.setValue(4)
    apply_now(dock)
    items = raster.renderer().shader().rasterShaderFunction().colorRampItemList()
    assert len(items) == 4
    panel.tree.topLevelItem(1).setText(2, "Media")
    apply_now(dock)
    panel = reload(dock, raster)
    assert panel.renderer_id == "raster_classify"
    assert panel.labels[1] == "Media"
    assert panel.classification.class_count == 4


def test_dock_raster_unique_rgb_hillshade(dock, raster):
    dock.set_layer(raster)
    panel = choose(dock, "raster_unique")
    panel.band.setBand(2)
    apply_now(dock)
    assert [c.value for c in raster.renderer().classes()] == [1, 2, 3]
    assert reload(dock, raster).renderer_id == "raster_unique"
    choose(dock, "raster_rgb")
    assert raster.renderer().type() == "multibandcolor"
    assert reload(dock, raster).renderer_id == "raster_rgb"
    panel = choose(dock, "raster_hillshade")
    panel.azimuth.setValue(200)
    apply_now(dock)
    assert raster.renderer().azimuth() == 200
    assert reload(dock, raster).azimuth.value() == 200


def test_unique_on_continuous_band_reports(dock, raster, monkeypatch):
    from owen.simbologia.core import raster as r

    monkeypatch.setattr(r, "MAX_UNIQUE_VALUES", 10)
    dock.set_layer(raster)
    dock.renderer_combo.setCurrentIndex(dock.renderer_combo.findData("raster_unique"))
    dock.apply_timer.stop()
    dock.apply()
    assert dock.message_bar.currentItem() is not None  # "no hay valores": se avisa
