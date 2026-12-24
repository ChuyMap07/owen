"""Simbología 3D: clases de la simbología 2D, alturas, materiales, matrices, .lyrx y panel."""

import json
import subprocess
import sys

import pytest

from conftest import HAS_QGIS, ROOT, make_layer

pytest.importorskip("qgis.core") if HAS_QGIS else None
try:
    import qgis._3d  # noqa: F401

    HAS_3D = True
except ImportError:
    HAS_3D = False
pytestmark = pytest.mark.skipif(not HAS_3D, reason="QGIS no tiene el módulo 3D")


def symbol_xml(symbol):
    from qgis.core import QgsReadWriteContext
    from qgis.PyQt.QtXml import QDomDocument

    document = QDomDocument()
    element = document.createElement("symbol")
    document.appendChild(element)
    symbol.writeXml(element, QgsReadWriteContext())
    return document.toString()


def fill(color, opacity=1.0):
    from qgis.core import QgsFillSymbol

    symbol = QgsFillSymbol.createSimple({"color": color})
    symbol.setOpacity(opacity)
    return symbol


def leaves(rule, parent=()):
    """Reglas con símbolo: ``(filtros desde la raíz, símbolo)``."""
    result = []
    for child in rule.children():
        path = parent + ((child.filterExpression(),) if child.filterExpression() else ())
        if child.symbol() is not None:
            result.append((path, child.symbol()))
        result += leaves(child, path)
    return result


def matching(layer, filters):
    from qgis.core import QgsFeatureRequest

    request = QgsFeatureRequest()
    if filters:
        request.setFilterExpression(" AND ".join(f"({item})" for item in filters))
    return sorted(feature["id"] for feature in layer.getFeatures(request))


def test_polygon_extrusion_uses_field(qgis_app):
    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Polygon")
    options = {"extrusion": "base", "expression": "pob", "unit": "ft", "exaggeration": 2, "offset": 5,
               "elevation": "area", "altitude": "absolute", "color_source": "single", "color": "#ff0000",
               "faces": "walls", "culling": "back", "edges": True, "edge_color": "#00ff00", "edge_width": 3}
    notes = engine.apply_to_layer(layer, options)
    assert any("grados" in note for note in notes)
    renderer = layer.renderer3D()
    assert renderer.type() == "vector"
    symbol = renderer.symbol()
    properties = symbol.dataDefinedProperties()
    from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils

    context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    context.setFeature(next(layer.getFeatures()))  # pob = 10, area = 2
    values = {key: QgsExpression(properties.property(key).expressionString()).evaluate(context) for key in properties.propertyKeys()}
    assert values[engine._property_key("ExtrusionHeight")] == pytest.approx(10 * 0.3048 * 2)
    assert values[engine._property_key("Height")] == pytest.approx(2 * 0.3048 + 5)
    assert symbol.materialSettings().diffuse().name() == "#ff0000"
    assert symbol.edgesEnabled() and symbol.edgeColor().name() == "#00ff00" and symbol.edgeWidth() == 3
    assert symbol.renderedFacade() == 1
    assert 'alt-clamping="absolute"' in symbol_xml(symbol) and 'culling-mode="back"' in symbol_xml(symbol)
    stored = engine.load_options(layer)
    assert stored["expression"] == "pob" and stored["roll"] == 0
    engine.remove_from_layer(layer)
    assert layer.renderer3D() is None and engine.load_options(layer) is None


def test_absolute_extrusion_subtracts_base(qgis_app):
    from qgis.core import QgsExpression

    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Polygon")
    notes = []
    options = {**engine.DEFAULTS, "extrusion": "absolute", "expression": "100", "offset": 30, "altitude": "absolute"}
    assert QgsExpression(engine.extrusion_expression(options, layer, notes)).evaluate() == 70 and not notes
    options["altitude"] = "ground"
    engine.extrusion_expression(options, layer, notes)
    assert "Absoluta" in notes[0]


def test_flat_top_uses_z_of_geometry(qgis_app):
    from qgis.core import QgsExpression, QgsExpressionContext, QgsFeature, QgsGeometry, QgsVectorLayer

    from owen.simbologia.simbologia_3d import engine

    layer = QgsVectorLayer("PolygonZ?crs=EPSG:3857", "z", "memory")
    feature = QgsFeature()
    feature.setGeometry(QgsGeometry.fromWkt("PolygonZ((0 0 5, 10 0 5, 10 10 8, 0 0 5))"))
    layer.dataProvider().addFeatures([feature])
    context = QgsExpressionContext()
    context.setFeature(next(layer.getFeatures()))
    results = {}
    for mode in ("base", "min", "max", "absolute"):
        options = {**engine.DEFAULTS, "extrusion": mode, "expression": "20", "altitude": "absolute"}
        results[mode] = QgsExpression(engine.extrusion_expression(options, layer, [])).evaluate(context)
    assert results == {"base": 20, "min": 20, "max": 23, "absolute": 15}


