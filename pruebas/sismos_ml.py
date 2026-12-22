"""Sismos del SSN (2.41.0) sin QGIS ni red: lectores (CSV del catálogo, RSS, sismos fuertes, EMSC, USGS), fechas,
magnitudes y profundidad en el texto, filtros, Gutenberg-Richter, perfil, rutas generales y reglas es/en/pt/fr.
Correr desde la raíz: python3 pruebas/sismos_ml.py"""
import datetime as dt
import os
import random
import sys
import tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import ssn as S
from owen.core import toolset
from owen.providers.rules import parse_intent
from owen.providers.priority import translate

ok = bad = 0


def check(name, got, want):
    global ok, bad
    if got == want:
        ok += 1
    else:
        bad += 1
        print("MAL", name, "->", got, "esperado", want)


TODAY = dt.date.today()
# --- lectores
CSV = """Universidad Nacional Autónoma de México
Instituto de Geofísica
Servicio Sismológico Nacional
Fecha y hora local de consulta: 2026-12-16 20:00:00
Fecha,Hora,Magnitud,Latitud,Longitud,Profundidad,Referencia de localizacion,Fecha UTC,Hora UTC,Estatus
2017-09-19,13:14:40,7.1,18.4,-98.72,57,"12 km al NOROESTE de  CHIAUTLA DE TAPIA, PUE",2017-09-19,18:14:40,revisado
2017-09-07,23:49:17,8.2,14.761,-94.103,45.9,"140 km al SUROESTE de  PIJIJIAPAN, CHIS",2017-09-08,04:49:17,revisado
2017-09-08,01:02:03,no calculable,16.0,-95.0,10,"20 km al SUR de  SALINA CRUZ, OAX",2017-09-08,07:02:03,revisado

Esta información es preliminar…
"""
recs = S.parse_ssn_csv(CSV)
check("csv: 3 sismos", len(recs), 3)
check("csv: estado por referencia", [r["cve_ent"] for r in recs], ["21", "07", "20"])
check("csv: nombre del estado", recs[0]["estado"], "Puebla")
check("csv: magnitud no calculable", recs[2]["magnitud"], None)
check("csv: utc", recs[1]["fecha_utc"], "2017-09-08T04:49:17")
check("csv: clase profundidad", recs[0]["clase_prof"], "40–70 km (someros profundos)")
check("csv: clase magnitud", recs[1]["clase_mag"], "gran sismo (M≥8)")
check("csv: periodo del nombre", S.csv_period("SSNMX_catalogo_19000801_20190801_utc.csv"), ("1900-08-01", "2019-08-01"))
try:
    S.parse_ssn_csv("hola,mundo\n1,2")
    check("csv inválido", "sin error", "error")
except S.SSNError:
    check("csv inválido", True, True)

RSS = """<rss><channel><item>
<title>3.0, 30 km al ESTE de  RODOLFO SANCHEZ T(MRO), BC</title>
<description><![CDATA[ <p>Fecha:2026-12-16 15:46:52 (Hora de M&eacute;xico)<br/>Lat/Lon: 31.73/-116.258<br/>Profundidad: 20.1 km </p> ]]></description>
</item><item>
<title>1.4, 7 km al SUROESTE de  SAN JOSE DEL CABO, BCS</title>
<description><![CDATA[ <p>Fecha:2026-12-16 16:57:10 (Hora de M&eacute;xico)<br/>Lat/Lon: 23.009/-109.751<br/>Profundidad: 10.5 km </p> ]]></description>
</item></channel></rss>"""
r2 = S.parse_rss(RSS)
check("rss: 2", len(r2), 2)
check("rss: datos", (r2[0]["magnitud"], r2[0]["latitud"], r2[0]["cve_ent"], r2[1]["estado"]),
      (3.0, 31.73, "02", "Baja California Sur"))

STRONG = ("<form><input type='hidden' name='archivo' value='261130_073600' readonly><input type='hidden' name='evento' "
          "value='1'><input type='hidden' name='fecha' value='2026-11-30' readonly><input type='hidden' name='hora' "
          "value='07:36:00' readonly><input type='hidden' name='latitud' value='16.36' readonly><input type='hidden' "
          "name='longitud' value='-93.858' readonly><input type='hidden' name='profundidad' value='123' readonly>"
          "<input type='hidden' name='magnitud' value='6.8' readonly><input type='hidden' name='epicentro' "
          "value='15 km al NORESTE de  ARRIAGA , CHIS' readonly></form>")
