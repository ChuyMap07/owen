"""Fase 12: ráster — vista actual, fondo y NoData, más estirados, saturación y símbolos de viento."""

import math

import pytest

from conftest import HAS_QGIS, make_raster

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


@pytest.fixture
def raster(qgis_app, tmp_path):
    return make_raster(tmp_path / "prueba.tif", bands=3)


@pytest.fixture
def canvas(raster):
    from qgis.gui import QgsMapCanvas

    canvas = QgsMapCanvas()
    canvas.resize(200, 200)
    canvas.setDestinationCrs(raster.crs())
    canvas.setExtent(rect(20, 10, 40, 30))
    return canvas


def rect(*values):
    from qgis.core import QgsRectangle

    return QgsRectangle(*values)


def gray():
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsGradientColorRamp

    return QgsGradientColorRamp(QColor("#000000"), QColor("#ffffff"))


def render(layer, extent=None, size=(100, 50)):
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsMapRendererSequentialJob, QgsMapSettings

    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setDestinationCrs(layer.crs())
    settings.setExtent(extent or layer.extent())
    settings.setOutputSize(QSize(*size))
    settings.setBackgroundColor(QColor("white"))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    return job.renderedImage()


def panel_for(cls_name, layer, canvas=None):
    from owen.simbologia.ui import panel_raster

    panel = getattr(panel_raster, cls_name)(canvas)
    panel.initialize(layer, None)
    return panel


def choose(combo, key):
    combo.setCurrentIndex(combo.findData(key))


# -- estirados ---------------------------------------------------------------------------

@pytest.mark.parametrize("curve, expected", [
    ("square_root", lambda t: math.sqrt(t)),
    ("logarithm", lambda t: math.log(1 + 255 * t) / math.log(256)),
])
def test_curve_colors(raster, curve, expected):
    from owen.simbologia.core import raster as rr

    raster.setRenderer(rr.build_stretch(raster, 1, gray(), 0, 99, curve=curve))
    image = render(raster)
    for column in (10, 30, 60, 90):
        assert image.pixelColor(column, 25).lightness() == pytest.approx(255 * expected(column / 99), abs=6)


def test_esri_curve_like_arcgis(raster):
    from owen.simbologia.core import raster as rr

    raster.setRenderer(rr.build_stretch(raster, 1, gray(), 0, 99, curve=rr.ESRI, mean=49.5))
    image = render(raster)
    value = [image.pixelColor(x, 25).lightness() for x in range(100)]
    assert value == sorted(value) and value[0] < 5
    # v² / (v² + media²): la mitad de la rampa en la media, sin llegar al final.
    assert abs(value[50] - 128) < 4 and abs(value[99] - 204) < 4


def test_esri_curve_matches_measured_values(qgis_app):
    """Lo que dibujó ArcGIS Pro 3.4 en un ráster de 8 bits con valores de 0 a 255 (media 127.5)."""
    from owen.simbologia.core import raster as rr

    for value, expected in {60: 44, 80: 71, 100: 97, 120: 120, 140: 139, 160: 156, 180: 170, 200: 183, 250: 205}.items():
        assert abs(255 * rr.esri_position(value, 127.5) - expected) <= 3, value


def test_square_root_matches_measured_values(qgis_app):
    """ArcGIS Pro 3.4, ráster decimal de 200 a 1000 con límites √200 y √1000: niveles de gris en cada valor."""
    from owen.simbologia.core import raster as rr

    items = rr._stretch_items(gray(), 200.0, 1000.0, 1.0, False, None, rr.SQUARE_ROOT)
    for i, expected in {20: 30, 60: 81, 100: 124, 160: 180, 240: 244}.items():
        value = 200 + 800 * i / 255
        low, high = next((a, b) for a, b in zip(items, items[1:]) if a[0] <= value <= b[0])
        level = low[1].red() + (high[1].red() - low[1].red()) * (value - low[0]) / (high[0] - low[0])
        assert abs(level - expected) <= 1.5, i


