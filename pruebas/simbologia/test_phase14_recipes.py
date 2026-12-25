"""Recetas cartográficas y sombreados compuestos (0.21.0). Se comprueba el dibujo por colores de píxel."""

import numpy as np
import pytest

from conftest import HAS_QGIS, make_layer, make_raster, too_wide

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def polygon_layer(*items):
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer

    layer = QgsVectorLayer("Polygon?crs=EPSG:3857&field=z:double", "p", "memory")
    features = []
    for value, wkt in items:
        feature = QgsFeature(layer.fields())
        feature.setAttributes([value])
        feature.setGeometry(QgsGeometry.fromWkt(wkt))
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    layer.updateExtents()
    return layer


def square(low, high):
    return "POLYGON((%d %d,%d %d,%d %d,%d %d,%d %d))" % (low, low, high, low, high, high, low, high, low, low)


def render(layers, background="#406080", size=100):
    """Mapa de 100 × 100 unidades y píxeles a 72 ppp: 1 px = 1 pt = 1 unidad."""
    from qgis.core import QgsMapRendererSequentialJob, QgsMapSettings, QgsRectangle
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor

    settings = QgsMapSettings()
    settings.setLayers(layers)
    settings.setDestinationCrs(layers[0].crs())
    settings.setExtent(QgsRectangle(0, 0, 100, 100))
    settings.setOutputSize(QSize(size, size))
    settings.setOutputDpi(72)
    settings.setBackgroundColor(QColor(background))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    assert not job.errors()
    return job.renderedImage()


def gray(image, x, y):
    color = image.pixelColor(x, y)
    return (color.red() + color.green() + color.blue()) / 3


def test_every_recipe_draws(qgis_app):
    from owen.simbologia.core import recipes

    wkt = {"point": ("Point", "POINT(50 50)"), "line": ("LineString", "LINESTRING(20 20, 50 70, 80 30)")}
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer

    for key, (_name, _help, color, builders) in recipes.CATALOG.items():
        for kind in builders:
            if kind == "polygon":
                layer = polygon_layer((1, square(30, 70)))
            else:
                layer = QgsVectorLayer(wkt[kind][0] + "?crs=EPSG:3857&field=z:double", "x", "memory")
                feature = QgsFeature(layer.fields())
                feature.setAttributes([5.0])
                feature.setGeometry(QgsGeometry.fromWkt(wkt[kind][1]))
                layer.dataProvider().addFeatures([feature])
            assert key in recipes.available(layer)
            recipes.apply_recipe(layer, key, color, elevation_field="z")
            image = render([layer])
            blank = image.pixelColor(0, 0) if key != recipes.FADE else image.pixelColor(50, 50)
            assert any(image.pixelColor(x, y) != blank for x in range(100) for y in range(100)), (key, kind)


def test_firefly_center_is_white_and_edge_fades(qgis_app):
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer
    from owen.simbologia.core import recipes

    layer = QgsVectorLayer("Point?crs=EPSG:3857", "x", "memory")
    feature = QgsFeature()
    feature.setGeometry(QgsGeometry.fromWkt("POINT(50 50)"))
    layer.dataProvider().addFeatures([feature])
    recipes.apply_recipe(layer, recipes.FIREFLY, "#ff0000", 2)
    image = render([layer], "#000000")
    assert image.pixelColor(50, 50).blue() > 240
    reds = [image.pixelColor(50 + d, 50).red() for d in (4, 9, 14, 19)]
    assert reds == sorted(reds, reverse=True) and reds[-1] == 0


def test_tanaka_light_and_shadow(qgis_app):
    from owen.simbologia.core import blend, recipes

    # el escalón alto se da primero: el orden de dibujo debe salir del campo de elevación
    layer = polygon_layer((200, square(35, 65)), (100, square(20, 80)))
    recipes.apply_recipe(layer, recipes.TANAKA, "#808080", 3, elevation_field="z")
    assert blend.current_blend(layer)[0] == "Luz fuerte"
    image = render([layer])
    flat = gray(image, 5, 5)
    assert gray(image, 50, 50) == pytest.approx(flat, abs=2)  # el gris desaparece
    assert gray(image, 33, 50) > flat + 60 and gray(image, 50, 33) > flat + 60  # izquierda y arriba
    assert gray(image, 66, 50) < flat - 60 and gray(image, 50, 66) < flat - 60  # derecha y abajo
    with pytest.raises(recipes.RecipeError):
        recipes.apply_recipe(layer, recipes.TANAKA, "#808080", elevation_field="no_existe")


