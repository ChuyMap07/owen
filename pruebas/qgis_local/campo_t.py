"""Revisión de campo con un GeoPackage real sin modificar el proyecto."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, QgsVectorLayer, QgsProject, Qgis
from osgeo import ogr
from owen.tools import review_tools
from owen.tools.registry import ToolRegistry


def test(folder):
    project = QgsProject.instance()
    reg = ToolRegistry()
    review_tools.register(SimpleNamespace(registry=reg))
    assert reg.risk_of("review_field_project") == "read"
    assert reg.execute("review_field_project", {})["issues"][0]["code"] == "empty"
    path = str(Path(folder) / "campo.gpkg")
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(path)
    for name in ("uno", "dos"):
        ds.CreateLayer(name, geom_type=ogr.wkbPoint)
    ds = None
    layer = QgsVectorLayer(path + "|layername=uno", "uno", "ogr")
    assert layer.isValid()
    project.addMapLayer(layer)
    try:
        project.setDirty(False)
        out = reg.execute("review_field_project", {})
        assert {"form", "multi"} <= {i["code"] for i in out["issues"]}, out
        assert not project.isDirty() and path not in out["message"]
        print("OK", Qgis.QGIS_VERSION, out["message"])
    finally:
        project.clear()


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        app.exitQgis()
