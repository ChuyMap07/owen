"""Informes técnicos rastreables (2.61.0): reglas, documento, bitácora y Word, sin QGIS."""
import json
import os
import re
import sys
import tempfile
import zipfile
from xml.dom import minidom

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from owen.core import docx, i18n, report, worklog
from owen.providers import translate_rules
from owen.providers.rules import parse_intent

i18n._STATE["lang"] = "es"
CTX = ("SRC del mapa: EPSG:6372\n"
       "- Municipios de Tamaulipas [id=mun28] vector/MultiPolygon, SRC EPSG:6372, visible, 43 entidades, campos: NOMGEO:String, POBTOT:Integer\n"
       "- zona de estudio [id=zona1] vector/Polygon, SRC EPSG:4326, visible, 1 entidades, campos: fid:Integer64\nLayouts: ninguno\n")
ok = n = 0


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, str(extra)[:300])


def steps(text, lang="es"):
    if lang != "es":
        text = translate_rules.to_spanish(text, lang, CTX) or ""
    out = parse_intent(text, CTX)
    return [(s["tool"], s["args"]) for s in out[1]["steps"]] if out and out[0] == "plan" else out


for text, want in [
        ("haz un informe de este proyecto", ("write_report", {})),
        ("hazme un informe técnico en Word titulado «Ríos de Tamaulipas» autor Jesús Mora",
         ("write_report", {"title": "Ríos de Tamaulipas", "author": "Jesús Mora", "format": "word"})),
        ("necesito un reporte en pdf de la capa Municipios de Tamaulipas", ("write_report", {"layers": ["Municipios de Tamaulipas"], "format": "pdf"})),
        ("genera el informe con conclusiones: hay tres críticos", ("write_report", {"conclusions": "hay tres críticos."})),
        ("revisa las cifras del informe", ("check_report", {})), ("¿siguen bien las cifras del informe?", ("check_report", {})),
        ("actualiza el informe", ("write_report", {"update": True})), ("¿cómo se obtuvo la capa zona de estudio?", ("work_log", {"layer": "zona de estudio"})),
        ("¿qué has hecho en este proyecto?", ("work_log", {})), ("borra la bitácora", ("clear_work_log", {}))]:
    got = steps(text)
    check(text, got == [want], got)
for text, lang, tool in [("write a technical report of this project in Word", "en", "write_report"), ("are the figures in the report still right?", "en", "check_report"),
                         ("how was the layer zona de estudio made?", "en", "work_log"), ("faça um relatório do projeto em word", "pt", "write_report"),
                         ("fais un rapport de ce projet en pdf", "fr", "write_report")]:
    got = steps(text, lang)
    check(text, isinstance(got, list) and got[0][0] == tool, got)
QUAKES = "Sismos — Oaxaca 2023-01-01 a 2023-12-31 M≥5"          # el nombre de la capa no es lo que se pide
CTX_Q = CTX.replace("Layouts:", "- %s [id=sis1] vector/Point, SRC EPSG:4326, visible, 9 entidades, campos: magnitud:Real\nLayouts:" % QUAKES)
got = parse_intent("haz un informe en Word de la capa " + QUAKES, CTX_Q)
check("informe de una capa de sismos", got and got[0] == "plan" and [(s["tool"], s["args"]) for s in got[1]["steps"]] ==
      [("write_report", {"layers": [QUAKES], "format": "word"})], got)
for text in ("haz un reporte por cada municipio", "haz un informe de los sismos de Guerrero", "revisa las cifras del censo de Colima", "borra la capa zona de estudio"):
    got = steps(text)
    check("no es un informe: " + text, not isinstance(got, list) or got[0][0] not in ("write_report", "check_report", "work_log", "clear_work_log"), got)

# números
check("números", [report.number(v, u) for v, u in ((1234567, ""), (0.12345, ""), (12.3456, "ha"), (12345.6, "km"), (3.0, "km"), (None, ""))] ==
      ["1,234,567", "0.1235", "12.35 ha", "12,346 km", "3 km", "—"], report.number(0.12345))
check("unidades", report.area(5e7) == (50.0, "km²") and report.area(5e4) == (5.0, "ha") and report.length(900) == (900, "m"))
check("nombre de carpeta", report.slug("../../Ríos & <b>") == "rios_b" and report.slug("???") == "informe", report.slug("../../Ríos & <b>"))

