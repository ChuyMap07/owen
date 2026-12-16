"""Prácticas para alumnos (A4) sin QGIS: temas, claves, pasos de datos, hoja (HTML) y reglas en es/en/pt/fr.
Correr desde la raíz: python3 pruebas/practica_ml.py"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import datetime
from owen.core import practice as P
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


for text, want in (("práctica de pendientes", "pendientes"), ("ejercicio de relieve sombreado", "relieve"),
                   ("cuenca hidrológica", "cuenca"), ("lectura de la carta", "lectura"), ("geología", "geologia"),
                   ("climograma", "clima"), ("slope exercise", "pendientes"), ("astronomía", None)):
    check("tema " + text, P.topic_of(text), want)
check("clave INEGI", P.codes_for("pendientes", "con la carta f14b24 y la F14-B25"), ["F14B24", "F14B25"])
check("clave SGM", P.codes_for("geologia", "con la carta G14-C67"), ["G14-C67"])
check("clave SMN", P.codes_for("clima", "con la estación 28001"), ["28001"])
check("datos pendientes", [s["tool"] for s in P.data_steps("pendientes", ["F14B24"])],
      ["download_inegi_charts", "load_inegi_layers"])
check("datos clima", P.data_steps("clima", ["28001"]), [{"tool": "download_smn_data", "args": {"stations": ["28001"]}}])
s = P.sheet("pendientes", ["F14B24"], author="Jesús Mora", course="Cartografía II", date=datetime.date(2026, 12, 16),
            sources=["INEGI, carta topográfica 1:50 000 F14B24"], layers=["Curvas de nivel F14B24"])
check("título", s["title"], "Práctica: Pendientes de la carta F14B24")
check("fecha", s["date"], "16 de diciembre de 2026")
check("clave en actividades", any("F14B24" in x for _t, steps in s["activities"] for x in steps), True)
check("sin {clave}", any("{clave}" in x for _t, steps in s["activities"] for x in steps), False)
check("rúbrica 100", sum(p for _c, p, _d in s["rubric"]), 100)
h = P.to_html(s)
for piece in ("<h1>Práctica: Pendientes de la carta F14B24</h1>", "Rúbrica", "Profesor(a): Jesús Mora",
              "Cartografía II", "Curvas de nivel F14B24", "<th>100</th>"):
    check("html " + piece, piece in h, True)
check("html escapa", "<b>" in P.to_html(P.sheet("clima", ["28001"], title="<b>x</b>")), False)
for t in P.TOPICS:
    sh = P.sheet(t, ["X"])
    check("tema completo " + t, bool(sh["activities"] and sh["questions"] and sh["objective"]), True)
check("slug", P.slug("Práctica: Pendientes de la carta F14B24"), "practica_pendientes_de_la_carta_f14b24")

CASES = [
    ("arma una práctica de pendientes con la carta F14B24", ["download_inegi_charts", "load_inegi_layers",
                                                            "write_practice_sheet"], {"topic": "pendientes"}),
    ("prepara un ejercicio de clima con la estación 28001", ["download_smn_data", "write_practice_sheet"],
     {"topic": "clima"}),
    ("práctica de geología con la carta G14-C67 para mis alumnos", ["download_sgm_charts", "write_practice_sheet"],
     {"topic": "geologia"}),
    ("haz una práctica de cuenca con la F14B24 titulada «Cuenca del río Pánuco»", None,
     {"topic": "cuenca", "title": "Cuenca del río Pánuco"}),
    ("practica de lectura de carta topografica con la F14B24 profesor Jesús Mora", None,
     {"topic": "lectura", "author": "Jesús Mora"}),
    ("make a slope exercise for my students with chart F14B24", None, {"topic": "pendientes"}),
    ("faça uma prática de relevo com a carta F14B24", None, {"topic": "relieve"}),
    ("prépare un TP de climat avec la station 28001", None, {"topic": "clima"}),
]
for text, tools, args in CASES:
    k, d = parse_intent(text, "Capas: municipios")
    got = d["steps"] if k == "plan" else []
    if tools:
        check(text, [x["tool"] for x in got], tools)
    last = got[-1] if got else {}
    check(text + " args", last.get("tool") == "write_practice_sheet" and all(last["args"].get(a) == v
                                                                            for a, v in args.items()), True)
k, d = parse_intent("arma una práctica de pendientes para mis alumnos", "")
check("sin clave pregunta", k, "ask_info")
for text in ("prepara una práctica para mis alumnos", "hazme un mapa de pendientes de la F14B24",
             "usa la receta de pendientes con la carta F14B24", "¿qué es una práctica de campo?"):
    k, d = parse_intent(text, "")
    tr = translate(text)
    if not k and tr:
        k, d = parse_intent(tr, "")
    check("no es práctica: " + text, k == "plan" and d["steps"][-1]["tool"] == "write_practice_sheet", False)
check("traducción", translate("make a slope exercise for my students with chart F14B24"),
      "arma una practica de pendientes con la carta F14B24")
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
