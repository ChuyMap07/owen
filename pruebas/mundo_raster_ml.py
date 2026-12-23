from bateria import CTX
from owen.core import global_rasters as g, toolset
from owen.providers.rules import parse_intent

for source, text in [
        ("worldcover", "descarga WorldCover de la carta F14B24"),
        ("sentinel2", "baja Sentinel-2 para cuenca de 2025-01-01 a 2025-01-30 con 10% de nubes"),
        ("copernicus_dem", "descarga el DEM Copernicus del país BR")]:
    kind, p = parse_intent(text, CTX)
    assert kind == "plan", p
    step = p["steps"][0]
    assert step["tool"] == "download_"+source, step
    assert toolset.route("download_data", {"source": source, "options": step["args"]}) == [(step["tool"], step["args"])]
    if source == "sentinel2":
        assert step["args"] == dict(area="cuenca", start="2025-01-01", end="2025-01-30", max_cloud=10)
assert "N18W102" in next(g.tiles("worldcover", [-99.5,19,-99.4,20]))
assert "S01_00_W001" in next(g.tiles("copernicus_dem", [-1,-1,0,0]))
assert len(list(g.tiles("copernicus_dem", [-1,-1,1,1]))) == 4
assert parse_intent("descarga Sentinel-2 de cuenca", CTX)[0] == "ask_info"


def fake(url):
    assert "sentinel-2-l2a" in url and "cloud_cover" in url
    root = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/"
    return {"features": [{"id": str(c), "properties": {"eo:cloud_cover": c}, "bbox": [-2,-2,2,2],
                          "assets": {k: {"href": (root if c else "http://localhost/")+k+".tif"}
                                     for k in ("blue", "green", "red", "nir")}} for c in [50, 5, 1, 0]]}


assert g.scene([0,0,1,1], "2025-01-01", fetch=fake)[0] == 1
from owen.providers.rules import parse_intent as _pi
# Un estado de México usa el contorno del Marco (2.44.2).
_k, _p = _pi("descarga el relieve de Copernicus de Colima", "")
assert _k == "plan" and _p["steps"][0] == {"tool": "download_copernicus_dem", "args": {"state": "Colima"}}, _p
_k, _p = _pi("descarga WorldCover de la carta F14B24", "")
assert _p["steps"][0]["args"] == {"codes": ["F14B24"]}, _p

# 2.68.4: la zona cae entre dos cuadros del mismo día, o todo está nublado
_root = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/sentinel-s2-l2a-cogs/"


def _item(i, cloud, day, box):
    return {"id": i, "properties": {"eo:cloud_cover": cloud, "datetime": day + "T17:00:00Z"}, "bbox": box,
            "assets": {k: {"href": _root + i + k + ".tif"} for k in ("blue", "green", "red", "nir")}}


_two = [_item("a", 4, "2025-01-05", [-1, -1, .6, 2]), _item("b", 8, "2025-01-05", [.5, -1, 2, 2]), _item("c", 1, "2025-01-10", [-1, -1, .6, 2])]
_cloud, _name, _sets = g.scene([0, 0, 1, 1], "2025-01-01", fetch=lambda u: {"features": _two})
assert (_cloud, _name, len(_sets)) == (6, "a + b", 2), (_cloud, _name)
try:
    g.scene([0, 0, 1, 1], "2025-01-01", max_cloud=3, fetch=lambda u: {"features": _two[:2]})
    raise SystemExit("aceptó nubes de más")
except ValueError as exc:
    assert "2025-01-05 (6 %)" in str(exc), exc
print("OK 19 BAD 0")
