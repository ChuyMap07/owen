"""Fase 8: modos de mezcla y recetas de terreno (grafito, terrazas con falso 3D)."""

import numpy as np
import pytest

from conftest import HAS_QGIS, make_raster

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def test_box_blur_and_curvature():
    from owen.simbologia.core import terrain

    grid = np.zeros((9, 9))
    grid[4, 4] = 9.0
    blurred = terrain.box_blur(grid, 3)
    assert blurred[4, 4] == pytest.approx(1.0)
    assert blurred.sum() == pytest.approx(9.0)
    # una cima es convexa (curvatura positiva) y su entorno inmediato, cóncavo
    curved = terrain.curvature(grid, 1.0)
    assert curved[4, 4] > 0 > curved[4, 5]
    with pytest.raises(terrain.TerrainError):
        terrain.box_blur(grid, 0)


def test_blend_roundtrip(qgis_app, tmp_path):
    from qgis.core import QgsVectorLayer
    from owen.simbologia.core import blend

    layer = QgsVectorLayer("Polygon?crs=EPSG:3857", "a", "memory")
    blend.apply_blend(layer, "Luz fuerte", "Multiplicar")
    assert blend.current_blend(layer) == ("Luz fuerte", "Multiplicar")
    blend.apply_blend(layer)
    assert blend.current_blend(layer) == ("Normal", "Normal")
    with pytest.raises(ValueError):
        blend.apply_blend(layer, "Inventado")


def test_graphite(qgis_app, tmp_path):
    from owen.simbologia.core import blend, terrain

    dem = make_raster(tmp_path / "dem.tif")
    layers = terrain.build_graphite(dem, str(tmp_path), blur=4)
    assert [mode for _l, mode in layers] == ["Normal", "Luz suave", "Luz suave", "Luz suave"]
    assert all(layer.isValid() for layer, _m in layers)
    assert blend.current_blend(layers[1][0])[0] == "Luz suave"
    assert (tmp_path / "dem_fina.tif").exists() and (tmp_path / "dem_general.tif").exists()
    with pytest.raises(terrain.TerrainError):
        terrain.build_graphite(dem, str(tmp_path / "no_existe"))


def test_stack_style(qgis_app):
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer
    from owen.simbologia.core import terrain

    layer = QgsVectorLayer("Polygon?crs=EPSG:3857&field=ELEV_MIN:double", "t", "memory")
    for index in range(3):
        feature = QgsFeature(layer.fields())
        feature.setAttribute("ELEV_MIN", 100.0 * index)
        feature.setGeometry(QgsGeometry.fromWkt("POLYGON((0 0,10 0,10 10,0 10,0 0))"))
        layer.dataProvider().addFeature(feature)
    layer.updateExtents()
    terrain.style_stack(layer, "ELEV_MIN", divisor=10)
    fill = layer.renderer().symbol().symbolLayer(0)
    props = fill.dataDefinedProperties()
    offset = props.property(next(k for k in props.propertyKeys() if props.property(k).expressionString().startswith("'0,'")))
    assert "ELEV_MIN" in offset.expressionString()
    # la elevación mayor sube más (offset Y más negativo)
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsSymbolLayerUtils

    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    feats = {f["ELEV_MIN"]: f for f in layer.getFeatures()}
    values = []
    for elev in (0.0, 200.0):
        context.setFeature(feats[elev])
        point, valid = QgsSymbolLayerUtils.toPoint(QgsExpression(offset.expressionString()).evaluate(context))
        assert valid  # QGIS entiende el desplazamiento
        values.append(point.y())
    assert values == [0, -20]
    color = next(props.property(k) for k in props.propertyKeys() if "color_mix_rgb" in props.property(k).expressionString())
    context.setFeature(feats[200.0])
    assert QgsExpression(color.expressionString()).evaluate(context) is not None  # la expresión de color es válida
    with pytest.raises(terrain.TerrainError):
        terrain.style_stack(layer, "no_existe")
    shadow = terrain.shadow_layer(layer, "ELEV_MIN")
    assert shadow.opacity() == 0.5


def test_terrain_tab_in_dock(qgis_app, tmp_path):
    from qgis.core import QgsProject
    from conftest import make_layer
    from owen.simbologia.ui.dock import SymbologyDock

    dock = SymbologyDock(None)
    try:
        dem = make_raster(tmp_path / "dem.tif")
        dock.set_layer(dem)
        assert dock.tool_actions["terrain"].isVisible()
        assert dock.terrain_panel.graphite_group.isEnabled()
        # mezcla desde el panel
        dock.terrain_panel.layer_mode.setCurrentText("Luz suave")
        dock.terrain_panel.apply_blend()
        from owen.simbologia.core import blend

        assert blend.current_blend(dem)[0] == "Luz suave"
        # sin carpeta: error visible, no silencioso
        errors = []
        dock.terrain_panel.failed.connect(errors.append)
        dock.terrain_panel.create_graphite()
        assert errors and "carpeta" in errors[0]
        # con carpeta: crea el grupo en el proyecto
        project = QgsProject.instance()
        before = len(project.mapLayers())
        dock.terrain_panel.graphite_folder.setFilePath(str(tmp_path))
        dock.terrain_panel.create_graphite()
        assert len(project.mapLayers()) == before + 4
        project.clear()
    finally:
        dock.deleteLater()


