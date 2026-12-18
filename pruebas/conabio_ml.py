"""Capas de CONABIO (2.36.0) sin QGIS ni red: temas, versión más nueva de las ANP, URL del WFS, carpetas, contexto y
reglas es/en/pt/fr. Correr desde la raíz: python3 pruebas/conabio_ml.py"""
import datetime
import os
import sys
import tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import conabio as C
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


# --- temas
check("temas en orden", C.themes_in("las regiones terrestres prioritarias y las ANP de Colima"), ["rtp", "anp"])
check("estatales sin federales", C.themes_in("las áreas naturales protegidas estatales"), ["anp_estatal"])
check("federales y estatales", C.themes_in("ANP federales y ANP estatales"), ["anp", "anp_estatal"])
check("ramsar y aicas", C.themes_in("sitios Ramsar y AICAS"), ["ramsar", "aicas"])
check("ecorregiones", C.themes_in("ecorregiones de México"), ["ecorregiones"])
check("inglés", C.themes_in("protected areas and ecoregions"), ["anp", "ecorregiones"])
check("nada", C.themes_in("curvas de nivel"), [])
check("resolver claves y nombres", C.resolve_themes(["anp", "regiones hidrológicas prioritarias", "xyz"]),
      (["anp", "rhp"], ["xyz"]))
check("resolver vacío", C.resolve_themes(None), ([], []))

# --- ANP: la versión más nueva
check("candidatos", C.anp_candidates(datetime.date(2026, 11, 3))[:3], ["anpnov2026gw", "anpnoviembre2026gw",
                                                                        "anpoct2026gw"])
check("sin candidatos este mes", C.anp_candidates(datetime.date(2026, 9, 20)), [])
check("fecha", C.anp_date("anpsep2026gw"), "septiembre de 2026")
seen = []


def fetch(url):
    seen.append(url)
    return "<xsd:complexType name='x'/>" if "anpdic2026gw" in url else "<ServiceExceptionReport/>"


with tempfile.TemporaryDirectory() as tmp:
    cache = os.path.join(tmp, "CONABIO", "anp_version.json")
    check("encuentra la nueva", C.latest_anp(fetch, cache, datetime.date(2026, 12, 16)), "anpdic2026gw")
    n = len(seen)
    check("usa la caché", C.latest_anp(fetch, cache, datetime.date(2026, 12, 18)), "anpdic2026gw")
    check("no consulta otra vez", len(seen), n)

    def down(url):
        raise OSError("sin red")
    check("sin red = la conocida", C.latest_anp(down, None, datetime.date(2027, 2, 1)), C.ANP_KNOWN[0])

    # --- carpetas y contexto
    p = C.out_path(tmp, "anp", "Área de estudio/1")
    check("ruta", p.endswith(os.path.join("CONABIO", "anp", "anp_Área_de_estudio1.gpkg")), True)
    os.makedirs(os.path.dirname(p))
    open(p, "w").close()
    p2 = C.out_path(tmp, "rtp", "Colima")
    os.makedirs(os.path.dirname(p2))
    open(p2, "w").close()
    got = C.downloaded(tmp)
    check("descargadas", sorted((d["key"], d["where"]) for d in got), [("anp", "Área de estudio1"), ("rtp", "Colima")])
    check("contexto", "Regiones terrestres prioritarias de Colima" in C.context_line(got), True)
check("contexto vacío", C.context_line([]), "")

# --- WFS
u = C.feature_url("rtp1mgw", (-104.8, 18.6, -103.4, 19.6))
check("url", ("version=1.0.0" in u, "typeName=cnb%3Artp1mgw" in u, "bbox=-104.80000%2C18.60000" in u), (True, True, True))
check("geojson", C.parse_features(b'{"type": "FeatureCollection", "features": []}')["features"], [])
try:
    C.parse_features(b"<html><body>Error 500</body></html>")
    check("error html", False, True)
except C.ConabioError as exc:
    check("error html", "Error 500" in str(exc), True)
check("nombre de capa", C.layer_name("anp", "Colima", "anpsep2026gw"),
      "Áreas naturales protegidas federales (septiembre de 2026) — Colima")

