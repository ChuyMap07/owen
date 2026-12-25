"""Herramientas de cartografía: máscaras, refinamiento y generalización (proveedor de Procesos)."""

import math

import pytest

from conftest import HAS_QGIS

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")

CRS = "EPSG:32614"


@pytest.fixture(scope="module")
def provider(qgis_app):
    from qgis.analysis import QgsNativeAlgorithms
    from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsProject

    from owen.simbologia.carto.provider import CartographyProvider

    registry = QgsApplication.processingRegistry()
    if registry.providerById("native") is None:
        registry.addProvider(QgsNativeAlgorithms(registry))
    ours = CartographyProvider()
    assert registry.addProvider(ours)
    QgsProject.instance().setCrs(QgsCoordinateReferenceSystem(CRS))
    yield ours
    QgsProject.instance().removeAllMapLayers()
    registry.removeProvider(ours)


def layer_of(kind, shapes, fields="nombre:string", rows=None, name="capa"):
    from qgis.core import QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer

    uri = f"{kind}?crs={CRS}" + "".join(f"&field={f}" for f in fields.split(",") if f)
    layer = QgsVectorLayer(uri, name, "memory")
    for number, wkt in enumerate(shapes):
        feature = QgsFeature(layer.fields())
        feature.setAttributes(list(rows[number]) if rows else [f"n{number}"])
        feature.setGeometry(QgsGeometry.fromWkt(wkt))
        assert layer.dataProvider().addFeature(feature)
    layer.updateExtents()
    QgsProject.instance().addMapLayer(layer)
    return layer


def run(name, wanted=("OUTPUT",), **parameters):
    """Ejecuta el algoritmo y devuelve las entidades de cada salida pedida."""
    from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback, QgsProcessingUtils, QgsProject

    context, feedback = QgsProcessingContext(), QgsProcessingFeedback(False)
    context.setProject(QgsProject.instance())
    algorithm = QgsApplication.processingRegistry().createAlgorithmById(f"simbologia_avanzada:{name}")
    for output in wanted:
        parameters[output] = "memory:"
    ok, message = algorithm.checkParameterValues(parameters, context)
    assert ok, message
    results, ok = algorithm.run(parameters, context, feedback)
    if not ok:
        raise RuntimeError(feedback.textLog())
    found = []
    for output in wanted:
        layer = QgsProcessingUtils.mapLayerFromString(results[output], context)
        found.append(list(layer.getFeatures()))
    return found[0] if len(found) == 1 else found


def use_symbol(layer, symbol):
    from qgis.core import QgsSingleSymbolRenderer

    layer.setRenderer(QgsSingleSymbolRenderer(symbol))


def line_symbol(width, **more):
    from qgis.core import QgsLineSymbol

    return QgsLineSymbol.createSimple({"line_width": str(width), "line_width_unit": "MM", "capstyle": "flat", **more})


def marker_symbol(name, size, **more):
    from qgis.core import QgsMarkerSymbol

    return QgsMarkerSymbol.createSimple({"name": name, "size": str(size), "size_unit": "MM", "outline_style": "no", **more})


def coordinates(geometry):
    return {(round(v.x(), 6), round(v.y(), 6)) for v in geometry.vertices()}


# -- proveedor -------------------------------------------------------------------------------

def test_every_tool_loads_with_spanish_texts(provider):
    from owen.simbologia.carto.provider import ALGORITHMS

    assert len(provider.algorithms()) == len(ALGORITHMS)
    for algorithm in provider.algorithms():
        assert algorithm.group() and algorithm.shortHelpString() and algorithm.outputDefinitions()


# -- máscaras ----------------------------------------------------------------------------------

def test_outline_mask_of_a_line_has_the_drawn_width(provider):
    # 1:10 000 → 1 mm = 10 m. Línea de 2 mm (20 m) y margen de 1 mm (10 m) por lado: 40 m de ancho.
    layer = layer_of("LineString", ["LINESTRING(500000 2000000, 500300 2000000)"])
    use_symbol(layer, line_symbol(2))
    mask, = run("mascaras_contorno_entidades", INPUT=layer, SCALE=10000, MARGIN=1, MARGIN_UNITS=1, KIND=3)
    box = mask.geometry().boundingBox()
    assert box.height() == pytest.approx(40, abs=0.01) and box.width() == pytest.approx(320, abs=0.01)
    assert mask["FID_origen"] == 1


