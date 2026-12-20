"""Serie NDVI sobre GeoTIFF de prueba con escala, NoData y dos bloques."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from osgeo import gdal, osr
from qgis.core import QgsApplication, QgsProject, QgsRasterLayer
from qgis.PyQt.QtCore import Qt

from owen.core import settings, i18n
from owen.tools.qgis_tools import QgisTools
from owen.tools.registry import ToolError
from owen.ui.ndvi_series import SeriesDialog


def test(folder):
    i18n._STATE["lang"] = "es"
    tools = QgisTools(None)
    if hasattr(osr, "UseExceptions"):
        osr.UseExceptions()
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32614)
    layers = []
    for i, delta in enumerate((0, 100, 400, 500)):
        path = str(Path(folder)/("serie%d.tif" % i))
        ds = gdal.GetDriverByName("GTiff").Create(path, 257, 2, 1, gdal.GDT_Int16)
        ds.SetProjection(crs.ExportToWkt())
        ds.SetGeoTransform([400000+(i==3), 10, 0, 2800000, 0, -10])
        band = ds.GetRasterBand(1)
        band.SetScale(0.0001)
        band.SetNoDataValue(-9999)
        data = np.full((2,257), 1000+delta, np.int16)
        data[0,i] = -9999
        band.WriteArray(data)
        band = ds = None
        layer = QgsRasterLayer(path, "NDVI %d" % (i+1))
        tools.project.addMapLayer(layer)
        layers.append(layer.id())
    dialog = SeriesDialog(tools)
    dialog.setAttribute(getattr(Qt, "WidgetAttribute", Qt).WA_DontShowOnScreen)
    dialog.show()
    for i, d in enumerate(("2024-01-01","2024-04-10","2025-02-04")):
        picker, when = dialog.rows[2-i]
        picker.setCurrentIndex(picker.findData(layers[i]))
        when.setText(d)
    QgsApplication.processEvents()
    if os.environ.get("OWEN_CAP"):
        dialog.grab().save(str(Path(os.environ["OWEN_CAP"])/"serie.png"))
    dialog.prepare()
    step = dialog.proposal[0]
    assert step.args["layers"] == layers[:3]
    assert tools.registry.risk_of(step.tool) == "edit"
    info = tools.registry.execute(step.tool, step.args)
    assert info["common"] == 511 and len(info["series"]) == 3, info
    out = tools.project.mapLayer(tools.result_order[-1])
    src = out.source()
    ds = gdal.Open(src)
    vals = ds.ReadAsArray()
    ds = None
    assert np.all(vals[0,:3] == -9999) and np.isclose(vals[1,256], .03652425)
    assert np.isclose(info["series"][2]["mean"], .14)
    for ids in ([layers[0], layers[1], layers[3]], [layers[0], layers[1], layers[0]]):
        try:
            tools.registry.execute(step.tool, dict(step.args, layers=ids))
            raise AssertionError
        except ToolError:
            pass
    assert len(tools.project.mapLayers()) == 5
    tools.project.clear()
    os.remove(src)
    print("OK NDVI, escala, cronología, NoData, desplazamiento y pendiente anual")


with TemporaryDirectory() as tmp:
    app = QgsApplication([], True, tmp)
    app.initQgis()
    try:
        with patch.object(settings, "data_dir", return_value=tmp):
            test(tmp)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
