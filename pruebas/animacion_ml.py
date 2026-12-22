"""GIF y video en el tiempo (2.55.0) sin QGIS: fechas escritas de mil maneras, series por nombre, pasos, etiquetas, medidas,
clases, y las frases en es/en/pt/fr (reglas y camino completo del chat). Correr desde la raíz: python3 pruebas/animacion_ml.py"""
import datetime as dt
import json
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["OWEN_STRICT_RULES"] = "1"
from owen.core import anim_export as X
from owen.core import timeline as T
from owen.core.text import normalize
from owen.providers.hybrid import HybridProvider
from owen.providers.priority import translate
from owen.providers.rules import RulesProvider, parse_intent

ok = bad = 0
D = dt.datetime


def check(name, got, want=True):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", got, "esperado", want)


# ------------------------------------------------------------------------------- fechas
for value, want in (
        (2015, (D(2015, 1, 1), "ano")), ("2015", (D(2015, 1, 1), "ano")), (2015.0, (D(2015, 1, 1), "ano")),
        (201503, (D(2015, 3, 1), "mes")), (20150317, (D(2015, 3, 17), "dia")), ("2015-03-17", (D(2015, 3, 17), "dia")),
        ("2015-03-17T10:30:00Z", (D(2015, 3, 17, 10, 30), "hora")), ("2015/03", (D(2015, 3, 1), "mes")),
        ("17/03/2015", (D(2015, 3, 17), "dia")), ("17/03/2015 05:20 p.m.", (D(2015, 3, 17, 17, 20), "hora")),
        ("03/17/2015", (D(2015, 3, 17), "dia")), ("marzo de 2015", (D(2015, 3, 1), "mes")), ("mar-2015", (D(2015, 3, 1), "mes")),
        ("17 de marzo de 2015", (D(2015, 3, 17), "dia")), ("March 17, 2015", (D(2015, 3, 17), "dia")),
        ("17 août 2015", (D(2015, 8, 17), "dia")), ("2015-03-17 00:00:00", (D(2015, 3, 17), "dia")),
        (dt.date(2015, 3, 17), (D(2015, 3, 17), "dia")), (D(2015, 3, 17, 8), (D(2015, 3, 17, 8), "hora")),
        ("1521", (D(1521, 1, 1), "ano")), ("31/02/2015", None), ("2015-13-01", None), (35, None), ("Colima", None),
        ("", None), (None, None), (True, None), (float("nan"), None), (99999, None)):
    check("fecha %r" % (value,), T.parse_when(value), want)
check("mes/día", T.parse_when("03/04/2015", False)[0], D(2015, 3, 4))
check("día/mes por muestra", (T.is_dayfirst(["01/02/2015", "12/31/2015"]), T.is_dayfirst(["01/02/2015", "31/12/2015"]),
                              T.is_dayfirst(["01/02/2015"])), (False, True, True))
for name, want in (("NDVI_2019", (D(2019, 1, 1), "ano", "ndvi")), ("S2 20230415 Colima", (D(2023, 4, 15), "dia", "s2 colima")),
                   ("pob2010", (D(2010, 1, 1), "ano", "pob")), ("lluvia_ene_2020", (D(2020, 1, 1), "mes", "lluvia")),
                   ("chirps 2020-03", (D(2020, 3, 1), "mes", "chirps")), ("Curvas F14B24", None), ("lote 12", None),
                   ("Cuenca", None)):
    check("nombre " + name, T.date_in_name(name), want)
g = T.group_series(["CVEGEO", "POB_2020", "POB_2000", "POB_2010", "VIV_2010", "VIV_2020", "AREA_1995"])
check("columnas por año", [(x["stem"], len(x["items"])) for x in g], [("pob", 3), ("viv", 2)])
check("en orden", [n for _w, n in g[0]["items"]], ["POB_2000", "POB_2010", "POB_2020"])
check("sin fecha", (T.without_date("NDVI_2024"), T.without_date("Uso de suelo 1985"), T.without_date("Ríos")),
      ("NDVI", "Uso de suelo", "Ríos"))
check("variables", (T.variable_name("pob"), T.variable_name("ndvi"), T.variable_name("ingreso medio")),
      ("Población", "NDVI", "Ingreso medio"))
