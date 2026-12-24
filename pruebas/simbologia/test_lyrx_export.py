"""Exportar a .lyrx y volver a importar: se comparan valores, cortes, colores, tamaños y etiquetas."""

import base64
import json
import os

import pytest

pytest.importorskip("qgis.core")

from conftest import make_layer, symbol_of  # noqa: E402

PT = 72 / 25.4
STROKE = 0.4  # contorno del marcador de prueba (mm)


def fill(color="#ff0000", outline="#00ff00", width=0.5):
    from qgis.core import QgsFillSymbol

    return QgsFillSymbol.createSimple({"color": color, "outline_color": outline, "outline_width": str(width)})


def marker(color="#ff0000", size=4, name="circle"):
    from qgis.core import QgsMarkerSymbol

    return QgsMarkerSymbol.createSimple({"name": name, "color": color, "size": str(size), "outline_color": "#102030", "outline_width": "0.4"})


def roundtrip(layer, tmp_path):
    """``(json exportado, notas, renderizador reimportado, configuración)``."""
    from owen.simbologia.core import arcgis_import, lyrx_export

    path = str(tmp_path / "capa.lyrx")
    notes = lyrx_export.export_lyrx(layer, path)
    with open(path, encoding="utf-8") as handle:
        document = json.load(handle)
    renderer, config, _ = arcgis_import.renderer_from_lyrx(path, layer)
    return document["layerDefinitions"][0], notes, renderer, config


def set_style(layer, native, /, **config):
    from owen.simbologia.core.state import save_config

    layer.setRenderer(native)
    if config:
        save_config(layer, config)


def own_notes(notes):
    """Sin el aviso de los datos, que siempre sale con capas en memoria."""
    return [note for note in notes if not note.startswith("los datos de la capa")]


def test_polygon_symbol_keeps_colors_widths_and_opacity(qgis_app, tmp_path):
    from qgis.core import QgsSingleSymbolRenderer

    layer = make_layer("Polygon")
    symbol = fill("#0a141e", "#c86432", 0.5)
    symbol.setOpacity(0.5)
    set_style(layer, QgsSingleSymbolRenderer(symbol))
    definition, notes, renderer, _ = roundtrip(layer, tmp_path)
    stroke, solid = definition["renderer"]["symbol"]["symbol"]["symbolLayers"]
    assert solid["color"]["values"] == [10, 20, 30, 50]
    assert stroke["width"] == pytest.approx(0.5 * PT, abs=1e-5)
    result = renderer.symbol()
    assert result.symbolLayer(0).fillColor().name() == "#0a141e"
    assert result.symbolLayer(0).fillColor().alphaF() == pytest.approx(0.5, abs=0.01)
    assert result.symbolLayer(1).color().name() == "#c86432"
    assert result.symbolLayer(1).width() == pytest.approx(0.5 * PT, abs=1e-5)
    assert own_notes(notes) == []


def test_line_dashes_offset_and_caps(qgis_app, tmp_path):
    from qgis.core import QgsLineSymbol, QgsSingleSymbolRenderer
    from qgis.PyQt.QtCore import Qt

    layer = make_layer("LineString")
    symbol = QgsLineSymbol.createSimple({"color": "#123456", "width": "1", "capstyle": "round", "joinstyle": "bevel", "offset": "2",
                                         "use_custom_dash": "1", "customdash": "3;1"})
    set_style(layer, QgsSingleSymbolRenderer(symbol))
    definition, _, renderer, _ = roundtrip(layer, tmp_path)
    effects = definition["renderer"]["symbol"]["symbol"]["symbolLayers"][0]["effects"]
    # Medido en ArcGIS Pro: el positivo va a la izquierda de la línea; en QGIS, a la derecha.
    assert next(e for e in effects if e["type"].endswith("Offset"))["offset"] == pytest.approx(-2 * PT, abs=1e-5)
    line = renderer.symbol().symbolLayer(0)
    assert line.color().name() == "#123456"
    assert line.width() == pytest.approx(PT, abs=1e-5)
    assert line.offset() == pytest.approx(2 * PT, abs=1e-5)
    assert line.customDashVector() == pytest.approx([3 * PT, PT], abs=1e-5)
    assert (line.penCapStyle(), line.penJoinStyle()) == (Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.BevelJoin)


