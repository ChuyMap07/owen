"""Cambios entre fechas (2.62.0): fechas, escenas, clasificación, dudas, exactitud y frases, sin QGIS ni Internet."""
import json
import math
import os
import re
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import numpy as np
from owen.core import change, i18n
from owen.providers import translate_rules
from owen.providers.rules import parse_intent

i18n._STATE["lang"] = "es"
BASE = ("SRC del mapa: EPSG:6372\n"
        "- zona de estudio [id=zona1] vector/Polygon, SRC EPSG:4326, visible, 1 entidades, campos: fid:Integer64\n")
CTX = BASE + "Layouts: ninguno\n"
DONE = (BASE + "- Cambios vista · 2019-12-23 → 2024-12-31 [id=cam1] raster, SRC EPSG:32614, visible, 1 banda\n"
        "- Cobertura 2018 [id=cob18] raster, SRC EPSG:32614, visible, 1 banda\n- Cobertura 2024 [id=cob24] raster, SRC EPSG:32614, visible, 1 banda\n"
        "Layouts: ninguno\n")
POINTS = DONE.replace("Layouts", "- Puntos para revisar Cambios vista [id=pts1] vector/Point, SRC EPSG:32614, visible, 90 entidades, campos: mapa:String, "
                      "real:String\nLayouts")
ok = n = 0


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, str(extra)[:400])


def steps(text, ctx=CTX, lang="es"):
    if lang != "es":
        text = translate_rules.to_spanish(text, lang, ctx) or ""
    out = parse_intent(text, ctx)
    return [(s["tool"], s["args"]) for s in out[1]["steps"]] if out and out[0] == "plan" else out


for text, want in [
        ("compara con satélite los cambios de la zona de estudio entre 2019 y 2024", {"before": "2019", "after": "2024", "area": "zona1"}),
        ("¿qué cambió en la carta F14B24 entre 2019 y 2024?", {"before": "2019", "after": "2024", "codes": ["F14B24"]}),
        ("¿qué cambió en esta vista de enero de 2020 a enero de 2024?", {"before": "2020-01", "after": "2024-01", "area": "vista"}),
        ("deforestación con sentinel en la zona de estudio de 2018 a 2024", {"before": "2018", "after": "2024", "area": "zona1", "topic": "vegetacion"}),
        ("construcciones nuevas con imágenes de satélite en esta vista desde 2019",
         {"before": "2019", "after": str(date.today().year), "area": "vista", "topic": "construccion"})]:
    got = steps(text)
    check(text, got == [("satellite_change", want)], got)
for text, lang in [("what changed in this view between 2019 and 2024?", "en"), ("satellite deforestation in zona de estudio from 2018 to 2024", "en"),
                   ("compare par satellite les changements de cette vue entre 2019 et 2024", "fr"),
                   ("compare com satélite as mudanças nesta vista entre 2019 e 2024", "pt")]:
    got = steps(text, lang=lang)
    check(text, isinstance(got, list) and got[0][0] == "satellite_change" and "area" in got[0][1], got)
LOSS = CTX.replace("Layouts", "- Pérdida de árboles 2001-2024 [id=per1] raster, SRC EPSG:4326, visible, 1 banda\nLayouts")
got = steps("compara con satélite los cambios de la carta F14B24 entre 2019 y 2024", LOSS)      # visto en su QGIS (2.68.4)
check("otra capa con el año en el nombre", got == [("satellite_change", {"before": "2019", "after": "2024", "codes": ["F14B24"]})], got)
check("falta la fecha", steps("detecta cambios con sentinel-2 en esta vista")[0].startswith("ask"))
check("falta la zona", steps("compara imágenes de satélite de 2019 y 2024")[0].startswith("ask"))
check("puntos", steps("crea 30 puntos para revisar los cambios", DONE) == [("change_check_points", {"per_class": 30})])
check("exactitud", steps("calcula la exactitud del mapa de cambios", POINTS) == [("change_accuracy", {})], steps("calcula la exactitud del mapa de cambios", POINTS))
check("dos mapas de clases", steps("compara Cobertura 2024 con Cobertura 2018 y marca las zonas dudosas", DONE) ==
      [("class_change", {"before": "cob18", "after": "cob24"})], steps("compara Cobertura 2024 con Cobertura 2018 y marca las zonas dudosas", DONE))
for text in ("¿qué cambió en la población de Colima entre 2010 y 2020?", "descarga sentinel-2 de la carta F14B24 de enero de 2025",
             "cambia el color de la zona de estudio", "haz un gif de los cambios de 2019 a 2024"):
    got = steps(text)
    check("no es de cambios: " + text, not isinstance(got, list) or got[0][0] != "satellite_change", got)

