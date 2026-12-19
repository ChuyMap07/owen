"""Sirve una comuna de prueba y comprueba el campo numérico y la simbología."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, QgsProject, Qgis
from owen.tools import censo_tools
from owen.tools.registry import ToolRegistry
from owen.core import census_world


def test(folder):
    reg = ToolRegistry()
    censo_tools.register(SimpleNamespace(registry=reg, mark_result=lambda _: None, _push_undo=lambda *_: None))
    obj = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"codigo": "13101",
           "poblacion": 123}, "geometry": {"type": "Polygon", "coordinates": [[[-70,-33],[-70.1,-33],
                                                                          [-70,-33.1],[-70,-33]]]}}]}
    with patch.object(census_world, "download", return_value=obj), patch.object(censo_tools, "_root", return_value=folder):
        out = reg.execute("download_census_country", dict(country="cl", level="comunas", code="13"))
    layer = QgsProject.instance().mapLayersByName(out["layers"][0])[0]
    assert layer.renderer().classAttribute() == "poblacion"
    assert next(layer.getFeatures())["poblacion"] == 123 and Path(out["path"]).exists()
    obj["features"][0]["properties"]["codigo"] = "312790905000001"
    with patch.object(census_world, "download", return_value=obj), patch.object(censo_tools, "_root", return_value=folder):
        out = reg.execute("download_census_country", dict(country="br", level="sectores", code="3127909"))
    sector = QgsProject.instance().mapLayersByName(out["layers"][0])[0]
    assert next(sector.getFeatures())["codigo"] == "312790905000001"
    assert census_world.SECTORS_ZIP in Path(out["path"]).with_name("LEEME.txt").read_text(encoding="utf-8")
    print("OK", Qgis.QGIS_VERSION, "comuna, sector, población, fuente y simbología")


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        QgsProject.instance().clear()
        app.exitQgis()
