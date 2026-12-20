"""Consulta por polígono de la RMGIR, sin conexión."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import os

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, QgsProject, QgsFeature, QgsGeometry, QgsVectorLayer, Qgis
from owen.tools import riesgos_tools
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
    riesgos_tools.register(SimpleNamespace(registry=reg, resolve_layer=lambda k: project.mapLayersByName(k)[0],
                                               mark_result=lambda _: None, _push_undo=lambda *_: None), lambda: folder)
    if os.environ.get("OWEN_REAL_ATLAS"):
        out = reg.execute("municipal_atlas", dict(municipality="Reynosa, Tamaulipas"))
        assert Path(out["report"]).is_file() and len(out["layers"]) >= 7, out
        print("OK consulta real", len(out["layers"]), out["count"], out["message"])
        return
    polygon = dict(type="Polygon", coordinates=[[[-100,19],[-99,19],[-99,20],[-100,20],[-100,19]]])
    props = dict(CVE_ENT="28", CVE_MUN="032", NOM_MUN="Reynosa", GPCT="Bajo")
    with patch.object(riesgos_tools.data, "read", return_value=dict(features=[
            dict(properties=props, geometry=polygon)])):
        out = reg.execute("download_mx_hazards", dict(area="zona", themes=["ciclones"]))
        assert out["count"] == 1
        result = next(project.mapLayersByName(out["layers"][0])[0].getFeatures())
        assert result["cvegeo"] == "28032" and abs(result.geometry().area()-.0001) < 1e-9
        assert "CENAPRED" in (Path(out["folder"])/"LEEME.txt").read_text(encoding="utf8")
        from owen.core import atlas_mx
        pts = [("localidades", dict(type="Point", coordinates=[-99.195, 19.305]),
                {"cvegeo": "280320001", "localidad": "Simulada", "poblacion": 30})]
        props.update(CLA_BAJTEM="Medio", CLA_NEV="Bajo", CLA_GRA="Medio", SEQUIA="Baja")
        sample = {"errors": ["ANRI sin cobertura"], "towns": (pts, "Censo <prueba>", 0),
                  "events": ([], "USGS simulado"), "box": [-100,19,-99,20]}
        with patch.object(atlas_mx, "sources", return_value=sample):
            output = reg.execute("municipal_atlas", dict(municipality="28032", zone="zona"))
            html = Path(output["report"]).read_text(encoding="utf8")
            assert "disponible: 30" in html and "ANRI sin cobertura" in html and "Censo &lt;prueba&gt;" in html
            assert len(output["layers"]) == 6 and "sin clasificación" not in html
        print("OK", Qgis.QGIS_VERSION, "municipio recortado con créditos")


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