r3 = S.parse_strong(STRONG)
check("fuertes", (len(r3), r3[0]["magnitud"], r3[0]["cve_ent"], r3[0]["clase_prof"]),
      (1, 6.8, "07", "70–150 km (intermedios)"))

EMSC = """#EventID|Time|Latitude|Longitude|Depth/km|Author|Catalog|Contributor|ContributorID|MagType|Magnitude|MagAuthor|EventLocationName
20261201_0000331|2026-12-01T23:59:37.175Z|32.8730|-116.2500|14.2|NEIC|EMSC-RTS|NEIC|2098279|ml|2.7|NEIC|SOUTHERN CALIFORNIA
20261201_0000337|2026-12-01T22:58:36.0Z|20.0270|-97.8110|10.0|UNM|EMSC-RTS|UNM|2098316|m|3.4|UNM|PUEBLA, MEXICO
20261201_0000338|2026-12-01T22:51:06.0Z|15.6580|-97.4200|5.0|UNM|EMSC-RTS|UNM|2098317|m|3.5|UNM|OFFSHORE OAXACA, MEXICO
20261201_0000339|2026-12-01T03:49:05.0Z|14.5|-92.0|60|INET|EMSC-RTS|INET|1|m|4.0|INET|GUATEMALA
"""
r4 = S.parse_emsc(EMSC)
check("emsc: sin California ni Guatemala", len(r4), 2)
check("emsc: hora local", (r4[0]["fecha"], r4[0]["hora"]), ("2026-12-01", "16:58:36"))
check("emsc: estado por región", [r["cve_ent"] for r in r4], ["21", "20"])
check("emsc: fuente", r4[0]["fuente"], "SSN vía EMSC")
check("horario de verano 2017", S.mexico_local(dt.datetime(2017, 7, 1, 12)).hour, 7)
check("sin horario de verano 2025", S.mexico_local(dt.datetime(2025, 7, 1, 12)).hour, 6)
USGS = ("time,latitude,longitude,depth,mag,magType,nst,gap,dmin,rms,net,id,updated,place,type\n"
        "2026-12-16T05:59:49.675Z,14.994,-93.887,47.581,5.4,mww,76,151,2.117,1.07,us,us7000u6hb,x,"
        "\"91 km SW of El Palmarcito, Mexico\",earthquake\n"
        "2026-12-16T05:59:49.675Z,31.0,-104.0,5,3.0,ml,1,1,1,1,tx,tx1,x,\"Texas\",earthquake\n")
r5 = S.parse_usgs(USGS)
check("usgs", (len(r5), r5[0]["fuente"], r5[0]["fecha"]), (1, "USGS", "2026-12-15"))
check("región", (S.in_mexico_region("NEW MEXICO"), S.in_mexico_region("GULF OF CALIFORNIA"),
                 S.state_from_region("NEAR COAST OF GUERRERO, MEXICO")), (False, True, "12"))