def test_outline_mask_follows_any_marker(provider):
    layer = layer_of("Point", ["POINT(500000 2000000)"])
    use_symbol(layer, marker_symbol("triangle", 6))
    common = {"INPUT": layer, "SCALE": 10000, "MARGIN": 0, "ATTRIBUTES": 2}
    areas = [run("mascaras_contorno_entidades", KIND=kind, **common)[0].geometry().area() for kind in range(4)]
    side = 60.0  # 6 mm a 1:10 000
    assert areas[0] == pytest.approx(side * side, rel=0.05)
    for area in areas[1:]:
        assert area == pytest.approx(side * side / 2, rel=0.05)


@pytest.mark.parametrize("offset", [3, -3])
def test_footprint_covers_what_qgis_draws(provider, offset):
    """Se compara la forma calculada con los píxeles que dibuja QGIS (así se comprueba el signo del desplazamiento)."""
    from qgis.core import QgsGeometry, QgsMapRendererSequentialJob, QgsMapSettings, QgsPointXY, QgsProject, QgsRectangle
    from qgis.PyQt.QtCore import QSize, Qt

    from owen.simbologia.carto.footprint import DPI, Footprints

    layer = layer_of("LineString", ["LINESTRING(500050 2000050, 500150 2000050, 500150 2000150)"])
    use_symbol(layer, line_symbol(2, offset=str(offset), offset_unit="MM", line_color="255,0,0"))
    settings = QgsMapSettings()
    settings.setLayers([layer])
    settings.setDestinationCrs(layer.crs())
    settings.setOutputDpi(DPI)
    settings.setOutputSize(QSize(236, 236))  # 20 mm a 300 ppp: 200 m a 1:10 000
    settings.setExtent(QgsRectangle(500000, 2000000, 500200, 2000200))
    settings.setBackgroundColor(Qt.GlobalColor.white)
    job = QgsMapRendererSequentialJob(settings)
    job.start()
    job.waitForFinished()
    image = job.renderedImage()
    with Footprints(layer, settings.scale(), layer.crs(), QgsProject.instance()) as symbols:
        shape = symbols.shape(symbols.project(next(layer.getFeatures())))
    to_map = settings.mapToPixel()
    different = 0
    for column in range(0, 236, 4):
        for row in range(0, 236, 4):
            point = to_map.toMapCoordinates(column, row)
            half = to_map.mapUnitsPerPixel() / 2
            inside = shape.contains(QgsGeometry.fromPointXY(QgsPointXY(point.x() + half, point.y() - half)))
            different += inside != (image.pixelColor(column, row).green() < 128)
    assert shape.area() > 1000 and different <= 5


def test_intersecting_masks_only_where_symbols_overlap(provider):
    labels = layer_of("Point", ["POINT(500100 2000000)", "POINT(500100 2000500)"], name="puntos")
    lines = layer_of("LineString", ["LINESTRING(500000 2000000, 500300 2000000)"], name="curvas")
    use_symbol(labels, marker_symbol("square", 4))
    use_symbol(lines, line_symbol(1))
    masks = run("mascaras_interseccion_capas", MASKING=labels, MASKED=lines, SCALE=10000, MARGIN=1, MARGIN_UNITS=1, KIND=0,
                ATTRIBUTES=2)
    assert len(masks) == 1
    box = masks[0].geometry().boundingBox()
    # Cuadro de 40 m + 10 de margen por lado; línea de 10 m + 10 por lado.
    assert box.width() == pytest.approx(60, abs=2) and box.height() == pytest.approx(30, abs=0.1)
    assert masks[0].attributes() == [1, 1, "n0", "n0"]


