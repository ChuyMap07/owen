"""Parecido a sitios con oro conocidos (2.83.0): clases de roca, medidas, puntaje, frases y traducción, sin QGIS ni Internet."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
from owen.core import gold_sites as gold
from owen.core import i18n, understand
from owen.core import prospecting as pros
from owen.providers import translate_rules
from owen.providers.rules import parse_intent

i18n._STATE["lang"] = "es"
CTX = ("SRC del mapa: EPSG:32614\n"
       "- Concesión Norte [id=con1] vector/Polygon, SRC EPSG:4326, visible, 1 entidades, campos: fid:Integer64\n"
       "- Fallas locales [id=fal1] vector/LineString, SRC EPSG:4326, visible, 9 entidades, campos: tipo:String\n"
       "- Minas [id=min1] vector/Point, SRC EPSG:4326, visible, 9 entidades, campos: nombre:String\nLayouts: ninguno\n")
ok = n = 0


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, str(extra)[:400])


def steps(text, lang="es"):
    text = understand.fix_words(text, []) if lang == "es" else translate_rules.to_spanish(text, lang, CTX) or ""
    out = parse_intent(text, CTX)
    return [(s["tool"], s["args"]) for s in out[1]["steps"]] if out and out[0] == "plan" else out


T = "gold_targets"
for text, lang, want in [
        ("busca zonas parecidas a los sitios con oro conocidos en la carta G14-C67", "es", {"codes": ["G14C67"]}),
        ("¿qué partes de la Concesión Norte se parecen a los sitios con oro?", "es", {"area": "con1"}),
        ("usa el modelo de oro en la carta F14-C43 con 20 puntos", "es", {"codes": ["F14C43"], "points": 20}),
        ("¿dónde hay roca parecida a la de las minas de oro en Taxco, Guerrero?", "es", {"area": "Taxco, Guerrero"}),
        ("según los yacimientos de oro conocidos, ¿dónde reviso primero en esta vista?", "es", {"area": "vista"}),
        ("busca roca similar a la de los sitios con oro en Concesión Norte con las Fallas locales y compruébalo con las Minas", "es", {"area": "con1", "faults": "fal1", "known": "min1"}),
        ("find areas similar to known gold sites in this view", "en", {"area": "vista"}),
        ("procure áreas parecidas com os sítios de ouro na carta G14-C67", "pt", {"codes": ["G14C67"]}),
        ("cherche des zones semblables aux sites d'or connus dans cette vue", "fr", {"area": "vista"})]:
    got = steps(text, lang)
    check(text, got == [(T, want)], got)
got = steps("busca zonas parecidas a las minas de oro")
check("sin zona pregunta", isinstance(got, tuple) and got[0] == "ask_info" and "¿De qué zona?" in got[1]["message"], got)
for text in ("¿dónde puede haber oro en la F14C43?", "busca zonas con potencial minero en la carta G14-C67"):
    got = steps(text)
    check("la búsqueda general no cambia: " + text, isinstance(got, list) and got[0][0] == "mineral_targets", got)
for text in ("selecciona las minas de oro", "pinta las Minas de color oro", "¿cuántas Minas hay?", "descarga la carta geológica G14-C67"):
    got = steps(text)
    check("no es esto: " + text, not isinstance(got, list) or got[0][0] != T, got)

# clases de roca, con claves y descripciones de cartas reales
for key, desc, want in [("KsGd", "Granodiorita", gold.INTRUSIVE), ("ToPR", "Pórfido Riolítico", gold.INTRUSIVE), ("PpGr", "", gold.INTRUSIVE), ("KcossAr-Lu", "Arenisca - Lutita", gold.ROCK),
                        ("ToTq", "Traquita", gold.ROCK), ("TRmsAr", "Arenisca", gold.ROCK), ("QptB", "Basalto", gold.ROCK), ("KaceCz-Lu", "Caliza - Lutita", gold.ROCK),
                        ("Qhoal", "Aluvión", gold.COVER), ("Qhoal", "", gold.COVER), ("Optgv-ar", "Grava Arena", gold.COVER), ("TmCgp-Ar", "Conglomerado Polimíctico - Arenisca", gold.COVER),
                        ("QptCgp", "Conglomerado con clastos de granito", gold.COVER), ("TmA-Cgp", "Andesita - Conglomerado", gold.ROCK), ("H2O", "Cuerpo de agua", gold.NOTHING), ("", "", gold.NOTHING)]:
    check("clase de %s %s" % (key, desc), gold.kind(key, desc) == want, gold.kind(key, desc))

# contactos: entre dos rocas sí; entre roca y relleno no
rock = np.full((80, 120), gold.ROCK, "uint8")
unit = np.ones((80, 120), "int32")
unit[:, 40:] = 2
rock[:, 90:], unit[:, 90:] = gold.COVER, 3
touch = gold.contacts(unit, rock)
check("un contacto entre rocas", touch[:, 40].all() and touch.sum() == 80, touch.sum())
a = np.arange(20.0).reshape(4, 5)
check("promedio en un cuadro", abs(gold.average(a, 3)[2, 2] - a[1:4, 1:4].mean()) < 1e-9 and abs(gold.average(a, 3)[0, 0] - a[:2, :2].mean()) < 1e-9)
check("promedio sólo de lo válido", abs(gold.average(a, 3, a != 12)[2, 2] - (a[1:4, 1:4].sum() - 12) / 8) < 1e-9)
x = np.abs(np.arange(120) - 40) * 100.0 + np.zeros((80, 120))
f = gold.features(rock, touch, x, None)
check("las medidas van de 0 a 1", set(f) == set(gold.FEATURES) and all(0 <= v.min() and v.max() <= 1.0001 for v in f.values()))
check("lo que no hay vale cero", not f["falla"].any() and f["intrusivo"][40, 40] > 0.8 > 0.2 > f["intrusivo"][40, 85])
s = gold.score(f)
check("gana junto al intrusivo y al contacto", abs(int(np.argmax(s[40, :80])) - 40) <= 3 and s[40, 40] > s[40, 5], np.argmax(s[40, :80]))
see = gold.visible(rock)
check("el relleno no se califica", see[40, 20] and not see[40, 100])
check("pesos completos y positivos", all(set(d) == set(gold.FEATURES) and min(d.values()) > 0 for d in (gold.WEIGHTS, gold.MEAN, gold.SPREAD)))
check("una «fractura» suelta no cuenta como falla: suele ser el rumbo de una veta conocida",
      [gold.is_fault(t) for t in ("falla_normal", "Cabalgadura", "falla_fractura", "lineamiento", "fractura", "anticlinal", None)] == [True] * 4 + [False] * 3)
# mapa constante, y puntos que no se repiten
check("un mapa constante no da base para ordenar", not gold.contrast(np.full((9, 9), 0.3), np.ones((9, 9), bool)) and gold.contrast(a, a > 0)
      and not gold.contrast(a, a > 99))
high = np.zeros((60, 60), bool)
high[10:14, 10:14] = high[30:50, 30:50] = True
place = np.where(high, 1.0, 0.0)
place[40, 40] = 1.001
p = gold.visits(high, high, place, 15, 500, 700)
check("los puntos caen en terreno alto y a 500 m o más", all(high[q] for q in p) and all(np.hypot(q[0] - r[0], q[1] - r[1]) >= 5 for q in p for r in p if q != r), p)
check("cada punto añade menos que el anterior y nunca cero", 2 <= len(p) < 15 and any(q[0] < 20 for q in p), p)
near = np.zeros(high.shape, bool)
y, x_ = np.ogrid[:60, :60]
for q in p:
    near |= (y - q[0]) ** 2 + (x_ - q[1]) ** 2 <= 49
check("entre todos cubren todo el terreno alto", near[high].all(), near[high].mean())
check("se detiene al llegar a los cupos", len(gold.visits(high, high, place, 2, 500, 700)) == 2)
check("sin terreno alto no propone nada", gold.visits(high & False, high & False, place, 5, 500, 700) == [])
why = "; ".join(pros.reasons({"falla_m": 0, "intrusivo_m": 760, "contactos": 0.94}))
check("los porqués", "la cruza una falla" in why and "intrusivo a 760 m" in why and "94 %" in why, why)

# traducción completa de los textos nuevos
import importlib.util
spec = importlib.util.spec_from_file_location("tr87", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "tr_curso_87.py"))
tr87 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr87)
source = "".join(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "owen", *p), encoding="utf-8").read()
                 for p in (("tools", "gold_tools.py"), ("core", "prospecting.py"), ("core", "teach.py"), ("ui", "step_names.py"), ("providers", "prospecting_rules.py")))
flat = "".join(source.replace('"\n', "\n").split()).replace('"', "")
for row in tr87.T:
    check("texto en el código: " + row[0][:60], "".join(row[0].split()).replace('"', "") in flat)
    check("mismos datos en cada idioma: " + row[0][:50], len({r.count("%d") for r in row}) == 1 and len({r.count("%s") for r in row}) == 1)
print("%d / %d" % (ok, n))
sys.exit(ok != n)
