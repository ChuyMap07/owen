# Mapas del proyecto con pestañas (2.66.0): qué entiende en es/en/pt/fr y qué NO es de pestañas.
# Correr desde la raíz:  python3 pruebas/varios_mapas_ml.py
import sys; import os as _o; _o.environ["OWEN_STRICT_RULES"] = "1"; _d = _o.path.dirname(_o.path.abspath(__file__)); sys.path[:0] = [_d, _o.path.dirname(_d)]
from bateria import CTX as BASE
from owen.core import router
from owen.providers.map_tabs_rules import map_tabs_intent, to_spanish_phrase
from owen.providers.rules import normalize_request, parse_intent
from owen.providers.translate_rules import to_spanish

TWO = BASE + ("\nMapas del proyecto (pestañas; las capas listadas son sólo las del mapa activo):"
              "\n- mapa 'Base' (activo)\n- mapa 'Geología': Fallas, Contactos")
THREE = TWO + "\n- mapa 'Mapa 3': sin capas"
S, M, L, R, Q = "show_maps", "manage_map", "send_layers_to_map", "create_maps_layout", "list_maps"
CASES = [
    # (idioma, frase, contexto, herramienta, argumentos)
    ("es", "crea un mapa nuevo", BASE, M, {"action": "nuevo"}),
    ("es", "Crea un mapa nuevo llamado Uso de Suelo", BASE, M, {"action": "nuevo", "new_name": "Uso de Suelo"}),
    ("es", "agrega otra pestaña que se llame Hidrología", TWO, M, {"action": "nuevo", "new_name": "Hidrología"}),
    ("es", "abre una pestaña nueva", BASE, M, {"action": "nuevo"}),
    ("es", "nuevo mapa vacío", BASE, M, {"action": "nuevo"}),
    ("en", "create a new map called Geology", BASE, M, {"action": "nuevo", "new_name": "Geology"}),
    ("en", "add a new tab", BASE, M, {"action": "nuevo"}),
    ("pt", "crie um novo mapa chamado Rios", BASE, M, {"action": "nuevo", "new_name": "Rios"}),
    ("fr", "crée une nouvelle carte nommée Hydrologie", BASE, M, {"action": "nuevo", "new_name": "Hydrologie"}),
    ("es", "abre el mapa Geología", TWO, S, {"maps": ["Geología"]}),
    ("es", "cambia al mapa geologia por favor", TWO, S, {"maps": ["Geología"]}),
    ("es", "ve al otro mapa", TWO, S, {"maps": ["Geología"]}),
    ("es", "abre el mapa 2", TWO, S, {"maps": ["Geología"]}),
    ("es", "abre el mapa 3", THREE, S, {"maps": ["Mapa 3"]}),
    ("en", "switch to the map Geología", TWO, S, {"maps": ["Geología"]}),
    ("pt", "abra o mapa Geología", TWO, S, {"maps": ["Geología"]}),
    ("fr", "ouvre la carte Geología", TWO, S, {"maps": ["Geología"]}),
    ("es", "pon los dos mapas lado a lado", TWO, S, {"maps": ["Base", "Geología"]}),
    ("es", "pon Geología y Base lado a lado", TWO, None, None),
    ("es", "muestra los mapas Geología y Base lado a lado", TWO, S, {"maps": ["Geología", "Base"]}),
    ("es", "abre el mapa Geología al lado", TWO, S, {"maps": ["Base", "Geología"]}),
    ("en", "show both maps side by side", TWO, S, {"maps": ["Base", "Geología"]}),
    ("pt", "coloque os dois mapas lado a lado", TWO, S, {"maps": ["Base", "Geología"]}),
    ("fr", "mets les deux cartes côte à côte", TWO, S, {"maps": ["Base", "Geología"]}),
    ("es", "cierra las vistas de al lado", TWO, S, {"maps": []}),
    ("es", "enlaza las vistas", TWO, S, {"maps": [], "link": "escala"}),
    ("es", "enlaza los mapas por el centro", TWO, S, {"maps": [], "link": "centro"}),
    ("es", "desenlaza las vistas", TWO, S, {"maps": [], "link": "no"}),
    ("es", "renombra el mapa a Topografía", BASE, M, {"action": "renombrar", "new_name": "Topografía"}),
    ("es", "renombra el mapa Geología a Fallas y fracturas", TWO, M, {"action": "renombrar", "map": "Geología", "new_name": "Fallas y fracturas"}),
    ("es", "ponle Población a este mapa", TWO, M, {"action": "renombrar", "new_name": "Población"}),
    ("en", "rename the map Geología to Faults", TWO, M, {"action": "renombrar", "map": "Geología", "new_name": "Faults"}),
    ("es", "duplica este mapa", BASE, M, {"action": "duplicar"}),
    ("es", "duplica el mapa Geología como Geología 2030", TWO, M, {"action": "duplicar", "map": "Geología", "new_name": "Geología 2030"}),
    ("en", "duplicate this map", BASE, M, {"action": "duplicar"}),
    ("es", "elimina el mapa Geología", TWO, M, {"action": "eliminar", "map": "Geología"}),
    ("fr", "supprime la carte Geología", TWO, M, {"action": "eliminar", "map": "Geología"}),
    ("es", "pasa la capa Ríos al mapa Geología", TWO, L, {"layers": ["Ríos"], "map": "Geología"}),
    ("es", "mueve las capas ríos, carreteras y escuelas al otro mapa", TWO, L, {"layers": ["ríos", "carreteras", "escuelas"], "map": "Geología"}),
    ("es", "copia esta capa al mapa Geología", TWO, L, {"layers": ["capa activa"], "map": "Geología", "copy": True}),
    ("es", "copia la capa ríos a un mapa nuevo llamado Hidrología", BASE, L, {"layers": ["ríos"], "map": "Hidrología", "copy": True, "create": True}),
    ("en", "move the layer rivers to the map Geología", TWO, L, {"layers": ["rivers"], "map": "Geología"}),
    ("pt", "copie a camada rios para o mapa Geología", TWO, L, {"layers": ["rios"], "map": "Geología", "copy": True}),
    ("fr", "déplace la couche rivières vers la carte Geología", TWO, L, {"layers": ["rivières"], "map": "Geología"}),
    ("es", "haz un layout con todos los mapas", TWO, R, {}),
    ("es", "pon los dos mapas en una sola hoja", TWO, R, {}),
    ("es", "haz un layout con los mapas Base y Geología con el título Dos miradas", TWO, R, {"maps": ["Base", "Geología"], "title": "Dos miradas"}),
    ("en", "make a layout with both maps without legends", TWO, R, {"legend": False}),
    ("fr", "fais une mise en page avec les deux cartes", TWO, R, {}),
    ("es", "¿qué mapas tengo?", TWO, Q, {}),
    ("es", "lista los mapas del proyecto", TWO, Q, {}),
    ("en", "which maps do I have?", TWO, Q, {}),
    ("es", "¿qué capas tiene el mapa Geología?", TWO, Q, {}),
]
# «mapa» que NO es una pestaña: sigue en su regla o en el modelo
NOT = ["hazme un mapa bonito", "haz un mapa de climas de la cuenca", "haz un mapa con norma", "borra el mapa base", "agrega un mapa base",
       "quiero un mapa nuevo de población por municipio", "haz un mapa por cada municipio de Colima", "exporta el mapa a PDF",
       "abre el mapa del mundo", "carga el mapa mundial", "pon el mapa más grande en el layout", "copia el estilo de ríos a carreteras",
       "renombra la capa ríos a Hidrografía", "mueve el mapa a la derecha", "mueve la leyenda debajo del mapa", "revisa mi mapa",
       "muestra la capa ríos", "cambia el mapa a estilo oscuro", "pon el título arriba del mapa", "acerca el mapa a la capa ríos",
       "compara enero con junio", "make a map of the population", "faça um mapa bonito", "fais une belle carte", "centra el mapa en Reynosa",
       "pasa el mapa a UTM", "descarga la carta F14B24", "muestra el índice de cartas", "divide el mapa en 4 hojas"]
