"""Trazo de carreteras y vías férreas (2.71.0) sin QGIS: normas, geometría, rasante y las frases en es/en/pt/fr por el camino del chat.
Correr desde la raíz: python3 pruebas/trazo_ml.py"""
import json
import math
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ["OWEN_STRICT_RULES"] = "1"
import numpy as np
from owen.core import guards, route_design as R, route_norms as N
from owen.providers.hybrid import HybridProvider
from owen.providers.priority import translate
from owen.providers.rules import RulesProvider, parse_intent

ok = bad = 0


def check(name, got, want=True):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", got, "esperado", want)


def near(name, got, want, tol):
    check("%s (%.4f ≈ %.4f)" % (name, got, want), abs(got - want) <= tol)


def fails(name, fn, text, kind=N.NormError):
    try:
        fn()
    except kind as exc:
        check(name, text in str(exc))
    else:
        check(name, False)


# ------------------------------------------------------------------------------- valores de norma
p = N.road("C", "montanoso", 50)
near("radio mínimo a 50 km/h, 17°", p["rmin"], 70, 0)
near("pendiente máxima", p["gmax"], .08, 1e-9)
near("sobreelevación en la curva más cerrada", N.cant(p, 70), .10, 1e-9)
near("espiral 10·V·e", N.spiral(p, 70), 50, 0)
near("grado de curvatura", N.degree(1145.92), 1, 1e-9)
check("corona de la tipo C", p["corona"], 10.6)
near("ampliación, tabla III.6 (17° a 50 km/h: 2.76 m)", N.widening(p, 1145.92 / 17), 3.0, 1e-9)
near("ampliación, tabla III.5 (4.25° a 70 km/h: 0.99 m)", N.widening(N.road("B", "montanoso", 70), 1145.92 / 4.25), 1.0, 1e-9)
check("K de la tabla III.13 cuando pide más que la fórmula", N.road("A", "plano", 110)["k_crest"], 87)
check("pide menos pendiente", N.road("C", "montanoso", 50, grade=5)["gmax"], .05)
check("pide más de la norma: se queda en la norma y lo dice", (N.road("C", "montanoso", 50, grade=12)["gmax"], len(N.road("C", "montanoso", 50, grade=12)["notes"])), (.08, 1))
check("cuatro carriles", (N.road("A", "plano", lanes=4)["type"], N.road("ET4")["lanes"]), ("A4", 4))
fails("velocidad que no está en la tabla", lambda: N.road("C", "plano", 85), "de 10 en 10")
fails("tipo que no existe", lambda: N.road("X"), "ET, A, B, C o D")
fails("cuatro carriles sólo ET y A", lambda: N.road("C", lanes=4), "cuatro carriles")
r = N.rail("carga", "plano", 80)
check("clase de vía", r["klass"], 4)
check("clase de vía mixta: el tren de carga también cuenta", N.rail("mixta", speed=100)["klass"], 4)
near("radio de vía férrea: 11.8·V²/(Ea+Eu)", r["rmin"], 505, 0)
near("sobreelevación más desbalance = equilibrio", N.cant(r, 505) + N.unbalance(r, 505), 11.8 * 6400 / 505, 1e-6)
check("nunca más de lo que permite la NOM", all(N.cant(q, q["rmin"]) <= 152 and N.unbalance(q, q["rmin"]) <= 76.5
                                                 for q in (N.rail(u, speed=v) for u, v in (("carga", 40), ("mixta", 100), ("pasajeros", 160)))))
fails("tren de alta velocidad", lambda: N.rail("pasajeros", speed=250), "20 a 177 km/h")
for q in (p, r, N.road("ET4"), N.rail("pasajeros", tracks=2)):
    check("cada valor lleva su documento", all(k in N.SOURCES for _a, _b, k in N.sheet(q)))
    check("cada documento oficial lleva su dirección", all(N.SOURCES[k][2].startswith("https://") for _a, _b, k in N.sheet(q) if k != "owen"))