# fechas
T = date(2026, 12, 22)
check("año", change.window("2019", T) == (date(2019, 1, 1), date(2019, 12, 31), "anio"))
check("mes", change.window("febrero de 2024", T)[:2] == (date(2024, 2, 1), date(2024, 2, 29)))
check("día", change.window("2020-03-15", T)[:2] == (date(2020, 2, 24), date(2020, 4, 4)))
check("mismo mes en los dos años", change.dates_in("de enero de 2020 y 2024") == ["2020-01", "2024-01"])
for bad in ("ayer", "2010", "2030", "2020-13"):
    try:
        change.window(bad, T)
        check("fecha mala " + bad, False)
    except change.ChangeError:
        check("fecha mala " + bad, True)
# cuadros MGRS conocidos
check("MGRS", [change.mgrs_tile(*p) for p in ((-98.4, 25.9), (-99.13, 19.43), (-58.4, -34.6), (-46.6, -23.55), (2.35, 48.85))] ==
      ["14RNP", "14QMG", "21HUB", "23KLP", "31UDQ"])


def item(day, cloud, tile="14RNP", box=(-99, 25, -98, 26), base="05.00", applied=True, v=0, url=None):
    w, s, e, nn = box
    name = "S2A_%s_%s_%d_L2A" % (tile, day.replace("-", ""), v)
    href = url or change.BUCKET + "sentinel-s2-l2a-cogs/14/R/NP/2020/1/%s/%%s.tif" % name
    return {"id": name, "geometry": {"type": "Polygon", "coordinates": [[[w, s], [e, s], [e, nn], [w, nn], [w, s]]]},
            "properties": {"datetime": day + "T17:00:00Z", "eo:cloud_cover": cloud, "s2:processing_baseline": base, "grid:code": "MGRS-" + tile,
                           "earthsearch:boa_offset_applied": applied},
            "assets": {k: {"href": href % k if "%s" in href else href} for k in ("blue", "green", "red", "nir", "swir16", "scl")}}


check("desplazamiento radiométrico", [change._scene(item("2023-01-01", 1, base=b, applied=a))["offset"] for b, a in (("05.00", False), ("05.00", True), ("02.11", False))]
      == [1000, 0, 0])
check("direcciones ajenas fuera", change._scene(item("2023-01-01", 1, url="https://malo.example/x.tif")) is None and
      change._scene(item("2023-01-01", 1, url=change.BUCKET + "sentinel-s2-l2a-cogs/../../x.tif")) is None and change._scene({}) is None)
box = (-98.6, 25.4, -98.4, 25.6)
found = [change._scene(x) for x in (item("2020-01-10", 5), item("2020-01-10", 4, base="05.10", v=1), item("2020-01-20", 2, box=(-99, 25, -98.5, 26)),
                                    item("2020-01-20", 3, "14RPP", (-98.5, 25, -98, 26)), item("2020-01-25", 0, box=(-99, 25, -98.5, 26)))]
days = change.passes(found, box)
check("junta cuadros del mismo día y descarta los que no cubren", [d["day"] for d in days] == ["2020-01-20", "2020-01-10"] and len(days[0]["scenes"]) == 2, days)
check("usa la versión más nueva", days[1]["scenes"][0]["baseline"] == (5, 10))
check("época del año", change.season_gap("2019-12-15", "2024-01-05") == 21)
P = lambda d, c: {"day": d, "cloud": c, "scenes": []}  # noqa: E731
best = change.pairs([P("2019-01-10", 0), P("2019-07-10", 3)], [P("2024-07-14", 4), P("2024-04-20", 0)])[0]
check("prefiere la misma época", (best[0]["day"], best[1]["day"]) == ("2019-07-10", "2024-07-14"))
check("nunca al revés", change.pairs([P("2024-01-01", 0)], [P("2023-01-01", 0)]) == [])
calls = []


def offline(url):
    calls.append(url)
    if url.startswith(change.STAC):
        raise OSError("sin catálogo")
    if "list-type" in url:
        return "<Prefix>sentinel-s2-l2a-cogs/14/R/NP/2020/1/S2A_14RNP_20200110_0_L2A/</Prefix>"
    return json.dumps(item("2020-01-10", 5))


got = change.scenes((-98.4, 25.9, -98.39, 25.91), date(2020, 1, 1), date(2020, 1, 31), 20, offline)
check("sin catálogo usa las carpetas", len(got) == 1 and calls[0].startswith(change.STAC), calls)

# clasificación con una escena conocida (reflectancia × 10 000)
veg, bare, water, roof, dry = (300, 600, 400, 3500, 1500), (1500, 1800, 2200, 2600, 3300), (500, 600, 400, 200, 100), (3500, 3600, 3700, 3900, 2900), (700, 900, 1200, 2100, 2700)
KEYS = ("blue", "green", "red", "nir", "swir")


def picture(*blocks):
    out = {k: np.full((60, 60), veg[i], "uint16") for i, k in enumerate(KEYS)}
    out["scl"] = np.full((60, 60), 4, "uint8")
    for rows, cols, color, scl in blocks:
        for i, k in enumerate(KEYS):
            out[k][rows, cols] = color[i]
        out["scl"][rows, cols] = scl
    return out