def test_categories_become_rules(qgis_app):
    from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory

    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Polygon")
    layer.setRenderer(QgsCategorizedSymbolRenderer("tipo", [
        QgsRendererCategory("A", fill("#ff0000", 0.5), "a"),
        QgsRendererCategory("B", fill("#00ff00"), "b", False),
        QgsRendererCategory("", fill("#0000ff"), "otros"),
    ]))
    renderer, _ = engine.build_renderer(layer, {})
    found = [(matching(layer, path), symbol.materialSettings().diffuse().name(), symbol.materialSettings().opacity())
             for path, symbol in leaves(renderer.rootRule())]
    # B está apagada: ni se dibuja ni cae en "otros"; el nulo (id 4) sí.
    assert [item[:2] for item in found] == [([1, 3, 7], "#ff0000"), ([4, 5, 8], "#0000ff")]
    assert found[0][2] == pytest.approx(0.5, abs=0.01)


def test_ranges_share_breaks_without_duplicates(qgis_app):
    from qgis.core import QgsGraduatedSymbolRenderer, QgsRendererRange

    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Polygon")
    layer.setRenderer(QgsGraduatedSymbolRenderer("pob", [
        QgsRendererRange(10, 30, fill("#111111"), ""),
        QgsRendererRange(30, 120, fill("#222222"), ""),
        QgsRendererRange(150, 400, fill("#333333"), ""),
    ]))
    renderer, _ = engine.build_renderer(layer, {})
    assert [matching(layer, path) for path, _ in leaves(renderer.rootRule())] == [[1, 2, 3], [4, 5, 6], [7, 8]]


def test_rules_and_else(qgis_app):
    from qgis.core import QgsRuleBasedRenderer

    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Polygon")
    root = QgsRuleBasedRenderer.Rule(None)
    south = QgsRuleBasedRenderer.Rule(None, 0, 0, "zona = 'sur'")
    south.appendChild(QgsRuleBasedRenderer.Rule(fill("#ff0000"), 0, 0, "pob < 40"))
    south.appendChild(QgsRuleBasedRenderer.Rule(fill("#00ff00"), 0, 0, "ELSE"))
    root.appendChild(south)
    root.appendChild(QgsRuleBasedRenderer.Rule(fill("#0000ff"), 0, 0, "ELSE"))
    layer.setRenderer(QgsRuleBasedRenderer(root))
    renderer, _ = engine.build_renderer(layer, {})
    found = {symbol.materialSettings().diffuse().name(): matching(layer, path) for path, symbol in leaves(renderer.rootRule())}
    assert found == {"#ff0000": [3], "#00ff00": [4, 5], "#0000ff": [1, 2, 6, 7, 8]}


def test_points_get_one_rule_per_height(qgis_app):
    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Point")
    renderer, _ = engine.build_renderer(layer, {"extrusion": "base", "expression": "pob", "shape": "cylinder", "width": 4})
    rules = leaves(renderer.rootRule())
    assert [matching(layer, path) for path, _ in rules] == [[i] for i in range(1, 9)]
    # Las formas miden 1: el alto y la elevación de la base salen de la matriz.
    from qgis.PyQt.QtGui import QVector3D

    symbol = rules[0][1]
    up = 1 if engine.Qgis.QGIS_VERSION_INT < 34200 else 2
    axis = 1 if engine.Qgis.QGIS_VERSION_INT < 40000 else 2
    ends = []
    for side in (-0.5, 0.5):
        local = [0, 0, 0]
        local[axis] = side
        point = symbol.transform().map(QVector3D(*local))
        ends.append((point.x(), point.y(), point.z())[up])
    assert sorted(ends) == pytest.approx([0, 10], abs=1e-4)


