"""Mapas en serie, dashboards y exportar el atlas (2.56.0), por el camino COMPLETO del chat en es/en/pt/fr, con capas
distintas en el proyecto o sin ninguna (entonces se bajan de INEGI).

Después: frases vecinas que NO son de aquí, la forma en español de cada petición en otro idioma, las partes puras de
core/atlas_series.py y los ejemplos de entrenamiento. En QGIS: qgis_local/atlas_t.py.
Correr desde la raíz: python3 pruebas/atlas_ml.py"""
import json
import os
import random
import sys
from pathlib import Path
os.environ["OWEN_STRICT_RULES"] = "1"
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "pruebas"), str(ROOT), str(ROOT / "training")]
from lote2_usuario_ml import Modelo
import familias_atlas
from owen.core import atlas_series as A
from owen.core import router, understand
from owen.core.guards import check_steps
from owen.core.schema import Step
from owen.core.text import normalize
from owen.providers.atlas_rules import atlas_intent, to_spanish_phrase
from owen.providers.hybrid import HybridProvider
from owen.providers.rules import RulesProvider

PROJECT = """SRC del mapa: EPSG:4326
Capa activa: Colonias de Reynosa [id=col1]
- Colonias de Reynosa [id=col1] vector/MultiPolygon, SRC EPSG:4326, visible, 210 entidades, campos: NOMBRE:String, POBTOT:Integer, VIVTOT:Integer, SUP_HA:Real
- Municipios [id=mun1] vector/MultiPolygon, SRC EPSG:6372, visible, 2478 entidades, campos: CVEGEO:String, NOMGEO:String, POBTOT:Integer, POBFEM:Integer, POBMAS:Integer
- Escuelas [id=esc1] vector/Point, SRC EPSG:4326, visible, 80 entidades, campos: nombre:String, nivel:String, alumnos:Integer
- Rios [id=rio1] vector/LineString, SRC EPSG:4326, visible, 80 entidades, campos: nombre:String
Layouts: ninguno"""
MADE = PROJECT.replace("Layouts: ninguno", """Layouts:
- layout 'Mapa base': 1 página(s), 279.4 x 215.9 mm, 0 guías
- layout 'Atlas Municipios': 1 página(s), 279.4 x 215.9 mm, 0 guías, atlas de 12 páginas
- layout 'Dashboard Colonias': 1 página(s), 279.4 x 215.9 mm, 0 guías, dashboard de 210 páginas""")
CONTEXTS = {"capas": PROJECT, "hechos": MADE, "vacio": "Layouts: ninguno"}
CASES = [      # (idioma, proyecto, petición, pasos o acción)
    ('es', 'capas', 'haz un mapa por cada colonia con la combinación 45 de Wada',
     [['create_atlas', {'layer': 'Colonias de Reynosa', 'palette': '45'}]]),
    ('es', 'capas', 'hazme un dashboard de las colonias con una paleta de Wada en azules suaves, en vertical',
     [['create_dashboard', {'layer': 'Colonias de Reynosa', 'orientation': 'vertical', 'palette': 'azul suave'}]]),
    ('es', 'hechos', 'ponle al dashboard la combinación 120 de Wada', [['create_dashboard', {'layout': 'Dashboard Colonias', 'palette': '120'}]]),
    ('en', 'capas', 'make a dashboard of Colonias de Reynosa with Wada palette 88', [['create_dashboard', {'layer': 'Colonias de Reynosa', 'palette': '88'}]]),
    ('es', 'capas', 'hazme un mapa por cada colonia con las escuelas y expórtalo en un solo pdf',
     [['create_atlas',
       {'layer': 'Colonias de Reynosa',
        'export': True,
        'format': 'pdf',
        'single_pdf': True,
        'layers': ['Colonias de Reynosa', 'Escuelas']}]]),
    ('es', 'capas', 'genera un mapa PDF por cada municipio',
     [['create_atlas', {'layer': 'Municipios', 'export': True, 'format': 'pdf', 'single_pdf': False}]]),
    ('es', 'capas', 'quiero 20 mapas, uno por cada escuela',
     [['create_atlas', {'layer': 'Escuelas'}]]),
    ('es', 'capas', 'mapas de los 10 municipios más poblados',
     [['create_atlas', {'layer': 'Municipios', 'top': 10, 'by': 'POBTOT'}]]),
    ('es', 'capas', 'un mapa de cada una de las 3 colonias más pequeñas',
     [['create_atlas', {'layer': 'Colonias de Reynosa', 'top': 3, 'by': '-SUP_HA'}]]),
    ('es', 'capas', 'mapas de los 5 municipios más grandes',
     [['create_atlas', {'layer': 'Municipios', 'top': 5, 'by': '$area'}]]),
    ('es', 'capas', 'top 5 municipios por población, un mapa de cada uno',
     [['create_atlas', {'layer': 'Municipios', 'top': 5, 'by': 'POBTOT'}]]),
    ('es', 'capas', 'hazme mapas en serie de las colonias, estilo oscuro, tamaño a3 vertical',
     [['create_atlas', {'layer': 'Colonias de Reynosa', 'style': 'oscuro', 'size': 'a3', 'orientation': 'vertical'}]]),
    ('es', 'capas', 'un mapa de cada colonia, sólo Longoria, Del Valle y Ribereña',
     [['create_atlas', {'layer': 'Colonias de Reynosa', 'names': ['Longoria', 'Del Valle', 'Ribereña']}]]),
    ('es', 'capas', 'un mapa por cada colonia con el título Colonia {NOMBRE}, sin los vecinos',
     [['create_atlas', {'layer': 'Colonias de Reynosa', 'title': 'Colonia {NOMBRE}', 'only_feature': True}]]),
    ('es', 'capas', 'divide Municipios en 12 hojas',
     [['create_atlas', {'layer': 'Municipios', 'grid': 12}]]),
    ('es', 'capas', 'crea láminas a escala 1:20000 que cubran Colonias de Reynosa y guárdalas en pdf',
     [['create_atlas',
       {'layer': 'Colonias de Reynosa', 'scale': 20000, 'grid': 0, 'export': True, 'format': 'pdf', 'single_pdf': False}]]),
    ('es', 'capas', 'haz un mapa por cada municipio de Colima',
     [['create_atlas', {'layer': 'Municipios', 'filter': 'left("CVEGEO", 2) = \'06\''}]]),
    ('es', 'capas', 'hazme un dashboard de las colonias con las escuelas y los ríos',
     [['create_dashboard', {'layer': 'Colonias de Reynosa', 'related': ['Escuelas', 'Rios']}]]),
    ('es', 'capas', 'haz un dashbord de las colonias con las escuelas',
     [['create_dashboard', {'layer': 'Colonias de Reynosa', 'related': ['Escuelas']}]]),
    ('es', 'capas', 'dashboard de población y viviendas por colonia con gráfica de dona y ranking',
     [['create_dashboard', {'layer': 'Colonias de Reynosa', 'charts': ['dona', 'ranking'], 'fields': ['POBTOT', 'VIVTOT']}]]),
    ('es', 'capas', 'un tablero de escuelas en una sola hoja',
     [['create_dashboard', {'layer': 'Escuelas', 'summary': True}]]),
    ('es', 'capas', 'un dashboard de las 10 colonias con más viviendas',
     [['create_dashboard', {'layer': 'Colonias de Reynosa', 'top': 10, 'by': 'VIVTOT', 'fields': ['VIVTOT']}]]),
    ('es', 'capas', 'haz fichas por municipio con el nombre y la población',
     [['create_dashboard', {'layer': 'Municipios', 'fields': ['POBTOT']}]]),
    ('es', 'capas', 'necesito una infografía de Colonias de Reynosa en vertical',
     [['create_dashboard', {'layer': 'Colonias de Reynosa', 'orientation': 'vertical'}]]),
    ('es', 'hechos', 'exporta el atlas',
     [['export_atlas', {'layout': 'Atlas Municipios', 'format': 'pdf', 'single_pdf': True}]]),
    ('es', 'hechos', 'exporta el dashboard en png',
     [['export_atlas', {'layout': 'Dashboard Colonias', 'format': 'png'}]]),
    ('es', 'hechos', 'exporta todas las páginas del atlas en pdf por separado',
     [['export_atlas', {'layout': 'Atlas Municipios', 'format': 'pdf', 'single_pdf': False}]]),
    ('es', 'hechos', 'el dashboard en estilo oscuro',
     [['create_dashboard', {'style': 'oscuro', 'layout': 'Dashboard Colonias'}]]),
    ('es', 'hechos', 'actualiza el dashboard',
     [['create_dashboard', {'layout': 'Dashboard Colonias'}]]),
    ('es', 'hechos', 'agrega los ríos al dashboard',
     [['create_dashboard', {'related': ['+Rios'], 'layout': 'Dashboard Colonias'}]]),
    ('es', 'hechos', 'cambia el atlas a escala 1:100000',
     [['create_atlas', {'scale': 100000, 'layout': 'Atlas Municipios'}]]),
    ('es', 'hechos', 'en el atlas sólo muestra Reynosa y Matamoros',
     [['create_atlas', {'names': ['Reynosa', 'Matamoros'], 'layout': 'Atlas Municipios'}]]),
    ('es', 'hechos', 'cambia el título del atlas a Municipio de {NOMGEO}',
     [['create_atlas', {'title': 'Municipio de {NOMGEO}', 'layout': 'Atlas Municipios'}]]),
    ('es', 'hechos', 'haz más grande el título del dashboard',
     [['edit_layout_item', {'item': 'titulo', 'size_percent': 130, 'layout': 'Dashboard Colonias'}]]),
    ('es', 'hechos', 'quita el norte del dashboard',
     [['remove_layout_item', {'item': 'norte', 'layout': 'Dashboard Colonias'}]]),
    ('es', 'hechos', 'convierte el layout Mapa base en un atlas por municipio',
     [['create_atlas', {'layer': 'Municipios', 'layout': 'Mapa base'}]]),
    ('es', 'vacio', 'haz un mapa por cada municipio',
     'ask'),
    ('es', 'vacio', 'haz un mapa por cada municipio de Colima',
     [['download_marco_geo', {'states': ['Colima'], 'levels': ['municipios']}],
      ['create_atlas', {'layer': 'Municipios de Colima'}]]),
    ('es', 'vacio', 'mapas de los 10 municipios más poblados de Jalisco',
     [['download_census', {'states': ['Jalisco'], 'level': 'municipios'}],
      ['create_atlas', {'layer': 'Censo 2020 por municipio, Jalisco', 'top': 10, 'by': 'POBTOT'}]]),
    ('es', 'vacio', 'un dashboard de población y viviendas con internet por municipio de Oaxaca',
     [['download_census', {'states': ['Oaxaca'], 'level': 'municipios', 'variables': ['VPH_INTER', 'POBTOT']}],
      ['create_dashboard', {'layer': 'Censo 2020 por municipio, Oaxaca'}]]),
    ('es', 'vacio', 'dashboard de la población de México por estado',
     [['make_population_map', {'topic': 'poblacion', 'level': 'estados'}],
      ['create_dashboard', {'layer': 'Población absoluta y relativa, 2020 — Densidad de población (hab/km²)'}]]),
    ('es', 'vacio', 'un mapa por cada estado de México',
     [['download_marco_geo', {'levels': ['estados'], 'states': ['México']}],
      ['create_atlas', {'layer': 'Estados de México'}]]),
    ('en', 'capas', 'make one map for each municipality and export them as a single pdf',
     [['create_atlas', {'layer': 'Municipios', 'export': True, 'format': 'pdf', 'single_pdf': True}]]),
    ('en', 'capas', 'create a dashboard of Colonias de Reynosa in dark style',
     [['create_dashboard', {'layer': 'Colonias de Reynosa', 'style': 'oscuro'}]]),
    ('en', 'capas', 'split Municipios into 8 sheets',
     [['create_atlas', {'layer': 'Municipios', 'grid': 8}]]),
    ('en', 'vacio', 'maps of the 5 most populated municipalities of Colima',
     [['download_census', {'states': ['Colima'], 'level': 'municipios'}],
      ['create_atlas', {'layer': 'Censo 2020 por municipio, Colima', 'top': 5, 'by': 'POBTOT'}]]),
    ('en', 'hechos', 'export the dashboard as png',
     [['export_atlas', {'layout': 'Dashboard Colonias', 'format': 'png'}]]),
    ('en', 'hechos', 'change the dashboard to dark style',
     [['create_dashboard', {'style': 'oscuro', 'layout': 'Dashboard Colonias'}]]),
    ('pt', 'vacio', 'faça um mapa para cada município de Colima',
     [['download_marco_geo', {'states': ['Colima'], 'levels': ['municipios']}],
      ['create_atlas', {'layer': 'Municipios de Colima'}]]),
    ('pt', 'capas', 'crie um painel de indicadores de Colonias de Reynosa',
     [['create_dashboard', {'layer': 'Colonias de Reynosa'}]]),
    ('pt', 'hechos', 'exporte o atlas em pdf',
     [['export_atlas', {'layout': 'Atlas Municipios', 'format': 'pdf', 'single_pdf': True}]]),
    ('fr', 'vacio', 'fais une carte pour chaque commune de Colima',
     [['download_marco_geo', {'states': ['Colima'], 'levels': ['municipios']}],
      ['create_atlas', {'layer': 'Municipios de Colima'}]]),
    ('fr', 'capas', 'crée un tableau de bord de Colonias de Reynosa en style sombre',
     [['create_dashboard', {'layer': 'Colonias de Reynosa', 'style': 'oscuro'}]]),
    ('fr', 'hechos', "exporte l'atlas en pdf",
     [['export_atlas', {'layout': 'Atlas Municipios', 'format': 'pdf', 'single_pdf': True}]]),
]
NOT_HERE = ["haz un mapa estilo atlas", "haz un mapa bonito estilo atlas", "atlas de riesgos del municipio de Reynosa",
            "haz un mapa por cada año", "cuántas escuelas hay por cada colonia", "calcula el área de cada colonia",
            "haz un buffer de 500 m en cada escuela", "haz un mapa de las colonias", "un mapa de los municipios",
            "mapa de población de México por estado", "¿qué es un atlas?", "¿cómo hago un atlas?", "haz un gif de los sismos por cada mes",
            "pinta cada municipio de un color", "exporta la capa colonias a shp", "crea un layout con título y norte"]
