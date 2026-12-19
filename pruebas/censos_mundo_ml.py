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
print("OK 22 BAD 0")
