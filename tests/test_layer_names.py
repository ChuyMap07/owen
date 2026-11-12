"""Reconocer capas por cómo las nombra el usuario (sin QGIS)."""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from copiloto.core.guards import check_steps  # noqa: E402
from copiloto.core.schema import Step  # noqa: E402
from copiloto.core.text import best_layer, layer_score  # noqa: E402
from copiloto.providers.rules import RulesProvider  # noqa: E402

CTX = """- Rios_INEGI_2020 [id=rios_1] vector/LineString, campos: NOMBRE:String
- Escuelas primarias [id=esc_1] vector/Point, campos: NOM:String
- LOC_RUR_2020 [id=loc_1] vector/Point, campos: NOMGEO:String
- ne_10m_admin_0_countries [id=ne_1] vector/MultiPolygon, campos: NAME:String
- Estados de Mexico [id=estados_1] vector/MultiPolygon, campos: NOMGEO:String"""
NAMES = ["Rios_INEGI_2020", "Escuelas primarias", "LOC_RUR_2020", "ne_10m_admin_0_countries", "Estados de Mexico"]


def rules(text):
    out = json.loads(RulesProvider().chat([
        {"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):" + CTX},
        {"role": "user", "content": text}]))
    return [(s["tool"], s["args"]) for s in out.get("steps") or []]


class LayerNamesTest(unittest.TestCase):
    def test_scores(self):
        self.assertGreaterEqual(layer_score("los ríos", "Rios_INEGI_2020"), 0.9)
        self.assertGreaterEqual(layer_score("localidades rurales", "LOC_RUR_2020"), 0.9)
        self.assertGreaterEqual(layer_score("la capa de escuelas", "Escuelas primarias"), 0.9)
        self.assertGreaterEqual(layer_score("países", "ne_10m_admin_0_countries"), 0.8)
        self.assertGreaterEqual(layer_score("uso de suelo", "USV Serie VII"), 0.8)
        self.assertGreaterEqual(layer_score("municipios", "MUN_2020"), 0.8)
        self.assertEqual(layer_score("Escuelas primarias.shp", "Escuelas primarias"), 1.0)
        self.assertLess(layer_score("México", "Estados de Mexico"), 0.8)  # un lugar, no la capa
        self.assertLess(layer_score("jalisco", "Estados de Mexico"), 0.5)

    def test_best_layer(self):
        self.assertEqual(best_layer("rios", NAMES)[0], "Rios_INEGI_2020")
        self.assertEqual(best_layer("municipios", ["Municipios", "MUN_2020"])[0], "Municipios")
        self.assertIsNone(best_layer("hospitales", NAMES)[0])

    def test_rules_use_layer_names(self):
        self.assertEqual(rules("pinta los ríos de azul"), [("set_layer_color", {"layer": "rios_1", "color": "azul"})])
        self.assertEqual(rules("pinta las escuelas de rojo"),
                         [("set_layer_color", {"layer": "esc_1", "color": "rojo"})])
        self.assertEqual(rules("haz zoom a los ríos"), [("zoom_to_layer", {"layer": "rios_1"})])
        self.assertEqual(rules("prende las localidades rurales"),
                         [("set_layer_visibility", {"layer": "loc_1", "visible": True})])
        self.assertEqual(rules("oculta escuelas")[0][1]["layer"], "esc_1")
        self.assertEqual(rules("quita la capa de escuelas primarias")[0], ("remove_layer", {"layer": "esc_1"}))
        # Un lugar sigue buscándose como entidad
        self.assertEqual(rules("pinta jalisco de verde"), [("find_features", {"text": "jalisco"})])
        self.assertEqual(rules("pinta mexico de verde")[0][0], "find_features")

    def test_guards_accept_layer_names(self):
        ok = check_steps("pinta los ríos de azul", [Step("set_layer_color", {"layer": "rios_1", "color": "azul"})], CTX)
        self.assertIsNone(ok)
        self.assertIsNone(check_steps("oculta los ríos", [Step("set_layer_visibility", {"layer": "rios"})], CTX))
        self.assertIsNotNone(check_steps("pinta jalisco de azul",
                                         [Step("set_layer_color", {"layer": "estados_1", "color": "azul"})], CTX))
        self.assertIsNotNone(check_steps("oculta hospitales", [Step("set_layer_visibility", {"layer": "hospitales"})],
                                         CTX))


if __name__ == "__main__":
    unittest.main()