# --- consultas
check("bbox estado costero", S.bbox_for(["06"])[0] < -104.7 - 1, True)
check("bbox todo México", S.bbox_for([]), S.MEXICO_BBOX)
check("tramos", S.chunks("2020-01-01", "2020-12-31", 180)[-1], ("2020-12-26", "2020-12-31"))
check("tramos M5", S.chunk_days("2000-01-01", "2020-01-01", 5), 3660)
u = S.emsc_url("2020-01-01", "2020-06-30", S.MEXICO_BBOX, 4)
check("url emsc", ("minmag=4" in u, "end=2020-06-30T23%3A59%3A59" in u, "minlat=13.0" in u), (True, True, True))
check("url usgs", "minmagnitude=5" in S.usgs_url("2020-01-01", "2020-06-30", S.MEXICO_BBOX, 5), True)
allr = recs + r4
check("filtro magnitud", len(S.filter_records(allr, min_mag=7)), 2)
check("filtro fecha", len(S.filter_records(allr, start="2026-01-01")), 2)
check("filtro estado", [r["cve_ent"] for r in S.filter_records(allr, states=["20"])], ["20", "20"])
check("filtro profundidad", len(S.filter_records(allr, max_depth=20)), 3)
dup = [dict(r4[0]), dict(r4[0], latitud=r4[0]["latitud"] + 0.1), r4[1]]
check("sin repetidos", len(S.dedupe(dup)), 2)
with tempfile.TemporaryDirectory() as tmp:
    open(os.path.join(tmp, "SSNMX_catalogo_20100101_20201231.csv"), "w").write(CSV)
    open(os.path.join(tmp, "otro.csv"), "w").write("x")
    found = S.find_local_csvs([tmp, os.path.join(tmp, "no")])
    check("csv locales", len(found), 1)
    check("cubre", bool(S.covering_csv(found, "2015-01-01", "2016-01-01")), True)
    check("no cubre", S.covering_csv(found, "2005-01-01", "2016-01-01"), None)
    # catálogo oficial bajado por la ventana (2.41.1): el .owen.json guarda sus filtros
    q = S.catalog_query("2015-01-01", "2020-12-31", 4, None, None, None, ["12", "20"])
    check("query estados", q["states"], ["GRO", "OAX"])
    name = S.catalog_name(q)
    check("nombre", name, "SSNMX_catalogo_20150101_20201231_owen_GRO_OAX_m4.csv")
    check("periodo del nombre", S.csv_period(name), ("2015-01-01", "2020-12-31"))
    p2 = os.path.join(tmp, name)
    open(p2, "w").write(CSV)
    S.write_csv_meta(p2, q)
    os.utime(p2, (2e9, 2e9))
    found = S.find_local_csvs([tmp])
    sub = S.catalog_query("2016-01-01", "2017-01-01", 4.5, None, None, None, ["20"])
    check("cubre subconjunto", S.covering_csv(found, "2016-01-01", "2017-01-01", sub), p2)
    small = S.catalog_query("2016-01-01", "2017-01-01", 3, None, None, None, ["20"])
    check("magnitud más chica no", S.covering_csv(found, "2016-01-01", "2017-01-01", small),
          os.path.join(tmp, "SSNMX_catalogo_20100101_20201231.csv"))
    other = S.catalog_query("2016-01-01", "2017-01-01", 5, None, None, None, ["07"])
    check("otro estado no", S.meta_covers(q, other), False)
    check("todo México no", S.meta_covers(q, S.catalog_query("2016-01-01", "2017-01-01", 5)), False)
check("oficial: sismos chicos", S.needs_official("auto", "2020-01-01", None), True)
check("oficial: M2", S.needs_official("auto", "2020-01-01", 2), True)
check("oficial: años viejos", S.needs_official("auto", "2005-01-01", 4), True)
check("oficial: EMSC basta", S.needs_official("auto", "2020-01-01", 4), False)
check("oficial: pedido", S.needs_official("ssn", "2020-01-01", 5), True)
check("oficial: emsc", S.needs_official("emsc", "1990-01-01", None), False)
js = S.form_script(q)
check("script", ('"GRO"' in js, "#csvOutput" in js, "checkCaptcha" in js, "inputType" in js), (True,) * 4)

# --- texto
T = dt.date(2026, 12, 17)
P = [("sismos de 2010 a 2020", ("2010-01-01", "2020-12-31")), ("en 2017", ("2017-01-01", "2017-12-31")),
     ("septiembre de 2017", ("2017-09-01", "2017-09-30")),
     ("del 1 de enero de 2020 al 31 de marzo de 2021", ("2020-01-01", "2021-03-31")),
     ("entre 2015 y 2018", ("2015-01-01", "2018-12-31")), ("desde 2000", ("2000-01-01", "2026-12-17")),
     ("los ultimos 10 anos", ("2016-12-17", "2026-12-17")), ("el ultimo mes", ("2026-11-16", "2026-12-17")),
     ("hoy", ("2026-12-17", "2026-12-17")), ("este ano", ("2026-01-01", "2026-12-17")),
     ("el ano pasado", ("2025-01-01", "2025-12-31")), ("from 2015 to 2018", ("2015-01-01", "2018-12-31")),
     ("since 2010", ("2010-01-01", "2026-12-17")), ("2019-09-01 a 2019-09-30", ("2019-09-01", "2019-09-30")),
     ("ultimos 30 dias", ("2026-11-17", "2026-12-17")), ("de 2020 a 2015", ("2015-01-01", "2020-12-31"))]
