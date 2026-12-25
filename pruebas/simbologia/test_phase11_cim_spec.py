"""Fase 11: paridad con la especificación pública del CIM (colocaciones, efectos, rampas, Maplex y .lyrx)."""

import json

import pytest

from conftest import HAS_QGIS, make_layer, make_raster

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

DOT = {
    "type": "CIMVectorMarker", "enable": True, "size": 6, "frame": {"xmin": -1, "ymin": -1, "xmax": 1, "ymax": 1},
    "markerGraphics": [{
        "type": "CIMMarkerGraphic", "geometry": {"rings": [[[-1, -1], [-1, 1], [1, 1], [1, -1], [-1, -1]]]},
        "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [
            {"type": "CIMSolidFill", "enable": True, "color": {"type": "CIMRGBColor", "values": [255, 0, 0, 100]}}]},
    }],
}


def rgb(*values):
    return {"type": "CIMRGBColor", "values": list(values) + [100]}


def placed(symbol_type, name, notes=None, **options):
    from owen.simbologia.core import cim

    marker = dict(DOT, markerPlacement=dict(options, type="CIMMarkerPlacement" + name))
    return cim.convert_symbol({"type": symbol_type, "symbolLayers": [marker]}, notes if notes is not None else [])


def render(symbol, wkt):
    """Dibuja una entidad (100 × 100 unidades = 200 × 200 px). Devuelve una función ``pinta(x, y)`` en unidades del mapa."""
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import (QgsFeature, QgsGeometry, QgsMapRendererSequentialJob, QgsMapSettings,
                           QgsRectangle, QgsSingleSymbolRenderer, QgsVectorLayer)

    geometry = QgsGeometry.fromWkt(wkt)
    layer = QgsVectorLayer(wkt.split("(")[0].strip().title().replace("string", "String") + "?crs=EPSG:3857", "dibujo", "memory")
    assert layer.isValid()
    feature = QgsFeature()
    feature.setGeometry(geometry)
    layer.dataProvider().addFeatures([feature])
    layer.updateExtents()
    layer.setRenderer(QgsSingleSymbolRenderer(symbol.clone()))
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setExtent(QgsRectangle(0, 0, 100, 100))
    settings.setOutputSize(QSize(200, 200))
    settings.setOutputDpi(96)
    settings.setBackgroundColor(QColor("white"))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    image = job.renderedImage()

    def paints(x, y, margin=3):
        px, py = int(x * 2), int(200 - y * 2)
        return any(image.pixelColor(i, j).lightness() < 200
                   for i in range(max(0, px - margin), min(200, px + margin + 1))
                   for j in range(max(0, py - margin), min(200, py + margin + 1)))

    return paints


LINE = "LINESTRING(10 50, 90 50)"
SQUARE = "POLYGON((30 30, 70 30, 70 70, 30 70, 30 30))"


# -- colocación de marcadores -----------------------------------------------------------

def test_line_placements_draw_where_the_spec_says(qgis_app):
    draw = render(placed("CIMLineSymbol", "AtRatioPositions", positionArray=[0, 0.25, 1]), LINE)
    assert draw(10, 50) and draw(30, 50) and draw(90, 50) and not draw(50, 50) and not draw(70, 50)
    draw = render(placed("CIMLineSymbol", "OnLine", relativeTo="LineEnd"), LINE)
    assert draw(90, 50) and not draw(10, 50) and not draw(50, 50)
    draw = render(placed("CIMLineSymbol", "AtExtremities", extremityPlacement="JustBegin"), LINE)
    assert draw(10, 50) and not draw(90, 50)
    bent = "LINESTRING(10 50, 40 80, 90 50)"
    draw = render(placed("CIMLineSymbol", "OnVertices", placeOnRegularVertices=True), bent)
    assert draw(40, 80) and not draw(10, 50) and not draw(90, 50)
    draw = render(placed("CIMLineSymbol", "OnVertices", placeOnEndPoints=True), bent)
    assert draw(10, 50) and draw(90, 50) and not draw(40, 80)


def test_repeated_template_is_one_interval(qgis_app):
    notes = []
    symbol = placed("CIMLineSymbol", "AlongLineSameSize", notes, placementTemplate=[20, 20], endings="WithHalfGap")
    layer = symbol.symbolLayer(0)
    assert layer.interval() == 20 and layer.offsetAlongLine() == 10 and not notes