# ------------------------------------------------------------------------------- trazos completos sobre un terreno conocido
SIDE = 340
yy, xx = np.mgrid[0:SIDE, 0:SIDE] * 30.0
HILLS = 170 * np.exp(-((xx - 5000) / 1500) ** 2) * (1.1 + np.sin(yy / 1800)) + 14 * np.sin(xx / 700) * np.cos(yy / 900) + 300
A, B = (900.0, 1500.0), (9000.0, 8400.0)


def design(params, line=False, stops=(A, B), blocked=None, z=HILLS, cover=None):
    return R.route(R.Ground(0, SIDE * 30.0, 30.0, z, cover, blocked), params, list(stops), line=line)


for name, q in (("carretera C", N.road("C", "lomerio", 70)), ("vía férrea", N.rail("carga", "lomerio", 60))):
    d = design(q)
    x, y, _t, _k = d.axis.at([0, d.axis.length])
    near(name + ": sale del origen", math.dist((x[0], y[0]), A), 0, 1e-6)
    near(name + ": llega al destino", math.dist((x[1], y[1]), B), 0, 1e-6)
    check(name + ": cumple", [c for c in d.checks if c[3] == "no cumple"], [])
    # la curvatura nunca salta: la espiral la lleva de cero a 1/R
    s = np.arange(0, d.axis.length, 1.0)
    x, y, th, k = d.axis.at(s)
    check(name + ": radio en cada metro", float(np.abs(k).max()) <= 1 / q["rmin"] + 1e-9)
    check(name + ": curvatura continua", float(np.abs(np.diff(k)).max()) < 1 / q["rmin"] / 15)
    step = np.hypot(np.diff(x), np.diff(y))
    check(name + ": sin huecos", float(step.max()) < 1.001 and float(step.min()) > .99)
    grade = np.abs(np.diff(d.z) / np.diff(d.s))
    check(name + ": pendiente en cada estación", float(grade.max()) <= q["gmax"] + 1e-6)
    near(name + ": la rasante sale del terreno", d.z[0], d.ground[0], 1.0)
    # volumen por áreas medias, comprobado aparte
    vol = float(np.sum((d.cut[1:] + d.cut[:-1]) / 2 * np.diff(d.s)))
    check(name + ": volumen de corte", d.volume_cut <= vol * 1.02 + 5)
wall = np.zeros((SIDE, SIDE), bool)
wall[SIDE - 230:SIDE - 90, 120:135] = True               # y 2700–6900 m, x 3600–4050 m
d = design(N.road("C", "lomerio", 70), blocked=wall)
x, y, _t, _k = d.axis.at(np.arange(0, d.axis.length, 5.0))
inside = wall[np.clip(((SIDE * 30.0 - y) / 30).astype(int), 0, SIDE - 1), np.clip((x / 30).astype(int), 0, SIDE - 1)]
check("rodea la zona que se evita", int(inside.sum()), 0)
box = np.zeros((SIDE, SIDE), bool)
box[:, 150:155] = True
fails("si no hay paso, lo dice", lambda: design(N.road("C", "lomerio", 70), blocked=box), "", R.RouteError)
flat = design(N.rail("pasajeros", "plano", 100), z=np.full((SIDE, SIDE), 50.0))
near("en terreno plano va casi derecho", flat.axis.length / math.dist(A, B), 1, .01)
check("en terreno plano no hay túneles", flat.built("tunel"), 0)

# ------------------------------------------------------------------------------- frases
CTX = """Capa activa: Municipios [id=mun1]
Capas:
- Municipios [id=mun1] vector/MultiPolygon, SRC EPSG:4326, visible, 43 entidades, campos: NOMBRE:String
- Área protegida [id=anp1] vector/MultiPolygon, SRC EPSG:4326, visible, 3 entidades, campos: nombre:String
- Mi eje [id=eje1] vector/LineString, SRC EPSG:32614, visible, 1 entidades, campos: id:Integer
- Paradas [id=par1] vector/Point, SRC EPSG:32614, visible, 4 entidades, campos: id:Integer
- MDE sierra [id=mde1] raster, SRC EPSG:32614, visible, 1 banda"""


class Model:
    label = "falso"

    def status(self):
        return True, "falso"

    def chat(self, messages, schema=None):
        return '{"action":"answer","message":"MODELO"}'


