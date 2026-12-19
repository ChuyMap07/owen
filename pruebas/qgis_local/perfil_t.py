"""MDE sintético, una traza y un observador. No abre el perfil de QGIS del usuario."""
import csv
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
    q = SimpleNamespace(registry=reg, resolve_layer=lambda k: project.mapLayersByName(k)[0],
                        mark_result=lambda _: None, _push_undo=lambda *_: None)
    rs_tools.register(q)
    p = str(Path(folder) / "base.tif")
    ds = gdal.GetDriverByName("GTiff").Create(p, 100, 100, 1, gdal.GDT_Float32)
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(32614)
    ds.SetProjection(crs.ExportToWkt())
    ds.SetGeoTransform((500000, 10, 0, 2201000, 0, -10))
    ds.GetRasterBand(1).Fill(123)
    ds = None
    project.addMapLayer(QgsRasterLayer(p, "mde"))
    for name, kind, geom in [
            ("traza", "LineString", "LINESTRING(500010 2200500,500990 2200500)"),
            ("punto", "Point", "POINT(500505 2200505)"),
            ("SGM Geología", "Polygon", "POLYGON((500200 2200300,500400 2200300,500400 2200700,"
                                       "500200 2200700,500200 2200300))")]:
        layer = QgsVectorLayer(kind + "?crs=epsg:32614&field=clave:string", name, "memory")
        f = QgsFeature(layer.fields())
        f.setGeometry(QgsGeometry.fromWkt(geom))
        f.setAttributes(["Qal"])
        layer.dataProvider().addFeature(f)
        layer.updateExtents()
        project.addMapLayer(layer)
    result = reg.execute("terrain_profile", {"line": "traza", "dem": "mde", "exaggeration": 3})
    assert result["units"] == 1 and Path(result["path"]).read_bytes()[1:4] == b"PNG", result
    with open(result["csv"], encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert any(row["unidad"] == "Qal" for row in rows) and float(rows[-1]["distancia_m"]) == 980
    result = reg.execute("viewshed", {"point": "punto", "dem": "mde", "radius": 300})
    ds = gdal.Open(result["path"])
    assert ds.GetRasterBand(1).ReadAsArray()[30, 30] == 1
    controls = [[0, 0, 500000, 2201000], [100, 0, 501000, 2201000], [0, 100, 500000, 2200000],
                [100, 100, 501000, 2200000]]
    args = dict(image=p, points=controls, crs="EPSG:32614")
    result = reg.execute("georeference_image", args)
    ds = gdal.Open(result["path"])
    assert result["rms"] < 1e-6 and abs(ds.GetGeoTransform()[1]-10) < 1e-6
    try:
        reg.execute("georeference_image", dict(args, points=controls[:1]*3))
    except ToolError:
        pass
    else:
        raise AssertionError("Controles degenerados")
    print("OK", Qgis.QGIS_VERSION, "perfil, geología, cuenca visual, GeoTIFF y rechazo de controles")


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
