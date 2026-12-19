from bateria import CTX
from owen.providers.rules import parse_intent
from owen.core import open_features as data, toolset, map_review
import json

for phrase in ["descarga calles y escuelas de OSM de cuenca", "download roads and schools from OSM in cuenca",
               "baixe ruas e escolas OSM de cuenca", "télécharge rues et écoles OSM de cuenca"]:
    action, plan = parse_intent(phrase, CTX)
    assert action == "plan" and plan["steps"][0]["args"] == dict(area="cuenca", themes=["calles", "escuelas"]), plan
assert toolset.route("download_data", dict(source="osm", area="p", themes=["roads"]))[0][0] == "download_osm"
assert parse_intent('descarga GBIF de "Panthera onca"', CTX)[1]["steps"][0]["args"]["taxon"] == "Panthera onca"
assert parse_intent("riqueza de especies de localidades en celdas de 2 km", CTX)[1]["steps"][0]["args"]["cell_m"] == 2000
assert "ODbL" in map_review.guess_sources([{"source": "/mapas/OSM_Owen/puntos.geojson"}])[0]
try:
    list(data.osm([0,0,2,2], ["rios"], None))
    raise AssertionError()
except ValueError:
    pass
seen = []


def page(url):
    seen.append(url)
    return json.dumps({"results": [{"decimalLongitude": 0, "decimalLatitude": 0, "speciesKey": 12}], "count": 2})


assert len(data.gbif(None, "aves", page, 2)[0]) == 2
assert "scientificName=Aves" in seen[0] and "offset=1" in seen[1]
print("OK 11 BAD 0")