# ------------------------------------------------------------------------------- qué campo dice cuándo
best = lambda pairs: max(pairs, key=lambda p: T.field_score(*p))[0]  # noqa: E731
check("la fecha del suceso, no la de captura", best([("fecha_actualizacion", "fecha"), ("fecha", "fecha"), ("clave", "entero")]), "fecha")
check("inicio antes que fin", best([("fecha_fin", "fecha"), ("fecha_inicio", "fecha")]), "fecha_inicio")
check("año entero", T.field_score("anio", "entero") > 0 and T.field_score("AÑO_CONST", "entero") > 0)
check("claves y cuentas no", [T.field_score(f, "entero") for f in ("cve_ent", "poblacion", "daño", "area_ha")], [0] * 4)
check("pareja", (T.end_partner("fecha_inicio", ["fecha_inicio", "fecha_fin", "fecha_captura"]), T.end_partner("fecha", ["fecha", "fin"])),
      ("fecha_fin", None))
# ------------------------------------------------------------------------------- pasos y cuadros
for text, want in (("por mes", ("mes", 1)), ("cada 5 años", ("ano", 5)), ("cada dos semanas", ("semana", 2)), ("por década", ("ano", 10)),
                   ("trimestral", ("mes", 3)), ("año con año", ("ano", 1)), ("by month", ("mes", 1)), ("par an", ("ano", 1)),
                   ("cada 15 días", ("dia", 15)), ("cada 6 horas", ("hora", 6)), ("mensualmente no", None), ("los años 80", None)):
    check("paso " + text, T.step_in(normalize(text)), want)
for a, b, p, want in ((D(2019, 1, 1), D(2023, 2, 5), "dia", ("mes", 1)), (D(1965, 1, 2), D(2016, 12, 30), "dia", ("ano", 1)),
                      (D(2020, 1, 1), D(2020, 1, 31), "dia", ("dia", 1)), (D(2020, 1, 1), D(2020, 1, 2, 12), "hora", ("hora", 1)),
                      (D(2020, 1, 1), D(2020, 1, 2, 12), "dia", ("dia", 1)), (D(1521, 1, 1), D(2020, 1, 1), "ano", ("ano", 10))):
    step = T.auto_step(a, b, p)
    check("automático %s–%s" % (a.date(), b.date()), step, want)
    fr = T.frames(a, b, step)
    check("cubre todo sin huecos", fr[0][0] <= a and fr[-1][1] > b and all(x[1] == y[0] for x, y in zip(fr, fr[1:])))
    check("cuadros razonables", 2 <= len(fr) <= 61, True)
starts = [a for a, _b in T.frames(D(2020, 1, 1), D(2020, 12, 31), ("mes", 1))]
check("cada fecha en su cuadro", [T.frame_index(x, starts) for x in (D(2020, 1, 31, 23), D(2020, 2, 1), D(2020, 12, 31), D(2019, 1, 1))],
      [0, 1, 11, -1])
check("bisiesto", T.add(D(2020, 1, 1), "ano", 1), D(2021, 1, 1))
check("fin del calendario", T.add(D(9999, 1, 1), "ano", 1), dt.datetime.max)
L = lambda a, step, lang="es": T.label(a, T.add(a, *step), step, lang)  # noqa: E731
check("etiquetas", [L(D(2015, 1, 1), ("ano", 1)), L(D(2010, 1, 1), ("ano", 10)), L(D(2015, 3, 1), ("mes", 1)),
                    L(D(2015, 1, 1), ("mes", 3)), L(D(2015, 3, 9), ("semana", 1)), L(D(2015, 12, 28), ("semana", 1)),
                    L(D(2015, 3, 9), ("dia", 1)), L(D(2015, 3, 9, 6), ("hora", 6))],
      ["2015", "2010–2019", "marzo 2015", "ene–mar 2015", "9–15 mar 2015", "28 dic 2015 – 3 ene 2016", "9 mar 2015",
       "9 mar 2015, 06:00"])
check("en inglés", [L(D(2015, 3, 1), ("mes", 1), "en"), L(D(2015, 3, 9), ("semana", 1), "en")], ["March 2015", "Mar 9–15, 2015"])
check("periodo", (T.span_label(D(2019, 5, 1), D(2023, 1, 1)), T.span_label(D(2020, 1, 1), D(2020, 7, 1)), T.span_label(
    D(1950, 1, 1), D(2050, 1, 1, 0, 0, 1))), ("2019 – 2022", "enero – junio 2020", "1950 – 2050"))