# --- herramienta general
check("ruta general", toolset.route("download_data", {"source": "ANP", "themes": ["anp"], "codes": ["F14B24"]}),
      [("download_conabio", {"themes": ["anp"], "codes": ["F14B24"]})])
check("lista general", toolset.route("list_downloads", {"source": "conabio"}), [("list_conabio_downloads", {})])

# --- reglas
RULES = [
    ("descarga las áreas naturales protegidas de Colima", ("download_conabio", {"themes": ["anp"], "state": "Colima"})),
    ("ANP de la carta F14B24", ("download_conabio", {"themes": ["anp"], "codes": ["F14B24"]})),
    ("baja las regiones terrestres prioritarias de la F13-12",
     ("download_conabio", {"themes": ["rtp"], "codes": ["F13-12"]})),
    ("ecorregiones de México", ("download_conabio", {"themes": ["ecorregiones"], "state": "México"})),
    ("dame los sitios Ramsar y las AICAS de Nayarit",
     ("download_conabio", {"themes": ["ramsar", "aicas"], "state": "Nayarit"})),
    ("los parques nacionales de Jalisco", ("download_conabio", {"themes": ["anp"], "state": "Jalisco"})),
    ("las ANP estatales del Estado de México", ("download_conabio", {"themes": ["anp_estatal"], "state": "Estado de México"})),
    ("regiones hidrológicas prioritarias de todo el país", ("download_conabio", {"themes": ["rhp"], "state": "México"})),
    ("¿qué capas de CONABIO tengo descargadas?", ("list_conabio_downloads", {})),
    ("download the protected areas of Jalisco", ("download_conabio", {"themes": ["anp"], "state": "Jalisco"})),
    ("baixe as áreas naturais protegidas de Oaxaca", ("download_conabio", {"themes": ["anp"], "state": "Oaxaca"})),
    ("télécharge les aires protégées de la carte F14B24", ("download_conabio", {"themes": ["anp"], "codes": ["F14B24"]})),
]
for text, (tool, args) in RULES:
    kind, data = parse_intent(text, "")
    got = (data["steps"][0]["tool"], data["steps"][0]["args"]) if kind == "plan" else (kind, None)
    check("regla " + text, got, (tool, args))
check("sin lugar pregunta", parse_intent("descarga las áreas naturales protegidas", "")[0], "ask_info")
check("conabio sin tema pregunta", parse_intent("descarga capas de CONABIO de Colima", "")[0], "ask_info")
for text in ("selecciona las ANP que están dentro de Colima", "calcula el área de cada ANP",
             "cuántas ANP hay en la capa", "descarga las áreas protegidas de Brasil",
             "filtra las regiones prioritarias", "colorea las ecorregiones por tipo"):
    kind, data = parse_intent(text, "")
    check("no conabio " + text, kind == "plan" and data["steps"][0]["tool"] == "download_conabio", False)
ctx = "Capas del proyecto:\n- ANP Colima [id=anp_1] vector/MultiPolygon, 6 entidades"
kind, data = parse_intent("muestra las ANP Colima", ctx)
check("capa del proyecto", kind == "plan" and data["steps"][0]["tool"] == "download_conabio", False)
for text in ("download the protected areas of Jalisco", "baixe as áreas naturais protegidas de Oaxaca",
             "télécharge les aires protégées de la carte F14B24", "ramsar sites of Nayarit"):
    kind, data = parse_intent(translate(text) or "", "")
    check("traducción " + text, kind == "plan" and data["steps"][0]["tool"], "download_conabio")

# 2.42.4 (batería real): una capa «Municipios de Tamaulipas» sólo comparte el estado; no es la capa del tema
ctx = ("Capas del proyecto:\n- Municipios de Tamaulipas [id=m_1] vector/MultiPolygon, 43 entidades\n"
       "- Ecorregiones terrestres — F14B13 [id=e_1] vector/MultiPolygon, 3 entidades")
for text, theme in (("dame las regiones terrestres prioritarias de Tamaulipas", "rtp"),
                    ("ponme las areas naturales protegidas de Tamaulipas", "anp")):
    kind, data = parse_intent(text, ctx)
    check("con capa del estado: " + text, kind == "plan" and data["steps"][0]["args"].get("themes"), [theme])

print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