@pytest.mark.parametrize("name", ["circle", "square", "star", "cross"])
def test_marker_becomes_vector_with_same_size_and_colors(qgis_app, tmp_path, name):
    from qgis.core import QgsSingleSymbolRenderer

    layer = make_layer("Point")
    symbol = marker("#c80a0a", 4, name)
    symbol.symbolLayer(0).setAngle(30)
    set_style(layer, QgsSingleSymbolRenderer(symbol))
    definition, notes, renderer, _ = roundtrip(layer, tmp_path)
    cim_marker = definition["renderer"]["symbol"]["symbol"]["symbolLayers"][0]
    assert cim_marker["type"] == "CIMVectorMarker"
    assert cim_marker["size"] == pytest.approx(4 * PT, abs=1e-5)
    result = renderer.symbol().symbolLayer(0)
    # El SVG crece lo que el contorno sale del marco, para que no se corte; el dibujo mide lo mismo.
    assert result.size() == pytest.approx((4 + STROKE) * PT, abs=1e-3)
    assert result.angle() == pytest.approx(30)
    svg = base64.b64decode(result.path()[len("base64:"):]).decode()
    assert 'stroke="#102030"' in svg
    assert ('fill="#c80a0a"' in svg) == (name != "cross")
    stroke = cim_marker["markerGraphics"][0]["symbol"]["symbolLayers"][0]
    assert stroke["width"] == pytest.approx(0.4 * PT, abs=1e-3)
    assert own_notes(notes) == []


def test_marker_drawing_is_the_same(qgis_app, tmp_path):
    """La flecha apunta al mismo lado y ocupa lo mismo antes y después (no queda volteada)."""
    from qgis.core import QgsSingleSymbolRenderer
    from qgis.PyQt.QtCore import QSize, Qt

    layer = make_layer("Point")
    symbol = marker("#000000", 20, "triangle")
    symbol.symbolLayer(0).setStrokeStyle(Qt.PenStyle.NoPen)
    set_style(layer, QgsSingleSymbolRenderer(symbol))
    _, _, renderer, _ = roundtrip(layer, tmp_path)

    def dark(item):
        image = item.asImage(QSize(80, 80))
        return {(x, y) for x in range(80) for y in range(80) if image.pixelColor(x, y).alpha() > 128}

    before, after = dark(symbol), dark(renderer.symbol())
    assert before and len(before ^ after) / len(before) < 0.06


def test_raster_marker_not_square(qgis_app, tmp_path):
    from qgis.core import QgsMarkerSymbol, QgsRasterMarkerSymbolLayer, QgsSingleSymbolRenderer
    from qgis.PyQt.QtGui import QColor, QImage

    image = QImage(40, 20, QImage.Format.Format_ARGB32)
    image.fill(QColor("#336699"))
    path = str(tmp_path / "foto.png")
    image.save(path)
    layer = make_layer("Point")
    set_style(layer, QgsSingleSymbolRenderer(symbol_of(QgsMarkerSymbol, [QgsRasterMarkerSymbolLayer(path, 10)])))
    definition, _, renderer, _ = roundtrip(layer, tmp_path)
    cim_marker = definition["renderer"]["symbol"]["symbol"]["symbolLayers"][0]
    assert cim_marker["type"] == "CIMPictureMarker"
    assert cim_marker["size"] == pytest.approx(5 * PT, abs=1e-5)  # el alto
    assert renderer.symbol().symbolLayer(0).size() == pytest.approx(10 * PT, abs=1e-5)