# documento: nada inventado y cada cifra con su fila
figs = report.Figures()
lay = {"id": "a", "name": "Ríos", "kind": "line", "crs": "EPSG:4326", "source": "", "license": None, "stamp": None, "temporary": True}
one = figs.add("Ríos", "a", "Cantidad", 1, "", "Conteo de registros", "2026-12-22T10:00:00", ["count_line"])
two = figs.add("Ríos", "a", "Clase «perenne»", 4.2, "km", "Suma por clase del campo «tipo»", "2026-12-22T10:00:00", ["class", "tipo", "perenne"])
data = {"title": "T", "author": None, "date": "2026-12-22", "layers": [lay], "figures": figs.items, "tables": {"a": [("perenne", two, 100.0)]}, "log": []}
blocks, pending = report.build(data)
check("pendientes: autor, objetivo, fuente, método, conclusiones, referencias", len(pending) == 6, pending)
check("cada cifra tiene fila", [r[0] for b in blocks if b[0] == "table" for r in b[2] if str(r[0]).startswith("#R")] == ["#R1", "#R2"])
full = dict(data, author="Ana", objective="o", conclusions="c", sources=["INEGI."], log=[{"when": "2026-12-22T10:00:00", "tool": "buffer_layer", "args": {}, "layers": ["Ríos"]}],
            layers=[dict(lay, source="INEGI")])
check("completo: sin pendientes", report.build(full)[1] == [], report.build(full)[1])
check("SRC distintos se avisan", any("sistemas de coordenadas distintos" in s for s in report.limits([lay, dict(lay, crs="EPSG:32614")])))
check("comparar", report.compare(figs.items, {("a", '["count_line"]'): 1, ("a", '["class", "tipo", "perenne"]'): 4.3})[0][0]["id"] == "R2" and
      len(report.compare(figs.items, {})) == 2)
folder = tempfile.mkdtemp()
path = docx.write_docx(os.path.join(folder, "x.docx"), blocks + [("p", "a\x00b\x0b <w:t> & «ñ» **negrita**")], "T & <x>", "Ana", "es", "Página")
with zipfile.ZipFile(path) as z:
    for name in z.namelist():
        if name.endswith((".xml", ".rels")):
            minidom.parseString(z.read(name))
    xml = z.read("word/document.xml").decode()
check("Word sin caracteres que lo dañen", "\x00" not in xml and "&lt;w:t&gt;" in xml and "<w:b/>" in xml)
check("mismo contenido en HTML", "&lt;w:t&gt;" in docx.to_html([("p", "<w:t>")]))

# bitácora
log = worklog.Worklog(lambda: folder)
log.add({"tool": "buffer_layer", "when": "2026-01-01T00:00:00", "args": {}, "layers": ["Zona"]}, None)
check("sin guardar", len(log.rows(None)) == 1 and log.path(None) is None)
rows = log.rows("p.qgz")
check("pasa al proyecto guardado", len(rows) == 1 and not log.pending)
log.add({"tool": "clip_layer", "when": "2026-01-02T00:00:00", "args": {"layer": "Zona"}, "layers": ["Recorte"]}, "p.qgz")
check("origen con sus pasos anteriores", [r["tool"] for r in worklog.lineage(log.rows("p.qgz"), "Recorte")] == ["buffer_layer", "clip_layer"])
item = worklog.entry("connect_postgis", {"password": "abc", "layer": "x", "uri": "host=a password=xyz"}, {"message": "ok"})
check("no guarda contraseñas ni código", "abc" not in json.dumps(item) and "xyz" not in json.dumps(item), item)
with open(next(os.path.join(dp, f) for dp, _d, fs in os.walk(folder) for f in fs if f.endswith(".jsonl")), "a") as fh:
    fh.write("{roto\n")
check("una línea dañada no la rompe", len(log.rows("p.qgz")) == 2)
log.clear("p.qgz")
check("borrar", log.rows("p.qgz") == [])
# idiomas: las tres traducciones tienen las mismas claves y los mismos marcadores
base = {c: json.load(open(os.path.join(os.path.dirname(report.__file__), "..", "resources", "i18n", "%s.v15_informes.json" % c), encoding="utf-8"))
        for c in ("en", "pt", "fr")}
marks = re.compile(r"%(?:\.\d+)?[sdf]|\{\w+\}")
check("traducciones", base["en"].keys() == base["pt"].keys() == base["fr"].keys() and
      all(marks.findall(k) == marks.findall(v) for d in base.values() for k, v in d.items()),
      [k for d in base.values() for k, v in d.items() if marks.findall(k) != marks.findall(v)])
print("%d / %d" % (ok, n))
sys.exit(ok != n)