def test_none_uses_the_pixel_type_range(qgis_app, tmp_path):
    from osgeo import gdal
    from qgis.core import QgsRasterLayer
    from owen.simbologia.core import raster as rr

    for kind, expected in ((gdal.GDT_Int16, (-32768, 32767)), (gdal.GDT_UInt16, (0, 65535)), (gdal.GDT_Float32, (3, 9))):
        path = str(tmp_path / f"tipo{kind}.tif")
        dataset = gdal.GetDriverByName("GTiff").Create(path, 4, 4, 1, kind)
        dataset = None
        assert rr.unstretched_range(QgsRasterLayer(path, "t"), 1, [3.0, 9.0]) == expected


def test_none_uses_8_bit_range(qgis_app, tmp_path):
    from osgeo import gdal
    from qgis.core import QgsRasterLayer
    from owen.simbologia.core import raster as rr

    path = str(tmp_path / "byte.tif")
    dataset = gdal.GetDriverByName("GTiff").Create(path, 10, 10, 1, gdal.GDT_Byte)
    dataset.GetRasterBand(1).Fill(40)
    dataset = None
    assert rr.unstretched_range(QgsRasterLayer(path, "b"), 1, [40.0]) == (0, 255)


# -- estadísticas de la vista ------------------------------------------------------------

def test_view_statistics_follow_the_map_without_the_plugin(raster, canvas):
    panel = panel_for("RasterStretchPanel", raster, canvas)
    choose(panel.stretch, "minmax")
    choose(panel.statistics, "view")
    seen = canvas.extent()
    assert (panel.minimum.value(), panel.maximum.value()) == pytest.approx((seen.xMinimum(), seen.xMaximum() - 1), abs=1)
    panel.invert.setChecked(True)
    renderer, config = panel.build()
    assert config["statistics"] == "view"
    raster.setRenderer(renderer)
    image = render(raster, rect(60, 10, 80, 30), (100, 100))  # QGIS recalcula aquí
    assert image.pixelColor(2, 50).lightness() > 240 and image.pixelColor(97, 50).lightness() < 15  # sigue invertido
    assert 100 < image.pixelColor(50, 50).lightness() < 155
    assert panel.load(raster, raster.renderer(), config) and panel.statistics.currentData() == "view"


def test_view_statistics_in_rgb(raster, canvas):
    panel = panel_for("RasterRgbPanel", raster, canvas)
    choose(panel.stretch, "minmax")
    choose(panel.statistics, "view")
    seen = canvas.extent()
    assert (panel.ranges[0][0].value(), panel.ranges[0][1].value()) == pytest.approx((seen.xMinimum(), seen.xMaximum() - 1), abs=1)
    raster.setRenderer(panel.build()[0])
    image = render(raster, rect(60, 10, 80, 30), (100, 100))  # se mide el dibujo: QGIS 3.44+ no cambia el renderizador
    assert image.pixelColor(2, 50).red() < 15 and image.pixelColor(97, 50).red() > 240


def test_view_outside_the_raster_is_reported(raster, canvas):
    canvas.setExtent(rect(5000, 5000, 5100, 5100))
    panel = panel_for("RasterStretchPanel", raster, canvas)
    before = panel.minimum.value(), panel.maximum.value()
    choose(panel.statistics, "view")
    assert "no cubre" in panel.summary.text()
    assert (panel.minimum.value(), panel.maximum.value()) == before


def test_editing_the_range_makes_it_custom(raster):
    panel = panel_for("RasterStretchPanel", raster)
    panel.minimum.editingFinished.emit()  # salir del campo sin cambiarlo no hace nada
    assert panel.statistics.currentData() == "dataset"
    panel.minimum.setValue(30)
    panel.minimum.editingFinished.emit()
    assert panel.statistics.currentData() == "custom"
    choose(panel.stretch, "square_root")
    assert panel.minimum.value() == 30
    raster.setRenderer(panel.build()[0])
    assert raster.renderer().classificationMin() == 30