# ------------------------------------------------------------------------------- ritmo, medidas y clases
check("pocos cuadros, despacio", T.seconds_per_frame(3) > 1.2 and 0.1 <= T.seconds_per_frame(120) < 0.2)
check("duración pedida", round(T.seconds_per_frame(50, 10), 3), 0.2)
check("la mitad de rápido", round(T.seconds_per_frame(10, None, 0.5) / T.seconds_per_frame(10), 2), 2.0)
for w, h in ((1920, 1080), (960, 540), (1080, 1080), (720, 720), (1080, 1920), (540, 960)):
    for sub in (False, True):
        for lines in (1, 2):
            b = T.boxes(w, h, sub, lines)
            names = [n for n in ("title", "subtitle", "map", "date", "counter", "legend", "scale", "timeline", "source") if n in b]
            tag = "%dx%d %s %d" % (w, h, sub, lines)
            check("dentro " + tag, all(b[n][0] >= 0 and b[n][1] >= 0 and b[n][2] > 0 and b[n][3] > 0 and b[n][0] + b[n][2] <= w + 1
                                       and b[n][1] + b[n][3] <= h + 1 for n in names))
            over = [(m, n) for i, m in enumerate(names) for n in names[i + 1:]
                    if min(b[m][0] + b[m][2], b[n][0] + b[n][2]) - max(b[m][0], b[n][0]) > 1 and
                    min(b[m][1] + b[m][3], b[n][1] + b[n][3]) - max(b[m][1], b[n][1]) > 1]
            check("sin encimarse " + tag, over, [])
            check("el mapa manda " + tag, b["map"][2] * b["map"][3] >= 0.4 * w * h)
b = T.pooled_breaks(list(range(1, 1001)))
check("clases", len(b) == 6 and b[0] == 1 and b[-1] == 1000 and b == sorted(b))
b = T.pooled_breaks([0] * 900 + list(range(1, 101)))
check("muchos ceros no se comen las clases", len(b) >= 5, True)
b = T.pooled_breaks([-10, -5, -1, 0, 2, 6, 12])
check("con negativos, simétricas", b[1:-1] == [-x for x in reversed(b[1:-1])])
check("un solo valor", T.pooled_breaks([5, 5, 5]), [5.0, 5.0])
check("colores que hablan", (T.raster_ramp("NDVI_2019", "x")[-1], T.raster_ramp("lluvia 2020", "x")[-1], T.raster_ramp("clase", "xy")),
      ("#1F6B3A", "#1B3F7F", ("x", "y")))
check("ffmpeg verificado para cada sistema", X.system_key() in X.WHEELS and all(
    len(sha) == 64 and url.startswith("https://files.pythonhosted.org/") for url, sha, _mb in X.WHEELS.values()))
