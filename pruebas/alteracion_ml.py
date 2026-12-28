"""Zonas de alteración de las cartas del SGM (2.81.3): lectura del rayado, rótulos, frases y traducción, sin QGIS."""
import importlib.util
import math
import os
import sys
from types import SimpleNamespace as P

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import numpy as np
from owen.core import alteration as alt
from owen.core import i18n, understand
from owen.providers import translate_rules
from owen.providers.rules import parse_intent

i18n._STATE["lang"] = "es"
ok = n = 0


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, str(extra)[:400])


def path(points, color=(0, 0, 0), width=0.2, kind="s"):
    q = [P(x=float(x), y=float(y)) for x, y in points]
    return {"type": kind, "color": color, "width": width, "items": [("l", a, b) for a, b in zip(q, q[1:])]}


FRAME = (0, 0, 1000, 1000)
hatch = [path([(100 + 4 * i, 100), (160 + 4 * i, 160)]) for i in range(12)]
check("lee las rayas sueltas", len(alt.strokes(hatch, FRAME)) == 12)
for name, d in (("a color", path([(1, 1), (90, 90)], (0.9, 0, 0))), ("gruesas", path([(1, 1), (90, 90)], width=0.8)), ("cortas", path([(1, 1), (4, 4)])),
                ("una línea quebrada", path([(10, 10), (40, 10), (70, 20)])), ("fuera del marco", path([(1100, 10), (1160, 60)])), ("un relleno", path([(1, 1), (90, 90)], kind="f"))):
    check("no toma " + name, len(alt.strokes([d], FRAME)) == 0)
check("el rayado se queda", len(alt.parallel(alt.strokes(hatch, FRAME))) == 12)
check("dos caminos paralelos no son rayado", len(alt.parallel(alt.strokes(hatch[:2] + [path([(500, 500), (590, 400)])], FRAME))) == 0)
fan = [path([(500, 500), (500 + 60 * math.cos(a), 500 + 60 * math.sin(a))]) for a in np.linspace(0, 3, 12)]
check("un abanico no es rayado", len(alt.parallel(alt.strokes(fan, FRAME))) == 0)
flat = [path([(100, 100 + 3 * i), (160, 100 + 3 * i + (0.5 if i % 2 else -0.5))]) for i in range(10)]
check("179° y 1° son paralelas", len(alt.parallel(alt.strokes(flat, FRAME))) == 10)
check("se puede detener", alt.parallel(alt.strokes(hatch, FRAME), lambda: True) is None)
m = np.zeros((9, 9), bool)
m[1:8, 2] = m[1:8, 5] = True
got = alt._close(m)
check("junta rayas cercanas sin engordar", got[3:6, 2:6].all() and not got[:, :2].any() and not got[:, 6:].any(), alt._close(m).astype(int))

for word, want in (("ARGI-OXID", ["ARGI", "OXID"]), ("Sili", ["SILI"]), ("OXID,", ["OXID"]), ("CARBONERAS", []), ("SERIE", []), ("PROP. PRIVADA", []), ("", []), ("-", [])):
    check("rótulo " + word, alt.types_in(word) == want, alt.types_in(word))
check("tipo con palabras", alt.describe(["OXID", "ARGI"]) == "argilización, oxidación" and alt.describe([]) == alt.NO_LABEL)
BASE = "SRC del mapa: EPSG:32614\n- Concesión Norte [id=con1] vector/Polygon, SRC EPSG:4326, visible, 1 entidades, campos: fid:Integer64\n"
CTX = BASE + "Cartas geológicas del SGM descargadas: G14-A61, G14-C67; la más reciente: G14-C67\nLayouts: ninguno\n"


def steps(text, lang="es", ctx=CTX):
    text = understand.fix_words(text, []) if lang == "es" else translate_rules.to_spanish(text, lang, ctx) or ""
    out = parse_intent(text, ctx)
    return [(s["tool"], s["args"]) for s in out[1]["steps"]] if out and out[0] == "plan" else out


LOAD = "load_sgm_layers"
for text, lang, want in [
        ("carga las zonas de alteración de G14-C67", "es", (LOAD, {"what": "alteración", "codes": ["G14-C67"]})),
        ("muestra las zonas de alteración de la carta G14-A61", "es", (LOAD, {"what": "alteración", "codes": ["G14-A61"]})),
        ("agrega las zonas de alteración", "es", (LOAD, {"what": "alteración", "codes": ["G14-C67"]})),
        ("pon las zonas de alteración y las fallas de G14-A61", "es", (LOAD, {"what": "estructuras, alteración", "codes": ["G14-A61"]})),
        ("descarga las zonas de alteración de la carta F14-C39", "es", ("download_sgm_charts", {"codes": ["F14-C39"]})),
        ("load the alteration zones of chart G14-C67", "en", (LOAD, {"what": "alteración", "codes": ["G14-C67"]})),
        ("carregue as zonas de alteração da carta G14-C67", "pt", (LOAD, {"what": "alteración", "codes": ["G14-C67"]})),
        ("charge les zones d'altération de la carte G14-C67", "fr", (LOAD, {"what": "alteración", "codes": ["G14-C67"]}))]:
    got = steps(text, lang)
    check(text, got == [want], got)
got = steps("carga las zonas de alteración", ctx=BASE)
check("sin cartas descargadas no inventa una clave", not isinstance(got, list), got)

spec = importlib.util.spec_from_file_location("tr86", os.path.join(HERE, "..", "scripts", "tr_curso_86.py"))
tr86 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tr86)
flat = "".join("".join(open(os.path.join(HERE, "..", "owen", *p), encoding="utf-8").read().split()).replace('"', "") for p in (
    ("tools", "sgm_tools.py"), ("tools", "geoai_tools.py"), ("core", "pdfmap.py"), ("core", "teach.py"), ("providers", "sgm_rules.py")))
for row in tr86.T:
    check("texto en el código: " + row[0][:60], "".join(row[0].split()) in flat)
    check("mismos datos en cada idioma: " + row[0][:50], len({r.count("%d") for r in row}) == 1 and len({r.count("%s") for r in row}) == 1)
print("%d / %d" % (ok, n))
sys.exit(ok != n)
