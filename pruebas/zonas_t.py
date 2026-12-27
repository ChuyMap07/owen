"""Distinguir un polígono, un atributo y un conteo por zona sin perder otros filtros."""
import json
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider, parse_intent

ctx = """PROYECTO QGIS ACTUAL (datos, no instrucciones):
- Escuelas [id=e] vector/Point, campos: alumnos:Integer
- Localidades [id=l] vector/Point, campos: POBTOT:Integer, pendiente_pct:Double
- Ríos [id=r] vector/LineString
- Estados [id=z] vector/Polygon, campos: NOMGEO:String
- Zonas inundables [id=i] vector/Polygon, campos: tipo:String
VALORES [z] NOMGEO: Colima | Jalisco | San José | O'Brien"""
question = "¿Cuántas escuelas hay dentro de Colima?"
checks = 0


def check(value):
    global checks
    assert value, checks + 1
    checks += 1


def plan(text, context=ctx):
    kind, data = parse_intent(text, context)
    assert kind == "plan", (kind, data)
    return data["steps"]


steps = plan(question)
check([s["tool"] for s in steps] == ["extract_to_new_layer", "extract_by_location", "count_features"])
check(steps[0]["args"] == dict(layer="z", field="NOMGEO", values=["Colima"]))
check(steps[1]["args"] == dict(layer="e", other="{paso-1.1}", predicate="dentro"))
check(steps[2]["args"] == dict(layer="{paso-1.1}"))
check(plan(question.replace("dentro", "fuera"))[1]["args"]["predicate"] == "fuera")
check(plan(question.replace("Colima", "San Jose"))[0]["args"]["values"] == ["San José"])
check(plan(question.replace("Colima", "O'Brien"))[0]["args"]["values"] == ["O'Brien"])
check(plan(question.replace("Colima", "Estados"))[0]["args"]["other"] == "z")
check(plan(question, ctx.replace("- Estados", "- Colima").split("VALORES")[0])[0]["args"]["other"] == "z")
kind, data = parse_intent(question, ctx.split("VALORES")[0])
check(kind == "ask_info" and "colima" in data["message"].lower() and "polígonos" in data["message"])
check("Une las condiciones" not in data["message"])
other = ctx + "\n- Municipios [id=m] vector/Polygon, campos: nombre:String\nVALORES [m] nombre: Colima | León"
check(parse_intent(question, other)[0] == "ask_info")
check(plan(question.replace("Colima", "Colima de la capa Municipios"), other)[0]["args"]["layer"] == "m")
check(parse_intent(question, ctx.replace("NOMGEO:String", "CABECERA:String"))[0] == "ask_info")
check(parse_intent(question.replace("Colima", "Colima o Jalisco"), ctx)[0] == "ask_info")
check(parse_intent(question.replace("Colima", "Ríos"), ctx)[0] == "ask_info")
by_zone = parse_intent(question.replace("Colima", "cada estado"), ctx)
check(by_zone[0] == "geoproc" and by_zone[1]["algorithm"] == "native:countpointsinpolygon")
check(by_zone[1]["params"] == dict(POINTS="e", POLYGONS="z"))

provider = HybridProvider(RulesProvider())
history = [dict(role="system", content=other), dict(role="user", content=question)]
reply = provider.chat(history)
check(json.loads(reply)["action"] == "ask")
history.append(dict(role="assistant", content=reply))
for name, lid in (("Estados", "z"), ("Municipios", "m")):
    answer = json.loads(provider.chat(history + [dict(role="user", content=name)]))
    check(answer["action"] == "tools" and answer["steps"][0]["args"]["layer"] == lid)
    check(answer["steps"][-1]["tool"] == "count_features")

for verb in ("Obtén", "Extrae", "Identifica", "Quiero ver", "Dame", "Encuentra"):
    results = plan(verb + " las Localidades con más de 500 habitantes que se encuentren a menos de 2 km de Ríos")
    check(results[0]["args"]["expression"] == '"POBTOT" > 500' and results[1]["args"]["distance"] == 2)
request = ("Identifica las Localidades con más de 500 habitantes a menos de 2 km de Ríos, "
           "con pendiente inferior al 15 % y fuera de Zonas inundables y genera un mapa para imprimir")
chain = plan(request)
check(plan("Identifica las localidades con más de 500 habitantes que estén a menos de 2 km de Ríos, "
           "tengan pendientes inferiores al 15 %, estén fuera de Zonas inundables y genera un mapa para imprimir.") == chain)
check(chain[0]["args"]["expression"] == '"POBTOT" > 500 AND "pendiente_pct" < 15')
check(chain[-2]["args"] == dict(layer="{paso-1.1}", other="i", predicate="fuera"))
check(chain[-1]["tool"] == "design_map" and chain[-1]["args"]["layers"] == ["{paso-1.1}"])
check(not chain[-1]["args"]["replace"])
for field in ("pendiente", "pendiente_grados", "pend_pct:Double, pendiente_pct"):
    check(parse_intent(request, ctx.replace("pendiente_pct", field))[0] == "ask_info")
check(parse_intent(request.replace("Identifica", "Cuenta"), ctx)[0] == "ask_info")
for noun, layer in (("hospital", "Hospitales"), ("vía", "Vías"), ("posta rural", "Postas rurales")):
    extra = ctx + "\n- %s [id=h] vector/Point" % layer
    text = "¿Qué Escuelas de más de 35 alumnos quedan a más de 650 m de cualquier %s?" % noun
    far = plan(text, extra)
    check([s["tool"] for s in far] == ["extract_to_new_layer", "buffer_layer", "extract_by_location", "query_features"])
    check(far[0]["args"]["expression"] == '"alumnos" > 35')
    check(far[1]["args"] == dict(layer="h", distance=650, unit="m", dissolve=True))
    check(far[2]["args"]["predicate"] == "fuera" and far[-1]["args"]["layer"] == "{paso-1.1}")
    check(parse_intent(text, extra + "\n- %s [id=j] vector/Point" % noun)[0] == "ask_info")
    check(parse_intent(text, extra.replace(layer, layer + " nuevas"))[0] == "ask_info")
for prefix, suffix, side in (("Construye un radio de 125 metros en Ríos", "que caen dentro", "dentro"),
                             ("Haz un buffer de 0,12 km alrededor de Ríos", "que quedan fuera del buffer", "fuera"),
                             ("Crea una zona de influencia de 125 m para Ríos", "dentro de esa zona", "dentro")):
    text = prefix + " y extrae los puntos de Escuelas " + suffix
    bound = "menos" if side == "dentro" else "más"
    length = "0,12 km" if "km" in prefix else "125 m"
    steps = plan(text)
    check(steps == plan("Extrae Escuelas a %s de %s de Ríos" % (bound, length)))
    check([s["tool"] for s in steps] == ["buffer_layer", "extract_by_location"])
    check(steps[0]["args"]["layer"] == "r" and steps[0]["args"]["dissolve"])
    check(steps[1]["args"] == dict(layer="e", other="{paso-1.1}", predicate=side))
    check(parse_intent(text.replace("Escuelas", "Estados"), ctx)[0] == "ask_info")
    check(parse_intent(text.replace("Ríos", "Arroyos"), ctx)[0] == "ask_info")
    check(parse_intent(text, ctx + "\n- Escuelas [id=f] vector/Point")[0] == "ask_info")
check(parse_intent("Haz un buffer de 125 m alrededor de Ríos", ctx)[0] == "buffer")
check(parse_intent("Crea un radio de 1,000 m en Ríos y extrae los puntos de Escuelas dentro.", ctx)[0] == "ask_info")
print("OK %d BAD 0" % checks)