def chat(*said, lang="es", ctx=CTX):
    provider = HybridProvider(RulesProvider(), Model())
    provider.reply_lang = lang
    messages = [{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + ctx}]
    for text in said:
        messages.append({"role": "user", "content": text})
        out = provider.chat(messages)
        messages.append({"role": "assistant", "content": out})
    return json.loads(out)


def got(*said, **kw):
    out = chat(*said, **kw)
    steps = out.get("steps") or []
    return steps[0]["args"] if len(steps) == 1 and steps[0]["tool"] in ("design_route", "route_standards") else [s["tool"] for s in steps] or out.get("message")


ROAD, RAIL = {"kind": "carretera"}, {"kind": "ferrocarril"}
VJ = {"start": "Ciudad Victoria", "end": "Jaumave"}
CASES = [
    ("Traza una carretera de Ciudad Victoria a Jaumave", {**ROAD, **VJ}),
    ("traza una carretera tipo C de Ciudad Victoria a Jaumave a 60 km/h", {**ROAD, **VJ, "type": "C", "speed": 60}),
    ("Traza una carretera tipo B a 80 km/h de Ciudad Victoria a Jaumave, Tamaulipas, pasando por Güémez",
     {**ROAD, "type": "B", "speed": 80, "start": "Ciudad Victoria", "end": "Jaumave, Tamaulipas", "via": ["Güémez"]}),
    ("diseña una vía férrea de carga de Reynosa a Matamoros con todo lo que pide la norma", {**RAIL, "type": "carga", "start": "Reynosa", "end": "Matamoros"}),
    ("traza la via del tren de Reynosa a Matamoros con pendiente máxima de 1 %", {**RAIL, "start": "Reynosa", "end": "Matamoros", "max_grade": 1.0}),
    ("haz el trazo de un ferrocarril de pasajeros entre Querétaro y Celaya a 160 km/h",
     {**RAIL, "type": "pasajeros", "start": "Querétaro", "end": "Celaya", "speed": 160}),
    ("propón una autopista de cuatro carriles de Saltillo a Monterrey", {**ROAD, "type": "A4", "start": "Saltillo", "end": "Monterrey"}),
    ("quiero que traces una carretera que conecte Jaumave con Tula, Tamaulipas evitando la capa Área protegida",
     {**ROAD, "start": "Jaumave", "end": "Tula, Tamaulipas", "avoid": "anp1"}),
    ("traza una carretera nueva de 23.72, -99.13 a 23.41, -99.38", {**ROAD, "start": "23.72, -99.13", "end": "23.41, -99.38"}),
    ("traza una carretera tipo D siguiendo la línea Mi eje", {**ROAD, "type": "D", "line": "eje1"}),
    ("traza una vía férrea con los puntos de la capa Paradas y el MDE sierra", {**RAIL, "line": "par1", "dem": "mde1"}),
    ("traza una carretera con mi línea", {**ROAD, "line": "eje1"}),
    ("trasa una carretera de Victoria a Jaumave en terreno montañoso", {**ROAD, "start": "Victoria", "end": "Jaumave", "terrain": "montanoso"}),
    ("diseña una vía férrea de doble vía de carga y pasajeros desde Apizaco hasta Puebla", {**RAIL, "type": "mixta", "tracks": 2, "start": "Apizaco", "end": "Puebla"}),
    ("traza un camino rural de El Refugio a San José de las Flores", {**ROAD, "type": "D", "start": "El Refugio", "end": "San José de las Flores"}),
    ("quiero una carretera de Reynosa a Matamoros", {**ROAD, "start": "Reynosa", "end": "Matamoros"}),
    ("me gustaría que trazaras una vía de tren entre Tampico y Ciudad Madero", {**RAIL, "start": "Tampico", "end": "Ciudad Madero"}),
    ("traza vías de ferrocarril de Reynosa a San Fernando con todo lo que las normas piden", {**RAIL, "start": "Reynosa", "end": "San Fernando"}),
    ("traza una carretera de Oaxaca a Puerto Escondido pasando por Sola de Vega y Juquila, tipo C, a 60 km/h, con pendiente máxima del 7%",
     {**ROAD, "type": "C", "speed": 60, "max_grade": 7.0, "start": "Oaxaca", "end": "Puerto Escondido", "via": ["Sola de Vega", "Juquila"]}),
    ("haz una carretera de Llera a González", {**ROAD, "start": "Llera", "end": "González"}),
    ("¿por dónde pasaría una carretera de Victoria a Jaumave?", {**ROAD, "start": "Victoria", "end": "Jaumave"}),
    ("encuentra la mejor ruta para una vía férrea de Reynosa a Río Bravo", {**RAIL, "start": "Reynosa", "end": "Río Bravo"}),
    ("revisa mi trazo Mi eje con la norma de carretera tipo C a 60", {**ROAD, "type": "C", "line": "eje1", "speed": 60}),
    ("muéstrame las normas de carreteras", ROAD), ("¿qué normas aplican para trazar una vía férrea?", RAIL),
    ("where would a road from Reynosa to Matamoros go?", {**ROAD, "start": "Reynosa", "end": "Matamoros"}),
    ("design a type C road from Ciudad Victoria to Jaumave at 60 km/h", {**ROAD, **VJ, "type": "C", "speed": 60}),
    ("plan a freight railway from Reynosa to Matamoros with a maximum grade of 1%", {**RAIL, "type": "carga", "start": "Reynosa", "end": "Matamoros", "max_grade": 1.0}),
    ("trace uma ferrovia de carga de Reynosa a Matamoros", {**RAIL, "type": "carga", "start": "Reynosa", "end": "Matamoros"}),
    ("projete uma rodovia de Reynosa a Matamoros passando por Río Bravo", {**ROAD, "start": "Reynosa", "end": "Matamoros", "via": ["Río Bravo"]}),
    ("trace une route de Reynosa à Matamoros en évitant la couche Área protegida", {**ROAD, "start": "Reynosa", "end": "Matamoros", "avoid": "anp1"}),
    ("trace une voie ferrée de fret de Reynosa à Matamoros", {**RAIL, "type": "carga", "start": "Reynosa", "end": "Matamoros"}),
    ("¿qué pide la norma para una carretera tipo B a 90 km/h?", {**ROAD, "type": "B", "speed": 90}),
    ("¿cuál es el radio mínimo de una vía férrea de carga a 80 km/h?", {**RAIL, "type": "carga", "speed": 80}),
    ("¿cuál es la pendiente máxima de una carretera tipo C en terreno montañoso?", {**ROAD, "type": "C", "terrain": "montanoso"}),
    ("what is the minimum radius for a passenger railway at 160 km/h?", {**RAIL, "type": "pasajeros", "speed": 160}),
]
LANG = ("en", ("design", "plan", "what", "where")), ("pt", ("trace uma", "projete")), ("fr", ("trace une",))
low = lambda v: {k: low(x) for k, x in v.items()} if isinstance(v, dict) else [low(x) for x in v] if isinstance(v, list) else v.lower() if isinstance(v, str) else v  # noqa: E731
for text, want in CASES:
    lang = next((c for c, starts in LANG if text.startswith(starts)), "es")
    out = got(text, lang=lang)
    check(text, low(out), low(want))
    es = translate(text, CTX)
    back = parse_intent(es, CTX) if es else None
    check("ida y vuelta: " + text + " → " + str(es), low(back[1]["steps"][0]["args"]) if back and back[0] == "plan" else back, low(want))