def test_random_wave_expression(qgis_app):
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsGeometry
    from owen.simbologia.core import line_effects

    effect = {"type": "CIMGeometricEffectWave", "waveform": "GeometricEffectWaveform.Random", "period": 8, "amplitude": 2, "seed": 3}
    expression, skipped = line_effects.build_expression([effect])
    assert "wave_randomized" in expression and not skipped
    context = QgsExpressionContext()
    context.appendScope(QgsExpressionContextUtils.globalScope())
    context.setGeometry(QgsGeometry.fromWkt("LINESTRING(0 0,200 0)"))
    first = QgsExpression(expression).evaluate(context)
    second = QgsExpression(expression).evaluate(context)
    assert first.isGeosValid() and first.asWkt() == second.asWkt()  # misma semilla, mismo dibujo
    assert first.asWkt() != "LINESTRING(0 0,200 0)"
    # la onda senoidal sigue igual
    assert line_effects.build_expression([{"type": "CIMGeometricEffectWave"}])[0].startswith("wave(")


def test_picture_stroke_embedded(qgis_app):
    import base64
    from qgis.PyQt.QtCore import QBuffer, QByteArray, QIODevice
    from qgis.PyQt.QtGui import QColor, QImage
    from qgis.core import QgsRasterLineSymbolLayer
    from owen.simbologia.core import cim

    image = QImage(4, 4, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    image.save(buffer, "PNG")
    url = "data:image/png;base64," + base64.b64encode(bytes(data)).decode()
    notes = []
    layer = cim._convert_layer({"type": "CIMPictureStroke", "url": url, "width": 6}, None, notes)
    assert isinstance(layer, QgsRasterLineSymbolLayer) and layer.width() == 6 and not notes
    layer = cim._convert_layer({"type": "CIMPictureStroke", "url": "", "width": 2}, None, notes)
    assert not isinstance(layer, QgsRasterLineSymbolLayer) and notes


def _poly_layer(wkt="POLYGON((20 20,80 20,80 80,20 80,20 20))"):
    from qgis.core import QgsFeature, QgsGeometry, QgsVectorLayer

    layer = QgsVectorLayer("Polygon?crs=EPSG:3857&field=id:integer", "aoi", "memory")
    feature = QgsFeature(layer.fields())
    feature.setGeometry(QgsGeometry.fromWkt(wkt))
    layer.dataProvider().addFeature(feature)
    layer.updateExtents()
    return layer


def _render(layers, extent, size=100):
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsMapRendererSequentialJob, QgsMapSettings

    settings = QgsMapSettings()
    settings.setLayers(layers)
    settings.setDestinationCrs(layers[0].crs())
    settings.setExtent(extent)
    settings.setOutputSize(QSize(size, size))
    settings.setBackgroundColor(QColor("#808080"))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    return job.renderedImage()


def test_group_layer_blend(qgis_app):
    from qgis.core import QgsGroupLayer, QgsProject, QgsRectangle
    from owen.simbologia.core import blend, composite

    project = QgsProject()
    group = composite.group_layer(project, "g", [_poly_layer()], mode="Luz fuerte", opacity=0.8)
    assert isinstance(group, QgsGroupLayer) and group.isValid()
    assert blend.current_blend(group)[0] == "Luz fuerte" and group.opacity() == 0.8
    with pytest.raises(composite.CompositeError):
        composite.group_layer(project, "vacío", [])


def test_sunken_area_neutral_outside_dark_inside_edge(qgis_app):
    from qgis.core import QgsProject, QgsRectangle
    from owen.simbologia.core import composite

    project = QgsProject()
    aoi = _poly_layer("POLYGON((200 200,800 200,800 800,200 800,200 200))")
    group = composite.sunken_area(project, aoi)
    image = _render([group], QgsRectangle(0, 0, 1000, 1000), 500)
    outside = image.pixelColor(10, 10).lightness()
    center = image.pixelColor(250, 250).lightness()
    edge = image.pixelColor(110, 250).lightness()  # 10 px dentro del perímetro (x = 100 px)
    assert abs(outside - 128) <= 3  # la máscara gris es neutra con Luz fuerte
    assert abs(center - 128) <= 3
    assert edge < 60  # sombra interior oscura pegada al borde
    elevated = composite.sunken_area(project, _poly_layer("POLYGON((200 200,800 200,800 800,200 800,200 200))"), elevated=True)
    image = _render([elevated], QgsRectangle(0, 0, 1000, 1000), 500)
    assert abs(image.pixelColor(250, 250).lightness() - 128) <= 3  # interior gris neutro
    assert image.pixelColor(90, 250).lightness() < 60  # la sombra cae afuera del perímetro
    with pytest.raises(composite.CompositeError):
        composite.sunken_area(project, None)


def test_color_transform_vector_and_raster(qgis_app, tmp_path):
    from qgis.core import QgsRenderContext
    from owen.simbologia.core import composite

    layer = _poly_layer()
    symbol = layer.renderer().symbol()
    symbol.setColor(__import__("qgis.PyQt.QtGui", fromlist=["QColor"]).QColor(200, 50, 10))
    composite.apply_color_transform(layer, invert=True)
    composite.apply_color_transform(layer, invert=True)  # reaplicar no acumula
    props = layer.renderer().symbol().symbolLayer(0).dataDefinedProperties()
    expressions = [props.property(k).expressionString() for k in props.propertyKeys() if props.property(k).isActive()]
    assert any("color_rgb(55, 205, 245)" in e for e in expressions)
    composite.apply_color_transform(layer)  # quitar
    props = layer.renderer().symbol().symbolLayer(0).dataDefinedProperties()
    assert not [k for k in props.propertyKeys() if props.property(k).isActive()]
    raster = make_raster(tmp_path / "r.tif")
    composite.apply_color_transform(raster, invert=True)
    assert raster.hueSaturationFilter().invertColors()
    assert composite.apply_color_transform(raster, hue=40)


def test_angular_waves_and_bloom_and_truncate(qgis_app):
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsGeometry
    from owen.simbologia.core import labels, layer_effects, line_effects

    for shape in ("Triangle", "Square"):
        expression, skipped = line_effects.build_expression(
            [{"type": "CIMGeometricEffectWave", "waveform": shape, "period": 10, "amplitude": 3}])
        context = QgsExpressionContext()
        context.appendScope(QgsExpressionContextUtils.globalScope())
        context.setGeometry(QgsGeometry.fromWkt("LINESTRING(0 0,100 0)"))
        result = QgsExpression(expression).evaluate(context)
        assert not skipped and result.isGeosValid(), (shape, QgsExpression(expression).evalErrorString())
        points = [(round(p.x(), 1), round(p.y(), 1)) for p in result.asPolyline()]
        # Como ArcGIS Pro: la onda completa mide 2 periodos (5 ondas en 100), la altura total es la amplitud y sale de la línea.
        assert points[0] == (0, 0) and points[-1] == (100, 0) and {abs(y) for _x, y in points[1:-1]} == {1.5}, points[:6]
        assert len(points) == (12 if shape == "Triangle" else 22)
    notes = []
    assert layer_effects.build_effect({"type": "CIMBloomEffect", "radius": 4, "intensity": 0.5}, notes) is not None and notes
    assert layer_effects.color_transform([{"type": "CIMInvertEffect"}, {"type": "CIMHueRotateEffect", "angle": 30}]) == (True, 30.0)
    config = labels.from_cim_label_class(
        {"expression": "$feature.NOMBRE", "maplexLabelPlacementProperties": {"canTruncateLabel": True, "truncationMarkerCharacter": "."}},
        "point", maplex=True)
    cfg = config[0] if isinstance(config, tuple) else config
    cfg = cfg if isinstance(cfg, dict) else config
    assert cfg["truncate"]["max"] == 15


def test_curvature_matches_arcgis_spatial_analyst():
    """Parche de 6×6 de un MDE sintético y la curvatura que dio ``arcpy.sa.Curvature`` (celda de 30 m)."""
    from owen.simbologia.core import terrain

    dem = np.array([
        [1385.818, 1385.868, 1384.087, 1380.491, 1375.104, 1367.954],
        [1413.844, 1413.889, 1412.071, 1408.406, 1402.917, 1395.636],
        [1440.818, 1440.862, 1439.013, 1435.286, 1429.707, 1422.306],
        [1466.651, 1466.698, 1464.825, 1461.046, 1455.388, 1447.879],
        [1491.26, 1491.314, 1489.423, 1485.601, 1479.874, 1472.272],
        [1514.562, 1514.628, 1512.724, 1508.869, 1503.084, 1495.403]])
    arcgis = np.array([
        [0.32355, 0.32107, 0.31753, 0.31292], [0.33652, 0.33404, 0.3304, 0.32582],
        [0.34905, 0.34649, 0.34287, 0.33816], [0.36096, 0.35844, 0.35476, 0.35004]])
    assert np.abs(terrain.curvature(dem, 30.0)[1:5, 1:5] - arcgis).max() < 2e-3
