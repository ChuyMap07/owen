"""Fase 7: ráster — gamma, invertir, ecualización, discreto y campo vectorial."""

import struct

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


def gray():
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsGradientColorRamp

    return QgsGradientColorRamp(QColor("#000000"), QColor("#ffffff"))


def lightness(raster, x):
    return render(raster).pixelColor(x, 25).lightness()


def test_gamma_changes_the_midtones(raster):
    from owen.simbologia.core import raster as rr

    raster.setRenderer(rr.build_stretch(raster, 1, gray(), 0, 99))
    normal = lightness(raster, 50)
    raster.setRenderer(rr.build_stretch(raster, 1, gray(), 0, 99, gamma=2.0))
    brighter = lightness(raster, 50)
    raster.setRenderer(rr.build_stretch(raster, 1, gray(), 0, 99, gamma=0.5))
    darker = lightness(raster, 50)
    assert darker < normal < brighter
    raster.setRenderer(rr.build_stretch(raster, 1, gray(), 0, 99))
    assert lightness(raster, 1) < 10 and lightness(raster, 98) > 245  # los extremos no cambian
    # ArcGIS Pro (verificado exportando el mapa con gamma 2 y 0.5): gris = p ** (1 / gamma)
    raster.setRenderer(rr.build_stretch(raster, 1, gray(), 0, 99, gamma=2.0))
    value = (50 + 0.5) / 100  # columna 50 de 100 píxeles
    assert lightness(raster, 50) == pytest.approx(255 * value ** 0.5, abs=8)
    with pytest.raises(ValueError):
        rr.build_stretch(raster, 1, gray(), 0, 99, gamma=0)


def test_invert_swaps_the_ramp(raster):
    from owen.simbologia.core import raster as rr

    raster.setRenderer(rr.build_stretch(raster, 1, gray(), 0, 99, invert=True))
    assert lightness(raster, 1) > 245 and lightness(raster, 98) < 10
    raster.setRenderer(rr.build_stretch(raster, 1, gray(), 0, 99, gamma=2.0, invert=True))
    assert lightness(raster, 0) > 245 and lightness(raster, 99) < 10  # los extremos también se invierten


