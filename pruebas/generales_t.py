"""Herramientas generales y recetas (2.31.0) sin QGIS: rutas, ida y vuelta viejo↔general, recetas, prompt v7 igual.

    python3 pruebas/generales_t.py
"""
import json
import os
import sys
import types
from unittest.mock import MagicMock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class _Mod(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        m = MagicMock(name=name)
        setattr(self, name, m)
        return m


for _n in ("qgis", "qgis.core", "qgis.gui", "qgis.analysis", "qgis.utils", "qgis.PyQt", "qgis.PyQt.QtCore",
           "qgis.PyQt.QtGui", "qgis.PyQt.QtWidgets", "processing"):
    sys.modules[_n] = _Mod(_n)

from owen.core import recipes, toolset  # noqa: E402
from owen.core.router import tools_text  # noqa: E402
from owen.core.scoring import score  # noqa: E402
from owen.tools.qgis_tools import QgisTools  # noqa: E402

reg = QgisTools(MagicMock()).registry
CALLS = []
for name in reg.names():          # las viejas sólo anotan con qué las llamaron
    if name not in toolset.GENERAL and name not in toolset.RECIPE_TOOLS:
        reg.get(name).func = (lambda n: (lambda **kw: CALLS.append((n, kw)) or {"message": "ok " + n}))(name)

ok = bad = 0


def check(cond, label):
    global ok, bad
    if cond:
        ok += 1
    else:
        bad += 1
        print("MAL:", label)


# 1. Cada ruta apunta a una herramienta que existe y sus renombres/fijos son parámetros reales.
for g, spec in toolset.GENERAL.items():
    check(g in reg.names(), "registrada %s" % g)
    for value, (old, fixed, ren) in spec["routes"].items():
        known = {p.name for p in reg.get(old).params}
        check(set(fixed) <= known and set(ren.values()) <= known, "%s/%s → %s: %s %s" % (g, value, old, fixed, ren))

# 2. Ida y vuelta: viejo → general → (expand) → el mismo viejo con los mismos argumentos.
CASES = [
    ("download_inegi_charts", {"codes": ["F14B24"]}),
    ("download_inegi_charts", {"area": "Municipios"}),
    ("download_sgm_charts", {"codes": ["G14-C67"], "vectorize": True, "labels": True}),
    ("download_sgm_charts", {"area": "Cuenca", "scale": "250000"}),
    ("download_smn_data", {"stations": ["28001"], "kinds": ["normales"]}),
    ("download_smn_stations", {"force": True}),
    ("download_marco_geo", {"states": ["Tamaulipas"], "levels": ["municipios"], "load": True}),
    ("download_cem", {"codes": ["F14B24"]}),
    ("download_cem", {"state": "Colima"}),
    ("download_country_sheets", {"country": "peru", "codes": ["24-k"], "themes": ["curvas"]}),
    ("download_country_sheets", {"country": "brasil", "codes": ["SF-23-Y-C-IV"]}),
    ("load_inegi_layers", {"what": "curvas de nivel", "codes": ["F14B24"]}),
    ("load_sgm_layers", {"what": "fallas", "all": True}),
    ("load_country_layers", {"what": "ríos", "country": "argentina"}),
    ("load_country_layers", {"what": "ríos"}),
    ("show_inegi_index", {"zoom": True}),
    ("show_sgm_index", {"scale": "250000"}),
    ("show_smn_stations", {"situacion": "operando", "estado": "Tamaulipas"}),
    ("show_country_index", {"country": "colombia", "refresh": True}),
    ("list_inegi_downloads", {}),
    ("list_country_downloads", {"country": "peru"}),
    ("list_country_downloads", {}),
    ("list_cem_downloads", {}),
    ("inegi_charts_for_area", {"area": "Cuenca"}),
    ("smn_stations_for_area", {"area": "Cuenca", "situacion": "operando"}),
    ("set_layer_style", {"layer": "Ríos", "fill_color": "azul", "stroke_width": 0.5}),
    ("set_categorized_style", {"layer": "Uso de suelo", "field": "tipo", "ramp": "Set2"}),
    ("set_graduated_style", {"layer": "Municipios", "field": "pob", "classes": 5, "method": "jenks"}),
    ("set_heatmap_style", {"layer": "Pozos", "weight_field": "gasto", "radius_mm": 8}),
    ("set_proportional_symbols", {"layer": "Localidades", "field": "pob", "max_size": 12}),
    ("set_raster_style", {"layer": "mde", "ramp": "Spectral", "band": 1}),
    ("auto_style", {"layer": "Ríos", "labels": True}),
    ("add_layout_label", {"text": "Mapa de pendientes", "position": "arriba-centro", "font_size": 20}),
    ("add_layout_legend", {"title": "Simbología", "layers": ["Ríos"]}),
    ("add_layout_scalebar", {"units": "km"}),
    ("add_layout_north_arrow", {"size_mm": 12, "position": "arriba-derecha"}),
    ("add_layout_picture", {"path": "C:/logo.png", "width_mm": 20}),
    ("add_layout_shape", {"shape": "rectangulo", "around_item": "leyenda"}),
    ("add_map_grid", {"interval": 0.05}),
    ("add_layout_map", {"extent_layer": "Cuenca"}),
    ("list_layouts", {}),
    ("rename_layout", {"new_name": "Final", "layout": "Mapa 1"}),
    ("delete_layout", {"layout": "Borrador"}),
    ("list_layout_items", {}),
]
for old, args in CASES:
    g, gargs = toolset.to_general(old, args)
    check(g in toolset.GENERAL, "%s sin general" % old)
    back = toolset.expand(g, gargs, reg)
    check(back == [(old, args)], "%s %s → %s %s → %s" % (old, args, g, gargs, back))
    del CALLS[:]
    reg.execute(g, gargs)               # ejecutarla directo llama a la vieja con lo mismo
    check(CALLS == [(old, reg.get(old).validate(args))], "ejecutar %s %s → %s" % (g, gargs, CALLS))
    # el autoexamen cuenta igual la forma vieja y la general
    gold = json.dumps({"action": "tools", "message": "", "steps": [{"tool": old, "args": args}]})
    pred = json.dumps({"action": "tools", "message": "", "steps": [{"tool": g, "args": gargs}]})
    sc = score(gold, pred)
    check(sc["tools"] and sc["args"], "autoexamen %s: %s" % (old, sc))

# 3. Grafías del selector y errores claros.
check(toolset.expand("download_data", {"source": "Brasil", "codes": ["SF-23"]}, reg)
      == [("download_country_sheets", {"codes": ["SF-23"], "country": "brasil"})], "Brasil")
check(toolset.expand("show_data_index", {"source": "INEGI"}, reg) == [("show_inegi_index", {})], "INEGI")
check(toolset.expand("add_layout_item", {"kind": "norte"}, reg) == [("add_layout_north_arrow", {})], "norte")
check(toolset.expand("download_data", {"source": "peru", "area": "Cuenca"}, reg)[0][0] == "download_data",
      "área no aplica a Perú: se queda general")
try:
    reg.execute("download_data", {"source": "peru", "area": "Cuenca"})
    check(False, "debía fallar área en Perú")
except Exception as exc:  # noqa: BLE001
    check("no aplica" in str(exc), "mensaje: %s" % exc)
try:
    reg.execute("download_data", {"source": "chile"})
    check(False, "debía fallar Chile")
except Exception as exc:  # noqa: BLE001
    check("source" in str(exc), "mensaje chile: %s" % exc)
del CALLS[:]
res = reg.execute("list_downloads", {})
check([c[0] for c in CALLS] == ["list_inegi_downloads", "list_sgm_downloads", "list_smn_downloads",
                                "list_marco_downloads", "list_census_downloads", "list_cem_downloads", "list_land_use_downloads", "list_conabio_downloads", "list_ssn_downloads", "list_country_downloads"],
      "todas las descargas: %s" % CALLS)
check(toolset.expand("list_downloads", {"source": "todas"}, reg)[0][0] == "list_downloads", "todas se queda")

# 4. Recetas: existen sus herramientas y sus argumentos son válidos.
for r in recipes.recipes():
    steps = recipes.expand(r["name"], ["F14B24"], "mde", "Práctica 1", {"interval": 10})
    for s in steps:
        try:
            reg.get(s["tool"]).validate(s["args"])
            check(True, "")
        except Exception as exc:  # noqa: BLE001
            check(False, "receta %s paso %s: %s" % (r["name"], s, exc))
check(recipes.find("pendientes")["name"] == "pendientes_carta", "buscar por palabra")
check(recipes.find("Sombreado carta")["name"] == "sombreado_carta", "buscar con espacios")
exp = toolset.expand("run_recipe", {"name": "pendientes_carta", "codes": ["f14b24"]}, reg)
check([t for t, _a in exp] == ["download_inegi_charts", "load_inegi_layers", "interpolate", "reclassify_slope"]
      and exp[2][1]["layer"] == "Curvas de nivel F14B24", "receta expandida: %s" % exp)
check(toolset.expand("run_recipe", {"name": "pendientes_carta"}, reg) == [("run_recipe", {"name": "pendientes_carta"})],
      "receta sin clave: se queda para dar el error")
try:
    reg.execute("run_recipe", {"name": "pendientes_carta"})
    check(False, "debía pedir la clave")
except Exception as exc:  # noqa: BLE001
    check("clave" in str(exc), "mensaje receta: %s" % exc)

# 5. Lo que ve el modelo: API 1 (v7) igual que antes (sin generales); API 2 sin las viejas.
for req in ("descarga la carta F14B24", "pon una leyenda y la escala al layout", "pinta categorizado por tipo",
            "muestra el índice de cartas del SGM", "haz el climograma de la estación 28001"):
    t1 = tools_text(reg, req, True)
    t2 = tools_text(reg, req, True, api=2)
    check(not any(("- %s(" % g) in t1 or (" %s," % g) in t1 for g in list(toolset.GENERAL) + list(toolset.RECIPE_TOOLS)),
          "API 1 muestra una general: %s" % req)
    check(not any(("- %s(" % o) in t2 or (" %s," % o) in t2 for o in toolset.LEGACY), "API 2 muestra una vieja: %s" % req)
    check(len(t2) < len(t1) * 1.05, "API 2 no más largo: %s (%d vs %d)" % (req, len(t2), len(t1)))
    print("  %-48s API1 %5d car.  API2 %5d car." % (req, len(t1), len(t2)))
n1 = len(toolset.visible(reg.names(), 1))
n2 = len(toolset.visible(reg.names(), 2))
print("herramientas que ve el modelo: API 1 = %d, API 2 = %d" % (n1, n2))
print("OK %d, MAL %d" % (ok, bad))
sys.exit(1 if bad else 0)