def test_label_masks_cover_a_rotated_label(provider):
    from qgis.core import QgsGeometry, QgsPalLayerSettings, QgsVectorLayerSimpleLabeling, QgsPointXY
    from owen.simbologia.carto.alg_masks import label_box

    layer = layer_of("LineString", ["LINESTRING(500000 2000000, 500400 2000400)"], name="cotas")
    settings = QgsPalLayerSettings()
    settings.fieldName = "nombre"
    settings.placement = QgsPalLayerSettings.Placement.Line
    line_settings = settings.lineSettings()
    from qgis.core import Qgis, QgsLabeling

    flags = getattr(Qgis, "LabelLinePlacementFlag", None) or QgsLabeling.LinePlacementFlag
    line_settings.setPlacementFlags(flags.OnLine)
    settings.setLineSettings(line_settings)
    layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
    layer.setLabelsEnabled(True)
    masks = run("mascaras_etiquetas", INPUT=layer, SCALE=10000, MARGIN=0,
                EXTENT=f"499900,500500,1999900,2000500 [{CRS}]")
    assert len(masks) == 1 and masks[0]["texto"] == "n0" and masks[0]["FID_origen"] == 1
    # Etiqueta sobre una línea a 45°: el rectángulo queda centrado en la línea y paralelo a ella.
    box = masks[0].geometry()
    line = QgsGeometry.fromWkt("LINESTRING(500000 2000000, 500400 2000400)")
    assert line.distance(box.centroid()) < 0.1 * math.sqrt(box.area())
    ring = box.asPolygon()[0]
    assert abs(abs(ring[0].azimuth(ring[1])) % 90 - 45) < 0.5
    turned = label_box(0, 0, 10, 2, 90, 0)
    assert turned.distance(QgsGeometry.fromPointXY(QgsPointXY(1, -9))) == 0


# -- puentes ------------------------------------------------------------------------------------

def roads():
    layer = layer_of("LineString", ["LINESTRING(500000 2000000, 500400 2000000)",
                                    "LINESTRING(500200 1999800, 500200 2000200)",
                                    "LINESTRING(500400 2000000, 500400 2000300)"],
                     "nivel:integer,clave:string", [(1, "a"), (0, "b"), (0, "c")])
    use_symbol(layer, line_symbol(2))
    return layer


def test_overpass_mask_parapets_and_relation(provider):
    layer = roads()
    masks, relation, parapets = run(
        "crear_puente", ("OUTPUT", "RELATION", "DECORATION"), ABOVE=layer, BELOW=layer, EXPRESSION='"nivel" = 1', SCALE=10000,
        ALONG=1, ACROSS=0.5, MARGIN_UNITS=1, WING_TYPE=0, WING_LENGTH=1, KEY="clave")
    # La tercera línea solo toca el extremo de la primera: se conecta, no se cruza.
    assert len(masks) == 1
    box = masks[0].geometry().boundingBox()
    assert box.width() == pytest.approx(2 * (10 + 10)) and box.height() == pytest.approx(2 * (10 + 5))
    assert [f.attributes() for f in relation] == [[1, "b"]]
    assert len(parapets) == 2
    for parapet in parapets:
        points = parapet.geometry().asPolyline()
        assert len(points) == 4
        assert abs(points[1].y() - 2000000) == pytest.approx(15)
        # Aletones de 10 m a 45°, hacia fuera del puente.
        assert abs(points[0].y() - 2000000) == pytest.approx(15 + 10 / math.sqrt(2), abs=0.01)
        assert abs(points[0].x() - 500200) == pytest.approx(20 + 10 / math.sqrt(2), abs=0.01)


def test_underpass_filters_the_lower_line_and_needs_an_expression(provider):
    layer = roads()
    common = {"ABOVE": layer, "BELOW": layer, "SCALE": 10000}
    masks, _relation = run("crear_tunel", ("OUTPUT", "RELATION"), EXPRESSION='"clave" = \'b\'', WING_TYPE=2, **common)
    assert [m["FID_inferior"] for m in masks] == [2]
    with pytest.raises(RuntimeError, match="son la misma"):
        run("crear_puente", ("OUTPUT", "RELATION"), **common)


