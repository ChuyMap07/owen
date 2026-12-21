"""Contratos de los servicios y órdenes de chat sin red."""
import json
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit
from owen.core.zone_sources import fetch
from owen.providers.rules import parse_intent

zone = [-100, 19, -98, 20]
calls = []
now = datetime.now(timezone.utc).isoformat()


def get(url):
    assert url.count(",") == 3 and ".00000000" not in url
    calls.append(parse_qs(urlsplit(url).query))
    if "eonet" in url:
        event = dict(id="ev1", title="evento", categories=[{"id": "wildfires"}], geometry=[
            dict(type="Point", coordinates=[-99, 19.5], date=d) for d in ("2000-01-01", now)])
        return json.dumps(dict(events=[event]))
    return json.dumps([dict(icaoId="TEST", lon=-99, lat=19.5, temp=0, wdir=0, obsTime=0)])


rows, note = fetch("eonet", zone, get, "wildfires", 7)
assert len(rows) == 1 and rows[0][2]["fecha"] == now and "NASA" in note
assert calls[-1]["days"] == ["7"] and calls[-1]["category"] == ["wildfires"]
assert list(map(float, calls[-1]["bbox"][0].split(","))) == [-100, 20, -98, 19]
rows, note = fetch("metar", zone, get)
assert rows[0][2]["temp_c"] == 0 and rows[0][2]["direccion"] == "0"
assert list(map(float, calls[-1]["bbox"][0].split(","))) == [19, -100, 20, -98]
assert fetch("metar", zone, lambda url: "")[0] == []
for args in [("eonet", zone, get, "", 91), ("eonet", zone, get, "otra"), ("mal", zone, get),
             ("metar", [170, -10, -170, 10], get), ("metar", [0, 0, 10, float("nan")], get)]:
    try:
        fetch(*args)
        raise AssertionError
    except ValueError:
        pass
assert len(calls) == 2
ctx = "Capas:\n- Colima [id=col] vector/Polygon, campos: clave:String"
for phrase, args in [
    ("Busca incendios de NASA en la vista actual de los últimos 7 días",
     dict(area="canvas", source="eonet", days=7, topic="wildfires")),
    ("Consulta METAR en Colima", dict(area="col", source="metar")),
    ("Show METAR in current view", dict(area="canvas", source="metar")),
    ("Descarga escuelas de OSM en el mapa visible", dict(area="canvas", source="osm", topic="escuelas")),
    ("Busca aves de GBIF en la vista actual", dict(area="canvas", source="gbif", topic="aves"))]:
    kind, plan = parse_intent(phrase, ctx)
    assert kind == "plan" and plan["steps"] == [dict(tool="search_zone", args=args)], plan
for phrase in ("Busca EONET", "Busca EONET en la vista actual 91 días", "Consulta METAR y EONET en Colima"):
    assert parse_intent(phrase, ctx)[0] == "ask_info"
print("OK 1 BAD 0")
