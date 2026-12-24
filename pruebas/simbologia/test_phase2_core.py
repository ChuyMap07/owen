"""Fase 2: motor de proporcionales, sin clasificar, bivariados, densidad de puntos y variaciones."""

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def render(layer, extent=None, size=(400, 200)):
    from qgis.PyQt.QtCore import QSize
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsMapRendererSequentialJob, QgsMapSettings, QgsRectangle

    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setDestinationCrs(layer.crs())
    settings.setExtent(extent or QgsRectangle(0, 0, 4, 2))
    settings.setOutputSize(QSize(*size))
    settings.setBackgroundColor(QColor("white"))
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    return job.renderedImage()


def pixel(image, x, y):
    from qgis.PyQt.QtGui import QColor

    return QColor(image.pixel(x, y))


def cell_center(index, size=(400, 200)):
    """Centro en píxeles del polígono ``index`` de ``make_layer`` (cuadrícula 4 × 2)."""
    col, row = index % 4, index // 4
    return int((col + 0.45) * size[0] / 4), int(size[1] - (row + 0.45) * size[1] / 2)


def gradient():
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsGradientColorRamp

    return QgsGradientColorRamp(QColor("#ffffff"), QColor("#ff0000"))


def fill(color="#00ff00"):
    from qgis.core import QgsFillSymbol

    return QgsFillSymbol.createSimple({"color": color, "outline_style": "no"})


# ---------------------------------------------------------------------------
# Rampas
# ---------------------------------------------------------------------------

def test_ramp_expression_matches_ramp(qgis_app):
    from qgis.core import QgsExpression
    from owen.simbologia.core import ramps

    expression = ramps.ramp_expression("50", 0, 100, gradient())
    red, green, blue, alpha = map(int, QgsExpression(expression).evaluate().split(","))
    assert (red, alpha) == (255, 255) and abs(green - 128) <= 1 and abs(blue - 128) <= 1
    assert QgsExpression(ramps.ramp_expression("500", 0, 100, gradient())).evaluate() == "255,0,0,255"
    # Nulo → NULL: QGIS conserva entonces el color fijo del símbolo (leyenda correcta).
    assert QgsExpression(ramps.ramp_expression("NULL", 0, 100, gradient())).evaluate() is None


def test_ramp_with_stops_and_roundtrip(qgis_app):
    from qgis.PyQt.QtGui import QColor
    from qgis.core import QgsExpression, QgsGradientColorRamp, QgsGradientStop
    from owen.simbologia.core import ramps

    ramp = QgsGradientColorRamp(QColor("#000000"), QColor("#0000ff"), False, [QgsGradientStop(0.5, QColor("#ff0000"))])
    assert QgsExpression(ramps.ramp_expression("50", 0, 100, ramp)).evaluate() == "255,0,0,255"
    restored = ramps.ramp_from_config(ramps.ramp_to_config(ramp))
    assert restored.color(0.5).name() == "#ff0000"


def test_random_ramp_is_rejected(qgis_app):
    from qgis.core import QgsRandomColorRamp
    from owen.simbologia.core import ramps

    with pytest.raises(ValueError):
        ramps.ramp_expression("1", 0, 1, QgsRandomColorRamp())


# ---------------------------------------------------------------------------
# Colores sin clasificar
# ---------------------------------------------------------------------------

def test_unclassed_colors_are_continuous_and_legend_keeps_colors(qgis_app):
    from qgis.PyQt.QtCore import QSize
    from qgis.core import QgsSymbolLayerUtils
    from owen.simbologia.core import advanced

    layer = make_layer("Polygon")
    renderer = advanced.build_unclassed(fill(), '"pob"', 10, 400, gradient(), legend_stops=5)
    layer.setRenderer(renderer)
    image = render(layer)
    # pob: 10 → blanco, 400 (índice 7) → rojo, 200 (índice 6) → intermedio.
    assert pixel(image, *cell_center(0)).name() == "#ffffff"
    assert pixel(image, *cell_center(7)).name() == "#ff0000"
    middle = pixel(image, *cell_center(6))
    assert middle.red() >= 250 and 100 < middle.green() < 160

    # Los íconos de la leyenda muestran el color de cada parada, no gris.
    ranges = renderer.ranges()  # se guarda la lista: symbol() apunta dentro de cada rango
    first = ranges[0].symbol()
    last = ranges[-1].symbol()
    icon_first = QgsSymbolLayerUtils.symbolPreviewPixmap(first, QSize(16, 16)).toImage()
    icon_last = QgsSymbolLayerUtils.symbolPreviewPixmap(last, QSize(16, 16)).toImage()
    assert pixel(icon_first, 8, 8).name() == "#ffffff"
    assert pixel(icon_last, 8, 8).name() == "#ff0000"
    assert [r.label() for r in renderer.ranges()] == ["10.00", "107.50", "205.00", "302.50", "400.00"]


