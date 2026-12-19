"""Una red lineal con tramo desconectado y bandas sin solape."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, QgsProject, QgsFeature, QgsGeometry, QgsVectorLayer, Qgis
from owen.tools import work_tools
from owen.tools.registry import ToolRegistry


def test():
    project = QgsProject.instance()
    reg = ToolRegistry()
    work_tools.register(SimpleNamespace(registry=reg, resolve_layer=lambda k: project.mapLayer(k) or project.mapLayersByName(k)[0],
                                        mark_result=lambda _: None, _push_undo=lambda *_: None))
    for name, kind, geoms in [
            ("origen", "Point", ["POINT(500000 2200000)"]),
            ("calles", "LineString", ["LINESTRING(500000 2200000,502000 2200000)",
                                      "LINESTRING(500000 2200500,502000 2200500)"])]:
        layer = QgsVectorLayer(kind+"?crs=EPSG:32614", name, "memory")
        for wkt in geoms:
            f = QgsFeature(layer.fields())
            f.setGeometry(QgsGeometry.fromWkt(wkt))
            layer.dataProvider().addFeature(f)
        layer.updateExtents()
        project.addMapLayer(layer)
    result = reg.execute("travel_time_area", {"point": "origen", "minutes": [5, 10], "mode": "pie"})
    out = project.mapLayersByName(result["layers"][0])[0]
    a, b = [f.geometry() for f in out.getFeatures()]
    assert a.intersection(b).area() < 0.1
    assert 800 < out.extent().width() < 900 and out.extent().height() < 50, out.extent()
    print("OK", Qgis.QGIS_VERSION, result["message"])


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test()
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
