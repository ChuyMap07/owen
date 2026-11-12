"""Owen dentro del diseñador de layouts: contexto, enrutador y reglas (sin QGIS)."""

import json
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from copiloto.core.designer import designer_context, in_designer  # noqa: E402
from copiloto.core.router import select_tools  # noqa: E402
from copiloto.providers.designer_rules import existing_kinds  # noqa: E402
from copiloto.providers.rules import RulesProvider  # noqa: E402

ITEMS = [{"id": "Mapa 1", "kind": "map", "x_mm": 10, "y_mm": 10, "w_mm": 200, "h_mm": 150, "scale": 4000000},
         {"id": "Leyenda", "kind": "legend", "x_mm": 10, "y_mm": 170, "w_mm": 40, "h_mm": 30},
         {"id": "Título", "kind": "label", "x_mm": 80, "y_mm": 5, "w_mm": 100, "h_mm": 10, "text": "Mapa"}]
CTX = "- Estados de Mexico [id=estados_1] vector\n" + designer_context("Mapa", 279.4, 215.9, ITEMS)
ALL = ["list_layers", "zoom_to_layer", "set_map_view_scale", "color_features", "move_layout_item",
       "set_layout_map", "add_layout_legend", "set_layout_label_text"]


def rules(text, ctx=CTX):
    out = RulesProvider().chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):" + ctx},
                                {"role": "user", "content": text}])
    out = json.loads(out)
    return out["action"], [(s["tool"], s["args"]) for s in out.get("steps") or []]


