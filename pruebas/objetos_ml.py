"""Objetos reconocidos con IA (2.64.0): emparejar, medir, margen de error, orden de revisión y frases, sin QGIS."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import i18n, objects as O
from owen.providers import translate_rules
from owen.providers.geoai_rules import limits
from owen.providers.rules import parse_intent

i18n._STATE["lang"] = "es"
IMG = ("SRC del mapa: EPSG:32614\n- ortofoto [id=orto1] raster, SRC EPSG:32614, visible, 3 bandas\n"
       "- Edificios verificados [id=ref1] vector/Polygon, SRC EPSG:32614, visible, 60 entidades, campos: id:Integer\n"
       "- manzanas [id=mz1] vector/Polygon, SRC EPSG:32614, visible, 9 entidades, campos: cve:String\n")
DET = IMG + ("- edificios en ortofoto [id=det1] vector/Polygon, SRC EPSG:32614, visible, 52 entidades, campos: fid:Integer64, clase:String, "
             "confianza:Real, area_m2:Real, revision:String\n")
TWO = DET + ("- arboles en ortofoto [id=det2] vector/Polygon, SRC EPSG:32614, visible, 12 entidades, campos: fid:Integer64, clase:String, "
             "confianza:Real, area_m2:Real, revision:String\n")
IMG, DET, TWO = (x + "Layouts: ninguno\n" for x in (IMG, DET, TWO))
ok = n = 0


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, str(extra)[:500])


# ---------------------------------------------------------------- aciertos
C = {1: 0.9, 2: 0.8, 3: 0.7}
check("uno a uno", O.match([(1, "a", 0.6), (2, "a", 0.9), (2, "b", 0.55), (3, "b", 0.4)], C) == {1: "a", 2: "b"})
check("elige el que más se parece", O.match([(1, "a", 0.6), (1, "b", 0.7)], C) == {1: "b"})
check("un objeto no cuenta dos veces", len(O.match([(1, "a", 0.9), (2, "a", 0.9), (3, "a", 0.9)], C)) == 1)
check("no llega al mínimo", O.match([(1, "a", 0.49)], C) == {})
p, r, f = O.scores(50, 10, 30)
check("precisión, exhaustividad y F1", abs(p - 5 / 6) < 1e-9 and r == 0.625 and abs(f - 100 / 140) < 1e-9)
check("sin nada", O.scores(0, 0, 0) == (None, None, None) and O.scores(0, 0, 5) == (None, 0.0, 0.0) and O.percent(None) == "—")
conf = {i: 0.9 if i < 8 else 0.4 for i in range(20)}
conf[19] = 0.6
rows = O.sweep([(i, i, 0.8) for i in range(8)], conf, 10)
check("subir la confianza quita falsos", [x[4] for x in rows] == [20, 9, 8] and rows[-1][1] == 1.0, rows)
check("aconseja si mejora", O.advice(rows, O.scores(8, 12, 2)[2])[0] == 0.9 and O.advice(rows, 0.9) is None)
check("con una sola confianza no aconseja", O.sweep([(1, 1, 1)], {1: 0.5, 2: 0.5}, 3) == [])
low, high = O.wilson(45, 50)
check("intervalo de Wilson", abs(low - 0.7864) < 0.001 and abs(high - 0.9565) < 0.001, (low, high))
low, high = O.wilson(10, 10)
check("sin errores no es 100 % seguro", 0.71 < low < 0.73 and high == 1.0 and O.wilson(0, 0) is None, low)
order = O.order(range(1, 101))
check("orden al azar y repetible", order == O.order(range(1, 101)) and sorted(order) == list(range(1, 101)) and order[:10] != list(range(1, 11)))
for word, want in (("Correcto", O.GOOD), ("está mal", O.BAD), ("no sé", O.DOUBT), ("siguiente", "saltar"), ("wrong", O.BAD), ("suivant", "saltar"),
                   ("detecta árboles", None)):
    check("respuesta " + word, O.verdict(word) == want)
try:
    import numpy as np
    out = np.array([[[2.0, 0.0]], [[0.0, 2.0]]])
    check("normaliza valores sueltos", abs(O.probability(out)[1, 0, 1] - 0.8808) < 0.001)
    ready = np.array([[[0.3]], [[0.7]]])
    check("respeta probabilidades", O.probability(ready)[1, 0, 0] == np.float32(0.7))
    check("una sola salida", abs(O.probability(np.array([[[-3.0, 3.0]]]))[0, 0, 1] - 0.9526) < 0.001)
except ImportError:
    pass

# ---------------------------------------------------------------- frases


def ask(text, ctx=DET, lang="es"):
    if lang != "es":
        text = translate_rules.to_spanish(text, lang, ctx) or ""
    found = parse_intent(text, ctx)
    if found and found[0] == "plan":
        s = found[1]["steps"][-1]
        return s["tool"], s["args"]
    return found and found[0]


for text, ctx, want in [
        ("detecta los edificios en la ortofoto", IMG, ("run_ai_model", {"image": "orto1", "model": "edificios"})),
        ("detecta los edificios de más de 50 m2 en la ortofoto con confianza de 0.7", IMG,
         ("run_ai_model", {"image": "orto1", "model": "edificios", "confidence": 0.7, "min_area": 50.0})),
        ("detecta los edificios en la ortofoto dentro de la capa manzanas", IMG, ("run_ai_model", {"image": "orto1", "model": "edificios", "area": "mz1"})),
        ("detecta los edificios con confianza 0.8", IMG, ("run_ai_model", {"image": "orto1", "model": "edificios", "confidence": 0.8})),
        ("detecta los edificios de más de 50 m²", IMG, ("run_ai_model", {"image": "orto1", "model": "edificios", "min_area": 50.0})),
        ("detecta los edificios en la ortofoto como ráster", IMG, ("run_ai_model", {"image": "orto1", "model": "edificios", "output": "raster"})),
        ("revisa los objetos detectados", DET, ("review_objects", {})),
        ("revisa los objetos uno por uno", DET, ("review_objects", {})),
        ("revisa los árboles detectados", TWO, ("review_objects", {"layer": "det2"})),
        ("revisa los objetos de edificios en ortofoto", TWO, ("review_objects", {"layer": "det1"})),
        ("termina la revisión", DET, ("finish_object_review", {})),
        ("quita los incorrectos", DET, ("finish_object_review", {})),
        ("compara los edificios detectados con la capa Edificios verificados", DET, ("evaluate_objects", {"reference": "ref1"})),
        ("¿qué tan bien detectó los edificios? compáralo con Edificios verificados", DET, ("evaluate_objects", {"reference": "ref1"})),
        ("calcula los aciertos con Edificios verificados con 30 % de encimado", DET, ("evaluate_objects", {"reference": "ref1", "overlap": 0.3})),
        ("evalúa los objetos detectados", DET, "ask_info")]:
    got = ask(text, ctx)
    check(text, got == want, got)
for lang, text, want in [
        ("en", "review the detected buildings", ("review_objects", {})),
        ("en", "compare the detected buildings with Edificios verificados", ("evaluate_objects", {"reference": "ref1"})),
        ("en", "finish the review", ("finish_object_review", {})),
        ("pt", "revise os objetos detectados", ("review_objects", {})),
        ("fr", "vérifie les objets détectés", ("review_objects", {}))]:
    got = ask(text, DET, lang)
    check(lang + " " + text, got == want, got)
for text, ctx in (("revisa mi mapa", DET), ("revisa el proyecto", DET), ("correcto", DET), ("siguiente", DET), ("revisa los edificios", IMG),
                  ("calcula el área de los edificios detectados", DET), ("cuántos edificios hay", DET)):
    got = ask(text, ctx)
    check("no es suyo: " + text, not (isinstance(got, tuple) and got[0] in ("review_objects", "evaluate_objects", "finish_object_review")), got)
O.REVIEW.update(layer="det1", fid=4)
for text, lang, want in (("correcto", "es", "correcto"), ("está mal", "es", "incorrecto"), ("no sé", "es", "dudoso"), ("siguiente", "es", "siguiente"),
                         ("wrong", "en", "incorrecto"), ("next", "en", "siguiente"), ("certo", "pt", "correcto"), ("suivant", "fr", "siguiente")):
    got = ask(text, DET, lang)
    check("durante la revisión: " + text, got == ("review_objects", {"mark": want}), got)
check("un «sí» suelto no califica", not isinstance(ask("sí"), tuple))
check("otra petición no se confunde", ask("detecta los árboles en la ortofoto")[0] == "run_ai_model")
O.REVIEW.update(layer=None, fid=None)
check("condiciones", limits("con confianza minima de 70 %") == {"confidence": 0.7} and limits("confianza 0") == {} and limits("al menos 20 m2") == {"min_area": 20.0})
print("%d / %d" % (ok, n))
sys.exit(ok != n)