def test_measured_units_use_map_units(qgis_app):
    from owen.simbologia.core.cim_placement import _map_units

    symbol = placed("CIMLineSymbol", "AtMeasuredUnits", interval=100)
    layer = symbol.symbolLayer(0)
    assert layer.interval() == 100 and layer.intervalUnit() == _map_units()


def test_polygon_placements(qgis_app):
    draw = render(placed("CIMPolygonSymbol", "AroundPolygon", position="Top", offset=3), SQUARE)
    assert draw(50, 72) and not draw(50, 28) and not draw(50, 50)
    draw = render(placed("CIMPolygonSymbol", "AroundPolygon", position="BottomLeft"), SQUARE)
    assert draw(30, 30) and not draw(70, 70) and not draw(50, 72)
    draw = render(placed("CIMPolygonSymbol", "PolygonCenter", method="CenterOfMass", offsetY=15), SQUARE)
    assert draw(50, 60) and not draw(50, 50, 1)  # 15 pt = 20 px = 10 unidades hacia arriba
    draw = render(placed("CIMPolygonSymbol", "OnVertices", placeOnRegularVertices=True, placeOnEndPoints=True), SQUARE)
    assert draw(70, 70) and not draw(50, 50)
    draw = render(placed("CIMPolygonSymbol", "AtRatioPositions", positionArray=[0.5]), SQUARE)
    assert draw(70, 70) and not draw(50, 50)


def test_inside_polygon_options(qgis_app):
    from qgis.core import QgsPointPatternFillSymbolLayer

    symbol = placed("CIMPolygonSymbol", "InsidePolygon", stepX=12, stepY=8, shiftOddRows=True, gridAngle=30)
    fixed = symbol.symbolLayer(0)
    assert isinstance(fixed, QgsPointPatternFillSymbolLayer)
    assert (fixed.distanceX(), fixed.distanceY(), fixed.displacementX(), fixed.angle()) == (12, 8, 6, -30)
    other = placed("CIMPolygonSymbol", "InsidePolygon", stepX=12, stepY=8, gridType="Random", seed=7)
    random = other.symbolLayer(0)
    assert isinstance(random, QgsPointPatternFillSymbolLayer) and random.seed() == 7
    assert (random.maximumRandomDeviationX(), random.maximumRandomDeviationY()) == (6, 4)  # cada marcador, dentro de su celda


# -- efectos geométricos -----------------------------------------------------------------

def stroke(*effects, **extra):
    return dict({"type": "CIMSolidStroke", "enable": True, "width": 1, "color": rgb(0, 0, 0), "effects": list(effects)}, **extra)


def test_new_effects_build_valid_expressions(qgis_app):
    from qgis.core import QgsExpression
    from owen.simbologia.core import line_effects

    cases = [("Arrow", {"arrowType": kind, "width": 5}) for kind in ("OpenEnded", "Block", "Crossed")]
    cases += [("EnclosingPolygon", {"method": m}) for m in ("ClosePath", "ConvexHull", "RectangularBox")]
    cases += [("OffsetTangent", {"method": m, "offset": 5}) for m in ("BeginningOfLine", "EndOfLine")]
    cases += [("Radial", {"angle": 90, "length": 5}), ("CircularSector", {"startAngle": 0, "endAngle": 90, "radius": 5}),
              ("RegularPolygon", {"edges": 6, "radius": 5}), ("RegularPolygon", {"edges": 0, "radius": 5}), ("AddControlPoints", {})]
    for name, options in cases:
        expression, skipped = line_effects.build_expression([dict(options, type="CIMGeometricEffect" + name)])
        parsed = QgsExpression(expression or "$geometry")
        assert not skipped and not parsed.hasParserError(), (name, parsed.parserErrorString())