def test_overpass_works_with_the_masking_of_the_panel(provider):
    """La tabla sirve tal cual para el enmascaramiento por entidad del panel."""
    from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback, QgsProject

    from owen.simbologia.core import masking

    layer, project = roads(), QgsProject.instance()
    context = QgsProcessingContext()
    context.setProject(project)
    algorithm = QgsApplication.processingRegistry().createAlgorithmById("simbologia_avanzada:crear_puente")
    results, ok = algorithm.run({"ABOVE": layer, "BELOW": layer, "EXPRESSION": '"nivel" = 1', "SCALE": 10000, "KEY": "clave",
                                 "OUTPUT": "memory:", "RELATION": "memory:"}, context, QgsProcessingFeedback(False))
    assert ok
    masks, table = (project.addMapLayer(context.takeResultLayer(results[k])) for k in ("OUTPUT", "RELATION"))
    masking.validate(layer, {"enabled": True, "sources": [masks.id()], "relation": {
        "type": "table", "field": "clave", "mask_field": "mascara_id", "table": table.id(),
        "table_field": "clave_inferior", "table_mask_field": "mascara_id"}})


# -- dispersar y ángulo -----------------------------------------------------------------------------

@pytest.mark.parametrize("pattern", range(10))
def test_disperse_separates_every_pattern(provider, pattern):
    shapes = ["POINT(500000 2000000)"] * 4 + [f"POINT({500000 + 3 * i} {2000000 + 5 * (i % 3)})" for i in range(1, 7)]
    layer = layer_of("Point", shapes + ["POINT(501000 2000000)"])
    use_symbol(layer, marker_symbol("circle", 3))
    moved = run("dispersar_marcadores", INPUT=layer, SCALE=10000, SPACING=1, SPACING_UNITS=1, PATTERN=pattern)
    points = [f.geometry().asPoint() for f in moved]
    assert [f["nombre"] for f in moved] == [f"n{i}" for i in range(11)]
    assert (points[10].x(), points[10].y()) == (501000, 2000000)  # el que estaba solo no se mueve
    for i in range(10):
        for j in range(i):
            gap = max(abs(points[i].x() - points[j].x()), abs(points[i].y() - points[j].y()))
            # 3 mm + 1 mm, menos el redondeo a píxeles. En anillos y cruces ArcGIS Pro mide en línea recta.
            if pattern not in (3, 5, 6, 7):
                assert gap >= 40 - 1.0
            else:
                assert points[i].distance(points[j]) >= 35
    center = sum(p.x() for p in points[:10]) / 10, sum(p.y() for p in points[:10]) / 10
    if pattern in (0, 1, 8, 9):
        expected = 500000 + 3 * 21 / 10, 2000000 + 5 * 6 / 10
        assert center == pytest.approx(expected, abs=0.5)


@pytest.mark.parametrize("method, expected", [(0, -30), (1, 120), (2, 30)])
def test_main_angle_is_perpendicular_to_the_long_side(provider, method, expected):
    from qgis.core import QgsGeometry, QgsPointXY

    shape = QgsGeometry.fromWkt("POLYGON((0 0, 40 0, 40 10, 25 10, 25 14, 0 14, 0 0))")
    shape.rotate(-30, QgsPointXY(0, 0))  # 30° contra el reloj
    layer = layer_of("Polygon", [shape.asWkt()])
    feature, = run("angulo_principal_poligono", INPUT=layer, FIELD="giro", METHOD=method)
    assert feature["giro"] == pytest.approx(expected, abs=0.01)


# -- simplificar y suavizar ------------------------------------------------------------------------------

def wavy(x0, x1, y, size, count=60):
    return [(x0 + (x1 - x0) * i / count, y + size * math.sin(i * 1.3) + size * 4 * math.sin(i / 9)) for i in range(count + 1)]


