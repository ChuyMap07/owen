"""Mapa de oro «por roca y fallas»: clases de roca y edad, medidas, frases, traducción y textos, sin QGIS ni Internet."""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import numpy as np
from owen.core import gold_rocks as rocks
from owen.core import gold_sites as gold
from owen.core import i18n, understand
from owen.providers import translate_rules
from owen.providers.rules import parse_intent

i18n._STATE["lang"] = "es"
CTX = ("SRC del mapa: EPSG:32614\n- Concesión Norte [id=con1] vector/Polygon, SRC EPSG:4326, visible, 1 entidades, campos: fid:Integer64\n"
       "- Fallas locales [id=fal1] vector/LineString, SRC EPSG:4326, visible, 9 entidades, campos: tipo:String\nLayouts: ninguno\n")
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


GOLD = "gold_targets"
for text, lang, want in [
        ("busca zonas parecidas a los sitios con oro conocidos en la carta G14-C67 por roca y fallas", "es", {"codes": ["G14C67"], "rocks": True}),
        ("mapa de oro por roca y fallas en la Concesión Norte", "es", {"area": "con1", "rocks": True}),
        ("mapa de oro por roca y fallas en Taxco, Guerrero", "es", {"area": "Taxco, Guerrero", "rocks": True}),
        ("usa el modelo de oro en Taxco, Guerrero según el tipo de roca y las fallas", "es", {"area": "Taxco, Guerrero", "rocks": True}),
        ("usa el modelo de oro en esta vista por tipo de roca y clase de falla con 20 puntos", "es", {"area": "vista", "rocks": True, "points": 20}),
        ("usa el modelo de oro en la carta G14-C67 con las Fallas locales", "es", {"codes": ["G14C67"], "faults": "fal1"}),
        ("usa el modelo de oro en la carta G14-C67", "es", {"codes": ["G14C67"]}),
        ("find areas similar to known gold sites in this view by rock and faults", "en", {"area": "vista", "rocks": True}),
        ("procure áreas parecidas com os sítios de ouro na carta G14-C67 por rocha e falhas", "pt", {"codes": ["G14C67"], "rocks": True}),
        ("cherche des zones semblables aux sites d'or connus dans cette vue par roche et failles", "fr", {"area": "vista", "rocks": True})]:
    got = steps(text, lang)
    check(text, got == [(GOLD, want)], got)
got = steps("¿dónde puede haber oro en la carta G14-C67 según la roca y las fallas?")
check("sin pedir el mapa de oro sigue la búsqueda general", got and got[0][0] == "mineral_targets", got)

for text, kind, want in [("Esquisto - Pizarra", gold.ROCK, rocks.META), ("Granodiorita", gold.INTRUSIVE, rocks.BODY), ("Caliza - Lutita", gold.ROCK, rocks.LIME),
                         ("Toba Riolítica - Ignimbrita", gold.ROCK, rocks.RHYOLITE), ("Andesita - Toba andesítica", gold.ROCK, rocks.ANDESITE), ("Lutita - Arenisca", gold.ROCK, rocks.SEDIMENT),
                         ("", gold.ROCK, 9)]:
    check("roca: " + text, rocks.rock(text, kind) == want, rocks.rock(text, kind))
for text, key, want in [("Cretácico Inferior", "KaCz", rocks.CRETACEOUS), ("Terciario Paleógeno", "", rocks.PALEOGENE), ("", "TeGd", rocks.PALEOGENE), ("", "TRJ", rocks.MESOZOIC),
                        ("", "Qal", rocks.NEOGENE), ("Paleozoico", "", rocks.OLD), ("", "", rocks.NO_AGE)]:
    check("edad: %s %s" % (text, key), rocks.age(text, key) == want, rocks.age(text, key))
found = rocks.lines([(b"a", "falla_normal", 6000), (b"b", "fractura", 9000), (b"c", "anticlinal", 100), (b"d", "falla_fractura", 10)])
check("líneas por clase", found["normal"] == found["larga"] == [b"a"] and found["pliegue"] == [b"c"] and found["sin_clase"] == [b"d"], found)
check("las fracturas no cuentan", not any(b"b" in v for v in found.values()), found)

shape = (40, 40)
kinds = np.full(shape, gold.ROCK, "uint8")
kinds[:, 30:] = gold.COVER
rock, age = np.full(shape, rocks.RHYOLITE), np.full(shape, rocks.PALEOGENE)
rock[:, :15] = rocks.META
far = {k: np.full(shape, 1e5, "float32") for k in ("normal", "inversa", "lateral", "sin_clase", "larga", "pliegue", "chico", "grande", "intrusivo", "orilla", "roca_caliza", "roca_metamorfica",
                                                    "roca_riolita", "roca_relleno")}
parts = {k: np.zeros(shape) for k in gold.FEATURES}
x = rocks.features(rock, age, kinds, np.zeros(shape, bool), parts, far)
check("las medidas son las del modelo", list(x) == list(rocks.MODEL), set(x) ^ set(rocks.MODEL))
s = rocks.score(x)
check("la roca cambia el puntaje", s[5, 5] > s[5, 20] and np.isfinite(s).all(), (s[5, 5], s[5, 20]))
check("prueba escrita", rocks.TESTED["with"] - rocks.TESTED["without"] == rocks.TESTED["gain"] and rocks.TESTED["low"] > 0)

spec = importlib.util.spec_from_file_location("tr89", os.path.join(HERE, "..", "scripts", "tr_curso_89.py"))
tr89 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr89)
flat = "".join(open(os.path.join(HERE, "..", "owen", "tools", "gold_tools.py"), encoding="utf-8").read().split()).replace('"', "")
for row in tr89.T:
    check("texto en el código: " + row[0][:60], "".join(row[0].split()) in flat)
    check("mismos datos en cada idioma: " + row[0][:50], len({r.count("%d") for r in row}) == 1 and len({r.count("%s") for r in row}) == 1)
print("%d / %d" % (ok, n))
sys.exit(ok != n)