S = slice
before = picture((S(0, 10), S(0, 10), water, 6), (S(40, 60), S(0, 20), dry, 5), (S(40, 60), S(40, 60), roof, 5))
after = picture((S(0, 10), S(0, 25), water, 6), (S(20, 32), S(20, 32), bare, 5), (S(40, 60), S(0, 20), roof, 5), (S(40, 60), S(40, 60), roof, 5),
                (S(0, 8), S(50, 60), (9000,) * 5, 9), (S(20, 21), S(45, 60), bare, 5))
cls, doubt, stats = change.classify(before, after)
check("terreno limpio", set(np.unique(cls[23:29, 23:29])) <= {1, 6}, np.unique(cls[23:29, 23:29]))
check("agua nueva y permanente", (cls[2:8, 13:22] == 4).all() and (cls[2:8, 2:7] == 7).all(), np.unique(cls[2:8, 13:22]))
check("un techo blanco no es agua", not np.isin(cls[40:, 40:], (4, 5)).any())
check("obra sobre matorral seco", (cls[44:56, 4:16] == 6).all(), np.unique(cls[44:56, 4:16]))
check("bajo la nube no se sabe", (cls[0:8, 50:60] == 0).all() and (doubt[0:8, 50:60] == 1).all())
check("sin cambio", (cls[33:38, 35:58] == 7).all() and not doubt[33:38, 35:58].any())
check("tira delgada = dudosa", (doubt[19:22, 46:59][cls[19:22, 46:59] != 7] > 0).all())
only, _d, _s = change.classify(before, after, topic="agua")
check("sólo agua", set(np.unique(only)) <= {0, 4, 5, 7}, np.unique(only))
rng = np.random.default_rng(1)
tex = rng.random((256, 256))
check("desfase medido", tuple(round(v) for v in change.shift(tex, np.roll(tex, (2, -3), (0, 1)))) == (-3, 2))
check("desfase desconocido", change.shift(tex, rng.random((256, 256))) is None and change.shift(tex[:20], tex[:20]) is None)

# mapas de clases
b, a = np.array([[1, 1], [2, 2]]), np.array([[1, 2], [2, 3]])
trans = change.transitions(b, a, np.array([[True, True], [True, True]]), [100.0, 50.0])
check("matriz con superficie por fila", trans == {(1, 1): 100.0, (1, 2): 100.0, (2, 2): 50.0, (2, 3): 50.0}, trans)
check("ganancias y pérdidas", change.balance(trans)[2] == {"antes": 100.0, "despues": 150.0, "gana": 100.0, "pierde": 50.0})
check("transiciones raras", [change.doubtful_transition(*p) for p in (("Construido", "Árboles"), ("Cultivos agrícolas", "Pastizal"), ("Árboles", "Construido"))] == [2, 1, 0])

# exactitud: ejemplo publicado por Olofsson et al. (2014), tabla 8: global 0.947 ± 0.018, deforestación 21,158 ha ± 6,158
counts = {"def": {"def": 66, "bos": 5, "no": 4}, "gan": {"gan": 55, "bos": 8, "no": 12}, "bos": {"def": 1, "bos": 153, "no": 11}, "no": {"def": 2, "gan": 1, "bos": 9, "no": 313}}
areas = {"def": 200000 * 0.09, "gan": 150000 * 0.09, "bos": 3200000 * 0.09, "no": 6450000 * 0.09}
r = change.accuracy(counts, areas)
check("exactitud global publicada", abs(r["global"][0] - 0.947) < 0.001 and abs(r["global"][1] - 0.0185) < 0.001, r["global"])
check("superficie corregida publicada", abs(r["clases"]["def"]["area"] - 21158) < 60 and abs(r["clases"]["def"]["margen"] - 6158) < 60, r["clases"]["def"])
check("usuario y productor", abs(r["clases"]["def"]["usuario"] - 0.88) < 0.005 and abs(r["clases"]["def"]["productor"] - 0.75) < 0.01)
try:
    change.accuracy({"a": {"a": 1}}, {"a": 5})
    check("pocos puntos", False)
except change.ChangeError:
    check("pocos puntos", True)
plan = change.allocation({"a": 1000, "b": 10, "c": 0})
check("reparto de puntos", plan["b"] >= 20 and plan["a"] > plan["b"] and "c" not in plan and not math.isnan(plan["a"]))
base = {c: json.load(open(os.path.join(os.path.dirname(change.__file__), "..", "resources", "i18n", "%s.v16_cambios.json" % c), encoding="utf-8"))
        for c in ("en", "pt", "fr")}
marks = re.compile(r"%(?:\.\d+)?[sdfg]|%%|\{\w+\}")
check("traducciones", base["en"].keys() == base["pt"].keys() == base["fr"].keys() and
      all(marks.findall(k) == marks.findall(v) for d in base.values() for k, v in d.items()),
      [k for d in base.values() for k, v in d.items() if marks.findall(k) != marks.findall(v)])
print("%d / %d" % (ok, n))
sys.exit(ok != n)