check("las dos cosas en una frase", got("traza una carretera y una vía férrea de Reynosa a Matamoros"), ["design_route"] * 2)
# ------------------------------------------------------------------------------- lo que falta se pregunta y se contesta
ASK = "traza una carretera tipo C"
check("pregunta de dónde a dónde", "¿De dónde a dónde" in str(got(ASK)))
for reply in ("de Ciudad Victoria a Jaumave", "Ciudad Victoria a Jaumave", "Ciudad Victoria - Jaumave", "desde Ciudad Victoria hasta Jaumave"):
    check("contesta: " + reply, low(got(ASK, reply)), low({**ROAD, **VJ, "type": "C"}))
check("cambia de tema", isinstance(got(ASK, "mejor pinta los municipios de rojo"), dict), False)
# ------------------------------------------------------------------------------- cambios al último trazo
check("sin trazo previo no aplica", isinstance(got("ahora a 60 km/h"), dict), False)
BASE = {**ROAD, **VJ, "type": "C", "speed": 80}
N.LAST.update(BASE)
for text, want in (("ahora a 60 km/h", {**BASE, "speed": 60}), ("lo mismo evitando la capa Área protegida", {**BASE, "avoid": "anp1"}),
                   ("ahora con pendiente máxima de 5 %", {**BASE, "max_grade": 5.0}), ("ahora pasando por Palmillas", {**BASE, "via": ["Palmillas"]}),
                   ("ahora como vía férrea de carga", {**RAIL, **VJ, "type": "carga"}), ("lo mismo pero de Tula a Ocampo", {**BASE, "start": "Tula", "end": "Ocampo"}),
                   ("repite el trazo", BASE), ("now at 60 km/h", {**BASE, "speed": 60}), ("¿y si es tipo B?", {**ROAD, **VJ, "type": "B"})):
    check(text, low(got(text)), low(want))
