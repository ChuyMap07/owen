"""Recorte vectorial y riqueza, sin conexión."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import json
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, QgsProject, QgsFeature, QgsGeometry, QgsVectorLayer, Qgis
from owen.tools import geocode_tools, open_feature_tools
from owen.tools.registry import ToolRegistry


def test(folder):
    project = QgsProject.instance()
    reg = ToolRegistry()
    layer = QgsVectorLayer("Polygon?crs=EPSG:4326", "zona", "memory")
    f = QgsFeature(layer.fields())
    f.setGeometry(QgsGeometry.fromWkt("POLYGON((-99.2 19.3,-99.19 19.3,-99.19 19.31,-99.2 19.31,-99.2 19.3))"))
    layer.dataProvider().addFeature(f)
    layer.updateExtents()
    project.addMapLayer(layer)
    open_feature_tools.register(SimpleNamespace(registry=reg, resolve_layer=lambda k: project.mapLayersByName(k)[0],
                                               mark_result=lambda _: None, _push_undo=lambda *_: None), lambda: folder)
    osm = {"elements": [dict(type="way", id=1, tags={"highway": "residential"},
                             geometry=[dict(lon=-99.25, lat=19.305), dict(lon=-99.15, lat=19.305)])]}
    gbif = {"count": 4, "results": [dict(speciesKey=i, decimalLatitude=19.305, decimalLongitude=x)
                                   for i, x in [(1,-99.195),(2,-99.195),(1,-99.195),(3,-99.9)]]}
    with patch.object(geocode_tools, "_get", side_effect=[json.dumps(osm), json.dumps(gbif)]):
        out = reg.execute("download_osm", dict(area="zona", themes=["roads"]))
        assert out["count"] == 1 and (Path(out["folder"])/"LEEME.txt").exists()
        assert abs(project.mapLayersByName(out["layers"][0])[0].extent().width()-.01) < 1e-6
        records = reg.execute("download_biodiversity", dict(source="gbif", area="zona"))
        assert records["count"] == 3
        result = reg.execute("species_richness", dict(layer=records["layers"][0]))
        cell = next(project.mapLayersByName(result["layers"][0])[0].getFeatures())
        assert cell["riqueza"] == 2
        print("OK", Qgis.QGIS_VERSION, "recorte, créditos, 3 registros y 2 especies")


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
