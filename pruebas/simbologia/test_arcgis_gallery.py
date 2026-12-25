"""Galería de ArcGIS Pro en QGIS. El estilo de prueba se escribe aquí a mano: el repositorio no contiene estilos de Esri."""

import base64
import json
import re
import sqlite3
import zlib

import pytest

from conftest import HAS_QGIS
from test_phase5_arcgis import CIRCLE_MARKER, DASHED_LINE, SOLID_POLYGON, rgb, style  # noqa: F401

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

PNG = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")
FRAME = {"xmin": -5, "ymin": -5, "xmax": 5, "ymax": 5}


def text_symbol(**extra):
    return {"type": "CIMTextSymbol", "fontFamilyName": "DejaVu Sans", "height": 12,
            "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "color": rgb(200, 0, 0)}]}, **extra}


ROWS = [
    ("Pozo_Grandes_3", CIRCLE_MARKER),
    ("Pozo_Chicos_3", CIRCLE_MARKER),
    ("Cubo", {"type": "CIMPointSymbol", "symbolLayers": [{"type": "CIMglTFMarker3D", "size": 9, "thumbnail": PNG}]}),
    ("Brecha_Vías_4", DASHED_LINE),
    ("Lago_Agua_5", SOLID_POLYGON),
    ("Roto_Agua_5", {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMFooLayer"}]}),
    ("Norte propio_Flechas_7", {"type": "CIMMarkerNorthArrow", "pointSymbol": {"type": "CIMSymbolReference", "symbol": CIRCLE_MARKER}}),
    ("Calor_Secuencial_2", {"type": "CIMLinearContinuousColorRamp", "colorSpace": {"url": "CIELAB"},
                            "fromColor": rgb(0, 0, 255), "toColor": rgb(255, 255, 0)}),
    ("Rojo_Básicos_1", rgb(255, 0, 0)),
    ("TINTA 1", {"type": "CIMSpotColor", "values": [100, 50], "colorSpace": {"bookID": "tintaPropia", "alternativeColor": rgb(10, 20, 30)}}),
    ("Título_Mapa_6", text_symbol(textCase="Allcaps", letterSpacing=10, callout={
        "type": "CIMBackgroundCallout", "margin": {"left": 4, "right": 4, "top": 2, "bottom": 2}, "backgroundSymbol": SOLID_POLYGON})),
    ("Calle_Línea_9", {"type": "CIMStandardLabelPlacementProperties", "featureType": "Line"}),
    ("Barra_Métrica_8", {"type": "CIMScaleLine"}),
]


@pytest.fixture
def stylx(tmp_path):
    path = tmp_path / "Styles.stylx"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE DATA (ID INTEGER PRIMARY KEY, CONTENT BLOB, SIZE INTEGER, KEY TEXT)")
    for key, data in ROWS:
        connection.execute("INSERT INTO DATA (KEY, CONTENT) VALUES (?, ?)", (key, zlib.compress(json.dumps(data).encode())))
    connection.commit()
    connection.close()
    return str(path)


@pytest.fixture
def built(qgis_app, stylx, tmp_path):
    from owen.simbologia.core import arcgis_gallery

    target = str(tmp_path / "galeria.db")
    *steps, report = arcgis_gallery.build(stylx, target)
    assert steps[-1] == (len(ROWS), len(ROWS))
    yield target, report
    arcgis_gallery.close_library()


def test_build_and_read_library(built):
    from owen.simbologia.core import arcgis_gallery

    target, report = built
    assert report["counts"] == {"point": 4, "line": 1, "polygon": 1, "ramp": 1, "text": 1, "label": 1}
    assert [name for name, _ in report["failed"]] == ["Roto"] and report["skipped"] == {"CIMScaleLine": 1}
    library = arcgis_gallery.library(target)
    assert library.entries("point") == [
        ("Pozo", "Pozo", "Grandes"), ("Pozo (Chicos)", "Pozo", "Chicos"), ("Cubo", "Cubo", ""), ("Norte propio", "Norte propio", "Flechas")]
    assert library.categories("point") == ["Grandes", "Chicos", "", "Flechas"]
    assert [e[0] for e in library.entries("point", text="pozo chic")] == ["Pozo (Chicos)"]
    assert library.symbol("Cubo").symbolLayer(0).layerType() == "RasterMarker"
    assert library.symbol("Lago").symbolLayerCount() == 2 and library.symbol("no existe") is None
    # Mezcla en CIE Lab, como ArcGIS: a la mitad no queda el gris de la mezcla RGB.
    assert abs(library.ramp("Calor").color(0.5).red() - 128) > 10


def test_library_is_a_normal_qgis_style(built):
    from qgis.core import QgsStyle

    loaded = QgsStyle()
    assert loaded.load(built[0])
    assert sorted(loaded.symbolNames()) == ["Brecha", "Cubo", "Lago", "Norte propio", "Pozo", "Pozo (Chicos)"]
    assert loaded.colorRampNames() == ["Calor"]
    entity = getattr(QgsStyle, "StyleEntity", QgsStyle).SymbolEntity
    assert set(loaded.tagsOfSymbol(entity, "Lago")) == {"ArcGIS Pro", "Agua"}


def test_colors_texts_and_placements(built, style):  # noqa: F811
    from owen.simbologia.core import arcgis_gallery

    saved = {}
    for _ in range(2):  # al repetir, reemplaza en vez de duplicar
        failed = arcgis_gallery.install_extras(built[1], style, lambda title, colors, in_menu: saved.update({title: (colors, in_menu)}))
        assert failed == []
    assert saved["ArcGIS Pro"][1] is True and saved["ArcGIS Pro"][0][0][1] == "Rojo"
    ink, in_menu = saved["ArcGIS Pro: Tinta Propia"]
    assert ink[0][0].getRgb()[:3] == (10, 20, 30) and in_menu is False
    assert style.textFormatNames() == ["Título"] and style.labelSettingsNames() == ["Calle"]
    text = style.textFormat("Título")
    assert text.size() == 12 and text.background().enabled() and text.background().size().width() == 4


def test_interrupted_build_keeps_the_previous_gallery(built, stylx):
    import os

    from owen.simbologia.core import arcgis_gallery

    target = built[0]
    before = os.path.getmtime(target)
    builder = arcgis_gallery.build(stylx, target)
    next(builder)
    builder.close()
    assert os.path.getmtime(target) == before and not os.path.exists(target + ".tmp")
    library = arcgis_gallery.library(target)
    assert not library.outdated(stylx)
    os.utime(stylx, (1, 1))
    assert library.outdated(stylx)


def test_panel_builds_shows_and_applies(qgis_app, stylx, tmp_path, style, monkeypatch):  # noqa: F811
    from owen.simbologia.core import arcgis_gallery
    from owen.simbologia.ui.panel_base import RendererPanel
    from owen.simbologia.ui.panel_gallery import ARCGIS_ALL, GalleryPanel

    monkeypatch.setattr(arcgis_gallery, "installed_style", lambda: stylx)
    monkeypatch.setattr(arcgis_gallery, "install_extras", lambda report: [])
    gallery = GalleryPanel(style, library_path=str(tmp_path / "g.db"))
    button = RendererPanel.make_symbol_button("x")
    RendererPanel.set_symbol_type(button, "point")
    gallery.set_target(button, "el símbolo")
    assert not gallery.gallery_button.isHidden() and gallery.list.count() == 0
    gallery._toggle_build()
    while gallery.builder is not None:
        gallery._build_some()
    assert gallery.gallery_button.isHidden() and "6 símbolos" in gallery.notice.text()
    assert gallery.group.currentData() == ARCGIS_ALL and gallery.list.count() == 4
    gallery.group.setCurrentIndex(gallery.group.findText("ArcGIS Pro: Chicos"))
    assert [gallery.list.item(i).text() for i in range(gallery.list.count())] == ["Pozo"]
    assert not gallery._make_icon("arcgis", "Pozo (Chicos)").isNull()
    gallery.list.setCurrentRow(0)
    gallery.apply_selected()
    assert button.symbol().symbolLayer(0).layerType() == "SvgMarker"
    gallery.toggle_favorite()  # se copia a los estilos del usuario
    assert style.symbolNames() == ["Pozo (Chicos)"]
    RendererPanel.set_symbol_type(button, "polygon")
    gallery.set_target(button, "el símbolo")
    assert "ArcGIS Pro: Agua" in [gallery.group.itemText(i) for i in range(gallery.group.count())]
    reopened = GalleryPanel(style, library_path=str(tmp_path / "g.db"))
    reopened.set_target(button, "el símbolo")
    assert reopened.group.currentData() == ARCGIS_ALL  # al abrir se ve la de ArcGIS Pro
    arcgis_gallery.close_library()


def test_ramp_menu(built, monkeypatch):
    from owen.simbologia.core import arcgis_gallery
    from owen.simbologia.ui import gallery_ramps
    from owen.simbologia.ui.panel_base import RendererPanel

    library = arcgis_gallery.library(built[0])
    monkeypatch.setattr(arcgis_gallery, "library", lambda: library)
    button = RendererPanel.make_ramp_button()
    menu = button.menu()
    menu.aboutToShow.emit()
    root = next(a for a in menu.actions() if a.text() == "Esquemas de ArcGIS Pro").menu()
    category = root.actions()[0].menu()
    gallery_ramps._fill(button, category, library, "Secuencial")
    category.actions()[0].trigger()
    assert button.colorRamp().color(0).name() == "#0000ff" and button.colorRampName() == "Calor"


def test_patterns_continue_between_polygons(qgis_app):
    from qgis.core import Qgis

    line = {"type": "CIMLineSymbol", "symbolLayers": [{"type": "CIMSolidStroke", "width": 1, "color": rgb(0, 0, 0)}]}
    hatch = convert("CIMPolygonSymbol", {"type": "CIMHatchFill", "rotation": 45, "separation": 4, "lineSymbol": line})
    dots = convert("CIMPolygonSymbol", marker(SQUARE, [BLACK], markerPlacement={
        "type": "CIMMarkerPlacementInsidePolygon", "gridType": "Fixed", "stepX": 6, "stepY": 6}))
    for symbol in (hatch, dots):
        assert symbol.symbolLayer(0).coordinateReference() == Qgis.SymbolCoordinateReference.Viewport
    assert hatch.symbolLayer(0).clipMode() == Qgis.LineClipMode.ClipToIntersection  # la separación exacta


@pytest.mark.parametrize("grid, randomness", [("Fixed", None), ("Random", 60)])
def test_marker_grid_goes_back_to_arcgis(qgis_app, grid, randomness):
    from owen.simbologia.core.cim_export import symbol_to_cim

    symbol = convert("CIMPolygonSymbol", marker(SQUARE, [BLACK], markerPlacement={
        "type": "CIMMarkerPlacementInsidePolygon", "gridType": grid, "randomness": 60, "stepX": 6, "stepY": 7, "seed": 4}))
    placement = symbol_to_cim(symbol, [])["symbolLayers"][0]["markerPlacement"]
    assert (placement["gridType"], placement.get("randomness")) == (grid, randomness)
    assert (placement["stepX"], placement["stepY"]) == (6, 7)


# -- Conversión: reglas medidas dibujando en ArcGIS Pro 3.4 los símbolos de su galería --------------------

def marker(geometry, layers, size=10, **extra):
    return {"type": "CIMVectorMarker", "size": size, "frame": FRAME, "scaleSymbolsProportionally": True,
            "markerGraphics": [{"geometry": geometry, "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": layers}}], **extra}


def convert(kind, *layers, **extra):
    from owen.simbologia.core import cim

    return cim.convert_symbol({"type": kind, "symbolLayers": list(layers), **extra}, [])


def svg_of(symbol):
    return base64.b64decode(symbol.symbolLayer(0).path()[len("base64:"):]).decode()


BLACK = {"type": "CIMSolidFill", "color": rgb(0, 0, 0)}
SQUARE = {"rings": [[[-5, 5], [5, 5], [5, -5], [-5, -5], [-5, 5]]]}


def ink(symbol, size=80):
    """Posiciones oscuras al dibujar el símbolo de punto a 72 ppp (1 píxel = 1 punto), centrado en (40, 40)."""
    from qgis.PyQt.QtCore import QPointF
    from qgis.PyQt.QtGui import QColor, QImage, QPainter
    from qgis.core import QgsRenderContext

    image = QImage(size, size, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    image.setDotsPerMeterX(2835)
    image.setDotsPerMeterY(2835)
    painter = QPainter(image)
    context = QgsRenderContext.fromQPainter(painter)
    context.setScaleFactor(72 / 25.4)
    symbol.startRender(context)
    symbol.renderPoint(QPointF(size / 2, size / 2), None, context)
    symbol.stopRender(context)
    painter.end()
    return {(x, y) for x in range(size) for y in range(size) if image.pixelColor(x, y).red() < 128}


def test_arcs_of_circles_and_ellipses(qgis_app):
    half = {"curveRings": [[[0, -5], {"c": [[0, 5], [5, 0]]}, {"a": [[0, -5], [0, 0], 1, 0, 0, 5, 1]}]]}  # dos medios círculos
    drawn = ink(convert("CIMPointSymbol", marker(half, [BLACK], size=40)))
    assert abs(len(drawn) - 3.1416 * 20 ** 2) < 60
    ellipse = {"curveRings": [[[0, -2.5], {"a": [[5, 0], [0, 0], 1, 0, 0, 5, 0.5]}, {"a": [[0, 2.5], [0, 0], 1, 0, 0, 5, 0.5]},
                               {"a": [[-5, 0], [0, 0], 1, 0, 0, 5, 0.5]}, {"a": [[0, -2.5], [0, 0], 1, 0, 0, 5, 0.5]}]]}
    drawn = ink(convert("CIMPointSymbol", marker(ellipse, [BLACK], size=40)))
    assert abs(len(drawn) - 3.1416 * 20 * 10) < 50


def test_marker_stroke_scales_and_is_not_clipped(qgis_app):
    stroke = {"type": "CIMSolidStroke", "width": 1, "color": rgb(0, 0, 0), "capStyle": "Butt"}
    symbol = convert("CIMPointSymbol", marker(SQUARE, [stroke], size=20))
    assert 'stroke-width="1.0000"' in svg_of(symbol) and 'stroke-linecap="butt"' in svg_of(symbol)
    assert symbol.size() == pytest.approx(22)  # 20 pt + medio trazo de 2 pt por cada lado
    clip = marker(SQUARE, [stroke], size=20, clippingPath={"type": "CIMClippingPath"})
    assert convert("CIMPointSymbol", clip).size() == pytest.approx(20)
    invisible = convert("CIMPointSymbol", marker(SQUARE, [dict(stroke, width=0), BLACK]))
    assert "stroke-width" not in svg_of(invisible)


def test_anchor_point_and_rotation(qgis_app):
    standing = ink(convert("CIMPointSymbol", marker(SQUARE, [BLACK], anchorPoint={"x": 0, "y": -0.5}, anchorPointUnits="Relative")))
    assert max(y for _, y in standing) <= 40 and min(y for _, y in standing) <= 31  # apoyado en el punto
    turned = ink(convert("CIMPointSymbol", marker(SQUARE, [BLACK], rotation=90, offsetX=20)))
    assert min(x for x, _ in turned) >= 54  # el desplazamiento no gira con el marcador


def test_text_inside_marker_becomes_outlines(qgis_app):
    graphic = {"geometry": {"x": 0, "y": 0}, "symbol": text_symbol(horizontalAlignment="Center", verticalAlignment="Center"), "textString": "H"}
    symbol = convert("CIMPointSymbol", {"type": "CIMVectorMarker", "size": 30, "frame": FRAME, "markerGraphics": [graphic]})
    assert 'fill="#c80000"' in svg_of(symbol) and re.search(r'd="M', svg_of(symbol))


def test_zero_width_stroke_draws_nothing(qgis_app):
    from qgis.PyQt.QtCore import Qt

    symbol = convert("CIMLineSymbol", {"type": "CIMSolidStroke", "width": 0, "color": rgb(0, 0, 0)})
    assert symbol.symbolLayer(0).penStyle() == Qt.PenStyle.NoPen


def along(**placement):
    return convert("CIMLineSymbol", marker(SQUARE, [BLACK], markerPlacement={"angleToLine": True, **placement}))


def test_markers_along_line(qgis_app):
    symbol = along(type="CIMMarkerPlacementAlongLineSameSize", placementTemplate=[4, 8], offsetAlongLine=5, endings="NoConstraint")
    layers = symbol.symbolLayers()
    assert [(layer.interval(), layer.offsetAlongLine()) for layer in layers] == [(12, 7), (12, 11)]  # el patrón empieza 5 pt antes
    both = along(type="CIMMarkerPlacementAtExtremities", extremityPlacement="Both", offsetAlongLine=3)
    start, end = (layer.subSymbol() for layer in both.symbolLayers())
    assert (start.angle(), end.angle()) == (180, 0)  # los dos miran hacia afuera
    assert end.symbolLayer(0).offset().x() == -3 and start.symbolLayer(0).offset().x() == -3
    middle = along(type="CIMMarkerPlacementOnLine", relativeTo="LineMiddle", startPointOffset=4)
    assert middle.symbolLayer(0).subSymbol().symbolLayer(0).offset().x() == 4


def test_symbol_effects_offset_hatch_and_dash_start(qgis_app):
    stroke = {"type": "CIMSolidStroke", "width": 1, "color": rgb(0, 0, 0)}
    shared = convert("CIMLineSymbol", dict(stroke, effects=[{"type": "CIMGeometricEffectOffset", "offset": 1}]),
                     effects=[{"type": "CIMGeometricEffectOffset", "offset": 2}])
    assert shared.symbolLayer(0).offset() == -3
    lines = convert("CIMLineSymbol", dict(stroke, effects=[{"type": "CIMGeometricEffectOffsetHatch", "length": 6, "spacing": 4}]))
    hatch = lines.symbolLayer(0)
    assert (hatch.layerType(), hatch.hashLength(), hatch.interval(), hatch.offset()) == ("HashLine", 6, 4, 3)
    assert hatch.hashLengthUnit() == hatch.intervalUnit()
    lines = convert("CIMLineSymbol", dict(stroke, effects=[
        {"type": "CIMGeometricEffectDashes", "dashTemplate": [6, 2], "lineDashEnding": "HalfPattern"}]))
    assert lines.symbolLayer(0).dashPatternOffset() == 3


def gradient(**extra):
    symbol = convert("CIMPolygonSymbol", {"type": "CIMGradientFill", "colorRamp": {
        "type": "CIMLinearContinuousColorRamp", "fromColor": rgb(255, 0, 0), "toColor": rgb(0, 0, 255)}, **extra})
    from qgis.PyQt.QtCore import QPointF
    from qgis.PyQt.QtGui import QImage, QPainter, QPolygonF
    from qgis.core import QgsRenderContext

    image = QImage(60, 60, QImage.Format.Format_RGB32)
    painter = QPainter(image)
    context = QgsRenderContext.fromQPainter(painter)
    symbol.startRender(context)
    symbol.renderPolygon(QPolygonF([QPointF(x, y) for x, y in ((0, 0), (60, 0), (60, 60), (0, 60), (0, 0))]), None, None, context)
    symbol.stopRender(context)
    painter.end()
    return lambda x, y: "red" if image.pixelColor(x, y).red() > image.pixelColor(x, y).blue() else "blue"


def test_tapered_line_has_flat_ends(qgis_app):
    from qgis.core import QgsExpression
    from owen.simbologia.core import line_effects

    shape = line_effects._taper({"fromWidth": 3, "toWidth": 8}, "geom_from_wkt('LineString(0 0, 300 0)')").replace("@map_units", "1")
    box = QgsExpression(shape).evaluate().boundingBox()
    assert (box.xMinimum(), box.xMaximum()) == (0, 300)


def test_gradient_size_is_reported(qgis_app):
    from owen.simbologia.core import cim

    notes = []
    cim.convert_symbol({"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMGradientFill", "gradientMethod": "Circular", "gradientSize": 50,
        "gradientSizeUnits": "Absolute", "colorRamp": {"type": "CIMLinearContinuousColorRamp", "fromColor": rgb(1, 1, 1), "toColor": rgb(9, 9, 9)}}]}, notes)
    assert any("tamaño del degradado (50 pt)" in note for note in notes)


def test_gradient_direction(qgis_app):
    assert gradient(gradientMethod="Linear", angle=0)(55, 30) == "red"
    assert gradient(gradientMethod="Linear", angle=90)(30, 5) == "red"
    assert gradient(gradientMethod="Linear", angle=180)(5, 30) == "red"
    circular = gradient(gradientMethod="Circular", angle=0)
    assert circular(30, 30) == "blue" and circular(2, 2) == "red"
    border = gradient(gradientMethod="Buffered", gradientSize=5, gradientSizeUnits="Absolute")
    assert border(1, 30) == "red" and border(30, 30) == "blue"
