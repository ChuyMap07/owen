"""Servidor simulado. Las consultas no necesitan credenciales ni red."""
from urllib.parse import urlsplit, parse_qs
from bateria import CTX
from owen.providers.rules import parse_intent
from owen.core import riesgos_mx as mx


def args(text):
    act, response = parse_intent(text, CTX)
    assert act == "plan", response
    return response["steps"][0]["args"]


assert args("CENAPRED de Reynosa, Tamaulipas")["municipality"] == "reynosa"
assert args("Descarga RMGIR granizo del estado de Tamaulipas") == {"themes": ["granizo"], "state": "tamaulipas"}
assert args("CENAPRED frío y sequía en cuenca") == {"themes": ["frio", "sequia"], "area": "cuenca"}
assert args("CENAPRED del municipio 28032")["municipality"] == "28032"
assert parse_intent("CENAPRED", CTX)[0] == "ask_info"

calls = []


def server(url):
    q = parse_qs(urlsplit(url).query)
    calls.append(q)
    code = int(q["resultOffset"][0])
    a = dict(CVE_ENT="28", CVE_MUN="032" if code else "002", NOM_MUN="Reynosa" if code else "Aldama")
    if q["f"] == ["json"]:
        return dict(features=[{"attributes": a}], exceededTransferLimit=not code)
    a.update(CVE_MUN="032", NOM_MUN="Reynosa")
    a[q["outFields"][0].split(",")[-1]] = "Bajo"
    return dict(features=[dict(properties=a, geometry={"type": "Polygon"})])


rows = mx.download(list(mx.TOPICS), "Reynosa", "Tamaulipas", get=server)
assert len(rows) == 5 and all(r[2]["cvegeo"] == "28032" for r in rows)
assert len(calls) == 7 and "CVE_MUN='032'" in calls[-1]["where"][0]
mx.download(["frio"], state="28", get=server)
assert calls[-1]["where"] == ["CVE_ENT='28'"]
mx.download(["granizo"], bbox=[-99, 25, -98, 26], get=server)
assert calls[-1]["geometry"] == ["-99,25,-98,26"]
for inputs in [dict(municipality="01001", state="28"), dict(state="99"), dict(municipality="no existe"),
               dict(municipality="28032", bbox=[0,0,1,1]), dict(),
               dict(state="28", get=lambda _: dict(error={})),
               dict(state="28", get=lambda _: dict(features=[])),
               dict(municipality="Reynosa", get=lambda _: dict(features=[
                   dict(attributes=dict(CVE_ENT=s, CVE_MUN="032", NOM_MUN="Reynosa")) for s in ["28", "30"]]))]:
    try:
        mx.download(["ciclones"], **{"get": server, **inputs})
        raise AssertionError(inputs)
    except ValueError:
        pass
print("OK 16 BAD 0")

from owen.core import recipes, atlas_mx
from unittest.mock import patch
a = args("atlas de riesgos de Reynosa")
assert recipes.expand(**a) == [{"tool":"municipal_atlas", "args":{"municipality":"reynosa"}}]
assert args("descarga las zonas de inundación de Reynosa")["flood_only"]
assert parse_intent("atlas de riesgos municipal", CTX)[0] == "ask_info"
with patch.object(mx, "raw_bytes", side_effect=OSError()):
    assert len(atlas_mx.sources("28032", [-99,24,-98,25])["errors"]) == 3
with patch.object(mx, "raw_bytes", return_value=b'{"features":[]}'):
    assert not atlas_mx.earthquakes([-99,24,-98,25])[0]
assert args("atlas de riesgos de Reynosa con cuenca")["zone"] == "cuenca"
print("OK 6 BAD 0")
