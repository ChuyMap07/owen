"""v0.4: enrutador de herramientas, nuevas reglas (renombrar, exportar, elementos de layout, estilos)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from copiloto.core.agent import ANSWER, Agent  # noqa: E402
from copiloto.core.paper import anchor_position, parse_anchor  # noqa: E402
from copiloto.core.router import CATEGORIES, categories_for, select_tools, tools_text  # noqa: E402
from copiloto.providers.hybrid import HybridProvider  # noqa: E402
from copiloto.providers.rules import RulesProvider, parse_intent  # noqa: E402
from copiloto.tools.registry import RISK_EDIT, Param, ToolRegistry  # noqa: E402

from test_core import run_turn  # noqa: E402

ALL = sorted({n for names in CATEGORIES.values() for n in names})


def full_registry():
    """Registro con todas las herramientas conocidas, aceptando cualquier argumento."""
    reg = ToolRegistry()
    calls = []
    for name in ALL:
        def make(name):
            def tool(**kw):
                calls.append((name, kw))
                return {"message": "%s ok" % name}
            return tool
        tool = make(name)
        reg.tool(name, "desc " + name, [], risk=RISK_EDIT)(tool)
        reg.get(name).validate = lambda args: dict(args or {})
    return reg, calls


class RouterTests(unittest.TestCase):
    def test_categories(self):
        self.assertIn("layout", categories_for("cambia el nombre del layout"))
        self.assertIn("procesos", categories_for("calcula la pendiente del DEM"))
        self.assertIn("estilo", categories_for("simbología graduada por población"))
        self.assertEqual(categories_for("hola"), ["vista", "estilo", "capas"])

    def test_select_and_code_hidden(self):
        chosen, rest = select_tools("renombra el layout", ALL)
        self.assertIn("rename_layout", chosen)
        self.assertIn("find_features", chosen)
        self.assertNotIn("run_processing", chosen)
        self.assertIn("run_processing", rest)
        self.assertNotIn("run_pyqgis", chosen + rest)
        chosen, rest = select_tools("renombra el layout", ALL, code_enabled=True)
        self.assertIn("run_pyqgis", chosen)

    def test_tools_text_shorter_than_all(self):
        reg, _ = full_registry()
        text = tools_text(reg, "pinta Jalisco de rojo")
        self.assertIn("OTRAS HERRAMIENTAS", text)
        self.assertLess(len(text), len(reg.describe_all()))

    def test_agent_uses_router(self):
        reg, _ = full_registry()
        a = Agent(reg.names(), reg.risk_of, lambda req: tools_text(reg, req))
        a.start_turn("exporta el layout a pdf")
        system = a.build_request("ctx")[0]["content"]
        self.assertIn("- export_layout(", system)
        self.assertNotIn("- set_raster_style(", system)


class AnchorTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_anchor("esquina inferior derecha"), "abajo-derecha")
        self.assertEqual(parse_anchor("arriba"), "arriba-centro")
        self.assertEqual(parse_anchor("al centro"), "centro")
        self.assertIsNone(parse_anchor("por ahí"))

    def test_position(self):
        self.assertEqual(anchor_position(279.4, 215.9, 50, 20, "abajo-derecha", 10), (219.4, 185.9))
        self.assertEqual(anchor_position(200, 100, 20, 10, "arriba-izquierda", 5), (5.0, 5.0))


class RulesV04Tests(unittest.TestCase):
    def run_text(self, text):
        reg, calls = full_registry()
        agent = Agent(reg.names(), reg.risk_of, reg.describe_all())
        d = run_turn(agent, HybridProvider(RulesProvider()), reg, text)
        return d, calls

    def test_rename_layout_keeps_case(self):
        d, calls = self.run_text('cambia el nombre del layout a "Mapa de Tamaulipas"')
        self.assertEqual(calls, [("rename_layout", {"new_name": "Mapa de Tamaulipas"})])
        self.assertEqual(d.kind, ANSWER)

    def test_rename_lienzo_and_layer(self):
        _d, calls = self.run_text("renombra el layout Mapa a Estados 2024")
        self.assertEqual(calls, [("rename_layout", {"new_name": "Estados 2024", "layout": "mapa"})])
        _d, calls = self.run_text("renombra la capa estados de mexico a Estados")
        self.assertEqual(calls, [("rename_layer", {"layer": "estados de mexico", "new_name": "Estados"})])

    def test_layout_elements(self):
        _d, calls = self.run_text('ponle un título que diga "Estados de México", leyenda, escala y norte')
        self.assertEqual([c[0] for c in calls], ["add_layout_label", "add_layout_legend",
                                                 "add_layout_scalebar", "add_layout_north_arrow"])
        self.assertEqual(calls[0][1]["text"], "Estados de México")

    def test_export_and_styles(self):
        self.assertEqual(self.run_text("exporta el layout a PDF")[1], [("export_layout", {"format": "pdf"})])
        _d, calls = self.run_text("simbología graduada de municipios por POBTOT en 5 clases")
        self.assertEqual(calls, [("set_graduated_style", {"layer": "municipios", "field": "pobtot", "classes": 5})])
        _d, calls = self.run_text("etiqueta la capa estados con NOMGEO")
        self.assertEqual(calls, [("set_labels", {"layer": "estados", "field": "nomgeo"})])

    def test_complex_goes_to_model(self):
        for text in ("calcula la pendiente del DEM y clasifícala en 5 rangos",
                     "pinta de rojo los municipios con más de 10000 habitantes"):
            self.assertEqual(parse_intent(text), (None, None), text)


if __name__ == "__main__":
    unittest.main()
