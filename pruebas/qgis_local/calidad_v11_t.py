"""Comprobaciones de salidas reales sin cargar el perfil del usuario."""
import json
import os
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from osgeo import gdal, osr
from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsVectorLayer, QgsRasterLayer, Qgis
from qgis.PyQt.QtCore import Qt

from owen.core import checks, result_review as review, settings, share, i18n
from owen.core.schema import Step
from owen.tools.qgis_tools import QgisTools
from owen.ui.chat_dock import ChatDock


def raster(folder, name, cells):
    path = str(folder/(name+".tif"))
    if hasattr(osr, "UseExceptions"):
        osr.UseExceptions()
    src = osr.SpatialReference()
    src.ImportFromEPSG(32614)
    data = gdal.GetDriverByName("GTiff").Create(path, 2, 2, 1, gdal.GDT_Float32)
    data.SetGeoTransform([500000, 10, 0, 2890100, 0, -10])
    data.SetProjection(src.ExportToWkt())
    band = data.GetRasterBand(1)
    band.SetNoDataValue(-9999)
    band.WriteRaster(0, 0, 2, 2, struct.pack("4f", *cells))
    band = data = None
    layer = QgsRasterLayer(path, name)
    assert layer.isValid()
    return layer


def test(folder):
    i18n._STATE["lang"] = "es"
    project = QgsProject.instance()
    tools = QgisTools(SimpleNamespace(activeLayer=lambda: vector))
    vector = QgsVectorLayer("Polygon?crs=EPSG:4326&field=privado:string", "Parcelas", "memory")
    project.addMapLayer(vector)
    assert tools.registry.risk_of("verify_result") == "read"
    assert review.inspect(vector)["warnings"]
    features = []
    for shape in ("POLYGON((0 0,0 2,2 2,2 0,0 0))", "POLYGON((0 0,2 2,0 2,2 0,0 0))", None):
        feat = QgsFeature(vector.fields())
        feat["privado"] = "texto de prueba reservado"
        if shape:
            feat.setGeometry(QgsGeometry.fromWkt(shape))
        features.append(feat)
    assert vector.dataProvider().addFeatures(features)[0]
    vector.updateExtents()
    tools.mark_result(vector)
    report = tools.registry.execute("verify_result", {})
    assert report["counts"]["sample"] == 3, report
    assert report["counts"]["empty"] == report["counts"]["invalid"] == 1, report
    assert report["warnings"] and "reservado" not in json.dumps(report)
    assert vector.featureCount() == 3 and not vector.isEditable()
    table = QgsVectorLayer("None?field=clave:string", "Padrón", "memory")
    assert review.inspect(table)["counts"]["kind"] == "table"
    assert review.expectation(Step("centroids", {"layer": vector.id()}), tools)["count"] == 3
    assert "count" not in review.expectation(Step("buffer_layer", {"layer": vector.id(), "dissolve": True}), tools)
    many = QgsVectorLayer("Point?crs=EPSG:4326", "Parcelas", "memory")
    p = QgsFeature()
    p.setGeometry(QgsGeometry.fromWkt("POINT(-98 25)"))
    assert many.dataProvider().addFeatures([QgsFeature(p) for _ in range(140)])[0]
    many.updateExtents()
    project.addMapLayer(many)
    result = {"layers": ["Parcelas"]}
    step = Step("centroids", {"layer": vector.id()})
    assert not checks.post_check(step, result, tools, [many.id()], {"count": 140}), result
    assert result["verification"][0]["sample"] == review.VECTOR_LIMIT
    assert "recuento" in checks.post_check(step, {}, tools, [many.id()], {"count": 141})
    assert "32614" in checks.post_check(step, {}, tools, [many.id()], {"crs": "EPSG:32614"})
    dem = raster(folder, "Pendiente", [-9999, 0, 90, 120])
    a = review.inspect(dem, {"slope": "degrees"})
    assert a["counts"]["used"] == 3 and a["counts"]["max"] == 120 and a["warnings"], a
    assert "tif" not in json.dumps(a)
    assert not review.inspect(dem, {"slope": "percent"})["warnings"]
    gdal.PushErrorHandler("CPLQuietErrorHandler")  # GDAL avisa de la falta de estadísticas en el ejemplo sin datos
    try:
        empty = review.inspect(raster(folder, "Vacío", [-9999]*4))
    finally:
        gdal.PopErrorHandler()
    assert not empty["counts"]["used"] and empty["warnings"], empty

    dock = ChatDock(tools.iface, tools, lambda: None)
    dock.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dock.resize(420, 640)
    dock.show()
    dock.chat.clear()
    request = "Verifica el último resultado"
    dock.chat.add_user(request)
    dock.agent.start_turn(request)
    with patch.object(dock, "_ask_model") as model:
        dock._run_steps([Step("verify_result", {}), Step("list_layers", {})])
        for _ in range(25):
            QgsApplication.processEvents()
        assert not dock.busy and not model.called
        assert "Muestra de geometrías" in dock.chat.text()
        assert "list_layers" not in dock.chat.text() and "Inválidas" in dock.chat.text(), dock.chat.text()
        if os.environ.get("OWEN_QUALITY_CAPTURE"):
            dock.grab().save(os.environ["OWEN_QUALITY_CAPTURE"])
    dock.close()
    print("OK", Qgis.QGIS_VERSION, "geometrías, recuento, SRC, muestreo, NoData y pausa del chat")


with TemporaryDirectory() as folder:
    app = QgsApplication([], True, folder)
    app.initQgis()
    try:
        with patch.object(settings, "data_dir", return_value=folder), patch.object(
                settings, "mode", return_value=settings.MODE_RULES), patch.object(share, "flush_async"):
            test(Path(folder))
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