def test_effects_draw(qgis_app):
    from owen.simbologia.core import cim

    def symbol(kind, *layers):
        notes = []
        result = cim.convert_symbol({"type": kind, "symbolLayers": list(layers)}, notes)
        assert not notes
        return result

    # Radial en un punto: 90° (antihorario) = hacia arriba, 30 pt = 40 px = 20 unidades.
    draw = render(symbol("CIMPointSymbol", stroke({"type": "CIMGeometricEffectRadial", "angle": 90, "length": 30})), "POINT(50 50)")
    assert draw(50, 65) and not draw(50, 35) and not draw(65, 50)
    # Sector de 0° a 90°: cuadrante superior derecho.
    sector = {"type": "CIMSolidFill", "enable": True, "color": rgb(0, 0, 0),
              "effects": [{"type": "CIMGeometricEffectCircularSector", "startAngle": 0, "endAngle": 90, "radius": 30}]}
    draw = render(symbol("CIMPointSymbol", sector), "POINT(50 50)")
    assert draw(57, 57) and not draw(43, 43) and not draw(57, 43)
    # Flecha: la punta es más ancha que el cuerpo.
    draw = render(symbol("CIMLineSymbol", stroke({"type": "CIMGeometricEffectArrow", "arrowType": "OpenEnded", "width": 15})), LINE)
    assert draw(40, 55) and draw(40, 45) and not draw(40, 50, 1) and draw(90, 50)
    # Envolvente: el trazo dibuja solo el contorno del rectángulo.
    box = {"type": "CIMGeometricEffectEnclosingPolygon", "method": "RectangularBox"}
    draw = render(symbol("CIMLineSymbol", stroke(box)), "LINESTRING(20 20, 80 80)")
    assert draw(20, 80) and draw(80, 20) and not draw(30, 60)
    # Tangente: la línea se corre hacia delante 15 pt = 10 unidades.
    draw = render(symbol("CIMLineSymbol", stroke({"type": "CIMGeometricEffectOffsetTangent", "offset": 15})), "LINESTRING(20 50, 60 50)")
    assert draw(68, 50) and not draw(24, 50)


# -- rampas ------------------------------------------------------------------------------

def test_multipart_ramp_keeps_every_color(qgis_app):
    from owen.simbologia.core import cim, cim_ramps

    part = lambda a, b: {"type": "CIMLinearContinuousColorRamp", "fromColor": rgb(*a), "toColor": rgb(*b)}  # noqa: E731
    ramp = {"type": "CIMMultipartColorRamp", "weights": [3, 1],
            "colorRamps": [part((255, 0, 0), (255, 255, 0)), part((255, 255, 0), (0, 0, 255))]}
    result = cim_ramps.ramp_from_cim(ramp, [])
    assert [round(s.offset, 3) for s in result.stops()] == [0.75]
    assert result.color(0.75).name() == "#ffff00" and result.color2().name() == "#0000ff"
    notes = []
    symbol = cim.convert_symbol({"type": "CIMPolygonSymbol", "symbolLayers": [
        {"type": "CIMGradientFill", "enable": True, "colorRamp": ramp, "gradientMethod": "Linear"}]}, notes)
    fill = symbol.symbolLayer(0)
    assert not notes and fill.colorRamp() is not None and fill.colorRamp().color(0.75).name() == "#ffff00"


def test_polar_ramp_goes_through_hues(qgis_app):
    from owen.simbologia.core import cim_ramps

    ramp = {"type": "CIMPolarContinuousColorRamp", "polarDirection": "Counterclockwise",
            "fromColor": {"type": "CIMHSVColor", "values": [0, 100, 100, 100]}, "toColor": {"type": "CIMHSVColor", "values": [240, 100, 100, 100]}}
    assert abs(cim_ramps.ramp_from_cim(ramp, []).color(0.5).hsvHue() - 120) <= 1
    ramp["polarDirection"] = "Clockwise"
    assert abs(cim_ramps.ramp_from_cim(ramp, []).color(0.5).hsvHue() - 300) <= 1


# -- Maplex ------------------------------------------------------------------------------

def label_config(kind, **props):
    from owen.simbologia.core import labels

    return labels.from_cim_label_class({"expression": "$feature.tipo", "expressionEngine": "Arcade", "maplexLabelPlacementProperties": props}, kind, True)


def test_maplex_placement_methods(qgis_app):
    from qgis.core import Qgis
    from owen.simbologia.core import labels

    config, notes = label_config("point", pointPlacementMethod="NorthEastOfPoint", primaryOffset=2, primaryOffsetUnit="MM")
    settings = labels.build_settings(config, "point")
    assert settings.placement == Qgis.LabelPlacement.OverPoint and (settings.xOffset, settings.yOffset) == (2, -2) and not notes
    config, _ = label_config("line", linePlacementMethod="CenteredCurvedOnLine")
    settings = labels.build_settings(config, "line")
    assert settings.placement == Qgis.LabelPlacement.Curved
    line = settings.lineSettings()
    assert line.placementFlags() & labels._enum(Qgis, "LabelLinePlacementFlag", "OnLine")
    config, _ = label_config("polygon", polygonPlacementMethod="HorizontalAroundPolygon")
    assert labels.build_settings(config, "polygon").placement == Qgis.LabelPlacement.OutsidePolygons
    config, _ = label_config("polygon", polygonPlacementMethod="HorizontalInPolygon", canPlaceLabelOutsidePolygon=True)
    flags = labels.build_settings(config, "polygon").polygonPlacementFlags()
    assert flags & labels._enum(Qgis, "LabelPolygonPlacementFlag", "AllowPlacementOutsideOfPolygon")