# -- fondo y sin datos -------------------------------------------------------------------

def test_background_and_nodata_colors(raster):
    from qgis.PyQt.QtGui import QColor

    panel = panel_for("RasterStretchPanel", raster)
    choose(panel.stretch, "minmax")
    panel.background_check.setChecked(True)
    panel.background_value.setValue(50)
    panel.background_color.setColor(QColor("#ff0000"))
    panel.nodata_check.setChecked(True)
    panel.nodata_color.setColor(QColor("#00ff00"))
    renderer, config = panel.build()
    raster.setRenderer(renderer)
    image = render(raster)
    assert image.pixelColor(50, 25).name() == "#ff0000"
    assert image.pixelColor(49, 25).lightness() == pytest.approx(255 * 49 / 99, abs=3)
    assert image.pixelColor(51, 25).lightness() == pytest.approx(255 * 51 / 99, abs=3)
    assert image.pixelColor(0, 0).name() == "#00ff00"
    other = panel_for("RasterStretchPanel", raster)
    assert other.load(raster, raster.renderer(), config)
    assert other.background_check.isChecked() and other.background_color.color().name() == "#ff0000"
    assert other.nodata_check.isChecked() and other.nodata_color.color().name() == "#00ff00"


@pytest.mark.parametrize("name", ["RasterClassifyPanel", "RasterDiscretePanel", "RasterUniquePanel", "RasterHillshadePanel", "RasterRgbPanel"])
def test_nodata_color_in_every_panel(raster, name):
    from qgis.PyQt.QtGui import QColor

    panel = panel_for(name, raster)
    panel.nodata_check.setChecked(True)
    panel.nodata_color.setColor(QColor("#00ff00"))
    renderer, config = panel.build()
    raster.setRenderer(renderer)
    assert render(raster).pixelColor(0, 0).name() == "#00ff00"
    assert panel.load(raster, raster.renderer(), config) and panel.nodata_check.isChecked()


def test_rgb_background_is_transparent(raster):
    panel = panel_for("RasterRgbPanel", raster)
    choose(panel.stretch, "minmax")
    provider = raster.dataProvider()
    from qgis.core import QgsPointXY
    values = [provider.sample(QgsPointXY(30.5, 24.5), band)[0] for band in (1, 2, 3)]
    panel.background_check.setChecked(True)
    for spin, value in zip(panel.background_values, values):
        spin.setValue(value)
    renderer, config = panel.build()
    raster.setRenderer(renderer)
    image = render(raster)
    assert image.pixelColor(30, 25).name() == "#ffffff" and image.pixelColor(31, 25).name() != "#ffffff"
    assert panel.load(raster, raster.renderer(), config)
    assert [spin.value() for spin in panel.background_values] == pytest.approx(values)


# -- saturación --------------------------------------------------------------------------

def test_saturation(raster):
    panel = panel_for("RasterRgbPanel", raster)
    panel.saturation.setValue(-100)
    assert panel.saturation_value.value() == -100
    raster.setRenderer(panel.build()[0])
    panel.after_apply(raster)
    color = render(raster).pixelColor(80, 25)
    assert max(color.red(), color.green(), color.blue()) - min(color.red(), color.green(), color.blue()) <= 1
    panel_for("RasterStretchPanel", raster).after_apply(raster)  # otra simbología la quita
    assert raster.hueSaturationFilter().saturation() == 0


# -- viento ------------------------------------------------------------------------------

