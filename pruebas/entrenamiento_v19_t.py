"""Las herramientas que ve el modelo tienen ejemplos propios, los ejemplos del día a día son correctos y no se quedaron con ids fijos."""
import importlib
import json
from pathlib import Path
import random
import re
import sys

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "training"), str(root)]
import familias_diario as diario
import familias_seguimiento as sigue
from owen.core import toolset

versions = json.loads((root / "training/versiones.json").read_text(encoding="utf8"))
specs = {s["name"]: s for s in json.loads((root / "training/tool_specs.json").read_text(encoding="utf8"))}
ok = bad = 0


def check(name, cond, extra=""):
    global ok, bad
    ok, bad = ok + bool(cond), bad + (not cond)
    if not cond:
        print("FALLA", name, extra)


def cases_of(mod, rounds=8):
    for split in (0, 1, 2):
        rng = random.Random(split)
        for i in range(rounds):
            found = mod.examples(split, i, rng)
            if isinstance(found, tuple):
                yield from ((split, found[0], s) for _t, _q, _a, s in found[1])
            else:
                yield from ((split, c.context, c.steps) for c in found)


# 1. cada herramienta de un paso del día a día tiene sus frases por partición, distintas entre sí
for topic, (keys, tasks) in diario.TASKS.items():
    for tool, train, val, test, args in tasks:
        check("existe %s" % tool, tool in specs and tool in toolset.visible([tool], toolset.API_GENERAL), tool)
        check("frases de %s" % tool, len(train) >= 2 and len({*train, val, test}) == len(train) + 2, train)
        used = set(re.findall(r"{(\w+)}", " ".join((*train, val, test))))
        check("lugares de %s" % tool, used <= set(keys) | set(diario.VALUES) | set(diario.NUMBERS) | set(diario.PAIRS) | set(diario.LAYERS)
              | {"n", "n2", "n3", "m", "k5", "pct", "pct2", "scale", "iv", "mm", "az", "alt", "b1", "b2", "w1", "w2", "cm", "lat", "lon"} and not (used & set(diario.LAYERS)) - set(keys), used)

# 2. los ids salen del contexto, los valores cerrados son de los que acepta la herramienta y una capa no llega con su nombre
for mod in (diario, sigue):
    ids = set()
    for split, context, steps in cases_of(mod):
        here = re.findall(r"\[id=([^\]]+)\]", context)
        ids |= set(here)
        for index, s in enumerate(steps):
            for p in specs[s["tool"]]["params"]:
                v = s["args"].get(p["name"])
                if v is not None and p["enum"]:
                    check("%s.%s" % (s["tool"], p["name"]), v in p["enum"], v)
            for key in ("layer", "polygons", "points", "dem", "raster", "image", "mask", "overlay", "other_layer", "reference", "join", "basin", "before", "after", "outlet"):
                if key in s["args"]:
                    if mod is sigue and key == "layer" and index == 1 and steps[0]["tool"] == "clip_layer":
                        check("pintar el recorte", s["tool"] == "set_style" and s["args"][key] == "{paso-1.1}")
                        continue
                    check("id de %s en %s" % (key, s["tool"]), s["args"][key] in here, s["args"][key])
    check("ids variados en %s" % mod.PREFIX, len(ids) > 100, len(ids))

# 3. ninguna herramienta que ve el modelo se queda sin ejemplos escritos a mano, salvo las de esta lista, que trae el repaso de base
BASE = set("""
add_layout_item add_points_from_table batch_process classify_climate color_features compare_versions comparison_layout create_query_layer create_training_layer
create_virtual_layer db_tables describe_algorithm describe_tools download_biodiversity download_census_country download_mx_hazards field_report fill_open_window
find_features flood_zones georeference_image import_field_data import_map_pdf import_to_postgis inspect_layer list_app_actions list_color_ramps list_db_connections
list_layers list_map_views list_plugins make_climograph manage_layout map_point_shifts map_version_changes measure_point_shifts municipal_atlas ndvi_trend
open_plugin_tool prepare_field_project prepare_offline_data preview_db_sql preview_join preview_sql project_next_steps read_open_window remove_layer rename_layer
rename_map_view review_field_project run_app_action run_postgis_sql run_processing run_pyqgis run_recipe search_algorithms search_zone show_data_index
species_richness stream_order terrain_profile travel_time_area verify_result viewshed write_pyqgis_script zoom_to_features zoom_to_layer
""".split())
taught = {toolset.general_of(s["tool"]) or s["tool"] for info in versions.values() for f in info["familias"]
          for _split, _ctx, steps in cases_of(importlib.import_module("familias_" + f), 12) for s in steps}
seen = set(toolset.visible(list(specs), toolset.API_GENERAL))
check("sin ejemplos: agrégalas a una familia", not seen - taught - BASE, sorted(seen - taught - BASE))
check("ya tienen ejemplos: quítalas de BASE", not BASE & taught, sorted(BASE & taught))
print("OK %d BAD %d" % (ok, bad))
sys.exit(1 if bad else 0)