def test_coast_beach_and_bluff(qgis_app):
    from owen.simbologia.core import recipes

    layer = polygon_layer((1, square(20, 80)))
    recipes.apply_recipe(layer, recipes.COAST, "#4f93b8", 3)
    image = render([layer])
    beach, bluff = image.pixelColor(78, 50), image.pixelColor(21, 50)
    assert beach.red() > beach.blue()  # arena, a la derecha
    assert bluff.lightness() < image.pixelColor(50, 50).lightness()  # barranco, a la izquierda


def test_fade_keeps_area_and_covers_map_edge(qgis_app):
    from owen.simbologia.core import recipes

    layer = polygon_layer((1, square(40, 60)))
    recipes.apply_recipe(layer, recipes.FADE, "#ffffff", 0.5)
    image = render([layer], "#000000")
    assert gray(image, 50, 50) == 0
    assert gray(image, 64, 50) < gray(image, 72, 50) < gray(image, 85, 50)
    assert gray(image, 1, 50) > 200 and gray(image, 98, 50) > 200


def test_hachures_point_downhill(qgis_app, tmp_path):
    """Con el sentido de ``gdal:contour`` (lado alto a la izquierda) los trazos van al lado bajo."""
    from osgeo import gdal, ogr
    from qgis.core import QgsVectorLayer
    from owen.simbologia.core import recipes

    make_raster(tmp_path / "dem.tif")  # sube de oeste a este
    source = gdal.Open(str(tmp_path / "dem.tif"))
    target = ogr.GetDriverByName("GPKG").CreateDataSource(str(tmp_path / "c.gpkg"))
    contours = target.CreateLayer("c", None, ogr.wkbLineString)
    contours.CreateField(ogr.FieldDefn("z", ogr.OFTReal))
    gdal.ContourGenerate(source.GetRasterBand(1), 0, 0, [50.0], 1, -9999, contours, -1, 0)
    contours = None
    target = None
    layer = QgsVectorLayer(str(tmp_path / "c.gpkg"), "c", "ogr")
    recipes.apply_recipe(layer, recipes.HACHURE, "#000000", 2)
    from qgis.core import QgsCoordinateReferenceSystem

    layer.setCrs(QgsCoordinateReferenceSystem("EPSG:3857"))
    image = render([layer], "#ffffff")
    low = sum(255 - gray(image, x, y) for x in range(35, 50) for y in range(55, 95))
    high = sum(255 - gray(image, x, y) for x in range(52, 67) for y in range(55, 95))
    assert low > 20 * max(high, 1)


def test_classes_keep_their_colors(qgis_app):
    from qgis.core import QgsCategorizedSymbolRenderer, QgsMarkerSymbol, QgsRendererCategory
    from owen.simbologia.core import recipes

    layer = make_layer("Point")
    layer.setRenderer(QgsCategorizedSymbolRenderer("tipo", [
        QgsRendererCategory(value, QgsMarkerSymbol.createSimple({"color": color}), value)
        for value, color in (("A", "#ff0000"), ("B", "#0000ff"))]))
    recipes.apply_recipe(layer, recipes.ORB, "#00ff00", keep_classes=True)
    renderer = layer.renderer()
    categories = renderer.categories()
    assert [c.label() for c in categories] == ["A", "B"]
    assert [c.symbol().symbolLayerCount() for c in categories] == [7, 7]
    recipes.apply_recipe(layer, recipes.ORB, "#00ff00")
    assert layer.renderer().type() == "singleSymbol"
    with pytest.raises(recipes.RecipeError):
        recipes.apply_recipe(layer, recipes.COAST, "#00ff00")


def test_slope_aspect_and_hillshade():
    from owen.simbologia.core import terrain

    rows, columns = np.mgrid[0:9, 0:9].astype(float)
    slope, aspect = terrain.slope_aspect(columns * 10, 10.0)  # sube al este: mira al oeste
    assert np.degrees(slope[4, 4]) == pytest.approx(45) and aspect[4, 4] == pytest.approx(270)
    _slope, aspect = terrain.slope_aspect(rows * 10, 10.0)  # la fila 0 es el norte: baja al norte
    assert aspect[4, 4] % 360 == pytest.approx(0)
    slope, _aspect = terrain.slope_aspect(columns * 10, (20.0, 10.0))
    assert np.tan(slope[4, 4]) == pytest.approx(0.5)
    assert terrain.hillshade_grid(columns * 10, 10.0, 270, 45)[4, 4] == pytest.approx(255)
    assert terrain.hillshade_grid(columns * 10, 10.0, 90, 45)[4, 4] == pytest.approx(0, abs=1e-6)