def test_many_heights_are_grouped(qgis_app):
    from owen.simbologia.simbologia_3d import engine

    rows = [(i, "A", "norte", i * 1.5, 1) for i in range(300)]
    layer = make_layer("LineString", rows)
    renderer, notes = engine.build_renderer(layer, {"extrusion": "base", "expression": "pob"})
    rules = leaves(renderer.rootRule())
    assert len(rules) == engine.BINS and any("intervalos" in note for note in notes)
    ids = [i for path, _ in rules for i in matching(layer, path)]
    assert sorted(ids) == list(range(300))


def test_line_profiles(qgis_app):
    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("LineString")

    kept = []  # el símbolo es del renderizador: hay que conservarlo

    def symbol(**options):
        kept.append(engine.build_renderer(layer, options)[0])
        return kept[-1].symbol()

    strip = symbol(line_width=3)
    assert (strip.width(), strip.extrusionHeight()) == (3, 0)
    square = symbol(line_style="square", line_width=3, line_anchor="center", offset=10)
    assert (square.extrusionHeight(), square.height()) == (3, 8.5)
    wall = symbol(line_style="wall", line_height=7)
    assert wall.extrusionHeight() == 7 and wall.width() < 0.1
    assert symbol(line_style="simple").renderAsSimpleLines()


def test_point_matrix_orientation(qgis_app):
    """La misma medida (este, norte, arriba) en las tres convenciones de ejes de QGIS."""
    from qgis.PyQt.QtGui import QVector3D

    from owen.simbologia.simbologia_3d import engine

    def place(version, local, model=False):
        # local: punto de la forma con Z hacia arriba; Qt la construye con Y hacia arriba.
        e, n, u = local
        vector = QVector3D(e, n, u) if version >= 40000 and not model else QVector3D(e, u, -n)
        p = engine.point_matrix(100, 90, 0, 0, (2, 4, 6), model, version).map(vector)
        return (p.x(), -p.z(), p.y()) if version < 34200 else (p.x(), p.y(), p.z())

    for version in (32800, 34004, 34200, 34400, 40002):
        for model in (False, True):
            assert place(version, (0, 0, 1), model) == pytest.approx((0, 0, 106), abs=1e-4)
            # Rumbo 90°: el norte de la forma apunta al este.
            assert place(version, (0, 1, 0), model) == pytest.approx((4, 0, 100), abs=1e-4)


def test_materials(qgis_app):
    from qgis.PyQt.QtGui import QColor

    from owen.simbologia.simbologia_3d import engine

    def material(kind, notes=None, **extra):
        return engine.build_material({**engine.DEFAULTS, "material": kind, **extra}, QColor("#336699"), notes or [])

    assert material("glossy").shininess() > 0 and material("matte").specular().name() == "#000000"
    flat = material("flat")
    assert flat.ambient().name() == "#336699" and flat.diffuse().name() == "#000000"
    assert material("gooch").type() == "gooch"
    assert material("metal").specular().lightness() > QColor("#336699").lightness()
    assert material("texture", texture="a.png", texture_size=4).textureScale() == 0.25
    with pytest.raises(engine.Symbology3DError):
        material("texture")


def test_color_by_attribute_reaches_material(qgis_app):
    from qgis.core import QgsProperty, QgsSingleSymbolRenderer

    from owen.simbologia.compat import symbol_layer_property
    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Polygon")
    symbol = fill("#ff0000")
    symbol.symbolLayer(0).setDataDefinedProperty(symbol_layer_property("FillColor"), QgsProperty.fromExpression("color_rgb(pob / 4, 0, 0)"))
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))
    renderer, notes = engine.build_renderer(layer, {})
    text = symbol_xml(renderer.symbol())
    assert "darker(color_rgb(pob / 4, 0, 0), 250)" in text and 'name="diffuse"' in text
    _, notes = engine.build_renderer(layer, {"material": "gooch"})
    assert any("color por atributo" in note for note in notes)


def test_billboard_keeps_symbol_and_gooch_points_have_color(qgis_app):
    import gc

    from qgis.core import QgsMarkerSymbol, QgsSingleSymbolRenderer

    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Point")
    layer.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"name": "star", "color": "#ff00aa"})))
    engine.apply_to_layer(layer, {"shape": "billboard", "offset": 15})
    gc.collect()
    renderer = layer.renderer3D()
    symbol = renderer.symbol()
    assert symbol.billboardSymbol().color().name() == "#ff00aa"
    assert sorted(symbol.transform().data())[-1] == 15
    renderer, _ = engine.build_renderer(layer, {"material": "gooch"})
    assert engine._works_on_points(renderer.symbol().materialSettings())