def test_barbs_and_beaufort():
    from owen.simbologia.core import raster as rr

    assert [rr.barb_knots(v) for v in (0, 2.4, 2.5, 12, 13, 65)] == [0, 0, 5, 10, 15, 65]
    assert [rr.beaufort_force(v) for v in (0.5, 1, 10.9, 11, 63.9, 64)] == [0, 1, 3, 4, 11, 12]
    svg = rr.wind_barb_svg(65)  # 1 banderola + 1 barba + 1 media
    assert svg.count("Z") == 1 and svg.count("L70") == 2 and svg.count("L60") == 1
    assert "circle" in rr.wind_barb_svg(0)
    assert rr.beaufort_label(4) == "Fuerza 4 (11 - 17 nudos)"
    assert rr.beaufort_label(12, "km/h") == "Fuerza 12 (≥ 118.5 km/h)"


@pytest.mark.parametrize("symbol", ["arrow", "classified_arrow", "wind_barbs", "beaufort", "scalar"])
def test_vector_field_symbols_draw(raster, symbol):
    from owen.simbologia.core import raster as rr

    layer = rr.vector_field_layer(raster, 1, 3, rr.U_V, 10, symbol=symbol, unit="nudos")
    assert layer.renderer() is not None
    image = render(layer, size=(600, 300))
    assert sum(image.pixelColor(x, y).name() != "#ffffff" for x in range(0, 600, 3) for y in range(0, 300, 3)) > 50
    if symbol in ("wind_barbs", "beaufort"):
        used = {c.value() for c in layer.renderer().categories()}
        assert used == {f["clase"] for f in layer.getFeatures()}


def test_barb_points_to_where_the_wind_comes_from(raster):
    """Viento hacia el este (viene del oeste): el asta queda a la izquierda del punto."""
    from owen.simbologia.core import raster as rr

    layer = rr.vector_field_layer(raster, 1, 3, rr.U_V, 50, symbol=rr.WIND_BARBS, unit="nudos")
    layer.dataProvider().changeAttributeValues({f.id(): {1: 90.0} for f in layer.getFeatures()})
    point = next(layer.getFeatures()).geometry().asPoint()
    image = render(layer, rect(point.x() - 10, point.y() - 10, point.x() + 10, point.y() + 10), (100, 100))
    ink = [x for x in range(100) for y in range(100) if image.pixelColor(x, y).lightness() < 200]
    assert ink and sum(x < 48 for x in ink) > 10 * max(1, sum(x > 53 for x in ink))


def test_vector_field_options_reach_the_layer(raster):
    from owen.simbologia.core import raster as rr

    panel = panel_for("RasterVectorFieldPanel", raster)
    choose(panel.symbol, "beaufort")
    choose(panel.unit, "km/h")
    options = panel.options()
    layer = rr.vector_field_layer(raster, 1, 3, options["mode"], options["step"], **options["extra"])
    assert "nudos" in layer.fields().names()
    with pytest.raises(ValueError):
        rr.vector_field_layer(raster, 1, 3, symbol="otro")


# -- .lyrx -------------------------------------------------------------------------------

def test_stretch_lyrx_new_keys(raster):
    from owen.simbologia.core import lyrx_raster
    from owen.simbologia.core import raster as rr

    color = {"type": "CIMRGBColor", "values": [255, 0, 0, 100]}
    data = {"type": "CIMRasterStretchColorizer", "stretchType": "MinimumMaximum", "statsType": "AreaOfView", "noDataColor": color}
    renderer, config, _ = lyrx_raster.renderer_from_colorizer(data, raster)
    assert config["statistics"] == "view" and rr.follows_view(renderer) and renderer.nodataColor().name() == "#ff0000"
    data = {"type": "CIMRasterStretchColorizer", "stretchType": "SquareRoot", "displayBackgroundValue": True,
            "backgroundValue": 50, "backgroundColor": color}
    renderer, config, _ = lyrx_raster.renderer_from_colorizer(data, raster)
    assert config["stretch"] == "square_root" and config["gamma"] == 1 and config["background"] == [50.0, "#ffff0000"]
    raster.setRenderer(renderer)
    assert render(raster).pixelColor(50, 25).name() == "#ff0000"
    data = {"type": "CIMRasterRGBColorizer", "stretchType": "MinimumMaximum", "greenBandIndex": 1, "blueBandIndex": 2,
            "stretchStatsType": "AreaOfView", "saturation": 20}
    renderer, config, notes = lyrx_raster.renderer_from_colorizer(data, raster)
    assert rr.follows_view(renderer)
    assert any("saturación 20" in note for note in notes)
    data.update(displayBackgroundValue=True, backgroundValueRed=7)
    renderer, config, notes = lyrx_raster.renderer_from_colorizer(data, raster)
    assert config["background"] == [7, 0, 0] and not rr.follows_view(renderer)


