"""Recorte de una capa de prueba sin servicios ni credenciales."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, QgsProject, QgsVectorLayer, Qgis
from owen.tools import open_feature_tools
from owen.tools.registry import ToolRegistry


def test(folder):
    file = Path(folder)/"WDPA.geojson"
    geom = {"type": "Polygon", "coordinates": [[[0,0],[1,0],[1,1],[0,0]]]}
    features = [dict(type="Feature", geometry=geom, properties=dict(ISO3=key, IUCN_CAT=cat))
                for key, cat in [("PER","Ia"), ("PER;ECU","II"), ("CHL","III")]]
    file.write_text(json.dumps(dict(type="FeatureCollection", features=features)), encoding="utf-8")
    source = QgsVectorLayer(str(file), "WDPA", "ogr")
    QgsProject.instance().addMapLayer(source)
    reg = ToolRegistry()
    open_feature_tools.register(SimpleNamespace(registry=reg, resolve_layer=lambda _: source,
                                               mark_result=lambda _: None, _push_undo=lambda *_: None), None)
    out = reg.execute("download_biodiversity", dict(source="areas_protegidas", layer="WDPA", country="PER"))
    layer = QgsProject.instance().mapLayersByName(out["layers"][0])[0]
    assert out["count"] == 2 and len(layer.renderer().categories()) == 2 and source.featureCount() == 3
    print("OK", Qgis.QGIS_VERSION, "dos categorías, área transfronteriza y original intacto")


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