def test_patterns_and_placements(qgis_app):
    from qgis.core import (
        Qgis, QgsCentroidFillSymbolLayer, QgsFillSymbol, QgsLinePatternFillSymbolLayer, QgsLineSymbol, QgsMarkerLineSymbolLayer,
        QgsPointPatternFillSymbolLayer,
    )
    from owen.simbologia.core.cim import convert_symbol
    from owen.simbologia.core.cim_placement import _flags
    from owen.simbologia.core.cim_export import symbol_to_cim

    hatch = QgsLinePatternFillSymbolLayer()
    hatch.setLineAngle(30)
    hatch.setDistance(2)
    hatch.setOffset(1)
    hatch.setSubSymbol(QgsLineSymbol.createSimple({"color": "#0000ff", "width": "0.3"}))
    grid = QgsPointPatternFillSymbolLayer()
    grid.setSubSymbol(marker(size=1))
    grid.setDistanceX(5)
    grid.setDistanceY(6)
    grid.setDisplacementX(2.5)
    center = QgsCentroidFillSymbolLayer()
    center.setSubSymbol(marker(size=3))
    center.setPointOnSurface(True)
    notes = []
    result = convert_symbol(symbol_to_cim(symbol_of(QgsFillSymbol, [hatch, grid, center]), notes), notes)
    first, second, third = (result.symbolLayer(i) for i in range(3))
    assert (first.lineAngle(), first.distance(), first.offset()) == pytest.approx((30, 2 * PT, PT), abs=1e-4)
    assert first.subSymbol().color().name() == "#0000ff"
    assert (second.distanceX(), second.distanceY(), second.displacementX()) == pytest.approx((5 * PT, 6 * PT, 2.5 * PT), abs=1e-4)
    assert third.pointOnSurface() and third.subSymbol().size() == pytest.approx((3 + STROKE) * PT, abs=1e-3)

    places = Qgis.MarkerLinePlacement
    along = QgsMarkerLineSymbolLayer(True, 7)
    along.setSubSymbol(marker(size=2))
    ends = QgsMarkerLineSymbolLayer(False)
    ends.setSubSymbol(marker(size=2))
    ends.setPlacements(_flags(places.LastVertex))
    line = convert_symbol(symbol_to_cim(symbol_of(QgsLineSymbol, [along, ends]), notes), notes)
    first, second = line.symbolLayer(0), line.symbolLayer(1)
    assert first.placements() == places.Interval and first.interval() == pytest.approx(7 * PT, abs=1e-4)
    assert second.placements() == places.LastVertex and not second.rotateSymbols()
    assert notes == []


def test_unique_values(qgis_app, tmp_path):
    from owen.simbologia.core import class_details, class_table, renderers

    layer = make_layer("Polygon")
    classes = [
        {"values": ["A", "B"], "symbol": fill("#ff0000"), "label": "A o B", "heading": "Primero", "description": "nota", "min_scale": 50000.0,
         "max_scale": 1000.0},
        {"values": ["C"], "symbol": fill("#0000ff"), "label": "Solo C", "visible": False, "heading": "Segundo"},
        {"values": ["<Nulo>"], "symbol": fill("#888888"), "label": "Sin dato", "heading": "Segundo"},
    ]
    native = [class_details.native(item) for item in classes]
    original = renderers.build_unique_values("coalesce(\"tipo\", '<Nulo>')", class_table.with_headings(native), (fill("#00ff00"), "Otros"))
    patches = ["AreaCircle", "", ""]
    set_style(layer, original, renderer="unique_values", fields=["tipo"], expression=None, patches=patches)
    definition, notes, renderer, config = roundtrip(layer, tmp_path)

    def table(item):
        categories = item.categories()
        return [(c.value(), c.label(), c.renderState(), c.symbol().color().name(), class_details.read_scales(c.symbol())) for c in categories]

    assert renderer.classAttribute() == original.classAttribute()
    assert table(renderer) == table(original)
    assert config["patches"] == patches
    assert [g["heading"] for g in definition["renderer"]["groups"]] == ["Primero", "Segundo"]
    assert definition["renderer"]["groups"][1]["classes"][1]["values"][0]["fieldValues"] == ["<Null>"]
    assert own_notes(notes) == []


