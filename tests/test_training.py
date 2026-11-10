"""Pruebas del generador de datos, la puntuación y el catálogo de entrenamiento (sin GPU ni QGIS)."""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "training"))

from copiloto.core.router import CATEGORIES  # noqa: E402
from copiloto.core.schema import parse_response  # noqa: E402
import generate_dataset as gen  # noqa: E402
from scoring import args_match, score, summarize  # noqa: E402
from specs import load_registry  # noqa: E402


class GeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.samples = gen.generate(150, seed=99)
        cls.rows = [gen.to_messages(s) for s in cls.samples]

    def test_deterministic(self):
        again = gen.generate(150, seed=99)
        self.assertEqual([s["target"] for s in again], [s["target"] for s in self.samples])

    def test_all_templates_produce_samples(self):
        templates = {s["template"] for s in gen.generate(400, seed=5)}
        self.assertGreaterEqual(len(templates), 22)

    def test_targets_are_valid_protocol(self):
        reg = load_registry()
        for msgs in self.rows:
            resp = parse_response(msgs[-1]["content"], set(reg.names()))
            for step in resp.steps:
                reg.get(step.tool).validate(step.args)

    def test_prompt_matches_runtime_format(self):
        for msgs in self.rows[:30]:
            self.assertEqual(msgs[0]["role"], "system")
            self.assertIn("PROYECTO QGIS ACTUAL", msgs[0]["content"])
            self.assertIn("SRC del mapa:", msgs[0]["content"])
            self.assertEqual(msgs[1]["role"], "user")
            self.assertEqual(msgs[-1]["role"], "assistant")

    def test_target_tools_are_described(self):
        missing = total = 0
        for msgs in self.rows:
            for step in json.loads(msgs[-1]["content"])["steps"]:
                total += 1
                missing += ("- %s(" % step["tool"]) not in msgs[0]["content"]
        self.assertLess(missing / float(total), 0.02)

    def test_uses_layer_ids_from_context(self):
        for msgs in self.rows:
            for step in json.loads(msgs[-1]["content"])["steps"]:
                layer = step["args"].get("layer")
                if layer and step["tool"] not in ("rename_layer",):
                    self.assertIn(layer, msgs[0]["content"])

    def test_specs_cover_router(self):
        names = set(load_registry().names())
        for cat, tools in CATEGORIES.items():
            for t in tools:
                self.assertIn(t, names, "%s (%s) no está en tool_specs.json" % (t, cat))


class ScoringTests(unittest.TestCase):
    GOLD = json.dumps({"action": "tools", "message": "x", "steps": [
        {"tool": "color_features", "args": {"layer": "est_1", "field": "NOMGEO", "values": ["Jalisco"],
                                            "color": "rojo"}}]}, ensure_ascii=False)

    def test_exact_and_equivalents(self):
        pred = '{"action":"tools","message":"otra cosa","steps":[{"tool":"color_features","args":' \
               '{"layer":"est_1","field":"nomgeo","values":["jalisco"],"color":"#e31a1c","opacity":1}}]}'
        self.assertEqual(score(self.GOLD, pred), {"valid": True, "action": True, "tools": True, "args": True})

    def test_wrong_args_and_tools(self):
        wrong_val = self.GOLD.replace("Jalisco", "Sonora")
        self.assertFalse(score(self.GOLD, wrong_val)["args"])
        other = self.GOLD.replace("color_features", "set_layer_color")
        self.assertEqual(score(self.GOLD, other)["tools"], False)
        self.assertFalse(score(self.GOLD, "no es json")["valid"])

    def test_answer_and_summary(self):
        gold = '{"action": "answer", "message": "hola", "steps": []}'
        self.assertTrue(score(gold, '{"action":"answer","message":"otra"}')["args"])
        self.assertFalse(score(gold, '{"action":"ask","message":"?"}')["action"])
        rep = summarize([("a", score(gold, '{"action":"answer","message":"x"}')), ("b", score(gold, "x"))])
        self.assertEqual(rep["overall"]["args"], 50.0)

    def test_args_match_ignores_names(self):
        self.assertTrue(args_match({"algorithm": "native:buffer", "output_name": "A"},
                                   {"algorithm": "native:buffer", "output_name": "B"}))
        self.assertTrue(args_match({"expression": '"POB" > 100'}, {"expression": "POB  >  100"}))


if __name__ == "__main__":
    unittest.main()
