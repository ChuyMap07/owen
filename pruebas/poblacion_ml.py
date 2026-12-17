"""Mapas de población de México (2.39.0) sin QGIS: temas, escalas, cálculos (tasa de crecimiento, pirámide,
cortes divergentes) y reglas es/en/pt/fr (frases como las de un atlas escolar). Correr: python3 pruebas/poblacion_ml.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from owen.core import poblacion as P  # noqa: E402
from owen.core.text import normalize  # noqa: E402
from owen.providers import poblacion_rules as R  # noqa: E402
from owen.providers import rules  # noqa: E402
from owen.tools.poblacion_tools import diverging_breaks  # noqa: E402

ok = bad = 0


def check(name, cond, info=""):
    global ok, bad
    if cond:
        ok += 1
        print("OK |", name)
    else:
        bad += 1
        print("XX |", name, "|", info)


# temas
for text, topic in [("Población absoluta y relativa, 2020", "poblacion"), ("densidad de población", "poblacion"),
                    ("Crecimiento de la población, 2010-2020", "crecimiento"), ("Pirámide de población", "piramide"),
                    ("Población urbana", "urbana"), ("hablantes de lengua indígena", "indigena"),
                    ("Población afromexicana", "afro"), ("Saldo neto migratorio", "migracion"),
                    ("Población Económicamente Activa", "pea"), ("population pyramid", "piramide"),
                    ("crescimento populacional", "crecimiento"), ("population urbaine", "urbana"),
                    ("curvas de nivel", None), ("mapa de pendientes", None)]:
    got = P.topic_of(text)
    check("tema «%s»" % text, got == topic, got)

# escalas
for text, topic, lv in [("(escala: estatal)", "poblacion", "estados"), ("por municipio", "indigena", "municipios"),
                        ("escala: localidad", "urbana", "localidades"), ("por municipio", "migracion", None),
                        ("pirámide nacional", "piramide", "nacional"), ("by state", "pea", "estados")]:
    got = P.level_in(text, topic)
    check("escala «%s» (%s)" % (text, topic), got == lv, got)
check("escala usual de indígena = municipios", P.level_for("indigena") == "municipios")
check("migración sólo por estado", P.level_for("migracion", "municipios") == "estados")

# cálculos: México 2010 → 2020 (112 336 538 → 126 014 024) ≈ 1.2 % anual según INEGI
r = P.growth_rate(112336538, 126014024)
check("tasa de crecimiento nacional ≈ 1.2 %%", 1.1 < r < 1.25, r)
check("años entre censos ≈ 9.76", abs(P.years_between() - 9.76) < 0.01, P.years_between())
check("tasa sin dato = None", P.growth_rate(None, 5) is None)
d = P.derive({"POBTOT": 1000, "AREA_KM2": 10, "P3YM_HLI": 90, "P_3YMAS": 900, "POB_AFRO": 20, "PEA": 400,
              "P_12YMAS": 800, "POB_URB": 700, "POB2010": 900, "SALDO": -50, "P_5YMAS": 950}, {"POBTOT": 10000})
check("derive", d["DENS"] == 100 and d["PCT_HLI"] == 10 and d["PCT_AFRO"] == 2 and d["PCT_PEA"] == 50 and
      d["PCT_URB"] == 70 and d["PCT_NAC"] == 10 and d["SALDO_PCT"] == -5.26 and d["TCMA"] > 0, d)
rec = {}
for i, g in enumerate(P.AGES):
    rec["P_%s_M" % g] = 100 - 4 * i
    rec["P_%s_F" % g] = 104 - 4 * i
rows = P.pyramid(rec)
check("pirámide 18 grupos", rows and len(rows) == 18 and rows[0][0] == "0A4" and rows[-1][0] == "85YMAS")
s = P.pyramid_summary(rows)
check("resumen de la pirámide", s["pct_young"] + s["pct_work"] + s["pct_old"] > 99.8 and s["ratio"] < 100, s)
check("pirámide sin datos = None", P.pyramid({"P_0A4_M": 1}) is None)
b = diverging_breaks([-4.2, 1, 6.8], 0, 6)
check("cortes divergentes simétricos", len(b) == 7 and b[3] == 0 and abs(b[0] + b[-1]) < 1e-9 and b[-1] >= 6.8, b)
check("etiqueta de edad", P.age_label("85YMAS") == "85 y más" and P.age_label("15A19") == "15-19")

# reglas
PLAN = [
    ("es", "Población absoluta y relativa, 2020 (escala: estatal)", {"topic": "poblacion"}),
    ("es", "Crecimiento de la población, 2010-2020 (escala: estatal)", {"topic": "crecimiento"}),
    ("es", "Pirámide de población, 2020 (pirámide nacional)", {"topic": "piramide"}),
    ("es", "Población urbana, 2020 (escala: localidad)", {"topic": "urbana"}),
    ("es", "Población hablante de lengua indígena, 2020 (escala: municipal)", {"topic": "indigena"}),
    ("es", "Población afromexicana, 2020 (escala: municipal)", {"topic": "afro"}),
    ("es", "Saldo neto migratorio, 2020 (escala: estatal)", {"topic": "migracion"}),
    ("es", "Población Económicamente Activa, 2020 (escala: estatal)", {"topic": "pea"}),
    ("es", "hazme el mapa de densidad de población de México", {"topic": "poblacion"}),
    ("es", "mapa de la población indígena de México por estado", {"topic": "indigena", "level": "estados"}),
    ("es", "pirámide de población de Jalisco", {"topic": "piramide", "state": "Jalisco"}),
    ("es", "haz la pirámide de edades de Nuevo León", {"topic": "piramide", "state": "Nuevo León"}),
    ("es", "mapa del crecimiento de la población por municipio", {"topic": "crecimiento", "level": "municipios"}),
    ("es", "dame el mapa de la PEA de México", {"topic": "pea"}),
    ("es", "mapa de los afrodescendientes en México", {"topic": "afro"}),
    ("es", "quiero un mapa de la migración interna por estado", {"topic": "migracion"}),
    ("es", "muestra la población urbana de México por estado", {"topic": "urbana", "level": "estados"}),
    ("en", "population pyramid of Mexico", {"topic": "piramide"}),
    ("en", "map of population growth in Mexico by state", {"topic": "crecimiento"}),
    ("en", "make a map of net migration in Mexico", {"topic": "migracion"}),
    ("pt", "mapa da população urbana do México", {"topic": "urbana"}),
    ("pt", "pirâmide etária do México", {"topic": "piramide"}),
    ("fr", "carte de la population afro-mexicaine", {"topic": "afro"}),
    ("fr", "pyramide des âges du Mexique", {"topic": "piramide"}),
    # variantes (17-dic: «si se le piden variantes… que la descargue y lo haga»)
    ("es", "mapa de viviendas con internet de México por estado", {"topic": "variable", "variable": "VPH_INTER"}),
    ("es", "haz un mapa del grado promedio de escolaridad por municipio de todo el país",
     {"topic": "variable", "variable": "GRAPROES", "level": "municipios"}),
    ("es", "mapa de viviendas sin agua de México por municipio",
     {"topic": "variable", "variable": "VPH_AGUAFV", "level": "municipios"}),
    ("es", "quiero el mapa de la población con discapacidad por estado",
     {"topic": "variable", "variable": "PCON_DISC"}),
    ("es", "crecimiento de la población de Jalisco y Colima por municipio",
     {"topic": "crecimiento", "states": ["Jalisco", "Colima"], "level": "municipios"}),
    ("es", "haz el mapa del crecimiento de la población de Oaxaca",
     {"topic": "crecimiento", "states": ["Oaxaca"]}),
    ("es", "mapa de la población urbana de Nuevo León", {"topic": "urbana", "states": ["Nuevo León"]}),
    ("es", "mapa del saldo migratorio de los estados del norte: Sonora, Chihuahua, Coahuila y Nuevo León",
     {"topic": "migracion", "states": ["Sonora", "Chihuahua", "Coahuila", "Nuevo León"]}),
    ("en", "map of households with internet in Mexico by state", {"topic": "variable", "variable": "VPH_INTER"}),
]
for lang, text, args in PLAN:
    got = R.population_intent(text, normalize(text))
    real = got and got[0] == "plan" and got[1]["steps"][0]["args"]
    check("[%s] %s" % (lang, text), real == args, got)
    if lang != "es":
        es = R.to_spanish_phrase(text)
        back = es and R.population_intent(es, normalize(es))
        check("  traducción «%s»" % es, back and back[1]["steps"][0]["args"] == args, back)

NONE = ["población por municipio de Colima", "población indígena por municipio de Chiapas",
        "descarga el censo de Jalisco", "selecciona los municipios con población mayor a 1000",
        "calcula la población en la capa estados", "mapa de población de Brasil", "carga las curvas de nivel",
        "cuál es la población de la capa municipios", "la población",
        "descarga el crecimiento por AGEB de Colima", "viviendas con internet por municipio de Colima",
        "mapa de viviendas con internet"]
for text in NONE:
    check("no es de aquí: «%s»" % text, R.population_intent(text, normalize(text)) is None,
          R.population_intent(text, normalize(text)))
check("dos estados para la pirámide → pregunta",
      R.population_intent("pirámide de Colima y Jalisco", normalize("pirámide de Colima y Jalisco"))[0] == "ask_info")

print("\n%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