for text, want in P:
    got = S.period_in(text, T)
    check("periodo " + text, got[:2] if got else None, want)
check("sin periodo", S.period_in("sismos de oaxaca de magnitud 5", T), None)
M = [("mayores de 5", (5.0, None)), ("magnitud mayor o igual a 4.5", (4.5, None)), ("m5+", (5.0, None)),
     ("de magnitud 4 a 6", (4.0, 6.0)), ("de mas de 7", (7.0, None)), ("menores de 3", (None, 3.0)),
     ("magnitude greater than 6", (6.0, None)), ("magnitud 5 o mas", (5.0, None)), ("magnitud 7", (7.0, 7.9)),
     ("sismos fuertes", (6.0, None)), ("mas de 50 km de profundidad", (None, None)),
     ("sismos de 2010 a 2020", (None, None))]
for text, want in M:
    check("magnitud " + text, S.magnitudes_in(text), want)
D = [("a menos de 40 km de profundidad", (None, 40.0)), ("profundidad mayor a 70 km", (70.0, None)),
     ("someros", (None, 70.0)), ("intermedios", (70.0, 300.0)), ("profundidad de 30 a 60 km", (30.0, 60.0)),
     ("mas de 100 km de profundidad", (100.0, None))]
for text, want in D:
    check("profundidad " + text, S.depths_in(text), want)

# --- Gutenberg-Richter: catálogo sintético con b = 1 desde M3
rng = random.Random(3)
mags = [round(3.0 + rng.expovariate(2.302585), 1) for _ in range(3000)]
mags += [round(2.0 + rng.random(), 1) for _ in range(300)]     # incompletos abajo de M3
gr = S.b_value(mags)
check("Mc cerca de 3", 2.9 <= gr[0] <= 3.3, True)
check("b cerca de 1", 0.85 <= gr[1] <= 1.15, True)
check("pocos datos", S.b_value([4.0] * 10), None)
summ = S.summarize(recs + r4)
check("resumen n", summ["n"], 5)
check("resumen mayor", summ["top"][0]["magnitud"], 8.2)
txt = S.describe(summ, "México")
check("texto resumen", "8.2" in txt and "Por estado" in txt, True)
check("recomendaciones", len(S.recommendations(summ)) >= 2, True)
check("nombre", S.out_name("catalogo", "2010-01-01", "2020-12-31", 4, "Oaxaca"),
      "sismos_catalogo_20100101_20201231_m4_oaxaca")
check("nombre de capa", S.layer_name("catalogo", "2010-01-01", "2020-12-31", 4, "Oaxaca"),
      "Sismos 2010–2020 M≥4 (Oaxaca)")

# --- perfil
line = [dict(recs[0], longitud=-99.0 + i * 0.01, latitud=16.0 + i * 0.03, profundidad=10 + i) for i in range(100)]
pts, L = S.profile_points(line, (-99.0, 16.0), (-98.0, 19.0), 50)
check("perfil puntos", len(pts) >= 95, True)
check("perfil se hunde", pts[-1][1] > pts[0][1], True)
ab = S.auto_profile_line([dict(recs[0], longitud=-100 + i * 0.05, latitud=17 + (i % 5) * 0.02) for i in range(60)])
check("línea automática sur→norte", ab[0][1] < ab[1][1], True)

# --- generales
check("ruta ssn", toolset.route("download_data", {"source": "ssn", "codes": ["Oaxaca"], "themes": ["fuertes"],
                                                  "options": {"min_mag": 6}}),
      [("download_ssn_quakes", {"states": ["Oaxaca"], "kind": ["fuertes"], "min_mag": 6})])
