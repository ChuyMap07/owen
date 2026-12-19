"""Prueba aislada del índice local y el recorte real con GDAL."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from qgis.core import QgsApplication, Qgis
from osgeo import ogr
from owen.core import countries as c
from owen.tools import local_sheet_index as guide, country_tools as sheets


def test(root):
    sample = root/"test.geojson"
    shape = c._rect([-84.1, 9.925, -84.09, 9.935])
    sample.write_text(json.dumps(dict(type="FeatureCollection", features=[
        dict(type="Feature", geometry=shape, properties=dict(CLAVE="3345 I"))])), encoding="utf8")
    assert guide.import_guide(str(root), guide.open_guide(sample), "CLAVE") == 1
    if os.environ.get("OWEN_REAL_SHEETS"):
        name = os.environ["OWEN_REAL_SHEETS"]
        result = sheets.download_sheet(name, "3345-I" if name == "cr" else "2059-I", str(root))
        print("Real", name, result["themes"], result["failed"])
        assert all(result["themes"].get(t) for t in ("rios", "curvas"))
        return
    feature = dict(type="Feature", properties={"valor":3},
                   geometry=dict(type="LineString", coordinates=[[-84.15,9.93],[-84.05,9.93]]))
    with patch.object(c, "fetch_layer", return_value=dict(type="FeatureCollection", features=[feature])):
        result = sheets.download_sheet("cr", "3345-I", str(root))
        assert result["themes"] == {"rios":1, "curvas":2}, result
        ds = ogr.Open(result["gpkg"])
        bounds = ds.GetLayerByName("rios_l").GetExtent()
        assert abs(bounds[0]+84.1) < .000001 and abs(bounds[1]+84.09) < .000001
    print("OK", Qgis.QGIS_VERSION, "recorte en dos temas por hoja")


with TemporaryDirectory() as folder:
    app = QgsApplication([], False, folder)
    app.initQgis()
    try:
        test(Path(folder))
    finally:
        app.exitQgis()
