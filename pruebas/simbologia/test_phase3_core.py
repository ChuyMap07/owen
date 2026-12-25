"""Fase 3: filtros de visualización, niveles de símbolo, agrupamiento, bins, mapa de calor y gráficos."""

import math

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def render(layer, scale_extent=None, size=(400, 200)):
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import (
        QgsExpressionContext,
        QgsExpressionContextUtils,
        QgsMapRendererSequentialJob,
        QgsMapSettings,
        QgsRectangle,
    )

    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setDestinationCrs(layer.crs())
    settings.setExtent(scale_extent or QgsRectangle(0, 0, 4, 2))
    settings.setOutputSize(QSize(*size))
    settings.setBackgroundColor(QColor("white"))
    # Igual que el lienzo de QGIS: el contexto incluye @map_scale.
    context = QgsExpressionContext()
    context.appendScope(QgsExpressionContextUtils.globalScope())
    context.appendScope(QgsExpressionContextUtils.mapSettingsScope(settings))
    settings.setExpressionContext(context)
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    return job.renderedImage(), settings.scale()


def color_at(image, index, size=(400, 200)):
    from qgis.PyQt.QtGui import QColor

    col, row = index % 4, index // 4
    return QColor(image.pixel(int((col + 0.45) * size[0] / 4), int(size[1] - (row + 0.45) * size[1] / 2))).name()


def red_fill():
    from qgis.core import QgsFillSymbol, QgsSingleSymbolRenderer

    return QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({"color": "#ff0000", "outline_style": "no"}))


# ---------------------------------------------------------------------------
# Filtros de visualización
# ---------------------------------------------------------------------------

def test_filter_expression_combines_query_and_scale():
    from owen.simbologia.core import drawing

    expr = drawing.filter_expression([
        {"name": "Grandes", "expression": '"pob" > 100', "min_scale": 0, "max_scale": 0},
        {"name": "Cerca", "expression": "", "min_scale": 50000, "max_scale": 0},
        {"name": "Apagado", "expression": "FALSE", "enabled": False},
    ])
    assert '("pob" > 100)' in expr and "@map_scale <= 50000.0" in expr and "FALSE" not in expr.replace("coalesce(", "").split("END")[0].split("ELSE")[0]
    assert drawing.filter_expression([]) is None


def test_display_filter_hides_features_by_query(qgis_app):
    from owen.simbologia.core import drawing

    layer = make_layer("Polygon")
    renderer = red_fill()
    drawing.apply_drawing(renderer, {"filters": [{"name": "Grandes", "expression": '"pob" >= 100'}]})
    layer.setRenderer(renderer)
    image, _ = render(layer)
    assert color_at(image, 0) == "#ffffff"  # pob 10: oculto
    assert color_at(image, 7) == "#ff0000"  # pob 400: visible


def test_display_filter_by_scale(qgis_app):
    from owen.simbologia.core import drawing

    layer = make_layer("Polygon")
    _, scale = render(layer)
    renderer = red_fill()
    # Solo visible si la escala es más cercana que la mitad de la actual → oculto.
    drawing.apply_drawing(renderer, {"filters": [{"name": "Cerca", "min_scale": scale / 2}]})
    layer.setRenderer(renderer)
    image, _ = render(layer)
    assert color_at(image, 7) == "#ffffff"
    renderer = red_fill()
    drawing.apply_drawing(renderer, {"filters": [{"name": "Lejos", "min_scale": scale * 2}]})
    layer.setRenderer(renderer)
    image, _ = render(layer)
    assert color_at(image, 7) == "#ff0000"


def test_display_filter_keeps_legend_icon(qgis_app):
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsSymbolLayerUtils
    from owen.simbologia.core import drawing

    renderer = red_fill()
    drawing.apply_drawing(renderer, {"filters": [{"name": "x", "expression": "FALSE"}]})
    icon = QgsSymbolLayerUtils.symbolPreviewPixmap(renderer.symbol(), QSize(16, 16)).toImage()
    assert QColor(icon.pixel(8, 8)).name() == "#ff0000"


