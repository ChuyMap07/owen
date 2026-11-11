"""Planificador de listas de tareas (puro)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from copiloto.core.planner import plan_tasks, split_tasks  # noqa: E402

CTX = """SRC del mapa: EPSG:6372
- Cuenca Rio Lerma [id=Cuenca_1] vector/MultiPolygon, SRC EPSG:6372, visible, 1 entidades
- MDE 15m [id=MDE_2] raster, SRC EPSG:6372, visible
- Red hidrografica [id=Red_3] vector/MultiLineString, SRC EPSG:6372, visible, 900 entidades
- USV Serie VII [id=USV_4] vector/MultiPolygon, SRC EPSG:6372, visible, 3000 entidades
- Localidades [id=Loc_5] vector/Point, SRC EPSG:4326, visible, 400 entidades"""

REQUEST = """Inspecciona todos los archivos.
Comprueba sus sistemas de coordenadas.
Organiza las capas en grupos.
Calcula pendientes del terreno.
Genera un sombreado del relieve.
Calcula la densidad de drenaje.
Calcula estadísticas de uso de suelo y vegetación dentro de la cuenca.
Identifica las localidades próximas a la red hidrográfica.
Genera mapas temáticos de los resultados.
Guarda todos los productos en una estructura organizada de carpetas."""


class PlannerTests(unittest.TestCase):
    def test_split(self):
        self.assertEqual(len(split_tasks(REQUEST)), 10)
        self.assertEqual(len(split_tasks(REQUEST.replace("\n", " "))), 10)

    def test_full_plan_roles(self):
        plan = plan_tasks(REQUEST, CTX)
        tools = [s["tool"] for s in plan["steps"]]
        self.assertEqual(tools, ["list_layers", "crs_report", "run_processing", "run_processing", "drainage_density",
                                 "landuse_stats", "near_features", "thematic_maps", "organize_layers",
                                 "save_products"])
        args = {s["tool"]: s["args"] for s in plan["steps"]}
        self.assertEqual(args["drainage_density"], {"rivers": "Red_3", "basin": "Cuenca_1"})
        self.assertEqual(args["landuse_stats"], {"landuse": "USV_4", "basin": "Cuenca_1"})
        self.assertEqual(args["near_features"]["layer"], "Loc_5")
        self.assertEqual(plan["steps"][2]["args"]["parameters"]["INPUT"], "MDE_2")
        self.assertIn("Pendiente", args["thematic_maps"]["layers"])
        self.assertEqual(args["thematic_maps"]["context_layer"], "Cuenca_1")

    def test_distance_and_missing_role(self):
        plan = plan_tasks("Revisa las capas. Calcula pendientes. Encuentra las localidades a menos de 2 km de los "
                          "ríos.", CTX)
        near = next(s for s in plan["steps"] if s["tool"] == "near_features")
        self.assertEqual(near["args"]["distance_m"], 2000)
        no_landuse = "\n".join(l for l in CTX.splitlines() if "USV" not in l)
        plan = plan_tasks(REQUEST, no_landuse)
        self.assertEqual(plan["action"], "ask")
        self.assertIn("uso de suelo", plan["message"])

    def test_not_a_list(self):
        self.assertIsNone(plan_tasks("pinta Jalisco de rojo", CTX))


if __name__ == "__main__":
    unittest.main()
