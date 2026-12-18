"""Frases de la prueba «como usuario real» del 18-dic-2026 (Owen 2.42.5 + v8 en el QGIS de Chuy): cada una fallaba
(se iba al modelo, que tardaba ~2 min y se equivocaba, o una regla hacía otra cosa). Contexto real de su proyecto
en ctx_usuario_real.py (CTX2 = carta F14B24 con MDE, pendiente y sombreado; CTX4 + sismos; CTX5 + ANP y contactos).
Correr desde la raíz:  python3 pruebas/usuario_real_ml.py"""
import os
import sys

_d = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [_d, os.path.dirname(_d)]
from bateria import CTX  # noqa: E402
from ctx_usuario_real import CTX2, CTX3, CTX4, CTX5, CTX6  # noqa: E402
from owen.providers.rules import parse_intent  # noqa: E402
from owen.core import concepts  # noqa: E402

# (contexto, frase, herramienta esperada en el primer paso o «None» = que no la tome ninguna regla, comprobación)
CASES = [
    (CTX, "carga los estados de mexico", "download_marco_geo", None),
    (CTX, "descarga el marco geoestadístico de Nuevo León", "download_marco_geo", None),
    (CTX2, "ponle etiquetas a las curvas de nivel con su altura", "!ask", None),
    (CTX2, "cuántas curvas de nivel hay?", "!ask", None),
    (CTX2, "genera curvas de nivel cada 10 m", "gdal:contour", lambda r: r[1]["params"]["INPUT"].startswith("MDE_")),
    (CTX2, "calcula la pendiente", "native:slope", lambda r: r[1]["params"]["INPUT"].startswith("MDE_")),
    (CTX3, "haz un sombreado y ponlo debajo de las curvas", "hillshade", lambda r: r[1]["steps"][1]["tool"] == "move_layer"),
    (CTX2, "pinta las curvas de nivel con una rampa de colores según la altura", "set_graduated_style",
     lambda r: r[1]["steps"][0]["args"]["field"] == "elevacion"),
    (CTX, "pinta los municipios por población con 5 clases", "set_graduated_style",
     lambda r: r[1]["steps"][0]["args"]["classes"] == 5),
    (CTX2, "selecciona las curvas de nivel mayores a 2000 metros", "select_features",
     lambda r: "elevacion" in r[1]["steps"][0]["args"]["expression"]),
    (CTX2, "guarda lo seleccionado en una capa nueva", "ask", None),
    (CTX2, "qué estaciones del SMN hay cerca de la carta F14B24?", "smn_stations_for_area",
     lambda r: r[1]["steps"][0]["args"].get("margin_km") == 10),
    (CTX, "busca estaciones climatológicas en Jalisco", "show_smn_stations", None),
    (CTX2, "haz un mapa con el MDE para imprimir, tamaño carta, título Relieve de la carta F14B24",
     "create_normed_layout", lambda r: r[1]["steps"][0]["args"] == {"title": "Relieve de la carta F14B24",
                                                                    "layer": "MDE CEM F14B24", "size": "carta"}),
    (CTX, "haz un mapa con norma del municipio, escala 1:50 000, título Mapa base de Colima", "create_normed_layout",
     lambda r: r[1]["steps"][0]["args"]["title"] == "Mapa base de Colima"),
    (CTX2, "revisa el mapa y corrige lo que esté mal", "fix_map", None),
    (CTX2, "hazme un mapa de pendientes en 5 clases", "slope",
     lambda r: r[1]["steps"][1]["tool"] == "reclassify_raster"),
    (CTX4, "resumen de los sismos", "quake_summary", None),
    (CTX, "dame la carta geológica de Pachuca", "download_sgm_charts",
     lambda r: r[1]["steps"][0]["args"]["codes"] == ["F14-D81"]),
    (CTX5, "ponle 50% de transparencia al sombreado", "set_layer_opacity",
     lambda r: r[1]["steps"][0]["args"]["opacity"] == 0.5),
    (CTX5, "cuál es la altitud máxima del MDE?", "raster_statistics", None),
    (CTX5, "cuál es el área total de las áreas naturales protegidas en km2?", "polygon_areas", None),
    (CTX5, "acércate a las áreas naturales protegidas", "zoom_to_layer", None),
    (CTX5, "acércate a Colima", "!zoom_to_layer", None),
    (CTX5, "oculta todas las capas menos las curvas de nivel", "set_layer_visibility", None),
    (CTX5, "crea una capa de puntos nueva llamada Muestreo con un campo nombre", "create_empty_layer",
     lambda r: r[1]["steps"][0]["args"].get("fields") == [{"name": "nombre", "type": "texto"}]),
]
CASES += [
    (CTX6, "haz un mapa de densidad de población de Colima por municipio", "download_census",
     lambda r: r[1]["steps"][0]["args"]["states"] == ["Colima"]),
]
CONCEPTS = ["qué es una proyección cónica conforme de Lambert?", "explícame qué es un datum",
            "cuál es la diferencia entre raster y vectorial", "qué es UTM?", "qué es la escala de un mapa?"]
NOT_CONCEPTS = ["¿cuál es la zona UTM de Colima?", "¿en qué datum está la capa?", "convierte el raster a vectorial"]


def first_tool(r):
    if r[0] is None:
        return None
    if r[0] == "geoproc":
        return r[1]["algorithm"]
    if r[0] == "ask_info":
        return "ask"
    if r[0] == "plan":
        return r[1]["steps"][0]["tool"]
    return r[0]


ok = bad = 0
for ctx, text, want, check in CASES:
    r = parse_intent(text, ctx)
    got = first_tool(r)
    if want.startswith("!"):
        good = got != want[1:]
    else:
        good = got == want and (check is None or check(r))
    ok += good
    bad += not good
    print("OK " if good else "MAL", text, "→", got, "" if good else str(r)[:300])
for q in CONCEPTS:
    good = bool(concepts.match(q))
    ok += good
    bad += not good
    print("OK " if good else "MAL", "concepto:", q)
for q in NOT_CONCEPTS:
    good = not concepts.match(q)
    ok += good
    bad += not good
    print("OK " if good else "MAL", "no concepto:", q)
print("%d / %d" % (ok, ok + bad))