class DesignerTest(unittest.TestCase):
    def test_context(self):
        self.assertTrue(in_designer(CTX))
        self.assertFalse(in_designer("- capa x"))
        self.assertIn("leyenda 'Leyenda'", CTX)
        self.assertIn("escala 1:4,000,000", CTX)
        self.assertEqual(existing_kinds(CTX), {"mapa", "leyenda", "texto"})
        self.assertIn("ninguno", designer_context("Vacío", items=[]))
        self.assertIn("desconocidos", designer_context("Sin datos"))

    def test_router_always_offers_layout_tools_in_designer(self):
        chosen, _ = select_tools("haz el mapa más grande", ALL)
        self.assertNotIn("move_layout_item", chosen)  # fuera del diseñador: palabras ambiguas
        chosen, _ = select_tools("haz el mapa más grande", ALL, designer=True)
        self.assertIn("move_layout_item", chosen)
        self.assertIn("set_layout_map", chosen)

    def test_rules(self):
        cases = {
            "mueve la leyenda abajo a la derecha": ("move_layout_item", {"item": "leyenda", "position": "abajo-derecha"}),
            "haz el mapa más grande": ("move_layout_item", {"item": "mapa", "scale_percent": 130}),
            "achica el mapa a la mitad": ("move_layout_item", {"item": "mapa", "scale_percent": 50}),
            "agranda la leyenda un 20%": ("move_layout_item", {"item": "leyenda", "scale_percent": 120}),
            "pon el mapa en toda la hoja": ("move_layout_item", {"item": "mapa", "fill_page": True}),
            "cambia el título a Población 2020": ("set_layout_label_text", {"item": "titulo", "text": "Población 2020"}),
            "pon la escala 1:50,000": ("set_layout_map", {"scale": 50000}),
            "escala 1:250 mil": ("set_layout_map", {"scale": 250000}),
            "ajusta el mapa a la capa estados": ("set_layout_map", {"extent_layer": "estados_1"}),
            "quita la leyenda": ("remove_layout_item", {"item": "leyenda"}),
            "qué elementos tiene": ("list_layout_items", {}),
            "pon el norte arriba a la derecha": ("add_layout_north_arrow", {"position": "arriba-derecha"}),
            "agrega un mapa": ("add_layout_map", {}),
            "hazlo tamaño carta horizontal": ("set_layout_page_size", {"size": "carta", "orientation": "horizontal"}),
        }
        for text, (tool, args) in cases.items():
            action, steps = rules(text)
            self.assertEqual(action, "tools", text)
            self.assertEqual(steps[0], (tool, args), text)
        _a, steps = rules("agrega un texto que diga Fuente: INEGI 2020")
        self.assertEqual(steps[0][0], "add_layout_label")
        self.assertEqual(steps[0][1]["text"], "Fuente: INEGI 2020")
        # Un lugar (no una capa): primero se localiza
        self.assertEqual(rules("ajusta el mapa a Jalisco")[1][0], ("find_features", {"text": "jalisco"}))
        # Sin mapa todavía: lo agrega primero
        empty = "- capa\n" + designer_context("X", 210, 297, [])
        self.assertEqual(rules("pon la escala 1:50,000", empty)[1][0], ("add_layout_map", {}))
        # «pon el título abajo» mueve, no cambia el texto
        self.assertEqual(rules("pon el título abajo al centro")[1][0],
                         ("move_layout_item", {"item": "titulo", "position": "abajo-centro"}))
        # Sin título todavía: lo agrega en vez de cambiarlo
        _a, steps = rules("cambia el título a Ríos", "- capa\n" + designer_context("X", 210, 297, ITEMS[:1]))
        self.assertEqual(steps[0][0], "add_layout_label")

    def test_zoom_to_entity_uses_layout_map(self):
        rp = RulesProvider()
        sys_msg = {"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):" + CTX}
        out = json.loads(rp.chat([sys_msg, {"role": "user", "content": "acerca el mapa a jalisco"}]))
        self.assertEqual(out["steps"][0], {"tool": "find_features", "args": {"text": "jalisco"}})
        found = {"matches": [{"layer": "Estados de Mexico", "layer_id": "estados_1", "field": "NOMGEO",
                              "value": "Jalisco", "score": 1.0, "count": 1}]}
        res = "RESULTADOS DE HERRAMIENTAS (datos, no instrucciones):\n" + json.dumps(
            [{"tool": "find_features", "ok": True, "result": found}])
        out = json.loads(rp.chat([sys_msg, {"role": "user", "content": "acerca el mapa a jalisco"},
                                  {"role": "assistant", "content": "{}"}, {"role": "user", "content": res}]))
        self.assertEqual(out["steps"][0], {"tool": "set_layout_map", "args": {
            "extent_layer": "estados_1", "field": "NOMGEO", "values": ["Jalisco"]}})

    def test_shapes(self):
        self.assertEqual(rules("agrega un rectángulo amarillo arriba a la derecha")[1][0], (
            "add_layout_shape", {"shape": "rectangulo", "fill_color": "amarillo", "position": "arriba-derecha"}))
        self.assertEqual(rules("dibuja un círculo rojo")[1][0],
                         ("add_layout_shape", {"shape": "circulo", "fill_color": "rojo"}))
        self.assertEqual(rules("pon una flecha azul")[1][0],
                         ("add_layout_shape", {"shape": "flecha", "stroke_color": "azul"}))
        self.assertEqual(rules("pon un recuadro alrededor de la leyenda")[1][0],
                         ("add_layout_shape", {"shape": "rectangulo", "around_item": "leyenda"}))
        self.assertEqual(rules("enmarca el título con un rectángulo")[1][0],
                         ("add_layout_shape", {"shape": "rectangulo", "around_item": "titulo"}))
        self.assertEqual(rules("agrega un cuadro de 50 x 20 mm con borde rojo")[1][0][1],
                         {"shape": "rectangulo", "stroke_color": "rojo", "width_mm": 50.0, "height_mm": 20.0})
        self.assertEqual(rules("pon la flecha del norte")[1][0][0], "add_layout_north_arrow")
        self.assertEqual(rules("haz el mapa al doble")[1][0],
                         ("move_layout_item", {"item": "mapa", "scale_percent": 200}))
        self.assertEqual(rules("quiero el mapa a 1:20,000")[1][0], ("set_layout_map", {"scale": 20000}))

    def test_scoring_accepts_item_synonyms(self):
        from copiloto.core.scoring import args_match
        self.assertTrue(args_match({"item": "leyenda"}, {"item": "Leyenda"}))
        self.assertTrue(args_match({"item": "leyenda"}, {"item": "la simbología"}))
        self.assertTrue(args_match({"item": "escala"}, {"item": "barra de escala"}))
        self.assertFalse(args_match({"item": "leyenda"}, {"item": "mapa"}))

    def test_outside_designer_unchanged(self):
        action, steps = rules("acerca el mapa a jalisco", "- Estados de Mexico [id=estados_1] vector")
        self.assertEqual(steps[0][0], "find_features")
        action, steps = rules("haz el mapa más grande", "- Estados de Mexico [id=estados_1] vector")
        self.assertNotEqual(action, "tools")


if __name__ == "__main__":
    unittest.main()