def neighbours():
    """Dos polígonos que comparten un borde ondulado."""
    middle = [(500000 + x, 2000000 + y) for x, y in wavy(0, 600, 300, 3)]
    middle[0], middle[-1] = (500000, 2000300), (500600, 2000300)

    def wkt(points):
        return "POLYGON((" + ", ".join(f"{x} {y}" for x, y in points + points[:1]) + "))"

    return [wkt([(500000, 2000000), (500600, 2000000)] + middle[::-1]),
            wkt(middle + [(500600, 2000600), (500000, 2000600)])]


@pytest.mark.parametrize("algorithm, tolerance", [(0, 12), (1, 30), (2, 25), (3, 12)])
def test_simplify_keeps_shared_borders(provider, algorithm, tolerance):
    layer = layer_of("Polygon", neighbours())
    before = [f.geometry().constGet().nCoordinates() for f in layer.getFeatures()]
    first, second = run("simplificar", INPUT=layer, ALGORITHM=algorithm, TOLERANCE=tolerance, ERRORS=2)
    assert first["error_simplificar"] == 0 and first["tol_max"] == tolerance
    assert first.geometry().constGet().nCoordinates() < 0.7 * before[0]
    both = first.geometry().combine(second.geometry())
    assert both.area() == pytest.approx(600 * 600, rel=1e-9)
    assert first.geometry().intersection(second.geometry()).area() == pytest.approx(0, abs=1e-6)


@pytest.mark.parametrize("algorithm", range(2))
def test_smooth_keeps_shared_borders_and_nodes(provider, algorithm):
    layer = layer_of("Polygon", neighbours())
    first, second = run("suavizar", INPUT=layer, ALGORITHM=algorithm, TOLERANCE=60)
    for feature in (first, second):
        assert feature.geometry().isGeosValid()
        assert {(500000, 2000300), (500600, 2000300)} <= coordinates(feature.geometry())
    assert first.geometry().intersection(second.geometry()).area() == pytest.approx(0, abs=1e-6)


def test_smooth_algorithms(provider):
    from qgis.core import QgsGeometry, QgsPointXY

    corner = QgsPointXY(500100, 2000000)
    layer = layer_of("LineString", ["LINESTRING(500000 2000000, 500100 2000000, 500100 2000100)"])
    paek, = run("suavizar", INPUT=layer, ALGORITHM=0, TOLERANCE=50)
    bezier, = run("suavizar", INPUT=layer, ALGORITHM=1)
    distance = QgsGeometry.fromPointXY(corner).distance
    assert 1 < distance(paek.geometry()) < 15  # PAEK no pasa por el vértice; Bézier sí
    assert distance(bezier.geometry()) < 1e-6
    ends = {(500000, 2000000), (500100, 2000100)}
    assert ends <= coordinates(paek.geometry()) and ends <= coordinates(bezier.geometry())


def test_paek_keeps_straight_lines_and_circles(provider):
    from owen.simbologia.carto.generalize import paek

    assert [c for point in paek([(0, 0), (3, 0), (10, 0)], False, 4) for c in point] == pytest.approx([0, 0, 10, 0])
    circle = [(100 * math.cos(k * math.pi / 60), 100 * math.sin(k * math.pi / 60)) for k in range(120)]
    smooth = paek(circle + circle[:1], True, 60)
    assert smooth[0] == smooth[-1]
    assert all(math.hypot(x, y) == pytest.approx(100, abs=0.7) for x, y in smooth)


def test_simplify_flags_and_resolves_barriers(provider):
    # Al quitar el pico de 8 m, la línea recta cruzaría el punto de barrera que hoy rodea.
    layer = layer_of("LineString", ["LINESTRING(500000 2000000, 500050 2000008, 500100 2000000)"])
    barrier = layer_of("LineString", ["LINESTRING(500050 1999990, 500050 2000005)"])
    common = {"INPUT": layer, "TOLERANCE": 10, "BARRIERS": [barrier]}
    flagged, = run("simplificar", ERRORS=1, **common)
    assert flagged["error_simplificar"] == 1 and flagged.geometry().constGet().nCoordinates() == 2
    fixed, = run("simplificar", ERRORS=2, **common)
    assert fixed["error_simplificar"] == 0 and fixed.geometry().constGet().nCoordinates() == 3
    assert fixed["tol_max"] < 10