# ------------------------------------------------------------------------------- frases
CTX = """Capa activa: ríos [id=f]
Capas:
- incendios [id=a] vector/Point, SRC EPSG:4326, visible, 300 entidades, campos: fecha:DateTime, ha:Real, causa:String
- municipios de Colima [id=b] vector/Polygon, SRC EPSG:4326, visible, 10 entidades, campos: NOMGEO:String, POB_2000:Integer, POB_2010:Integer, POB_2020:Integer
- NDVI_2019 [id=c] raster, SRC EPSG:32613, visible, 1 banda
- NDVI_2021 [id=d] raster, SRC EPSG:32613, visible, 1 banda
- NDVI_2023 [id=e] raster, SRC EPSG:32613, visible, 1 banda
- ríos [id=f] vector/LineString, SRC EPSG:4326, visible, 20 entidades, campos: NOMBRE:String"""
A = "make_time_animation"
CASES = [
    ("haz un gif de los incendios por mes", {"format": "gif", "step": "mes", "layer": "incendios"}),
    ("hazme un gift de los incendios", {"format": "gif", "layer": "incendios"}),
    ("anima la capa incendios por semana de 2019 a 2021 en estilo oscuro para instagram",
     {"size": "cuadrado", "style": "oscuro", "step": "semana", "layer": "incendios", "start": "2019-01-01", "end": "2021-12-31"}),
    ("mapa animado de incendios cada 15 días", {"step": "15 días", "layer": "incendios"}),
    ("haz un video y un gif de los incendios que dure 20 segundos", {"format": "ambos", "seconds": 20, "layer": "incendios"}),
    ("haz un video de incendios coloreado por el campo ha", {"format": "mp4", "layer": "incendios", "value": "ha"}),
    ("haz un gif mostrando sólo los incendios de cada año, titulado «Incendios en Jalisco»",
     {"format": "gif", "title": "Incendios en Jalisco", "step": "año", "mode": "periodo", "layer": "incendios"}),
    ("guarda un gif de incendios en D:/mapas/fuego.gif", {"path": "D:/mapas/fuego.gif", "layer": "incendios"}),
    ("haz un video vertical de los incendios de la vista actual, despacio",
     {"format": "mp4", "size": "historia", "extent": "vista", "speed": 0.5, "layer": "incendios"}),
    ("crea un video de la evolución de la población", {"format": "mp4", "layer": "municipios de Colima", "value": "pob"}),
    ("cómo ha evolucionado la población en el tiempo", {"layer": "municipios de Colima", "value": "pob"}),
    ("muestra cómo crecieron los municipios de Colima año con año", {"step": "año", "layer": "municipios de Colima"}),
    ("quiero ver cómo ha cambiado el ndvi con el tiempo", {"layer": "ndvi"}),
    ("haz un timelapse con las capas ndvi que dure 10 segundos", {"format": "mp4", "seconds": 10, "layer": "ndvi"}),
    ("haz un gif con NDVI_2019 y NDVI_2023", {"format": "gif", "layers": ["NDVI_2019", "NDVI_2023"]}),
    ("haz una animación", {}),
    ("gif de los incendios de 2018 a 2021, sin que se acumulen, colores pastel y que se titule Fuego en la sierra",
     {"format": "gif", "style": "pastel", "mode": "periodo", "title": "Fuego en la sierra", "layer": "incendios",
      "start": "2018-01-01", "end": "2021-12-31"}),
    ("anima los incendios con colores pastel", {"style": "pastel", "layer": "incendios"}),
    ("anima los incendios semana a semana", {"step": "semana", "layer": "incendios"}),
    ("haz un gif de los huracanes", {"format": "gif", "layer": "huracanes"}),      # no está: la herramienta lo dirá
    ("make an animated map of incendios by month", {"step": "mes", "layer": "incendios"}),
    ("make a video of how ndvi changed over time, slower", {"format": "mp4", "speed": 0.5, "layer": "ndvi"}),
    ("faça um gif dos incendios por ano", {"format": "gif", "step": "año", "layer": "incendios"}),
    ("fais une animation de incendios par mois", {"step": "mes", "layer": "incendios"}),
]


def steps(text, ctx=CTX):
    r = parse_intent(text, ctx)
    return [(s["tool"], s["args"]) for s in r[1]["steps"]] if r[0] == "plan" else r[0]


for text, want in CASES:
    check(text, steps(text), [(A, want)])
    es = translate(text, CTX)
    check("ida y vuelta: " + text, bool(es) and steps(es)[0][0], A)
    if es and "path" not in want:
        got = steps(es)[0][1]
        check("conserva lo pedido: " + text, {k: v for k, v in want.items() if k != "format" and got.get(k) != v}, {})
for text, first in (("haz un gif de los sismos de Guerrero de 2015 a 2025", {"start": "2015-01-01", "end": "2025-12-31", "states": ["Guerrero"]}),
                    ("fais une vidéo des séismes de Oaxaca de 2010 à 2020", {"start": "2010-01-01", "end": "2020-12-31", "states": ["Oaxaca"]})):
    got = steps(text)
    check(text, [t for t, _a in got], ["download_ssn_quakes", A])
    check("datos: " + text, got[0][1], first)
    check("anima lo que bajó: " + text, got[1][1]["layer"], "sismos")
for text in ("¿qué capas puedo animar?", "¿puedes hacer gifs?", "which layers can be animated?"):
    check(text, steps(text), [("list_time_layers", {})])
