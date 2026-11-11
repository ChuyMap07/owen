"""Protecciones del plan con casos reales reportados por el usuario."""

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from copiloto.core.guards import check_steps  # noqa: E402
from copiloto.core.schema import Step  # noqa: E402
from copiloto.providers.rules import parse_intent  # noqa: E402

CONTEXT = ("SRC del mapa: EPSG:4326\nCapa activa: Mapa del mundo [id=Mapa_del_mundo_6caf]\n"
           "- Mapa del mundo [id=Mapa_del_mundo_6caf] vector/MultiPolygon, SRC EPSG:4326, visible, 240 entidades")


class GuardTests(unittest.TestCase):
    def test_copied_example_layer_rejected(self):
        steps = [Step("extract_to_new_layer", {"layer": "est_1", "field": "NOMGEO", "values": ["Jalisco"]})]
        msg = check_steps("selecciona a mexico y hazla una capa aparte", steps, CONTEXT)
        self.assertIn("no existe", msg)
        ok = [Step("extract_to_new_layer", {"layer": "Mapa_del_mundo_6caf", "field": "NAME", "values": ["Mexico"]})]
        self.assertIsNone(check_steps("selecciona a mexico y hazla una capa aparte", ok, CONTEXT))
        self.assertIsNone(check_steps("x", [Step("zoom_to_layer", {"layer": "capa activa"})], CONTEXT))
        self.assertIsNone(check_steps("x", [Step("zoom_to_layer", {"layer": "mapa del mundo"})], CONTEXT))

    def test_unrequested_undo_rejected(self):
        steps = [Step("undo_last_change", {})]
        self.assertIsNotNone(check_steps("puedes diferenciar mis 3 lienzos?", steps, CONTEXT))
        self.assertIsNone(check_steps("deshaz eso", steps, CONTEXT))

    def test_stale_algorithm_rejected(self):
        stale = [Step("run_processing", {"algorithm": "native:buffer", "parameters": {"INPUT": "capa activa"}})]
        self.assertIn("centroides", check_steps("saca los centroides a la capa de este lienzo", stale, CONTEXT))
        good = [Step("run_processing", {"algorithm": "native:centroids", "parameters": {"INPUT": "capa activa"}})]
        self.assertIsNone(check_steps("saca los centroides a la capa de este lienzo", good, CONTEXT))


class ReportedCasesRulesTests(unittest.TestCase):
    """Las 9 peticiones del archivo de fallos real ahora tienen regla."""

    def test_reported_phrases(self):
        cases = {
            "carga una capa de estados del complemento indices inegi": "load",
            "de quick maps service carga un mapa mundial": "basemap",
            "crea un layout tamaño carta orizontal, con guias de 2 y 6 mm de todas las direcciones": "layout",
            "creale un bufer a mi capa que tengo de 50 km": "buffer",
            "puedes diferenciar mis 3 lienzos?": "views",
            "como se llama mi lienzo activo": "views",
            "saca los centroides a la capa de este lienzo": "geoproc",
            "asiganale una simbologia bonita y un buen diseño a la capa del mundo": "pretty",
            "selecciona a mexico y hazla una capa aparte, que sea temporal": "extract",
            "ponle una cuadricula con buen diseño al mapa del layout": "grid",
        }
        for text, intent in cases.items():
            self.assertEqual(parse_intent(text)[0], intent, text)
        self.assertEqual(parse_intent("creale un bufer a mi capa que tengo de 50 km")[1]["layer"], "capa activa")


if __name__ == "__main__":
    unittest.main()


class SelfTestReportTests(unittest.TestCase):
    """Fallos del autoexamen reportado: el evaluador distingue errores reales de variantes válidas."""

    def score(self, gold, pred):
        from copiloto.core.scoring import score
        return score(json.dumps(gold), json.dumps(pred))["args"]

    def test_valid_variants_count_as_correct(self):
        tools = lambda steps: {"action": "tools", "message": "", "steps": steps}  # noqa: E731
        self.assertTrue(self.score(tools([{"tool": "rename_layer", "args": {"layer": "Rios_e361ed1f", "new_name": "X"}}]),
                                   tools([{"tool": "rename_layer", "args": {"layer": "rios", "new_name": "X"}}])))
        self.assertTrue(self.score(tools([{"tool": "set_graduated_style", "args": {"layer": "a", "field": "f",
                                                                                    "ramp": "Reds"}}]),
                                   tools([{"tool": "set_graduated_style", "args": {"layer": "a", "field": "f",
                                                                                    "ramp": "Red"}}])))
        self.assertTrue(self.score(tools([{"tool": "add_layout_guides", "args": {"offsets_mm": [2], "layout": "M"}}]),
                                   tools([{"tool": "add_layout_guides", "args": {"offsets_mm": [2], "edges": ["all"]}}])))
        self.assertTrue(self.score({"action": "answer", "message": "Capas…", "steps": []},
                                   tools([{"tool": "list_layers", "args": {}}])))

    def test_real_errors_still_fail(self):
        tools = lambda steps: {"action": "tools", "message": "", "steps": steps}  # noqa: E731
        gold = tools([{"tool": "run_processing", "args": {"algorithm": "native:countpointsinpolygon", "parameters": {
            "POLYGONS": "Estados_5ba3", "POINTS": "escuelas_9625"}}}])
        wrong = tools([{"tool": "run_processing", "args": {"algorithm": "native:countpointsinpolygon", "parameters": {
            "POLYGONS": "escuelas_9625", "POINTS": "escuelas_9625"}}}])
        self.assertFalse(self.score(gold, wrong))
        self.assertFalse(self.score(tools([{"tool": "find_features", "args": {"text": "rio lerma"}}]),
                                    tools([{"tool": "find_features", "args": {"text": "copiloto"}}])))

    def test_styling_is_not_processing(self):
        steps = [Step("run_processing", {"algorithm": "native:Graduated", "parameters": {"INPUT": "capa activa"}})]
        self.assertIn("simbología", check_steps("colorea 00mun graduado por poblacion", steps, CONTEXT))
        self.assertIn("proveedor:nombre", check_steps("haz algo raro",
                                                      [Step("run_processing", {"algorithm": "Graduated",
                                                                               "parameters": {}})], CONTEXT))

    def test_assistant_name_and_politeness(self):
        self.assertEqual(parse_intent("copiloto, colorea rio lerma de negro, por favor"),
                         ("paint", {"what": "rio lerma", "color": "negro"}))
        self.assertEqual(parse_intent("owen, pinta jalisco de rojo porfa")[0], "paint")