for text in ("ahora píntala de rojo", "ahora exporta el trazo a pdf", "ahora haz un buffer de 60 m", "ahora descarga los municipios de Tamaulipas", "ahora selecciona los municipios"):
    check("no repite el trazo: " + text, isinstance(got(text), dict), False)
N.LAST.clear()
# ------------------------------------------------------------------------------- frases vecinas que no son un trazo
for text in ("descarga las carreteras de Tamaulipas", "carga las carreteras de la carta F14B24", "dibuja las carreteras de rojo", "haz un buffer de 500 m a las carreteras",
             "selecciona las carreteras con pendiente máxima mayor a 5", "¿cuántas carreteras hay en Reynosa?", "crea una capa de carreteras",
             "haz un perfil de la carretera", "calcula la longitud de la carretera", "genera un mapa de carreteras de Jalisco", "crea un mapa de vías férreas",
             "detecta los caminos en la imagen", "¿qué norma usa el mapa?", "haz un mapa con norma de Municipios", "zona a 10 minutos por carretera de Paradas",
             "encuentra el camino más corto de Reynosa a Matamoros", "¿cuánto tiempo hago por carretera de Reynosa a Matamoros?",
             "¿qué distancia hay por carretera de Reynosa a Matamoros?", "busca carreteras cerca de Reynosa", "quiero ver las carreteras de Reynosa",
             "traza las curvas de nivel", "crea una ruta de salida para los archivos", "traza una línea de Reynosa a Matamoros"):
    out = chat(text)
    check("no es trazo: " + text, [s["tool"] for s in out.get("steps") or [] if s["tool"] in ("design_route", "route_standards")], [])
# ------------------------------------------------------------------------------- encadenado con capas abiertas
check("trae capas nuevas", bool(guards._BRINGS.search("design_route")))
# ------------------------------------------------------------------------------- una biblioteca de cálculo que se equivoca
# (OpenBLAS 0.3.20 de QGIS 3.28 en Ubuntu: con procesadores nuevos la rasante salía mal; pasó en GitHub el 23-dic-2026)
rng = np.random.default_rng(7)
A, B = rng.random((150, 90)), rng.random((150, 90))
GRAM = np.einsum("ij,ik->jk", A, A, optimize=False) + np.eye(90)      # sin OpenBLAS, para no comparar contra el mismo error
real_close, real_inv = R._close, np.linalg.inv


def is_inverse(m):
    x = rng.random(90)
    return np.allclose(m @ (GRAM @ x), x, rtol=1e-7)


check("inversa", is_inverse(R._inverse(GRAM)))
for name, factor in (("sin números", np.nan), ("con error", 1.01)):
    np.linalg.inv = lambda m: real_inv(m) * factor
    check("inversa mal calculada, " + name, is_inverse(R._inverse(GRAM)))
np.linalg.inv = real_inv
WANT = np.einsum("ij,ik->jk", A, B, optimize=False)
check("producto", np.allclose(R._product(A, B), WANT, rtol=1e-10))
R._close = lambda a, b: False
check("producto de respaldo", np.allclose(R._product(A, B), WANT, rtol=1e-10))
R._close = real_close
check("detecta números inválidos", R._close(np.array([np.nan]), np.array([1.0])), False)
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
