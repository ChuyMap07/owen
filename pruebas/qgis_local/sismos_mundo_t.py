"""QGIS real, contorno instalado, respuesta USGS local y salida temporal."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, QgsVectorLayer, Qgis
from owen.tools import ssn_tools
from owen.tools.registry import ToolRegistry


def consulta(url, **kwargs):
    assert url.startswith("https://earthquake.usgs.gov/"), url
    return (b"time,latitude,longitude,depth,mag,place,type\n"
            b"2025-01-01T01:10:20Z,-33.45,-70.66,10,5.1,Chile,earthquake\n"
            b"2025-01-01T02:10:20Z,-34.61,-68.34,20,5.4,Argentina,earthquake\n"
            b"2025-01-01T03:10:20Z,-33.00,-72.50,25,5.0,offshore Valparaiso Chile,earthquake\n"
            b"2025-01-01T04:10:20Z,-38.00,-88.00,15,5.2,far offshore,earthquake\n")


def test(root):
    reg = ToolRegistry()
    ssn_tools.register(SimpleNamespace(registry=reg))
    with patch.object(ssn_tools, "_root", return_value=root), patch.object(ssn_tools, "_get", consulta):
        out = reg.execute("download_ssn_quakes", dict(country="Chile", start="2025-01-01", end="2025-01-01",
                                                     load=False))
    assert "USGS" in out["message"] and "UTC" in out["message"], out
    assert "Servicio Sismológico Nacional" not in out["message"]
    gpkg = next(Path(root).rglob("*.gpkg"))
    layer = QgsVectorLayer(str(gpkg) + "|layername=sismos", "Prueba", "ogr")
    assert layer.isValid() and layer.featureCount() == 2
    assert next(layer.getFeatures())["fuente"] == "USGS"
    raw = (b"datetime,lon,lat,depth,MWconv,id_ori\n"
           b"2025-01-01 01:00:00,-70.66,-33.45,10,4.2,csn1\n")
    with patch.object(ssn_tools, "_root", return_value=root), patch.object(ssn_tools, "_get", return_value=raw):
        report = reg.execute("download_ssn_quakes", dict(country="Chile", provider="csn", start="2025-01-01",
                                                        end="2025-01-01", load=False))
    assert report["count"] == 1 and "Universidad de Chile" in report["message"]
    assert len(list(Path(root).rglob("*.gpkg"))) == 2
    print("OK", Qgis.QGIS_VERSION, "Chile, UTC, mar adentro sin Argentina, CSN")


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        app.exitQgis()
