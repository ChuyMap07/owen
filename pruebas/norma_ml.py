"""Plantilla de mapa con norma (A2) sin QGIS: escalas redondas, zona UTM, bloques de la hoja, créditos y reglas en
es/en/pt/fr. Correr desde la raíz: python3 pruebas/norma_ml.py"""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import datetime
from owen.core import norma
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


# escalas, UTM, intervalos
for d, w in ((47310, 50000), (50000, 50000), (210000, 250000), (260000, 300000), (12100, 12500), (999, 1000),
             (1600000, 2000000)):
    check("nice_scale %s" % d, norma.nice_scale(d), w)
check("nice_scale None", norma.nice_scale(None), None)
check("utm Colima", norma.utm_zone(-103.7, 19.2), (13, "N", 32613))
check("utm CDMX", norma.utm_zone(-99.1, 19.4), (14, "N", 32614))
check("utm Lima", norma.utm_zone(-77.0, -12.0), (18, "S", 32718))
check("miles", norma.group_thousands(50000), "50 000")
check("miles en", norma.group_thousands(50000, "en"), "50,000")
check("geo 1'", norma.geo_interval(0.05, 3), 1 / 60.0)
check("geo 10'", norma.geo_interval(0.4, 3), 10 / 60.0)
check("geo 1°", norma.geo_interval(2.5, 3), 1.0)
check("segmento 8 km", norma.bar_segment(17000, 2), 5000.0)
check("segmento 2.5 km", norma.bar_segment(6000, 2), 2500.0)
check("orientación", norma.auto_orientation(100, 60), "horizontal")
check("orientación v", norma.auto_orientation(60, 100), "vertical")
# los bloques caben en la hoja y no se enciman
for pw, ph in ((279.4, 215.9), (215.9, 279.4), (420, 297), (297, 420)):
    b = norma.blocks(pw, ph)
    inside = all(r[0] >= 0 and r[1] >= 0 and r[0] + r[2] <= pw + 0.01 and r[1] + r[3] <= ph + 0.01 and r[2] > 5
                 and r[3] > 3 for k, r in b.items() if k != "side")
    check("bloques dentro %sx%s" % (pw, ph), inside, True)
    mx, my, mw, mh = b["map"]
    px, py, pw_, ph_ = b["panel"]
    sep = (mx + mw <= px) if b["side"] == "right" else (my + mh <= py)
    check("mapa y bloque marginal separados %sx%s" % (pw, ph), sep, True)
    names = ["title", "inset", "legend", "scale", "credits"]
    rects = [b[k] for k in names]
    over = [(names[i], names[j]) for i in range(len(rects)) for j in range(i + 1, len(rects))
            if rects[i][0] < rects[j][0] + rects[j][2] - 0.01 and rects[j][0] < rects[i][0] + rects[i][2] - 0.01
            and rects[i][1] < rects[j][1] + rects[j][3] - 0.01 and rects[j][1] < rects[i][1] + rects[i][3] - 0.01]
    check("sin encimarse %sx%s" % (pw, ph), over, [])
# ubicación: el país si no es desproporcionado; si no, ampliado
check("ubicación país", norma.inset_extent((0, 0, 10, 10), (-100, -100, 100, 100))[0] < -100, True)
check("ubicación ampliada", norma.inset_extent((0, 0, 10, 10), None), (-25.0, -25.0, 35.0, 35.0))
check("ubicación sin país enorme", norma.inset_extent((0, 0, 1, 1), (-5000, -5000, 5000, 5000), max_ratio=400),
      (-2.5, -2.5, 3.5, 3.5))
# créditos
lines = norma.credits_lines("UTM zona 14N (EPSG:32614)", "WGS 84", ["INEGI, carta topográfica 1:50 000 F14B24"],
                            "Jesús Mora", datetime.date(2026, 12, 16), "es", 1000)
check("créditos", lines, ["Proyección: UTM zona 14N (EPSG:32614)", "Datum: WGS 84",
                          "Cuadrícula UTM cada 1 000 m; coordenadas geográficas en el borde.",
                          "Fuente: INEGI, carta topográfica 1:50 000 F14B24.", "Elaboró: Jesús Mora",
                          "Fecha: diciembre de 2026"])
check("créditos sin fuente en", norma.credits_lines(None, None, [], None, datetime.date(2026, 1, 5), "en"),
      ["Source: own elaboration.", "Date: January 2026"])

# reglas: (frase, args esperados o None si NO debe ser la plantilla)
CTX = "Capas: municipios, Curvas de nivel F14B24"
CASES = [
    ("haz un mapa con norma", {}),
    ("crea un layout tipo INEGI de la capa municipios titulado «Municipios de Colima»",
     {"title": "Municipios de Colima", "layer": "municipios"}),
    ("quiero un mapa con mapa de ubicación y cuadrícula UTM escala 1:50 000", {"scale": 50000}),
    ("arma la plantilla con norma cartográfica tamaño doble carta vertical elaborado por Jesús Mora",
     {"author": "Jesús Mora", "size": "doble carta", "orientation": "vertical"}),
    ("hazme el layout normado en A3 horizontal", {"size": "a3", "orientation": "horizontal"}),
    ("mapa con norma sin mapa de ubicación", {"inset": False}),
    ("crea un layout profesional con mapa de ubicación", {}),
    ("make an INEGI-style map layout titled \"Rivers of Jalisco\"", {"title": "Rivers of Jalisco"}),
    ("create a standard map layout of the layer municipios at scale 1:250000",
     {"layer": "municipios", "scale": 250000}),
    ("create a map with a locator map", {}),
    ("faça um layout normatizado com mapa de localização", {}),
    ("fais une mise en page normalisée avec carte de situation", {}),
    # no son la plantilla
    ("revisa mi mapa", None), ("corrige mi mapa", None), ("haz un layout", None), ("exporta el layout a pdf", None),
    ("descarga la carta F14B24", None), ("haz un mapa profesional", None), ("pinta los municipios de verde", None),
    ("¿qué es un mapa de ubicación?", None), ("descarga los municipios de Jalisco", None),
    ("haz un mapa de calor de escuelas", None), ("crea un layout carta horizontal con título, leyenda, escala y norte",
                                                 None),
]
for text, want in CASES:
    kind, data = parse_intent(text, CTX)
    if kind != "plan" or not data.get("steps") or data["steps"][0]["tool"] != "create_normed_layout":
        tr = translate(text)
        if tr:
            kind, data = parse_intent(tr, CTX)
    got = data["steps"][0]["args"] if kind == "plan" and data.get("steps") and \
        data["steps"][0]["tool"] == "create_normed_layout" else None
    check(text, got, want)
print("%d / %d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
