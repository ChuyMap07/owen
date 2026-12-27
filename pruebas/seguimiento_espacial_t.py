"""Cambiar una distancia sin perder el resto del plan ni repetir una operación incompleta."""
import json
from types import SimpleNamespace

from owen.core.agent import Agent, ASK, CONFIRM
from owen.core.guards import check_steps
from owen.core.i18n import translate_text
from owen.core.resume import checkpoint
from owen.core.schema import Step
from owen.providers.amend_rules import amend_plan
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider
from training.specs import load_registry


ctx = """- Parajes [id=p] vector/Point, SRC EPSG:32614, campos: cota:Double
- Vías [id=v] vector/LineString, SRC EPSG:32614
- Pozos [id=a] vector/Point, SRC EPSG:32614"""
registry = load_registry()
provider = HybridProvider(RulesProvider())
agent = Agent(registry.names(), registry.risk_of, "", result_chars=650)
agent.tool_api = 2
checks = 0


def check(ok):
    global checks
    assert ok, checks + 1
    checks += 1


def propose(text):
    agent.start_turn(text)
    return agent.on_model_output(provider.chat(agent.build_request(ctx)))


first = propose("Extrae Parajes con cota > 50 a menos de 200 m de Vías y a más de 500 m de Pozos")
check(first.kind == CONFIRM and len(first.steps) == 5)
initial = [s.to_dict() for s in first.steps]
done = [dict(tool=s.tool, ok=True, result={"message": "Puntos en una capa temporal.", "details": "x"*800})
        for s in first.steps]
agent.record_results(done)
agent.record_answer("Listo")
history = list(agent.messages)
question = propose("Ahora a 300 m")
check(question.kind == ASK and "varias distancias" in question.message)
clarification = list(agent.messages)
changed = propose("Vías")
check(changed.kind == CONFIRM and len(changed.steps) == 5)
check(changed.steps[1].args["distance"] == 300 and changed.steps[1].args["unit"] == "m")
check([s.to_dict() for i, s in enumerate(changed.steps) if i != 1] == initial[:1] + initial[2:])
agent.messages = list(history)
other = propose("Mejor 1,5 km de los Pozos")
check(other.kind == CONFIRM and other.steps[3].args["distance"] == 1.5 and other.steps[3].args["unit"] == "km")
check(other.steps[1].args["distance"] == 200 and other.steps[4].args["predicate"] == "fuera")
check(initial[3]["args"]["distance"] == 500)
for lang in ("en", "pt", "fr"):
    translated = translate_text(question.message, lang)
    check(translated != question.message)
    ask = json.dumps({"action": "ask", "message": translated, "steps": []})
    agent.messages = clarification[:-1] + [dict(role="assistant", content=ask)]
    check(propose("Pozos").steps[3].args["distance"] == 300)
agent.messages = list(clarification)
check(not amend_plan(agent.messages + [dict(role="user", content="Lista las capas")], ctx))
for request in ("Ahora 0 m de Vías", "Ahora 1,000 m de Vías", "Ahora 80 m de Ríos"):
    agent.messages = list(history)
    check(propose(request).kind == ASK)


def change_after(rows, context=ctx, text="Ahora 80 m de Vías"):
    status = rows if isinstance(rows, str) else json.dumps(rows)
    results = dict(role="user", content="RESULTADOS DE HERRAMIENTAS\n" + status)
    return amend_plan(history[:2] + [results, history[-1], dict(role="user", content=text)], context)


check(not change_after(done[:-1]))
check(not change_after(done[:-1] + [dict(done[-1], ok=False)]))
check(not change_after(done[::-1]))
check(not change_after("[... [recortado]"))
check(not change_after(done, text="Ahora con Vías"))
for context in (ctx.replace("id=v", "id=nuevo"), ctx.replace("id=a", "id=nuevo"),
                ctx + "\n- Vías [id=otra] vector/LineString"):
    result = change_after(done, context)
    check(result and not result[1])
check(check_steps("", [Step("extract_by_location", dict(layer="p", other="ausente"))], ctx))
repeated = json.loads(history[1]["content"])
repeated["steps"][3]["args"]["layer"] = "v"
history[1] = dict(role="assistant", content=json.dumps(repeated))
check(change_after(done)[1] == [])

# Al reanudar, los pasos ya resueltos apuntan a identificadores, no a índices del plan anterior.
project = SimpleNamespace(fileName=lambda: "", mapLayers=lambda: {}, crs=lambda: SimpleNamespace(authid=lambda: "EPSG:32614"))
tools = SimpleNamespace(iface=None, project=project, result_order=["filtrados", "radio"], registry=registry)
last = Step("extract_by_location", dict(layer="filtrados", other="radio", predicate="dentro"))
query = Step("query_features", dict(layer="{paso-1.1}"))
state = dict(steps=first.steps[:2] + [last, query], results=done[:2])
cp = checkpoint(state, tools)
check(cp and cp.done == 2 and cp.total == 4 and cp.remaining[0].args == last.args)
check(not cp.problem(tools, registry.names()))
check(not checkpoint(dict(state, results=done[:2] + [dict(done[2], ok=False)]), tools))
check(not checkpoint(dict(state, warning="Entrada vacía"), tools))
tools.result_order.clear()
check(bool(cp.problem(tools, registry.names())))
print("OK %d BAD 0" % checks)