def test_unique_values_numbers_and_several_fields(qgis_app, tmp_path):
    from owen.simbologia.core import renderers
    from owen.simbologia.core.expressions import unique_values_expression

    layer = make_layer("Point")
    set_style(layer, renderers.build_unique_values("pob", [{"values": [10.0], "symbol": marker(), "label": "10"}, {"values": [2.5], "symbol": marker(), "label": "2.5"}]))
    definition, _, renderer, _ = roundtrip(layer, tmp_path)
    values = [c["values"][0]["fieldValues"] for c in definition["renderer"]["groups"][0]["classes"]]
    assert values == [["10"], ["2.5"]]
    assert [c.value() for c in renderer.categories()] == [10.0, 2.5]

    rows = [(1, "A, vieja", "norte", 1, 1), (2, "B", None, 1, 1)]
    layer = make_layer("Point", rows)
    fields = ["tipo", "zona"]
    classes = [{"values": [v], "symbol": marker(), "label": v} for v in ("A, vieja, norte", "B, <Nulo>")]
    set_style(layer, renderers.build_unique_values(unique_values_expression(fields), classes), renderer="unique_values", fields=fields)
    definition, _, renderer, _ = roundtrip(layer, tmp_path)
    values = [c["values"][0]["fieldValues"] for c in definition["renderer"]["groups"][0]["classes"]]
    assert values == [["A, vieja", "norte"], ["B", "<Null>"]]
    assert [c.value() for c in renderer.categories()] == ["A, vieja, norte", "B, <Nulo>"]


def test_graduated_colors(qgis_app, tmp_path):
    from qgis.core import QgsGradientColorRamp
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import renderers
    from owen.simbologia.core.expressions import guarded_expression, normalized_expression

    layer = make_layer("Polygon")
    ranges = [
        {"lower": 2.5, "upper": 6.25, "symbol": fill("#ffffcc"), "label": "Baja"},
        {"lower": 6.25, "upper": 20.0, "symbol": fill("#cc0000"), "label": "Alta"},
        renderers.special_range(renderers.EXCLUDED_VALUE, {"symbol": fill("#111111"), "label": "Fuera"}),
    ]
    expression = guarded_expression(normalized_expression("pob", False, "field", "area"), '"id" = 3', None, True)
    ramp = QgsGradientColorRamp(QColor("#ffffcc"), QColor("#cc0000"))
    original = renderers.build_graduated(expression, ranges, ramp)
    set_style(layer, original, renderer="graduated_colors", source="pob", source_is_expression=False, normalization=["field", "area"],
              method="quantile", exclusion='"id" = 3', critical=1, sample_size=500, color_target="Fill")
    definition, _, renderer, config = roundtrip(layer, tmp_path)

    def table(item):
        ranges = item.ranges()
        return [(r.lowerValue(), r.upperValue(), r.label(), r.symbol().color().name()) for r in ranges]

    data = definition["renderer"]
    assert table(renderer) == table(original)
    assert renderer.classAttribute() == original.classAttribute()
    assert (data["classificationMethod"], data["normalizationType"], data["normalizationField"]) == ("Quantile", "Field", "area")
    assert data["colorRamp"]["toColor"]["values"] == [204, 0, 0, 100]
    assert (config["critical"], config["exclusion"], config["sample_size"]) == (1, '"id" = 3', 500)


@pytest.mark.parametrize("geometry", ["Point", "LineString", "Polygon"])
def test_graduated_sizes(qgis_app, tmp_path, geometry):
    from qgis.core import QgsLineSymbol
    from owen.simbologia.core import renderers

    layer = make_layer(geometry)
    kind = {"Point": "point", "LineString": "line", "Polygon": "polygon"}[geometry]
    template = QgsLineSymbol.createSimple({"color": "#00aa00"}) if kind == "line" else marker("#00aa00")
    ranges = [{"lower": low, "upper": high, "label": str(high), "symbol": renderers.sized_symbol(template, kind, size, fill("#eeeeee"))}
              for low, high, size in ((10, 50, 1), (50, 400, 3))]
    set_style(layer, renderers.build_graduated("pob", ranges, None, True), renderer="graduated_symbols", source="pob")
    definition, notes, renderer, config = roundtrip(layer, tmp_path)
    assert config["renderer"] == "graduated_symbols" and definition["renderer"]["classBreakType"] == "GraduatedSymbol"
    result = renderer.ranges()
    symbols = [r.symbol() for r in result]
    if kind == "polygon":
        assert definition["renderer"]["breaks"][0]["symbol"]["symbol"]["type"] == "CIMPointSymbol"
        assert symbols[0].symbolLayer(0).color().name() == "#eeeeee"
        symbols = [renderers.size_marker_from(s) for s in symbols]
    sizes = [s.width() if kind == "line" else s.size() for s in symbols]
    extra = 0 if kind == "line" else STROKE
    assert sizes == pytest.approx([(1 + extra) * PT, (3 + extra) * PT], abs=1e-3)
    assert own_notes(notes) == []