def test_simplify_never_loses_small_polygons(provider):
    layer = layer_of("Polygon", ["POLYGON((0 0, 1 0, 1 1, 0.5 1.1, 0 1, 0 0))"])
    for algorithm in range(4):
        feature, = run("simplificar", INPUT=layer, ALGORITHM=algorithm, TOLERANCE=1000)
        assert feature.geometry().area() > 0.3


# -- agregar ------------------------------------------------------------------------------------------

def square(x, y, size=20):
    return f"POLYGON(({x} {y}, {x + size} {y}, {x + size} {y + size}, {x} {y + size}, {x} {y}))"


@pytest.mark.parametrize("orthogonal", [False, True])
def test_aggregate_polygons(provider, orthogonal):
    shapes = [square(0, 0), square(25, 0), square(100, 0),
              # Una sola entidad en forma de U: su hueco de 5 m no se rellena.
              "POLYGON((200 0, 225 0, 225 20, 215 20, 215 5, 210 5, 210 20, 200 20, 200 0))"]
    layer = layer_of("Polygon", shapes)
    result, table = run("agregar_poligonos", ("OUTPUT", "TABLE"), INPUT=layer, DISTANCE=10, ORTHOGONAL=orthogonal)
    areas = sorted(f.geometry().area() for f in result)
    # Sin forma ortogonal, los extremos del puente quedan un poco cóncavos.
    assert areas == pytest.approx([400, 425, 900], rel=1e-3 if orthogonal else 6e-3)
    joined = max(result, key=lambda f: f.geometry().area())
    assert sorted(f["FID_origen"] for f in table if f["id_salida"] == joined["id_salida"]) == [1, 2]
    if orthogonal:
        assert joined.geometry().constGet().nCoordinates() <= 9


def test_aggregate_polygons_respects_field_barrier_and_minimum(provider):
    layer = layer_of("Polygon", [square(0, 0), square(25, 0), square(50, 0), square(300, 0, 5)], "uso:string",
                     [("a",), ("a",), ("b",), ("b",)])
    result = run("agregar_poligonos", INPUT=layer, DISTANCE=10, FIELD="uso", MIN_AREA=100, ORTHOGONAL=True)
    assert sorted((f["uso"], round(f.geometry().area())) for f in result) == [("a", 900), ("b", 400)]
    wall = layer_of("LineString", ["LINESTRING(22 -50, 22 50)"])
    result = run("agregar_poligonos", INPUT=layer, DISTANCE=10, BARRIERS=[wall], MIN_AREA=100, ORTHOGONAL=True)
    assert sorted(round(f.geometry().area()) for f in result) == [400, 900]


def test_aggregate_points(provider):
    shapes = ["POINT(0 0)", "POINT(10 0)", "POINT(10 10)", "POINT(0 10)", "POINT(100 0)", "POINT(105 0)"]
    layer = layer_of("Point", shapes)
    result, table = run("agregar_puntos", ("OUTPUT", "TABLE"), INPUT=layer, DISTANCE=15)
    assert [(round(f.geometry().area()), f["puntos"]) for f in result] == [(100, 4)]
    assert sorted(f["FID_origen"] for f in table) == [1, 2, 3, 4]


# -- colapsar -------------------------------------------------------------------------------------------

def test_collapse_river_to_centerline(provider):
    layer = layer_of("Polygon", ["POLYGON((0 0, 200 0, 200 20, 0 20, 0 0))"])
    line, = run("colapsar_poligono_agua", INPUT=layer)
    points = line.geometry().asPolyline()
    assert line.geometry().length() == pytest.approx(200, abs=2)
    assert all(p.y() == pytest.approx(10, abs=0.5) for p in points)
    assert line["colapsado"] == 1 and line["ancho_prom"] == pytest.approx(20, rel=0.06)


