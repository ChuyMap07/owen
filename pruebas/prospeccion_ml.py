"""Prospección minera (2.82.0): señales, puntaje, puntos, comprobación con yacimientos y frases, sin QGIS ni Internet."""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
from owen.core import i18n, understand
from owen.core import prospecting as pros
from owen.providers import translate_rules
from owen.providers.rules import parse_intent

i18n._STATE["lang"] = "es"
CTX = ("SRC del mapa: EPSG:32614\n"
       "- Concesión Norte [id=con1] vector/Polygon, SRC EPSG:4326, visible, 1 entidades, campos: fid:Integer64\n"
       "- Fallas locales [id=fal1] vector/LineString, SRC EPSG:4326, visible, 9 entidades, campos: tipo:String\n"
       "- Geología local [id=geo1] vector/Polygon, SRC EPSG:4326, visible, 9 entidades, campos: roca:String\n"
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


T = "mineral_targets"
for text, want in [
        ("busca zonas con potencial minero en la carta G14-C67", {"codes": ["G14C67"]}),
        ("¿dónde puede haber oro en la F14C43?", {"codes": ["F14C43"]}),
        ("prospección minera de esta vista con 30 puntos", {"area": "vista", "points": 30}),
        ("¿dónde conviene muestrear oro en Taxco, Guerrero?", {"area": "Taxco, Guerrero"}),
        ("prospección minera en Mazapil", {"area": "Mazapil"}),
        ("busca zonas con interés minero en la concesión norte", {"area": "con1"}),
        ("busca zonas de alteración hidrotermal en Concesión Norte usando las Fallas locales y las Minas", {"area": "con1", "faults": "fal1", "known": "min1"}),
        ("mapa de favorabilidad minera de Concesión Norte con la Geología local", {"area": "con1", "geology": "geo1"})]:
    got = steps(text)
    check(text, got == [(T, want)], got)
for text, lang, want in [("find gold targets in this view", "en", {"area": "vista"}), ("mineral prospectivity of sheet G14-C67 with 20 points", "en", {"codes": ["G14C67"], "points": 20}),
                         ("where could there be copper in Cananea, Sonora?", "en", {"area": "Cananea, Sonora"}), ("onde pode haver ouro nesta vista?", "pt", {"area": "vista"}),
                         ("prospection minière de cette vue", "fr", {"area": "vista"})]:
    got = steps(text, lang)
    check(text, got == [(T, want)], got)
got = steps("prospección minera")
check("sin zona pregunta", isinstance(got, tuple) and got[0] == "ask_info" and "¿De qué zona?" in got[1]["message"], got)
check("y la respuesta completa la petición", understand.answered_zone(got[1]["message"], "Taxco") == "Taxco")
check("petición completada", steps("prospección minera de Taxco") == [(T, {"area": "Taxco"})], steps("prospección minera de Taxco"))
for text in ("¿qué es la prospección minera?", "descarga la carta geológica minera G14-C67", "¿cuántas Minas hay?", "selecciona las minas de oro", "pinta las Minas de color oro",
             "busca el potencial turístico de Colima", "mapa de la población de Mineral de Pozos", "¿dónde conviene poner una clínica en Reynosa?", "carga las fallas de la carta geológica"):
    got = steps(text)
    check("no es prospección: " + text, not isinstance(got, list) or got[0][0] != T, got)

# rocas
for text, key, want in [("Granodiorita y monzonita", "", True), ("Pórfido riolítico", "", True), ("Conglomerado con clastos de granito", "", False), ("Lutita y arenisca", "", False),
                        ("", "TeGr-Gd", True), ("", "KaceCz-Do", False), ("Ortogneis granítico", "", False)]:
    check("intrusivo: %s %s" % (text, key), pros.is_intrusive(text, key) is want)
check("caliza", pros.is_carbonate("Caliza y dolomía") and pros.is_carbonate("", "KaceCz-Do") and not pros.is_carbonate("Riolita", "TomR"))
check("fallas de la carta", all(pros.FAULT.match(t) for t in ("falla_normal", "fractura")) and not any(pros.FAULT.match(t) for t in ("anticlinal", "dique")))

# señales: una mancha con arcillas y óxidos, otra de pasto seco que sólo imita las arcillas
rng = np.random.default_rng(5)
shape = (200, 200)
base = {"blue": 1200, "green": 1500, "red": 1800, "nir": 2100, "swir": 3000, "swir2": 2800}
d = {k: (v + rng.normal(0, 25, shape)).astype("int32") for k, v in base.items()}
grass = np.zeros(shape, bool)
grass[:, 120:] = True                                     # la mitad derecha: más verde cuanto más a la derecha
green = np.where(grass, (np.arange(200) - 120) / 80.0, 0) * 0.9
d["nir"] = (d["nir"] * (1 + 0.25 * green)).astype("int32")
d["swir2"] = (d["swir2"] / (1 + 0.10 * green)).astype("int32")
hot = np.zeros(shape, bool)
hot[50:70, 30:50] = True
d["swir2"][hot] = (d["swir2"][hot] / 1.12).astype("int32")
d["red"][hot] = (d["red"][hot] * 1.25).astype("int32")
d["nir"][hot] = (d["nir"][hot] * 1.25).astype("int32")
seen, ndvi = pros.bare(d, np.ones(shape, bool))
raw = pros.rank(np.log(d["swir"] / d["swir2"]).astype("float32"), seen)
clay = pros.rank(pros.signal(d["swir"], d["swir2"], ndvi, seen), seen)
iron = pros.rank(pros.signal(d["red"], d["blue"], ndvi, seen), seen)
check("todo es suelo", seen.mean() > 0.99, seen.mean())
check("la mancha sale en las dos señales", np.median(clay[hot]) > 0.97 and np.median(iron[hot]) > 0.97, (np.median(clay[hot]), np.median(iron[hot])))
dry = np.zeros(shape, bool)
dry[:, 185:] = True
check("el pasto seco engaña al cociente solo", np.median(raw[dry]) > 0.85, np.median(raw[dry]))
check("y sin la parte de la vegetación baja", np.median(clay[dry]) < np.median(raw[dry]) - 0.1, (np.median(clay[dry]), np.median(raw[dry])))
water = dict(d, green=np.full(shape, 900), swir=np.full(shape, 600), swir2=np.full(shape, 550))
check("el agua no se evalúa", not pros.bare(water, np.ones(shape, bool))[0].any())
leaf = dict(d, nir=np.full(shape, 5000))
check("las plantas no se evalúan", not pros.bare(leaf, np.ones(shape, bool))[0].any())
r = pros.rank(np.zeros(shape, "float32"), np.ones(shape, bool))
check("sin contraste no truena", np.isfinite(r).all())
check("zona vacía", not pros.signal(d["swir"], d["swir2"], ndvi, np.zeros(shape, bool)).any())

# puntaje y niveles
near = pros.near(np.array([0, 500, 1000, 5000]), 1000)
check("cercanía", np.allclose(near, [1, .5, 0, 0]), near)
total, weights = pros.score({"arcillas": clay, "oxidos": iron, "fallas": None, "intrusivos": None}, seen)
check("lo que falta reparte su peso", abs(sum(weights.values()) - 1) < 1e-9 and set(weights) == {"arcillas", "oxidos"} and total[hot].mean() > 0.95, weights)
fault = pros.near(np.abs(np.arange(200)[:, None] - 160) * 20.0 + np.zeros(shape), 1000)
total, weights = pros.score({"arcillas": clay, "oxidos": iron, "fallas": fault, "intrusivos": None}, seen)
alter = pros.rank(0.6 * clay + 0.4 * iron, seen)
cls = pros.levels(total, alter, alter > 0.8, seen)
check("una falla sola no hace zona", (cls[alter < 0.8] == 0).all())
check("sin repetirse en las fechas no hay zona", not pros.levels(total, alter, np.zeros(shape, bool), seen).any())

# puntos
cells = [(1, .9, 0, 0), (1, .89, 20, 0), (1, .7, 500, 0), (2, .8, 5000, 0), (3, .6, 5100, 0)]
got = pros.choose(cells, 10, 200)
check("un punto por zona antes de repetir", [c[0] for c in got[:2]] == [1, 2], got)
check("separados 200 m", got == [(1, .9, 0, 0), (2, .8, 5000, 0), (1, .7, 500, 0)], got)
check("respeta la cantidad", len(pros.choose(cells, 1, 200)) == 1)

# comprobación con lo conocido
score = rng.random(shape).astype("float32")
all_ok = np.ones(shape, bool)
places = [(int(a), int(b)) for a, b in rng.integers(0, 200, (400, 2))]
k = pros.check_known(score, all_ok, places)
check("al azar da cerca de 20 %", 13 <= k["percent"] <= 27, k)
top = np.argwhere(score > 0.999)[:10]
check("donde el puntaje es alto da 100 %", pros.check_known(score, all_ok, [tuple(p) for p in top])["percent"] == 100)
check("con menos de cinco no opina", pros.check_known(score, all_ok, places[:4]) is None)
check("fuera de la zona no cuentan", pros.check_known(score, all_ok, [(-1, 5), (500, 2)] * 5) is None)

# fechas y bandas
w = pros.windows(date(2026, 12, 27))
check("la temporada que apenas empieza no cuenta", w[0] == (date(2025, 12, 1), date(2026, 5, 31)) and w[1][0] == date(2024, 12, 1), w)
check("a media temporada sí", pros.windows(date(2027, 3, 1))[0] == (date(2026, 12, 1), date(2027, 3, 1)), pros.windows(date(2027, 3, 1)))
days = [{"day": x} for x in ("2026-03-02", "2026-03-07", "2026-03-12", "2026-01-01")]
check("fechas separadas", [p["day"] for p in pros.spaced(days)] == ["2026-03-02", "2026-03-12", "2026-01-01"])
check("banda B12", pros.swir2({"swir": "https://x/S2/B11.tif"}) == "https://x/S2/B12.tif")
try:
    pros.swir2({"swir": "https://x/otra.tif"})
    check("sin B12 lo dice", False)
except pros.ProspectError:
    check("sin B12 lo dice", True)
why = pros.reasons({"arcillas": .97, "oxidos": .5, "falla_m": 124.0, "intrusivo_m": 5000.0, "caliza": True})
check("motivos", why == ["señal de arcillas o micas más fuerte que en el 97 % del área", "falla o fractura a 120 m", "ojo: está sobre caliza, que imita la señal de arcillas"], why)
print("%d / %d" % (ok, n))
sys.exit(0 if ok == n else 1)