def test_proportional_unclassed_and_heatmap(qgis_app, tmp_path):
    from qgis.core import QgsGradientColorRamp
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import advanced, ramps

    layer = make_layer("Point")
    template = marker("#0000aa", 2)
    base = {"renderer": "proportional_symbols", "source": "pob", "is_expression": False, "normalization": ["none", None], "data_min": 10.0,
            "data_max": 400.0, "min_size": 2.0, "scale": "area", "legend_count": 4, "unit": None}
    set_style(layer, advanced.build_proportional("point", template, '"pob"', 10, 400, 2, None, "area"), **base, max_size=None, unbounded=True)
    definition, notes, renderer, config = roundtrip(layer, tmp_path)
    assert definition["renderer"]["type"] == "CIMProportionalRenderer"
    assert (config["data_min"], config["data_max"], config["scale"], config["legend_count"]) == (10, 400, "area", 4)
    assert config["min_size"] == pytest.approx(2 * PT, abs=1e-4)
    assert own_notes(notes) == []

    set_style(layer, advanced.build_proportional("point", template, '"pob"', 10, 400, 2, 9, "linear"), **{**base, "scale": "linear"}, max_size=9.0,
              unbounded=False)
    definition, notes, _, config = roundtrip(layer, tmp_path)
    variable = definition["renderer"]["visualVariables"][0]
    assert definition["renderer"]["type"] == "CIMProportionalRenderer" and "sizeValues" not in variable
    assert (variable["minSize"], variable["maxSize"]) == pytest.approx((2 * PT, 9 * PT), abs=1e-4)
    assert (config["data_min"], config["data_max"], config["scale"], config["unbounded"]) == (10, 400, "linear", False)
    assert (config["min_size"], config["max_size"]) == pytest.approx((2 * PT, 9 * PT), abs=1e-4)
    assert "size" not in (config.get("variations") or {}) and own_notes(notes) == []

    # Por área: ArcGIS siempre interpola en línea recta, así que la curva va por tramos.
    set_style(layer, advanced.build_proportional("point", template, '"pob"', 10, 400, 2, 9, "area"), **base, max_size=9.0, unbounded=False)
    definition, _, _, config = roundtrip(layer, tmp_path)
    variable = definition["renderer"]["visualVariables"][0]
    middle = min(range(len(variable["dataValues"])), key=lambda i: abs(variable["dataValues"][i] - 107.5))
    share = ((variable["dataValues"][middle] - 10) / 390) ** 0.5
    assert variable["sizeValues"][middle] == pytest.approx((2 + 7 * share) * PT, abs=1e-3)
    assert (config["scale"], config["unbounded"]) == ("area", False)

    ramp = QgsGradientColorRamp(QColor("#ffffff"), QColor("#ff0000"))
    set_style(layer, advanced.build_unclassed(template, '"pob"', 10, 400, ramp, kind="point"), renderer="unclassed_colors", source="pob", is_expression=False,
              normalization=["none", None], data_min=10.0, data_max=400.0, ramp=ramps.ramp_to_config(ramp), target="Fill")
    _, _, renderer, config = roundtrip(layer, tmp_path)
    assert (config["renderer"], config["source"], config["data_min"], config["data_max"]) == ("unclassed_colors", "pob", 10, 400)
    assert ramps.ramp_from_config(config["ramp"]).color2().name() == "#ff0000"

    set_style(layer, advanced.build_heatmap(ramp, 5, '"pob"', reference_scale=50000), renderer="heatmap", reference_scale=50000, labels=["poco", "mucho"])
    definition, _, renderer, config = roundtrip(layer, tmp_path)
    assert renderer.radius() == pytest.approx(250, abs=5) and renderer.weightExpression() == '"pob"'  # ArcGIS guarda el radio en puntos enteros
    assert (config["reference_scale"], config["labels"]) == (50000, ["poco", "mucho"])