# -- con el panel principal ----------------------------------------------------------------

@pytest.fixture
def dock(raster):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    widget.set_layer(raster)
    yield widget
    widget.deleteLater()


def test_dock_applies_and_undoes_saturation(dock, raster):
    choose(dock.renderer_combo, "raster_rgb")
    dock.apply()
    dock.current_panel().saturation_value.setValue(60)
    dock.apply()
    assert dock.message_bar.currentItem() is None
    assert raster.hueSaturationFilter().saturation() == 60
    dock.undo_action.trigger()
    assert raster.hueSaturationFilter().saturation() == 0
    assert dock.current_panel().saturation_value.value() == 0


def test_dock_creates_wind_barbs(dock):
    from qgis.core import QgsProject

    choose(dock.renderer_combo, "raster_vector_field")
    panel = dock.current_panel()
    choose(panel.symbol, "wind_barbs")
    choose(panel.unit, "km/h")
    arrows = dock.create_vector_field(panel.options())
    assert arrows is not None and arrows.renderer().type() == "categorizedSymbol"
    assert arrows.renderer().categories()[0].label() == "Calma"
    QgsProject.instance().removeMapLayer(arrows.id())


def test_panels_fit_in_a_narrow_dock(raster):
    from owen.simbologia.ui.panel_terrain import TerrainPanel

    widths = {name: panel_for(name, raster).minimumSizeHint().width() for name in (
        "RasterStretchPanel", "RasterClassifyPanel", "RasterDiscretePanel", "RasterUniquePanel", "RasterColormapPanel",
        "RasterRgbPanel", "RasterHillshadePanel", "RasterVectorFieldPanel")}
    widths["TerrainPanel"] = TerrainPanel().minimumSizeHint().width()
    assert max(widths.values()) <= 380, widths


# -- especificación de histograma ------------------------------------------------------------

def test_specification_points(raster):
    panel = panel_for("RasterStretchPanel", raster)
    choose(panel.stretch, "specification")
    widget = panel.specification
    assert widget.points() == [(0, 0), (99, 255)]  # la diagonal
    widget.add_point()
    assert widget.points()[1] == (49.5, 127.5)
    widget.table.topLevelItem(1).setText(0, "20")
    widget.table.topLevelItem(1).setText(1, "200")
    renderer, config = panel.build()
    assert config["specification"] == {"points": [[0, 0], [20, 200], [99, 255]], "smooth": False}
    raster.setRenderer(renderer)
    image = render(raster)
    for column, expected in ((10, 100), (20, 200), (60, 200 + 55 * 40 / 79)):
        assert image.pixelColor(column, 25).lightness() == pytest.approx(expected, abs=3)
    other = panel_for("RasterStretchPanel", raster)
    assert other.load(raster, raster.renderer(), config) and other.build()[1]["specification"] == config["specification"]
    widget.table.topLevelItem(1).setText(0, "abc")
    assert "números" in panel.summary.text()


def test_smooth_curve_passes_through_points_without_overshoot():
    from owen.simbologia.core import raster as rr

    mapping = dict(rr.mapping_from_points([(0, 0), (10, 200), (20, 210), (40, 255)], smooth=True))
    assert mapping[10] == pytest.approx(200 / 255) and mapping[20] == pytest.approx(210 / 255)
    values = [mapping[key] for key in sorted(mapping)]
    assert values == sorted(values) and max(values) <= 1
    with pytest.raises(ValueError):
        rr.mapping_from_points([(1, 0), (1, 255)])


