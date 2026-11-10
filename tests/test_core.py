"""Pruebas de la parte pura (sin QGIS). Ejecutar: python -m unittest discover -s tests"""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from copiloto.core.agent import ANSWER, ASK, AUTO, CONFIRM, ERROR, RETRY, Agent  # noqa: E402
from copiloto.core.schema import ParseError, parse_response  # noqa: E402
from copiloto.core.text import normalize, parse_color, rank_candidates, similarity  # noqa: E402
from copiloto.providers.hybrid import HybridProvider  # noqa: E402
from copiloto.providers.rules import RulesProvider, parse_intent  # noqa: E402
from copiloto.tools.registry import RISK_EDIT, RISK_VIEW, Param, ToolError, ToolRegistry  # noqa: E402


class TextTests(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("  MÉXICO   City "), "mexico city")

    def test_similarity_variants(self):
        self.assertEqual(similarity("México", "Mexico"), 1.0)
        self.assertGreaterEqual(similarity("Méjico", "Mexico"), 0.8)
        self.assertLess(similarity("Mexico", "Morocco"), 0.75)

    def test_rank(self):
        ranked = rank_candidates("mexico", ["Mexico", "New Mexico", "Morocco"])
        self.assertEqual(ranked[0][0], "Mexico")
        self.assertNotIn("Morocco", [r[0] for r in ranked])

    def test_colors(self):
        self.assertEqual(parse_color("Verde"), "#33a02c")
        self.assertEqual(parse_color("#ABC"), "#abc")
        self.assertEqual(parse_color("amarilo"), "#ffd92f")  # error leve
        self.assertIsNone(parse_color("transparente místico"))


class SchemaTests(unittest.TestCase):
    def test_tools(self):
        r = parse_response('```json\n{"action":"tools","message":"x","steps":[{"tool":"a","args":{}}]}\n```', {"a"})
        self.assertEqual(r.action, "tools")
        self.assertEqual(r.steps[0].tool, "a")

    def test_embedded_json(self):
        r = parse_response('Claro: {"action":"answer","message":"hola {ok}"} fin')
        self.assertEqual(r.message, "hola {ok}")

    def test_bare_tool(self):
        r = parse_response('{"tool":"a","args":{"x":1}}', {"a"})
        self.assertEqual(r.steps[0].args, {"x": 1})

    def test_errors(self):
        for bad in ("nada", '{"action":"fly"}', '{"action":"tools","steps":[]}',
                    '{"action":"tools","steps":[{"tool":"zzz","args":{}}]}', '{"action":"answer"}'):
            with self.assertRaises(ParseError):
                parse_response(bad, {"a"})


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.reg = ToolRegistry()

        @self.reg.tool("t", "d", [Param("n", "integer", "n"), Param("vals", "array", "v", required=False),
                                  Param("c", "string", "c", required=False, default="x", enum=["x", "y"])])
        def t(n, vals=None, c="x"):
            return {"n": n, "vals": vals, "c": c}

    def test_validate(self):
        self.assertEqual(self.reg.execute("t", {"n": 2.0, "vals": "a"}), {"n": 2, "vals": ["a"], "c": "x"})

    def test_errors(self):
        for args in ({}, {"n": "x"}, {"n": 1, "zz": 1}, {"n": 1, "c": "z"}, {"n": True}):
            with self.assertRaises(ToolError):
                self.reg.execute("t", args)
        with self.assertRaises(ToolError):
            self.reg.execute("nope", {})


