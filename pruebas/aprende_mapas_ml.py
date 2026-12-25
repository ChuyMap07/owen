"""¿Entiende Owen peticiones de mapas que nadie le escribió? Paletas de Wada por el camino completo del chat y, para lo que
llega al modelo, que el enrutador siempre le describa las herramientas de mapas (capas, lugares y palabras de otros países)."""
import json
import os
import random
import re
import sys
os.environ["OWEN_STRICT_RULES"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE), os.path.join(os.path.dirname(HERE), "training")]
from lote2_usuario_ml import CTX, Modelo
from owen.core import map_style, toolset, wada
from owen.core import router as R
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider

ok = fail = 0


def check(name, cond, extra=""):
    global ok, fail
    ok, fail = ok + bool(cond), fail + (not cond)
    if not cond:
        print("FALLA", name, extra)


LAY = CTX.replace("Layouts: ninguno", "Layouts:\n- layout 'Mapa': 1 página(s), 279.4 x 215.9 mm, 0 guías")
chat = HybridProvider(RulesProvider(), Modelo())
D, E, P, A = "design_map", "edit_layout_page", "make_population_map", "apply_color_palette"
CASES = [
    ("es", CTX, "haz un mapa bonito con una paleta de Wada en verdes", [(D, {"palette": "verde"})]),
    ("es", CTX, "quiero un mapa oscuro con la combinación 45 de Wada", [(D, {"palette": "45", "style": "oscuro"})]),
    ("es", CTX, "haz un mapa vertical tamaño a3 con la combinación 12 de Wada",
     [(D, {"palette": "12", "size": "a3", "orientation": "vertical"})]),
    ("es", CTX, "haz el mapa de la población de México por estado con la combinación 200 de Wada", [(P, {"colors": "wada 200"})]),
    ("es", CTX, "aplica la combinación 120 de Wada a municipios", [(A, {"palette": 120})]),
    ("es", LAY, "ponle al layout la combinación 120 de Wada", [(E, {"palette": "120"})]),
    ("es", LAY, "usa en el layout la paleta de Wada 77 y pon el título en rojo",
     [(E, {"palette": "77"}), ("edit_layout_item", {"item": "titulo"})]),
    ("es", LAY, "quita la paleta de Wada del layout", [(E, {"palette": "no"})]),
    ("en", CTX, "make a map of the population of Mexico by state with Wada combination 120", [(P, {"colors": "wada 120"})]),
    ("en", CTX, "make a beautiful map with a soft blue Wada palette", [(D, {"palette": "azul suave"})]),
    ("pt", CTX, "faça um mapa bonito com a paleta 45 de Wada", [(D, {"palette": "45"})]),
    ("fr", CTX, "fais une belle carte avec des couleurs de Wada vertes", [(D, {"palette": "verde"})]),
]
for lang, ctx, text, want in CASES:
    chat.reply_lang = lang
    r = json.loads(chat.chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + ctx},
                              {"role": "user", "content": text}]))
    got = [(s["tool"], s["args"]) for s in r.get("steps") or []]
    check(text, len(got) == len(want) and all(g[0] == w[0] and all(g[1].get(k) == v for k, v in w[1].items())
                                              for g, w in zip(got, want)), got or r.get("message"))

# colores: contraste suficiente, clases en orden y las 348 combinaciones en todos los estilos
for pid in range(1, wada.TOTAL + 1):
    for style in map_style.STYLES:
        st, _text = map_style.with_palette(style, str(pid))
        L = [wada.hex_to_lab(h)[0] for h in st["ramp"]]
        check("degradado %s %s" % (pid, style), len(L) == 5 and abs(L[0] - L[-1]) >= 35 and
              (L == sorted(L) or L == sorted(L, reverse=True)), [round(x) for x in L])
        back, line = (wada.hex_to_lab(h)[0] for h in (st["map"], st["line"]))
        check("línea sobre el fondo %s %s" % (pid, style), abs(back - line) >= 25, (st["map"], st["line"]))
try:
    map_style.with_palette("claro", "999")
    check("combinación que no existe", False)
except ValueError:
    check("combinación que no existe", True)

# lo que llega al modelo: siempre con la descripción de la herramienta que necesita
import familias_mapas as F
from specs import load_registry
registry = load_registry(os.path.join(os.path.dirname(HERE), "training", "tool_specs.json"))
names = toolset.visible(registry.names(), 2)
for split in range(3):
    for i in range(4):
        for case in F.examples(split, i, random.Random(100 * split + i)):
            for s in case.steps:
                registry.get(s["tool"]).validate(s["args"])
            chosen, _rest = R.select_tools(case.request, names, True, api=2, maps=R.map_tools(case.request, case.context),
                                            tasks=R.task_tools(case.request, case.context))
            lost = {s["tool"] for s in toolset.steps_to_general(case.steps)} - set(chosen)
            check("descrita: " + case.request, not lost, lost)
import preparar_mapas as M
for mod, _rounds in M.families():            # atlas, animaciones, CAD y las que vengan después
    if M.describes(mod):                     # ésas enseñan justo a pedir la descripción cuando falta
        continue
    for split in range(3):
        for case in [c for i in range(3) for c in M.cases(mod.examples(split, i, random.Random(100 * split + i)))] + M.cases(mod.reserved()):
            chosen, _rest = R.select_tools(case.request, names, True, api=2, maps=R.map_tools(case.request, case.context),
                                            tasks=R.task_tools(case.request, case.context))
            check("descrita: " + case.request, not {s["tool"] for s in toolset.steps_to_general(case.steps)} - set(chosen))
for case in F.reserved():
    chosen, _rest = R.select_tools(case.request, names, True, api=2, maps=R.map_tools(case.request, case.context),
                                            tasks=R.task_tools(case.request, case.context))
    check("examen: " + case.request, not {s["tool"] for s in toolset.steps_to_general(case.steps)} - set(chosen))
# y no se mete donde no va
for text in ("calcula la pendiente del MDE", "agrega un mapa base de satélite", "haz un mapa de calor de escuelas", "haz un mapa de pendientes",
             "descarga la carta F14B24", "selecciona los municipios con más de 5000 habitantes", "acércate a Colima",
             "make a heat map of schools", "une la tabla con municipios"):
    check("no es de mapas con diseño: " + text, not R.map_tools(text, CTX))
print("%d/%d" % (ok, ok + fail))
sys.exit(bool(fail))