def test_histogram_equalization_spreads_skewed_data(qgis_app, tmp_path):
    """Datos muy sesgados: con estirado lineal casi todo queda oscuro; ecualizado, no."""
    from osgeo import gdal, osr
    from qgis.core import QgsRasterLayer
    from owen.simbologia.core import raster as rr

    values = [float(1 + (c * c) // 100) for _ in range(50) for c in range(100)]  # 1…99, concentrado abajo
    dataset = gdal.GetDriverByName("GTiff").Create(str(tmp_path / "sesgado.tif"), 100, 50, 1, gdal.GDT_Float32)
    dataset.SetGeoTransform((0, 1, 0, 50, 0, -1))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(3857)
    dataset.SetProjection(srs.ExportToWkt())
    dataset.GetRasterBand(1).WriteRaster(0, 0, 100, 50, struct.pack("5000f", *values))
    dataset = None
    layer = QgsRasterLayer(str(tmp_path / "sesgado.tif"), "sesgado")
    sample = rr.sample_values(layer, 1)
    lo, hi = rr.stretch_range(sample, rr.EQUALIZE)
    layer.setRenderer(rr.build_stretch(layer, 1, gray(), lo, hi))
    linear = sum(render(layer).pixelColor(x, 25).lightness() for x in range(0, 100, 5)) / 20
    layer.setRenderer(rr.build_stretch(layer, 1, gray(), lo, hi, equalize_values=sample))
    equalized = sum(render(layer).pixelColor(x, 25).lightness() for x in range(0, 100, 5)) / 20
    assert linear < 80 < 110 < equalized < 160  # ecualizado queda cerca del gris medio


def test_discrete_bands_and_validation(raster):
    from owen.simbologia.core import raster as rr

    renderer = rr.build_discrete(raster, 1, gray(), 0, 99, 4)
    raster.setRenderer(renderer)
    image = render(raster)
    tones = {image.pixelColor(x, 25).name() for x in (5, 20, 30, 45, 55, 70, 80, 95)}
    assert len(tones) == 4  # 4 colores y no un degradado
    function = renderer.shader().rasterShaderFunction()
    assert len(function.colorRampItemList()) == 4
    assert function.colorRampItemList()[0].label.startswith("0.00 - ")  # como el CIM de Clasificar de ArcGIS Pro
    with pytest.raises(ValueError):
        rr.build_discrete(raster, 1, gray(), 0, 99, 1)
    with pytest.raises(ValueError):
        rr.build_discrete(raster, 1, gray(), 0, 99, 999)


def field_raster(tmp_path, a, b, name="campo.tif"):
    """Ráster de 2 bandas de 20 × 10 con valores constantes ``a`` y ``b`` y una esquina sin datos."""
    from osgeo import gdal, osr
    from qgis.core import QgsRasterLayer

    dataset = gdal.GetDriverByName("GTiff").Create(str(tmp_path / name), 20, 10, 2, gdal.GDT_Float32)
    dataset.SetGeoTransform((0, 1, 0, 10, 0, -1))
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(3857)
    dataset.SetProjection(srs.ExportToWkt())
    for index, value in ((1, a), (2, b)):
        band = dataset.GetRasterBand(index)
        band.SetNoDataValue(-9999)
        cells = [-9999.0 if (r == 0 and c == 0) else float(value) for r in range(10) for c in range(20)]
        band.WriteRaster(0, 0, 20, 10, struct.pack("200f", *cells))
    dataset = None
    return QgsRasterLayer(str(tmp_path / name), "campo")


def test_flow_direction_conversions():
    from owen.simbologia.core import raster as rr

    assert rr.flow_to_geographic(90, rr.GEOGRAPHIC) == 90
    assert rr.flow_to_geographic(0, rr.ARITHMETIC) == 90  # aritmética 0° = este
    assert rr.flow_to_geographic(90, rr.ARITHMETIC) == 0  # aritmética 90° = norte
    assert rr.flow_to_geographic(0, rr.GEOGRAPHIC, comes_from=True) == 180  # viene del norte → va al sur


def test_vector_field_magnitude_direction(qgis_app, tmp_path):
    from owen.simbologia.core import raster as rr

    layer = field_raster(tmp_path, 5, 90)
    arrows = rr.vector_field_layer(layer, 1, 2, rr.MAGNITUDE_DIRECTION, step=1)
    features = list(arrows.getFeatures())
    assert len(features) == 20 * 10 - 1  # una flecha por píxel, menos el de "sin datos"
    assert {round(f["magnitud"]) for f in features} == {5} and {round(f["direccion"]) for f in features} == {90}
    xs = sorted({round(f.geometry().asPoint().x(), 3) for f in features})
    assert xs[0] == 0.5 and xs[1] == 1.5  # centros de píxel
    coarse = rr.vector_field_layer(layer, 1, 2, rr.MAGNITUDE_DIRECTION, step=2)
    assert coarse.featureCount() == 10 * 5 and min(f.geometry().asPoint().x() for f in coarse.getFeatures()) == 1.0
    assert arrows.crs() == layer.crs() and arrows.renderer().type() == "singleSymbol"
    flows_west = rr.vector_field_layer(layer, 1, 2, rr.MAGNITUDE_DIRECTION, step=5, style=rr.ARITHMETIC)
    assert {round(f["direccion"]) for f in flows_west.getFeatures()} == {0}  # aritmética 90° = norte


def test_vector_field_u_v_components(qgis_app, tmp_path):
    from owen.simbologia.core import raster as rr

    east = rr.vector_field_layer(field_raster(tmp_path, 3, 0, "e.tif"), 1, 2, rr.U_V, step=5)
    assert {(round(f["magnitud"], 3), round(f["direccion"])) for f in east.getFeatures()} == {(3.0, 90)}
    north = rr.vector_field_layer(field_raster(tmp_path, 0, 4, "n.tif"), 1, 2, rr.U_V, step=5)
    assert {(round(f["magnitud"], 3), round(f["direccion"])) for f in north.getFeatures()} == {(4.0, 0)}
    south_west = rr.vector_field_layer(field_raster(tmp_path, -2, -2, "sw.tif"), 1, 2, rr.U_V, step=5)
    assert {round(f["direccion"]) for f in south_west.getFeatures()} == {225}
    from_north = rr.vector_field_layer(field_raster(tmp_path, 0, -1, "fn.tif"), 1, 2, rr.U_V, step=5, comes_from=True)
    assert {round(f["direccion"]) for f in from_north.getFeatures()} == {0}


def test_vector_field_arrows_render_rotated(qgis_app, tmp_path):
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsMapRendererSequentialJob, QgsMapSettings
    from owen.simbologia.core import raster as rr

    def drawn(direction):
        layer = rr.vector_field_layer(field_raster(tmp_path, 5, direction, f"r{direction}.tif"), 1, 2, step=20)  # 1 flecha
        settings = QgsMapSettings()
        settings.setLayers([layer])
        settings.setDestinationCrs(layer.crs())
        settings.setExtent(layer.extent().buffered(3))
        settings.setOutputSize(QSize(200, 120))
        settings.setBackgroundColor(QColor("white"))
        job = QgsMapRendererSequentialJob(settings)
        job.start()
        job.waitForFinished()
        image = job.renderedImage()
        pixels = [(x, y) for x in range(200) for y in range(120) if image.pixelColor(x, y).name() != "#ffffff"]
        xs, ys = [p[0] for p in pixels], [p[1] for p in pixels]
        return max(xs) - min(xs), max(ys) - min(ys)

    width_n, height_n = drawn(0)  # flecha hacia el norte: más alta que ancha
    width_e, height_e = drawn(90)  # hacia el este: más ancha que alta
    assert height_n > width_n and width_e > height_e


def test_vector_field_limits(qgis_app, tmp_path, monkeypatch):
    from owen.simbologia.core import raster as rr

    layer = field_raster(tmp_path, 1, 1)
    monkeypatch.setattr(rr, "MAX_ARROWS", 10)
    with pytest.raises(ValueError, match="flechas"):
        rr.vector_field_layer(layer, 1, 2, step=1)
    with pytest.raises(ValueError):
        rr.vector_field_layer(layer, 1, 9, step=10)  # banda inexistente