def test_variations_scale_sizes_order_and_effects(qgis_app, tmp_path):
    """Lo que aplica el panel entero: se exporta desde la configuración y el símbolo queda limpio."""
    from qgis.core import QgsGradientColorRamp, QgsSingleSymbolRenderer
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import arcgis_import, drawing, ramps, scale_sizes, variation

    layer = make_layer("Point")
    ramp = ramps.ramp_to_config(QgsGradientColorRamp(QColor("#000000"), QColor("#00ff00")))
    common = {"enabled": True, "is_expression": False, "normalization": ["none", None], "data_min": 10.0, "data_max": 400.0}
    variations = {
        "size": {**common, "source": "pob", "out_min": 1.0, "out_max": 5.0, "scale": "area"},
        "color": {**common, "source": '"pob" * 2', "is_expression": True, "ramp": ramp, "target": "Fill"},
        "transparency": {**common, "source": "pob", "out_min": 20.0, "out_max": 80.0},
        "rotation": {"enabled": True, "source": "area", "is_expression": False, "style": "arithmetic"},
    }
    scales = {"enabled": True, "mode": "percent", "stops": [[1000, 200], [50000, 50]]}
    order = {"filters": [], "symbol_levels": False, "order": [{"expression": '"pob"', "ascending": False}]}
    effects = [{"type": "CIMBlurEffect", "enabled": True, "blurRadius": 3}]
    renderer = QgsSingleSymbolRenderer(marker(size=4))
    variation.apply_to_renderer(renderer, "point", variations)
    scale_sizes.apply_to_renderer(renderer, scales)
    drawing.apply_drawing(renderer, order)
    set_style(layer, renderer, renderer="single_symbol", variations=variations, scale_sizes=scales, drawing=order, layer_effects=effects)
    _, notes, _, config = roundtrip(layer, tmp_path)
    got = config["variations"]
    assert (got["size"]["out_min"], got["size"]["out_max"], got["size"]["scale"]) == (pytest.approx(PT, abs=1e-5), pytest.approx(5 * PT, abs=1e-5), "area")
    assert (got["color"]["source"].replace(" ", ""), got["color"]["data_max"]) == ('"pob"*2', 400)
    assert (got["transparency"]["out_min"], got["transparency"]["out_max"]) == (20, 80)
    assert (got["rotation"]["source"], got["rotation"]["style"]) == ("area", "arithmetic")
    assert config["scale_sizes"]["stops"] == [[1000, pytest.approx(200, abs=1e-3)], [50000, pytest.approx(50, abs=1e-3)]]
    assert config["drawing"]["order"] == order["order"]
    assert arcgis_import.layer_effects_from_lyrx(str(tmp_path / "capa.lyrx")) == effects
    assert own_notes(notes) == []
    assert layer.renderer().symbol().symbolLayer(0).dataDefinedProperties().hasActiveProperties()  # la capa no se tocó


def test_line_effects(qgis_app, tmp_path):
    from qgis.core import QgsLineSymbol, QgsSingleSymbolRenderer
    from owen.simbologia.core import cim

    layer = make_layer("LineString")
    effects = [{"type": "CIMGeometricEffectWave", "amplitude": 3, "period": 8, "waveform": "Sinus", "seed": 1}]
    symbol = QgsLineSymbol.createSimple({"color": "#ff0000", "width": "1"})
    cim.apply_line_effects(symbol, effects)
    expected = symbol.symbolLayer(0).geometryExpression().split("*/", 1)[1].strip()
    set_style(layer, QgsSingleSymbolRenderer(symbol), renderer="single_symbol", line_effects=effects)
    definition, _, renderer, _ = roundtrip(layer, tmp_path)
    assert definition["renderer"]["symbol"]["symbol"]["symbolLayers"][0]["effects"] == effects
    generator = renderer.symbol().symbolLayer(0)
    assert generator.geometryExpression().split("*/", 2)[2].strip() == expected  # tras la marca y la lista de efectos
    assert generator.subSymbol().symbolLayer(0).width() == pytest.approx(PT, abs=1e-5)