def test_composite_shadings(qgis_app, tmp_path):
    from owen.simbologia.core import terrain

    dem = make_raster(tmp_path / "dem.tif")
    folder = str(tmp_path)
    modes = [mode for _layer, mode in terrain.build_chromatic(dem, folder)]
    assert modes == ["Normal", "Pantalla", "Pantalla"]
    modes = [mode for _layer, mode in terrain.build_ambient(dem, folder)]
    assert modes == ["Normal", "Luz suave", "Luz suave", "Multiplicar", "Multiplicar", "Multiplicar", "Luz suave"]
    mist = terrain.build_mist(dem, folder)
    assert all(layer.isValid() for layer, _mode in mist)
    image = render([mist[-1][0]], "#000000")
    assert gray(image, 10, 75) > gray(image, 40, 75) > gray(image, 90, 75)  # niebla solo en lo bajo (oeste)
    shadow, light = [layer for layer, _mode in terrain.build_pebbles(dem, folder, step=10)]
    # la rampa mira al oeste: la luz del noroeste la ilumina
    assert max(f["magnitud"] for f in light.getFeatures()) > 0
    assert max(f["magnitud"] for f in shadow.getFeatures()) == 0
    with pytest.raises(terrain.TerrainError):
        terrain.build_mist(dem, str(tmp_path / "no_existe"))


def test_aspect_hachures(qgis_app, tmp_path):
    from owen.simbologia.core import terrain

    layer = terrain.aspect_hachures(make_raster(tmp_path / "dem.tif"), str(tmp_path), blur=1)
    areas = {}
    for feature in layer.getFeatures():
        areas[feature["clase"]] = areas.get(feature["clase"], 0) + feature.geometry().area()
    assert max(areas, key=areas.get) == 7  # oeste
    image = render([layer], "#ffffff")
    columns = [min(gray(image, x, y) for x in range(40, 60)) for y in range(60, 90)]
    assert max(columns) - min(columns) > 40  # líneas este-oeste: filas oscuras y claras


def test_shimmer_rays_stay_on_the_point(qgis_app):
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer
    from owen.simbologia.core import recipes

    layer = QgsVectorLayer("Point?crs=EPSG:3857", "x", "memory")
    feature = QgsFeature()
    feature.setGeometry(QgsGeometry.fromWkt("POINT(60 30)"))  # y = 30 → fila 70
    layer.dataProvider().addFeatures([feature])
    recipes.apply_recipe(layer, recipes.SHIMMER, "#ffb347", 1.5)
    image = render([layer], "#000000")
    assert gray(image, 60, 70) > 240
    assert gray(image, 82, 70) > gray(image, 76, 86) and gray(image, 60, 48) > 10  # rayo horizontal y vertical
    assert gray(image, 20, 20) == 0


def test_textures_are_seamless_and_embedded(qgis_app):
    import base64

    from qgis.PyQt.QtGui import QImage
    from owen.simbologia.core import textures

    for source in (textures.paper(), textures.watercolor("#5b9a8b"), textures.stipple("#000000", 80), textures.waves("#ffffff")):
        assert source.startswith("base64:") and len(source) < 200000
        image = QImage.fromData(base64.b64decode(source[7:]))
        size = image.width()
        assert size == textures.SIZE and image.hasAlphaChannel()
        alpha = np.array([[image.pixelColor(x, y).alpha() for x in range(size)] for y in range(size)], dtype=float)
        for axis in (0, 1):  # el salto entre el último y el primer píxel es como cualquier otro
            steps = np.abs(alpha - np.roll(alpha, 1, axis=axis)).mean(axis=1 - axis)
            assert steps[0] <= steps[1:].max() * 1.15


def test_stipple_is_denser_near_the_coast(qgis_app):
    from owen.simbologia.core import recipes

    layer = polygon_layer((1, square(35, 65)))
    recipes.apply_recipe(layer, recipes.STIPPLE, "#000000")
    image = render([layer], "#ffffff")

    def ink(low, high):
        return np.mean([255 - gray(image, x, y) for x in range(65 + low, 65 + high) for y in range(35, 65)])

    assert ink(2, 8) > 2 * ink(10, 18) > 0


