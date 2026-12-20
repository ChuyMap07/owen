"""Pruebas del proveedor real, límites de reintento y revisión sin efectos."""
import json
from types import SimpleNamespace
from owen.core.agent import Agent, ASK, CONFIRM, RETRY, ERROR
from owen.core.planner import plan_tasks
from owen.core.plan_review import review
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider
from owen.tools.registry import ToolRegistry, Param

context = """- DEM Norte [id=n] raster
- DEM Sur [id=s] raster
- Ríos [id=r] vector/LineString
- Localidades [id=l] vector/Point"""
model = HybridProvider(RulesProvider())
system = {"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + context}


def follow(text, answer):
    messages = [system, {"role": "user", "content": text}]
    question = model.chat(messages)
    assert json.loads(question)["action"] == "ask", question
    messages += [{"role": "assistant", "content": question}, {"role": "user", "content": answer}]
    return json.loads(model.chat(messages))


plan = follow("Revisa las capas y luego calcula pendientes", "la segunda")
assert [s["tool"] for s in plan["steps"]] == ["list_layers", "slope"], plan
assert plan["steps"][1]["args"] == {"dem": "s"}
plan = follow("Revisa las capas y después busca localidades cercanas a los ríos", "1,5 km")
assert plan["steps"][1]["args"] == {"layer": "l", "near_layer": "r", "distance_m": 1500}, plan
for dist in ("0 m", "1,000 m", "-5 km", "2 km o 3 km"):
    result = plan_tasks("lista las capas; busca localidades cerca de los ríos a " + dist, context)
    assert result["action"] == "ask" and not result["steps"]
p = plan_tasks("Guarda los resultados en carpetas; calcula pendientes del «DEM Norte»; revisa las capas", context)
assert [s["tool"] for s in p["steps"]] == ["slope", "list_layers", "save_products"]
assert p["message"].endswith("guardar en carpetas.")
assert plan_tasks("lista las capas; revisa los SRC; tarea sin reconocer", context)["action"] == "ask"
assert plan_tasks("lista las capas; calcula pendientes", context)["action"] == "ask"

reg = ToolRegistry()
calls = []
reg.tool("change", "cambio", [Param("layer", "string", "layer")], risk="edit")(lambda layer: calls.append(layer))
reg.tool("run_processing", "algoritmo", [Param("algorithm", "string", "algorithm"), Param("parameters", "object", "parameters")],
         risk="edit")(lambda **kw: calls.append(kw))
reg.tool("buffer_layer", "influencia", [Param("layer", "string", "layer"), Param("distance", "number", "distance"),
         Param("unit", "string", "unit"), Param("dissolve", "boolean", "dissolve")], risk="edit")(lambda **kw: calls.append(kw))
extent = SimpleNamespace(isNull=lambda: False, xMinimum=lambda: -98.1, xMaximum=lambda: -98.0,
                         yMinimum=lambda: 26, yMaximum=lambda: 26.5)
crs = SimpleNamespace(isGeographic=lambda: True, isValid=lambda: True, authid=lambda: "EPSG:4326")
layer = SimpleNamespace(id=lambda: "l", name=lambda: "Localidades", crs=lambda: crs, extent=lambda: extent)
q = SimpleNamespace(registry=reg, resolve_layer=lambda *args, **kw: layer)
a = Agent(reg.names(), reg.risk_of, "")
a.review = lambda request, steps, enabled: review(request, steps, q, enabled)
a.start_turn("aplica cambios")
invalid = json.dumps({"action": "tools", "steps": [{"tool": "change", "args": {"layer": "l"}}, {"tool": "change"}]})
assert [a.on_model_output(invalid).kind for _ in range(3)] == [RETRY, RETRY, ERROR]
a.start_turn("pinta una capa")
bad = '{"tool":"undo_last_change"}'
a.tool_names.add("undo_last_change")
a.review, previous = None, a.review
assert [a.on_model_output(bad).kind for _ in range(3)] == [RETRY, RETRY, ERROR]
a.review = previous


def buffer(request="Buffer de 1,5 km", **args):
    a.start_turn(request)
    params = dict(INPUT="l", DISTANCE=1.5)
    params.update(args)
    return a.on_model_output(json.dumps({"tool": "run_processing", "args": {
        "algorithm": "native:buffer", "parameters": params}}))


d = buffer(DISSOLVE=True)
assert d.kind == CONFIRM and d.steps[0].tool == "buffer_layer"
assert d.steps[0].args == dict(layer="l", unit="m", distance=1500.0, dissolve=True)
assert json.loads(a.messages[-1]["content"])["steps"][0] == d.steps[0].to_dict()
assert buffer("buffer en grados").kind == ASK
assert buffer(SEGMENTS=50).kind == ASK
assert buffer(DISTANCE=20).kind == ASK
assert buffer(OUTPUT="/salida.gpkg").kind == ASK
extent.xMinimum = lambda: -110
assert buffer().kind == ASK
assert not calls
assert plan_tasks("lista las capas y luego ejecuta algo desconocido", context)["action"] == "ask"
print("23 / 23")