# ---------------------------------------------------------------------------
# Proporcionales
# ---------------------------------------------------------------------------

def test_proportional_points_sizes_and_legend(qgis_app):
    from qgis.core import QgsMarkerSymbol, QgsRenderContext
    from owen.simbologia.core import advanced

    layer = make_layer("Point")
    template = QgsMarkerSymbol.createSimple({"color": "#3366cc"})
    renderer = advanced.build_proportional("point", template, '"pob"', 10, 400, 2, 12)
    layer.setRenderer(renderer)
    assert renderer.dataDefinedSizeLegend() is not None
    prop = renderer.symbol().dataDefinedSize()
    assert prop.transformer().size(10) == pytest.approx(2)
    assert prop.transformer().size(400) == pytest.approx(12)
    # La leyenda genera varios tamaños.
    items = renderer.legendSymbolItems()
    assert len(items) >= 2
    QgsRenderContext()


def test_proportional_polygons_draw_marker_on_background(qgis_app):
    from owen.simbologia.core import advanced, renderers

    layer = make_layer("Polygon")
    renderer = advanced.build_proportional(
        "polygon", renderers.default_marker(), '"pob"', 10, 400, 1, 10, background=fill("#eeeeee")
    )
    layer.setRenderer(renderer)
    image = render(layer)
    # Polígono grande (400): el centro tiene el marcador azul; uno pequeño (10) casi no.
    assert pixel(image, *cell_center(7)).name() != "#eeeeee"


# ---------------------------------------------------------------------------
# Bivariados
# ---------------------------------------------------------------------------

def test_bivariate_classes_and_colors(qgis_app):
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils
    from owen.simbologia.core import advanced

    layer = make_layer("Polygon")
    renderer = advanced.build_bivariate(fill(), '"pob"', [30, 120, 400], '"area"', [4, 8, 20], "turquesa_magenta", "Pob", "Área")
    assert len(renderer.categories()) == 9
    expression = QgsExpression(renderer.classAttribute())
    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    keys = {}
    for feature in layer.getFeatures():
        context.setFeature(feature)
        keys[feature["id"]] = expression.evaluate(context)
    assert keys[1] == "1-1"  # pob 10, área 2
    assert keys[8] == "3-3"  # pob 400, área 20
    assert keys[5] == "2-2"  # pob 80, área 8
    labels = {c.value(): c.label() for c in renderer.categories()}
    assert labels["3-1"] == "Pob alto · Área bajo"
    corner = {c.value(): c.symbol().color().name() for c in renderer.categories()}
    assert corner["1-1"] == "#e8e8e8" and corner["3-3"] == "#3b4994"
    assert corner["3-1"] == "#5ac8c8" and corner["1-3"] == "#be64ac"


def test_bivariate_rejects_mismatched_classes(qgis_app):
    from owen.simbologia.core import advanced

    with pytest.raises(ValueError):
        advanced.build_bivariate(fill(), "x", [1, 2, 3], "y", [1, 2], "rojo_azul")


# ---------------------------------------------------------------------------
# Densidad de puntos
# ---------------------------------------------------------------------------

def test_dot_density_draws_more_dots_in_bigger_values(qgis_app):
    from owen.simbologia.core import advanced

    layer = make_layer("Polygon")
    renderer = advanced.build_dot_density([{"field": "pob", "color": "#000000"}], 5, 0.6, fill("#ffffff"))
    layer.setRenderer(renderer)
    labels = [rule.label() for rule in renderer.rootRule().children()]
    assert labels == ["Fondo", "pob (1 punto = 5)"]
    image = render(layer, size=(800, 400))

    def dark_pixels(index):
        cx, cy = cell_center(index, (800, 400))
        return sum(
            1
            for x in range(cx - 80, cx + 80)
            for y in range(cy - 80, cy + 80)
            if pixel(image, x, y).lightness() < 100
        )

    assert dark_pixels(7) > dark_pixels(0) * 5  # 400 vs 10