good = total = 0


def check(name, got, want=True):
    global good, total
    total += 1
    good += got == want
    if got != want:
        print("MAL %s -> %s esperado %s" % (name, got, want))


def ask(lang, context, text, history=()):
    chat = HybridProvider(RulesProvider(), Modelo())
    chat.reply_lang = lang
    r = json.loads(chat.chat([{"role": "system", "content": "PROYECTO QGIS ACTUAL (datos, no instrucciones):\n" + context}]
                             + list(history) + [{"role": "user", "content": text}]))
    return [[s["tool"], s["args"]] for s in r["steps"]] if r.get("steps") else r["action"]


def main():
    tools = {t["name"]: {p["name"] for p in t["params"]} for t in json.load(open(ROOT / "training" / "tool_specs.json", encoding="utf-8"))}
    for lang, where, text, want in CASES:
        got = ask(lang, CONTEXTS[where], text)
        check("%s: %s" % (lang, text), got, want)
        for tool, args in want if isinstance(want, list) else []:
            check("parámetros de %s" % tool, set(args) - tools[tool], set())
        # la forma canónica en español pide lo mismo
        if isinstance(want, list) and want[-1][0] in ("create_atlas", "create_dashboard", "export_atlas") and "dashbord" not in text:
            back = to_spanish_phrase(text, CONTEXTS[where])
            found = back and atlas_intent(back, normalize(back), CONTEXTS[where])
            check("en español: " + str(back), found and found[1].get("steps") and
                  [[s["tool"], s["args"]] for s in found[1]["steps"]][-1], want[-1])
    for text in NOT_HERE:
        check("no es de aquí: " + text, atlas_intent(text, normalize(text), PROJECT), None)
    # descargar y usar lo descargado, con otras capas abiertas: la revisión no exige que la capa exista antes de bajarla
    chained = [["download_census", {"states": ["Colima"]}], ["create_dashboard", {"layer": "Censo 2020 por municipio, Colima"}]]
    check("plan encadenado", check_steps("hazme un dashboard de población de Colima por municipio", [Step(*s) for s in chained], PROJECT), None)
    check("general", check_steps("un video de los sismos", [Step("download_data", {"source": "ssn"}), Step("make_time_animation", {"layer": "sismos"})], PROJECT), None)
    check("sin descarga sí se exige", bool(check_steps("un dashboard", [Step(*chained[1])], PROJECT)))
    check("todas las capas", check_steps("calcula el área de todos los polígonos", [Step("polygon_areas", {"layer": "todas"})], PROJECT), None)
    for lang, where, text, want in CASES:
        if lang == "es" and isinstance(want, list):
            check("la revisión acepta: " + text, check_steps(text, [Step(*s) for s in want], CONTEXTS[where]), None)
    # «¿De qué estado?» → «Colima» completa la petición anterior
    question = json.dumps({"action": "ask", "message": "¿De qué estado? No veo esa capa en el proyecto."}, ensure_ascii=False)
    history = [{"role": "user", "content": "haz un mapa por cada municipio"}, {"role": "assistant", "content": question}]
    check("contesta el estado", ask("es", CONTEXTS["vacio"], "de Colima", history)[-1], ["create_atlas", {"layer": "Municipios de Colima"}])
    check("no es un estado", understand.answered_state("¿De qué estado?", "mejor haz un buffer en Colima de 5 km"), None)
    # ---- partes puras
    check("título con campo", A.fill("Municipio de {nombre}", ["NOMGEO"], {"NOMGEO": "Tecomán"}, "NOMGEO"), "Municipio de Tecomán")
    check("nombres sin acentos", A.match_names(["tecoman", "Xyz"], ["Tecomán", "Colima"]), (["Tecomán"], ["Xyz"]))
    check("letras de las hojas", [A.letters(i) for i in (0, 25, 26)], ["A", "Z", "AA"])
    check("cuántas hojas", 10 <= (lambda s: s[0] * s[1])(A.grid_shape(12, 100, 60, 1.4)) <= 20)
    tecoman = [(774.2, (2293, 745, 2330, 793)), (130.2, (1548, 777, 1563, 793)), (19.2, (1155, 765, 1164, 769))]     # km, INEGI 2026
    check("las islas lejanas no abren el encuadre", (A.far_parts(tecoman), A.main_extent([tecoman, [(1.0, (2300, 740, 2301, 741))], []])),
          (True, (2293, 740, 2330, 793)))
    check("dos partes parecidas se quedan", A.far_parts([(10, (0, 0, 3, 3)), (6, (50, 0, 52, 3))]), False)
    used = set()
    check("archivos sin repetir", len({A.file_name(x, used) for x in ("A/B", "A:B", "A B")}), 3)
    check("un porcentaje no se suma", (A.value_kind("PCT_INTER"), A.value_kind("GRAPROES"), A.value_kind("POBTOT")), ("pct", "mean", "total"))
    # ---- entrenamiento: todas las peticiones ven detalladas las herramientas que deben usar
    names = list(tools)
    seen = set()
    for i in range(60):
        context, cases = familias_atlas.examples(i % 3, i, random.Random(i))
        check("temas completos", {c[0] for c in cases}, set(familias_atlas.TOPICS))
        for _tag, request, _reply, steps in cases:
            seen.add(request)
            shown = router.select_tools(request, names, api=2)[0]
            check("detalladas: " + request, [s["tool"] for s in steps if s["tool"] not in shown], [])
    check("el examen no está en los ejemplos", [c[1] for c in familias_atlas.reserved()[1] if c[1] in seen], [])


main()
print("%d / %d" % (good, total))
sys.exit(good != total)
