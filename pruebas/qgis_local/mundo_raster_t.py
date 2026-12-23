"""Recortes con cuatro bandas y mosaicos locales en lugar de tráfico de red."""
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from osgeo import gdal, osr
from qgis.core import QgsApplication, QgsProject, QgsFeature, QgsGeometry, QgsVectorLayer, Qgis
from owen.tools import global_raster_tools as tools, source_tools
from owen.tools.registry import ToolRegistry


def test(folder):
    gdal.UseExceptions()
    project = QgsProject.instance()
    project.writeEntry("owen", "output_folder", folder)
    reg = ToolRegistry()
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "zona", "memory")
    f = QgsFeature(layer.fields())
    f.setGeometry(QgsGeometry.fromWkt("POLYGON((-99.2 19.3,-99.19 19.3,-99.19 19.31,-99.2 19.3))"))
    layer.dataProvider().addFeature(f)
    layer.updateExtents()
    tools.register(SimpleNamespace(registry=reg, resolve_layer=lambda k: layer,
                                   mark_result=lambda _: None, _push_undo=lambda *_: None))
    path = str(Path(folder)/"cog.tif")
    ds = gdal.GetDriverByName("GTiff").Create(path, 250, 250, 1, gdal.GDT_Byte)
    src = osr.SpatialReference()
    src.ImportFromEPSG(4326)
    ds.SetProjection(src.ExportToWkt())
    ds.SetGeoTransform((-99.205, .0001, 0, 19.315, 0, -.0001))
    import numpy as np
    arr = np.full((250,250), 10, dtype="uint8")
    arr[:,100:] = 20
    ds.GetRasterBand(1).WriteArray(arr)
    ds = None
    with patch.object(tools, "_remote", return_value=path), patch.object(
            tools.data, "scene", return_value=(1, "S2A_20250105", [["a","b","c","d"]])), patch.object(
                source_tools, "_in_thread", side_effect=lambda fn: fn()), patch.object(
                    source_tools, "ask_download_dir", return_value=folder):
        for key in tools.data.SOURCES:
            args = dict(area="zona")
            if key == "sentinel2":
                args.update(start="2025-01-01")
            result = reg.execute("download_"+key, args)
            ds = gdal.Open(result["paths"][0])
            assert "Mundo_Raster" in result["paths"][0], result["paths"][0]
            assert ds.GetSpatialRef().GetAuthorityCode(None) == "32614"
            assert ds.RasterCount == (4 if key == "sentinel2" else 1)
            assert ds.GetRasterBand(1).ReadAsArray()[0,0] == ds.GetRasterBand(1).GetNoDataValue()
            if key == "worldcover":
                assert "ha" in result["message"] and "Árboles" in result["message"]
            if key == "copernicus_dem":
                assert len(result["paths"]) == 2
            print("OK", Qgis.QGIS_VERSION, key, ds.RasterXSize, ds.RasterYSize)
            ds = None


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