def test_maplex_units_and_never_remove(qgis_app):
    config, notes = label_config("line", repeatLabel=True, minimumRepetitionInterval=30, repetitionIntervalUnit="MM", canRemoveOverlappingLabel=False)
    assert config["repeat"] == 30 and not config["overlap"] and not notes
    config, notes = label_config("line", neverRemoveLabel=True, primaryOffset=50, primaryOffsetUnit="Percentage")
    assert config["overlap"] is True and "cim_placement" not in config and "porcentaje" in notes[0]


def test_placement_survives_reading_the_layer(qgis_app):
    from owen.simbologia.core import labels

    layer = make_layer("Point")
    config, _ = label_config("point", pointPlacementMethod="WestOfPoint")
    labels.apply_labels(layer, config)
    assert labels.read_labels(layer)["cim_placement"] == {"method": "WestOfPoint"}


# -- .lyrx ráster ------------------------------------------------------------------------

@pytest.fixture
def raster(qgis_app, tmp_path):
    return make_raster(str(tmp_path / "r.tif"), 3)


def lyrx(tmp_path, **definition):
    path = tmp_path / "capa.lyrx"
    path.write_text(json.dumps({"type": "CIMLayerDocument", "layerDefinitions": [definition]}), encoding="utf-8")
    return str(path)


RAMP = {"type": "CIMLinearContinuousColorRamp", "fromColor": rgb(0, 0, 0), "toColor": rgb(255, 0, 0)}


def apply_raster(raster, tmp_path, **colorizer):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    widget.set_layer(raster)
    path = lyrx(tmp_path, type="CIMRasterLayer", colorizer=colorizer)
    done = widget.apply_lyrx(path)
    item = widget.message_bar.currentItem()
    text = item.text() if item is not None else ""
    return widget, done, text


def test_raster_stretch_lyrx(raster, tmp_path):
    widget, done, text = apply_raster(
        raster, tmp_path, type="CIMRasterStretchColorizer", bandIndex=1, colorRamp=RAMP, stretchType="PercentMinimumMaximum",
        minPercent=1, maxPercent=3, useCustomStretchMinMax=True, customStretchMin=10, customStretchMax=20, useGammaStretch=True, gammaValue=2)
    assert done, text
    renderer = raster.renderer()
    band = renderer.inputBand() if hasattr(renderer, "inputBand") else renderer.band()
    assert band == 2 and (renderer.classificationMin(), renderer.classificationMax()) == (10, 20)
    panel = widget.current_panel()
    assert panel.renderer_id == "raster_stretch" and panel.gamma.value() == 2
    assert panel.clip_low.value() == 1 and panel.clip_high.value() == 3
    widget.deleteLater()


def test_raster_classify_lyrx_keeps_colors_in_panel(raster, tmp_path):
    colors = [(10, 200, 30), (250, 1, 2), (3, 4, 240)]
    breaks = [{"upperBound": u, "label": f"clase {u}", "color": rgb(*c)} for u, c in zip((20, 50, 99), colors)]
    widget, done, text = apply_raster(raster, tmp_path, type="CIMRasterClassifyColorizer", classBreaks=breaks, minimumBreak=0,
                                      classificationMethod="NaturalBreaks", field="Value")
    assert done, text
    panel = widget.current_panel()
    assert panel.renderer_id == "raster_classify" and panel.labels == ["clase 20", "clase 50", "clase 99"]
    assert panel.classification.breaks == [20, 50, 99]
    from qgis.PyQt.QtGui import QColor
    for name, expected in zip(panel._colors(), colors):
        got = QColor(name)
        assert max(abs(a - b) for a, b in zip((got.red(), got.green(), got.blue()), expected)) <= 1
    widget.deleteLater()