check("sinónimo sismos", toolset.normalize_selector("download_data", "Sismos"), "ssn")
check("lista ssn", toolset.route("list_downloads", {"source": "ssn"}), [("list_ssn_downloads", {})])
check("inversa", toolset.to_general("download_ssn_quakes", {"states": ["Colima"], "start": "2020-01-01"}),
      ("download_data", {"source": "ssn", "codes": ["Colima"], "options": {"start": "2020-01-01"}}))
ctx_q = "Sismos del SSN descargados (capas de puntos; usa make_quake_map/quake_summary): Sismos 2020 (Oaxaca)"

# --- reglas
y1 = (dt.date.today() - dt.timedelta(days=1)).isoformat()


def plan(text, ctx=""):
    kind, data = parse_intent(text, ctx)
    if kind != "plan":
        return kind, None
    return [(s["tool"], s["args"]) for s in data["steps"]]


RULES = [
    ("descarga los sismos de Oaxaca de 2010 a 2020 de magnitud 4 o más",
     [("download_ssn_quakes", {"start": "2010-01-01", "end": "2020-12-31", "min_mag": 4.0, "states": ["Oaxaca"]})]),
    ("sismos de Chiapas en septiembre de 2017 a menos de 40 km de profundidad",
     [("download_ssn_quakes", {"start": "2017-09-01", "end": "2017-09-30", "max_depth": 40.0, "states": ["Chiapas"]})]),
    ("muéstrame los sismos de hoy", [("download_ssn_quakes", {"kind": "recientes", "days": 1})]),
    ("los temblores de esta semana en Guerrero",
     [("download_ssn_quakes", {"kind": "recientes", "states": ["Guerrero"]})]),
    ("¿cuál fue el último sismo?", [("download_ssn_quakes", {"kind": "recientes", "days": 1})]),
    ("los sismos fuertes de México desde 1900", [("download_ssn_quakes", {"kind": "fuertes", "start": "1900-01-01",
                                                                          "end": TODAY.isoformat()})]),
    ("terremotos históricos de Guerrero", [("download_ssn_quakes", {"kind": "fuertes", "states": ["Guerrero"]})]),
    ("sismos de magnitud mayor a 6 de Michoacán", [("download_ssn_quakes", {"kind": "fuertes", "min_mag": 6.0,
                                                                            "states": ["Michoacán"]})]),
    ("haz un mapa de densidad de los sismos de Jalisco de 2000 a 2020",
     [("download_ssn_quakes", {"start": "2000-01-01", "end": "2020-12-31", "states": ["Jalisco"]}),
      ("make_quake_map", {"kind": "densidad"})]),
    ("descarga los sismos de 2020 de magnitud 4 o más y haz un mapa por estado y una gráfica por año",
     [("download_ssn_quakes", {"start": "2020-01-01", "end": "2020-12-31", "min_mag": 4.0}),
      ("make_quake_map", {"kind": "estado"}), ("make_quake_map", {"kind": "tiempo"}),
      ("make_quake_map", {"kind": "grafica"})]),
    ("sismos de Guerrero y Oaxaca desde 2015 mayores de 5, con perfil de profundidad, y dime qué me recomiendas",
     [("download_ssn_quakes", {"start": "2015-01-01", "end": TODAY.isoformat(), "min_mag": 5.0,
                               "states": ["Guerrero", "Oaxaca"]}),
      ("make_quake_map", {"kind": "perfil"}), ("quake_summary", {})]),
    ("mapa de sismos de México", [("download_ssn_quakes", {"days": 365, "min_mag": 4.0})]),
    ("sismos del USGS de Colima en 2022", [("download_ssn_quakes", {"start": "2022-01-01", "end": "2022-12-31",
                                                                     "states": ["Colima"], "provider": "usgs"})]),
    ("¿qué sismos tengo descargados?", [("list_ssn_downloads", {})]),
    ("baja del catálogo oficial del SSN los sismos de Colima de 2020",
     [("download_ssn_quakes", {"start": "2020-01-01", "end": "2020-12-31", "states": ["Colima"],
                               "provider": "ssn"})]),
    ("download earthquakes in Jalisco since 2015 magnitude greater than 5",
     [("download_ssn_quakes", {"start": "2015-01-01", "end": TODAY.isoformat(), "min_mag": 5.0,
                               "states": ["Jalisco"]})]),
]
for text, want in RULES:
    check("regla " + text, plan(text), want)