def test_errors_are_clear(qgis_app):
    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Point")
    for options in ({"extrusion": "base"}, {"extrusion": "base", "expression": "no_existe + 1"},
                    {"extrusion": "base", "expression": "pob +"}, {"shape": "model"},
                    {"shape": "billboard", "color_source": "single"}):
        with pytest.raises(engine.Symbology3DError):
            engine.build_renderer(layer, options)


def test_project_round_trip(qgis_app, tmp_path):
    from qgis._3d import Qgs3D
    from qgis.core import QgsProject

    from owen.simbologia.simbologia_3d import engine

    Qgs3D.initialize()
    layer = make_layer("Polygon")
    engine.apply_to_layer(layer, {"extrusion": "base", "expression": "pob"})
    project = QgsProject()
    project.addMapLayer(layer)
    path = str(tmp_path / "p.qgs")
    assert project.write(path)
    other = QgsProject()
    assert other.read(path)
    loaded = next(iter(other.mapLayers().values()))
    assert engine.load_options(loaded)["expression"] == "pob"
    assert loaded.renderer3D().type() == "vector" and "coalesce(to_real(" in open(path, encoding="utf-8").read()


def test_transfer_copies_3d_and_maps_fields(qgis_app):
    from qgis._3d import Qgs3D
    from qgis.core import QgsVectorLayer

    from owen.simbologia.core import transfer
    from owen.simbologia.simbologia_3d import engine

    Qgs3D.initialize()
    source = make_layer("Polygon")
    engine.apply_to_layer(source, {"extrusion": "base", "expression": '"pob"'})
    target = QgsVectorLayer("Polygon?crs=EPSG:3857&field=alto:double", "destino", "memory")
    assert transfer.missing_fields(source, target) == ["pob"]
    transfer.transfer_symbology(source, target, {"pob": "alto"})
    assert engine.load_options(target)["expression"] == '"alto"'
    assert '"alto"' in symbol_xml(target.renderer3D()).replace("&quot;", '"')


def lyrx_document(**changes):
    definition = {"type": "CIMFeatureLayer", "renderer": {"type": "CIMSimpleRenderer", "symbol": {"symbol": {}}}, **changes}
    return {"type": "CIMLayerDocument", "layerDefinitions": [definition]}


def test_lyrx_extrusion_and_elevation(qgis_app):
    from owen.simbologia.simbologia_3d import lyrx

    options, notes = lyrx.options_from_document(lyrx_document(
        extrusion={"extrusionType": "Base", "extrusionExpression": "[pob] * 3", "extrusionUnit": {"uwkid": 9002}},
        featureElevationExpression="Shape.Z",
        layerElevation={"offsetZ": 12, "elevationSurfaceLayerURI": "CIMPATH=x"},
        layer3DProperties={"isLayerLit": False, "layerFaceCulling": "Backface", "verticalExaggeration": 2},
    ))
    assert options == {"extrusion": "base", "expression": '"pob" * 3', "unit": "ft", "offset": 12.0, "altitude": "relative",
                       "elevation": "", "culling": "back", "material": "flat", "exaggeration": 2.0}
    assert not notes
    assert lyrx.to_expression("$feature.a + $feature['b c']") == '"a" + "b c"'
    assert lyrx.to_expression("Max($feature.a, 2)") is None
    # Un mapa 2D trae culling y luz por defecto, pero nada de 3D.
    assert lyrx.options_from_document(lyrx_document(layer3DProperties={"layerFaceCulling": "None"}))[0] is None


def test_lyrx_symbols(qgis_app):
    from owen.simbologia.simbologia_3d import lyrx

    marker = {"type": "CIMglTFMarker3D", "primitiveShapeType": "Cone", "size": 20, "width": 8, "enable": True}
    point = {"type": "CIMPointSymbol", "useRealWorldSymbolSizes": True, "symbolLayers": [marker]}
    options, notes = lyrx.options_from_document(lyrx_document(renderer={"symbol": {"symbol": point}}))
    assert (options["shape"], options["width"], options["height"]) == ("cone", 8, 20) and not notes
    stroke = {"type": "CIMSolidStroke", "lineStyle3D": "Tube", "anchor3D": "Bottom", "width": 3}
    line = {"type": "CIMLineSymbol", "useRealWorldSymbolSizes": True, "symbolLayers": [stroke]}
    options, notes = lyrx.options_from_document(lyrx_document(renderer={"symbol": {"symbol": line}}))
    assert (options["line_style"], options["line_width"], options["line_anchor"]) == ("square", 3, "bottom")
    assert any("tubo" in note for note in notes)


