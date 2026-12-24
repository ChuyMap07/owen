"""Fase 5: importar estilos (.stylx) y capas (.lyrx) de ArcGIS Pro.

Los archivos de prueba se generan aquí con JSON CIM escrito a mano: el repositorio no
contiene estilos de Esri.
"""

import json
import sqlite3
import zlib

import pytest

from conftest import HAS_QGIS, make_layer

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def rgb(r, g, b, a=100):
    return {"type": "CIMRGBColor", "values": [r, g, b, a]}


SOLID_POLYGON = {
    "type": "CIMPolygonSymbol",
    "symbolLayers": [
        {"type": "CIMSolidStroke", "enable": True, "width": 1.5, "color": rgb(0, 0, 0)},
        {"type": "CIMSolidFill", "enable": True, "color": rgb(255, 0, 0, 50)},
    ],
}
HATCH_POLYGON = {
    "type": "CIMPolygonSymbol",
    "symbolLayers": [
        {
            "type": "CIMHatchFill",
            "enable": True,
            "rotation": 45,
            "separation": 6,
            "lineSymbol": {"type": "CIMLineSymbol", "symbolLayers": [{"type": "CIMSolidStroke", "width": 0.5, "color": rgb(0, 0, 255)}]},
        }
    ],
}
DASHED_LINE = {
    "type": "CIMLineSymbol",
    "symbolLayers": [
        {
            "type": "CIMSolidStroke",
            "enable": True,
            "width": 2,
            "capStyle": "Butt",
            "color": rgb(0, 128, 0),
            "effects": [{"type": "CIMGeometricEffectDashes", "dashTemplate": [4, 2]}],
        }
    ],
}
CIRCLE_MARKER = {
    "type": "CIMPointSymbol",
    "symbolLayers": [
        {
            "type": "CIMVectorMarker",
            "enable": True,
            "size": 10,
            "frame": {"xmin": -5, "ymin": -5, "xmax": 5, "ymax": 5},
            "markerGraphics": [
                {
                    "type": "CIMMarkerGraphic",
                    "geometry": {"curveRings": [[[0, 5], {"a": [[0, 5], [0, 0], 0, 1]}]]},
                    "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "color": rgb(255, 0, 0)}]},
                }
            ],
        }
    ],
}
TREES_FILL = {
    "type": "CIMPolygonSymbol",
    "symbolLayers": [
        dict(CIRCLE_MARKER["symbolLayers"][0], markerPlacement={"type": "CIMMarkerPlacementInsidePolygon", "stepX": 12, "stepY": 12}),
        {"type": "CIMSolidFill", "color": rgb(200, 255, 200)},
    ],
}


# ---------------------------------------------------------------------------
# Conversión CIM
# ---------------------------------------------------------------------------

def test_colors(qgis_app):
    from owen.simbologia.core import cim

    assert cim.cim_color(rgb(255, 0, 0, 50)).alpha() == 128
    assert cim.cim_color({"type": "CIMCMYKColor", "values": [0, 100, 100, 0, 100]}).name() == "#ff0000"
    assert cim.cim_color({"type": "CIMHSVColor", "values": [120, 100, 100, 100]}).name() == "#00ff00"
    assert cim.cim_color({"type": "CIMGrayColor", "values": [128, 100]}).name() == "#808080"
    white = cim.cim_color({"type": "CIMLABColor", "values": [100, 0, 0, 100]})
    assert white.name() == "#ffffff"


def test_polygon_layers_are_reversed_and_in_points(qgis_app):
    from qgis.core import QgsSimpleFillSymbolLayer, QgsSimpleLineSymbolLayer
    from owen.simbologia.core import cim

    symbol = cim.convert_symbol(SOLID_POLYGON)
    assert isinstance(symbol.symbolLayer(0), QgsSimpleFillSymbolLayer)  # CIM: abajo = último
    assert isinstance(symbol.symbolLayer(1), QgsSimpleLineSymbolLayer)
    assert symbol.symbolLayer(1).width() == 1.5
    assert symbol.outputUnit() == cim.points_unit()


