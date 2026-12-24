"""Fase 17: resolver conflictos y propagar desplazamientos desde la Caja de herramientas."""

import pytest

from conftest import HAS_QGIS
from test_phase16_carto_tools import project, run  # noqa: F401
from test_phase16_cartogram import squares
from test_phase16_cartography import provider  # noqa: F401
from test_phase16_graphic_conflicts import circle, layer_of, line

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def with_rank(layer, ranks):
    from owen.simbologia.carto.alg_base import make_fields

    layer.dataProvider().addAttributes(make_fields(("rango", "Int")).toList())
    layer.updateFields()
    column = layer.fields().lookupField("rango")
    layer.dataProvider().changeAttributeValues(
        {f.id(): {column: rank} for f, rank in zip(list(layer.getFeatures()), ranks)})
    return layer


def plain_fill():
    from qgis.core import QgsFillSymbol

    return QgsFillSymbol.createSimple({"color": "gray", "outline_style": "no"})


def geometries(layer):
    return [f.geometry() for f in layer.getFeatures()]


def test_roads_then_propagate(project):  # noqa: F811
    from qgis.core import QgsProcessingContext, QgsProcessingFeedback, QgsApplication, QgsProject

    # 1:10 000: 1 mm = 10 unidades; medio ancho 5 y 0.3 mm libres = 13 entre ejes.
    roads = with_rank(layer_of("LineString", ["LINESTRING(0 0, 1000 0)", "LINESTRING(0 6, 1000 6)"], line(1), "caminos"), [1, 2])
    houses = layer_of("Point", ["POINT(500 9)", "POINT(500 900)"], circle(1), "casas")
    project.addMapLayers([roads, houses])
    context = QgsProcessingContext()
    context.setProject(QgsProject.instance())
    algorithm = QgsApplication.processingRegistry().createAlgorithmById("simbologia_avanzada:resolver_caminos")
    feedback = QgsProcessingFeedback(False)
    results, ok = algorithm.run({"INPUT": roads, "HIERARCHY": "rango", "SCALE": 10000, "OUTPUT": "memory:",
                                 "DISPLACEMENT": "memory:"}, context, feedback)
    assert ok, feedback.textLog()
    fixed, moves = (context.takeResultLayer(results[name]) for name in ("OUTPUT", "DISPLACEMENT"))
    first, second = geometries(fixed)
    assert first.equals(geometries(roads)[0]) or first.distance(geometries(roads)[0]) == 0
    assert first.distance(second) == pytest.approx(13, abs=0.5)
    assert fixed.renderer().symbol().width() == 1
    assert [f.name() for f in moves.fields()] == ["FID_camino", "dx", "dy", "distancia"]
    assert max(f["dy"] for f in moves.getFeatures()) == pytest.approx(7, abs=0.5)
    assert geometries(roads)[1].asWkt() in ("LineString (0 6, 1000 6)", "MultiLineString ((0 6, 1000 6))")

    project.addMapLayer(moves)
    result, log = run("propagar_desplazamiento", INPUT=houses, DISPLACEMENT=moves, OUTPUT="memory:")
    near, far = (g.asPoint() for g in geometries(result))
    assert 9 + 0.7 * 7 < near.y() < 9 + 7 and (far.x(), far.y()) == (500, 900) and "1 entidades" in log


def test_roads_need_a_hierarchy(project):  # noqa: F811
    roads = with_rank(layer_of("LineString", ["LINESTRING(0 0, 9 0)"], line(1), "caminos"), [None])
    project.addMapLayer(roads)
    with pytest.raises(AssertionError, match="sin jerarquía"):
        run("resolver_caminos", INPUT=roads, HIERARCHY="rango", SCALE=10000, OUTPUT="memory:")


def test_buildings_hide_and_rotate(project):  # noqa: F811
    roads = layer_of("LineString", ["LINESTRING(0 0, 1000 0)"], line(1), "caminos")
    houses = layer_of("Point", ["POINT(100 9)", "POINT(500 300)"], circle(2), "casas")
    project.addMapLayers([roads, houses])
    result, _ = run("resolver_edificios", INPUT=houses, BARRIERS=[roads], BARRIER_GAP=0, BUILDING_GAP=0.2,
                    SCALE=10000, OUTPUT="memory:")
    assert [f.name() for f in result.fields()][-2:] == ["oculto", "angulo"]
    first, second = geometries(result)
    assert first.asPoint().y() == pytest.approx(15, abs=0.5)  # medio camino (5) + medio símbolo (10)
    assert second.asPoint().y() == pytest.approx(300, abs=0.01)
    assert result.subsetString() == '"oculto" = 0' and "angulo" in result.renderer().symbol().dataDefinedAngle().asExpression()


def test_building_polygons_grow_to_the_minimum(project):  # noqa: F811
    roads = layer_of("LineString", ["LINESTRING(0 -200, 1000 -200)"], line(1), "caminos")
    houses = layer_of("Polygon", ["POLYGON((0 0, 4 0, 4 4, 0 4, 0 0))"], plain_fill(), "casas")
    project.addMapLayers([roads, houses])
    result, _ = run("resolver_edificios", INPUT=houses, BARRIERS=[roads], MIN_SIZE=1, SCALE=10000, OUTPUT="memory:")
    assert geometries(result)[0].boundingBox().width() == pytest.approx(10, abs=0.8)


def test_buildings_need_a_visible_barrier(project):  # noqa: F811
    houses = layer_of("Point", ["POINT(100 9)"], circle(2), "casas")
    empty = layer_of("LineString", [], line(1), "caminos")
    project.addMapLayers([houses, empty])
    with pytest.raises(AssertionError, match="no tienen entidades visibles"):
        run("resolver_edificios", INPUT=houses, BARRIERS=[empty], SCALE=10000, OUTPUT="memory:")


def test_diffusion_from_the_toolbox(project):  # noqa: F811
    layer = squares([[1, 4], [2, 3]])
    project.addMapLayer(layer)
    result, _ = run("cartograma_contiguo", INPUT=layer, FIELD="pob", METHOD=1, OUTPUT="memory:")
    rows = {f["nombre"]: f.geometry().area() for f in result.getFeatures()}
    assert rows["0-1"] / rows["0-0"] == pytest.approx(4, rel=0.05)
