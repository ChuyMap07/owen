"""Dos escenas sintéticas en la misma cuadrícula de una hectárea."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from osgeo import gdal, osr
from qgis.core import QgsApplication, QgsFeature, QgsGeometry, QgsProject, QgsRasterLayer, QgsVectorLayer, Qgis
from owen.tools import rs_tools
from owen.tools.registry import ToolError, ToolRegistry


def test(folder):
    gdal.UseExceptions()
    project = QgsProject.instance()
    project.writeEntry("owen", "output_folder", folder)
    reg = ToolRegistry()
    q = SimpleNamespace(registry=reg, resolve_layer=lambda k: project.mapLayer(k) or project.mapLayersByName(k)[0],
                        mark_result=lambda _: None, _push_undo=lambda *_: None)
    rs_tools.register(q)
    for date, nir in [("2015", 1500), ("2023", 5000)]:
        path = str(Path(folder) / (date+".tif"))
        ds = gdal.GetDriverByName("GTiff").Create(path, 10, 10, 12, gdal.GDT_UInt16)
        crs = osr.SpatialReference()
        crs.ImportFromEPSG(32614)
        ds.SetProjection(crs.ExportToWkt())
        ds.SetGeoTransform((500000, 10, 0, 2201000, 0, -10))
        import numpy as np
        for i in range(1, 4):
            ds.GetRasterBand(i).WriteArray(np.arange(100, dtype="uint16").reshape(10, 10))
        ds.GetRasterBand(4).Fill(1000)
        ds.GetRasterBand(8).Fill(nir)
        ds = None
        project.addMapLayer(QgsRasterLayer(path, "Sentinel-"+date))
    result = reg.execute("compare_periods", dict(before="Sentinel-2015", after="Sentinel-2023", kind="imagenes"))
    table = project.mapLayersByName(result["layers"][-1])[0]
    assert table.featureCount() == 4 and abs(result["areas_ha"][-1][1]-1) < .01, result
    assert len(result["layers"]) == 3
    print("OK", Qgis.QGIS_VERSION, "dos mapas y tabla de cuatro clases, ganancia de 1 ha")


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
