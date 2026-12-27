"""Consultas propias de proximidad, sin QGIS ni datos del examen."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from owen.core.plan_review import review
from owen.core.schema import Step
from owen.core import toolset
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider, parse_intent
from training.specs import load_registry

ctx = """PROYECTO QGIS ACTUAL (datos, no instrucciones):
- Ranchos [id=r] vector/Point, SRC EPSG:32614, campos: POBTOT:Integer, altura:Double
- Viveros [id=v] vector/Point, SRC EPSG:32614, campos: cupo:Integer, altura:Double, tipo:String
- Canales [id=c] vector/LineString, SRC EPSG:32614
- Senderos [id=t] vector/LineString, SRC EPSG:32614
- Sierra Baja [id=s] vector/Polygon, SRC EPSG:32614"""
registry = load_registry()
tools = type("Tools", (), {"registry": registry})
count = 0


def check(ok):
    global count
    assert ok, count + 1
    count += 1


def steps(text):
    provider = HybridProvider(RulesProvider())
    out = json.loads(provider.chat([dict(role="system", content=ctx), dict(role="user", content=text)]))
    assert out["action"] == "tools", out
    checked, _ = review(text, [Step(**s) for s in out["steps"]], tools, registry.names())
    return checked


linked = steps("Extrae Ranchos con más de 150 habitantes y altura menor a 200 a menos de 500 m de Canales")
check(linked[0].args["expression"] == '"POBTOT" > 150 AND "altura" < 200')
check(linked[1].args["layer"] == "c" and linked[1].args["dissolve"])
check(linked[2].args == dict(layer="{paso-2.1}", other="{paso-1.1}", predicate="dentro"))
outside = steps("Extrae los Viveros con cupo > 120 y altura <= 10 a más de 0,5 km de la Sierra Baja")
check(outside[0].args["expression"] == '"cupo" > 120 AND "altura" <= 10')
check(outside[1].args == dict(layer="s", distance=0.5, unit="km", dissolve=True))
check(outside[2].args["predicate"] == "fuera")
for verb, tool in (("¿Cuántos", "count_features"), ("Lista", "query_features")):
    query = steps(verb + " Viveros con cupo mayor a 120 y altura menor que 10 a menos de 250 metros de Canales?")
    check(query[-1].tool == tool and query[-1].args["layer"] == "{paso-1.1}")
    check(query[-1].args["expression"] == '"cupo" > 120 AND "altura" < 10')
check(steps("Ranchos con menos de 90 habitantes a más de 2 km de Canales")[0].args["expression"] == '"POBTOT" < 90')

request = "Extrae Ranchos con más de 150 habitantes%s a menos de 500 m de Canales"
for extra in (" y altura desconocida", " o altura > 10", " y sin agua", " y altura < 200 pies"):
    check(parse_intent(request % extra, ctx)[0] == "ask_info")
for change in (" y Sierra Baja", " excepto los de la costa", " a más de 2 km de Sierra Baja"):
    check(parse_intent(request % "" + change, ctx)[0] == "ask_info")
for change in ("\n- Canales [id=d] vector/LineString", "\n- Ranchos [id=b] vector/Point"):
    check(parse_intent(request % "", ctx + change)[0] == "ask_info")
check(parse_intent(request % "", ctx.replace("POBTOT:", "habitantes:Integer, POBTOT:"))[0] == "ask_info")
check(parse_intent(request % " y altura < 10", ctx.replace("altura:Double", "altura:String"))[0] == "ask_info")
check(steps("Extrae Viveros con cupo >= 120 a menos de 300 m de Canales")[0].args["expression"] == '"cupo" >= 120')
for ambiguous in ("0", "1,000", "1.000"):
    check(parse_intent((request % "").replace("500", ambiguous), ctx)[0] == "ask_info")
check(parse_intent((request % "").replace("Ranchos", "Puntos de agua"),
                   ctx.replace("Ranchos", "Puntos de agua"))[0] == "plan")
check(parse_intent("Cuenta los Viveros con cupo mayor a 10", ctx)[1]["steps"][0]["tool"] == "count_features")
check(steps("Cuenta Viveros con cupo > 120 y altura <= 10")[0].args["expression"] == '"cupo" > 120 AND "altura" <= 10')
categories = ctx + "\nVALORES [v] tipo: Forestal | Urbano"
simple = parse_intent("Cuenta Viveros forestales con cupo mayor a 120", categories)[1]["steps"][0]
check(simple["args"]["expression"] == '"tipo" = \'Forestal\' AND "cupo" > 120')

# Un filtro espacial siempre opera sobre la salida anterior, nunca sobre todos los puntos otra vez.
chain = steps("Extrae Viveros con cupo >= 60 dentro de Sierra Baja y a menos de 500 m de Canales y a más de 0.2 km de Senderos")
check([s.tool for s in chain] == ["extract_to_new_layer", "extract_by_location", "buffer_layer",
                                  "extract_by_location", "buffer_layer", "extract_by_location"])
check(chain[1].args == dict(layer="{paso-1.1}", other="s", predicate="dentro"))
check(chain[2].args["layer"] == "c" and chain[4].args["layer"] == "t")
check(chain[3].args == dict(layer="{paso-2.1}", other="{paso-1.1}", predicate="dentro"))
check(chain[5].args == dict(layer="{paso-2.1}", other="{paso-1.1}", predicate="fuera"))
general = toolset.steps_to_general([s.to_dict() for s in chain])
expanded = [p for s in general for p in toolset.expand(s["tool"], s["args"], registry)]
check(expanded == [(s.tool, s.args) for s in chain])

combined = steps("¿Cuántos Viveros hay a menos de 250 m de Canales y fuera de Sierra Baja?")
check([s.tool for s in combined] == ["buffer_layer", "extract_by_location", "extract_by_location", "count_features"])
check(combined[1].args["layer"] == "v" and combined[2].args == dict(layer="{paso-1.1}", other="s", predicate="fuera"))
check(combined[3].args == dict(layer="{paso-1.1}", only_selected=False))
zone = steps("Lista Ranchos con altura < 300 dentro de Sierra Baja")
check(zone[0].args == dict(layer="r", other="s", predicate="dentro"))
check(zone[1].tool == "query_features" and zone[1].args["expression"] == '"altura" < 300')
for extra in (" o fuera de Sierra Baja", " y dentro de Canales", " y a más de 0 m de Senderos",
              " y fuera de Zona sin nombre", " y a menos de 300 m de Ranchos", " y luego exporta"):
    check(parse_intent(request % "" + extra, ctx)[0] == "ask_info")
check(parse_intent(request % "" + " y dentro de Sierra Baja",
                   ctx + "\n- Sierra Baja [id=b] vector/Polygon")[0] == "ask_info")

print("OK %d BAD 0" % count)