def test_invalid_filter_is_reported():
    from owen.simbologia.core import drawing

    with pytest.raises(ValueError):
        drawing.validate({"filters": [{"name": "Malo", "expression": '"pob" >'}]})
    with pytest.raises(ValueError):
        drawing.validate({"filters": [{"name": "Escalas", "min_scale": 1000, "max_scale": 5000}]})


def test_symbol_levels_and_strip(qgis_app):
    from qgis.core import QgsLineSymbol, QgsSimpleLineSymbolLayer, QgsSingleSymbolRenderer
    from owen.simbologia import compat
    from owen.simbologia.core import drawing

    symbol = QgsLineSymbol()
    symbol.appendSymbolLayer(QgsSimpleLineSymbolLayer())
    renderer = QgsSingleSymbolRenderer(symbol)
    drawing.apply_drawing(renderer, {"symbol_levels": True, "filters": [{"name": "a", "expression": "TRUE"}]})
    assert renderer.usingSymbolLevels()
    passes = [renderer.symbol().symbolLayer(i).renderingPass() for i in range(2)]
    assert passes == [0, 1]
    drawing.strip_drawing(renderer)
    assert not renderer.usingSymbolLevels()
    prop = renderer.symbol().symbolLayer(0).dataDefinedProperties().property(compat.symbol_layer_property("LayerEnabled"))
    assert not prop.isActive()


def test_filters_work_on_rule_based_dot_density(qgis_app):
    from qgis.core import QgsFillSymbol
    from owen.simbologia import compat
    from owen.simbologia.core import advanced, drawing

    renderer = advanced.build_dot_density([{"field": "pob", "color": "#000000"}], 5, 0.5, QgsFillSymbol())
    drawing.apply_drawing(renderer, {"filters": [{"name": "a", "expression": '"pob" > 1'}]})
    key = compat.symbol_layer_property("LayerEnabled")
    for rule in renderer.rootRule().children():
        assert rule.symbol().symbolLayer(0).dataDefinedProperties().property(key).isActive()


def test_filter_combines_with_transparency_variation(qgis_app):
    from owen.simbologia.core import drawing, variation

    layer = make_layer("Polygon")
    renderer = red_fill()
    variation.apply_to_renderer(
        renderer, "polygon",
        {"transparency": {"enabled": True, "source": "pob", "data_min": 10, "data_max": 400, "out_min": 0, "out_max": 50}},
    )
    drawing.apply_drawing(renderer, {"filters": [{"name": "Grandes", "expression": '"pob" >= 100'}]})
    layer.setRenderer(renderer)
    image, _ = render(layer)
    assert color_at(image, 0) == "#ffffff"  # filtrado
    from qgis.PyQt.QtGui import QColor

    half = QColor(color_at(image, 7))  # 400 → 50 % de transparencia
    assert half.red() == 255 and 110 < half.green() < 145


# ---------------------------------------------------------------------------
# Agrupamiento y bins
# ---------------------------------------------------------------------------

def test_cluster_wrap_and_unwrap(qgis_app):
    from qgis.core import QgsMarkerSymbol, QgsSingleSymbolRenderer
    from owen.simbologia.core import aggregation

    inner = QgsSingleSymbolRenderer(QgsMarkerSymbol())
    cluster = aggregation.wrap_cluster(inner, {"tolerance": 8})
    assert cluster.type() == "pointCluster"
    assert cluster.tolerance() == 8
    assert cluster.clusterSymbol().symbolLayerCount() == 2  # círculo + recuento
    unwrapped, was_cluster = aggregation.unwrap(cluster)
    assert was_cluster and unwrapped.type() == "singleSymbol"
    same, was_cluster = aggregation.unwrap(inner)
    assert not was_cluster and same is inner