def test_suggested_dot_value_is_round(qgis_app):
    from owen.simbologia.core import advanced

    assert advanced.suggested_dot_value([100, 1000, 5000]) == 20


# ---------------------------------------------------------------------------
# Variar por atributo
# ---------------------------------------------------------------------------

def var(source, **extra):
    data = {"enabled": True, "source": source, "is_expression": False}
    data.update(extra)
    return data


def test_vary_transparency_uses_qgis_0_100_scale(qgis_app):
    from qgis.core import QgsSingleSymbolRenderer
    from owen.simbologia.core import variation

    layer = make_layer("Polygon")
    renderer = QgsSingleSymbolRenderer(fill("#ff0000"))
    variation.apply_to_renderer(
        renderer, "polygon", {"transparency": var("pob", data_min=10, data_max=400, out_min=0, out_max=100)}
    )
    layer.setRenderer(renderer)
    image = render(layer)
    assert pixel(image, *cell_center(0)).name() == "#ff0000"  # 10 → 0 % transparencia
    assert pixel(image, *cell_center(7)).name() == "#ffffff"  # 400 → 100 % transparencia
    mid = pixel(image, *cell_center(5))  # 120 → ~28 %
    assert 40 < mid.green() < 110


def test_vary_size_rotation_offset_points(qgis_app):
    from qgis.core import QgsMarkerSymbol, QgsSingleSymbolRenderer
    from owen.simbologia import compat
    from owen.simbologia.core import variation

    renderer = QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"color": "#000000"}))
    variations = {
        "size": var("pob", data_min=10, data_max=400, out_min=1, out_max=10),
        "rotation": var("area", style="arithmetic"),
        "offset": {"enabled": True, "x": '"area"', "y": "2"},
    }
    variation.apply_to_renderer(renderer, "point", variations)
    symbol = renderer.symbol()
    layer = symbol.symbolLayer(0)
    # Con desplazamiento por datos QGIS no reporta dataDefinedSize() del símbolo, pero la capa sí lo tiene.
    size = layer.dataDefinedProperties().property(compat.symbol_layer_property("Size"))
    assert size.transformer().size(400) == pytest.approx(10)
    angle = layer.dataDefinedProperties().property(compat.symbol_layer_property("Angle"))
    assert angle.expressionString() == '90 - ("area")'
    offset = layer.dataDefinedProperties().property(compat.symbol_layer_property("Offset"))
    assert offset.expressionString() == 'array(coalesce(("area"), 0), coalesce((2), 0))'
    assert renderer.dataDefinedSizeLegend() is not None


def test_vary_color_on_categorized_and_strip(qgis_app):
    from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory
    from owen.simbologia import compat
    from owen.simbologia.core import ramps, variation

    renderer = QgsCategorizedSymbolRenderer("tipo", [QgsRendererCategory("A", fill(), "A"), QgsRendererCategory("B", fill(), "B")])
    color = var("pob", data_min=10, data_max=400, ramp=ramps.ramp_to_config(gradient()))
    variation.apply_to_renderer(renderer, "polygon", {"color": color})
    key = compat.symbol_layer_property("FillColor")
    for category in renderer.categories():
        assert category.symbol().symbolLayer(0).dataDefinedProperties().property(key).isActive()
    variation.strip_renderer(renderer, ["color"])
    for category in renderer.categories():
        assert not category.symbol().symbolLayer(0).dataDefinedProperties().property(key).isActive()


def test_vary_line_offset_is_single_value(qgis_app):
    from qgis.core import QgsLineSymbol, QgsSingleSymbolRenderer
    from owen.simbologia import compat
    from owen.simbologia.core import variation

    renderer = QgsSingleSymbolRenderer(QgsLineSymbol())
    variation.apply_to_renderer(renderer, "line", {"offset": {"enabled": True, "x": "1.5", "y": "3"}})
    prop = renderer.symbol().symbolLayer(0).dataDefinedProperties().property(compat.symbol_layer_property("Offset"))
    assert prop.expressionString() == "coalesce((1.5), 0)"


def test_no_active_variations_leaves_renderer_untouched(qgis_app):
    from qgis.core import QgsSingleSymbolRenderer
    from owen.simbologia.core import variation

    renderer = QgsSingleSymbolRenderer(fill())
    assert variation.apply_to_renderer(renderer, "polygon", {"size": {"enabled": False}}) is renderer