def test_casing_is_drawn_below_every_line(qgis_app):
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer
    from owen.simbologia.core import recipes

    layer = QgsVectorLayer("LineString?crs=EPSG:3857", "x", "memory")
    features = []
    for wkt in ("LINESTRING(10 50, 90 50)", "LINESTRING(50 10, 50 90)"):
        feature = QgsFeature()
        feature.setGeometry(QgsGeometry.fromWkt(wkt))
        features.append(feature)
    layer.dataProvider().addFeatures(features)
    recipes.apply_recipe(layer, recipes.CASING, "#ffd23f", 2)
    image = render([layer], "#ffffff")
    assert all(image.pixelColor(x, 50).red() > 240 for x in range(20, 80))  # el cruce no se corta
    assert min(gray(image, 30, y) for y in range(40, 50)) < 80


def test_river_widens_and_generalize_removes_spikes(qgis_app):
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer
    from owen.simbologia.core import recipes

    layer = QgsVectorLayer("LineString?crs=EPSG:3857", "x", "memory")
    feature = QgsFeature()
    feature.setGeometry(QgsGeometry.fromWkt("LINESTRING(5 50, 95 50)"))
    layer.dataProvider().addFeatures([feature])
    recipes.apply_recipe(layer, recipes.RIVER, "#000000", 2)
    image = render([layer], "#ffffff")
    widths = [sum(gray(image, x, y) < 128 for y in range(100)) for x in (15, 50, 88)]
    assert widths[0] < widths[1] < widths[2]
    spike = "POLYGON((20 20,80 20,80 80,51 80,51 95,49 95,49 80,20 80,20 20))"
    layer = polygon_layer((1, spike))
    recipes.apply_recipe(layer, recipes.GENERALIZE, "#000000")
    image = render([layer], "#ffffff")
    assert gray(image, 50, 10) == 255 and gray(image, 50, 50) == 0


def test_graphite_with_degrees_is_not_black(qgis_app, tmp_path):
    from osgeo import gdal, osr
    from qgis.core import QgsRasterLayer
    from owen.simbologia.core import terrain

    dataset = gdal.GetDriverByName("GTiff").Create(str(tmp_path / "g.tif"), 60, 60, 1, gdal.GDT_Float32)
    dataset.SetGeoTransform((-99, 1 / 3600, 0, 19, 0, -1 / 3600))
    reference = osr.SpatialReference()
    reference.ImportFromEPSG(4326)
    dataset.SetProjection(reference.ExportToWkt())
    rows, columns = np.mgrid[0:60, 0:60]
    dataset.GetRasterBand(1).WriteArray((2000.0 + 5 * columns + 3 * rows).astype("float32"))
    dataset = None
    dem = QgsRasterLayer(str(tmp_path / "g.tif"), "g")
    hill = terrain.build_graphite(dem, str(tmp_path))[0][0]
    assert hill.renderer().zFactor() == pytest.approx(1 / 111320)
    block = hill.renderer().block(1, dem.extent(), 60, 60)
    assert 60 < block.color(30, 30) % 256 < 250


def test_baked_blend_formulas():
    from owen.simbologia.core import bake

    def pixel(*rgba):
        return np.array([[rgba]], dtype=float)

    def lum(p):
        return p[0, 0, :3] @ np.array([0.3, 0.59, 0.11])

    red, gray_top = pixel(0.8, 0.2, 0.2, 1), pixel(0.5, 0.5, 0.5, 1)
    result = bake.mix(red, gray_top, bake.LUMINOSITY)
    assert lum(result) == pytest.approx(0.5) and result[0, 0, 0] > result[0, 0, 1]  # luz del gris, color rojo
    result = bake.mix(gray_top, red, bake.COLOR)
    assert lum(result) == pytest.approx(0.5) and result[0, 0, 0] > result[0, 0, 1]
    assert bake.mix(red, gray_top, bake.COLOR)[0, 0, :3] == pytest.approx([lum(red)] * 3)
    assert bake.mix(red, gray_top, bake.SATURATION)[0, 0, :3] == pytest.approx([lum(red)] * 3)
    hue = bake.mix(red, pixel(0.1, 0.1, 0.9, 1), bake.HUE)[0, 0]
    assert hue[2] == max(hue[:3])
    assert bake.mix(red, pixel(0, 0, 0, 0.25), bake.CUT)[0, 0, 3] == pytest.approx(0.75)
    for mode in bake.MODES:  # donde la capa de arriba es transparente no cambia nada
        assert bake.mix(red, pixel(0, 0, 0, 0), mode)[0, 0] == pytest.approx(red[0, 0])