def _fake_tools():
    """Registro falso con una capa de países, para simular el ciclo completo."""
    reg = ToolRegistry()
    countries = ["Mexico", "New Mexico", "Morocco", "Guatemala"]
    log = []

    @reg.tool("find_features", "", [Param("text", "string", ""), Param("layer", "string", "", required=False),
                                    Param("field", "string", "", required=False)])
    def find_features(text, layer=None, field=None):
        return {"matches": [{"layer": "paises", "layer_id": "p1", "field": "NAME", "value": v, "score": s,
                             "count": 1} for v, s in rank_candidates(text, countries)]}

    target = [Param("layer", "string", ""), Param("field", "string", "", required=False),
              Param("values", "array", "", required=False), Param("expression", "string", "", required=False)]

    @reg.tool("color_features", "", target + [Param("color", "string", "")], risk=RISK_EDIT)
    def color_features(layer, color, field=None, values=None, expression=None):
        log.append(("color", layer, field, values, parse_color(color)))
        return {"message": "Pinté %s de %s." % (values, color)}

    @reg.tool("zoom_to_features", "", target, risk=RISK_VIEW)
    def zoom_to_features(layer, field=None, values=None, expression=None):
        log.append(("zoom", layer, values))
        return {"message": "Zoom hecho."}

    @reg.tool("list_layers", "")
    def list_layers():
        return {"layers": [{"name": "paises"}]}

    return reg, log


def run_turn(agent, provider, reg, text, confirm=True):
    agent.start_turn(text)
    for _ in range(10):
        decision = agent.on_model_output(provider.chat(agent.build_request("capa paises")))
        if decision.kind in (ASK, ANSWER, ERROR):
            return decision
        if decision.kind == RETRY:
            continue
        if decision.kind == CONFIRM and not confirm:
            agent.record_cancelled()
            return decision
        results = []
        for s in decision.steps:
            try:
                results.append({"tool": s.tool, "ok": True, "result": reg.execute(s.tool, s.args)})
            except ToolError as exc:
                results.append({"tool": s.tool, "ok": False, "error": str(exc)})
                break
        agent.record_results(results)
    raise AssertionError("el turno no terminó")


class EndToEndRulesTests(unittest.TestCase):
    def setUp(self):
        self.reg, self.log = _fake_tools()
        self.agent = Agent(self.reg.names(), self.reg.risk_of, self.reg.describe_all())
        self.provider = HybridProvider(RulesProvider(), None)

    def test_paint_mexico_green(self):
        d = run_turn(self.agent, self.provider, self.reg, "Pinta México de verde")
        self.assertEqual(d.kind, ANSWER)
        self.assertIn(("color", "p1", "NAME", ["Mexico"], "#33a02c"), self.log)
        self.assertIn(("zoom", "p1", ["Mexico"]), self.log)

    def test_paint_requires_confirmation(self):
        d = run_turn(self.agent, self.provider, self.reg, "pinta mexico de rojo", confirm=False)
        self.assertEqual(d.kind, CONFIRM)
        self.assertEqual(self.log, [])

    def test_not_found(self):
        d = run_turn(self.agent, self.provider, self.reg, "pinta Narnia de azul")
        self.assertEqual(d.kind, ANSWER)
        self.assertIn("No encontré", d.message)

    def test_list_layers_auto(self):
        d = run_turn(self.agent, self.provider, self.reg, "¿qué capas hay?")
        self.assertIn("paises", d.message)


class AgentTests(unittest.TestCase):
    def test_retry_then_error(self):
        a = Agent(["x"], lambda n: "read", "", max_retries=1)
        a.start_turn("hola")
        self.assertEqual(a.on_model_output("no json").kind, RETRY)
        self.assertEqual(a.on_model_output("tampoco").kind, ERROR)

    def test_auto_vs_confirm(self):
        risks = {"r": "read", "e": "edit"}
        a = Agent(risks, risks.get, "")
        a.start_turn("x")
        step = lambda t: json.dumps({"action": "tools", "message": "", "steps": [{"tool": t, "args": {}}]})
        self.assertEqual(a.on_model_output(step("r")).kind, AUTO)
        self.assertEqual(a.on_model_output(step("e")).kind, CONFIRM)

    def test_history_trim_starts_with_user(self):
        a = Agent([], lambda n: "read", "", history_limit=3)
        for i in range(5):
            a.start_turn("u%d" % i)
            a.on_model_output('{"action":"answer","message":"a%d"}' % i)
        msgs = a.build_request("ctx")
        self.assertEqual(msgs[0]["role"], "system")
        self.assertEqual(msgs[1]["role"], "user")


if __name__ == "__main__":
    unittest.main()