def test_hatch_and_dashes(qgis_app):
    from qgis.core import QgsLinePatternFillSymbolLayer
    from owen.simbologia.core import cim

    hatch_symbol = cim.convert_symbol(HATCH_POLYGON)  # se guarda: la capa vive dentro del símbolo
    hatch = hatch_symbol.symbolLayer(0)
    assert isinstance(hatch, QgsLinePatternFillSymbolLayer)
    assert hatch.lineAngle() == 45 and hatch.distance() == 6
    line_symbol = cim.convert_symbol(DASHED_LINE)
    line = line_symbol.symbolLayer(0)
    assert line.useCustomDashPattern() and line.customDashVector() == [4, 2]


def test_vector_marker_becomes_exact_svg(qgis_app):
    from qgis.PyQt.QtCore import QSize
    from qgis.core import QgsSvgMarkerSymbolLayer, QgsSymbolLayerUtils
    from owen.simbologia.core import cim

    symbol = cim.convert_symbol(CIRCLE_MARKER)
    assert isinstance(symbol.symbolLayer(0), QgsSvgMarkerSymbolLayer)
    image = QgsSymbolLayerUtils.symbolPreviewPixmap(symbol, QSize(40, 40)).toImage()
    assert image.pixelColor(20, 20).name() == "#ff0000"  # centro: relleno
    assert image.pixelColor(1, 1).alpha() == 0  # esquina: fuera del círculo


def test_marker_inside_polygon(qgis_app):
    from qgis.core import QgsPointPatternFillSymbolLayer
    from owen.simbologia.core import cim

    symbol = cim.convert_symbol(TREES_FILL)
    pattern = symbol.symbolLayer(1)
    assert isinstance(pattern, QgsPointPatternFillSymbolLayer)
    assert pattern.distanceX() == 12


def test_unsupported_is_reported(qgis_app):
    from owen.simbologia.core import cim

    notes = []
    symbol = cim.convert_symbol(
        {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "color": rgb(1, 2, 3)}, {"type": "CIMFooLayer"}]},
        notes,
    )
    assert symbol.symbolLayerCount() == 1 and any("CIMFooLayer" in n for n in notes)
    with pytest.raises(cim.CimError):
        cim.convert_symbol({"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMFooLayer"}]})
    with pytest.raises(cim.CimError):
        cim.convert_symbol({"type": "CIMTextSymbol"})


def test_character_marker(qgis_app):
    """En Qt6 ``QFontDatabase`` no se instancia: antes esto fallaba en QGIS 4."""
    from qgis.core import QgsFontMarkerSymbolLayer
    from owen.simbologia.core import cim

    notes = []
    symbol = cim.convert_symbol(
        {
            "type": "CIMPointSymbol",
            "symbolLayers": [
                {
                    "type": "CIMCharacterMarker",
                    "fontFamilyName": "Fuente que no existe",
                    "characterIndex": 65,
                    "size": 12,
                    "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "color": rgb(0, 0, 255)}]},
                }
            ],
        },
        notes,
    )
    layer = symbol.symbolLayer(0)
    assert isinstance(layer, QgsFontMarkerSymbolLayer)
    assert layer.character() == "A" and layer.color().name() == "#0000ff"
    from owen.simbologia.compat import font_families

    if font_families():  # con QT_QPA_PLATFORM=offscreen puede no haber fuentes
        assert any("no está instalada" in note for note in notes)


def test_3d_symbol_says_why(qgis_app):
    from owen.simbologia.core import cim

    with pytest.raises(cim.CimError, match="CIMglTFMarker3D"):
        cim.convert_symbol({"type": "CIMPointSymbol", "symbolLayers": [{"type": "CIMglTFMarker3D"}]})


# ---------------------------------------------------------------------------
# .stylx
# ---------------------------------------------------------------------------