def test_collapse_connects_streams_and_merges(provider):
    from qgis.core import QgsGeometry

    layer = layer_of("Polygon", ["POLYGON((0 0, 100 0, 100 20, 0 20, 0 0))", "POLYGON((100 0, 200 0, 200 20, 100 20, 100 0))"])
    streams = layer_of("LineString", ["LINESTRING(-50 5, 0 5)", "LINESTRING(120 80, 120 20)"])
    lines = run("colapsar_poligono_agua", INPUT=layer, CONNECTING=streams)
    network = QgsGeometry.unaryUnion([f.geometry() for f in lines])
    for x, y in ((0, 5), (120, 20)):
        assert network.distance(QgsGeometry.fromWkt(f"POINT({x} {y})")) < 1e-6
    assert len(network.mergeLines().asGeometryCollection()) == 3  # dos tramos del río y un afluente


def test_collapse_only_narrow_parts(provider):
    # Río de 10 m de ancho que se abre en un lago de 100 × 100 m.
    river = "POLYGON((0 45, 200 45, 200 0, 300 0, 300 100, 200 100, 200 55, 0 55, 0 45))"
    layer = layer_of("Polygon", [river])
    lines, kept = run("colapsar_poligono_agua", ("OUTPUT", "POLYGONS"), INPUT=layer, WIDTH=30)
    assert len(kept) == 1 and kept[0].geometry().area() == pytest.approx(10000, rel=0.02)
    narrow = [f for f in lines if f["colapsado"] == 1]
    assert sum(f.geometry().length() for f in narrow) == pytest.approx(200, abs=5)
    assert all(f["ancho_max"] < 30 for f in narrow)


def test_collapse_does_not_break_at_a_narrow_place(provider):
    # Un reloj de arena: 40 m en los extremos y 0.5 m en medio.
    layer = layer_of("Polygon", ["POLYGON((0 0, 300 19.75, 600 0, 600 40, 300 20.25, 0 40, 0 0))"])
    line, = run("colapsar_poligono_agua", INPUT=layer)
    assert line.geometry().length() == pytest.approx(600, abs=5)


def test_collapse_dual_lines(provider):
    layer = layer_of("LineString", ["LINESTRING(0 0, 200 0)", "LINESTRING(0 10, 200 10)", "LINESTRING(0 100, 200 100)"])
    lines = run("colapsar_lineas_dobles", INPUT=layer, MAX_WIDTH=15)
    centers = [f for f in lines if f["tipo"] == 1]
    assert len(centers) == 1
    assert centers[0].geometry().length() == pytest.approx(200, abs=5)
    assert all(p.y() == pytest.approx(5, abs=0.2) for p in centers[0].geometry().asPolyline())
    assert {centers[0]["FID_izquierda"], centers[0]["FID_derecha"]} == {1, 2}
    alone = [f for f in lines if f["tipo"] == 2]
    assert len(alone) == 1 and alone[0].geometry().length() == pytest.approx(200, abs=1)


def test_collapse_dual_lines_at_a_crossing(provider):
    # Cuatro esquinas de dos calles de 10 m que se cruzan en (0, 0).
    corners = [f"LINESTRING({sx * 200} {sy * 5}, {sx * 5} {sy * 5}, {sx * 5} {sy * 200})" for sx in (1, -1) for sy in (1, -1)]
    lines = run("colapsar_lineas_dobles", INPUT=layer_of("LineString", corners), MAX_WIDTH=15)
    from qgis.core import QgsGeometry

    network = QgsGeometry.unaryUnion([f.geometry() for f in lines])
    assert {f["tipo"] for f in lines} == {1}
    assert network.length() == pytest.approx(800, abs=15)
    assert network.distance(QgsGeometry.fromWkt("POINT(0 0)")) < 0.5


# -- menú ------------------------------------------------------------------------------------------------

def test_menu_lists_every_tool(provider):
    from qgis.PyQt.QtWidgets import QMenu

    from owen.simbologia.carto.provider import ALGORITHMS, fill_menu

    opened = []
    menu = fill_menu(QMenu(), opened.append)
    actions = [action for group in menu.actions() for action in group.menu().actions()]
    assert len(menu.actions()) == 6 and len(actions) == len(ALGORITHMS)
    actions[0].trigger()
    assert opened == ["simbologia_avanzada:mascaras_contorno_entidades"]