def test_bake_writes_georeferenced_raster(qgis_app, tmp_path):
    from qgis.core import QgsFillSymbol, QgsRectangle, QgsSingleSymbolRenderer
    from owen.simbologia.core import bake, blend

    def filled(color, wkt):
        layer = polygon_layer((1, wkt))
        layer.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": color, "outline_style": "no"})))
        return layer

    bottom, top = filled("#cc3333", square(0, 100)), filled("#808080", square(0, 50))
    blend.apply_blend(top, "Multiplicar")  # la mezcla propia de la capa no se aplica dos veces
    extent = QgsRectangle(0, 0, 100, 100)
    layer = bake.bake(top, bottom, bake.COLOR, extent, top.crs(), 100, 100, tmp_path / "mezcla")
    assert layer.extent() == extent and layer.bandCount() == 4
    image = render([layer], "#00ff00")
    inside, outside = image.pixelColor(20, 80), image.pixelColor(80, 20)
    assert inside.red() == inside.green() == inside.blue()
    assert (outside.red(), outside.green()) == (0xCC, 0x33)
    cut = bake.bake(top, bottom, bake.CUT, extent, top.crs(), 100, 100, tmp_path / "corte.tif")
    assert render([cut], "#00ff00").pixelColor(20, 80).name() == "#00ff00"
    with pytest.raises(bake.BakeError):
        bake.bake(top, top, bake.COLOR, extent, top.crs(), 100, 100, tmp_path / "x.tif")


def test_vignette_follows_the_view(qgis_app):
    from qgis.core import QgsCoordinateReferenceSystem
    from owen.simbologia.core import bake

    image = render([bake.vignette_layer(QgsCoordinateReferenceSystem("EPSG:3857"), "#000000", 0.8)], "#ffffff")
    assert gray(image, 50, 50) > 250
    assert gray(image, 50, 50) > gray(image, 50, 4) > gray(image, 3, 3)
    assert gray(image, 3, 3) == pytest.approx(gray(image, 96, 96), abs=12)


def test_oblique_relief(qgis_app, tmp_path):
    from owen.simbologia.core import terrain

    grid = np.zeros((20, 3))
    grid[10, 1] = 50.0  # torre: a 45° y celda de 10 sube 5 filas y tapa las 4 de atrás
    result, extra = terrain.shear_oblique(grid, 10.0, 45)
    assert extra == 5 and result.shape == (25, 3)
    assert result[10, 1] == pytest.approx(50)  # fila 10 + 5 añadidas - 5 de altura
    assert np.all(result[5:, 0] == 0) and np.all(np.isnan(result[:5, 0]))
    assert np.all(np.diff(result[10:16, 1]) <= 0)  # la cara sur baja de la cima al suelo
    dem = make_raster(tmp_path / "dem.tif")
    layer = terrain.oblique_dem(dem, str(tmp_path), angle=45)
    assert layer.extent().yMinimum() == dem.extent().yMinimum()
    assert layer.extent().yMaximum() == pytest.approx(dem.extent().yMaximum() + 99)
    with pytest.raises(terrain.TerrainError):
        terrain.oblique_dem(dem, str(tmp_path), angle=0)


def test_cubes_follow_the_value(qgis_app):
    import math

    from owen.simbologia.core import recipes

    def hexagon(x):
        corners = ["%f %f" % (x + 20 * math.sin(math.radians(60 * i)), 50 + 20 * math.cos(math.radians(60 * i))) for i in range(7)]
        return "POLYGON((%s))" % ",".join(corners)

    layer = polygon_layer((25, hexagon(25)), (100, hexagon(75)))
    recipes.apply_recipe(layer, recipes.CUBES, "#0000ff", elevation_field="z")
    image = render([layer], "#ffffff")

    def blue(low, high):
        return sum(image.pixelColor(x, y).red() < 60 and image.pixelColor(x, y).blue() > 150
                   for x in range(low, high) for y in range(100))

    assert blue(50, 100) / blue(0, 50) == pytest.approx(4, rel=0.25)  # área proporcional al valor
    empty = polygon_layer((0, hexagon(50)))
    with pytest.raises(recipes.RecipeError):
        recipes.apply_recipe(empty, recipes.CUBES, "#0000ff", elevation_field="z")


