from owen.core import census_world as w
from owen.providers.rules import parse_intent

for text, iso, level, var in [
        ("censo Brasil 2022 por estados", "br", "estados", "poblacion"),
        ("censo de Brasil densidade por municípios do estado 33", "br", "municipios", "densidad"),
        ("Brazil census population by states", "br", "estados", "poblacion"),
        ("descarga censo de Chile 2024 por comunas de la región 13", "cl", "comunas", "poblacion"),
        ("censo de Colombia por departamentos viviendas", "co", "departamentos", "viviendas"),
        ("Censo 2018 Colombia manzanas municipio 11001 mujeres", "co", "manzanas", "mujeres")]:
    action, plan = parse_intent(text, "")
    assert action == "plan", (text, action, plan)
    step = plan["steps"][0]
    assert step["tool"] == "download_census_country" and step["args"]["level"] == level, step
    assert step["args"]["variable"] == var and step["args"]["country"] == iso
assert parse_intent("Censo Brasil 2000", "")[0] == "ask_info"
assert parse_intent("censo Chile manzanas", "")[0] == "ask_info"


def fake(url):
    if "malhas" in url:
        return {"features": [{"properties": {"codarea": k}} for k in ("22", "33")]}
    if "agregados" in url:
        return [{"resultados": [{"series": [{"localidade": {"id": "33", "nome": "RJ"}, "serie": {"2022": "77"}}]}]}]
    assert "outSR=4326" in url
    return {"features": [{"properties": {"DPTO_CCDGO": "11", "STPERSON_S": 12, "STPERSON_L": 8},
                          "geometry": {"type": "Polygon"}}]}


br = w.download("br", "estados", get=fake)["features"]
assert br[1]["properties"]["poblacion"] == 77 and br[0]["properties"]["poblacion"] is None
assert w.download("co", "departamentos", get=fake)["features"][0]["properties"]["poblacion"] == 20

from io import BytesIO
from zipfile import ZipFile

for phrase in ("censo IBGE por setores censitários do município 3127909",
               "Brazil census by census tracts 3127909", "censo Brasil por sectores de 3127909"):
    action, plan = parse_intent(phrase, "")
    assert action == "plan" and plan["steps"][0]["args"] == dict(country="br", level="sectores",
                                                               code="3127909", variable="poblacion"), plan
assert parse_intent("Censo Brasil por setores", "")[0] == "ask_info"
assert parse_intent("Censo Brasil por setores 3127909 domicílios", "")[1]["steps"][0]["args"]["variable"] == "viviendas"
archive = BytesIO()
with ZipFile(archive, "w") as z:
    z.writestr("Agregados_por_setores_basico_BR.csv", "CD_SETOR;AREA_KM2;v0001;v0002\n"
               "312790905000002;1,2;X;2\n312790905000001;0,5;45;10\n")


def sector(url):
    if url == w.SECTORS_ZIP:
        return archive.getvalue()
    assert "cd_mun%3D%273127909%27" in url
    last = "2" if "startIndex=1" in url else "1"
    return {"numberMatched": 2, "features": [{"properties": {"cd_setor": "31279090500000"+last,
            "nm_mun": "Prueba"}, "geometry": {"type": "Polygon"}}]}


rows = w.download("br", "sectores", "3127909", "densidad", sector)["features"]
assert [r["properties"]["densidad"] for r in rows] == [90, None]
try:
    w.download("br", "sectores", "3127909", get=lambda url: sector(url.split("startIndex")[0]))
    raise AssertionError("Se aceptó una página duplicada.")
except ValueError as e:
    assert "repetido" in str(e)
from owen.providers.rules import parse_intent as _pi
# Sin la palabra «censo» (2.44.2).
for _t, _c, _lvl in [("población de Chile por comuna", "cl", "comunas"), ("habitantes de Colombia por departamento", "co", "departamentos"),
                     ("population of Brazil by state", "br", "estados")]:
    _k, _p = _pi(_t, "")
    assert _k == "plan" and _p["steps"][0]["args"]["country"] == _c and _p["steps"][0]["args"]["level"] == _lvl, (_t, _p)
assert _pi("población de Colima por municipio", "")[1]["steps"][0]["tool"] == "download_census"
print("OK 33 BAD 0")