for text in ("animales en peligro", "qué es un gif", "carga el video del dron", "cambia el color de los ríos", "abre el controlador temporal",
             "crecimiento de la población en el tiempo en Jalisco", "convierte la capa temporal en permanente", "pinta los ríos de azul",
             "gráfica de incendios por año"):
    got = steps(text)
    check("no es animación: " + text, isinstance(got, list) and any(t in (A, "list_time_layers") for t, _a in got), False)
# ------------------------------------------------------------------------------- «ahora más lento»
check("sin animación previa no aplica", steps("ahora más lento"), None)
T.LAST.update({"layer": "a", "format": "gif", "step": "mes"})
for text, want in (("ahora más lento", {"speed": 0.5}), ("hazlo en video", {"format": "mp4"}), ("lo mismo pero por año", {"step": "año"}),
                   ("que dure 20 segundos", {"seconds": 20}), ("hazlo vertical para historias", {"size": "historia"}),
                   ("repite el GIF con fuente: INEGI", {"source": "INEGI"}), ("now slower", {"speed": 0.5})):
    check(text, steps(text), [(A, dict({"layer": "a", "format": "gif", "step": "mes"}, **want))])
for text in ("ahora pinta los ríos de azul", "ahora oculta la capa ríos"):
    got = steps(text)
    check("no repite: " + text, isinstance(got, list) and got[0][0] == A, False)
T.LAST.clear()


# ------------------------------------------------------------------------------- camino completo del chat (con corrector)
class Modelo:
    label = "falso"

    def status(self):
        return True, "falso"

    def chat(self, messages, schema=None):
        return '{"action":"answer","message":"MODELO"}'


def chat(text):
    p = HybridProvider(RulesProvider(), Modelo())
    p.reply_lang = "es"
    return json.loads(p.chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + CTX},
                              {"role": "user", "content": text}]))


for text in ("haz un gif de los incendios por mes", "hazme un timelapse del ndvi", "anímame los incendios",
             "guarda un gif de incendios en D:/mapas/fuego.gif", "haz un mp4 de la población", "make a gif of incendios by year"):
    got = chat(text)
    check("chat: " + text, (got.get("steps") or [{}])[0].get("tool"), A)
    if "D:/" in text:
        check("la ruta llega igual", got["steps"][0]["args"].get("path"), "D:/mapas/fuego.gif")
# ------------------------------------------------------------------------------- lo que ve y aprende el modelo
import random  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "training"))
import familias_animacion as F  # noqa: E402
from owen.core.router import tools_text  # noqa: E402
from specs import load_registry  # noqa: E402

REG = load_registry(os.path.join(os.path.dirname(F.__file__), "tool_specs.json"))
sets = [[F.reserved()]] + [[F.examples(j, k, random.Random(j * 100 + k)) for k in range(12)] for j in range(3)]
for group in sets:
    for ctx, cases in group:
        check("todos los temas", tuple(c[0] for c in cases), F.TOPICS)
        for tag, request, _reply, plan in cases:
            detail = tools_text(REG, request, api=2).split("DETALLADAS PARA ESTA PETICIÓN:")[-1]
            for st in plan:
                REG.get(st["tool"]).validate(st["args"])
                check("el modelo ve %s: %s" % (st["tool"], request), st["tool"] in detail)
said = [set(q for _c, cs in g for _t, q, _r, _s in cs) for g in sets]
check("examen y repartos sin frases repetidas", any(a & b for i, a in enumerate(said) for b in said[i + 1:]), False)
for text in ("quiero ver cómo cambia con los años", "cómo creció la ciudad de 1980 a 2020", "how did the forest change over time"):
    check("detallada: " + text, "make_time_animation" in tools_text(REG, text, api=2).split("DETALLADAS")[-1])
check("no estorba", "make_time_animation" in tools_text(REG, "cambia el color de los ríos", api=2).split("DETALLADAS")[-1], False)
for text in ("¿alguna de mis capas sirve para un video en el tiempo?", "¿qué capas puedo animar?", "dime cuáles capas sirven para un gif"):
    r = parse_intent(text, CTX)
    check("consulta: " + text, r and r[1]["steps"][0]["tool"], "list_time_layers")
print("%d / %d" % (ok, ok + bad))
