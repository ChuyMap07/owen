# Paletas de Sanzo Wada: núcleo (core/wada.py, sin QGIS) y reglas en es/en/pt/fr por el camino completo del chat.
import sys; import os as _o; _d=_o.path.dirname(_o.path.abspath(__file__)); sys.path[:0]=[_d, _o.path.dirname(_d)]
from bateria import CTX
from owen.core import wada, understand
from owen.providers.rules import parse_intent
from owen.providers.translate_rules import to_spanish

ok = fail = 0


def check(name, cond):
    global ok, fail
    ok += bool(cond); fail += not cond
    print("OK" if cond else "XX", name)


# núcleo
check("348 combinaciones y 159 colores", len(wada.palettes()) == 348 and len(wada.colors()) == 159)
check("combinación 1 = English Red + Cerulian Blue", [c["name"] for c in wada.palette(1)["colors"]] ==
      ["English Red", "Cerulian Blue"])
check("tamaños 2-4", sorted(set(len(p["colors"]) for p in wada.palettes())) == [2, 3, 4])
check("número en el texto", [wada.number_in(t) for t in ("combinación 120", "paleta #45", "n.º 7", "palette 300",
                                                          "combinacion 999")] == [120, 45, 7, 300, None])
fam = {c["name"]: c["family"] for c in wada.colors()}
check("familias: Burnt Sienna café, Cerulian Blue turquesa, Black negro, Hermosa Pink rosa",
      (fam["Burnt Sienna"], fam["Cerulian Blue"], fam["Black"], fam["Hermosa Pink"]) ==
      ("cafe", "turquesa", "negro", "rosa"))
top = wada.find("azules", limit=3)
check("«azules»: cada combinación trae azul", all(any(c["family"] == "azul" for c in p["colors"]) for p in top))
top = wada.find("terroso", limit=3)
check("«terroso»: cafés/ocres/olivas", all(any(c["family"] in ("cafe", "ocre", "oliva", "naranja") for c in p["colors"])
                                           for p in top))
check("tamaño estricto", all(len(p["colors"]) == 4 for p in wada.find("verde", size=4, limit=5)))
ids, hexes, names = wada.pick(7, "azules")
check("pick 7 azules: 7 colores distintos, mayoría azul/morado",
      len(set(hexes)) == 7 and sum(wada.family(h) in ("azul", "morado", "turquesa") for h in hexes) >= 5)
ids, hexes, names = wada.pick(3, "", 198)
check("pick con número usa esa combinación", ids == [198] and names == ["Burnt Sienna", "Apricot Yellow", "Green"])
r = wada.ramp(["#f9c1ce", "#ae5224"], 5)
check("degradado de 5 de claro a oscuro", len(r) == 5 and wada.lch(r[0])[0] > wada.lch(r[-1])[0])
check("color más oscuro para bordes", wada.lch(wada.darker("#5a82b3"))[0] < wada.lch("#5a82b3")[0])
check("créditos", "Sanzo Wada" in wada.CREDIT and _o.path.isfile(wada.CREDITS_FILE))

# reglas
A, F = "apply_color_palette", "find_color_palettes"
CASES = [
    ("es", "aplica la combinación 120 de Wada a municipios", A, {"palette": 120, "layers": ["municipios"]}),
    ("es", "estiliza el mapa con colores de Wada terrosos", A, {"query": "terroso"}),
    ("es", "usa la paleta 45 en rios y carreteras", A, {"palette": 45, "layers": ["rios", "carreteras"]}),
    ("es", "pinta municipios con la paleta de wada 7 por el campo NOMGEO", A,
     {"palette": 7, "layers": ["municipios"], "field": "NOMGEO"}),
    ("es", "muéstrame paletas de Wada con azules suaves", F, {"query": "azul suave"}),
    ("es", "¿qué combinaciones de Sanzo Wada hay con verdes de 3 colores?", F, {"query": "verde", "size": 3}),
    ("es", "aplica una paleta armónica a las capas", A, {}),
    ("es", "enséñame la combinación 300", F, {"query": "combinacion 300"}),
    ("es", "pinta rios con una paleta de Wada azul por el campo condicion", A,
     {"query": "azul", "layers": ["rios"], "field": "condicion"}),
    ("en", "apply Wada combination 120 to municipios", A, {"palette": 120, "layers": ["municipios"]}),
    ("en", "show me Sanzo Wada palettes with warm colours", F, {"query": "calido"}),
    ("pt", "aplique a paleta 45 de Wada em rios", A, {"palette": 45, "layers": ["rios"]}),
    ("pt", "mostre paletas de Wada com azuis", F, {"query": "azul"}),
    ("fr", "applique la combinaison 120 de Wada à municipios", A, {"palette": 120, "layers": ["municipios"]}),
    ("fr", "montre des palettes de Wada avec des verts", F, {"query": "verde"}),
    ("fr", "stylise la carte avec des couleurs de Wada douces", A, {"query": "suave"}),
    ("en", "style the map with earthy Wada colours", A, {"query": "terroso"}),
]
for lang, t, tool, args in CASES:
    sp = (understand.clean_keep(t, []) or t) if lang == "es" else to_spanish(t, lang, CTX)
    r = parse_intent(sp or t, CTX)
    steps = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    got = [(s["tool"], s["args"]) for s in steps]
    check("%s | %s -> %s" % (lang, t, got if got else str(r)[:120]), got == [(tool, args)])
# no deben activarse
for t in ("pinta municipios de rojo", "categoriza municipios por NOMGEO", "dale un estilo bonito a rios",
          "haz un mapa con colores pastel"):
    r = parse_intent(t, CTX)
    steps = (r[1] or {}).get("steps", []) if r and r[0] in ("plan", "workflow") else []
    check("sin Wada: %s" % t, not any(s["tool"] in (A, F) for s in steps))
print("%d/%d" % (ok, ok + fail))
