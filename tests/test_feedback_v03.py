"""Casos de la conversación real del usuario (v0.2) que fallaron."""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from copiloto.core.agent import ANSWER, CONFIRM, RETRY, Agent  # noqa: E402
from copiloto.core.paper import guide_positions, oriented, parse_paper  # noqa: E402
from copiloto.core.text import rank_candidates  # noqa: E402
from copiloto.providers.hybrid import HybridProvider  # noqa: E402
from copiloto.providers.rules import RulesProvider  # noqa: E402
from copiloto.tools.registry import RISK_EDIT, RISK_VIEW, Param, ToolRegistry  # noqa: E402

from test_core import run_turn  # noqa: E402

ESTADOS = ["Ciudad de México", "Tamaulipas", "México", "Jalisco"]


def registry():
    reg = ToolRegistry()
    calls = []
    target = [Param("layer", "string", ""), Param("field", "string", "", required=False),
              Param("values", "array", "", required=False), Param("expression", "string", "", required=False)]

    @reg.tool("find_features", "", [Param("text", "string", ""), Param("layer", "string", "", required=False),
                                    Param("field", "string", "", required=False)])
    def find_features(text, layer=None, field=None):
        calls.append(("find", text, layer))
        return {"matches": [{"layer": "Estados de Mexico", "layer_id": "est", "field": "NOMGEO", "value": v,
                             "score": s, "count": 1} for v, s in rank_candidates(text, ESTADOS)]}

    for name, risk in (("color_features", RISK_EDIT), ("select_features", RISK_VIEW),
                       ("zoom_to_features", RISK_VIEW)):
        def make(name):
            def tool(layer, field=None, values=None, expression=None, color=None):
                calls.append((name, values, color))
                return {"message": name}
            return tool
        params = target + ([Param("color", "string", "")] if name == "color_features" else [])
        reg.tool(name, "", params, risk=risk)(make(name))

    @reg.tool("extract_to_new_layer", "", target + [Param("output_name", "string", "", required=False)],
              risk=RISK_EDIT)
    def extract(layer, field=None, values=None, expression=None, output_name=None):
        calls.append(("extract", values, output_name))
        return {"message": "Creé la capa"}

    @reg.tool("set_layer_color", "", [Param("layer", "string", ""), Param("color", "string", "")], risk=RISK_EDIT)
    def set_layer_color(layer, color):
        calls.append(("set_layer_color", layer))
        return {"message": "toda la capa"}

    @reg.tool("set_layout_page_size", "", [Param("layout", "string", "", required=False),
                                           Param("size", "string", "", required=False),
                                           Param("orientation", "string", "", required=False)], risk=RISK_EDIT)
    def page(layout=None, size=None, orientation=None):
        calls.append(("page", size))
        return {"message": "hoja %s" % size}

    @reg.tool("add_layout_guides", "", [Param("offsets_mm", "array", ""), Param("layout", "string", "", required=False),
                                        Param("edges", "array", "", required=False)], risk=RISK_EDIT)
    def guides(offsets_mm, layout=None, edges=None):
        calls.append(("guides", offsets_mm, edges))
        return {"message": "guías"}

    return reg, calls


class ConversationTests(unittest.TestCase):
    def turn(self, text):
        reg, calls = registry()
        agent = Agent(reg.names(), reg.risk_of, reg.describe_all())
        return run_turn(agent, HybridProvider(RulesProvider()), reg, text), calls

    def test_paint_city_not_whole_layer(self):
        d, calls = self.turn("pinta la ciudad de mexico color azul")
        self.assertEqual(d.kind, ANSWER)
        self.assertIn(("color_features", ["Ciudad de México"], "azul"), calls)
        self.assertNotIn("set_layer_color", [c[0] for c in calls])

    def test_select_and_extract_tamaulipas(self):
        d, calls = self.turn("de mi capa de estados selecciona tamaulipas y creame una capa solo con ese estado, "
                             "manten las otras")
        self.assertEqual(calls[0], ("find", "tamaulipas", "estados"))
        self.assertIn(("select_features", ["Tamaulipas"], None), calls)
        self.assertIn(("extract", ["Tamaulipas"], "Tamaulipas"), calls)

    def test_layout_letter_and_guides(self):
        d, calls = self.turn("mi layout lo quiero tamaño carta y lineas guias de 2 y 6 mm de todas direcciones")
        self.assertEqual(calls, [("page", "carta"), ("guides", [2.0, 6.0], None)])


class GuardTests(unittest.TestCase):
    def test_whole_layer_color_rejected_for_place(self):
        reg, _ = registry()
        a = Agent(reg.names(), reg.risk_of, reg.describe_all())
        a.start_turn("pinta la ciudad de mexico color azul")
        plan = json.dumps({"action": "tools", "message": "", "steps": [
            {"tool": "set_layer_color", "args": {"layer": "Estados", "color": "blue"}}]})
        self.assertEqual(a.on_model_output(plan).kind, RETRY)
        self.assertIn("PLAN RECHAZADO", a.messages[-1]["content"])
        a.start_turn("pinta toda la capa de azul")
        self.assertEqual(a.on_model_output(plan).kind, CONFIRM)


class PaperTests(unittest.TestCase):
    def test_letter(self):
        self.assertEqual(parse_paper("Carta")[1], (215.9, 279.4))
        self.assertEqual(parse_paper("letter")[0], "carta")
        self.assertEqual(oriented((215.9, 279.4), "horizontal"), (279.4, 215.9))

    def test_guides_all_edges(self):
        pos = guide_positions(215.9, 279.4, [2, 6])
        self.assertEqual(len(pos), 8)
        self.assertIn(("horizontal", 277.4), pos)
        self.assertIn(("vertical", 209.9), pos)
        self.assertEqual(guide_positions(100, 100, [5], ["top"]), [("horizontal", 5.0)])


if __name__ == "__main__":
    unittest.main()
