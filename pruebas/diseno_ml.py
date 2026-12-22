"""Mapa con diseño (design_map, 2.48.0) sin QGIS: estilos legibles, medidas, nombres de clases y reglas en es/en/pt/fr.
Correr desde la raíz: python3 pruebas/diseno_ml.py"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import map_style as S
from owen.providers.priority import translate
from owen.providers.rules import parse_intent

ok = bad = 0


def check(name, got, want=True):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", got, "esperado", want)


def lum(c):
    v = [int(c[i:i + 2], 16) / 255.0 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contrast(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


for key, st in S.STYLES.items():
    check(key + ": texto legible", contrast(st["ink"], st["page"]) >= 7)
    check(key + ": texto secundario legible", contrast(st["muted"], st["page"]) >= 4.5)
    check(key + ": acento legible", contrast(st["accent"], st["page"]) >= 3)
    check(key + ": nombres sobre los rellenos", min(contrast(st["ink"], c) for c in st["fills"]) >= 4.5)
    check(key + ": claves completas", set(S.STYLES["claro"]) - {"coast"} - set(st), set())
# cada bloque cabe en la hoja y no se encima, en papel y en pantalla
PAGES = [(279.4, 215.9, False), (215.9, 279.4, False), (420, 297, False), (841, 1189, False), (148, 210, False)] + \
    [(w, h, True) for w, h in S.SCREENS.values()]
for pw, ph, screen in PAGES:
    k = S.unit(pw, ph, screen)
    for sub in (False, True):
        for inset in (False, True):
            for lines in (1, 2):
                b = S.frames(pw, ph, k, sub, inset, lines, 8)
                tag = "%sx%s %s %s %s" % (pw, ph, sub, inset, lines)
                check("dentro " + tag, all(r[0] >= 0 and r[1] >= 0 and r[2] > 0 and r[0] + r[2] <= pw + .01 and
                                           r[1] + r[3] <= ph + .01 for n, r in b.items() if n != "side"))
                names = [n for n in ("title", "subtitle", "map", "legend", "inset", "scale", "source", "made") if n in b]
                over = [(m, n) for i, m in enumerate(names) for n in names[i + 1:]
                        if b[m][0] < b[n][0] + b[n][2] - .01 and b[n][0] < b[m][0] + b[m][2] - .01
                        and b[m][1] < b[n][1] + b[n][3] - .01 and b[n][1] < b[m][1] + b[m][3] - .01]
                check("sin encimarse " + tag, over, [])
                check("el mapa manda " + tag, b["map"][2] * b["map"][3] >= (0.25 if screen else 0.36) * pw * ph)
# clases
check("miles", S.range_label(731391, 1664240.4), "731\u202f391 – 1\u202f664\u202f240")
check("miles en", S.range_label(731391, 1664240.4, "en"), "731,391 – 1,664,240")
check("decimales", S.range_label(0.12, 0.345), "0.12 – 0.34" if "%.2f" % 0.345 == "0.34" else "0.12 – 0.35")
check("automática", S.is_auto_label("731391 - 1664240.4"))
check("escrita a mano", S.is_auto_label("Muy alta"), False)
check("escala fina", (S.fine_scale(13420000), S.fine_scale(47310), S.fine_scale(50000)), (14000000, 50000, 50000))
# papeles de las capas
for name, want in (("Ríos de Colima", "river"), ("curva_nivel50_l", "contour"), ("Carreteras", "road"),
                   ("Límite municipal", "limit"), ("Municipios de Jalisco", None), ("Sismos M≥4", "quake")):
    check("papel " + name, S.role_of(name), want)
check("MDE", (S.is_elevation("CEM_F14B24"), S.is_elevation("Pendiente del MDE"), S.is_elevation("NDVI")),
      (True, False, False))

CTX = ("Capas:\n- municipios [id=a] vector/Polygon, campos: NOMGEO:String\n- Ríos [id=b] vector/LineString, "
       "campos: NOMBRE:String\nLayouts:\n- layout 'Mapa 1': 1 página(s), 279.4 x 215.9 mm, 0 guías\n"
       "- layout 'Relieve': 1 página(s), 279.4 x 215.9 mm, 0 guías")
CASES = [
    ("hazme un mapa bonito", {}),
    ("haz un mapa profesional", {}),
    ("hazme un mapa bonito estilo oscuro titulado «Ríos de Jalisco»", {"title": "Ríos de Jalisco", "style": "oscuro"}),
    ("crea un mapa estilo atlas en doble carta horizontal elaborado por Jesús Mora",
     {"style": "atlas", "size": "doble carta", "orientation": "horizontal", "author": "Jesús Mora"}),
    ("quiero un mapa para instagram", {"size": "cuadrado"}),
    ("haz un mapa para mis historias de los volcanes de Colima", {"size": "historia"}),
    ("haz un mapa elegante de los municipios de Colima", {"title": "Municipios de Colima", "layer": "municipios"}),
    ("embellece mi mapa", {"layout": "Relieve"}),
    ("rediseña el layout Mapa 1 en estilo oscuro", {"layout": "Mapa 1", "style": "oscuro"}),
    ("mejora el diseño de mi layout", {"layout": "Relieve"}),
    ("make a beautiful map in dark style", {"style": "oscuro"}),
    ("create a pretty map for social media", {"size": "cuadrado"}),
    ("faça um mapa bonito para redes sociais", {"size": "cuadrado"}),
    ("fais une belle carte style atlas", {"style": "atlas"}),
    ("pon un mapa base oscuro", None), ("haz un mapa de calor bonito", None), ("revisa mi mapa", None),
    ("corrige mi mapa", None), ("haz un mapa con norma", None), ("crea un layout", None),
    ("agrega una leyenda al layout", None), ("pon la interfaz en modo oscuro", None),
    ("¿cómo hago un mapa bonito?", None), ("pinta los municipios de color bonito", None),
    ("descarga el mapa geológico de Pachuca", None),
]
for text, want in CASES:
    def plan(t):
        kind, data = parse_intent(t, CTX)
        if kind == "plan" and data.get("steps") and data["steps"][0]["tool"] == "design_map":
            return data["steps"][0]["args"]
        return None
    got = plan(text)
    if got is None and translate(text):
        got = plan(translate(text))
    if want and got and "historias" in text:
        got.pop("title", None)
    check(text, got, want)
for text in ("make a beautiful map in dark style titled \"Rivers\"", "faça um mapa bonito para redes sociais"):
    es = translate(text)
    check("traduce " + text, bool(es) and parse_intent(es, CTX)[1]["steps"][0]["tool"], "design_map")
# «crea un layout con título, leyenda, escala y norte» llega completo por el camino del chat
import json  # noqa: E402
from owen.providers.rules import RulesProvider  # noqa: E402
for text, want in (("crea un layout carta horizontal con título, leyenda, escala y norte", ["design_map"]),
                   ("agrega leyenda, escala y norte al layout",
                    ["add_layout_legend", "add_layout_scalebar", "add_layout_north_arrow"])):
    out = json.loads(RulesProvider().chat([{"role": "system", "content": CTX}, {"role": "user", "content": text}]))
    check("chat: " + text, [s["tool"] for s in out.get("steps", [])], want)
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