def test_scene_settings(qgis_app, tmp_path):
    from qgis._3d import Qgs3DMapSettings
    from qgis.core import QgsProject

    from conftest import make_raster
    from owen.simbologia.simbologia_3d import scene

    raster = make_raster(tmp_path / "dem.tif")
    project = QgsProject.instance()
    project.addMapLayer(raster)
    scene.set_terrain(raster, 3, 10)
    assert scene.terrain_layer() == raster and project.elevationProperties().terrainProvider().scale() == 3
    settings = Qgs3DMapSettings()
    scene.configure(settings, {"azimuth": 90, "altitude": 30})
    assert settings.eyeDomeLightingEnabled() and len(settings.lightSources()) == 1
    # Sol en el este a 30°: la luz viaja al oeste y hacia abajo.
    assert scene.sun_direction(90, 30, 40000) == pytest.approx((-0.866, 0, -0.5), abs=1e-3)
    assert scene.sun_direction(90, 30, 33400) == pytest.approx((-0.866, -0.5, 0), abs=1e-3)
    project.clear()


@pytest.fixture
def dock(qgis_app):
    from owen.simbologia.ui.dock import SymbologyDock

    widget = SymbologyDock(None)
    yield widget
    widget.set_layer(None)
    widget.deleteLater()


def test_panel_applies_and_reloads(dock):
    from qgis._3d import Qgs3D
    from qgis.core import QgsSingleSymbolRenderer

    from owen.simbologia.simbologia_3d import engine

    Qgs3D.initialize()  # QGIS lo hace al abrir; hace falta para leer estilos 3D guardados
    panel, layer = dock.panel_3d, make_layer("Polygon")
    dock.set_layer(layer)
    panel.box.setChecked(True)
    assert layer.renderer3D() is not None
    panel.set_options({**panel.options(), "extrusion": "base"})
    panel.apply()  # falta la altura: espera, sin error
    assert dock.message_bar.currentItem() is None or "altura" not in dock.message_bar.currentItem().text()
    panel.set_options({**panel.options(), "expression": "pob", "color_source": "2d"})
    panel.apply()
    assert engine.load_options(layer)["expression"].strip('"') == "pob"
    # El color sigue a la simbología 2D.
    layer.setRenderer(QgsSingleSymbolRenderer(fill("#12ab34")))
    assert panel.timer.isActive()
    panel.timer.stop()
    panel.apply()
    assert layer.renderer3D().symbol().materialSettings().diffuse().name() == "#12ab34"
    dock.set_layer(make_layer("Point"))
    assert not panel.box.isChecked()
    dock.set_layer(layer)
    assert panel.box.isChecked() and panel.options()["expression"].strip('"') == "pob"
    panel.box.setChecked(False)
    assert layer.renderer3D() is None
    assert dock.undo() and layer.renderer3D() is not None and panel.box.isChecked()


def test_panel_shows_only_useful_controls_and_fits(dock):
    panel = dock.panel_3d
    for geometry, shown, hidden in (("Point", "shape", "faces"), ("LineString", "line_style", "shape"), ("Polygon", "culling", "line_style")):
        dock.set_layer(make_layer(geometry))
        assert not panel._widgets[shown].isHidden() and panel._widgets[hidden].isHidden()
        panel.set_options({"extrusion": "base", "material": "texture", "edges": True, "color_source": "single"})
        assert panel.minimumSizeHint().width() <= 360


def test_panel_imports_lyrx(dock, tmp_path):
    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Polygon")
    dock.set_layer(layer)
    path = tmp_path / "a.lyrx"
    path.write_text(json.dumps(lyrx_document(extrusion={"extrusionType": "MaxZ", "extrusionExpression": "$feature.pob"})), encoding="utf-8")
    assert dock.panel_3d.import_lyrx(str(path))
    assert engine.load_options(layer)["extrusion"] == "max"
    path.write_text(json.dumps(lyrx_document()), encoding="utf-8")
    assert not dock.panel_3d.import_lyrx(str(path))
    assert "no tiene" in dock.message_bar.currentItem().text()


def test_plugin_loads_without_3d_module():
    """Sin ``qgis._3d`` el panel se abre igual, sin la pestaña 3D."""
    code = (
        "import sys; sys.modules['qgis._3d'] = None\n"
        "import os; from qgis.core import QgsApplication\n"
        "app = QgsApplication([], True); app.initQgis()\n"
        "from owen.simbologia.ui.dock import SymbologyDock\n"
        "dock = SymbologyDock(None); print('SIN3D', dock.panel_3d is None, flush=True); os._exit(0)\n"
    )
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert "SIN3D True" in result.stdout, result.stderr