def test_cluster_renders_grouped_points(qgis_app):
    from qgis.core import QgsMarkerSymbol, QgsRectangle, QgsSingleSymbolRenderer
    from owen.simbologia.core import aggregation

    layer = make_layer("Point")
    layer.setRenderer(aggregation.wrap_cluster(QgsSingleSymbolRenderer(QgsMarkerSymbol()), {"tolerance": 50}))
    image, _ = render(layer, QgsRectangle(-1, -1, 5, 3))
    blue = sum(
        1 for x in range(0, 400, 2) for y in range(0, 200, 2)
        if image.pixelColor(x, y).name() == "#3a6ea5"
    )
    assert blue > 0


def test_hex_cell_roundtrip_and_spacing():
    from owen.simbologia.core import aggregation

    size = 10.0
    for x, y in [(0, 0), (3.3, -7.1), (123.4, 56.7), (-50, 20)]:
        q, r = aggregation.hex_cell(x, y, size)
        polygon = aggregation.hex_polygon(q, r, size)
        from qgis.core import QgsGeometry, QgsPointXY

        assert polygon.contains(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
    # Distancia entre centros vecinos = tamaño de celda.
    a = aggregation.hex_polygon(0, 0, size).centroid().asPoint()
    b = aggregation.hex_polygon(1, 0, size).centroid().asPoint()
    assert math.hypot(a.x() - b.x(), a.y() - b.y()) == pytest.approx(size)


@pytest.mark.parametrize("shape", ["hexagon", "square"])
def test_create_bins_counts_all_points(qgis_app, shape):
    from owen.simbologia.core import aggregation

    layer = make_layer("Point")
    bins = aggregation.create_bins(layer, shape, 1.5, "pob")
    counts = [f["conteo"] for f in bins.getFeatures()]
    assert sum(counts) == layer.featureCount()
    sums = sum(f["suma_pob"] for f in bins.getFeatures())
    assert sums == pytest.approx(sum(f["pob"] for f in layer.getFeatures()))
    assert bins.renderer().type() == "graduatedSymbol"
    # Cada punto está dentro de la celda que lo cuenta.
    for point in layer.getFeatures():
        assert any(cell.geometry().intersects(point.geometry()) for cell in bins.getFeatures())


def test_bins_only_for_points(qgis_app):
    from owen.simbologia.core import aggregation

    with pytest.raises(ValueError):
        aggregation.create_bins(make_layer("Polygon"))


# ---------------------------------------------------------------------------
# Mapa de calor y gráficos
# ---------------------------------------------------------------------------

def test_heatmap(qgis_app):
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsGradientColorRamp
    from owen.simbologia.core import advanced

    renderer = advanced.build_heatmap(QgsGradientColorRamp(QColor("#ffffff"), QColor("#ff0000")), 12, '"pob"', 0, 2)
    assert renderer.type() == "heatmapRenderer"
    assert renderer.radius() == 12 and renderer.weightExpression() == '"pob"'


@pytest.mark.parametrize("chart", ["pie", "bar", "stacked"])
def test_charts_render(qgis_app, chart):
    from qgis.core import QgsRectangle
    from owen.simbologia.core import advanced

    layer = make_layer("Polygon")
    layer.setRenderer(red_fill())
    fields = [{"field": "pob", "color": "#0000ff"}, {"field": "area", "color": "#00ff00"}]
    renderer = advanced.build_diagram_renderer(chart, fields, size=10, scaled=(chart == "pie"), max_total=420, max_value=400)
    advanced.apply_charts(layer, renderer)
    assert layer.diagramRenderer() is not None
    image, _ = render(layer, QgsRectangle(0, 0, 4, 2), (800, 400))
    blue = sum(1 for x in range(0, 800, 3) for y in range(0, 400, 3) if image.pixelColor(x, y).name() == "#0000ff")
    assert blue > 0
    advanced.remove_charts(layer)
    assert layer.diagramRenderer() is None


def test_bar_length_is_proportional_to_value(qgis_app):
    from owen.simbologia.core import advanced

    renderer = advanced.build_diagram_renderer("bar", [{"field": "pob", "color": "#0000ff"}], size=10, max_value=400)
    assert renderer.rendererName() == "LinearlyInterpolated"
    assert renderer.upperValue() == 400 and renderer.upperSize().height() == 10
    assert renderer.lowerValue() == 0 and renderer.lowerSize().height() == 0