def test_raster_unique_colormap_discrete_rgb_lyrx(raster, tmp_path):
    from qgis.core import QgsHillshadeRenderer, QgsMultiBandColorRenderer

    groups = [{"classes": [{"values": ["1"], "label": "uno", "color": rgb(1, 2, 3), "visible": True},
                           {"values": ["2", "3"], "label": "varios", "color": rgb(9, 9, 9)},
                           {"values": ["4"], "label": "oculta", "color": rgb(0, 0, 0), "visible": False}]}]
    widget, done, text = apply_raster(raster, tmp_path, type="CIMRasterUniqueValueColorizer", groups=groups, fieldName="Value")
    assert done and "ocultas" in text
    renderer = raster.renderer()
    assert [(c.value, c.label, c.color.name()) for c in renderer.classes()] == [
        (1, "uno", "#010203"), (2, "varios", "#090909"), (3, "varios", "#090909")]
    _, done, text = apply_raster(raster, tmp_path, type="CIMRasterColorMapColorizer", colors=[rgb(1, 1, 1), rgb(2, 2, 2)], values=[5, 7])
    renderer = raster.renderer()
    assert done and [c.value for c in renderer.classes()] == [5, 7]
    widget, done, text = apply_raster(raster, tmp_path, type="CIMRasterDiscreteColorColorizer", numColors=6, colorRamp=RAMP)
    assert done and widget.current_panel().renderer_id == "raster_discrete" and widget.current_panel().colors.value() == 6
    _, done, text = apply_raster(raster, tmp_path, type="CIMRasterRGBColorizer", redBandIndex=2, greenBandIndex=1, blueBandIndex=0,
                                 stretchType="MinimumMaximum")
    renderer = raster.renderer()
    assert done and isinstance(renderer, QgsMultiBandColorRenderer)
    assert (renderer.redBand(), renderer.greenBand(), renderer.blueBand()) == (3, 2, 1)
    _, done, text = apply_raster(raster, tmp_path, type="CIMRasterShadedReliefColorizer", azimuth=300, altitude=40, ZFactor=2)
    renderer = raster.renderer()
    assert done and isinstance(renderer, QgsHillshadeRenderer) and renderer.azimuth() == 300 and renderer.zFactor() == 2


def test_raster_lyrx_errors_are_visible(raster, tmp_path):
    _, done, text = apply_raster(raster, tmp_path, type="CIMRasterVectorFieldColorizer", isUVComponents=True, directionBandIndex=1)
    assert not done and "U-V, bandas 1 y 2" in text
    _, done, text = apply_raster(raster, tmp_path, type="CIMRasterFlowColorizer")
    assert not done and "Flujo" in text


# -- .lyrx vectorial sin clases ----------------------------------------------------------

def simple(kind, *layers):
    return {"type": "CIMSymbolReference", "symbol": {"type": kind, "symbolLayers": list(layers)}}


FILL = {"type": "CIMSolidFill", "enable": True, "color": rgb(240, 240, 240)}


def apply_vector(layer, tmp_path, **renderer):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    widget.set_layer(layer)
    done = widget.apply_lyrx(lyrx(tmp_path, type="CIMFeatureLayer", renderer=renderer))
    item = widget.message_bar.currentItem()
    return widget, done, item.text() if item is not None else ""


def test_proportional_lyrx_matches_arcgis_formula(qgis_app, tmp_path):

    layer = make_layer("Point")
    widget, done, text = apply_vector(layer, tmp_path, type="CIMProportionalRenderer", field="pob", minDataValue=10, maxDataValue=1000,
                                      minSymbol=simple("CIMPointSymbol", DOT))
    assert done, text
    prop = layer.renderer().symbol().dataDefinedSize()
    # El mínimo (10) mide 6 pt; 40 mide el doble (raíz de 4) y 1000 mide 10 veces más.
    transformer = prop.transformer()
    assert [round(transformer.size(v), 3) for v in (10, 40, 1000)] == [6, 12, 60]
    assert widget.current_panel().renderer_id == "proportional_symbols" and widget.current_panel().max_size.value() == pytest.approx(60)