RULES_CTX = [
    ("mapa de densidad de los sismos", [("make_quake_map", {"kind": "densidad"})]),
    ("haz el perfil de profundidad de los sismos", [("make_quake_map", {"kind": "perfil"})]),
    ("resume los sismos y dime qué me recomiendas", [("quake_summary", {})]),
    ("sismos por estado", [("make_quake_map", {"kind": "estado"})]),
    ("gráfica de Gutenberg-Richter de los sismos", [("make_quake_map", {"kind": "grafica"})]),
    ("sismos de Puebla de 2018", [("download_ssn_quakes", {"start": "2018-01-01", "end": "2018-12-31",
                                                           "states": ["Puebla"]})]),
]
for text, want in RULES_CTX:
    check("con sismos " + text, plan(text, ctx_q), want)
for text in ("selecciona los sismos mayores a 5", "etiqueta la capa de sismos con la magnitud",
             "¿qué hacer en un sismo?", "mapa de peligro sísmico",
             "carga las curvas de nivel de la F14B24"):
    got = plan(text, ctx_q)
    check("no ssn " + text, isinstance(got, list) and any(t in ("download_ssn_quakes", "make_quake_map")
                                                          for t, _a in got), False)
for text, tool in (("download the earthquakes of Oaxaca from 2015 to 2018", "download_ssn_quakes"),
                   ("baixe os terremotos de Chiapas de 2017", "download_ssn_quakes"),
                   ("télécharge les séismes de Guerrero depuis 2010", "download_ssn_quakes"),
                   ("earthquakes of this week", "download_ssn_quakes")):
    sp = translate(text) or text
    got = plan(sp)
    check("traducción " + text, isinstance(got, list) and got[0][0], tool)

for text, country in (("sismos de Chile en 2025", "Chile"), ("earthquakes in Peru", "Perú"),
                      ("sismos de Japón de 2011", "Japón"), ("séismes au Chili en 2022", "Chile"),
                      ("terremotos no Brasil", "Brasil"), ("sismos fuertes de Colombia", "Colombia")):
    got = plan(translate(text) or text)[0][1]
    check(text, (got.get("country"), got["provider"]), (country, "usgs"))
check("estado de México + país pregunta", parse_intent("sismos en Chiapas cerca de Guatemala", "")[0], "ask_info")
check("México conserva la ruta normal", plan("sismos de Baja California en 2020")[0][1].get("provider"), None)
foreign = S.parse_usgs("time,latitude,longitude,depth,mag,place,type\n"
                       "2025-01-01T01:10:20Z,-33,-71,10,5,Chile,earthquake\n", international=True)
check("hora UTC y sin entidad mexicana", (foreign[0]["fecha"], foreign[0]["cve_ent"]), ("2025-01-01", ""))
check("créditos", "SSN" in S.readme_text({"utc": True, "fuente": S.CREDIT_USGS}), False)
# la fuente en mapas y animaciones: la que quedó anotada al bajar (visto en Windows, con barras mezcladas)
import json as _json, tempfile as _tmp  # noqa: E402,E401
from owen.core.map_review import guess_sources  # noqa: E402
with _tmp.TemporaryDirectory() as _d:
    os.makedirs(os.path.join(_d, "SSN_Sismos"))
    _p = os.path.join(_d, "SSN_Sismos", "sismos_x")
    for _noted, _want in ((S.CREDIT_USGS, S.CREDIT_USGS), ("SSN, catálogo de sismos (SSNMX_catalogo_1.csv)", "SSN, catálogo de sismos")):
        with open(_p + ".json", "w", encoding="utf-8") as _fh:
            _json.dump({"fuente": _noted}, _fh)
        check("fuente anotada", guess_sources([{"source": _p + ".gpkg|layername=sismos", "name": "Sismos"}]), [_want])
check("fuente sin anotar", guess_sources([{"source": "D:/Descargas/SSN_Sismos\\sismos_y.gpkg", "name": "x"}]),
      ["Servicio Sismológico Nacional (SSN, UNAM)"])
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