def test_effects_of_one_symbol_layer(qgis_app, tmp_path):
    from qgis.core import QgsLineSymbol, QgsSimpleLineSymbolLayer, QgsSingleSymbolRenderer
    from qgis.PyQt.QtGui import QColor
    from owen.simbologia.core import cim

    layer = make_layer("LineString")
    cut = {"type": "CIMGeometricEffectCut", "beginCut": 2, "endCut": 3}
    effects = [dict(cut, symbolLayer=1)]
    symbol = symbol_of(QgsLineSymbol, [QgsSimpleLineSymbolLayer(QColor("#ff0000"), 2), QgsSimpleLineSymbolLayer(QColor("#0000ff"), 1)])
    cim.apply_line_effects(symbol, effects)
    set_style(layer, QgsSingleSymbolRenderer(symbol), renderer="single_symbol", line_effects=effects)
    definition, _, _, _ = roundtrip(layer, tmp_path)
    top, bottom = definition["renderer"]["symbol"]["symbol"]["symbolLayers"]
    assert (top["effects"], top["color"]["values"][:3], top["width"]) == ([cut], [0, 0, 255], pytest.approx(PT, abs=1e-5))
    assert "effects" not in bottom and bottom["color"]["values"][:3] == [255, 0, 0]


def test_what_is_lost_is_reported(qgis_app, tmp_path):
    from qgis.core import QgsGeometryGeneratorSymbolLayer, QgsFillSymbol, QgsProperty, QgsRuleBasedRenderer, QgsSimpleFillSymbolLayer, QgsSingleSymbolRenderer
    from owen.simbologia.compat import symbol_layer_property
    from owen.simbologia.core import lyrx_export

    layer = make_layer("Polygon")
    simple = QgsSimpleFillSymbolLayer()
    simple.setDataDefinedProperty(symbol_layer_property("FillColor"), QgsProperty.fromExpression("'red'"))
    generator = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": "buffer($geometry, 1)", "SymbolType": "Fill"})
    set_style(layer, QgsSingleSymbolRenderer(symbol_of(QgsFillSymbol, [simple, generator])))
    notes = " ".join(lyrx_export.export_lyrx(layer, str(tmp_path / "a.lyrx")))
    for text in ("propiedades definidas por datos", "geometría por expresión", "los datos de la capa"):
        assert text in notes

    path = tmp_path / "b.lyrx"
    set_style(layer, QgsSingleSymbolRenderer(symbol_of(QgsFillSymbol, [generator.clone()])))
    with pytest.raises(ValueError, match="ninguna capa que se pueda exportar"):
        lyrx_export.export_lyrx(layer, str(path))
    set_style(layer, QgsRuleBasedRenderer(fill()))
    with pytest.raises(ValueError, match="todavía no se puede exportar"):
        lyrx_export.export_lyrx(layer, str(path))
    assert not os.path.exists(path)


def test_shapefile_connection(qgis_app, tmp_path):
    from qgis.core import QgsProject, QgsVectorFileWriter, QgsVectorLayer
    from owen.simbologia.core import lyrx_export

    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = "ESRI Shapefile"
    path = str(tmp_path / "zonas.shp")
    QgsVectorFileWriter.writeAsVectorFormatV3(make_layer("Polygon"), path, QgsProject.instance().transformContext(), options)
    document, notes = lyrx_export.document_from_layer(QgsVectorLayer(path, "Zonas México", "ogr"))
    connection = document["layerDefinitions"][0]["featureTable"]["dataConnection"]
    assert (connection["workspaceFactory"], connection["dataset"]) == ("Shapefile", "zonas")
    assert connection["workspaceConnectionString"] == "DATABASE=" + str(tmp_path)
    assert document["layers"] == ["CIMPATH=map/zonas_m_xico.json"] and notes == []


def test_dock_exports_and_warns(qgis_app, tmp_path):
    from owen.simbologia.ui.dock import SymbologyDock

    layer = make_layer("Polygon")
    dock = SymbologyDock(None)
    dock.set_layer(layer)
    dock.apply()
    path = str(tmp_path / "panel.lyrx")
    assert dock.export_lyrx(path) and os.path.getsize(path)
    dock._update_more_menu()
    assert dock.export_lyrx_action.isEnabled()
    assert "los datos de la capa" in dock.message_bar.currentItem().text()
    assert not dock.export_lyrx(str(tmp_path / "no_existe" / "x.lyrx"))
    dock.deleteLater()