def test_dot_density_heatmap_and_charts_lyrx(qgis_app, tmp_path):
    from qgis.core import QgsHeatmapRenderer

    polygons = make_layer("Polygon")
    other = json.loads(json.dumps(DOT))
    other["markerGraphics"][0]["symbol"]["symbolLayers"][0]["color"] = rgb(0, 0, 255)
    symbol = simple("CIMPolygonSymbol", DOT, other, FILL)
    widget, done, text = apply_vector(polygons, tmp_path, type="CIMDotDensityRenderer", fieldNames=["pob", "area"], dotValue=50, dotSize=2,
                                      dotDensitySymbol=symbol)
    assert done, text
    assert [f["color"] for f in widget.current_panel().fields] == ["#ff0000", "#0000ff"] and widget.current_panel().dot_value.value() == 50

    points = make_layer("Point")
    widget, done, text = apply_vector(points, tmp_path, type="CIMHeatMapRenderer", colorScheme=RAMP, field="pob", searchRadius=20)
    assert done, text
    renderer = points.renderer()
    assert isinstance(renderer, QgsHeatmapRenderer) and renderer.radius() == pytest.approx(20 * 0.352778)
    assert renderer.weightExpression() == '"pob"'

    parts = [{"type": "CIMChartPart", "polygonSymbol": {"type": "CIMPolygonSymbol", "symbolLayers": [dict(FILL, color=rgb(*c))]}}
             for c in ((10, 20, 30), (40, 50, 60))]
    marker = {"type": "CIMPieChartMarker", "enable": True, "size": 30, "parts": parts}
    widget, done, text = apply_vector(polygons, tmp_path, type="CIMChartRenderer", fieldNames=["pob", "area"],
                                      chartSymbol=simple("CIMPointSymbol", marker), baseSymbol=simple("CIMPolygonSymbol", FILL))
    assert done, text
    assert polygons.diagramRenderer() is not None and widget.current_panel().renderer_id == "charts"
    assert [f["color"] for f in widget.current_panel().fields] == ["#0a141e", "#28323c"]


def test_dictionary_and_wrong_geometry_messages(qgis_app, tmp_path):
    layer = make_layer("Point")
    _, done, text = apply_vector(layer, tmp_path, type="CIMDictionaryRenderer", dictionaryName="mil2525d",
                                 fieldMap=[{"key": "sidc", "value": "codigo"}])
    assert not done and "mil2525d" in text and "sidc = codigo" in text
    _, done, text = apply_vector(layer, tmp_path, type="CIMDotDensityRenderer", fieldNames=["pob"], dotValue=1)
    assert not done and "geometría" in text


# -- imágenes y abreviaturas -------------------------------------------------------------

def test_picture_fill_substitutes_colors_and_keeps_aspect(qgis_app, tmp_path, monkeypatch):
    from qgis.PyQt.QtGui import QColor, QImage
    from owen.simbologia.core import cim

    monkeypatch.setattr(cim, "image_cache_dir", lambda: str(tmp_path))
    path = str(tmp_path / "original.png")
    image = QImage(8, 4, QImage.Format.Format_ARGB32)
    image.fill(QColor(255, 0, 0))
    image.setPixelColor(0, 0, QColor(0, 255, 0))
    assert image.save(path, "PNG")
    notes = []
    symbol = cim.convert_symbol({"type": "CIMPolygonSymbol", "symbolLayers": [
        {"type": "CIMPictureFill", "enable": True, "url": path, "height": 10, "rotation": 30, "offsetX": 2, "offsetY": 3,
         "tintColor": rgb(255, 255, 255), "colorSubstitutions": [{"oldColor": rgb(255, 0, 0), "newColor": rgb(0, 0, 255)}]}]}, notes)
    fill = symbol.symbolLayer(0)
    assert not notes and fill.width() == 20 and fill.angle() == -30 and (fill.offset().x(), fill.offset().y()) == (2, -3)
    result = QImage(fill.imageFilePath())
    assert result.pixelColor(5, 2).name() == "#0000ff" and result.pixelColor(0, 0).name() == "#00ff00"


def test_abbreviations_from_mapx(qgis_app, tmp_path):
    from owen.simbologia.ui.panel_labels import LabelsPanel

    path = tmp_path / "mapa.mapx"
    entries = [{"type": "CIMMaplexDictionaryEntry", "text": "Avenida", "abbreviation": "Av."}, {"text": "Calle", "abbreviation": "C."}]
    document = {"mapDefinition": {"generalPlacementProperties": {"dictionaries": [{"name": "Calles", "maplexDictionary": entries}]}}}
    path.write_text(json.dumps(document), encoding="utf-8")
    panel = LabelsPanel()
    assert panel.load_abbreviations(str(path))
    from owen.simbologia.core import labels
    assert labels.parse_abbreviations(panel.abbreviations.toPlainText()) == [["Avenida", "Av."], ["Calle", "C."]]
    path.write_text("{}", encoding="utf-8")
    assert not panel.load_abbreviations(str(path)) and "no tiene diccionarios" in panel.note.text()
