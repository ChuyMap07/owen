"""Climograma de malla con serie mensual simulada en el hemisferio sur."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, Qgis
from owen.tools import climate_tools, grid_climate, source_tools
from owen.tools.registry import ToolRegistry


def test(folder):
    reg = ToolRegistry()
    climate_tools.register(SimpleNamespace(registry=reg))
    series = ([22,21,19,15,12,10,9,12,14,16,18,20], [5,4,5,30,50,60,70,60,37,20,12,6], [7]*12)
    args = dict(point=[-70.66, -33.45], rain_year=2020)
    with patch.object(source_tools, "ask_download_dir", return_value=folder), patch.object(
            grid_climate, "sample", return_value=series):
        out = reg.execute("make_climograph", dict(args, open=False))
        assert Path(out["path"]).read_bytes()[1:4] == b"PNG"
        assert len(Path(out["csv"]).read_text(encoding="utf-8-sig").splitlines()) == 13
        other = reg.execute("classify_climate", args)
        assert other["formula"] == out["formula"] and "84.0 mm" in other["message"]
        print("OK", Qgis.QGIS_VERSION, other["formula"])


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(folder)
    finally:
        app.exitQgis()
