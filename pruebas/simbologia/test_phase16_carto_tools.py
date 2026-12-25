"""Fase 16: conflictos, cartograma y anotación desde la Caja de herramientas."""

import pytest

from conftest import HAS_QGIS
from test_phase16_annotation import labelled
from test_phase16_cartogram import squares
from test_phase16_cartography import provider  # noqa: F401
from test_phase16_graphic_conflicts import circle, layer_of, line

pytestmark = pytest.mark.skipif(not HAS_QGIS, reason="QGIS no está instalado")


def run(name, **parameters):
    from qgis.core import QgsApplication, QgsProcessingContext, QgsProcessingFeedback, QgsProcessingUtils, QgsProject

    context, feedback = QgsProcessingContext(), QgsProcessingFeedback(False)
    context.setProject(QgsProject.instance())
    algorithm = QgsApplication.processingRegistry().createAlgorithmById(f"simbologia_avanzada:{name}")
    ok, message = algorithm.checkParameterValues(parameters, context)
    assert ok, message
    results, ok = algorithm.run(parameters, context, feedback)
    assert ok, feedback.textLog()
    output = results.get("OUTPUT")
    return (context.takeResultLayer(output) if output else results), feedback.textLog()


@pytest.fixture
def project(provider):  # noqa: F811
    from qgis.core import QgsCoordinateReferenceSystem, QgsProject

    project = QgsProject.instance()
    before = project.crs()
    project.removeAllMapLayers()
    project.setCrs(QgsCoordinateReferenceSystem("EPSG:6372"))
    yield project
    project.removeAllMapLayers()
    project.setCrs(before)


def test_conflicts_between_layers(project):
    points = layer_of("Point", ["POINT(50 12)", "POINT(50 300)"], circle(2), "pozos")
    roads = layer_of("LineString", ["LINESTRING(0 0, 100 0)"], line(1), "caminos")
    project.addMapLayers([points, roads])
    result, _ = run("detectar_conflictos", INPUT=points, CONFLICT=roads, SCALE=10000, OUTPUT="memory:")
    assert [f.name() for f in result.fields()] == ["FID_pozos", "FID_caminos"]
    assert [f.attributes() for f in result.getFeatures()] == [[1, 1]]
    same, _ = run("detectar_conflictos", INPUT=points, SCALE=10000, OUTPUT="memory:")
    assert [f.name() for f in same.fields()] == ["FID_pozos", "FID_pozos_1"] and same.featureCount() == 0


def test_cartogram_keeps_fields_and_symbols(project):
    from qgis.core import QgsCategorizedSymbolRenderer

    layer = squares([[1, 4], [2, 0]])
    layer.setRenderer(QgsCategorizedSymbolRenderer("nombre", []))
    project.addMapLayer(layer)
    result, log = run("cartograma_contiguo", INPUT=layer, FIELD="pob", OUTPUT="memory:")
    assert result.renderer().type() == "categorizedSymbol"
    rows = {f["nombre"]: f for f in result.getFeatures()}
    assert set(rows) == {"0-0", "0-1", "1-0"} and "omitieron 1" in log
    assert rows["0-1"].geometry().area() / rows["0-0"].geometry().area() == pytest.approx(4, rel=0.03)
    assert abs(rows["0-0"]["error_pct"]) <= 1 and rows["0-0"]["pob"] == 1


def test_annotation_is_added_to_the_project(project):
    from qgis.core import QgsAnnotationLayer

    layer = labelled("Point", [("Uno", 1, "POINT(300 500)"), ("Dos", 1, "POINT(700 500)")])
    project.addMapLayer(layer)
    results, _ = run("etiquetas_a_anotacion", EXTENT="0,1000,0,1000 [EPSG:6372]", SCALE=10000, TURN_OFF=True)
    assert results["COUNT"] == 2 and not layer.labelsEnabled()
    added = [item for item in project.mapLayers().values() if isinstance(item, QgsAnnotationLayer)]
    assert [item.name() for item in added] == ["lugares anotación"]
    assert sorted(item.text() for item in added[0].items().values()) == ["Dos", "Uno"]