def test_drawings_are_embedded_and_vary(qgis_app):
    import base64
    import xml.etree.ElementTree as ElementTree

    from owen.simbologia.core import drawings

    for kind in (drawings.MOUNTAIN, drawings.HILL, drawings.TREE):
        images = drawings.variants(kind)
        assert len(set(images)) == drawings.VARIANTS
        assert all(ElementTree.fromstring(base64.b64decode(image[7:])).tag.endswith("svg") for image in images)


def test_missing_cells_leave_no_dark_edge(qgis_app, tmp_path):
    from osgeo import gdal
    from owen.simbologia.core import terrain

    make_raster(tmp_path / "dem.tif")
    dataset = gdal.Open(str(tmp_path / "dem.tif"), gdal.GA_Update)
    values = np.full((50, 100), 1000.0, dtype="float32")  # llano a 1000 con una mitad vacía y un pico lejano
    values[:, :40], values[25, 90] = -9999, 9000
    dataset.GetRasterBand(1).WriteArray(values)
    dataset = None
    from qgis.core import QgsRasterLayer

    terrain.build_chromatic(QgsRasterLayer(str(tmp_path / "dem.tif"), "d"), str(tmp_path))
    shade = gdal.Open(str(tmp_path / "dem_luz_rojo.tif")).ReadAsArray()
    assert np.isnan(shade[10, 20]) and shade[10, 40] == pytest.approx(shade[10, 60])


@pytest.fixture
def dock(qgis_app):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    yield widget
    widget.deleteLater()


def test_recipes_panel(dock, tmp_path):
    from owen.simbologia.core import recipes

    layer = polygon_layer((1, square(20, 80)))
    dock.set_layer(layer)
    panel = dock.recipes_panel
    before = layer.renderer().dump()
    for index in range(panel.recipe.count()):
        panel.recipe.setCurrentIndex(index)
        assert panel.elevation.isHidden() == (panel.recipe.currentData() not in recipes.NEEDS_FIELD)
        failures = []
        panel.failed.connect(failures.append)
        panel.apply_recipe()
        panel.failed.disconnect(failures.append)
        assert not failures
        dock.set_layer(layer)  # el panel principal lee la receta sin fallar
    panel.restore()
    assert layer.renderer().dump() == before and not panel.restore_button.isEnabled()
    for geometry in ("Point", "LineString", "Polygon"):
        dock.set_layer(make_layer(geometry))
        assert not too_wide(dock)
    dock.set_layer(make_raster(tmp_path / "dem.tif"))
    assert panel.group.isHidden()


def test_shading_panel(dock, tmp_path):
    from qgis.core import QgsProject

    dock.set_layer(make_raster(tmp_path / "dem.tif"))
    panel = dock.terrain_panel
    messages, failures = [], []
    panel.done.connect(messages.append)
    panel.failed.connect(failures.append)
    panel.create_shading()
    assert failures and not messages  # falta la carpeta
    panel.shading_folder.setFilePath(str(tmp_path))
    panel.angle.setValue(60)
    failures.clear()
    for index in range(panel.shading.count()):
        panel.shading.setCurrentIndex(index)
        panel.create_shading()
    assert not failures and len(messages) == 6
    assert len(QgsProject.instance().layerTreeRoot().children()) == 6
    QgsProject.instance().clear()


def test_bake_and_vignette_panel(dock, tmp_path):
    from qgis.core import QgsProject

    project = QgsProject.instance()
    dem, other = make_raster(tmp_path / "dem.tif"), polygon_layer((1, square(0, 50)))
    project.addMapLayers([dem, other])
    dock.set_layer(dem)
    panel = dock.terrain_panel
    failures = []
    panel.failed.connect(failures.append)
    panel.bake_bottom.setLayer(other)
    panel.create_bake()
    assert len(failures) == 1  # falta el archivo
    panel.bake_file.setFilePath(str(tmp_path / "mezcla.tif"))
    panel.create_bake()
    panel.create_vignette()
    assert len(failures) == 1
    names = [node.name() for node in project.layerTreeRoot().children()]
    assert names[0] == "Viñeta" and len(names) == 4
    project.clear()
