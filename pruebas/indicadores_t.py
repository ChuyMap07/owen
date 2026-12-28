"""Casos independientes para coberturas, tasas, contrastes de tablas y exclusiones."""
from owen.providers.rules import parse_intent
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider
import json

CTX = """PROYECTO QGIS ACTUAL (datos, no instrucciones):
- Distritos [id=d] vector/Polygon, SRC EPSG:32614, campos: nombre:String, pob_2015:Integer, pob_2025:Integer
- Vegetación [id=v] vector/MultiPolygon, SRC EPSG:32614, campos: tipo:String
- Clínicas [id=c] vector/Point, SRC EPSG:32614, campos: camas:Integer, clave:String, empleados:Integer
- Nómina [id=t] vector/NoGeometry, SRC ?, campos: codigo:String, personal:Integer
- Caminos [id=r] vector/LineString, SRC EPSG:32614, campos: clase:String
VALORES [v] tipo: Manglar | Cultivo | L'Isla"""
checks = 0


def check(value):
    global checks
    assert value, checks
    checks += 1


def plan(text, context=CTX):
    provider = HybridProvider(RulesProvider())
    provider.full_context = context
    response = json.loads(provider.chat([dict(role="system", content=context), dict(role="user", content=text)]))
    assert response["action"] == "tools", response
    return response["steps"]


share = "¿Qué distrito tiene mayor proporción de manglar?"
steps = plan(share)
check(steps[0]["args"]["layer"] == "d")
check(steps[1]["args"]["name"] == "cobertura_pct")
check("Manglar" in steps[1]["args"]["expression"] and "EPSG:6933" in steps[1]["args"]["expression"])
check(steps[-1]["args"]["limit"] == 1 and steps[-1]["args"]["descending"])
check(not plan(share.replace("mayor", "menor"))[-1]["args"]["descending"])
check(plan("Calcula el área de cultivo por distrito")[1]["args"]["name"] == "cobertura_ha")
check("L''Isla" in parse_intent("Área de L'Isla por distrito", CTX)[1]["steps"][1]["args"]["expression"])
rate = "Quiero ver en colores cuántas camas hay por cada mil habitantes en cada distrito"
steps = plan(rate)
check(steps[-1]["tool"] == "set_graduated_style" and steps[-1]["args"]["field"] == "tasa_1000")
check('"pob_2025" > 0' in steps[1]["args"]["expression"])
check('"pob_2015"' in plan(rate + " en 2015")[1]["args"]["expression"])
compare = "Compara los empleados de Clínicas con personal de la tabla Nómina y dime dónde difieren"
steps = plan(compare)
check("array_length" in steps[1]["args"]["expression"] and "'codigo'" in steps[1]["args"]["expression"])
check(steps[2]["args"]["fields"] == ["clave", "empleados", "valor_tabla"])
site = "Busca zonas a menos de 600 m de Caminos y a más de 1,5 km de Clínicas y sin manglar"
steps = plan(site)
check(steps[0]["args"]["layer"] == "r" and steps[1]["args"]["distance"] == 1.5)
check(steps[2]["tool"] == "difference_layers" and steps[2]["args"]["layer"] == "{paso-2.1}")
check(steps[-1]["args"] == dict(layer="{paso-3.1}", overlay="{paso-1.1}"))
check(steps[3]["args"]["values"] == ["Manglar"])
for request, context in [(share, CTX.replace("EPSG:32614", "?", 1)), (rate + " en 2010", CTX),
                         (rate, CTX.replace("camas:Integer", "camas:String")), (rate, CTX.replace("pob_2015", "pobtot")),
                         (compare, CTX.replace("codigo:", "clave:String, codigo:")),
                         (site, CTX.replace("Manglar", "Bosque")), (site.replace("600", "0"), CTX),
                         (site + " y con poca pendiente", CTX), (share, CTX + "\n- Distritos [id=b] vector/Polygon")]:
    check(parse_intent(request, context)[0] == "ask_info")
print("OK %d BAD 0" % checks)