def make_stylx_v3(path):
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    connection.execute("CREATE TABLE DATA (ID INTEGER PRIMARY KEY, KEY TEXT UNIQUE, CONTENT BLOB, SIZE INTEGER)")
    rows = [
        ("Relleno rojo_Básicos_5", SOLID_POLYGON),
        ("Achurado_Básicos_5", HATCH_POLYGON),
        ("Línea_con_guiones_Líneas_4", DASHED_LINE),
        ("Círculo_Puntos_3", CIRCLE_MARKER),
        ("Rampa_Colores_8", {"type": "CIMLinearContinuousColorRamp"}),
        ("Roto_Básicos_5", {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMFooLayer"}]}),
    ]
    for key, data in rows:
        blob = zlib.compress(json.dumps(data).encode("utf-8"))
        connection.execute("INSERT INTO DATA (KEY, CONTENT, SIZE) VALUES (?, ?, ?)", (key, blob, len(blob)))
    connection.commit()
    connection.close()


def make_stylx_v2(path):
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE ITEMS (ID INTEGER PRIMARY KEY, CLASS INTEGER, CATEGORY TEXT, NAME TEXT, TAGS TEXT, CONTENT TEXT, KEY TEXT)")
    connection.execute(
        "INSERT INTO ITEMS (CLASS, CATEGORY, NAME, CONTENT) VALUES (5, 'Agua', 'Lago', ?)", (json.dumps(SOLID_POLYGON),)
    )
    connection.commit()
    connection.close()


@pytest.fixture
def style(qgis_app):
    from qgis.core import QgsStyle

    style = QgsStyle()
    style.createMemoryDatabase()
    return style


def test_read_stylx_both_formats(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import

    make_stylx_v3(tmp_path / "v3.stylx")
    items, skipped = arcgis_import.read_stylx(str(tmp_path / "v3.stylx"))
    assert [(i["name"], i["category"], i["kind"]) for i in items][:3] == [
        ("Relleno rojo", "Básicos", "polygon"),
        ("Achurado", "Básicos", "polygon"),
        ("Línea_con_guiones", "Líneas", "line"),
    ]
    assert items[4]["kind"] == "ramp" and skipped == 0
    make_stylx_v2(tmp_path / "v2.stylx")
    items, _ = arcgis_import.read_stylx(str(tmp_path / "v2.stylx"))
    assert items[0]["name"] == "Lago" and items[0]["kind"] == "polygon"
    (tmp_path / "malo.stylx").write_text("no soy sqlite")
    with pytest.raises(ValueError):
        arcgis_import.read_stylx(str(tmp_path / "malo.stylx"))


def test_import_stylx_into_style(qgis_app, tmp_path, style):
    from owen.simbologia.core import arcgis_import

    make_stylx_v3(tmp_path / "Mis estilos.stylx")
    style.addSymbol("Achurado", __import__("qgis.core", fromlist=["QgsFillSymbol"]).QgsFillSymbol(), True)
    report = arcgis_import.import_stylx(str(tmp_path / "Mis estilos.stylx"), style)
    assert sorted(report["imported"]) == ["Achurado (2)", "Círculo", "Línea_con_guiones", "Relleno rojo"]
    assert [name for name, _ in report["failed"]] == ["Rampa", "Roto"]  # la rampa de prueba no trae colores
    tag_id = style.tagId("ArcGIS: Mis estilos")
    assert len(style.symbolsWithTag(style.SymbolEntity, tag_id)) == 4
    assert "Relleno rojo" in style.symbolsWithTag(style.SymbolEntity, style.tagId("Básicos"))


def test_unexpected_error_does_not_stop_import(qgis_app, tmp_path, style, monkeypatch):
    from owen.simbologia.core import arcgis_import, cim

    make_stylx_v3(tmp_path / "e.stylx")
    original = cim.convert_symbol

    def flaky(data, notes=None):
        layers = data.get("symbolLayers") or [{}]
        if data.get("type") == "CIMLineSymbol" and layers[0].get("effects"):  # solo la línea con guiones
            raise TypeError("algo raro")
        return original(data, notes)

    monkeypatch.setattr(cim, "convert_symbol", flaky)
    report = arcgis_import.import_stylx(str(tmp_path / "e.stylx"), style)
    assert sorted(report["imported"]) == ["Achurado", "Círculo", "Relleno rojo"]
    failed = dict(report["failed"])
    assert "TypeError: algo raro" in failed["Línea_con_guiones"]


# ---------------------------------------------------------------------------
# .lyrx
# ---------------------------------------------------------------------------

def symbol_ref(cim_symbol):
    return {"type": "CIMSymbolReference", "symbol": cim_symbol}


def polygon(color):
    return symbol_ref({"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "color": color}]})


def write_lyrx(path, renderer):
    document = {"type": "CIMLayerDocument", "layerDefinitions": [{"type": "CIMFeatureLayer", "name": "Capa", "renderer": renderer}]}
    path.write_text(json.dumps(document), encoding="utf-8")
    return str(path)


def test_lyrx_unique_values(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import

    layer = make_layer("Polygon")
    path = write_lyrx(
        tmp_path / "tipos.lyrx",
        {
            "type": "CIMUniqueValueRenderer",
            "fields": ["tipo"],
            "groups": [
                {
                    "classes": [
                        {"label": "A o B", "symbol": polygon(rgb(255, 0, 0)), "values": [{"fieldValues": ["A"]}, {"fieldValues": ["B"]}]},
                        {"label": "Sin dato", "symbol": polygon(rgb(0, 0, 255)), "values": [{"fieldValues": ["<Null>"]}]},
                    ]
                }
            ],
            "useDefaultSymbol": True,
            "defaultSymbol": polygon(rgb(0, 255, 0)),
            "defaultLabel": "Otros",
        },
    )
    renderer, config, notes = arcgis_import.renderer_from_lyrx(path, layer)
    categories = renderer.categories()
    assert [c.label() for c in categories] == ["A o B", "Sin dato", "Otros"]
    assert categories[0].value() == ["A", "B"]
    assert renderer.classAttribute() == "coalesce(\"tipo\", '<Nulo>')"
    assert config == {"renderer": "unique_values", "fields": ["tipo"], "expression": None}


def test_lyrx_class_breaks_and_dock(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import
    from owen.simbologia.core.state import save_config
    from owen.simbologia.ui.dock import SymbologyDock

    layer = make_layer("Polygon")
    path = write_lyrx(
        tmp_path / "pob.lyrx",
        {
            "type": "CIMClassBreaksRenderer",
            "field": "pob",
            "classBreakType": "GraduatedColor",
            "normalizationType": "ByField",
            "normalizationField": "area",
            "minimumBreak": 5,
            "breaks": [
                {"upperBound": 10, "label": "Baja", "symbol": polygon(rgb(255, 255, 200))},
                {"upperBound": 20, "label": "Alta", "symbol": polygon(rgb(200, 0, 0))},
            ],
        },
    )
    renderer, config, _ = arcgis_import.renderer_from_lyrx(path, layer)
    assert renderer.classAttribute() == '"pob" / nullif("area", 0)'
    assert [(r.lowerValue(), r.upperValue(), r.label()) for r in renderer.ranges()] == [(5, 10, "Baja"), (10, 20, "Alta")]
    layer.setRenderer(renderer)
    save_config(layer, config)
    dock = SymbologyDock(None)
    dock.set_layer(layer)
    panel = dock.current_panel()
    assert panel.renderer_id == "graduated_colors"
    assert panel.labels == ["Baja", "Alta"]  # las etiquetas de ArcGIS se conservan
    assert panel.normalization.currentData() == "field|area"
    dock.deleteLater()


def test_lyrx_errors(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import

    layer = make_layer("Polygon")
    missing = write_lyrx(tmp_path / "x.lyrx", {"type": "CIMSimpleRenderer", "symbol": polygon(rgb(1, 1, 1))})
    renderer, config, _ = arcgis_import.renderer_from_lyrx(missing, layer)
    assert renderer.type() == "singleSymbol"
    bad_field = write_lyrx(tmp_path / "y.lyrx", {"type": "CIMUniqueValueRenderer", "fields": ["NO_EXISTE"], "groups": []})
    with pytest.raises(ValueError, match="NO_EXISTE"):
        arcgis_import.renderer_from_lyrx(bad_field, layer)
    wrong_geometry = write_lyrx(tmp_path / "z.lyrx", {"type": "CIMSimpleRenderer", "symbol": symbol_ref(DASHED_LINE)})
    with pytest.raises(ValueError, match="geometría"):
        arcgis_import.renderer_from_lyrx(wrong_geometry, layer)
    unknown = write_lyrx(tmp_path / "w.lyrx", {"type": "CIMHeatMapRenderer"})
    with pytest.raises(ValueError):
        arcgis_import.renderer_from_lyrx(unknown, layer)


# ---------------------------------------------------------------------------
# Interfaz
# ---------------------------------------------------------------------------

def test_gallery_imports_stylx(qgis_app, tmp_path, style):
    from owen.simbologia.ui.panel_gallery import GalleryPanel, stylx_details, stylx_summary
    from owen.simbologia.ui.panel_base import RendererPanel

    gallery = GalleryPanel(style)
    button = RendererPanel.make_symbol_button("x")
    from owen.simbologia.ui.widgets import symbol_type

    button.setSymbolType(symbol_type("polygon"))
    gallery.set_target(button, "el símbolo")
    make_stylx_v3(tmp_path / "Mapa base.stylx")
    report = gallery.import_stylx(str(tmp_path / "Mapa base.stylx"))
    assert gallery.group.currentData() == "ArcGIS: Mapa base"
    shown = [gallery.list.item(i).data(256) for i in range(gallery.list.count())]
    assert shown == ["Achurado", "Relleno rojo"]  # solo polígonos, de esa etiqueta
    assert "4 símbolos importados" in stylx_summary(report)
    assert "Roto" in stylx_details(report)


def test_dock_apply_lyrx(qgis_app, tmp_path):
    from owen.simbologia.ui.dock import SymbologyDock

    layer = make_layer("Polygon")
    dock = SymbologyDock(None)
    dock.set_layer(layer)
    path = write_lyrx(
        tmp_path / "tipos.lyrx",
        {
            "type": "CIMUniqueValueRenderer",
            "fields": ["tipo", "zona"],
            "groups": [{"classes": [{"label": "A norte", "symbol": polygon(rgb(255, 0, 0)), "values": [{"fieldValues": ["A", "norte"]}]}]}],
        },
    )
    assert dock.apply_lyrx(path)
    panel = dock.current_panel()
    assert panel.renderer_id == "unique_values"
    assert panel.entries[0]["values"] == ["A, norte"] and panel.entries[0]["count"] == 2
    assert panel.extra_fields[0].currentField() == "zona"
    bad = write_lyrx(tmp_path / "malo.lyrx", {"type": "CIMUniqueValueRenderer", "fields": ["X"], "groups": []})
    assert not dock.apply_lyrx(bad)
    assert dock.message_bar.currentItem() is not None
    dock.deleteLater()


def test_line_effects_wave_and_cut(qgis_app):
    from qgis.core import QgsGeometryGeneratorSymbolLayer
    from owen.simbologia.core import cim, line_effects

    expression, skipped = line_effects.build_expression(
        [
            {"type": "CIMGeometricEffectWave", "period": 3, "amplitude": 2},
            {"type": "CIMGeometricEffectCut", "beginCut": 1, "endCut": 1},
            {"type": "CIMGeometricEffectDashes", "dashTemplate": [4, 2]},
            {"type": "CIMGeometricEffectOffsetHatch"},
        ]
    )
    assert expression.startswith("line_substring(wave($geometry")
    assert skipped == ["CIMGeometricEffectOffsetHatch"]
    notes = []
    symbol = cim.convert_symbol(
        {
            "type": "CIMLineSymbol",
            "symbolLayers": [
                {
                    "type": "CIMSolidStroke",
                    "enable": True,
                    "width": 1,
                    "color": rgb(0, 0, 255),
                    "effects": [{"type": "CIMGeometricEffectWave", "period": 3, "amplitude": 2}],
                }
            ],
        },
        notes,
    )
    assert isinstance(symbol.symbolLayer(0), QgsGeometryGeneratorSymbolLayer)
    assert not notes


@pytest.mark.parametrize(
    "kind", ["Jog", "Scale", "Suppress", "Buffer", "TaperedPolygon", "Wave", "Cut", "Extension", "Move", "Rotate", "Reverse"]
)
def test_line_effect_expressions_convert_without_notes(qgis_app, kind):
    from owen.simbologia.core import cim

    notes = []
    cim.convert_symbol(
        {
            "type": "CIMLineSymbol",
            "symbolLayers": [
                {"type": "CIMSolidStroke", "enable": True, "width": 1, "color": rgb(0, 0, 255),
                 "effects": [{"type": "CIMGeometricEffect" + kind}]}
            ],
        },
        notes,
    )
    assert not notes


def test_apply_and_clear_line_effects(qgis_app):
    from qgis.core import QgsGeometryGeneratorSymbolLayer, QgsSimpleLineSymbolLayer, QgsVectorLayer
    from owen.simbologia.core import cim

    layer = QgsVectorLayer("LineString?crs=EPSG:4326", "t", "memory")
    symbol = layer.renderer().symbol()
    assert cim.apply_line_effects(symbol, [{"type": "CIMGeometricEffectWave", "period": 8, "amplitude": 3}]) == []
    assert isinstance(symbol.symbolLayer(0), QgsGeometryGeneratorSymbolLayer)
    cim.clear_line_effects(symbol)
    assert isinstance(symbol.symbolLayer(0), QgsSimpleLineSymbolLayer)
    cim.apply_line_effects(symbol, [{"type": "CIMGeometricEffectTaperedPolygon", "toWidth": 3}])
    cim.clear_line_effects(symbol)
    assert isinstance(symbol.symbolLayer(0), QgsSimpleLineSymbolLayer)


def test_gradient_stroke_becomes_lineburst_and_hatch_offset_is_projected(qgis_app):
    """Valores leídos del CIM de ArcGIS Pro: ``CIMGradientStroke{gradientMethod AcrossLine, gradientType Discrete}``,
    ``CIMHatchFill{rotation 30, separation 6, offsetX 2, offsetY 3}``."""
    import math
    from qgis.core import QgsLineburstSymbolLayer, QgsLinePatternFillSymbolLayer
    from owen.simbologia.core import cim

    notes = []
    gradient = cim.convert_symbol({"type": "CIMLineSymbol", "symbolLayers": [
        {"type": "CIMGradientStroke", "enable": True, "width": 3, "gradientMethod": "AcrossLine", "gradientType": "Discrete",
         "colorRamp": {"type": "CIMLinearContinuousColorRamp", "fromColor": rgb(255, 0, 0), "toColor": rgb(0, 0, 255)}}]}, notes)
    layer = gradient.symbolLayer(0)
    assert isinstance(layer, QgsLineburstSymbolLayer) and layer.width() == 3
    assert layer.color().red() == 255 and layer.color2().blue() == 255
    assert any("discreto" in n for n in notes) and not any("sólida" in n for n in notes)

    hatch = cim.convert_symbol({"type": "CIMPolygonSymbol", "symbolLayers": [
        {"type": "CIMHatchFill", "enable": True, "rotation": 30, "separation": 6, "offsetX": 2, "offsetY": 3,
         "lineSymbol": {"type": "CIMLineSymbol", "symbolLayers": [{"type": "CIMSolidStroke", "enable": True, "width": 1.5, "color": rgb(0, 100, 0)}]}}]})
    pattern = hatch.symbolLayer(0)
    assert isinstance(pattern, QgsLinePatternFillSymbolLayer)
    expected = -2 * math.sin(math.radians(30)) + 3 * math.cos(math.radians(30))
    assert abs(pattern.offset() - expected) < 1e-9 and pattern.distance() == 6 and pattern.lineAngle() == 30
