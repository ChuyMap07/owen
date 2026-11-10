import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from copiloto.core.agent import ANSWER, ASK, Agent  # noqa: E402
from copiloto.core.memory import ExampleMemory, format_examples  # noqa: E402
from copiloto.providers.base import ModelProvider  # noqa: E402
from copiloto.providers.hybrid import HybridProvider  # noqa: E402
from copiloto.providers.rules import RulesProvider, parse_intent  # noqa: E402
from copiloto.tools.registry import RISK_EDIT, RISK_VIEW, Param, ToolRegistry  # noqa: E402

from test_core import run_turn  # noqa: E402


class IntentTests(unittest.TestCase):
    def check(self, text, intent, **groups):
        got, g = parse_intent(text)
        self.assertEqual(got, intent, text)
        for k, v in groups.items():
            self.assertEqual(g[k], v, text)

    def test_intents(self):
        self.check("Pinta México de verde", "paint", what="mexico", color="verde")
        self.check("colorea la capa Ríos de azul", "layer_color", layer="rios", color="azul")
        self.check("Oculta la capa carreteras", "hide", layer="carreteras")
        self.check("muestra la capa escuelas", "show_layer", layer="escuelas")
        self.check("Haz un buffer de 500 m a escuelas", "buffer", dist="500", unit="m", layer="escuelas")
        self.check("buffer de 2 km alrededor de la capa hospitales", "buffer", dist="2", unit="km", layer="hospitales")
        self.check("¿Qué capas hay?", "list_layers")
        self.check("¿Cuántas entidades tiene la capa municipios?", "count", layer="municipios")
        self.check("qué campos tiene la capa estados", "fields", layer="estados")
        self.check("acércate a Jalisco", "zoom", what="jalisco")
        self.check("selecciona Oaxaca", "select", what="oaxaca")
        self.check("filtra Sonora", "filter", what="sonora")
        self.check("quita el filtro de estados", "clear_filter", layer="estados")
        self.check("deshaz", "undo")

    def test_unknown(self):
        self.assertEqual(parse_intent("calcula la densidad de población por km2"), (None, None))
        self.assertEqual(parse_intent("pinta México de felicidad")[0], None)  # color inválido


def _registry(geographic=False):
    reg = ToolRegistry()
    calls = []

    @reg.tool("inspect_layer", "", [Param("layer", "string", "")])
    def inspect_layer(layer):
        return {"name": "escuelas", "id": "esc1", "crs": "EPSG:4326" if geographic else "EPSG:6372",
                "crs_units_geographic": geographic, "features": 12, "fields": [{"name": "NOMBRE", "type": "String"}]}

    @reg.tool("run_processing", "", [Param("algorithm", "string", ""), Param("parameters", "object", ""),
                                     Param("output_name", "string", "", required=False)], risk=RISK_EDIT)
    def run_processing(algorithm, parameters, output_name=None):
        calls.append((algorithm, parameters))
        return {"message": "Creada la capa temporal."}

    @reg.tool("set_layer_visibility", "", [Param("layer", "string", ""), Param("visible", "boolean", "")],
              risk=RISK_VIEW)
    def vis(layer, visible):
        calls.append(("vis", layer, visible))
        return {"message": "ok"}

    return reg, calls


class RulesFlowTests(unittest.TestCase):
    def agent(self, reg):
        return Agent(reg.names(), reg.risk_of, reg.describe_all())

    def test_buffer_projected(self):
        reg, calls = _registry()
        d = run_turn(self.agent(reg), HybridProvider(RulesProvider()), reg, "buffer de 0.5 km a escuelas")
        self.assertEqual(d.kind, ANSWER)
        self.assertEqual(calls[0][0], "native:buffer")
        self.assertEqual(calls[0][1]["DISTANCE"], 500.0)
        self.assertEqual(calls[0][1]["INPUT"], "esc1")

    def test_buffer_geographic_asks(self):
        reg, calls = _registry(geographic=True)
        d = run_turn(self.agent(reg), HybridProvider(RulesProvider()), reg, "buffer de 500 m a escuelas")
        self.assertEqual(d.kind, ASK)
        self.assertEqual(calls, [])

    def test_count_and_hide(self):
        reg, calls = _registry()
        d = run_turn(self.agent(reg), HybridProvider(RulesProvider()), reg, "cuántas entidades tiene la capa escuelas")
        self.assertIn("12", d.message)
        run_turn(self.agent(reg), HybridProvider(RulesProvider()), reg, "oculta la capa escuelas")
        self.assertIn(("vis", "escuelas", False), calls)


class FakeModel(ModelProvider):
    label = "falso"

    def __init__(self):
        self.calls = 0

    def status(self):
        return True, "ok"

    def chat(self, messages, schema=None):
        self.calls += 1
        return json.dumps({"action": "answer", "message": "respuesta del modelo"})


class HybridTests(unittest.TestCase):
    def test_routes(self):
        model = FakeModel()
        h = HybridProvider(RulesProvider(), model)
        h.chat([{"role": "user", "content": "qué capas hay"}])
        self.assertEqual((h.last_route, model.calls), ("rules", 0))
        out = h.chat([{"role": "user", "content": "calcula la densidad de población"}])
        self.assertEqual((h.last_route, model.calls), ("model", 1))
        self.assertIn("respuesta del modelo", out)

    def test_without_model_rules_explain(self):
        h = HybridProvider(RulesProvider(), None)
        out = json.loads(h.chat([{"role": "user", "content": "calcula la densidad"}]))
        self.assertEqual(out["action"], "answer")
        self.assertTrue(h.status()[0])


class MemoryTests(unittest.TestCase):
    def test_add_similar_persist(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "m", "mem.jsonl")
            mem = ExampleMemory(path, max_items=3)
            mem.add("pinta México de verde", [{"tool": "color_features", "args": {"values": ["Mexico"]}}])
            mem.add("buffer de 500 m a escuelas", [{"tool": "run_processing", "args": {}}])
            mem.add("Pinta  mexico de VERDE", [{"tool": "color_features", "args": {}}])  # reemplaza
            self.assertEqual(len(mem), 2)
            again = ExampleMemory(path, max_items=3)
            hits = again.similar("pinta Guatemala de verde")
            self.assertEqual(hits[0]["steps"][0]["tool"], "color_features")
            self.assertIn("Petición:", format_examples(hits))
            self.assertEqual(again.similar("xyz"), [])
            for i in range(5):
                again.add("orden %d distinta" % i, [{"tool": "t", "args": {}}])
            self.assertEqual(len(ExampleMemory(path)), 3)


class AgentExamplesTests(unittest.TestCase):
    def test_examples_in_prompt(self):
        a = Agent([], lambda n: "read", "")
        a.start_turn("hola")
        sys_msg = a.build_request("ctx", "Petición: x")[0]["content"]
        self.assertIn("PETICIONES PARECIDAS", sys_msg)
        self.assertNotIn("PETICIONES PARECIDAS", a.build_request("ctx")[0]["content"])
        self.assertEqual(a.current_request(), "hola")


if __name__ == "__main__":
    unittest.main()