def exported(layer, tmp_path, options):
    """Exporta con el exportador 2D del complemento: ``(definición, avisos, opciones 3D reimportadas)``."""
    from owen.simbologia.core import lyrx_export
    from owen.simbologia.simbologia_3d import engine, lyrx

    engine.apply_to_layer(layer, options)
    path = str(tmp_path / "3d.lyrx")
    notes = lyrx_export.export_lyrx(layer, path)
    return lyrx.read(path)["layerDefinitions"][0], notes, lyrx.options_from_lyrx(path)[0]


def test_export_polygons_round_trip(qgis_app, tmp_path):
    from owen.simbologia.core import arcgis_import
    from owen.simbologia.simbologia_3d import engine

    layer = make_layer("Polygon")
    options = {"extrusion": "max", "expression": '"pob" * 3', "unit": "ft", "exaggeration": 2, "offset": 12, "altitude": "absolute",
               "elevation": '"area"', "culling": "back", "material": "flat", "color_source": "single", "color": "#336699"}
    definition, notes, again = exported(layer, tmp_path, options)
    assert definition["extrusion"]["extrusionType"] == "MaxZ" and definition["extrusion"]["extrusionUnit"] == {"uwkid": 9002}
    assert definition["extrusion"]["extrusionExpressionInfo"]["expression"] == "($feature.pob * 3) * 2"
    assert again == {"extrusion": "max", "expression": '("pob" * 3) * 2', "unit": "ft", "offset": 12.0, "altitude": "absolute",
                     "elevation": '("area") * 0.3048', "culling": "back", "material": "flat"}
    assert not notes or all("3D" not in note for note in notes)
    renderer, _, _ = arcgis_import.renderer_from_lyrx(str(tmp_path / "3d.lyrx"), layer)
    assert renderer.symbol().color().name() == "#336699"
    engine.remove_from_layer(layer)
    from owen.simbologia.core import lyrx_export

    assert "layer3DProperties" not in lyrx_export.document_from_layer(layer)[0]["layerDefinitions"][0]


def test_export_lines_and_points(qgis_app, tmp_path):
    from qgis.core import QgsMarkerSymbol, QgsSingleSymbolRenderer

    line = make_layer("LineString")
    definition, _, again = exported(line, tmp_path, {"line_style": "rectangle", "line_width": 4, "line_height": 7, "line_anchor": "top"})
    assert definition["renderer"]["symbol"]["symbol"]["useRealWorldSymbolSizes"] is True
    assert {key: again[key] for key in ("line_style", "line_width", "line_height", "line_anchor", "altitude")} == {
        "line_style": "rectangle", "line_width": 4, "line_height": 7, "line_anchor": "top", "altitude": "ground"}

    point = make_layer("Point")
    point.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({"color": "#12ab34", "outline_color": "#ff0000"})))
    shape = {"shape": "cone", "width": 6, "height": 9, "heading": 30, "tilt": 10, "roll": 5, "anchor_base": False,
             "extrusion": "base", "expression": '"pob"'}
    definition, notes, again = exported(point, tmp_path, shape)
    marker, = definition["renderer"]["symbol"]["symbol"]["symbolLayers"]
    assert marker["tintColor"]["values"][:3] == [0x12, 0xAB, 0x34] and "extrusion" not in definition
    assert {key: again[key] for key in shape} == shape
    assert any("sin comprobar" in note for note in notes)
    definition, _, _ = exported(point, tmp_path, {"shape": "billboard", "extrusion": "base", "expression": '"pob"'})
    layers = definition["renderer"]["symbol"]["symbol"]["symbolLayers"]
    assert layers[0]["billboardMode3D"] == "FaceNearPlane" and definition["extrusion"]["extrusionType"] == "Base"


def test_export_reports_what_is_lost(qgis_app, tmp_path):
    layer = make_layer("Polygon")
    definition, notes, _ = exported(layer, tmp_path, {"extrusion": "base", "expression": 'sqrt("pob")', "material": "glossy", "altitude": "relative"})
    assert "extrusion" not in definition
    for text in ("extrusión omitida", "material 3D", "Relativa al suelo"):
        assert any(text in note for note in notes), text
