"""El plan sólo se reanuda desde un límite de paso conocido."""
from types import SimpleNamespace
from owen.core.resume import checkpoint
from owen.core.schema import Step
from owen.core.agent import Agent
from owen.providers.rules import retry_plan

project = SimpleNamespace(fileName=lambda: "", mapLayers=lambda: {},
                          crs=lambda: SimpleNamespace(authid=lambda: "EPSG:4326"))
tools = SimpleNamespace(iface=None, project=project, result_order=["a"],
                        registry=SimpleNamespace(risk_of=lambda name: "read"))
steps = [Step("inspect_layer", {"layer": "a"}), Step("slope", {"dem": "b"}), Step("hillshade", {"dem": "b"})]
first = {"tool": "inspect_layer", "ok": True}
second = {"tool": "slope", "ok": True}
state = {"results": [first], "steps": steps}
cp = checkpoint(state, tools)
assert (cp.done, cp.total) == (1, 3)
assert [s.tool for s in cp.remaining] == ["slope", "hillshade"]
assert not cp.problem(tools, ["slope", "hillshade"])
assert cp.problem(tools, ["hillshade"])
tools.result_order.clear()
assert cp.problem(tools, ["slope", "hillshade"])
assert checkpoint(dict(state, warning="vacío"), tools) is None
assert checkpoint(dict(state, results=[first, dict(second, ok=False)]), tools) is None
assert checkpoint(dict(state, results=[dict(first, ok=False)]), tools).done == 0
assert checkpoint(dict(state, results=[second]), tools) is None
assert checkpoint(dict(state, steps=steps[:1]), tools) is None
again = checkpoint({"steps": list(cp.remaining), "results": [second], "offset": cp.done}, tools)
assert (again.done, again.total) == (2, 3) and again.remaining[0].tool == "hillshade"
for name in ("run_pyqgis", "run_postgis_sql", "run_processing", "save_products", "unknown"):
    assert checkpoint(dict(state, steps=steps + [Step(name, {})]), tools) is None
steps[1].args["dem"] = "otro"
assert cp.remaining[0].args["dem"] == "b"
a = Agent({"inspect_layer"}, lambda _: "read", "")
a.start_turn("revisa las capas")
a.on_model_output('{"tool":"inspect_layer","args":{"layer":"a"}}')
a.record_results([dict(first, ok=False)])
a.record_paused(0, 1)
assert a.current_request() == "revisa las capas"
a.start_turn("reintenta")
assert retry_plan(a.messages) is None
print("19 / 19")