def test_specification_matches_the_reference(raster):
    """Datos uniformes con una referencia cuadrática: la salida reparte como la referencia (t²)."""
    from owen.simbologia.core import raster as rr

    reference = rr.reference_quantiles([(i / 999) ** 2 * 40 + 7 for i in range(1000)])
    data = [float(i) for i in range(100)]
    raster.setRenderer(rr.build_stretch(raster, 1, gray(), 0, 99, mapping=rr.mapping_from_reference(data, reference)))
    image = render(raster)
    for column in (20, 50, 80):
        assert image.pixelColor(column, 25).lightness() == pytest.approx(255 * (column / 99) ** 2, abs=4)
    flat = rr.quantiles_from_histogram([5, 5, 5, 5])
    assert flat[0] == 0 and flat[-1] == 1 and flat[64] == pytest.approx(64 / 127)


def test_specification_from_another_raster(raster, tmp_path):
    from qgis.core import QgsProject

    other = make_raster(tmp_path / "referencia.tif")
    QgsProject.instance().addMapLayer(other)
    panel = panel_for("RasterStretchPanel", raster)
    choose(panel.stretch, "specification")
    changes = []
    panel.changed.connect(lambda: changes.append(1))
    choose(panel.specification.source, "reference")
    assert not changes  # sin referencia todavía no se aplica nada
    panel.specification.reference_layer.setLayer(other)
    assert changes
    renderer, config = panel.build()
    QgsProject.instance().removeMapLayer(other.id())
    again = panel_for("RasterStretchPanel", raster)  # la forma queda guardada aunque se quite la capa
    assert again.load(raster, renderer, config)
    assert "referencia" in again.specification.reference_label.text().lower()
    assert again.build()[1]["specification"]["reference"] == pytest.approx(config["specification"]["reference"])


def test_specification_lyrx(raster):
    from owen.simbologia.core import lyrx_raster

    data = {"type": "CIMRasterStretchColorizer", "stretchType": "HistogramSpecification",
            "specificationHistogram": {"min": 0, "max": 255, "histogram": [0, 10, 30, 10]}, "histogramEditInfo": {"breakPointsX": [1, 2]}}
    _, config, notes = lyrx_raster.renderer_from_colorizer(data, raster)
    assert config["stretch"] == "specification" and len(config["specification"]["reference"]) == 128
    assert any("puntos de quiebre" in note for note in notes)
    _, config, notes = lyrx_raster.renderer_from_colorizer({**data, "specificationHistogram": None}, raster)
    assert config["stretch"] == "minmax" and any("sin histograma" in note for note in notes)


# -- corrientes oceánicas ----------------------------------------------------------------------

def test_ocean_currents(raster):
    from owen.simbologia.core import raster as rr

    panel = panel_for("RasterVectorFieldPanel", raster)
    choose(panel.symbol, "ocean_current")
    assert "no los de ArcGIS Pro" in panel.limits_hint.text()
    panel.limits.setText("10; 50")
    assert panel.options()["extra"]["limits"] == [10, 50]
    layer = rr.vector_field_layer(raster, 1, 3, step=10, **panel.options()["extra"])
    assert [c.label() for c in layer.renderer().categories()] == ["< 10 m/s", "10 - 50 m/s", "≥ 50 m/s"]
    for feature in layer.getFeatures():
        assert feature["clase"] == sum(feature["magnitud"] >= limit for limit in (10, 50))
    choose(panel.legend_unit, "km/h")
    assert panel.options()["extra"]["limits"] == pytest.approx([36, 180])
    converted = rr.vector_field_layer(raster, 1, 3, step=10, **panel.options()["extra"])
    assert [f["clase"] for f in converted.getFeatures()] == [f["clase"] for f in layer.getFeatures()]
    panel.limits.setText("5; 2")
    with pytest.raises(ValueError):
        panel.options()