ok = bad = 0


def check(name, cond, extra=""):
    global ok, bad
    ok, bad = ok + bool(cond), bad + (not cond)
    if not cond:
        print("MAL", name, "->", extra)


def result(r):
    return (r[1]["steps"][0]["tool"], r[1]["steps"][0]["args"]) if r and r[0] == "plan" else r


for lang, text, ctx, tool, args in CASES:
    phrase = text if lang == "es" else to_spanish(text, lang, ctx)
    got = result(parse_intent(phrase or "", ctx)) if phrase else None
    if tool is None:
        check("no truena: " + text, True)
        continue
    check("%s %s" % (lang, text), got == (tool, args), "%s | %s" % (phrase, got))
    direct = result(map_tabs_intent(text, None, ctx))
    back = to_spanish_phrase(text, ctx)
    check("ida y vuelta: " + text, result(map_tabs_intent(back, None, ctx)) == direct, "%s | %s" % (back, direct))
for text in NOT:
    for ctx in (BASE, TWO):
        check("no es de pestañas: " + text, map_tabs_intent(text, None, ctx) is None, result(map_tabs_intent(text, None, ctx)))


# de punta a punta, con el corrector de faltas y el planificador de por medio


for text, ctx, tool, args in (("Pasa la capa Ríos al mapa Geología", TWO, L, {"layers": ["Ríos"], "map": "Geología"}),
                              ("crea un mapa nuevo llamado Cuenca del Bravo", BASE, M, {"action": "nuevo", "new_name": "Cuenca del Bravo"}),
                              ("abre la pestaña Geología", TWO, S, {"maps": ["Geología"]})):
    from owen.core import understand
    seen = understand.clean_keep(text, understand.context_names(ctx)) or text
    check("con corrector: " + text, result(parse_intent(seen, ctx)) == (tool, args), "%s | %s" % (seen, result(parse_intent(seen, ctx))))
for text in ("abre la pestaña Geología", "pon los mapas lado a lado", "pasa ríos al otro mapa", "put both maps side by side"):
    found = [c for c, v in router.category_scores(text).items() if v]
    check("enrutador: " + text, "mapas" in found, found)
print("%d/%d" % (ok, ok + bad))
sys.exit(1 if bad else 0)
