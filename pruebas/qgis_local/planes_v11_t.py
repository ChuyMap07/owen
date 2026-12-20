"""La revisión del buffer se comprueba con Processing y geometría real."""
import json
import os
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer, Qgis
from owen.core import settings, share
from owen.core.agent import CONFIRM, ASK
from owen.tools.qgis_tools import QgisTools
from owen.ui.chat_dock import ChatDock


def test():
    from processing.core.Processing import Processing
    Processing.initialize()
    tools = QgisTools(None)
    project = QgsProject.instance()
    layer = QgsVectorLayer("Point?crs=EPSG:4326", "Pozos", "memory")
    features = []
    for point in ("-98.25 26.08", "-98.29 26.09"):
        f = QgsFeature()
        f.setGeometry(QgsGeometry.fromWkt("POINT(" + point + ")"))
        features.append(f)
    assert layer.dataProvider().addFeatures(features)[0]
    layer.updateExtents()
    project.addMapLayer(layer)
    dock = ChatDock(None, tools, lambda: None)
    dock.agent.start_turn("Crea un buffer de 500 m para Pozos")
    raw = {"tool": "run_processing", "args": {"algorithm": "native:buffer",
           "parameters": {"INPUT": layer.id(), "DISTANCE": 500}}}
    decision = dock.agent.on_model_output(json.dumps(raw))
    assert decision.kind == CONFIRM and decision.steps[0].tool == "buffer_layer", decision.message
    assert len(project.mapLayers()) == 1 and not tools.result_order
    step = decision.steps[0]
    from owen.core import checks, result_review
    expected = result_review.expectation(step, tools)
    output = tools.registry.execute(step.tool, step.args)
    assert not checks.post_check(step, output, tools, tools.result_order, expected), output
    assert output["verification"][0]["sample"] == 2 and expected["count"] == 2
    result = project.mapLayer(tools.result_order[-1])
    assert result.crs().authid() == "EPSG:32614" and result.featureCount() == 2
    assert all(770000 < f.geometry().area() < 790000 for f in result.getFeatures())
    assert layer.crs().authid() == "EPSG:4326" and layer.featureCount() == 2
    raw["args"]["parameters"]["SEGMENTS"] = 60
    assert dock.agent.on_model_output(json.dumps(raw)).kind == ASK
    assert len(project.mapLayers()) == 2
    dock.close()
    print("OK", Qgis.QGIS_VERSION, "zona 14N, radio de 500 m y originales conservados")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    sys.path.insert(0, os.environ.get("OWEN_PLUGINS", ""))
    try:
        with patch.object(settings, "data_dir", return_value=folder), patch.object(
                settings, "mode", return_value=settings.MODE_RULES), patch.object(share, "flush_async"):
            test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
