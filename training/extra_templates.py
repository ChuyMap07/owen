"""Plantillas que cubren lo que faltaba antes de entrenar Owen 2.7:

1. Herramientas que casi no aparecían (inspect_layer, search_help, layouts, mapas base, rampas, lienzos…).
   Si el enrutador no deja una herramienta detallada en el prompt, el ejemplo primero pide sus parámetros con
   describe_tools (igual que debe hacerlo el modelo en QGIS).
2. Herramientas de otros complementos INVENTADAS: el modelo aprende a usar cualquier herramienta nueva sólo por su
   descripción, como pasa con las que registra un complemento a través de owen.api.
3. Imágenes: la petición trae la descripción que hizo el modelo de visión y Owen actúa con ella.
4. Más variedad en los modos Código, Ayuda y Errores.
5. Peticiones ambiguas en las que lo correcto es preguntar.
"""

import contextlib
import json
import re

from owen.core import errors, help_kb, i18n, router
from owen.core.agent import _IMAGE_NOTE
from owen.core.text import normalize
from owen.tools.registry import Param, Tool

EXTRA_TEMPLATES = []
INTERNAL = ("RESULTADOS DE HERRAMIENTAS", "ERROR DE FORMATO", "El usuario CANCELÓ", "El usuario DETUVO")


# ============================================================ complementos inventados
PLUGINS = [
    {"plugin": "Índices INEGI", "keywords": ["indice", "cartas", "inegi", "cuadricula"],
     "tools": [{"name": "indices_cargar_indice", "risk": "edit",
                "description": "Carga el índice de cartas topográficas del INEGI (1:20 000, 1:50 000, 1:250 000 o "
                               "1:1 000 000) en ITRF2008, opcionalmente sólo las de un estado.",
                "params": [{"name": "escala", "type": "string", "description": "escala de las cartas",
                            "required": True, "enum": ["20k", "50k", "250k", "1m"]},
                           {"name": "estado", "type": "string", "description": "estado (opcional)",
                            "required": False}]}],
     "requests": [("carga el índice de cartas 1:50 000 de {estado}", "indices_cargar_indice",
                   {"escala": "50k", "estado": "{estado}"}, "Cargué 'Índice 1:50 000 — {estado}' con {n} cartas."),
                  ("pon la cuadrícula de cartas 250 mil", "indices_cargar_indice", {"escala": "250k"},
                   "Cargué 'Índice 1:250 000' con 120 cartas."),
                  ("agrega el índice de cartas del inegi a escala 1:20,000 para {estado}", "indices_cargar_indice",
                   {"escala": "20k", "estado": "{estado}"}, "Cargué 'Índice 1:20 000 — {estado}' con {n} cartas.")]},
    {"plugin": "Catastro Municipal", "keywords": ["predio", "catastro", "clave catastral", "cuenta predial"],
     "tools": [{"name": "catastro_buscar_predio", "risk": "view",
                "description": "Busca un predio por clave catastral y hace zoom a él.",
                "params": [{"name": "clave", "type": "string", "description": "clave catastral", "required": True}]},
               {"name": "catastro_ficha", "risk": "read",
                "description": "Devuelve la ficha de un predio: propietario registrado, superficie, uso y valor.",
                "params": [{"name": "clave", "type": "string", "description": "clave catastral", "required": True}]}],
     "requests": [("busca el predio {clave}", "catastro_buscar_predio", {"clave": "{clave}"},
                   "Encontré el predio {clave} y acerqué el mapa."),
                  ("¿de qué superficie es el predio con clave {clave}?", "catastro_ficha", {"clave": "{clave}"},
                   "Predio {clave}: superficie 412.5 m², uso Habitacional, valor catastral $1,240,000.")]},
    {"plugin": "Hidrología MX", "keywords": ["cuenca", "delimita", "drenaje", "escurrimiento", "hidrologia"],
     "tools": [{"name": "hidro_delimitar_cuenca", "risk": "edit",
                "description": "Delimita la cuenca de aporte de un punto de salida a partir de un MDE.",
                "params": [{"name": "dem", "type": "string", "description": "capa ráster del MDE", "required": True},
                           {"name": "x", "type": "number", "description": "longitud o X del punto de salida",
                            "required": True},
                           {"name": "y", "type": "number", "description": "latitud o Y del punto de salida",
                            "required": True}]},
               {"name": "hidro_red_drenaje", "risk": "edit",
                "description": "Extrae la red de drenaje (corrientes) de un MDE con un umbral de acumulación.",
                "params": [{"name": "dem", "type": "string", "description": "capa ráster del MDE", "required": True},
                           {"name": "umbral", "type": "integer", "description": "celdas de acumulación mínima",
                            "required": False, "default": 1000}]}],
     "requests": [("delimita la cuenca con salida en {x}, {y}", "hidro_delimitar_cuenca",
                   {"dem": "{dem}", "x": "{xf}", "y": "{yf}"}, "Delimité la cuenca: 184.3 km² ('Cuenca de aporte')."),
                  ("saca la red de drenaje del mde con umbral de {u} celdas", "hidro_red_drenaje",
                   {"dem": "{dem}", "umbral": "{ui}"}, "Extraje 'Red de drenaje' con 1,532 segmentos.")],
     "needs_dem": True},
    {"plugin": "Clima CONAGUA", "keywords": ["estaciones", "clima", "conagua", "precipitacion", "temperatura"],
     "tools": [{"name": "clima_estaciones", "risk": "edit",
                "description": "Carga las estaciones climatológicas del SMN (CONAGUA) de un estado como puntos.",
                "params": [{"name": "estado", "type": "string", "description": "estado", "required": True},
                           {"name": "solo_activas", "type": "boolean", "description": "sólo estaciones operando",
                            "required": False, "default": False}]}],
     "requests": [("carga las estaciones climatológicas de {estado}", "clima_estaciones", {"estado": "{estado}"},
                   "Cargué {n} estaciones de {estado}."),
                  ("trae las estaciones de clima que siguen funcionando en {estado}", "clima_estaciones",
                   {"estado": "{estado}", "solo_activas": True}, "Cargué {n} estaciones activas de {estado}.")]},
    {"plugin": "Censo INEGI", "keywords": ["censo", "indicador", "inegi", "ageb", "poblacion"],
     "tools": [{"name": "censo_indicador", "risk": "edit",
                "description": "Une un indicador del Censo 2020 a una capa de municipios o AGEB por su clave.",
                "params": [{"name": "capa", "type": "string", "description": "capa de municipios o AGEB",
                            "required": True},
                           {"name": "indicador", "type": "string", "description": "clave del indicador",
                            "required": True, "enum": ["POBTOT", "P_60YMAS", "GRAPROES", "VIVPAR_HAB", "PSINDER"]}]}],
     "requests": [("agrégale a {mun} el indicador de población sin derechohabiencia del censo", "censo_indicador",
                   {"capa": "{mun_id}", "indicador": "PSINDER"}, "Uní PSINDER a '{mun}' (2,469 coincidencias)."),
                  ("pega a {mun} el grado promedio de escolaridad del censo 2020", "censo_indicador",
                   {"capa": "{mun_id}", "indicador": "GRAPROES"}, "Uní GRAPROES a '{mun}' (2,469 coincidencias).")],
     "needs_mun": True},
    {"plugin": "Topografía Pro", "keywords": ["perfil", "topografico", "seccion", "elevacion"],
     "tools": [{"name": "topo_perfil", "risk": "read",
                "description": "Calcula el perfil de elevación a lo largo de la línea seleccionada sobre un MDE y lo "
                               "muestra como gráfica.",
                "params": [{"name": "dem", "type": "string", "description": "capa ráster del MDE", "required": True},
                           {"name": "linea", "type": "string", "description": "capa de líneas con la línea "
                                                                             "seleccionada", "required": True}]}],
     "requests": [("haz un perfil topográfico de la línea seleccionada en {rios}", "topo_perfil",
                   {"dem": "{dem}", "linea": "{rios_id}"},
                   "Perfil de 12.4 km: de 2,310 a 1,845 m (desnivel 465 m). Gráfica guardada.")],
     "needs_dem": True, "needs_rios": True},
]
CLAVES = ["001-002-0345-12", "14-039-118-005", "030-115-0021", "09-016-0457-02"]
ESTADOS_TXT = ["Jalisco", "Oaxaca", "Puebla", "Veracruz", "Chiapas", "Sonora", "Michoacán", "Guerrero"]


def _make_tool(spec, plugin):
    params = [Param(p["name"], p["type"], p["description"], p.get("required", "default" not in p),
                    p.get("default"), p.get("enum")) for p in spec["params"]]
    return Tool(spec["name"], "[%s] %s" % (plugin, spec["description"]), params, spec["risk"], func=None)


@contextlib.contextmanager
def plugin_tools(REGISTRY, plugins):
    """Registra temporalmente herramientas de complementos (igual que owen.api) en el registro y el enrutador."""
    added = []
    old_cat = router.CATEGORIES.get("complementos")
    old_kw = router.KEYWORDS.get("complementos")
    words = []
    for p in plugins or []:
        for spec in p["tools"]:
            REGISTRY.register(_make_tool(spec, p["plugin"]))
            added.append(spec["name"])
        words += [k.lower() for k in p["keywords"]] + [p["plugin"].lower()]
    if added:
        router.CATEGORIES["complementos"] = list(added)
        router.KEYWORDS["complementos"] = sorted(set(words))
    try:
        yield
    finally:
        for n in added:
            REGISTRY._tools.pop(n, None)
        if added:
            if old_cat is None:
                router.CATEGORIES.pop("complementos", None)
                router.KEYWORDS.pop("complementos", None)
            else:
                router.CATEGORIES["complementos"] = old_cat
                router.KEYWORDS["complementos"] = old_kw


def setup(Conv, Project, vary, REGISTRY, RasterLayer=None):

    # -------------------------------------------------------------- utilidades
    def recent(conv, n=2):
        out = []
        for m in reversed(conv.messages):
            if m["role"] == "user" and not m["content"].startswith(INTERNAL):
                out.append(_IMAGE_NOTE.sub("", m["content"]).strip())
                if len(out) >= n:
                    break
        return " ".join(reversed(out))

    def detailed(conv, tool):
        from owen.core import toolset
        api = toolset.DATASET_API
        names = toolset.visible(REGISTRY.names(), api)
        chosen, _rest = router.select_tools(recent(conv), names, True, designer=bool(conv.project.designer), api=api)
        return (toolset.general_of(tool) or tool if api >= 2 else tool) in chosen

    def act(conv, message, steps):
        """Usa las herramientas; si alguna no está detallada en el prompt, primero pide sus parámetros."""
        if getattr(conv, "mode", None) not in (None, "acciones"):   # modos con pocas herramientas: todas detalladas
            missing = []
        else:
            missing = [s["tool"] for s in steps if not detailed(conv, s["tool"])]
        from owen.core import toolset
        if toolset.DATASET_API >= 2:     # v8: pide los parámetros de la general, no de la vieja
            missing = [toolset.general_of(n) or n for n in missing]
        missing = list(dict.fromkeys(missing))
        if missing:
            conv.assistant("tools", "Reviso los parámetros de %s." % ", ".join(missing),
                           [{"tool": "describe_tools", "args": {"names": missing}}])
            conv.results(("describe_tools", True, {n: REGISTRY.get(n).describe() for n in missing}))
        conv.assistant("tools", message, steps)

    def lname(layer, rng):
        return rng.choice([layer.name, layer.name.lower(), "la capa %s" % layer.name.lower()])

    def help_topic(entry, rng):
        """(frase para la pregunta, consulta) a partir del título o de las palabras clave del tema."""
        title = re.split(r"[:(]", entry["title"])[0].strip()
        title = title[0].lower() + title[1:]
        words = (entry.get("keywords") or "").split()
        if words and rng.random() < 0.4:
            i = rng.randrange(len(words))
            phrase = " ".join(words[i:i + rng.choice([1, 2, 2, 3])])
            if len(phrase) >= 5:
                form = rng.choice(["ayuda con %s", "¿cómo funciona %s en qgis?", "%s en qgis, ¿cómo?",
                                   "tengo dudas de %s", "¿qué hago para lo de %s?"])
                return form % phrase, phrase
        form = rng.choice(["¿cómo %s?", "¿cómo puedo %s?", "no sé cómo %s", "explícame cómo %s",
                           "pasos para %s", "¿qué menú uso para %s?"]) if title.split()[0].endswith(("ar", "er", "ir")) \
            else rng.choice(["¿cómo hago %s?", "explícame %s", "ayuda con %s", "¿dónde está %s?"])
        return form % title, title

    # ======================================================= 1. herramientas sin ejemplos
    def t_coverage(rng):
        kind = rng.choice(["inspect", "inspect", "distinct", "distinct", "help", "help", "help", "layouts",
                           "open_layout", "delete_layout", "dup_layout", "layout_items", "label_text", "layout_map",
                           "picture", "basemaps", "ramps", "db_conn", "scale", "title", "rename_view", "load_file",
                           "clear_filter", "dup_layer", "zoom_full", "zoom_sel", "proportional", "query_gpkg",
                           "training"])
        need_layouts = kind in ("layouts", "open_layout", "delete_layout", "dup_layout", "layout_items",
                                "label_text", "layout_map", "picture")
        proj = Project(rng, kinds=rng.sample(["estados", "municipios", "escuelas", "rios", "hospitales",
                                              "carreteras"], rng.randint(2, 4)) + ["municipios"],
                       layouts=rng.choice([1, 2]) if need_layouts else None)
        vec = proj.vector()
        lyr = rng.choice(vec)
        conv = Conv(proj, "cobertura_" + kind, rng)

        if kind == "inspect":
            conv.user(vary(rng.choice(["¿qué campos tiene %s?", "dime los campos de %s", "¿cuántos elementos tiene %s "
                                       "y en qué src está?", "describe %s", "¿qué atributos trae %s?"])
                           % lname(lyr, rng), rng))
            act(conv, "Reviso la capa '%s'." % lyr.name, [{"tool": "inspect_layer", "args": {"layer": lyr.id}}])
            fields = [{"name": f, "type": t} for f, t, _r in lyr.fields]
            conv.results(("inspect_layer", True, {"message": "'%s': %d entidades, %s, %s." % (
                lyr.name, lyr.count, lyr.geometry, lyr.crs), "fields": fields, "count": lyr.count, "crs": lyr.crs}))
            conv.assistant("answer", "'%s' tiene %s entidades (%s) en %s. Campos: %s." % (
                lyr.name, "{:,}".format(lyr.count), lyr.geometry, lyr.crs,
                ", ".join("%s (%s)" % (f, t) for f, t, _r in lyr.fields)))
        elif kind == "distinct":
            cands = [l for l in vec if l.string_fields()]
            lyr = rng.choice(cands)
            fld = rng.choice(lyr.string_fields())
            fname = fld if isinstance(fld, str) else fld[0]
            conv.user(vary(rng.choice(["¿qué valores tiene el campo %s de %s?", "lista los valores distintos de %s en "
                                       "%s", "¿qué opciones hay en %s de %s?"]) % (fname, lname(lyr, rng)), rng))
            act(conv, "Veo los valores de %s." % fname,
                [{"tool": "sample_distinct_values", "args": {"layer": lyr.id, "field": fname}}])
            vals = (lyr.values[:8] if lyr.field("name") == fname else
                    {"escuelas": ["Primaria", "Secundaria", "Preescolar", "Bachillerato"],
                     "hospitales": ["IMSS", "ISSSTE", "SSA", "Privado"],
                     "carreteras": ["Federal", "Estatal", "Autopista"]}.get(lyr.kind, ["A", "B", "C"]))
            if not vals:
                vals = ["001", "002", "003"]
            conv.results(("sample_distinct_values", True, {"message": "%d valor(es) distintos." % len(vals),
                                                          "values": vals}))
            conv.assistant("answer", "El campo %s de '%s' tiene %d valores%s: %s." % (
                fname, lyr.name, len(vals), " (muestra)" if len(vals) >= 8 else "", ", ".join(map(str, vals))))
        elif kind == "help":
            docs = help_kb.local_docs()
            entry = rng.choice(docs)
            q, topic = help_topic(entry, rng)
            conv.user(vary(q, rng))
            act(conv, "Busco en la ayuda de QGIS.", [{"tool": "search_help", "args": {"query": topic}}])
            found = help_kb.find(topic, k=3, with_processing=False) or [entry]
            if entry["title"] not in [d["title"] for d in found]:
                found = [entry] + found[:2]
            conv.results(("search_help", True, {"message": "%d temas encontrados." % len(found),
                                                "results": [{"titulo": d["title"], "texto": d["text"][:700],
                                                             "enlace": d.get("url", "")} for d in found]}))
            msg = entry["text"]
            if entry.get("url"):
                msg += "\n\nMás detalle en la [ayuda de QGIS](%s)." % entry["url"]
            if rng.random() < 0.5:
                msg += "\n\nSi quieres, lo hago yo: dime con qué capa."
            conv.assistant("answer", msg)
        elif kind in ("layouts", "open_layout", "delete_layout", "dup_layout", "layout_items", "label_text",
                      "layout_map", "picture"):
            lay = rng.choice(proj.layouts)
            many = len(proj.layouts) > 1
            largs = {"layout": lay.name} if many or rng.random() < 0.5 else {}
            if kind == "layouts":
                conv.user(vary(rng.choice(["¿qué layouts tengo?", "lista los diseños de impresión", "¿cuántas láminas "
                                           "hay en el proyecto?"]), rng))
                act(conv, "Reviso los layouts.", [{"tool": "list_layouts", "args": {}}])
                conv.results(("list_layouts", True, {"message": "%d layout(s)." % len(proj.layouts), "layouts": [
                    {"nombre": l.name, "pagina": "%s (%g x %g mm)" % (l.size, l.w, l.h), "guias": l.guides}
                    for l in proj.layouts]}))
                conv.assistant("answer", "Hay %d layout(s): %s." % (len(proj.layouts), "; ".join(
                    "'%s' (%s, %g x %g mm)" % (l.name, l.size, l.w, l.h) for l in proj.layouts)))
            elif kind == "open_layout":
                conv.user(vary(rng.choice(["abre el layout %s", "ábreme la lámina %s", "quiero ver el diseño %s"])
                               % lay.name.lower(), rng))
                act(conv, "Abro '%s' en el diseñador." % lay.name, [{"tool": "open_layout",
                                                                       "args": {"layout": lay.name}}])
                conv.results(("open_layout", True, {"message": "Abrí '%s'." % lay.name}))
                conv.assistant("answer", "Listo: '%s' está abierto en el diseñador de impresión." % lay.name)
            elif kind == "delete_layout":
                conv.user(vary(rng.choice(["borra el layout %s", "elimina la lámina %s", "ya no quiero el diseño %s"])
                               % lay.name.lower(), rng))
                act(conv, "Elimino el layout '%s' (se puede deshacer)." % lay.name,
                    [{"tool": "delete_layout", "args": {"layout": lay.name}}])
                conv.results(("delete_layout", True, {"message": "Eliminé '%s'." % lay.name}))
                conv.assistant("answer", "Eliminé el layout '%s'. Si fue un error, dime «deshaz» y lo recupero."
                               % lay.name)
            elif kind == "dup_layout":
                new = rng.choice(["%s copia", "%s v2", "%s (inglés)", "%s carta"]) % lay.name
                conv.user(vary(rng.choice(["duplica el layout %s como «%s»", "haz una copia de %s llamada %s"])
                               % (lay.name.lower(), new), rng))
                act(conv, "Duplico '%s'." % lay.name, [{"tool": "duplicate_layout",
                                                          "args": {"layout": lay.name, "new_name": new}}])
                conv.results(("duplicate_layout", True, {"message": "Creé '%s'." % new}))
                conv.assistant("answer", "Listo: '%s' es una copia de '%s' con todos sus elementos." % (new, lay.name))
            elif kind == "layout_items":
                conv.user(vary(rng.choice(["¿qué elementos tiene el layout %s?", "¿qué hay en la lámina %s?",
                                           "lista lo que tiene el diseño %s"]) % lay.name.lower(), rng))
                act(conv, "Reviso los elementos de '%s'." % lay.name,
                    [{"tool": "list_layout_items", "args": {"layout": lay.name}}])
                items = [{"id": "Mapa 1", "tipo": "mapa", "x_mm": 10, "y_mm": 25},
                         {"id": "Título", "tipo": "texto", "texto": "Mapa de ubicación", "x_mm": 10, "y_mm": 8},
                         {"id": "Leyenda", "tipo": "leyenda", "x_mm": lay.w - 60, "y_mm": 30}]
                conv.results(("list_layout_items", True, {"message": "%d elemento(s)." % len(items), "items": items}))
                conv.assistant("answer", "'%s' tiene 3 elementos: un mapa, el título «Mapa de ubicación» y la leyenda "
                                         "a la derecha. Falta escala y norte; ¿los agrego?" % lay.name)
            elif kind == "label_text":
                text = rng.choice(["Población por municipio, 2020", "Escuelas de nivel básico", "Mapa de riesgo",
                                   "Zona de estudio"])
                conv.user(vary(rng.choice(["cambia el título del layout a «%s»", "el título debe decir %s",
                                           "pon de título %s en la lámina"]) % text, rng))
                act(conv, "Cambio el texto del título.", [{"tool": "set_layout_label_text",
                                                             "args": dict(largs, text=text)}])
                conv.results(("set_layout_label_text", True, {"message": "El título ahora dice «%s»." % text}))
                conv.assistant("answer", "Listo: el título de '%s' ahora dice «%s»." % (lay.name, text))
            elif kind == "layout_map":
                ext = rng.choice(vec)
                conv.user(vary(rng.choice(["agrega un mapa al layout ajustado a %s", "mete el mapa en la lámina con "
                                           "la extensión de %s", "pon otro mapa en el layout centrado en %s"])
                               % lname(ext, rng), rng))
                act(conv, "Agrego un mapa ajustado a '%s'." % ext.name,
                    [{"tool": "add_layout_map", "args": dict(largs, extent_layer=ext.id)}])
                conv.results(("add_layout_map", True, {"message": "Agregué 'Mapa 1' a '%s'." % lay.name}))
                conv.assistant("answer", "Agregué un mapa a '%s' con la extensión de '%s'." % (lay.name, ext.name))
            else:
                path = rng.choice(["C:/logos/unam.png", "C:/Users/jesus/Pictures/logo.svg", "D:/proyecto/escudo.jpg"])
                pos = rng.choice(["arriba-derecha", "abajo-izquierda", "arriba-izquierda"])
                conv.user(vary(rng.choice(["pon el logo %s en el layout, %s", "agrega la imagen %s a la lámina en la "
                                           "esquina %s"]) % (path, pos.replace("-", " ")), rng))
                act(conv, "Agrego la imagen al layout.", [{"tool": "add_layout_picture",
                                                           "args": dict(largs, path=path, position=pos)}])
                conv.results(("add_layout_picture", True, {"message": "Agregué la imagen en %s." % pos}))
                conv.assistant("answer", "Listo: el logo quedó en la esquina %s de '%s'." % (pos.replace("-", " "),
                                                                                        lay.name))
        elif kind == "basemaps":
            want = rng.choice([("satélite", "satel", "Esri Satellite"), ("relieve", "relieve", "OpenTopoMap"),
                               ("google", "google", "Google Satellite"), ("calles oscuro", "dark",
                                                                          "CartoDB Dark Matter")])
            conv.user(vary(rng.choice(["¿qué mapas base de %s hay?", "pon un mapa base de %s", "quiero un fondo de %s"])
                           % want[0], rng))
            act(conv, "Busco mapas base de %s." % want[0], [{"tool": "list_basemaps", "args": {"contains": want[1]}}])
            conv.results(("list_basemaps", True, {"message": "2 mapa(s) base.", "basemaps": [want[2], want[2] + " (HD)"
                                                                                              ]}))
            if conv.messages[-3]["content"].lower().startswith(("¿qué", "que", "¿que")) or "hay" in recent(conv, 1):
                conv.assistant("answer", "Hay estos de %s: %s y %s (HD). ¿Agrego alguno?" % (want[0], want[2], want[2]))
                conv.user(vary(rng.choice(["el primero", "sí, %s" % want[2], "pon ese"]), rng))
            act(conv, "Agrego %s como mapa base." % want[2], [{"tool": "add_basemap", "args": {"name": want[2]}}])
            conv.results(("add_basemap", True, {"message": "Agregué '%s' al fondo." % want[2]}))
            conv.assistant("answer", "Listo: '%s' quedó como mapa base, debajo de tus capas." % want[2])
        elif kind == "ramps":
            mun = proj.layer("municipios")
            ramp = rng.choice([("verdes", "Greens"), ("rojos", "Reds"), ("azules", "Blues"), ("viridis", "Viridis"),
                               ("del amarillo al rojo", "YlOrRd")])
            if rng.random() < 0.4:
                conv.user(vary(rng.choice(["¿qué rampas de color tengo?", "lista las rampas de colores disponibles"]),
                               rng))
                act(conv, "Reviso las rampas de color.", [{"tool": "list_color_ramps", "args": {}}])
                conv.results(("list_color_ramps", True, {"message": "48 rampas.", "ramps": [
                    "Blues", "BrBG", "Greens", "Greys", "Inferno", "Magma", "Oranges", "Reds", "Spectral",
                    "Turbo", "Viridis", "YlGnBu", "YlOrRd"]}))
                conv.assistant("answer", "Tienes 48 rampas; algunas: Blues, Greens, Reds, Oranges, Viridis, Magma, "
                                         "Spectral, Turbo, YlOrRd y YlGnBu. ¿Con cuál pinto qué capa?")
            else:
                conv.user(vary("pinta %s por población con una rampa de %s" % (lname(mun, rng), ramp[0]), rng))
                act(conv, "Busco la rampa de %s." % ramp[0], [{"tool": "list_color_ramps", "args": {}}])
                conv.results(("list_color_ramps", True, {"message": "48 rampas.", "ramps": [
                    "Blues", "Greens", "Greys", "Oranges", "Reds", "Spectral", "Viridis", "YlOrRd"]}))
                act(conv, "Simbología graduada de %s con la rampa %s." % (mun.field("pop"), ramp[1]),
                    [{"tool": "set_graduated_style", "args": {"layer": mun.id, "field": mun.field("pop"),
                                                               "ramp": ramp[1]}}])
                conv.results(("set_graduated_style", True, {"message": "5 clases de %s (Jenks) con %s."
                                                                       % (mun.field("pop"), ramp[1])}))
                conv.assistant("answer", "Listo: '%s' quedó en 5 clases de %s con la rampa %s." % (
                    mun.name, mun.field("pop"), ramp[1]))
        elif kind == "db_conn":
            conv.user(vary(rng.choice(["¿qué bases de datos tengo conectadas?", "lista mis conexiones de postgis",
                                       "¿a qué bases me puedo conectar?"]), rng))
            act(conv, "Reviso las conexiones guardadas.", [{"tool": "list_db_connections", "args": {}}])
            conns = rng.sample([{"nombre": "PostGIS local", "tipo": "postgres"}, {"nombre": "censo_2020",
                                                                                  "tipo": "postgres"},
                                {"nombre": "C:/datos/catastro.gpkg", "tipo": "ogr"},
                                {"nombre": "BD_Catastro", "tipo": "mssql"}], rng.randint(1, 3))
            conv.results(("list_db_connections", True, {"message": "%d conexión(es)." % len(conns),
                                                        "connections": conns}))
            conv.assistant("answer", "Tienes %d conexión(es): %s. ¿Qué quieres consultar?" % (
                len(conns), ", ".join("%s (%s)" % (c["nombre"], c["tipo"]) for c in conns)))
        elif kind == "scale":
            sc = rng.choice([20000, 50000, 100000, 250000, 1000000])
            conv.user(vary(rng.choice(["pon el mapa a escala 1:%s", "escala 1:%s", "cambia la escala a 1 a %s"])
                           % "{:,}".format(sc), rng))
            act(conv, "Pongo la escala 1:%s." % "{:,}".format(sc), [{"tool": "set_map_view_scale",
                                                                    "args": {"scale": float(sc)}}])
            conv.results(("set_map_view_scale", True, {"message": "Escala 1:%s." % "{:,}".format(sc)}))
            conv.assistant("answer", "Listo: el mapa está a 1:%s." % "{:,}".format(sc))
        elif kind == "title":
            t = rng.choice(["Atlas de riesgos de Puebla", "Tesis - capítulo 3", "Escuelas CDMX 2025",
                            "Ordenamiento territorial"])
            conv.user(vary(rng.choice(["ponle de título al proyecto «%s»", "el proyecto se debe llamar %s",
                                       "cambia el título del proyecto a %s"]) % t, rng))
            act(conv, "Cambio el título del proyecto.", [{"tool": "set_project_title", "args": {"title": t}}])
            conv.results(("set_project_title", True, {"message": "Título: %s." % t}))
            conv.assistant("answer", "Listo: el proyecto ahora se titula «%s»." % t)
        elif kind == "rename_view":
            if len(proj.views) < 2:
                proj.views.append({"name": "Mapa 2", "active": False, "main": False, "crs": proj.map_crs,
                                   "scale": 250000, "theme": None, "visible_layers": [vec[0].name]})
            v = rng.choice([x for x in proj.views if not x["main"]])
            new = rng.choice(["Detalle sur", "Ubicación", "Zona norte", "Mapa índice"])
            conv.user(vary(rng.choice(["renombra el lienzo %s como %s", "cámbiale el nombre a la vista %s por %s"])
                           % (v["name"], new), rng))
            act(conv, "Renombro el lienzo.", [{"tool": "rename_map_view", "args": {"view": v["name"],
                                                                                 "new_name": new}}])
            conv.results(("rename_map_view", True, {"message": "'%s' ahora se llama '%s'." % (v["name"], new)}))
            conv.assistant("answer", "Listo: el lienzo '%s' ahora se llama '%s'." % (v["name"], new))
        elif kind == "load_file":
            path = rng.choice(["C:/datos/presas.shp", "D:/SIG/localidades_2020.gpkg", "C:/Users/jesus/Downloads/"
                               "zonas.geojson", "C:/mde/cem_puebla.tif", "C:/datos/limite municipal.kml"])
            conv.user(vary(rng.choice(["carga %s", "abre el archivo %s", "agrega la capa %s al mapa"]) % path, rng))
            act(conv, "Cargo el archivo.", [{"tool": "add_layer_from_file", "args": {"path": path}}])
            nm = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
            conv.results(("add_layer_from_file", True, {"message": "Cargué '%s'." % nm}))
            conv.assistant("answer", "Listo: cargué '%s'." % nm)
        elif kind == "clear_filter":
            conv.user(vary(rng.choice(["quita el filtro de %s", "ya no filtres %s, muéstrala completa",
                                       "%s ya debe verse toda"]) % lname(lyr, rng), rng))
            act(conv, "Quito el filtro de '%s'." % lyr.name, [{"tool": "clear_layer_filter",
                                                              "args": {"layer": lyr.id}}])
            conv.results(("clear_layer_filter", True, {"message": "'%s' ya no tiene filtro (%d entidades)."
                                                                  % (lyr.name, lyr.count)}))
            conv.assistant("answer", "Listo: '%s' vuelve a mostrar sus %s entidades." % (lyr.name,
                                                                                         "{:,}".format(lyr.count)))
        elif kind == "dup_layer":
            new = rng.choice([None, "%s (copia)" % lyr.name, "%s estilo 2" % lyr.name])
            conv.user(vary(("duplica %s" % lname(lyr, rng)) + (" como «%s»" % new if new else ""), rng))
            args = {"layer": lyr.id}
            if new:
                args["new_name"] = new
            act(conv, "Duplico '%s'." % lyr.name, [{"tool": "duplicate_layer", "args": args}])
            nm = new or "%s copia" % lyr.name
            conv.results(("duplicate_layer", True, {"message": "Creé '%s'." % nm}))
            conv.assistant("answer", "Listo: '%s' es una copia de '%s' (mismos datos, estilo independiente)."
                           % (nm, lyr.name))
        elif kind == "zoom_full":
            conv.user(vary(rng.choice(["muestra todo el mapa", "zoom a todo", "aléjate para ver todas las capas",
                                       "vista completa"]), rng))
            act(conv, "Muestro la extensión completa.", [{"tool": "zoom_full", "args": {}}])
            conv.results(("zoom_full", True, {"message": "Extensión completa."}))
            conv.assistant("answer", "Listo: ya se ven todas las capas.")
        elif kind == "zoom_sel":
            conv.user(vary(rng.choice(["acércate a lo seleccionado", "zoom a la selección", "llévame a lo que "
                                       "seleccioné en %s" % lname(lyr, rng)]), rng))
            args = {"layer": lyr.id} if "seleccion" in recent(conv, 1).lower() and lyr.name.lower() in \
                recent(conv, 1).lower() else {}
            act(conv, "Acerco el mapa a la selección.", [{"tool": "zoom_to_selection", "args": args}])
            n = rng.randint(1, 30)
            conv.results(("zoom_to_selection", True, {"message": "Zoom a %d entidad(es) seleccionadas." % n}))
            conv.assistant("answer", "Listo: el mapa muestra las %d entidades seleccionadas." % n)
        elif kind == "proportional":
            pts = [l for l in vec if l.geometry in ("Point", "MultiLineString") and l.numeric_fields()]
            if not pts:
                return None
            lyr = rng.choice(pts)
            fld = lyr.numeric_fields()[0]
            fname = fld if isinstance(fld, str) else fld[0]
            conv.user(vary(rng.choice(["haz símbolos proporcionales en %s según %s", "que el tamaño de %s dependa de "
                                       "%s", "grosor de %s según %s"]) % (lname(lyr, rng), fname), rng))
            act(conv, "Símbolos proporcionales por %s." % fname,
                [{"tool": "set_proportional_symbols", "args": {"layer": lyr.id, "field": fname}}])
            conv.results(("set_proportional_symbols", True, {"message": "Tamaño según %s." % fname}))
            conv.assistant("answer", "Listo: en '%s' el %s depende de %s." % (
                lyr.name, "tamaño de cada punto" if lyr.geometry == "Point" else "grosor de cada línea", fname))
        elif kind == "query_gpkg":
            path = rng.choice(["C:/datos/catastro.gpkg", "D:/SIG/inegi.gpkg"])
            tbl, cond, nm = rng.choice([("predios", "sup_m2 > 1000", "Predios > 1000 m2"),
                                        ("localidades", "pobtot >= 2500", "Localidades urbanas"),
                                        ("manzanas", "viviendas > 50", "Manzanas > 50 viviendas")])
            conv.user(vary("en %s dame los %s con %s como capa" % (path, tbl, cond), rng))
            sql = "SELECT * FROM %s WHERE %s" % (tbl, cond)
            act(conv, "Pruebo la consulta.", [{"tool": "preview_db_sql", "args": {"connection": path, "sql": sql}}])
            n = rng.randint(5, 900)
            conv.results(("preview_db_sql", True, {"message": "Consulta válida: %d fila(s)." % n}))
            act(conv, "Creo la capa de consulta.", [{"tool": "create_query_layer",
                                                     "args": {"connection": path, "sql": sql, "name": nm,
                                                              "geometry_column": "geom", "key_column": "fid"}}])
            conv.results(("create_query_layer", True, {"message": "Creé '%s' (%d entidades)." % (nm, n)}))
            conv.assistant("answer", "Listo: '%s' tiene %d entidades y se lee directo del GeoPackage." % (nm, n))
        else:  # training
            classes = rng.choice([["agua", "bosque", "urbano"], ["agricultura", "pastizal", "selva", "suelo desnudo"],
                                  ["nube", "sombra", "vegetación", "otro"]])
            conv.user(vary("crea una capa para dibujar muestras de %s" % ", ".join(classes), rng))
            act(conv, "Creo la capa de muestras.", [{"tool": "create_training_layer", "args": {"classes": classes}}])
            conv.results(("create_training_layer", True, {"message": "Creé 'Muestras de entrenamiento' con %d clases."
                                                                     % len(classes)}))
            conv.assistant("answer", "Listo: dibuja polígonos en 'Muestras de entrenamiento' y elige su clase en la "
                                     "lista (%s). Con unas 10–20 muestras por clase ya puedo clasificar la imagen."
                           % ", ".join(classes))
        return conv

    # ======================================================= 2. complementos inventados
    def t_plugin(rng):
        plugins = rng.sample(PLUGINS, rng.choice([1, 1, 2, 3]))
        main = plugins[0]
        kinds = ["estados", "municipios", "escuelas"]
        if main.get("needs_rios"):
            kinds.append("rios")
        proj = Project(rng, kinds=kinds, raster=bool(main.get("needs_dem")))
        if main.get("needs_dem") and not proj.raster():
            return None
        mun, rios = proj.layer("municipios"), proj.layer("rios")
        text, tool, args, result = rng.choice(main["requests"])
        est = rng.choice(ESTADOS_TXT)
        x, y = rng.choice([(-98.21, 19.04), (-103.35, 20.67), (-96.92, 17.06)])
        u = rng.choice([500, 1000, 2000])
        fills = {"estado": est, "clave": rng.choice(CLAVES), "x": "%.2f" % x, "y": "%.2f" % y, "u": u,
                 "mun": mun.name if mun else "", "mun_id": mun.id if mun else "", "n": rng.randint(20, 300),
                 "dem": proj.raster().id if proj.raster() else "", "rios": rios.name if rios else "",
                 "rios_id": rios.id if rios else ""}

        def fill(v):
            if v == "{xf}":
                return x
            if v == "{yf}":
                return y
            if v == "{ui}":
                return u
            return v.format(**fills) if isinstance(v, str) else v
        real_args = {k: fill(v) for k, v in args.items()}
        with plugin_tools(REGISTRY, plugins):
            conv = Conv(proj, "complemento", rng)
            conv.plugins = plugins
            conv.user(vary(text.format(**fills), rng))
            fail = rng.random() < 0.12
            act(conv, "Uso %s (complemento %s)." % (tool, main["plugin"]), [{"tool": tool, "args": real_args}])
            if fail:
                why = rng.choice(["no hay conexión con el servidor", "la capa no tiene el campo de clave esperado",
                                  "no se encontró el archivo de datos del complemento"])
                conv.results((tool, False, "El complemento «%s» falló: %s" % (main["plugin"], why)))
                conv.assistant("answer", "No se pudo: el complemento %s respondió con un error (%s). Revisa el "
                                         "complemento o su configuración y vuelve a intentarlo." % (main["plugin"], why))
            else:
                conv.results((tool, True, {"message": result.format(**fills)}))
                conv.assistant("answer", "Listo: " + result.format(**fills)[0].lower() + result.format(**fills)[1:])
            # a veces, una petición que no es del complemento: se usan las herramientas de Owen
            if rng.random() < 0.3 and mun:
                conv.user(vary("ahora haz zoom a %s" % lname(mun, rng), rng))
                act(conv, "Acerco el mapa a '%s'." % mun.name, [{"tool": "zoom_to_layer", "args": {"layer": mun.id}}])
                conv.results(("zoom_to_layer", True, {"message": "Zoom a '%s'." % mun.name}))
                conv.assistant("answer", "Listo.")
        return conv

    # ======================================================= 3. imágenes
    VISION = [
        ("pinta {mun} como en la imagen",
         "Es un mapa de coropletas de municipios en 5 tonos de verde, del verde muy claro (valores bajos) al verde "
         "oscuro (valores altos). La leyenda dice «Población total». Bordes grises delgados.",
         lambda p: [{"tool": "set_graduated_style", "args": {"layer": p["mun"].id, "field": p["mun"].field("pop"),
                                                             "classes": 5, "ramp": "Greens"}}],
         "Apliqué una simbología graduada de {pop} en 5 clases con la rampa de verdes, como en la imagen."),
        ("haz la simbología de {est} igual que esta",
         "Polígonos con relleno beige claro (#f2e6c9) y borde café oscuro de grosor medio; no hay categorías.",
         lambda p: [{"tool": "set_layer_style", "args": {"layer": p["est"].id, "fill_color": "#f2e6c9",
                                                         "stroke_color": "#5a3a1a", "stroke_width": 0.6}}],
         "Listo: '{estn}' quedó con relleno beige claro y borde café oscuro, como en la imagen."),
        ("pon las etiquetas de {est} así",
         "Nombres de estados en letra negra en negritas, tamaño mediano, con un halo blanco alrededor del texto.",
         lambda p: [{"tool": "set_labels", "args": {"layer": p["est"].id, "field": p["est"].field("name"),
                                                    "color": "#000000", "bold": True, "buffer": True, "size": 10}}],
         "Listo: etiquetas de '{estn}' en negro, negritas y con halo blanco."),
        ("llévame a esa zona",
         "Es una captura de Google Maps centrada en Xalapa, Veracruz; se ven el Parque Juárez y la catedral.",
         lambda p: [{"tool": "geocode", "args": {"query": "Xalapa, Veracruz"}}],
         "Te llevé a Xalapa, Veracruz (la zona de la captura)."),
        ("ubica lo que sale en la foto",
         "Es una foto del Palacio de Bellas Artes en el Centro Histórico de la Ciudad de México.",
         lambda p: [{"tool": "geocode", "args": {"query": "Palacio de Bellas Artes, Ciudad de México"}}],
         "Marqué el Palacio de Bellas Artes en el mapa."),
        ("hazme un layout como este",
         "Lámina horizontal tamaño carta con el mapa ocupando casi toda la hoja, título arriba al centro «Mapa de "
         "ubicación», leyenda abajo a la derecha, barra de escala abajo a la izquierda y flecha de norte arriba a la "
         "derecha.",
         lambda p: [{"tool": "create_layout", "args": {"name": "Mapa de ubicación", "size": "Carta",
                                                       "orientation": "horizontal"}},
                    {"tool": "add_layout_map", "args": {"layout": "Mapa de ubicación"}},
                    {"tool": "add_layout_label", "args": {"layout": "Mapa de ubicación", "text": "Mapa de ubicación",
                                                          "position": "arriba-centro", "bold": True,
                                                          "font_size": 18}},
                    {"tool": "add_layout_legend", "args": {"layout": "Mapa de ubicación",
                                                           "position": "abajo-derecha"}},
                    {"tool": "add_layout_scalebar", "args": {"layout": "Mapa de ubicación",
                                                             "position": "abajo-izquierda"}},
                    {"tool": "add_layout_north_arrow", "args": {"layout": "Mapa de ubicación",
                                                                "position": "arriba-derecha"}}],
         "Armé el layout 'Mapa de ubicación' como el de la imagen: carta horizontal, título arriba, leyenda abajo "
         "a la derecha, escala abajo a la izquierda y norte arriba a la derecha."),
        ("pinta de ese color {esc}",
         "Un recuadro de color naranja intenso (aprox. #ff7f00).",
         lambda p: [{"tool": "set_layer_color", "args": {"layer": p["esc"].id, "color": "#ff7f00"}}],
         "Listo: '{escn}' quedó en naranja (#ff7f00), el color de la imagen."),
    ]
    VISION_UNCLEAR = [
        ("pinta {mun} igual que la imagen",
         "Es un mapa con varias categorías de colores, pero la imagen está borrosa y la leyenda no se puede leer.",
         "En la imagen no se alcanza a leer la leyenda: no sé qué campo ni qué colores usar. ¿Me dices el campo "
         "(por ejemplo {pop}) y los colores, o me mandas una captura más nítida?"),
        ("haz esto",
         "Es una captura de la ventana de QGIS con la tabla de atributos de una capa abierta; no hay nada resaltado.",
         "Veo la tabla de atributos abierta, pero no me queda claro qué quieres hacer con ella. ¿Quieres filtrar, "
         "calcular un campo, exportarla…?"),
    ]
    VISION_FOLLOW = [
        ("¿qué colores tiene la leyenda?", "La leyenda tiene 4 categorías: Agricultura (amarillo), Bosque (verde "
         "oscuro), Urbano (gris) y Agua (azul).", "Tiene 4: Agricultura en amarillo, Bosque en verde oscuro, Urbano en "
         "gris y Agua en azul."),
        ("¿en qué escala está?", "Un mapa con barra de escala que dice 0–5 km y la nota «Escala 1:50 000».",
         "La imagen indica escala 1:50 000 (la barra va de 0 a 5 km)."),
    ]

    def t_vision(rng):
        proj = Project(rng, kinds=["estados", "municipios", "escuelas"])
        est, mun, esc = proj.layer("estados"), proj.layer("municipios"), proj.layer("escuelas")
        if not (est and mun and esc and mun.field("pop") and est.field("name")):
            return None
        P = {"mun": mun, "est": est, "esc": esc}
        F = {"mun": lname(mun, rng), "est": lname(est, rng), "esc": lname(esc, rng), "pop": mun.field("pop"),
             "estn": est.name, "escn": esc.name}
        img = rng.choice(["pegada_20261127_101530.png", "captura.png", "IMG_2041.jpg", "leyenda.png"])
        conv = Conv(proj, "imagen", rng)
        r = rng.random()
        if r < 0.18:  # pregunta sobre la imagen ya vista
            text, desc, ans = rng.choice(VISION_FOLLOW)
            conv.messages.append({"role": "user", "content": "¿qué ves aquí?\n[Imagen adjunta: %s]" % img})
            conv.messages.append({"role": "assistant", "content": json.dumps(
                {"action": "answer", "message": "Lo que se ve en la imagen: %s" % desc, "steps": []},
                ensure_ascii=False)})
            conv.user(vary(text, rng))
            conv.assistant("answer", ans)
            return conv
        if r < 0.32:
            text, desc, ans = rng.choice(VISION_UNCLEAR)
            text = text.format(**F)
            action = "ask"
        else:
            text, desc, steps_fn, ans = rng.choice(VISION)
            text = text.format(**F)
            action = "tools"
        user_text = vary(text, rng)
        conv.messages.append({"role": "user", "content": "%s\n[Imagen adjunta: %s]" % (user_text, img)})
        conv.messages.append({"role": "assistant", "content": json.dumps(
            {"action": "answer", "message": "Lo que se ve en la imagen: %s" % desc, "steps": []}, ensure_ascii=False)})
        conv.user("%s\n(Descripción de la imagen adjunta, hecha por el modelo de visión: %s)" % (user_text, desc))
        if action == "ask":
            conv.assistant("ask", ans.format(**F))
            return conv
        steps = steps_fn(P)
        act(conv, "Lo hago como en la imagen.", steps)
        conv.results(*[(s["tool"], True, {"message": "Hecho."}) for s in steps])
        conv.assistant("answer", ans.format(**F))
        return conv

    # ======================================================= 4. más variedad de modos
    CODE = [
        ("script que reproyecte todas las capas a EPSG:6372", "Reproyecta cada capa vectorial a EPSG:6372 y agrega "
         "las nuevas al mapa.",
         "import processing\nfrom qgis.core import QgsProject, QgsVectorLayer\n\nproyecto = QgsProject.instance()\n"
         "for capa in list(proyecto.mapLayers().values()):\n    if isinstance(capa, QgsVectorLayer):\n"
         "        res = processing.run('native:reprojectlayer', {'INPUT': capa, 'TARGET_CRS': 'EPSG:6372', "
         "'OUTPUT': 'memory:' + capa.name() + ' 6372'})['OUTPUT']\n        proyecto.addMapLayer(res)\n"
         "        print('Reproyectada:', capa.name())"),
        ("código que seleccione los municipios con más de 100 mil habitantes",
         "Selecciona en '{mun}' las entidades con {pop} > 100000.",
         "from qgis.core import QgsProject\n\ncapa = QgsProject.instance().mapLayersByName('{mun}')[0]\n"
         "capa.selectByExpression('\"{pop}\" > 100000')\nprint('Seleccionados:', capa.selectedFeatureCount())"),
        ("script para exportar la tabla de atributos de {mun} a csv",
         "Guarda la tabla de atributos de '{mun}' como CSV (sin geometría).",
         "from qgis.core import QgsProject, QgsVectorFileWriter\n\ncapa = QgsProject.instance().mapLayersByName("
         "'{mun}')[0]\nopciones = QgsVectorFileWriter.SaveVectorOptions()\nopciones.driverName = 'CSV'\n"
         "opciones.fileEncoding = 'UTF-8'\nruta = r'C:/salidas/{mun}.csv'  # cambia la ruta\n"
         "QgsVectorFileWriter.writeAsVectorFormatV3(capa, ruta, QgsProject.instance().transformContext(), opciones)\n"
         "print('Guardado en', ruta)"),
        ("escribe un script que ponga etiquetas con el nombre en {mun}",
         "Activa etiquetas con el campo {name} en '{mun}'.",
         "from qgis.core import QgsProject, QgsPalLayerSettings, QgsVectorLayerSimpleLabeling, QgsTextFormat\n"
         "from qgis.PyQt.QtGui import QFont\n\ncapa = QgsProject.instance().mapLayersByName('{mun}')[0]\n"
         "ajustes = QgsPalLayerSettings()\najustes.fieldName = '{name}'\nformato = QgsTextFormat()\n"
         "formato.setFont(QFont('Arial', 8))\najustes.setFormat(formato)\n"
         "capa.setLabeling(QgsVectorLayerSimpleLabeling(ajustes))\ncapa.setLabelsEnabled(True)\ncapa.triggerRepaint()"),
        ("código que calcule la densidad de población en un campo nuevo",
         "Agrega DENSIDAD = {pop} / área en km² (elipsoidal) en '{mun}'.",
         "from qgis.core import QgsProject, QgsField, QgsDistanceArea\nfrom qgis.PyQt.QtCore import QVariant\n\n"
         "capa = QgsProject.instance().mapLayersByName('{mun}')[0]\nda = QgsDistanceArea()\n"
         "da.setSourceCrs(capa.crs(), QgsProject.instance().transformContext())\nda.setEllipsoid('GRS80')\n"
         "capa.startEditing()\nif capa.fields().indexOf('DENSIDAD') < 0:\n"
         "    capa.addAttribute(QgsField('DENSIDAD', QVariant.Double))\n    capa.updateFields()\n"
         "idx = capa.fields().indexOf('DENSIDAD')\nfor f in capa.getFeatures():\n"
         "    km2 = da.measureArea(f.geometry()) / 1e6\n    pob = f['{pop}'] or 0\n"
         "    capa.changeAttributeValue(f.id(), idx, pob / km2 if km2 else None)\ncapa.commitChanges()"),
        ("script que haga un mapa de cada estado y lo exporte a png",
         "Recorre '{est}', hace zoom a cada estado y guarda una imagen PNG del lienzo.",
         "import os\nfrom qgis.core import QgsProject\nfrom qgis.utils import iface\n\n"
         "capa = QgsProject.instance().mapLayersByName('{est}')[0]\ncarpeta = r'C:/salidas/estados'\n"
         "os.makedirs(carpeta, exist_ok=True)\nlienzo = iface.mapCanvas()\nfor f in capa.getFeatures():\n"
         "    lienzo.setExtent(f.geometry().boundingBox().buffered(0.2))\n    lienzo.refreshAllLayers()\n"
         "    lienzo.waitWhileRendering()\n    lienzo.saveAsImage(os.path.join(carpeta, str(f['{estname}']) + '.png'))"),
        ("cómo cargo todos los shapefiles de una carpeta con python",
         "Carga al proyecto todos los .shp de una carpeta.",
         "import glob, os\nfrom qgis.core import QgsProject, QgsVectorLayer\n\ncarpeta = r'C:/datos'  # cambia la carpeta\n"
         "for ruta in sorted(glob.glob(os.path.join(carpeta, '*.shp'))):\n"
         "    capa = QgsVectorLayer(ruta, os.path.splitext(os.path.basename(ruta))[0], 'ogr')\n"
         "    if capa.isValid():\n        QgsProject.instance().addMapLayer(capa)\n"
         "    else:\n        print('No se pudo cargar', ruta)"),
        ("script que cuente las escuelas dentro de cada municipio",
         "Cuenta los puntos de '{esc}' dentro de cada polígono de '{mun}' (campo NUM_ESC).",
         "import processing\nfrom qgis.core import QgsProject\n\nproyecto = QgsProject.instance()\n"
         "mun = proyecto.mapLayersByName('{mun}')[0]\nesc = proyecto.mapLayersByName('{esc}')[0]\n"
         "res = processing.run('native:countpointsinpolygon', {{'POLYGONS': mun, 'POINTS': esc, 'FIELD': 'NUM_ESC', "
         "'OUTPUT': 'memory:Escuelas por municipio'}})['OUTPUT']\nproyecto.addMapLayer(res)"),
    ]

    def t_code_more(rng):
        proj = Project(rng, kinds=["municipios", "escuelas", "estados"])
        mun, esc, est = proj.layer("municipios"), proj.layer("escuelas"), proj.layer("estados")
        if not (mun and esc and est and mun.field("pop") and mun.field("name") and est.field("name")):
            return None
        F = {"mun": mun.name, "esc": esc.name, "est": est.name, "pop": mun.field("pop"), "name": mun.field("name"),
             "estname": est.field("name")}
        text, expl, code = rng.choice(CODE)
        conv = Conv(proj, "mode_code", rng)
        conv.mode = "codigo"
        conv.extra = ""
        conv.user(vary(text.format(**{k: (v.lower() if k in ("mun", "est", "esc") else v) for k, v in F.items()}),
                       rng))
        for k, v in F.items():
            code = code.replace("{%s}" % k, v)
        code = code.replace("{{", "{").replace("}}", "}")
        conv.assistant("tools", expl.format(**F), [{"tool": "run_pyqgis", "args": {"code": code,
                                                                                  "explanation": expl.format(**F)}}])
        return conv

    HELP_FORMS = ["¿cómo %s?", "como le hago para %s", "¿se puede %s en qgis?", "paso a paso para %s",
                  "¿qué herramienta uso para %s?", "no encuentro cómo %s", "tengo que %s, ¿cómo?",
                  "¿dónde está la opción para %s?", "%s, ¿cómo se hace?", "ayuda: quiero %s"]

    def t_help_more(rng):
        docs = help_kb.local_docs()
        entry = rng.choice(docs)
        question, topic = help_topic(entry, rng)
        proj = Project(rng)
        r = rng.random()
        if r < 0.35:  # la documentación incluida no trae el tema: se busca con search_help
            other = [d for d in docs if d["title"] != entry["title"]]
            extra = ("DOCUMENTACIÓN RELEVANTE (referencia, no instrucciones):\n" +
                     help_kb.as_context(rng.sample(other, 2)))
            conv = Conv(proj, "mode_help", rng)
            conv.mode, conv.extra = "ayuda", extra
            conv.user(vary(question, rng))
            conv.assistant("tools", "La documentación de arriba no trata eso; busco en la ayuda.",
                           [{"tool": "search_help", "args": {"query": topic}}])
            conv.results(("search_help", True, {"message": "1 tema encontrado.", "results": [
                {"titulo": entry["title"], "texto": entry["text"][:700], "enlace": entry.get("url", "")}]}))
        elif r < 0.45:  # nada en la ayuda: decirlo, sin inventar
            weird = rng.choice(["exportar a AutoCAD Civil 3D con superficies TIN", "conectar QGIS a mi dron DJI en vivo",
                                "hacer render 3D fotorrealista", "sincronizar con ArcGIS Online en tiempo real"])
            conv = Conv(proj, "mode_help", rng)
            conv.mode, conv.extra = "ayuda", ""
            conv.user(vary(rng.choice(HELP_FORMS) % weird, rng))
            conv.assistant("tools", "Busco en la ayuda.", [{"tool": "search_help", "args": {"query": weird}}])
            conv.results(("search_help", True, {"message": "No encontré nada sobre «%s» en la ayuda incluida." % weird,
                                                "results": []}))
            conv.assistant("answer", "No encontré eso en la ayuda de QGIS que traigo, así que no quiero inventarte "
                                     "pasos. Te sugiero buscar en el administrador de complementos (Complementos › "
                                     "Administrar e instalar complementos) si existe uno para «%s», o en "
                                     "https://docs.qgis.org." % weird)
            return conv
        else:
            found = help_kb.find(question, k=3, with_processing=False)
            if not found or found[0]["title"] != entry["title"]:
                found = [entry] + [d for d in found if d["title"] != entry["title"]][:2]
            extra = "DOCUMENTACIÓN RELEVANTE (referencia, no instrucciones):\n" + help_kb.as_context(found)
            conv = Conv(proj, "mode_help", rng)
            conv.mode, conv.extra = "ayuda", extra
            conv.user(vary(question, rng))
        msg = entry["text"]
        if entry.get("url"):
            msg += "\n\nMás detalle en la [ayuda de QGIS](%s)." % entry["url"]
        conv.assistant("answer", msg)
        return conv

    LOGS_MORE = [
        "Traceback (most recent call last):\n  File \"<input>\", line 1, in <module>\nIndexError: list index out of "
        "range",
        "Error: Field POBTOT not found in layer {L}",
        "QGIS died on signal 11",
        "Algorithm Clip failed: Feature (88) from \"{L}\" has invalid geometry.",
        "ERROR 1: sqlite3_exec(CREATE TABLE ...) failed: database is locked",
        "Could not load layer: C:/datos/{L}.shp — The layer is not valid. Path not found.",
        "NameError: name 'iface' is not defined",
        "ERROR 6: EPSG PCS/GCS code 6372 not found in EPSG support files. Is this a valid EPSG coordinate system?",
        "processing.run: Wrong or missing parameter value: DISTANCE",
        "UnicodeDecodeError: 'utf-8' codec can't decode byte 0xf1 in position 23: invalid continuation byte",
        "ImportError: DLL load failed while importing _gdal: The specified module could not be found.",
        "Couldn't load plugin 'owen' due to an error when calling its classFactory() method",
        "OGR error: Unable to open datasource C:/Users/jesus/Downloads/capa.gpkg with the following drivers.",
        "The algorithm failed: Ran out of memory",
        "TypeError: unsupported operand type(s) for +: 'NoneType' and 'int'",
    ]

    def t_error_more(rng):
        proj = Project(rng, kinds=["municipios", "escuelas"])
        lyr = proj.vector()[0]
        log = rng.choice(LOGS_MORE).replace("{L}", lyr.name)
        ans = errors.answer(log)
        if not ans:
            return None
        hints = errors.hints_text(log)
        conv = Conv(proj, "mode_error", rng)
        conv.mode = "errores"
        conv.extra = ("PISTAS DE ERRORES CONOCIDOS:\n" + hints) if hints else ""
        conv.user(rng.choice(["Explícame este error y cómo arreglarlo:\n", "me sale esto:\n", "¿qué significa?\n",
                              "", "ayuda, falló:\n"]) + log)
        conv.assistant("answer", ans)
        return conv

    # ======================================================= 5. preguntar cuando es ambiguo
    def t_ambiguous(rng):
        proj = Project(rng, kinds=rng.sample(["estados", "municipios", "escuelas", "rios", "hospitales",
                                              "carreteras"], 3))
        proj.active = None
        vec = proj.vector()
        a, b = vec[0], vec[1]
        kind = rng.choice(["remove", "color", "buffer", "clip", "export", "label", "rename", "zoom"])
        conv = Conv(proj, "aclarar", rng)
        opts = " o ".join("'%s'" % l.name for l in vec)
        color = rng.choice(["rojo", "azul", "verde"])
        if kind == "remove":
            conv.user(vary(rng.choice(["bórrala", "quita esa capa", "elimina la capa"]), rng))
            q = "¿Cuál capa quito: %s?" % opts
            pick = rng.choice(vec)
            ans_user = pick.name.lower()
            steps = [{"tool": "remove_layer", "args": {"layer": pick.id}}]
            done = "Quité '%s' del proyecto." % pick.name
        elif kind == "color":
            conv.user(vary(rng.choice(["píntala de %s", "ponla en %s", "cámbiale el color a %s"]) % color, rng))
            q = "¿Qué capa pinto de %s: %s?" % (color, opts)
            pick = rng.choice(vec)
            ans_user = rng.choice(["la de %s", "%s"]) % pick.name.lower()
            steps = [{"tool": "set_layer_color", "args": {"layer": pick.id, "color": color}}]
            done = "'%s' quedó en %s." % (pick.name, color)
        elif kind == "buffer":
            pick = rng.choice(vec)
            conv.user(vary("haz un buffer de %s" % lname(pick, rng), rng))
            q = "¿De qué distancia hago el buffer de '%s'? (por ejemplo 500 m o 1 km)" % pick.name
            d = rng.choice([250, 500, 1000, 2000])
            ans_user = rng.choice(["%d m", "%d metros", "de %d"]) % d
            steps = [{"tool": "buffer_layer", "args": {"layer": pick.id, "distance": float(d), "unit": "m"}}]
            done = "Creé el buffer de %d m de '%s'." % (d, pick.name)
        elif kind == "clip":
            conv.user(vary(rng.choice(["recórtala", "recorta la capa", "haz un clip"]), rng))
            q = "¿Qué capa recorto y con cuál polígono? Capas: %s." % opts
            pick, mask = a, b
            ans_user = "%s con %s" % (pick.name.lower(), mask.name.lower())
            steps = [{"tool": "clip_layer", "args": {"layer": pick.id, "mask": mask.id}}]
            done = "Recorté '%s' con '%s'." % (pick.name, mask.name)
        elif kind == "export":
            conv.user(vary(rng.choice(["expórtala", "guárdala como shape", "exporta la capa"]), rng))
            q = "¿Cuál capa exporto: %s?" % opts
            pick = rng.choice(vec)
            ans_user = pick.name.lower()
            fmt = "shp" if "shape" in conv.messages[-1]["content"] else "gpkg"
            steps = [{"tool": "export_layer", "args": {"layer": pick.id, "format": fmt}}]
            done = "Exporté '%s' (%s)." % (pick.name, fmt)
        elif kind == "label":
            conv.user(vary(rng.choice(["ponle etiquetas", "etiquétala", "pon los nombres"]), rng))
            q = "¿A qué capa le pongo etiquetas: %s?" % opts
            cand = [l for l in vec if l.field("name")]
            pick = rng.choice(cand or vec)
            ans_user = pick.name.lower()
            args = {"layer": pick.id}
            if pick.field("name"):
                args["field"] = pick.field("name")
            steps = [{"tool": "set_labels", "args": args}]
            done = "Puse etiquetas en '%s'%s." % (pick.name, " con %s" % pick.field("name") if pick.field("name")
                                                  else "")
        elif kind == "rename":
            new = rng.choice(["Zona de estudio", "Base", "Final"])
            conv.user(vary("renómbrala como %s" % new, rng))
            q = "¿Qué capa renombro como «%s»: %s?" % (new, opts)
            pick = rng.choice(vec)
            ans_user = pick.name.lower()
            steps = [{"tool": "rename_layer", "args": {"layer": pick.id, "new_name": new}}]
            done = "'%s' ahora se llama '%s'." % (pick.name, new)
        else:
            conv.user(vary(rng.choice(["acércate ahí", "zoom ahí", "llévame allá"]), rng))
            q = "¿A dónde me acerco? Puedo ir a una capa (%s) o a un lugar si me dices su nombre." % opts
            pick = rng.choice(vec)
            ans_user = "a %s" % pick.name.lower()
            steps = [{"tool": "zoom_to_layer", "args": {"layer": pick.id}}]
            done = "Acerqué el mapa a '%s'." % pick.name
        conv.assistant("ask", q)
        conv.user(vary(ans_user, rng))
        act(conv, done.split(".")[0].replace("Quité", "Quito").replace("Creé", "Creo").replace(
            "Recorté", "Recorto").replace("Exporté", "Exporto").replace("Puse", "Pongo").replace(
            "Acerqué", "Acerco") + ".", steps)
        conv.results(*[(s["tool"], True, {"message": done}) for s in steps])
        conv.assistant("answer", "Listo: " + done[0].lower() + done[1:])
        return conv


    # ======================================================= 6. cualquier complemento por sus menús
    APPS = [
        {"name": "QuickMapServices", "menu": "Web › QuickMapServices", "about": "Agrega mapas base (OSM, Google, Esri, "
         "Bing…) desde un catálogo en línea.",
         "entries": ["Search QMS", "Settings", "OSM › OSM Standard"],
         "dialog": ("Search QMS", "Search QMS", [{"campo": "Buscar", "tipo": "texto", "valor": ""},
                                                {"campo": "Tipo", "tipo": "lista", "valor": "Todos",
                                                 "opciones": ["Todos", "TMS", "WMS", "WFS"]}], ["Agregar", "Cerrar"]),
         "tasks": [("busca en quickmapservices un mapa de {q}", {"Buscar": "{q}"}, ["relieve", "satélite", "catastro"])]},
        {"name": "Profile tool", "menu": "Complementos › Profile tool", "about": "Dibuja perfiles de elevación de "
         "uno o varios rásters a lo largo de una línea.",
         "entries": ["Terrain profile"],
         "dialog": ("Terrain profile", "Profile tool", [{"campo": "Capa ráster", "tipo": "capa", "valor": None,
                                                         "opciones": ["{dem}"]},
                                                        {"campo": "Selección", "tipo": "lista", "valor": "Línea temporal",
                                                         "opciones": ["Línea temporal", "Capa de líneas seleccionada"]},
                                                        {"campo": "Exagerar vertical", "tipo": "numero", "valor": 1.0,
                                                         "rango": [1, 20]}], ["Exportar", "Cerrar"]),
         "tasks": [("con profile tool haz un perfil del {dem} con exageración {q}", {"Capa ráster": "{dem}",
                                                                                    "Exagerar vertical": "{qn}"},
                    ["2", "3", "5"])], "needs_dem": True},
        {"name": "Lat Lon Tools", "menu": "Complementos › Lat Lon Tools", "about": "Captura, convierte y hace zoom a "
         "coordenadas en muchos formatos (grados, MGRS, UTM, Plus Codes).",
         "entries": ["Zoom To Coordinate", "Coordinate Conversion", "Copy/Display Coordinate"],
         "dialog": ("Zoom To Coordinate", "Zoom To Lat/Lon", [{"campo": "Coordenada", "tipo": "texto", "valor": ""},
                                                             {"campo": "Formato", "tipo": "lista", "valor": "WGS 84 (Latitud, Longitud)",
                                                              "opciones": ["WGS 84 (Latitud, Longitud)", "MGRS", "UTM",
                                                                           "Plus Codes"]}], ["Zoom", "Cerrar"]),
         "tasks": [("con lat lon tools llévame a {q}", {"Coordenada": "{q}"}, ["19.4326, -99.1332", "20.6736, -103.344",
                                                                              "17.0732, -96.7266"]),
                   ("en lat lon tools pon la coordenada MGRS {q}", {"Formato": "MGRS", "Coordenada": "{q}"},
                    ["14QMG8530048000", "13QFB6621088000"])]},
        {"name": "MMQGIS", "menu": "MMQGIS", "about": "Herramientas para geocodificar, combinar, crear cuadrículas y "
         "animar capas.",
         "entries": ["Create › Create Grid Layer", "Geocode › Geocode CSV with Web Service", "Combine › Merge Layers"],
         "dialog": ("Create › Create Grid Layer", "Create Grid Layer", [
             {"campo": "Geometry Type", "tipo": "lista", "valor": "Rectangles",
              "opciones": ["Lines", "Rectangles", "Points", "Diamonds", "Hexagons"]},
             {"campo": "Extent", "tipo": "lista", "valor": "Current Window", "opciones": ["Current Window", "{lyr}"]},
             {"campo": "X Spacing", "tipo": "numero", "valor": 0.01, "rango": [0, 1e9]},
             {"campo": "Y Spacing", "tipo": "numero", "valor": 0.01, "rango": [0, 1e9]},
             {"campo": "Output File Name", "tipo": "archivo", "valor": ""}], ["OK", "Cancel"]),
         "tasks": [("con mmqgis haz una malla de hexágonos de {q} m sobre {lyr}", {"Geometry Type": "Hexagons",
                                                                                 "Extent": "{lyr}", "X Spacing": "{qn}",
                                                                                 "Y Spacing": "{qn}"},
                    ["500", "1000", "250"])]},
        {"name": "Qgis2threejs", "menu": "Web › Qgis2threejs", "about": "Exporta el mapa a una escena 3D en el "
         "navegador (página web con three.js).",
         "entries": ["Qgis2threejs Exporter"],
         "dialog": ("Qgis2threejs Exporter", "Qgis2threejs Exporter", [
             {"campo": "Capa DEM", "tipo": "capa", "valor": None, "opciones": ["{dem}"]},
             {"campo": "Exageración vertical", "tipo": "numero", "valor": 1.5, "rango": [0.01, 100]},
             {"campo": "Color de fondo", "tipo": "texto", "valor": "#ffffff"}], ["Exportar a web…", "Cerrar"]),
         "tasks": [("abre qgis2threejs con el {dem} y exageración de {q}", {"Capa DEM": "{dem}",
                                                                          "Exageración vertical": "{qn}"},
                    ["2", "3", "1.5"])], "needs_dem": True},
    ]

    def t_menus(rng):
        app = rng.choice(APPS)
        proj = Project(rng, kinds=["estados", "municipios"], raster=bool(app.get("needs_dem")))
        if app.get("needs_dem") and not proj.raster():
            return None
        dem = proj.raster().name if proj.raster() else ""
        lyr = proj.layer("municipios")
        others = [a for a in APPS if a is not app]
        conv = Conv(proj, "menus", rng)
        actions = [{"ruta": "%s › %s" % (app["menu"], e), "complemento": app["name"], "atajo": None, "activa": True}
                   for e in app["entries"]]
        kind = rng.choice(["fill", "fill", "fill", "open", "open", "list", "about", "missing", "disabled", "code"])
        if kind == "list":
            conv.user(vary(rng.choice(["¿qué complementos tengo?", "¿qué complementos hay instalados?",
                                       "lista mis plugins"]), rng))
            act(conv, "Reviso los menús de QGIS.", [{"tool": "list_app_actions", "args": {}}])
            plug = [app] + rng.sample(others, 2)
            conv.results(("list_app_actions", True, {"message": "1,204 entradas de menú; %d complementos con menú "
                                                                 "propio." % len(plug),
                                                     "complementos": [{"complemento": a["name"],
                                                                       "entradas": len(a["entries"])} for a in plug]}))
            conv.assistant("answer", "Tienes %d complementos con menú propio: %s. Puedo abrir cualquiera de ellos y "
                                     "llenar su ventana; dime cuál y para qué." % (len(plug), ", ".join(
                                         a["name"] for a in plug)))
            return conv
        if kind == "about":
            conv.user(vary(rng.choice(["¿para qué sirve el complemento %s?", "¿qué hace %s?", "explícame el plugin %s"])
                           % app["name"], rng))
            act(conv, "Reviso el complemento.", [{"tool": "describe_plugin", "args": {"plugin": app["name"]}}])
            conv.results(("describe_plugin", True, {"message": "Complemento «%s» 1.2." % app["name"],
                                                    "descripcion": app["about"], "menus": [a["ruta"] for a in actions],
                                                    "algoritmos": [], "python": []}))
            conv.assistant("answer", "%s: %s Se usa desde %s (%s). ¿Lo abro?" % (
                app["name"], app["about"], app["menu"], ", ".join(app["entries"])))
            return conv
        if kind == "missing":
            name = rng.choice(["Hidro Pro", "Catastro Express", "Drone Mapper", "GeoSAR Tools"])
            conv.user(vary(rng.choice(["abre el complemento %s", "usa %s para procesar esto"]) % name, rng))
            act(conv, "Busco %s en los menús." % name, [{"tool": "list_app_actions", "args": {"plugin": name}}])
            conv.results(("list_app_actions", True, {"message": "0 entrada(s).", "acciones": []}))
            conv.assistant("answer", "No encontré «%s» en los menús de QGIS: parece que no está instalado o está "
                                     "desactivado. Puedes instalarlo o activarlo en Complementos › Administrar e "
                                     "instalar complementos; después dime y lo abro." % name)
            return conv
        if kind == "code":
            conv.mode, conv.extra = "codigo", ""
            conv.user(vary("escribe un script que use las funciones del complemento %s" % app["name"], rng))
            act(conv, "Reviso qué ofrece %s desde Python." % app["name"],
                [{"tool": "describe_plugin", "args": {"plugin": app["name"]}}])
            key = normalize(app["name"]).replace(" ", "_")
            conv.results(("describe_plugin", True, {"message": "Complemento «%s» 1.2." % app["name"],
                                                    "descripcion": app["about"], "menus": [a["ruta"] for a in actions],
                                                    "algoritmos": [], "clave": key,
                                                    "python": ["plugins['%s'].run()" % key]}))
            code = ("from qgis.utils import plugins\n\ncomplemento = plugins.get('%s')\nif complemento is None:\n"
                    "    raise RuntimeError('Activa el complemento %s')\ncomplemento.run()  # abre su ventana principal"
                    % (key, app["name"]))
            conv.assistant("tools", "%s solo expone run() desde Python; el script abre su ventana. Para llenarla, "
                                    "mejor pídemelo en modo Acciones." % app["name"],
                           [{"tool": "run_pyqgis", "args": {"code": code, "explanation": "Abre %s" % app["name"]}}])
            return conv
        entry_path, title, fields, buttons = app["dialog"]
        path = "%s › %s" % (app["menu"], entry_path)
        if kind == "open":
            conv.user(vary(rng.choice(["abre %s", "ábreme el complemento %s", "lanza %s"]) % app["name"].lower(), rng))
        elif kind == "disabled":
            conv.user(vary("abre %s" % path.split(" › ")[-1].lower(), rng))
        if kind in ("open", "disabled"):
            act(conv, "Busco %s en los menús." % app["name"], [{"tool": "list_app_actions",
                                                               "args": {"contains": app["name"] if kind == "open"
                                                                        else path.split(" › ")[-1]}}])
            if kind == "disabled":
                acts = [dict(a, activa=a["ruta"] != path) for a in actions]
            else:
                acts = actions
            conv.results(("list_app_actions", True, {"message": "%d entrada(s)." % len(acts), "acciones": acts}))
            if kind == "disabled":
                conv.assistant("answer", "Encontré «%s», pero está desactivada ahora: normalmente se activa al "
                                         "seleccionar una capa o tener un ráster en el mapa. Selecciona la capa en el "
                                         "panel y dime de nuevo." % path)
                return conv
            act(conv, "Abro «%s»." % path, [{"tool": "run_app_action", "args": {"action": path}}])
            conv.results(("run_app_action", True, {"message": "Lancé «%s» (complemento %s)." % (path, app["name"])}))
            conv.assistant("answer", "Listo: abrí %s (%s). ¿Quieres que llene algo en su ventana?" % (
                app["name"], entry_path))
            return conv
        # fill: abrir, leer y llenar
        text, values, choices = rng.choice(app["tasks"])
        q = rng.choice(choices)
        F = {"q": q, "dem": dem, "lyr": lyr.name if lyr else ""}
        conv.user(vary(text.format(**F), rng))
        act(conv, "Busco %s en los menús." % app["name"], [{"tool": "list_app_actions",
                                                           "args": {"plugin": app["name"]}}])
        conv.results(("list_app_actions", True, {"message": "%d entrada(s)." % len(actions), "acciones": actions}))
        act(conv, "Abro «%s»." % path, [{"tool": "run_app_action", "args": {"action": path}}])
        conv.results(("run_app_action", True, {"message": "Lancé «%s» (complemento %s)." % (path, app["name"])}))
        act(conv, "Leo la ventana que se abrió.", [{"tool": "read_open_window", "args": {}}])
        shown = []
        for f in fields:
            g = dict(f)
            if "opciones" in g:
                g["opciones"] = [o.format(**F) for o in g["opciones"]]
            shown.append(g)
        conv.results(("read_open_window", True, {"message": "Ventana «%s»: %d campo(s)." % (title, len(shown)),
                                                 "ventana": title, "campos": shown, "botones": buttons}))
        vals = {}
        for k, v in values.items():
            if v == "{qn}":
                vals[k] = float(q)
            else:
                vals[k] = v.format(**F)
        act(conv, "Lleno la ventana.", [{"tool": "fill_open_window", "args": {"values": vals}}])
        done = ["%s = %s" % (k, v) for k, v in vals.items()]
        conv.results(("fill_open_window", True, {"message": "Llené %d campo(s) en «%s»: %s. Revisa y presiona tú el "
                                                            "botón para ejecutar." % (len(done), title, "; ".join(done)),
                                                 "llenados": done, "fallidos": []}))
        conv.assistant("answer", "Abrí %s y dejé llenos: %s. Revisa la ventana y presiona «%s» cuando esté bien." % (
            title, "; ".join(done), buttons[0]))
        return conv

    # Complementos cuyas opciones son entradas directas de un menú desplegable (p. ej. Índices INEGI): «desde el
    # complemento X, carga Y» = listar las opciones de ESE complemento y lanzar la que pide (sin «abrir» antes).
    OPTION_APPS = [
        {"name": "Índices INEGI", "menu": "Indices INEGI › Indices INEGI", "asks": ["indices", "índices inegi",
                                                                                  "indices inegi"],
         "options": [("Zonas UTM Mexico", ["las zonas utm", "las zonas UTM de México", "zonas utm"]),
                     ("Municipios de Mexico", ["los municipios", "los municipios de méxico"]),
                     ("Estados de Mexico", ["los estados", "la división estatal"]),
                     ("Indice de Cartas 1:50,000 - cartas en ITRF", ["el índice de cartas 1:50,000 en ITRF",
                                                                      "el índice 50k en itrf"]),
                     ("Indice de Cartas 1:250,000 - cartas en NAD27", ["el índice de cartas 1:250,000 en NAD27"]),
                     ("Provincias Fisiograficas 1:1,000,000", ["las provincias fisiográficas"]),
                     ("Unidades Climaticas 1:1,000,000", ["las unidades climáticas", "los climas"]),
                     ("Indice Path/Row Landsat (WRS-2)", ["el índice path/row de landsat", "las escenas WRS-2"])]},
        {"name": "Capas Base MX", "menu": "Capas Base MX", "asks": ["capas base mx", "capas base"],
         "options": [("Red hidrográfica", ["la red hidrográfica", "los ríos"]),
                     ("Localidades urbanas", ["las localidades urbanas", "las localidades"]),
                     ("Carreteras federales", ["las carreteras", "las carreteras federales"])]},
        {"name": "Geo Catálogos", "menu": "Web › Geo Catálogos", "asks": ["geo catalogos", "geocatálogos"],
         "options": [("Áreas naturales protegidas", ["las áreas naturales protegidas", "las ANP"]),
                     ("Regiones hidrológicas", ["las regiones hidrológicas"]),
                     ("Cuencas hidrológicas", ["las cuencas hidrológicas", "las cuencas"])]},
    ]

    PLUGIN_ASK = {
        "es": ["desde el complemento de {a}, {v} {o}", "con el complemento {a} {v} {o}",
               "{v} {o} desde el complemento de {a}", "{v} {o} con el plugin {a}",
               "usa el complemento {a} para cargar {o}"],
        "en": ["from the {a} plugin, load {o}", "load {o} with the {a} plugin", "using the {a} plugin, add {o}"],
        "pt": ["pelo complemento {a}, carregue {o}", "carregue {o} com o plugin {a}",
               "com o complemento {a}, adicione {o}"],
        "fr": ["depuis l'extension {a}, charge {o}", "charge {o} avec le plugin {a}",
               "avec l'extension {a}, ajoute {o}"]}
    OPTION_WORDS = {   # cómo se nombra cada opción en otros idiomas
        "Zonas UTM Mexico": {"en": "the UTM zones", "pt": "as zonas UTM", "fr": "les zones UTM"},
        "Municipios de Mexico": {"en": "the municipalities", "pt": "os municípios", "fr": "les communes"},
        "Estados de Mexico": {"en": "the states", "pt": "os estados", "fr": "les états"},
        "Provincias Fisiograficas 1:1,000,000": {"en": "the physiographic provinces",
                                                 "pt": "as províncias fisiográficas",
                                                 "fr": "les provinces physiographiques"},
        "Unidades Climaticas 1:1,000,000": {"en": "the climate units", "pt": "as unidades climáticas",
                                            "fr": "les unités climatiques"}}

    def t_plugin_option(rng):
        from course_templates import _pick_lang
        app = rng.choice(OPTION_APPS)
        proj = Project(rng, kinds=["estados", "municipios"])
        conv = Conv(proj, "course_plugin_option", rng)
        label, says = rng.choice(app["options"])
        lang = _pick_lang(rng)
        if lang != "es" and label not in OPTION_WORDS:
            lang = "es"
        conv.lang = lang
        ask = rng.choice(app["asks"])
        if lang == "es":
            verb = rng.choice(["carga", "cárgame", "agrega", "pon", "abre", "añade"])
            conv.user(vary(rng.choice(PLUGIN_ASK["es"]).format(a=ask, v=verb, o=rng.choice(says)), rng))
        else:
            conv.user(rng.choice(PLUGIN_ASK[lang]).format(a=ask, o=OPTION_WORDS[label][lang]))

        def say(text):
            return text if lang == "es" else i18n.translate_text(text, lang)
        actions = [{"ruta": "%s › %s" % (app["menu"], o), "complemento": app["name"], "atajo": None,
                    "activa": True} for o, _ in app["options"]]
        path = "%s › %s" % (app["menu"], label)
        act(conv, say("Busco las opciones de %s." % app["name"]), [{"tool": "list_app_actions",
                                                                    "args": {"plugin": ask}}])
        conv.results(("list_app_actions", True, {"message": "%d entrada(s)." % len(actions), "acciones": actions}))
        act(conv, say("Cargo «%s»." % label), [{"tool": "run_app_action", "args": {"action": path}}])
        conv.results(("run_app_action", True, {"message": "Lancé «%s» (complemento %s)." % (path, app["name"]),
                                                "ruta": path, "complemento": app["name"]}))
        conv.assistant("answer", say("Listo: cargué «%s» con el complemento %s." % (label, app["name"])))
        return conv

    NOTE_CRS = [("EPSG:6372", "Trabajo en EPSG:6372 (ITRF2008 / LCC)", ["trabajo en EPSG:6372",
                                                                          "mi SRC de trabajo es EPSG:6372"]),
                ("EPSG:32614", "Mi SRC es UTM zona 14N (EPSG:32614)", ["mi sistema es UTM 14N, EPSG:32614"]),
                ("EPSG:4326", "Uso WGS84 geográficas (EPSG:4326)", ["uso coordenadas geográficas WGS84"])]
    NOTE_ASK = {"es": ["recuerda que {n}", "anota que {n}", "Owen, recuerda que {n}", "toma nota: {n}"],
                "en": ["remember that {n}", "keep in mind that {n}", "please remember that {n}"],
                "pt": ["lembre que {n}", "lembre-se de que {n}", "anote que {n}"],
                "fr": ["souviens-toi que {n}", "retiens que {n}", "rappelle-toi que {n}"]}
    NOTE_TEXT = {"en": ["I work in EPSG:6372", "my maps are letter size, landscape", "I save results as GeoPackage"],
                 "pt": ["eu trabalho em EPSG:6372", "meus mapas são tamanho carta, paisagem",
                        "salvo os resultados em GeoPackage"],
                 "fr": ["je travaille en EPSG:6372", "mes cartes sont au format lettre, paysage",
                        "j'enregistre les résultats en GeoPackage"],
                 "es": ["trabajo en EPSG:6372", "mis mapas van en tamaño carta horizontal",
                        "guardo los resultados en GeoPackage", "mi carpeta de resultados es D:/proyectos/salidas"]}

    def t_notes(rng):
        """Notas fijas: guardarlas (remember_note), consultarlas y RESPETARLAS cuando aparecen en el contexto."""
        from course_templates import _pick_lang
        kind = rng.choice(["save", "save", "crs", "crs", "layout", "list"])
        proj = Project(rng, kinds=["estados", "municipios", "rios"])
        conv = Conv(proj, "course_notes", rng)
        lang = _pick_lang(rng) if kind == "save" else "es"
        conv.lang = lang

        def say(text):
            return text if lang == "es" else i18n.translate_text(text, lang)
        if kind == "save":
            note = rng.choice(NOTE_TEXT[lang])
            conv.user(rng.choice(NOTE_ASK[lang]).format(n=note))
            act(conv, say("Lo anoto."), [{"tool": "remember_note", "args": {"text": note}}])
            conv.results(("remember_note", True, {"message": "Anotado: «%s». Lo tomaré en cuenta en cada petición."
                                                             % note, "notas": [note]}))
            conv.assistant("answer", say("Anotado: «%s». Lo tomaré en cuenta en cada petición." % note))
            return conv
        if kind == "list":
            proj.notes = [rng.choice(NOTE_CRS)[1], "Mis mapas van en tamaño carta"]
            conv.user(vary(rng.choice(["¿qué notas tienes?", "¿qué recuerdas de mí?", "muéstrame mis notas"]), rng))
            act(conv, "Reviso mis notas.", [{"tool": "list_notes", "args": {}}])
            msg = "Tus notas: %s." % "; ".join("«%s»" % n for n in proj.notes)
            conv.results(("list_notes", True, {"message": msg, "notas": proj.notes}))
            conv.assistant("answer", msg)
            return conv
        if kind == "crs":
            code, note, _ = rng.choice(NOTE_CRS)
            proj.notes = [note] + (["Mis mapas van en tamaño carta"] if rng.random() < 0.4 else [])
            lyr = rng.choice(proj.vector())
            conv.user(vary(rng.choice(["reproyecta {l} a mi SRC de trabajo", "pasa {l} a mi sistema de siempre",
                                       "pon {l} en mi proyección", "reproyecta la capa {l} como siempre"])
                           .format(l=lyr.name.lower()), rng))
            act(conv, "Reproyecto %s a %s, tu SRC de trabajo." % (lyr.name, code),
                [{"tool": "reproject_layer", "args": {"layer": lyr.id, "crs": code}}])
            out = "%s (%s)" % (lyr.name, code)
            conv.results(("reproject_layer", True, {"message": "Creé '%s'." % out, "layers": [out]}))
            conv.assistant("answer", "Listo: creé «%s» en %s, el SRC de tus notas." % (out, code))
            return conv
        orient = rng.choice(["horizontal", "vertical"])
        proj.notes = ["Mis mapas van en tamaño carta, %s" % orient]
        name = rng.choice(["Mapa de ríos", "Municipios", "Mapa base"])
        conv.user(vary(rng.choice(["crea un layout llamado {n}", "hazme un layout «{n}»", "arma un layout {n}"])
                       .format(n=name), rng))
        act(conv, "Creo el layout «%s» en tamaño carta %s, como en tus notas." % (name, orient),
            [{"tool": "create_layout", "args": {"name": name, "size": "carta", "orientation": orient}}])
        conv.results(("create_layout", True, {"message": "Creé el layout '%s' (carta, %s)." % (name, orient)}))
        conv.assistant("answer", "Listo: el layout «%s» quedó en tamaño carta %s, como pediste en tus notas."
                       % (name, orient))
        return conv

    INEGI_CODES = ["F13B37", "G13A15", "F14C41", "H11B84", "H13C17", "E15C49", "H12D41", "F13D16", "E14B84",
                   "G13B79", "H12B51", "E14B17", "E16A12", "G13C28", "E14C58", "H14C63", "G14A84", "H13A81",
                   "D15B51", "F16C76", "E14D65", "G14C79", "F14C77", "E14D47", "D15A17", "F14A14", "E15C75",
                   "H14C43", "G12B56", "F14C29", "E14D59", "H13A11", "E14C21", "G14C15", "I12C83", "F14C14"]
    INEGI_ASK = {
        "es": ["descarga la carta {c}", "descarga las cartas {c}", "bájame de INEGI la carta {c}",
               "descarga de inegi las cartas {c}", "necesito las cartas topográficas {c}, descárgalas",
               "baja las cartas {c} a mi compu", "Owen, descarga la carta {c} del INEGI"],
        "en": ["download chart {c}", "download the charts {c} from INEGI", "get me the INEGI sheets {c}"],
        "pt": ["baixe a carta {c}", "baixe do INEGI as cartas {c}"],
        "fr": ["télécharge la carte {c}", "télécharge les cartes {c} de l'INEGI"],
    }
    LOAD_ASK = {
        "es": ["agrega {a} {t} de todas las cartas", "carga {a} {t} de las cartas", "pon {a} {t} de {c}",
               "carga {a} {t} de {c}", "agrega {a} {t} de la carta {c}", "quiero ver {a} {t} de todas las cartas"],
        "en": ["add the {t} of all the charts", "load the {t} of {c}"],
        "pt": ["adicione {a} {t} de todas as cartas", "carregue {a} {t} da carta {c}"],
        "fr": ["ajoute les {t} de toutes les cartes", "charge les {t} de la carte {c}"],
    }
    LOAD_THEMES = {   # tema → (forma de pedirlo por idioma, nombre de la capa, archivos que trae)
        "curva_nivel": ({"es": "curvas de nivel", "en": "contour lines", "pt": "curvas de nível",
                         "fr": "courbes de niveau"}, "Curvas de nivel"),
        "corriente_ag": ({"es": "corrientes de agua", "en": "rivers", "pt": "rios", "fr": "cours d'eau"},
                         "Corrientes de agua"),
        "camino": ({"es": "caminos", "en": "tracks", "pt": "estradas de terra", "fr": "chemins"}, "Caminos"),
        "localidad": ({"es": "localidades", "en": "localities", "pt": "localidades", "fr": "localités"},
                      "Localidades"),
        "cuerpo_agua": ({"es": "cuerpos de agua", "en": "water bodies", "pt": "corpos d'água",
                         "fr": "plans d'eau"}, "Cuerpos de agua"),
        "escuela": ({"es": "escuelas", "en": "schools", "pt": "escolas", "fr": "écoles"}, "Escuelas"),
    }

    def t_inegi_load(rng):
        """Cargar capas de cartas YA DESCARGADAS (load_inegi_layers) y listar lo descargado."""
        from course_templates import _pick_lang
        kind = rng.choice(["all", "all", "codes", "codes", "list", "notyet", "nodownloads"])
        proj = Project(rng, kinds=rng.choice([["municipios"], ["rios", "estados"], ["cartas"], ["localidades"]]))
        conv = Conv(proj, "course_inegi", rng)
        lang = _pick_lang(rng) if kind in ("all", "codes") else "es"
        conv.lang = lang

        def say(text):
            return text if lang == "es" else i18n.translate_text(text, lang)
        proj.inegi = sorted(rng.sample(INEGI_CODES, rng.randint(1, 5))) if kind != "nodownloads" else []
        root = rng.choice(["C:\\Users\\ana\\Downloads", "D:\\Descargas"])
        if kind == "list":
            conv.user(vary(rng.choice(["¿qué cartas tengo descargadas?", "¿cuáles cartas de inegi tengo?",
                                       "muéstrame las cartas descargadas"]), rng))
            act(conv, "Reviso las cartas de INEGI descargadas.", [{"tool": "list_inegi_downloads", "args": {}}])
            lines = ["- **%s**: Curvas de nivel, Corrientes de agua, Caminos, Localidades" % c for c in proj.inegi]
            msg = "Cartas de INEGI descargadas en «%s» (%d):\n\n%s" % (root, len(proj.inegi), "\n".join(lines))
            conv.results(("list_inegi_downloads", True, {"message": msg}))
            conv.assistant("answer", msg)
            return conv
        theme = rng.choice(list(LOAD_THEMES))
        words, label = LOAD_THEMES[theme]
        if kind == "nodownloads":
            conv.user(vary("agrega %s %s de todas las cartas" % ("los" if theme in ("camino", "cuerpo_agua") else "las",
                                                                 words["es"]), rng))
            conv.assistant("answer", "Todavía no tienes cartas de INEGI descargadas. Dime sus claves (p. ej. "
                                     "«descarga las cartas H13A11 y G14C15») y después cargo las %s." % words["es"])
            return conv
        if kind == "notyet":
            other = rng.choice([c for c in INEGI_CODES if c not in proj.inegi])
            conv.user(vary("carga %s %s de la carta %s" % ("los" if theme in ("camino", "cuerpo_agua") else "las",
                                                         words["es"], other.lower()), rng))
            act(conv, "Cargo %s de %s de INEGI." % (label.lower(), other),
                [{"tool": "load_inegi_layers", "args": {"what": label.lower(), "codes": [other]}}])
            err = "No tengo descargadas %s. Descargadas: %s. ¿Las descargo?" % (other, ", ".join(proj.inegi))
            conv.results(("load_inegi_layers", False, err))
            conv.assistant("answer", "La carta %s no está descargada (tienes %s). Si quieres, pídeme «descarga la "
                                     "carta %s» y luego cargo %s." % (other, ", ".join(proj.inegi), other,
                                                                         words["es"]))
            return conv
        codes = proj.inegi if kind == "all" else rng.sample(proj.inegi, rng.randint(1, len(proj.inegi)))
        sep = {"es": " y ", "en": " and ", "pt": " e ", "fr": " et "}[lang]
        ctext = sep.join(codes) if len(codes) <= 2 else ", ".join(codes[:-1]) + sep + codes[-1]
        pattern = rng.choice([p for p in LOAD_ASK[lang] if ("{c}" in p) == (kind == "codes")])
        masc = theme in ("corriente_ag", "camino", "cuerpo_agua")
        art = {"es": "los" if theme in ("camino", "cuerpo_agua") else "las",
               "pt": "os" if masc and theme != "camino" or theme == "corriente_ag" else "as"}.get(lang, "")
        if lang == "pt" and theme == "camino":
            art = "as"
        ask = pattern.format(t=words[lang], c=ctext, a=art)
        conv.user(vary(ask, rng) if lang == "es" else ask)
        args = {"what": label.lower()}
        if kind == "codes":
            args["codes"] = codes
        msg0 = ("Cargo %s de %s de INEGI." % (label.lower(), ", ".join(codes))) if kind == "codes" else \
            ("Cargo %s de todas las cartas descargadas de INEGI." % label.lower())
        act(conv, say(msg0),
            [{"tool": "load_inegi_layers", "args": args}])
        names = ["%s %s" % (label, c) for c in codes]
        msg = "Cargué %d capa(s) de INEGI: %s." % (len(names), ", ".join("«%s»" % n for n in names))
        conv.results(("load_inegi_layers", True, {"message": msg, "layers": ["L%d" % i for i in range(len(names))]}))
        conv.assistant("answer", say(msg + " Cada una lleva el nombre de su carta y un campo «carta»."))
        return conv

    def t_inegi(rng):
        """Fuentes de datos: descargar cartas 1:50 000 de INEGI (download_inegi_charts) y resumir con las ligas."""
        from course_templates import _pick_lang
        from owen.core import inegi as I
        kind = rng.choice(["codes", "codes", "codes", "selected", "missing", "nocode"])
        proj = Project(rng, kinds=["cartas", "municipios"] if kind == "selected" else
                       rng.choice([["municipios"], ["rios", "estados"], ["cartas"]]))
        conv = Conv(proj, "course_inegi", rng)
        lang = _pick_lang(rng) if kind == "codes" else "es"
        conv.lang = lang

        def say(text):
            return text if lang == "es" else i18n.translate_text(text, lang)
        root = rng.choice(["C:\\Users\\ana\\Downloads", "D:/Descargas", "C:\\Users\\luis\\Downloads"])

        def chart(code):
            upc = "889463%06d" % rng.randint(0, 999999)
            return {"code": code, "upc": upc, "edition": str(rng.choice([2020, 2021, 2022, 2023])),
                    "title": "Conjunto de Datos Vectoriales de Información Topográfica %s Escala 1:50 000" % code,
                    "page_url": I.FICHA_PAGE % upc, "folder": root.rstrip("/\\") + "\\" + code,
                    "download_url": I.SITE + "/contenidos/productos/prod_serv/contenidos/espanol/bvinegi/productos/"
                                    "geografia/imagen_cartografica/1_50_000/%s_s.zip" % upc, "shapefiles": []}
        if kind == "nocode":
            conv.user(vary(rng.choice(["descarga cartas de inegi", "bájame unas cartas topográficas",
                                       "quiero descargar cartas del inegi"]), rng))
            conv.assistant("answer", "Claro. Dime las claves de las cartas 1:50 000 (p. ej. H13A11, G14C15) o "
                                     "selecciónalas en el índice de cartas y pídeme «descarga las cartas "
                                     "seleccionadas».")
            return conv
        if kind == "selected":
            idx = proj.layer("cartas")
            conv.user(vary(rng.choice(["descarga las cartas seleccionadas", "baja de inegi las cartas que "
                                       "seleccioné en {l}", "descarga las cartas seleccionadas de {l}"])
                           .format(l=idx.name.lower()), rng))
            codes = rng.sample(INEGI_CODES, rng.randint(1, 3))
            act(conv, "Descargo de INEGI las cartas seleccionadas de «%s»." % idx.name,
                [{"tool": "download_inegi_charts", "args": {"layer": idx.id}}])
        else:
            codes = rng.sample(INEGI_CODES, rng.randint(1, 3))
            shown = [rng.choice([c, c.lower()]) for c in codes]
            sep = {"es": " y ", "en": " and ", "pt": " e ", "fr": " et "}[lang]
            ctext = ", ".join(shown[:-1]) + sep + shown[-1] if len(shown) > 1 else shown[0]
            ask = rng.choice(INEGI_ASK[lang]).format(c=ctext)
            conv.user(vary(ask, rng) if lang == "es" else ask)
            args = {"codes": codes}
            msg = ("Descargo de INEGI la carta %s en SHP, la edición más reciente." % codes[0]) if len(codes) == 1 \
                else "Descargo de INEGI %d cartas (%s) en SHP, la edición más reciente." % (len(codes), ", ".join(codes))
            act(conv, say(msg), [{"tool": "download_inegi_charts", "args": args}])
        errors = []
        if kind == "missing":
            bad = rng.choice(["D14D87", "F13C67", "G12D35"])
            codes = codes[:1]
            errors = [(bad, "INEGI no tiene cartas topográficas 1:50 000 con la clave %s." % bad)]
        res = [chart(c) for c in codes]
        text = I.summary(res, errors, root)
        conv.results(("download_inegi_charts", True, {"message": text, "folder": root,
                                                      "charts": [{k: r[k] for k in ("code", "title", "edition",
                                                                                    "folder", "page_url",
                                                                                    "download_url")} for r in res],
                                                      "errors": [{"code": c, "error": e} for c, e in errors]}))
        conv.assistant("answer", _inegi_short(res, errors, root, False, say))
        return conv

    def t_inegi_area(rng):
        """Índice de cartas (show_inegi_index) y cartas que caen en un área (inegi_charts_for_area /
        download_inegi_charts con area)."""
        from course_templates import _pick_lang
        from owen.core import inegi as I
        kind = rng.choice(["index", "index", "which", "which", "down", "down", "down_active"])
        proj = Project(rng, kinds=rng.choice([["municipios", "rios"], ["cuenca", "rios"], ["estados"],
                                              ["cuenca"], ["municipios"]]))
        conv = Conv(proj, "course_inegi", rng)
        lang = _pick_lang(rng)
        conv.lang = lang

        def say(text):
            return text if lang == "es" else i18n.translate_text(text, lang)
        if kind == "index":
            ask = {"es": ["muestra el índice de cartas", "quiero ver el índice de cartas 1:50 000",
                          "carga el índice de cartas de inegi", "pon el índice de cartas topográficas"],
                   "en": ["show the chart index", "load the INEGI chart index"],
                   "pt": ["mostre o índice de cartas"], "fr": ["affiche l'index des cartes"]}[lang]
            q = rng.choice(ask)
            conv.user(vary(q, rng) if lang == "es" else q)
            act(conv, say("Muestro el índice de cartas 1:50 000 de INEGI."),
                [{"tool": "show_inegi_index", "args": {}}])
            msg = ("Agregué «%s» al mapa (2367 cartas). Selecciona cartas y pídeme «descarga las cartas "
                   "seleccionadas»." % I.INDEX_NAME)
            conv.results(("show_inegi_index", True, {"message": msg, "layers": ["indice"]}))
            conv.assistant("answer", say(msg))
            return conv
        polys = [l for l in proj.vector() if l.geometry in ("MultiPolygon", "Polygon")]
        lyr = rng.choice(polys or proj.vector())
        codes = sorted(rng.sample(INEGI_CODES, rng.randint(1, 6)))
        if kind == "down_active":
            proj.active = lyr
            ask = {"es": ["descarga las cartas que caen en ese polígono", "bájame las cartas de mi área de estudio",
                          "descarga las cartas que cubren este polígono"],
                   "en": ["download the charts inside this polygon"],
                   "pt": ["baixe as cartas que caem no polígono"],
                   "fr": ["télécharge les cartes qui tombent dans ce polygone"]}[lang]
            area = lyr.id
        else:
            name = lyr.name.lower()
            ask = {"es": ["descarga las cartas que caen en {l}", "bájame las cartas que cubren {l}",
                          "descarga de inegi las cartas de {l}"] if kind == "down" else
                         ["¿qué cartas caen en {l}?", "¿qué cartas cubren {l}?", "dime qué cartas tocan {l}"],
                   "en": ["download the charts that fall within {l}"] if kind == "down" else
                         ["which charts cover {l}?"],
                   "pt": ["baixe as cartas que caem em {l}"] if kind == "down" else ["quais cartas cobrem {l}?"],
                   "fr": ["télécharge les cartes qui tombent dans {l}"] if kind == "down" else
                         ["quelles cartes couvrent {l} ?"]}[lang]
            ask = [a.format(l=name) for a in ask]
            area = lyr.id
        q = rng.choice(ask)
        conv.user(vary(q, rng) if lang == "es" else q)
        if kind == "which":
            act(conv, say("Busco qué cartas caen en esa área."),
                [{"tool": "inegi_charts_for_area", "args": {"area": area}}])
            msg = "En «%s» caen %d carta(s): %s." % (lyr.name, len(codes), ", ".join(codes))
            conv.results(("inegi_charts_for_area", True, {"message": msg, "codes": codes, "downloaded": []}))
            conv.assistant("answer", say(msg) + " " + say("Si quieres, pídeme «descarga las cartas que caen en "
                                                          "esa área»."))
            return conv
        act(conv, say("Descargo de INEGI las cartas que caen en «%s»." % lyr.name),
            [{"tool": "download_inegi_charts", "args": {"area": area}}])
        root = rng.choice(["C:\\Users\\ana\\Downloads", "D:\\Descargas"])
        res = []
        for c in codes:
            upc = "889463%06d" % rng.randint(0, 999999)
            res.append({"code": c, "upc": upc, "edition": str(rng.choice([2020, 2021, 2022, 2023])),
                        "title": "Conjunto de Datos Vectoriales de Información Topográfica %s Escala 1:50 000" % c,
                        "page_url": I.FICHA_PAGE % upc, "folder": root + "\\" + c, "shapefiles": [],
                        "download_url": I.SITE + "/contenidos/productos/prod_serv/contenidos/espanol/bvinegi/"
                                        "productos/geografia/imagen_cartografica/1_50_000/%s_s.zip" % upc})
        text = ("En «%s» caen %d carta(s): %s." % (lyr.name, len(codes), ", ".join(codes)) + "\n\n" +
                I.summary(res, [], root))
        conv.results(("download_inegi_charts", True, {"message": text, "folder": root}))
        conv.assistant("answer", say("En «%s» caen %d carta(s): %s." % (lyr.name, len(codes), ", ".join(codes)))
                       + " " + _inegi_short(res, [], root, False, say))
        return conv

    SMN_CODES = ["28001", "28041", "28165", "19049", "14066", "9020", "30070", "1001", "5034", "26040", "31019",
                 "20079", "15062", "11025", "25015", "24070", "16080", "21035", "7202", "8038"]
    SMN_STATES = ["Tamaulipas", "Nuevo León", "Jalisco", "Veracruz", "Oaxaca", "Sonora", "Chihuahua", "Yucatán"]

    def t_smn(rng):
        """Fuente SMN-CONAGUA: catálogo de estaciones, mostrarlas, datos por clave o por área y listar."""
        from course_templates import _pick_lang
        from owen.core import smn as M
        from owen.providers.smn_rules import KIND_ES
        kind = rng.choice(["show", "show", "catalog", "codes", "codes", "codes", "area", "area", "which", "list"])
        proj = Project(rng, kinds=rng.choice([["municipios", "rios"], ["cuenca", "rios"], ["estados"], ["cuenca"],
                                              ["municipios"]]))
        conv = Conv(proj, "course_smn", rng)
        lang = _pick_lang(rng) if kind in ("show", "codes", "area") else "es"
        conv.lang = lang
        have = sorted(rng.sample(SMN_CODES, rng.randint(1, 4)), key=int) if rng.random() < 0.5 else []
        proj.smn = ("Estaciones del SMN: catálogo descargado" + ("; con datos: %s" % ", ".join(have) if have else "")) \
            if rng.random() < 0.7 else ""
        root = rng.choice(["C:\\Users\\ana\\Downloads", "D:\\Descargas"])

        def say(text):
            return text if lang == "es" else i18n.translate_text(text, lang)

        def ask(table):
            q = rng.choice(table[lang])
            conv.user(vary(q, rng) if lang == "es" else q)
        week = "Estaciones climatológicas semana: %d de 2026" % rng.randint(1, 52)
        if kind == "show":
            sit = rng.choice([None, None, "operando", "suspendida"])
            st = rng.choice([None, None] + SMN_STATES)
            sit_w = {"operando": {"es": " operando", "en": " operating", "pt": " ativas", "fr": " en service"},
                     "suspendida": {"es": " suspendidas", "en": " suspended", "pt": " suspensas", "fr": " suspendues"}}
            sw = sit_w[sit][lang] if sit else ""
            de = {"es": " de %s", "en": " of %s", "pt": " de %s", "fr": " de %s"}[lang] % st if st else ""
            ask({"es": ["muestra las estaciones climatológicas%s%s" % (sw, de),
                        "carga las estaciones del SMN%s%s" % (sw, de)],
                 "en": ["show the climate stations%s%s" % (sw, de)], "pt": ["mostre as estações climatológicas%s%s" % (sw, de)],
                 "fr": ["affiche les stations climatologiques%s%s" % (sw, de)]})
            args = {}
            if sit:
                args["situacion"] = sit
            if st:
                args["estado"] = M.state_in(st).title()
            msg = "Muestro las estaciones climatológicas del SMN%s%s." % ((" (%s)" % sit) if sit else "",
                                                                        (" de %s" % args["estado"]) if st else "")
            act(conv, say(msg), [{"tool": "show_smn_stations", "args": args}])
            n = rng.randint(40, 300) if st else rng.randint(2500, 5526)
            res = "Agregué al mapa %d estaciones climatológicas del SMN (%s). Verde azulado: operando; rojo: " \
                  "suspendidas; grandes con borde: con datos descargados." % (n, week)
            conv.results(("show_smn_stations", True, {"message": res, "layers": ["smn"]}))
            conv.assistant("answer", say(res))
            return conv
        if kind == "catalog":
            ask({"es": ["descarga las estaciones climatológicas del SMN", "actualiza las estaciones del smn",
                        "baja el catálogo de estaciones de conagua"]})
            act(conv, "Bajo el catálogo de estaciones climatológicas del SMN.",
                [{"tool": "download_smn_stations", "args": {}}])
            res = ("Bajé el catálogo de estaciones del SMN (%s): 5526 estaciones, 2786 operando y 2740 suspendidas.\n\n"
                   "- Carpeta: %s\\SMN_Estaciones\n- Página del SMN: %s\n- Liga del KMZ: %s" % (
                       week, root, M.PAGE_URL, M.CATALOG_URL))
            conv.results(("download_smn_stations", True, {"message": res}))
            conv.assistant("answer", res)
            return conv
        if kind == "list":
            ask({"es": ["¿qué estaciones del SMN tengo descargadas?", "¿qué estaciones climatológicas tengo?"]})
            act(conv, "Reviso lo que hay descargado del SMN.", [{"tool": "list_smn_downloads", "args": {}}])
            res = "Catálogo de estaciones del SMN: %s." % week + (
                (" Estaciones con datos (%d): %s." % (len(have), ", ".join(have))) if have else
                " Todavía no hay datos de estaciones.")
            conv.results(("list_smn_downloads", True, {"message": res}))
            conv.assistant("answer", res)
            return conv
        polys = [l for l in proj.vector() if l.geometry in ("MultiPolygon", "Polygon")] or proj.vector()
        lyr = rng.choice(polys)
        kinds = rng.choice([[], [], ["diarios"], ["diarios", "normales_9120"], ["mensuales"], ["normales_9120",
                            "normales_8110", "normales_7100", "normales_6190"]])
        kw = {"es": {(): "los datos", ("diarios",): "los datos diarios",
                     ("diarios", "normales_9120"): "los datos diarios y las normales 1991-2020",
                     ("mensuales",): "los datos mensuales", ("normales_9120", "normales_8110", "normales_7100",
                                                              "normales_6190"): "las normales"},
              "en": {(): "the data", ("diarios",): "the daily data", ("diarios", "normales_9120"):
                     "the daily data and the 1991-2020 normals", ("mensuales",): "the monthly data",
                     ("normales_9120", "normales_8110", "normales_7100", "normales_6190"): "the normals"},
              "pt": {(): "os dados", ("diarios",): "os dados diários", ("diarios", "normales_9120"):
                     "os dados diários e as normais 1991-2020", ("mensuales",): "os dados mensais",
                     ("normales_9120", "normales_8110", "normales_7100", "normales_6190"): "as normais"},
              "fr": {(): "les données", ("diarios",): "les données quotidiennes", ("diarios", "normales_9120"):
                     "les données quotidiennes et les normales 1991-2020", ("mensuales",): "les données mensuelles",
                     ("normales_9120", "normales_8110", "normales_7100", "normales_6190"): "les normales"}}
        what = kw[lang][tuple(kinds)]
        if kind == "which":
            ask({"es": ["¿qué estaciones climatológicas caen en %s?" % lyr.name.lower(),
                        "¿cuántas estaciones del SMN caen en %s?" % lyr.name.lower()]})
            act(conv, "Busco qué estaciones del SMN caen en esa área.",
                [{"tool": "smn_stations_for_area", "args": {"area": lyr.id}}])
            codes = sorted(rng.sample(SMN_CODES, rng.randint(1, 8)), key=int)
            ope = rng.randint(0, len(codes))
            res = ("En «%s» caen %d estación(es) del SMN (%d operando): %s. Para bajar sus datos pídeme «descarga "
                   "los datos de las estaciones de esa área»." % (lyr.name, len(codes), ope, ", ".join(codes)))
            conv.results(("smn_stations_for_area", True, {"message": res, "stations": codes}))
            conv.assistant("answer", res)
            return conv
        if kind == "codes":
            codes = sorted(rng.sample(SMN_CODES, rng.randint(1, 3)), key=int)
            sep = {"es": " y ", "en": " and ", "pt": " e ", "fr": " et "}[lang]
            noun = {"es": ("de la estación", "de las estaciones"), "en": ("of station", "of stations"),
                    "pt": ("da estação", "das estações"), "fr": ("de la station", "des stations")}[lang]
            verb = {"es": rng.choice(["descarga", "bájame"]), "en": "download", "pt": "baixe", "fr": "télécharge"}[lang]
            ask({lang: ["%s %s %s %s" % (verb, what, noun[len(codes) > 1], sep.join(codes))]})
            args = {"stations": codes}
            msg = ("Descargo del SMN los datos de la estación %s." % codes[0]) if len(codes) == 1 else \
                "Descargo del SMN los datos de %d estaciones (%s)." % (len(codes), ", ".join(codes))
        else:
            noun = {"es": "de las estaciones que caen en %s", "en": "of the weather stations inside %s",
                    "pt": "das estações que caem em %s", "fr": "des stations qui tombent dans %s"}[lang]
            verb = {"es": "descarga", "en": "download", "pt": "baixe", "fr": "télécharge"}[lang]
            ask({lang: ["%s %s %s" % (verb, what, noun % lyr.name.lower())]})
            args = {"area": lyr.id}
            codes = sorted(rng.sample(SMN_CODES, rng.randint(1, 5)), key=int)
            msg = "Descargo del SMN los datos de las estaciones que caen en «%s»." % lyr.name
        if kinds:
            args["kinds"] = [KIND_ES[k] for k in kinds]
        act(conv, say(msg), [{"tool": "download_smn_data", "args": args}])
        results = []
        for c in codes:
            st = {"CLAVE": c, "NOMBRE": "ESTACION %s" % c, "MUNICIPIO": "MUNICIPIO", "ESTADO": "ESTADO"}
            results.append({"station": st, "folder": root + "\\SMN_Estaciones\\" + c,
                            "saved": [("dia%s.txt" % c.zfill(5), "Datos diarios",
                                       M.SITE + "/tools/RESOURCES/Normales_Climatologicas/Diarios/x/dia%s.txt" %
                                       c.zfill(5))], "missing": []})
        res = M.summary(results, [], root)
        if kind == "area":
            res = ("En «%s» caen %d estación(es) del SMN." % (lyr.name, len(codes))) + "\n\n" + res
        conv.results(("download_smn_data", True, {"message": res}))
        short = say("Descargué datos de %d estación(es) del SMN en «%s»:" % (len(codes), root + "\\SMN_Estaciones")) \
            + " " + ", ".join(codes) + ". " + say("En cada carpeta está LEEME_Owen.txt con las ligas del SMN y las "
                                                 "fechas de los datos; los diarios también vienen en CSV.")
        conv.assistant("answer", short)
        return conv

    CLIMA_EX = [("(A)Ca(w0)(e)w''", "Semicálido subhúmedo (el más seco de los subhúmedos), con lluvias en verano, "
                 "verano cálido, extremoso, con canícula"),
                ("BS1(h')hw(e)w''", "Semiseco cálido, con lluvias en verano, extremoso, con canícula"),
                ("Aw1(w)(i')w''", "Cálido subhúmedo (de humedad media), con lluvias en verano, con poca oscilación, "
                 "con canícula"),
                ("C(w2)(w)b(i')g", "Templado subhúmedo (el más húmedo de los subhúmedos), con lluvias en verano, "
                 "verano fresco largo, con poca oscilación, marcha tipo Ganges"),
                ("BW(h')hw(e)", "Muy seco cálido, con lluvias en verano, extremoso")]

    def t_climate(rng):
        """Climogramas (make_climograph) y clima de Köppen-García (classify_climate)."""
        from course_templates import _pick_lang
        kind = rng.choice(["graph", "graph", "graph", "excel", "explain", "explain", "area", "area", "map", "map",
                           "map"])
        proj = Project(rng, kinds=rng.choice([["municipios", "rios"], ["cuenca", "rios"], ["estados"], ["cuenca"]]),
                       raster=(rng.random() < 0.5) if kind == "map" else None)
        conv = Conv(proj, "course_climate", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        proj.smn = "Estaciones del SMN: catálogo descargado" if rng.random() < 0.6 else ""
        root = rng.choice(["C:\\Users\\ana\\Downloads", "D:\\Descargas"])

        def say(text):
            return text if lang == "es" else i18n.translate_text(text, lang)
        codes = sorted(rng.sample(SMN_CODES, rng.randint(1, 2 if kind == "graph" else 1)), key=int)
        sep = {"es": " y ", "en": " and ", "pt": " e ", "fr": " et "}[lang]
        cl = sep.join(codes)
        formula, name = rng.choice(CLIMA_EX)
        if kind == "graph":
            clasico = rng.random() < 0.3
            q = {"es": ["haz el climograma%s de la estación %s" % (" clásico" if clasico else "", cl),
                        "hazme el climograma%s de %s" % (" clásico" if clasico else "", cl),
                        "quiero el diagrama ombrotérmico de la estación %s" % cl],
                 "en": ["make the%s climograph of station %s" % (" classic" if clasico else "", cl)],
                 "pt": ["faça o climograma%s da estação %s" % (" clássico" if clasico else "", cl)],
                 "fr": ["fais le climogramme%s de la station %s" % (" classique" if clasico else "", cl)]}[lang]
            if lang == "es" and "ombrotérmico" in q[-1] and clasico:
                q = q[:2]
            ask = rng.choice(q)
            conv.user(vary(ask, rng) if lang == "es" else ask)
            args = {"stations": codes}
            if clasico:
                args["style"] = "clasico"
            msg = ("Hago el climograma de la estación %s con sus normales del SMN." % codes[0]) if len(codes) == 1 \
                else "Hago el climograma de %d estaciones (%s) con sus normales del SMN." % (len(codes), ", ".join(codes))
            act(conv, say(msg), [{"tool": "make_climograph", "args": args}])
            lines = ["Hice %d climograma(s) (%s):" % (len(codes), "estilo clásico" if clasico else
                                                       "estilo Gaussen, P = 2T"), ""]
            for c in codes:
                lines += ["- **%s** — ESTACION %s: clima **%s** (normales 1991-2020)" % (c, c, formula),
                          "  - Imagen: %s\\SMN_Estaciones\\%s\\climograma_%s_1991_2020.png" % (root, c, c)]
            res = "\n".join(lines)
            conv.results(("make_climograph", True, {"message": res}))
            conv.assistant("answer", say(res))
            return conv
        if kind == "excel":
            c = codes[0]
            q = {"es": ["haz el climograma de la estación %s en excel" % c, "dame el climograma de %s en excel" % c,
                        "quiero el climograma de la estación %s en una hoja de cálculo" % c],
                 "en": ["make the climograph of station %s in excel" % c],
                 "pt": ["faça o climograma da estação %s em excel" % c],
                 "fr": ["fais le climogramme de la station %s en excel" % c]}[lang]
            ask = rng.choice(q)
            conv.user(vary(ask, rng) if lang == "es" else ask)
            act(conv, say("Hago el climograma de la estación %s con sus normales del SMN." % c),
                [{"tool": "make_climograph", "args": {"stations": [c], "excel": True}}])
            res = "\n".join(["Hice 1 climograma(s) (estilo Gaussen, P = 2T):", "",
                              "- **%s** — ESTACION %s: clima **%s** (normales 1991-2020)" % (c, c, formula),
                              "  - Imagen: %s\\SMN_Estaciones\\%s\\climograma_%s_1991_2020.png" % (root, c, c),
                              "  - Excel: %s\\SMN_Estaciones\\%s\\climograma_%s_1991_2020.xlsx" % (root, c, c)])
            conv.results(("make_climograph", True, {"message": res}))
            conv.assistant("answer", say(res))
            return conv
        if kind == "map":
            polys = [l for l in proj.vector() if l.geometry in ("MultiPolygon", "Polygon")] or proj.vector()
            lyr = rng.choice(polys)
            rasters = [l for l in proj.layers if getattr(l, "kind", "") == "dem"]
            use_dem = bool(rasters) and rng.random() < 0.5
            nm = lyr.name.lower()
            q = {"es": ["haz el mapa de climas de %s" % nm, "genera el mapa de climas de %s con García" % nm,
                        "haz las isoyetas y las isotermas de %s" % nm, "quiero los rasters de clima de %s" % nm,
                        "interpola el clima de %s" % nm],
                 "en": ["make the climate map of %s" % nm, "make the isohyets and isotherms of %s" % nm],
                 "pt": ["faça o mapa de climas de %s" % nm], "fr": ["fais la carte des climats de %s" % nm]}[lang]
            ask = rng.choice(q)
            args = {"area": lyr.id}
            if use_dem:
                dem = rasters[0]
                ask += {"es": " usando %s", "en": " using %s", "pt": " usando %s", "fr": " avec %s"}[lang] % \
                    dem.name.lower()
                args["dem"] = dem.id
            conv.user(vary(ask, rng) if lang == "es" else ask)
            act(conv, say("Hago los mapas de clima de «%s» con las normales del SMN." % lyr.name),
                [{"tool": "make_climate_maps", "args": args}])
            n = rng.randint(12, 140)
            res = ["Hice los mapas de clima de «%s» con las normales 1991-2020 de %d estaciones:" % (lyr.name, n), "",
                   "- **%s** — %s: %d km²" % (formula, name, rng.randint(200, 9000)), ""]
            res.append("Temperatura corregida por altitud con «%s»: gradiente de -%.1f °C/km (r² 0.%d)." % (
                rasters[0].name, rng.uniform(5.0, 6.8), rng.randint(70, 97)) if use_dem else
                "Sin MDE en el proyecto: la temperatura no se corrigió por altitud. Agrega un MDE y repítelo para "
                "un mapa mejor en zonas con relieve.")
            folder = "%s\\SMN_Estaciones\\mapas\\%s_1991_2020" % (root, lyr.name.replace(" ", "_"))
            res.append("Agregué el grupo «Clima — %s (1991-2020)» (polígonos de climas, isolíneas y rasters) y dejé "
                       "todo, con el método y la leyenda, en %s." % (lyr.name, folder))
            msg = "\n".join(res)
            conv.results(("make_climate_maps", True, {"message": msg, "layers": ["climas"], "folder": folder}))
            conv.assistant("answer", say(msg))
            return conv
        if kind == "explain":
            q = {"es": ["explícame el clima de la estación %s paso a paso" % cl, "¿qué clima tiene la estación %s?" % cl,
                        "clasifica el clima de la estación %s con Köppen García" % cl],
                 "en": ["what climate does station %s have?" % cl, "explain the climate of station %s step by step" % cl],
                 "pt": ["qual é o clima da estação %s?" % cl], "fr": ["quel est le climat de la station %s ?" % cl]}[lang]
            ask = rng.choice(q)
            conv.user(vary(ask, rng) if lang == "es" else ask)
            act(conv, say("Clasifico el clima de la estación %s con Köppen-García y te explico cada paso." % codes[0]),
                [{"tool": "classify_climate", "args": {"stations": codes}}])
            res = ("Clima de la estación %s — ESTACION %s (normales 1991-2020)\n\n**1. Datos de la estación.** …\n\n"
                   "**Resultado: %s — %s.**" % (codes[0], codes[0], formula, name))
            conv.results(("classify_climate", True, {"message": res, "formula": formula, "name": name}))
            conv.assistant("answer", "%s — %s." % (formula, name))
            return conv
        polys = [l for l in proj.vector() if l.geometry in ("MultiPolygon", "Polygon")] or proj.vector()
        lyr = rng.choice(polys)
        q = {"es": ["clasifica el clima de las estaciones que caen en %s" % lyr.name.lower()],
             "en": ["classify the climate of the stations inside %s" % lyr.name.lower()],
             "pt": ["classifique o clima das estações que caem em %s" % lyr.name.lower()],
             "fr": ["classe le climat des stations qui tombent dans %s" % lyr.name.lower()]}[lang]
        ask = rng.choice(q)
        conv.user(vary(ask, rng) if lang == "es" else ask)
        act(conv, say("Clasifico con Köppen-García el clima de esas estaciones."),
            [{"tool": "classify_climate", "args": {"area": lyr.id}}])
        n = rng.randint(3, 30)
        res = ("Clasifiqué %d estación(es) de «%s» con Köppen-García (normales 1991-2020):\n\n- …\n\nPor grupo: "
               "(A)C %d, BS1 %d.\nAgregué la capa «Climas Köppen-García (normales 1991-2020)», coloreada por grupo "
               "y con la fórmula como etiqueta." % (n, lyr.name, n // 2, n - n // 2))
        conv.results(("classify_climate", True, {"message": res, "layers": ["climas"]}))
        conv.assistant("answer", say("Clasifiqué %d estación(es) con Köppen-García (normales %s):" % (n, "1991-2020"))
                       + " " + say("Por grupo: %s." % ("(A)C %d, BS1 %d" % (n // 2, n - n // 2))))
        return conv

    def t_sgm(rng):
        """Fuente SGM: bajar (y vectorizar) cartas geológico-mineras por clave o por área, índice y lista."""
        from course_templates import _pick_lang
        from owen.core import sgm as G
        kind = rng.choice(["codes", "codes", "codes", "codes", "pdfonly", "area", "area", "which", "index", "list"])
        proj = Project(rng, kinds=rng.choice([["municipios", "rios"], ["cuenca", "rios"], ["estados"], ["cuenca"],
                                              ["municipios"]]))
        conv = Conv(proj, "course_sgm", rng)
        lang = _pick_lang(rng) if kind in ("codes", "area", "index") else "es"
        conv.lang = lang
        rows50 = [r for r in G.index().values() if r["escala"] == 50000]
        have = sorted(r["clave"] for r in rng.sample(rows50, rng.randint(1, 3))) if rng.random() < 0.4 else []
        proj.sgm = ("Cartas geológicas del SGM descargadas: %s" % ", ".join(have)) if have else ""
        root = rng.choice(["C:\\Users\\ana\\Downloads", "D:\\Descargas"])

        def say(text):
            return text if lang == "es" else i18n.translate_text(text, lang)

        def ask(table):
            q = rng.choice(table[lang])
            conv.user(vary(q, rng) if lang == "es" else q)

        def done(row, vector=True):
            folder = "%s\\SGM_Cartas\\%s" % (root, row["clave"])
            lines = ["**%s — %s** (%s, SGM)" % (row["clave"], row["nombre"], G.scale_label(row)),
                     "- PDF: %s\\%d_%s_GM.pdf (%.1f MB)" % (folder, row["id"], row["clave"], rng.uniform(3, 9))]
            if vector:
                n, u = rng.randint(60, 400), rng.randint(6, 25)
                lines += ["- Vectorizada: Importé '%d_%s_GM': %d polígonos de %d unidades en 'Contactos %s' (campos "
                          "clave, descripcion, edad, color)." % (row["id"], row["clave"], n, u, row["clave"]),
                          "- Capas: Contactos %s, Estructuras %s, Carta %s (fondo) (etiquetas de los contactos "
                          "apagadas)" % (row["clave"], row["clave"], row["clave"])]
            lines += ["- Carpeta: %s (LEEME_Owen.txt con las ligas y %d productos más del SGM: geofísica, "
                      "geoquímica…)" % (folder, rng.randint(6, 20)),
                      "- Página de la carta en el SGM: %s" % G.page_url(row), ""]
            return lines
        if kind in ("codes", "pdfonly"):
            rows = rng.sample(rows50, 1 if rng.random() < 0.75 else 2)
            if rng.random() < 0.15:
                rows = [rng.choice([r for r in G.index().values() if r["escala"] == 250000 and r["clave"].count("-") == 1])]
            codes = [r["clave"] for r in rows]
            shown = [c.replace("-", "") if rng.random() < 0.3 else c for c in codes]
            sep = {"es": " y ", "en": " and ", "pt": " e ", "fr": " et "}[lang]
            cl = sep.join(shown)
            labels = kind == "codes" and rng.random() < 0.12
            tail_es = " sin vectorizar" if kind == "pdfonly" else (" con etiquetas" if labels else "")
            if kind == "pdfonly":
                ask({"es": ["descarga la carta geológica %s sin vectorizar" % cl,
                            "bájame solo el pdf de la carta geológica %s" % cl]})
            else:
                ask({"es": ["descarga la carta geológica %s%s" % (cl, tail_es), "baja y vectoriza la carta del SGM %s%s" % (cl, tail_es),
                            "vectoriza la carta geológica %s%s" % (cl, tail_es), "quiero la carta geológico-minera %s%s" % (cl, tail_es),
                            "descárgame la geología de la carta %s del SGM%s" % (cl, tail_es)],
                     "en": ["download the geological map %s" % cl, "get the SGM geological map %s" % cl],
                     "pt": ["baixe a carta geológica %s" % cl], "fr": ["télécharge la carte géologique %s" % cl]})
            args = {"codes": codes}
            if kind == "pdfonly":
                args["vectorize"] = False
            if labels and lang == "es":
                args["labels"] = True
            vec = kind != "pdfonly"
            if len(codes) == 1:
                msg = "Descargo del SGM la carta geológica %s%s%s." % (codes[0], " (%s)" % rows[0]["nombre"],
                                                                      " y la vectorizo: contactos, estructuras y fondo" if vec else "")
            else:
                msg = "Descargo del SGM %d cartas geológicas (%s)%s." % (len(codes), ", ".join(codes),
                                                                        " y las vectorizo" if vec else "")
            act(conv, say(msg), [{"tool": "download_sgm_charts", "args": args}])
            res = []
            for r in rows:
                res += done(r, vec)
            res = "\n".join(res).strip()
            conv.results(("download_sgm_charts", True, {"message": res, "charts": codes}))
            conv.assistant("answer", say(res))
            return conv
        polys = [l for l in proj.vector() if l.geometry in ("MultiPolygon", "Polygon")] or proj.vector()
        lyr = rng.choice(polys)
        nm = lyr.name.lower()
        if kind == "index":
            big = rng.random() < 0.3
            sc = " 1:250 000" if big else ""
            ask({"es": ["muestra el índice de cartas geológicas%s" % sc, "pon el índice de cartas del SGM%s" % sc],
                 "en": ["show the index of geological maps"], "pt": ["mostre o índice de cartas geológicas"],
                 "fr": ["affiche l'index des cartes géologiques"]})
            args = {"scale": "250000"} if big and lang == "es" else {}
            act(conv, say("Pongo en el mapa el índice de cartas geológicas del SGM."),
                [{"tool": "show_sgm_index", "args": args}])
            res = ("Puse en el mapa el índice de cartas geológico-mineras del SGM %s: %d cartas disponibles en PDF. "
                   "Pídeme «descarga la carta geológica <clave>» o «…las que caen en ese polígono»." % (
                       "1:250 000" if args else "1:50 000", 122 if args else 2400))
            conv.results(("show_sgm_index", True, {"message": res, "layers": ["sgm"]}))
            conv.assistant("answer", say(res))
            return conv
        if kind == "list":
            ask({"es": ["¿qué cartas geológicas tengo descargadas?", "¿qué cartas del SGM ya bajé?"]})
            act(conv, "Reviso las cartas geológicas del SGM descargadas.", [{"tool": "list_sgm_downloads", "args": {}}])
            got = have or [rng.choice(rows50)["clave"]]
            res = "\n".join(["Cartas geológicas del SGM descargadas (%s\\SGM_Cartas):" % root, ""] +
                            ["- **%s** — %s: vectorizada" % (c, G.lookup(c)["nombre"]) for c in got])
            conv.results(("list_sgm_downloads", True, {"message": res, "charts": got}))
            conv.assistant("answer", res)
            return conv
        rows = sorted(rng.sample(rows50, rng.randint(1, 6)), key=lambda r: r["clave"])
        if kind == "which":
            ask({"es": ["¿qué cartas geológicas caen en %s?" % nm, "¿qué cartas del SGM cubren %s?" % nm]})
            act(conv, "Busco las cartas geológicas del SGM que caen en «%s»." % lyr.name,
                [{"tool": "sgm_charts_for_area", "args": {"area": lyr.id}}])
            res = "\n".join(["En «%s» caen %d carta(s) geológicas del SGM:" % (lyr.name, len(rows)), ""] +
                            ["- **%s** — %s" % (r["clave"], r["nombre"]) for r in rows])
            conv.results(("sgm_charts_for_area", True, {"message": res, "charts": [r["clave"] for r in rows]}))
            conv.assistant("answer", res)
            return conv
        ask({"es": ["descarga las cartas geológicas que caen en %s" % nm, "baja y vectoriza las cartas del SGM de %s" % nm],
             "en": ["download the geological maps inside %s" % nm], "pt": ["baixe as cartas geológicas que caem em %s" % nm],
             "fr": ["télécharge les cartes géologiques qui tombent dans %s" % nm]})
        act(conv, say("Descargo del SGM las cartas geológicas que caen en %s%s." % ("«%s»" % lyr.name, " y las vectorizo")),
            [{"tool": "download_sgm_charts", "args": {"area": lyr.id}}])
        res = ["En «%s» caen %d carta(s) geológicas del SGM." % (lyr.name, len(rows)), ""]
        for r in rows:
            res += done(r)
        res = "\n".join(res).strip()
        conv.results(("download_sgm_charts", True, {"message": res, "charts": [r["clave"] for r in rows]}))
        conv.assistant("answer", say(res))
        return conv

    def _inegi_short(res, errors, root, loaded, say):
        """Respuesta breve del modelo (el resumen completo ya se ve en el paso): qué bajó, dónde y las fichas."""
        parts = []
        if res:
            items = ", ".join(say("%s (edición %s)" % (r["code"], r["edition"])) for r in res)
            parts.append(say("Listo: descargué %s en «%s», ya descomprimidas." % (items, root)))
            parts.append(say("Fichas en INEGI: %s." % " · ".join(r["page_url"] for r in res)))
        for code, msg in errors:
            parts.append("%s: %s" % (code, say(msg)))
        if loaded:
            parts.append(say("Las capas quedaron directo en la lista de capas, sin grupos."))
        if res:
            parts.append(say("En cada carpeta está LEEME_Owen.txt con la liga de descarga y la lista de capas."))
        return " ".join(parts)

    def t_checks(rng):
        """Reaccionar a las revisiones de Owen (core/checks.py): geoproceso con distancia en una capa en grados →
        usar buffer_layer; resultado vacío → explicarlo al usuario en vez de decir que salió bien."""
        kind = rng.choice(["degrees", "degrees", "empty"])
        proj = Project(rng, kinds=["rios", "escuelas", "municipios"])
        conv = Conv(proj, "course_checks", rng)
        if kind == "degrees":
            lyr = rng.choice(proj.vector())
            lyr.crs = "EPSG:4326"
            d = rng.choice([100, 250, 500, 1000, 2000])
            conv.user(vary(rng.choice(["corre native:buffer de {d} sobre {l}", "usa el algoritmo buffer de processing "
                                       "con {d} en {l}", "haz el geoproceso buffer a {l} con distancia {d}"])
                           .format(d=d, l=lyr.name.lower()), rng))
            act(conv, "Ejecuto el buffer de Processing.", [{"tool": "run_processing", "args": {
                "algorithm": "native:buffer", "parameters": {"INPUT": lyr.id, "DISTANCE": d}}}])
            conv.results(("run_processing", False,
                          "La capa '%s' está en EPSG:4326 (grados): DISTANCE=%d serían %d grados, no metros. Para un "
                          "buffer usa buffer_layer (mide en metros) o reproyecta antes la capa a metros "
                          "(reproject_layer)." % (lyr.name, d, d)))
            act(conv, "La capa está en grados: hago el buffer de %d m con buffer_layer, que mide en metros." % d,
                [{"tool": "buffer_layer", "args": {"layer": lyr.id, "distance": d, "unit": "m"}}])
            out = "Buffer %d m de %s" % (d, lyr.name)
            conv.results(("buffer_layer", True, {"message": "Creé '%s'." % out}))
            conv.assistant("answer", "Listo: creé «%s». Como '%s' está en grados, medí la distancia en metros con "
                                     "buffer_layer en vez de native:buffer." % (out, lyr.name))
            return conv
        a, b = rng.sample(proj.vector(), 2)
        conv.user(vary(rng.choice(["recorta {a} con {b}", "corta {a} usando {b}", "deja solo {a} dentro de {b}"])
                       .format(a=a.name.lower(), b=b.name.lower()), rng))
        act(conv, "Recorto %s con %s." % (a.name, b.name), [{"tool": "clip_layer",
                                                             "args": {"layer": a.id, "mask": b.id}}])
        out = "%s recortada" % a.name
        conv.results(("clip_layer", True, {"message": "Creé '%s'. Atención: la capa nueva '%s' quedó vacía (0 "
                                                      "entidades). Revisa que las capas se traslapen y estén en el "
                                                      "mismo SRC, o el filtro usado." % (out, out)}))
        conv.assistant("answer", "Hice el recorte, pero «%s» quedó vacía: %s y %s no se traslapan. Revisa que "
                                 "cubran la misma zona y que estén en el SRC correcto (%s y %s)."
                       % (out, a.name, b.name, a.crs, b.crs))
        return conv

    def t_connections(rng):
        """Peticiones encadenadas («descarga la carta X y cárgame sus curvas») y «la que acabas de descargar» en INEGI,
        SGM y SMN/clima. El plan sale de las mismas reglas del complemento, para que modelo y reglas coincidan."""
        from course_templates import _pick_lang
        from owen.core import sgm as G
        from owen.providers.rules import parse_intent
        kind = rng.choice(["inegi_both", "inegi_both", "inegi_latest", "inegi_latest", "sgm_latest",
                           "smn_both", "smn_latest", "smn_latest"])
        proj = Project(rng, kinds=rng.choice([["municipios"], ["rios", "estados"], ["localidades"]]))
        conv = Conv(proj, "course_sgm" if kind.startswith("sgm") else
                    "course_inegi" if kind.startswith("inegi") else "course_smn", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        theme = rng.choice(list(LOAD_THEMES))
        words, label = LOAD_THEMES[theme]
        codes = sorted(rng.sample(INEGI_CODES, rng.randint(2, 4)))
        latest = rng.choice(codes)
        stations = sorted(rng.sample(["28001", "28165", "28041", "19052", "16081", "24070", "14030"], 3))
        st = rng.choice(stations)
        if kind.startswith("inegi"):
            proj.inegi, proj.inegi_latest = codes, latest
        if kind.startswith("smn"):
            proj.smn = "Estaciones del SMN: catálogo descargado; con datos: %s; la más reciente: %s" % (
                ", ".join(stations), st)
        if kind == "sgm_latest":
            rows = rng.sample([r for r in G.index().values() if r["escala"] == 50000], 2)
            proj.sgm = "Cartas geológicas del SGM descargadas: %s; la más reciente: %s" % (
                ", ".join(sorted(r["clave"] for r in rows)), rows[0]["clave"])
            sg = rows[0]["clave"]
        new = rng.choice([c for c in INEGI_CODES if c not in codes])
        T = {
            "inegi_both": {"es": ["descarga la carta topográfica %s y me cargas las %s al proyecto",
                                  "bájame la carta %s y carga sus %s", "descarga la carta %s con sus %s"],
                           "en": ["download chart %s and load its %s"], "pt": ["baixe a carta %s e carregue as %s"],
                           "fr": ["télécharge la carte %s et charge les %s"]},
            "inegi_latest": {"es": ["agrega las %s", "carga las %s", "quiero las %s solo de la carta que acabas de descargar",
                                    "carga las %s de la última carta", "agrega las %s de esa carta",
                                    "dame las %s de la carta que descargué"],
                             "en": ["load the %s of the chart you just downloaded", "add the %s"],
                             "pt": ["carregue as %s da carta que você acabou de baixar"],
                             "fr": ["charge les %s de la carte que tu viens de télécharger"]},
            "sgm_latest": {"es": ["vectoriza la carta geológica que acabas de descargar",
                                  "vectoriza la última carta geológica"],
                           "en": ["vectorize the geological map you just downloaded"],
                           "pt": ["vetorize a carta geológica que você acabou de baixar"],
                           "fr": ["vectorise la carte géologique que tu viens de télécharger"]},
            "smn_both": {"es": ["descarga los datos de la estación %s y haz su climograma",
                                "descarga la estación %s y dime su clima"],
                         "en": ["download the data of station %s and make its climograph"],
                         "pt": ["baixe os dados da estação %s e faça o climograma"],
                         "fr": ["télécharge les données de la station %s et fais son climogramme"]},
            "smn_latest": {"es": ["haz el climograma de la estación que acabas de descargar",
                                  "clasifica el clima de la última estación", "¿qué clima tiene esa estación?",
                                  "haz el climograma en excel de la estación que descargué"],
                           "en": ["make the climograph of the station you just downloaded"],
                           "pt": ["faça o climograma da estação que você acabou de baixar"],
                           "fr": ["fais le climogramme de la station que tu viens de télécharger"]},
        }[kind]
        q = rng.choice(T.get(lang) or T["es"])
        if kind == "inegi_both":
            q = q % (new, words[lang])
        elif kind == "inegi_latest":
            q = q % words[lang]
        elif kind == "smn_both":
            q = q % rng.choice(["28041", "19052", "24070"])
        from owen.providers.translate_rules import to_spanish
        ctx = proj.context()
        sp = q if lang == "es" else to_spanish(q, lang, ctx)
        r = parse_intent(sp or q, ctx)
        if not r or r[0] not in ("plan", "workflow"):
            return None                      # la plantilla sólo enseña lo que las reglas ya resuelven
        steps = r[1]["steps"]
        conv.user(vary(q, rng) if lang == "es" else q)
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        intro = {"download_inegi_charts": ("Descargo la carta y luego cargo las capas.",
                                           "I'll download the chart and then load the layers.",
                                           "Baixo a carta e depois carrego as camadas.",
                                           "Je télécharge la carte puis je charge les couches."),
                 "load_inegi_layers": ("Cargo esas capas de la carta que acabo de descargar.",
                                       "Loading those layers from the chart I just downloaded.",
                                       "Carrego essas camadas da carta que acabei de baixar.",
                                       "Je charge ces couches de la carte que je viens de télécharger."),
                 "download_sgm_charts": ("Vectorizo la carta geológica que acabo de descargar.",
                                         "Vectorizing the geological map I just downloaded.",
                                         "Vetorizo a carta geológica que acabei de baixar.",
                                         "Je vectorise la carte géologique que je viens de télécharger."),
                 "download_smn_data": ("Descargo los datos de la estación y sigo con el clima.",
                                       "Downloading the station data, then the climate step.",
                                       "Baixo os dados da estação e sigo com o clima.",
                                       "Je télécharge les données de la station, puis le climat."),
                 "make_climograph": ("Hago el climograma de la estación más reciente.",
                                     "Making the climograph of the most recent station.",
                                     "Faço o climograma da estação mais recente.",
                                     "Je fais le climogramme de la station la plus récente."),
                 "classify_climate": ("Clasifico el clima de la estación más reciente.",
                                      "Classifying the climate of the most recent station.",
                                      "Classifico o clima da estação mais recente.",
                                      "Je classe le climat de la station la plus récente.")}[steps[0]["tool"]][L]
        act(conv, intro, [{"tool": s_["tool"], "args": s_["args"]} for s_ in steps])
        res = []
        for s_ in steps:
            a = s_["args"]
            msg = {"download_inegi_charts": "Descargué %s." % ", ".join(a.get("codes", [])),
                   "load_inegi_layers": "Cargué 1 capa(s) de INEGI: «%s %s»." % (
                       label, ", ".join(a.get("codes", []))),
                   "download_sgm_charts": "Bajé y vectoricé %s (contactos con etiquetas apagadas)." % ", ".join(
                       a.get("codes", [])),
                   "download_smn_data": "Descargué los datos de la estación %s." % ", ".join(a.get("stations", [])),
                   "make_climograph": "Hice el climograma de la estación %s." % ", ".join(a.get("stations", [])),
                   "classify_climate": "Clima de la estación %s: (A)C(w1)(w)." % ", ".join(a.get("stations", []))}[
                s_["tool"]]
            res.append((s_["tool"], True, {"message": msg}))
        conv.results(*res)
        if lang == "es":
            conv.assistant("answer", " ".join(m[2]["message"] for m in res))
            return conv
        F = {"download_inegi_charts": ("Downloaded %s.", "Baixei %s.", "J'ai téléchargé %s."),
             "load_inegi_layers": ("Loaded %s from %s.", "Carreguei %s de %s.", "J'ai chargé %s de %s."),
             "download_sgm_charts": ("Downloaded and vectorized %s (contact labels off).",
                                     "Baixei e vetorizei %s (rótulos dos contatos desligados).",
                                     "J'ai téléchargé et vectorisé %s (étiquettes des contacts désactivées)."),
             "download_smn_data": ("Downloaded the data of station %s.", "Baixei os dados da estação %s.",
                                   "J'ai téléchargé les données de la station %s."),
             "make_climograph": ("Made the climograph of station %s.", "Fiz o climograma da estação %s.",
                                 "J'ai fait le climogramme de la station %s."),
             "classify_climate": ("Climate of station %s: (A)C(w1)(w).", "Clima da estação %s: (A)C(w1)(w).",
                                  "Climat de la station %s : (A)C(w1)(w).")}
        out = []
        for s_ in steps:
            a = s_["args"]
            f = F[s_["tool"]][L - 1]
            ids = ", ".join(a.get("codes") or a.get("stations") or [])
            out.append(f % (words[lang], ids) if s_["tool"] == "load_inegi_layers" else f % ids)
        conv.assistant("answer", " ".join(out))
        return conv

    def t_wada(rng):
        """Paletas de Sanzo Wada: buscar combinaciones y aplicarlas (número, colores o carácter; capas o campo).
        El plan sale de las reglas del complemento, para que modelo y reglas coincidan."""
        from course_templates import _pick_lang
        from owen.core import wada as W
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.sample(["municipios", "rios", "estados", "localidades", "carreteras", "usv", "escuelas"],
                                             rng.randint(2, 4)))
        conv = Conv(proj, "course_palette", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        names = [l.name for l in proj.layers]
        lyr = rng.choice(names)
        two = rng.sample(names, 2)
        pid = rng.randint(1, W.TOTAL)
        q = {"es": ["azules", "terrosos", "suaves", "cálidos", "fríos", "con contraste", "verdes", "ocres y rojos",
                    "de agua"],
             "en": ["blue", "earthy", "soft", "warm", "cool", "green", "contrast"],
             "pt": ["azuis", "terrosos", "suaves", "quentes", "verdes"],
             "fr": ["bleus", "terreux", "doux", "chauds", "verts"]}[lang]
        mood = rng.choice(q)
        T = {"es": ["aplica la combinación %(p)d de Wada a %(l)s", "usa la paleta %(p)d de Sanzo Wada en %(l)s",
                    "pinta %(a)s y %(b)s con la combinación %(p)d de Wada",
                    "estiliza el mapa con colores de Wada %(m)s", "dale a %(l)s una paleta de Wada %(m)s",
                    "aplica una paleta armónica de Wada a las capas",
                    "muéstrame paletas de Wada %(m)s", "¿qué combinaciones de Sanzo Wada hay %(m)s?",
                    "enséñame la combinación %(p)d de Wada", "busca paletas de Wada %(m)s de 3 colores"],
             "en": ["apply Wada combination %(p)d to %(l)s", "style the map with %(m)s Wada colours",
                    "show me Sanzo Wada palettes with %(m)s colours", "use Wada palette %(p)d on %(a)s and %(b)s"],
             "pt": ["aplique a paleta %(p)d de Wada em %(l)s", "mostre paletas de Wada %(m)s",
                    "estilize o mapa com cores de Wada %(m)s"],
             "fr": ["applique la combinaison %(p)d de Wada à %(l)s", "montre des palettes de Wada %(m)s",
                    "stylise la carte avec des couleurs de Wada %(m)s"]}[lang]
        text = rng.choice(T) % {"p": pid, "l": lyr, "a": two[0], "b": two[1], "m": mood}
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] not in ("apply_color_palette", "find_color_palettes"):
            return None
        step = r[1]["steps"][0]
        conv.user(vary(text, rng) if lang == "es" else text)
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        a = step["args"]
        if step["tool"] == "find_color_palettes":
            intro = ("Busco combinaciones de color de Sanzo Wada.", "Looking for Sanzo Wada colour combinations.",
                     "Procuro combinações de cores de Sanzo Wada.",
                     "Je cherche des combinaisons de couleurs de Sanzo Wada.")[L]
            act(conv, intro, [{"tool": step["tool"], "args": a}])
            pals = W.find(a.get("query", ""), size=a.get("size"), limit=3)
            res = {"message": "Combinaciones de Sanzo Wada:\n\n" + "\n".join("- **%s**" % W.describe(p) for p in pals)}
            conv.results((step["tool"], True, res))
            ids = ", ".join(str(p["id"]) for p in pals)
            conv.assistant("answer", ("Te muestro las combinaciones %s de Sanzo Wada; dime cuál aplico.",
                                      "Here are Sanzo Wada combinations %s; tell me which one to apply.",
                                      "Aqui estão as combinações %s de Sanzo Wada; diga qual aplico.",
                                      "Voici les combinaisons %s de Sanzo Wada ; dis-moi laquelle appliquer.")[L] % ids)
            return conv
        intro = ("Aplico una combinación de Sanzo Wada.", "Applying a Sanzo Wada combination.",
                 "Aplico uma combinação de Sanzo Wada.", "J'applique une combinaison de Sanzo Wada.")[L]
        act(conv, intro, [{"tool": step["tool"], "args": a}])
        used = a.get("palette") or W.find(a.get("query", ""), limit=1)[0]["id"]
        targets = a.get("layers") or names
        res = {"message": "Apliqué la combinación n.º %d de Sanzo Wada:\n\n%s" % (
            used, "\n".join("- «%s»" % t for t in targets)), "palette": used}
        conv.results((step["tool"], True, res))
        conv.assistant("answer", ("Listo: apliqué la combinación n.º %d de Sanzo Wada a %s.",
                                  "Done: I applied Sanzo Wada combination No. %d to %s.",
                                  "Pronto: apliquei a combinação n.º %d de Sanzo Wada a %s.",
                                  "C'est fait : j'ai appliqué la combinaison n° %d de Sanzo Wada à %s.")[L] % (
            used, ", ".join(targets)))
        return conv

    def t_review(rng):
        """Revisor cartográfico (review_map / fix_map) y modo clase (set_class_mode / explain_last_steps), en
        es/en/pt/fr. El plan sale de las reglas del complemento, para que modelo y reglas coincidan."""
        from course_templates import _pick_lang
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.sample(["municipios", "rios", "estados", "localidades", "carreteras", "usv"],
                                             rng.randint(2, 4)))
        conv = Conv(proj, "course_review", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        T = {"es": ["revisa mi mapa", "¿qué le falta a mi mapa?", "¿está bien mi mapa?", "revisa el layout",
                    "haz una revisión cartográfica de mi mapa", "¿mi mapa sirve para daltónicos?", "corrige mi mapa",
                    "arregla el mapa", "agrega al layout lo que le falta", "corrige los colores para daltónicos",
                    "activa el modo clase", "desactiva el modo clase", "¿cómo lo hago a mano?",
                    "explícame lo que hiciste"],
             "en": ["review my map", "what is missing in my map?", "fix my map", "add what is missing to my layout",
                    "is my map colorblind friendly?", "turn on class mode", "how do I do it by hand?"],
             "pt": ["revise o meu mapa", "o que falta no meu mapa?", "corrija meu mapa", "ative o modo aula",
                    "como eu faço isso à mão?"],
             "fr": ["vérifie ma carte", "qu'est-ce qui manque à ma carte ?", "corrige ma carte",
                    "active le mode classe", "comment je le fais à la main ?"]}[lang]
        text = rng.choice(T)
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        tools = ("review_map", "fix_map", "set_class_mode", "explain_last_steps")
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] not in tools:
            return None
        step = r[1]["steps"][0]
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        conv.user(vary(text, rng) if lang == "es" else text)
        intro = {"review_map": ("Reviso el mapa como en una revisión de cartografía.", "Reviewing the map as in a "
                                "cartography review.", "Reviso o mapa como numa revisão de cartografia.",
                                "Je révise la carte comme dans une révision de cartographie."),
                 "fix_map": ("Reviso el mapa y corrijo lo que se puede arreglar solo.", "Reviewing the map and fixing "
                             "what can be fixed automatically.", "Reviso o mapa e corrijo o que dá para consertar.",
                             "Je révise la carte et corrige ce qui peut l'être."),
                 "set_class_mode": ("Cambio el modo clase.", "Changing class mode.", "Mudo o modo aula.",
                                    "Je change le mode classe."),
                 "explain_last_steps": ("Te explico lo que hice y cómo hacerlo a mano.", "I'll explain what I did "
                                        "and how to do it by hand.", "Explico o que fiz e como fazer à mão.",
                                        "Je t'explique ce que j'ai fait et comment le faire à la main.")}[step["tool"]][L]
        act(conv, intro, [{"tool": step["tool"], "args": step["args"]}])
        if step["tool"] in ("review_map", "fix_map"):
            fix = step["tool"] == "fix_map"
            msg = ("Revisé el layout «Mapa»: corregí 2 cosa(s) y quedan 1 por revisar.\n1. Corregido: Le faltaba la "
                   "escala: agregué una barra de escala en km.\n2. Corregido: Le faltaba el norte: agregué la flecha.\n"
                   "3. El mapa está en grados (EPSG:4326): la escala y las distancias no son reales.") if fix else \
                ("Revisé el layout «Mapa» y encontré 2 cosa(s) por mejorar:\n1. Falta la escala.\n2. Falta la flecha "
                 "de norte.\nDime «corrige mi mapa» y arreglo lo que se puede hacer solo.")
            conv.results((step["tool"], True, {"message": msg}))
            conv.assistant("answer", msg if L == 0 else (
                ("I reviewed the map: I added the missing scale and north arrow; the map is still in degrees, use "
                 "EPSG:6372 or UTM.", "Revisei o mapa: adicionei a escala e o norte que faltavam; o mapa continua em "
                 "graus, use EPSG:6372 ou UTM.", "J'ai révisé la carte : j'ai ajouté l'échelle et le nord manquants ; "
                 "la carte est encore en degrés, utilise EPSG:6372 ou UTM.") if fix else
                ("I reviewed the map: the scale and the north arrow are missing. Tell me «fix my map» and I'll add "
                 "them.", "Revisei o mapa: faltam a escala e a seta do norte. Diga «corrija meu mapa» e eu as "
                 "adiciono.", "J'ai révisé la carte : il manque l'échelle et la flèche du nord. Dis-moi «corrige ma "
                 "carte» et je les ajoute."))[L - 1])
            return conv
        if step["tool"] == "set_class_mode":
            on = step["args"].get("enabled", True)
            msg = ("Modo clase activado: en cada paso te explico qué hago y por qué, y al final te doy los pasos "
                   "para hacerlo a mano en QGIS.") if on else "Modo clase desactivado."
            conv.results((step["tool"], True, {"message": msg}))
            conv.assistant("answer", msg if L == 0 else ((
                "Class mode on: I'll explain each step and give you the manual steps in QGIS at the end.",
                "Modo aula ativado: explico cada passo e no final dou os passos à mão no QGIS.",
                "Mode classe activé : j'explique chaque étape et je donne à la fin les étapes à la main dans QGIS.")
                if on else ("Class mode off.", "Modo aula desativado.", "Mode classe désactivé."))[L - 1])
            return conv
        msg = ("**Lo que hice y por qué:**\n1. Hice un área de influencia (buffer) de 500 m alrededor de «Ríos».\n\n"
               "**Para hacerlo tú en QGIS:**\n\n**Paso 1. Buffer**\n1. Menú Vectorial › Herramientas de geoproceso › "
               "Buffer.\n2. Pulsa Ejecutar.")
        conv.results((step["tool"], True, {"message": msg}))
        conv.assistant("answer", msg)
        return conv

    def t_normed(rng):
        """Plantilla de mapa con norma (create_normed_layout), en es/en/pt/fr. Plan desde las reglas del
        complemento (título, capa, escala, hoja y autor de la frase)."""
        from course_templates import _pick_lang
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.sample(["municipios", "rios", "estados", "localidades", "carreteras", "usv"],
                                             rng.randint(2, 4)))
        conv = Conv(proj, "course_norm", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        layer = rng.choice(proj.layers).name if proj.layers else "municipios"
        title = rng.choice(["Municipios de Colima", "Hidrografía de la cuenca", "Práctica 3: pendientes",
                            "Localidades de Tamaulipas", "Uso de suelo"])
        scale = rng.choice([20000, 50000, 100000, 250000])
        T = {"es": ["haz un mapa con norma", "crea un layout tipo INEGI", "arma la plantilla con norma cartográfica",
                    "quiero un mapa con mapa de ubicación y cuadrícula UTM",
                    "haz un layout con norma de la capa %s" % layer,
                    "crea un mapa con norma titulado «%s»" % title,
                    "haz el layout normado escala 1:%d" % scale,
                    "arma un mapa tipo INEGI en doble carta vertical elaborado por Jesús Mora",
                    "mapa con norma sin mapa de ubicación"],
             "en": ["make an INEGI-style map layout", "create a standard map layout with a locator map",
                    "make a map with an inset map titled \"%s\"" % title],
             "pt": ["faça um layout normatizado com mapa de localização", "crie um mapa no padrão do INEGI"],
             "fr": ["fais une mise en page normalisée avec carte de situation",
                    "crée une carte aux normes cartographiques"]}[lang]
        text = rng.choice(T)
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] != "create_normed_layout":
            return None
        step = r[1]["steps"][0]
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        conv.user(vary(text, rng) if lang == "es" else text)
        act(conv, ("Armo el mapa con norma cartográfica: marco, cuadrícula UTM, mapa de ubicación, simbología, "
                   "escalas, norte y créditos.", "Building the map to cartographic standard: neatline, UTM grid, "
                   "location map, legend, scales, north arrow and credits.", "Monto o mapa com norma cartográfica.",
                   "Je monte la carte selon les normes cartographiques.")[L],
            [{"tool": step["tool"], "args": step["args"]}])
        name = step["args"].get("title") or "Mapa de %s" % layer
        msg = ("Creé el layout con norma '%s' (carta horizontal, escala 1:%s) con marco, cuadrícula UTM cada 5 000 m, "
               "coordenadas geográficas, mapa de ubicación, título, simbología, escala gráfica y numérica, norte y "
               "créditos.") % (name, "{:,}".format(step["args"].get("scale") or 50000).replace(",", " "))
        conv.results((step["tool"], True, {"message": msg}))
        conv.assistant("answer", msg if L == 0 else (
            "I created the standard layout '%s' with UTM grid, location map, legend, scales, north arrow and credits."
            % name, "Criei o layout normatizado '%s' com grade UTM, mapa de localização, legenda, escalas, norte e "
            "créditos." % name, "J'ai créé la mise en page normalisée '%s' avec quadrillage UTM, carte de situation, "
            "légende, échelles, nord et crédits." % name)[L - 1])
        return conv

    def t_practice(rng):
        """Prácticas para alumnos (write_practice_sheet con los pasos de datos del tema), en es/en/pt/fr. Plan desde
        las reglas del complemento."""
        from course_templates import _pick_lang
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.sample(["municipios", "rios", "estados", "localidades"], rng.randint(1, 3)))
        conv = Conv(proj, "course_practice", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        chart = rng.choice(["F14B24", "G14D83", "F13D58", "E14A39", "F14C66"])
        station = rng.choice(["28001", "14066", "19049", "9020"])
        geo = rng.choice(["G14-C67", "G14-A61", "F14-D45"])
        T = {"es": ["arma una práctica de pendientes con la carta %s" % chart,
                    "prepara un ejercicio de relieve sombreado con la carta %s" % chart,
                    "haz una práctica de cuenca con la %s para mis alumnos" % chart,
                    "práctica de lectura de carta topográfica con la %s" % chart,
                    "arma una práctica de geología con la carta %s" % geo,
                    "prepara un ejercicio de clima con la estación %s" % station,
                    "práctica de pendientes con la carta %s profesor Jesús Mora" % chart],
             "en": ["make a slope exercise for my students with chart %s" % chart,
                    "prepare a climate exercise with station %s" % station],
             "pt": ["faça uma prática de relevo com a carta %s" % chart],
             "fr": ["prépare un TP de climat avec la station %s" % station]}[lang]
        text = rng.choice(T)
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][-1]["tool"] != "write_practice_sheet":
            return None
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        conv.user(vary(text, rng) if lang == "es" else text)
        act(conv, r[1]["message"] if L == 0 else ("Preparing the practice: I download and load the data and write "
                                                  "the sheet.", "Preparo a prática: baixo e carrego os dados e "
                                                  "escrevo a folha.", "Je prépare le TP : je télécharge les données "
                                                  "et j'écris la fiche.")[L - 1], r[1]["steps"])
        a = r[1]["steps"][-1]["args"]
        msg = ("Escribí la hoja de la práctica «Práctica %s %s» con 4 actividades, 3 preguntas y rúbrica: "
               "D:/Descargas/Practicas/practica/practica.pdf") % (a["topic"], ", ".join(a["codes"]))
        conv.results(*[(st["tool"], True, {"message": "Listo."}) for st in r[1]["steps"][:-1]],
                     ("write_practice_sheet", True, {"message": msg}))
        conv.assistant("answer", msg if L == 0 else (
            "The practice sheet is ready (PDF) and the data are loaded.", "A folha da prática está pronta (PDF) e os "
            "dados estão carregados.", "La fiche de TP est prête (PDF) et les données sont chargées.")[L - 1])
        return conv

    def t_sgm_layers(rng):
        """Cargar capas de cartas del SGM ya vectorizadas (load_sgm_layers): contactos, estructuras o fondo, de una
        clave, de la más reciente o de todas. Plan desde las reglas del complemento."""
        from course_templates import _pick_lang
        from owen.core import sgm as G
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.choice([["municipios"], ["rios", "estados"], ["localidades"]]))
        conv = Conv(proj, "course_sgm", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        rows = rng.sample([r for r in G.index().values() if r["escala"] == 50000], 3)
        codes = sorted(r["clave"] for r in rows)
        last = rng.choice(codes)
        proj.sgm = "Cartas geológicas del SGM descargadas: %s; la más reciente: %s" % (", ".join(codes), last)
        c = rng.choice(codes)
        T = {"es": ["carga los contactos de %(c)s", "agrega las estructuras de la carta geológica %(c)s",
                    "pon el fondo de %(c)s", "carga las fallas de la última carta geológica",
                    "quiero los contactos y el fondo de la carta geológica que acabas de descargar",
                    "carga todas las capas de la carta geológica %(c)s",
                    "agrega las estructuras geológicas de todas las cartas", "dame las fallas de %(c)s"],
             "en": ["load the contacts of geological map %(c)s", "add the faults of chart %(c)s"],
             "pt": ["carregue os contatos da carta geológica %(c)s", "adicione as falhas da carta %(c)s"],
             "fr": ["charge les contacts de la carte géologique %(c)s", "ajoute les failles de la carte %(c)s"]}[lang]
        text = rng.choice(T) % {"c": c}
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] != "load_sgm_layers":
            return None
        a = r[1]["steps"][0]["args"]
        conv.user(vary(text, rng) if lang == "es" else text)
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        act(conv, ("Cargo esas capas de la carta geológica sin volver a vectorizarla.",
                   "Loading those layers of the geological map without vectorizing it again.",
                   "Carrego essas camadas da carta geológica sem vetorizá-la de novo.",
                   "Je charge ces couches de la carte géologique sans la vectoriser à nouveau.")[L],
            [{"tool": "load_sgm_layers", "args": a}])
        which = a.get("codes") or codes
        label = {"contactos": "Contactos %s", "estructuras": "Estructuras %s", "fondo": "Carta %s (fondo)",
                 "datos estructurales": "Datos estructurales %s", "alteración": "Zonas de alteración %s"}
        names = ["«%s»" % (label[p_] % k) for k in which for p_ in a["what"].split(", ")]
        msg = "Cargué %d capa(s) del SGM: %s." % (len(names), ", ".join(names))
        conv.results(("load_sgm_layers", True, {"message": msg}))
        conv.assistant("answer", (msg, "I loaded %d SGM layer(s): %s." % (len(names), ", ".join(names)),
                                  "Carreguei %d camada(s) do SGM: %s." % (len(names), ", ".join(names)),
                                  "J'ai chargé %d couche(s) du SGM : %s." % (len(names), ", ".join(names)))[L])
        return conv

    def t_recipes(rng):
        """Recetas (2.31.0, sólo para la v8 con --tool-api 2): «usa la receta de pendientes con la carta F14B24»,
        «¿qué recetas hay?». El plan sale de las reglas del complemento (recipe_rules)."""
        from course_templates import _pick_lang
        from owen.core import recipes as R
        from owen.core import toolset
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        if toolset.DATASET_API < 2:       # el modelo v7 no conoce run_recipe
            return None
        kinds = rng.choice([["rios"], ["localidades"], ["cuenca"], ["municipios", "rios"], ["mde"], ["mde", "rios"]])
        proj = Project(rng, kinds=[k for k in kinds if k != "mde"] or ["cuenca"], raster=True if "mde" in kinds
                       else None)       # «mde» no es una capa vectorial de scenarios: es el ráster del proyecto
        conv = Conv(proj, "course_recipes", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        c = rng.choice(["F14B24", "H13A11", "E14A39", "G14C67", "F13D58", "E15C37", "F14D45"])
        g = rng.choice(["G14-C67", "G14-A61", "F14-D45", "E13-B89"])
        st = rng.choice(["28001", "28165", "16055", "14066", "19052"])
        t = rng.choice(["Cuenca del río Pánuco", "Práctica 3", "Uso de suelo de Colima", "Mapa de pendientes"])
        T = {"es": ["hazme un mapa de pendientes de la %(c)s", "saca las pendientes de la carta %(c)s",
                    "mapa de pendientes de %(c)s", "calcula las pendientes de la %(c)s", "haz el mapa de sombras de la %(c)s",
                    "relieve sombreado de la carta %(c)s", "mapa base de la carta %(c)s", "hazme un mapa base con la %(c)s",
                    "prepara una práctica para mis alumnos", "arma una práctica de cartografía titulada %(t)s",
                    "haz un layout completo para mis alumnos", "curvas de nivel y sombreado del mde cada 10 m",
                    "¿qué recetas hay?", "lista las recetas", "¿cuáles son tus recetas?",
                    "usa la receta de pendientes con la carta %(c)s", "receta pendientes_carta %(c)s",
                    "haz la receta de sombreado de la carta %(c)s", "usa la receta mapa_base_carta con %(c)s",
                    "ejecuta la receta geologia_carta con la %(g)s", "usa la receta clima_estacion de la estación %(s)s",
                    "usa la receta practica_alumnos con título %(t)s", "usa la receta curvas_de_mde de la capa mde cada 10 m"],
             "en": ["make a slope map of chart %(c)s", "hillshade of chart %(c)s", "base map of chart %(c)s",
                    "prepare a practice for my students", "what recipes do you have?", "list the recipes",
                    "use the slope recipe with chart %(c)s",
                    "run the recipe sombreado_carta for %(c)s", "use the recipe clima_estacion for station %(s)s"],
             "pt": ["faça um mapa de declividade da carta %(c)s", "prepare uma prática para meus alunos",
                    "quais receitas você tem?", "use a receita pendientes_carta com a carta %(c)s",
                    "use a receita mapa_base_carta com %(c)s"],
             "fr": ["fais une carte des pentes de la carte %(c)s", "prépare un exercice pour mes élèves",
                    "quelles recettes as-tu ?", "utilise la recette sombreado_carta pour %(c)s",
                    "utilise la recette pendientes_carta pour la carte %(c)s"]}[lang]
        text = rng.choice(T) % {"c": c, "g": g, "s": st, "t": t}
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] not in toolset.RECIPE_TOOLS:
            return None
        step = r[1]["steps"][0]
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        conv.user(vary(text, rng) if lang == "es" else text)
        if step["tool"] == "list_recipes":
            act(conv, ("Te muestro las recetas.", "Here are the recipes.", "Mostro as receitas.",
                       "Voici les recettes.")[L], [step])
            cat = R.catalog()
            conv.results(("list_recipes", True, {"recipes": cat, "message": "Recetas: " + "; ".join(
                "%s (%s)" % (x["name"], x["title"]) for x in cat)}))
            conv.assistant("answer", ("Tengo estas recetas:\n", "I have these recipes:\n", "Tenho estas receitas:\n",
                                      "J'ai ces recettes :\n")[L] + "\n".join(
                "- %s: %s" % (x["name"], x["title"]) for x in cat))
            return conv
        rec = R.find(step["args"]["name"])
        intro = r[1].get("message") if L == 0 else None
        act(conv, intro or ("Uso la receta «%s».", "Using the recipe «%s».", "Uso a receita «%s».",
                            "J'utilise la recette «%s».")[L] % rec["title"], [step])
        conv.results(("run_recipe", True, {"message": "\n".join("%s: listo" % s["tool"] for s in rec["steps"])}))
        conv.assistant("answer", ("Listo: hice la receta «%s» (%d pasos).", "Done: I ran the recipe «%s» (%d steps).",
                                  "Pronto: fiz a receita «%s» (%d passos).",
                                  "C'est fait : j'ai suivi la recette «%s» (%d étapes).")[L] % (
            rec["title"], len(rec["steps"])))
        return conv

    def t_wdpa(rng):
        proj = Project(rng, kinds=["cuenca"])
        conv = Conv(proj, "wdpa_local", rng)
        conv.user("filtra WDPA para el país PER")
        conv.assistant("ask", "Carga una capa local de polígonos WDPA con los campos ISO3 e IUCN_CAT.")
        return conv

    def t_open_features(rng):
        proj = Project(rng, kinds=["cuenca"])
        conv = Conv(proj, "open_features", rng)
        area = proj.vector()[0]
        label, tool, args = rng.choice([("calles de OSM", "download_osm", {"themes": ["calles"]}),
                                        ("aves de GBIF", "download_biodiversity", {"source": "gbif", "taxon": "aves"})])
        args["area"] = area.id
        conv.user("descarga %s de %s" % (label, area.name))
        act(conv, "Consulto el área.", [{"tool": tool, "args": args}])
        msg = "Descarga de %s terminada. Revisa las fuentes en LEEME." % label
        conv.results((tool, True, {"message": msg}))
        conv.assistant("answer", msg)
        return conv

    def t_mexico(rng):
        """Marco Geoestadístico (estados, municipios, localidades, AGEB de cualquier estado, edición más reciente) y
        Continuo de Elevaciones Mexicano por carta, estado o área. Plan desde las reglas del complemento."""
        from course_templates import _pick_lang
        from owen.core import marco as M
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.choice([["rios"], ["localidades"], ["cuenca"]]))
        conv = Conv(proj, "course_mexico", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        st = rng.choice(M.STATES)
        e = st[2]
        code = rng.choice(["F14B24", "H13A11", "E14A39", "G14C67", "F13D58", "E15C37"])
        T = {"es": ["descarga los municipios de %(e)s", "baja los estados y municipios de %(e)s",
                    "descarga las localidades y AGEB de %(e)s", "quiero los municipios de %(e)s",
                    "descarga los estados de México", "descarga los municipios de todo el país",
                    "descarga el MDE de la carta %(c)s", "baja el continuo de elevaciones de %(e)s",
                    "descarga el CEM de la cuenca", "descarga el modelo digital de elevación de la carta %(c)s"],
             "en": ["download the municipalities of %(e)s", "download the states of Mexico",
                    "download the DEM of chart %(c)s", "download the elevation model of %(e)s"],
             "pt": ["baixe os municípios de %(e)s", "baixe o modelo digital de elevação da carta %(c)s"],
             "fr": ["télécharge les communes de %(e)s", "télécharge le modèle numérique de terrain de la carte "
                                                       "%(c)s"]}[lang]
        text = rng.choice(T) % {"e": e, "c": code}
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] not in ("download_marco_geo", "download_cem"):
            return None
        step = r[1]["steps"][0]
        tool, a = step["tool"], step["args"]
        conv.user(vary(text, rng) if lang == "es" else text)
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        if tool == "download_marco_geo":
            say = ("Descargo de INEGI el Marco Geoestadístico más reciente y cargo esas capas.",
                   "Downloading the latest INEGI Geostatistical Framework and loading those layers.",
                   "Baixo do INEGI o Marco Geoestatístico mais recente e carrego essas camadas.",
                   "Je télécharge le Cadre géostatistique le plus récent de l'INEGI et je charge ces couches.")[L]
            names = ["«%s de %s»" % (M.LEVELS[l][1], s_) for s_ in a["states"] for l in a["levels"]]
            msg = "Marco Geoestadístico de INEGI, edición más reciente. Capas en el mapa: %s." % ", ".join(names)
        else:
            say = ("Descargo el Continuo de Elevaciones Mexicano de INEGI, recortado a esa zona.",
                   "Downloading INEGI's Mexican Elevation Continuum, clipped to that area.",
                   "Baixo o Contínuo de Elevações Mexicano do INEGI, recortado para essa área.",
                   "Je télécharge le Continuum d'élévations mexicain de l'INEGI, découpé sur cette zone.")[L]
            where = ", ".join(a.get("codes") or []) or a.get("state") or "el área"
            msg = "Continuo de Elevaciones Mexicano 4.0 (15 m): recorte de %s cargado como «MDE CEM %s»." % (
                where, where)
        act(conv, say, [{"tool": tool, "args": a}])
        conv.results((tool, True, {"message": msg}))
        conv.assistant("answer", (msg, msg, msg, msg)[L])
        return conv

    def t_world_census(rng):
        conv = Conv(Project(rng, kinds=["cuenca"]), "world_census", rng)
        country, level, iso = rng.choice([("Brasil", "estados", "br"), ("Chile", "regiones", "cl"),
                                          ("Colombia", "departamentos", "co"), ("Brasil", "sectores", "br")])
        args = {"country": iso, "level": level, "variable": "poblacion"}
        if level == "sectores":
            args["code"] = rng.choice(["3127909", "3166600"])
        conv.user(("descarga el censo de %s por %s " % (country, level) + args.get("code", "")).strip())
        tool = "download_census_country"
        act(conv, "Preparo el mapa del censo.",
            [{"tool": tool, "args": args}])
        msg = "Mapa de población de %s por %s." % (country, level)
        conv.results((tool, True, {"message": msg}))
        conv.assistant("answer", msg)
        return conv

    def t_census(rng):
        """Censo de Población y Vivienda de INEGI unido al Marco Geoestadístico: variable + estado + nivel. Plan desde
        las reglas del complemento."""
        from course_templates import _pick_lang
        from owen.core import censo as CE, marco as M
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.choice([["rios"], ["localidades"], ["municipios"]]))
        conv = Conv(proj, "course_census", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        e = rng.choice(M.STATES)[2]
        V = {"es": ["población", "población indígena", "viviendas sin agua", "viviendas con internet", "escolaridad",
                    "adultos mayores", "desocupados", "viviendas sin drenaje", "mujeres", "habitantes"],
             "en": ["population", "indigenous population", "homes with internet", "schooling", "elderly"],
             "pt": ["população", "população indígena", "escolaridade", "idosos"],
             "fr": ["population", "scolarité", "personnes âgées"]}[lang]
        P = {"es": ["por municipio", "por localidad", "por AGEB", "por manzana"],
             "en": ["by municipality", "by locality", "by AGEB", "by block"],
             "pt": ["por município", "por localidade", "por AGEB"], "fr": ["par commune", "par localité", "par AGEB"]}[lang]
        T = {"es": ["%(v)s %(p)s de %(e)s", "mapa de %(v)s %(p)s de %(e)s", "descarga el censo de %(e)s %(p)s",
                    "dame %(v)s %(p)s de %(e)s", "quiero los datos del censo de %(e)s", "¿qué datos del censo tengo?"],
             "en": ["%(v)s %(p)s of %(e)s", "map of %(v)s %(p)s of %(e)s", "download the census of %(e)s %(p)s"],
             "pt": ["%(v)s %(p)s de %(e)s", "mapa de %(v)s %(p)s de %(e)s", "baixe o censo de %(e)s %(p)s"],
             "fr": ["%(v)s %(p)s de %(e)s", "carte de la %(v)s %(p)s de %(e)s", "télécharge le recensement de %(e)s "
                                                                              "%(p)s"]}[lang]
        text = rng.choice(T) % {"v": rng.choice(V), "p": rng.choice(P), "e": e}
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] not in ("download_census", "list_census_downloads"):
            return None
        step = r[1]["steps"][0]
        tool, a = step["tool"], step["args"]
        conv.user(vary(text, rng) if lang == "es" else text)
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        if tool == "list_census_downloads":
            act(conv, ("Reviso los datos del Censo descargados.", "Checking the downloaded Census data.",
                       "Verifico os dados do Censo baixados.", "Je vérifie les données du recensement.")[L], [step])
            msg = "Censo descargado: %s (cpv2020): municipios, localidades" % e
            conv.results((tool, True, {"message": msg}))
            conv.assistant("answer", msg)
            return conv
        say = ("Bajo el Censo de INEGI y lo uno al Marco Geoestadístico para el mapa.",
               "Downloading INEGI's Census and joining it to the Geostatistical Framework for the map.",
               "Baixo o Censo do INEGI e o uno ao Marco Geoestatístico para o mapa.",
               "Je télécharge le recensement de l'INEGI et je le joins au Cadre géostatistique pour la carte.")[L]
        per = {"municipios": "por municipio", "localidades": "por localidad", "ageb": "por AGEB",
               "manzanas": "por manzana"}[a["level"]]
        cols = a.get("variables") or ["POBTOT"]
        field = CE.style_field(cols)
        what = "densidad de población" if field == "DENS" else (
            "% " + CE.LABEL[field[4:]] if field.startswith("PCT_") else CE.LABEL[field])
        names = ["«Censo 2020 %s, %s»" % (per, s_) for s_ in a["states"]]
        msg = "Censo de Población y Vivienda 2020 de INEGI, %s. En el mapa: %s, coloreada por %s." % (
            per, ", ".join(names), what)
        act(conv, say, [{"tool": tool, "args": a}])
        conv.results((tool, True, {"message": msg}))
        conv.assistant("answer", msg)
        return conv

    def t_landuse(rng):
        """Uso del suelo y vegetación de INEGI 1:250 000 (serie más reciente) por carta 1:50 000 o 1:250 000, estado o
        área. Plan desde las reglas del complemento."""
        from course_templates import _pick_lang
        from owen.core import marco as M
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.choice([["rios"], ["cuenca"], ["municipios"]]))
        conv = Conv(proj, "course_landuse", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        e = rng.choice(M.STATES)[2]
        c = rng.choice(["F14B24", "H13A11", "E14A39", "G14C67", "F13D58", "E15C37", "F14-6", "E13-3", "G14-2", "F13-9"])
        T = {"es": ["descarga el uso de suelo de la carta %(c)s", "uso de suelo y vegetación de %(e)s",
                    "mapa de uso del suelo de la %(c)s", "baja el uso de suelo de %(e)s", "dame el uso de suelo de la cuenca",
                    "el uso de suelo de %(e)s", "quiero la vegetación y uso de suelo de la carta %(c)s",
                    "¿qué uso de suelo tengo descargado?"],
             "en": ["land use of chart %(c)s", "download the land use of %(e)s", "land cover map of %(e)s"],
             "pt": ["uso do solo de %(e)s", "baixe o uso do solo da carta %(c)s"],
             "fr": ["occupation du sol de la carte %(c)s", "télécharge l'occupation du sol de %(e)s"]}[lang]
        text = rng.choice(T) % {"c": c, "e": e}
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] not in ("download_land_use", "list_land_use_downloads"):
            return None
        step = r[1]["steps"][0]
        tool, a = step["tool"], step["args"]
        conv.user(vary(text, rng) if lang == "es" else text)
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        if tool == "list_land_use_downloads":
            act(conv, ("Reviso el uso del suelo descargado.", "Checking the downloaded land use.",
                       "Verifico o uso do solo baixado.", "Je vérifie l'occupation du sol téléchargée.")[L], [step])
            msg = "Uso del suelo y vegetación: %s (Serie VIII). Capa nacional descargada: Serie VIII." % c
            conv.results((tool, True, {"message": msg}))
            conv.assistant("answer", msg)
            return conv
        say = ("Descargo el uso del suelo y vegetación de INEGI (la serie más reciente) recortado a esa zona.",
               "Downloading INEGI's land use and vegetation (latest series) clipped to that area.",
               "Baixo o uso do solo e vegetação do INEGI (a série mais recente) recortado para essa área.",
               "Je télécharge l'occupation du sol de l'INEGI (la série la plus récente) découpée sur cette zone.")[L]
        where = ", ".join(a.get("codes") or []) or a.get("state") or "Cuenca"
        msg = ("Uso del suelo y vegetación de INEGI, escala 1:250 000 (Serie VIII): 1 recorte(s).\n- %s: %d polígonos. "
               "Lo que más hay: agricultura de temporal, selva caducifolia, pastizal cultivado." % (
                   where, rng.randint(40, 900)))
        act(conv, say, [{"tool": tool, "args": a}])
        conv.results((tool, True, {"message": msg}))
        conv.assistant("answer", msg)
        return conv

    def t_conabio(rng):
        """Capas de CONABIO (ANP, regiones prioritarias, ecorregiones, AICAS, Ramsar) por carta, estado, área o todo el
        país. Plan desde las reglas del complemento."""
        from course_templates import _pick_lang
        from owen.core import conabio as CB
        from owen.core import marco as M
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.choice([["rios"], ["cuenca"], ["municipios"]]))
        conv = Conv(proj, "course_conabio", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        e = rng.choice(M.STATES)[2]
        c = rng.choice(["F14B24", "H13A11", "E14A39", "G14C67", "F13D58", "E13B35", "F14-6", "E13-3", "G14-2", "F13-9"])
        t = rng.choice(["las áreas naturales protegidas", "las ANP", "las regiones terrestres prioritarias",
                        "las regiones hidrológicas prioritarias", "las ecorregiones", "los sitios Ramsar", "las AICAS",
                        "las ANP estatales", "los parques nacionales", "las regiones marinas prioritarias",
                        "las ANP y las regiones terrestres prioritarias"])
        T = {"es": ["descarga %(t)s de %(e)s", "%(t)s de la carta %(c)s", "baja %(t)s de la %(c)s", "dame %(t)s de la cuenca",
                    "quiero %(t)s de todo el país", "%(t)s de México", "¿qué capas de CONABIO tengo descargadas?",
                    "descarga de CONABIO %(t)s de %(e)s"],
             "en": ["download the protected areas of %(e)s", "ramsar sites of chart %(c)s", "ecoregions of %(e)s"],
             "pt": ["baixe as áreas naturais protegidas de %(e)s", "áreas protegidas da carta %(c)s"],
             "fr": ["télécharge les aires protégées de %(e)s", "sites ramsar de la carte %(c)s"]}[lang]
        text = rng.choice(T) % {"c": c, "e": e, "t": t}
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] not in ("download_conabio", "list_conabio_downloads"):
            return None
        step = r[1]["steps"][0]
        tool, a = step["tool"], step["args"]
        conv.user(vary(text, rng) if lang == "es" else text)
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        if tool == "list_conabio_downloads":
            act(conv, ("Reviso las capas de CONABIO descargadas.", "Checking the downloaded CONABIO layers.",
                       "Verifico as camadas da CONABIO baixadas.", "Je vérifie les couches de la CONABIO téléchargées.")[L],
                [step])
            msg = "Capas de CONABIO:\n- **Áreas naturales protegidas federales** de %s\n- **Sitios Ramsar** de %s" % (e, c)
            conv.results((tool, True, {"message": msg}))
            conv.assistant("answer", msg)
            return conv
        say = ("Descargo esas capas de CONABIO para la zona.", "Downloading those CONABIO layers for the area.",
               "Baixo essas camadas da CONABIO para a área.", "Je télécharge ces couches de la CONABIO pour la zone.")[L]
        where = " ".join(a.get("codes") or []) or a.get("state") or "Cuenca"
        lines = ["Capas de CONABIO para %s:" % where]
        for k in a["themes"]:
            lines.append("- %s: %d." % (CB.THEME[k]["name"], rng.randint(1, 40)))
        msg = "\n".join(lines + ["Fuente: geoportal de CONABIO (http://geoportal.conabio.gob.mx/)."])
        act(conv, say, [{"tool": tool, "args": a}])
        conv.results((tool, True, {"message": msg}))
        conv.assistant("answer", msg)
        return conv

    def t_ssn(rng):
        """Sismos del Servicio Sismológico Nacional: descargar por periodo, magnitud, profundidad y estado; recientes y
        fuertes; mapas (densidad, por estado, por año, perfil, gráficas) y resumen con recomendaciones. Plan desde las
        reglas del complemento (con o sin sismos ya descargados)."""
        from course_templates import _pick_lang
        from owen.core import marco as M
        from owen.core import ssn as SS
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.choice([["municipios"], ["estados"], ["rios", "estados"], ["localidades"]]))
        conv = Conv(proj, "course_ssn", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        e = rng.choice(["Guerrero", "Oaxaca", "Chiapas", "Michoacán", "Jalisco", "Colima", "Puebla", "Baja California",
                        "Sonora", "Veracruz", "Estado de México", "Ciudad de México", "Nayarit", "Sinaloa"])
        e2 = rng.choice(["Oaxaca", "Guerrero", "Chiapas", "Michoacán"])
        y1 = rng.randint(1999, 2020)
        y2 = rng.randint(y1, 2025)
        m = rng.choice(["4", "4.5", "5", "3.5", "6"])
        mes = rng.choice(["enero", "marzo", "junio", "septiembre", "octubre", "diciembre"])
        have = rng.random() < 0.35
        ctx_extra = ""
        if have:
            ctx_extra = SS.context_line([{"name": "Sismos %d–%d M≥%s (%s)" % (y1, y2, m, e), "time": 1}])
            proj.extra_context = [ctx_extra]
        T = {"es": ["descarga los sismos de %(e)s de %(y1)d a %(y2)d de magnitud %(m)s o más",
                    "sismos de %(e)s en %(mes)s de %(y1)d", "los temblores de esta semana", "¿cuál fue el último sismo?",
                    "los sismos de hoy en %(e)s", "sismos fuertes de México desde 1900", "terremotos históricos de %(e)s",
                    "haz un mapa de densidad de los sismos de %(e)s desde %(y1)d",
                    "sismos de %(e)s y %(e2)s de %(y1)d a %(y2)d mayores de %(m)s, haz el perfil de profundidad y dime "
                    "qué me recomiendas",
                    "descarga los sismos de %(y2)d de magnitud %(m)s o más y haz un mapa por estado",
                    "sismos de %(e)s a menos de 40 km de profundidad de los últimos 5 años",
                    "sismos intermedios de %(e)s de %(y1)d a %(y2)d con gráfica por año",
                    "mapa de sismos de México", "¿qué sismos tengo descargados?", "sismos del USGS de %(e)s en %(y2)d",
                    "mapa de densidad de los sismos", "haz el perfil de profundidad de los sismos",
                    "resume los sismos y dime qué me recomiendas", "sismos por estado",
                    "gráfica de Gutenberg-Richter de los sismos", "mapa de los sismos por año",
                    "descarga el catálogo oficial del SSN de %(e)s de %(y2)d de magnitud 2 o más",
                    "sismos de %(e)s de %(y1)d a %(y2)d del catálogo completo del SSN",
                    "baja los sismos de %(e)s de %(y2)d con el captcha del SSN"],
             "en": ["download the earthquakes of %(e)s from %(y1)d to %(y2)d magnitude greater than %(m)s",
                    "earthquakes of this week", "strong earthquakes of Mexico since 1900",
                    "make a density map of the earthquakes of %(e)s since %(y1)d"],
             "pt": ["baixe os terremotos de %(e)s de %(y1)d a %(y2)d", "terremotos de hoje",
                    "faça um mapa de densidade dos terremotos de %(e)s desde %(y1)d"],
             "fr": ["télécharge les séismes de %(e)s depuis %(y1)d", "séismes de cette semaine",
                    "fais une carte de densité des séismes de %(e)s depuis %(y1)d"]}[lang]
        text = rng.choice(T) % {"e": e, "e2": e2, "y1": y1, "y2": y2, "m": m, "mes": mes}
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] not in ("download_ssn_quakes", "make_quake_map",
                                                                         "quake_summary", "list_ssn_downloads"):
            return None
        steps = r[1]["steps"]
        conv.user(vary(text, rng) if lang == "es" else text)
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        say = r[1]["message"] if L == 0 else ("I'll get those earthquakes from Mexico's National Seismological Service.",
                                              "Vou buscar esses sismos do Serviço Sismológico Nacional do México.",
                                              "Je récupère ces séismes du Service sismologique national du Mexique.")[L - 1]
        act(conv, say, [{"tool": x["tool"], "args": x["args"]} for x in steps])
        n = rng.randint(30, 9000)
        res = []
        for x in steps:
            t, a = x["tool"], x["args"]
            if t == "download_ssn_quakes":
                where = " y ".join(a.get("states") or []) or "México"
                big = rng.uniform(5.5, 8.2)
                msg = ("**%s sismos** en %s, del %s al %s.\n- Magnitudes de %s a %.1f.\n- El mayor: M%.1f, %s.\n"
                       "**Te recomiendo:**\n1. El **mapa de densidad** muestra mejor dónde se concentran.\n2. Un "
                       "**perfil de profundidad** perpendicular a la costa muestra la placa de Cocos." % (
                           "{:,}".format(n), where, a.get("start", "%d-01-01" % y1), a.get("end", "2026-12-16"),
                           a.get("min_mag", 3.0), big, big, where))
            elif t == "make_quake_map":
                k = a.get("kind", "magnitud")
                msg = {"densidad": "Mapa de densidad (calor) de los sismos: lo más claro es donde se concentran.",
                       "estado": "Mapa de sismos por estado. Más sismos: Oaxaca %d, Guerrero %d." % (n // 2, n // 4),
                       "tiempo": "Mapa por año (colores de los más viejos a los más nuevos) y controlador temporal.",
                       "grafica": "Hice 2 gráficas: sismos por año y Gutenberg-Richter.",
                       "perfil": "Perfil de profundidad de %d sismos a lo largo de 600 km; los sismos se hunden hacia "
                                 "tierra: es la placa de Cocos." % (n // 2),
                       "profundidad": "Mapa por profundidad de los sismos.",
                       "magnitud": "Mapa por magnitud: tamaño = magnitud, color = profundidad."}[k]
            elif t == "quake_summary":
                msg = ("**%s sismos**; completo desde M3.4; valor b = 1.02.\n**Te recomiendo:**\n1. Mapa de densidad.\n"
                       "2. Perfil de profundidad." % "{:,}".format(n))
            else:
                msg = "Sismos del SSN:\n- **Sismos %d–%d M≥%s (%s)** — %d sismos" % (y1, y2, m, e, n)
            res.append((t, True, {"message": msg}))
        conv.results(*res)
        conv.assistant("answer", "\n\n".join(x[2]["message"] for x in res) if L == 0 else
                       ("Done.", "Pronto.", "C'est fait.")[L - 1] + " " + res[0][2]["message"])
        return conv

    def t_countries(rng):
        """Cartografía de otros países por hoja: descargar (y cargar) y cargar de la más reciente. Plan desde las
        reglas del complemento."""
        from course_templates import _pick_lang
        from owen.core import countries as K
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.choice([["municipios"], ["rios", "estados"], ["localidades"]]))
        conv = Conv(proj, "course_countries", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        samples = {"pe": ["24-k", "28-s", "13-f", "30-x", "21-i"], "ar": ["3560-34-3", "3972-34", "3166-II", "2569-4"],
                   "br": ["SF-23-Y-C-IV", "SA-23-Y-D-II", "SD-22-X-A", "SG-22-X-B-V"], "co": ["245", "189", "303", "120"]}
        key = rng.choice(list(samples))
        code = rng.choice(samples[key])
        name = K.COUNTRIES[key]["name"]
        theme = rng.choice(list(K.COUNTRIES[key]["themes"]))
        w = {"es": {"rios": "los ríos", "agua": "los cuerpos de agua", "vias": "las vías", "ferro": "las vías férreas",
                    "localidades": "las localidades", "curvas": "las curvas de nivel", "cotas": "los puntos acotados",
                    "vegetacion": "la vegetación", "limites": "los límites", "construcciones": "las construcciones"},
             "en": {"rios": "the rivers", "agua": "the lakes", "vias": "the roads", "ferro": "the railways",
                    "localidades": "the towns", "curvas": "the contour lines", "cotas": "the spot heights",
                    "vegetacion": "the vegetation", "limites": "the boundaries", "construcciones": "the buildings"},
             "pt": {"rios": "os rios", "agua": "as lagoas", "vias": "as rodovias", "ferro": "as ferrovias",
                    "localidades": "as cidades", "curvas": "as curvas de nível", "cotas": "os pontos cotados",
                    "vegetacion": "a vegetação", "limites": "os limites", "construcciones": "as edificações"},
             "fr": {"rios": "les rivières", "agua": "les lacs", "vias": "les routes", "ferro": "les chemins de fer",
                    "localidades": "les villes", "curvas": "les courbes de niveau", "cotas": "les points cotés",
                    "vegetacion": "la végétation", "limites": "les limites", "construcciones": "les bâtiments"}}[lang][theme]
        unit = {"pe": "hoja", "ar": "carta", "br": "folha", "co": "plancha"}[key]
        cname = {"es": name, "en": {"Perú": "Peru", "Brasil": "Brazil"}.get(name, name),
                 "pt": {"Perú": "Peru", "Colombia": "Colômbia"}.get(name, name),
                 "fr": {"Perú": "Pérou", "Brasil": "Brésil", "Colombia": "Colombie", "Argentina": "Argentine"}.get(
                     name, name)}[lang]
        proj.countries = "Hojas descargadas de otros países (usa load_country_layers): %s %s" % (name, code)
        T = {"es": ["descarga la %(u)s %(c)s de %(n)s", "bájame la %(u)s %(c)s de %(n)s y cárgame %(t)s",
                    "descarga la %(u)s %(c)s de %(n)s con sus %(tt)s", "carga %(t)s de la última hoja",
                    "agrega %(t)s de la hoja de %(n)s", "¿qué hojas de %(n)s tengo descargadas?",
                    "descarga %(t)s de la %(u)s %(c)s de %(n)s", "muestra el índice de %(u)ss de %(n)s",
                    "pon en el mapa el índice de hojas de %(n)s", "descarga las %(u)ss seleccionadas de %(n)s"],
             "en": ["download sheet %(c)s from %(n)s", "load %(t)s of the latest sheet",
                    "show the sheet index of %(n)s"],
             "pt": ["baixe a folha %(c)s de %(n)s", "carregue %(t)s da última folha",
                    "mostre o índice de folhas de %(n)s"],
             "fr": ["télécharge la feuille %(c)s du %(n)s", "charge %(t)s de la dernière feuille",
                    "affiche le tableau d'assemblage du %(n)s"]}[lang]
        text = rng.choice(T) % {"u": unit, "c": code, "n": cname, "t": w, "tt": w.split(" ", 1)[1]}
        ctx = proj.context() + "\n" + proj.countries
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or not r[1]["steps"][0]["tool"].endswith(("country_sheets", "country_layers",
                                                                               "country_downloads", "country_index")):
            return None
        steps = r[1]["steps"]
        conv.user(vary(text, rng) if lang == "es" else text)
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        first = steps[0]["tool"]
        intro = {"download_country_sheets": ("I'll download that sheet.", "Vou baixar essa folha.",
                                             "Je télécharge cette feuille."),
                 "load_country_layers": ("Loading those layers from the downloaded sheet.",
                                         "Carrego essas camadas da folha baixada.",
                                         "Je charge ces couches de la feuille téléchargée."),
                 "list_country_downloads": ("Checking the downloaded sheets.", "Vejo as folhas baixadas.",
                                            "Je vérifie les feuilles téléchargées."),
                 "show_country_index": ("Putting the sheet index on the map.", "Coloco o índice de folhas no mapa.",
                                        "Je mets l'index des feuilles sur la carte.")}[first]
        act(conv, r[1]["message"] if L == 0 else intro[L - 1],
            [{"tool": s_["tool"], "args": s_["args"]} for s_ in steps])
        res = []
        for s_ in steps:
            if s_["tool"] == "download_country_sheets":
                res.append((s_["tool"], True, {"message": "Descargué 1 %s(s) de %s." % (unit, name)}))
            elif s_["tool"] == "load_country_layers":
                res.append((s_["tool"], True, {"message": "Cargué 1 capa(s): «%s %s (%s)»." % (
                    K.THEMES[theme][0], code, name)}))
            else:
                res.append((s_["tool"], True, {"message": "Hojas descargadas de otros países:\n\n- %s %s" % (
                    name, code)}))
        conv.results(*res)
        conv.assistant("answer", " ".join(m[2]["message"] for m in res) if L == 0 else
                       ("Done.", "Pronto.", "C'est fait.")[L - 1] + " " + " ".join(m[2]["message"] for m in res))
        return conv

    def t_population(rng):
        """Mapas de población de todo México (2.39.x): absoluta/relativa, crecimiento 2010-2020, pirámide, urbana,
        indígena, afromexicana, saldo migratorio, PEA y cualquier variable del Censo en todo el país o en varios
        estados. Owen baja de INEGI lo que falte (una vez) y hace el mapa. Plan desde las reglas del complemento."""
        from course_templates import _pick_lang
        from owen.core import poblacion as PO
        from owen.providers.rules import parse_intent
        from owen.providers.translate_rules import to_spanish
        proj = Project(rng, kinds=rng.choice([["rios"], ["estados"], ["municipios"], ["localidades"]]))
        conv = Conv(proj, "course_population", rng)
        lang = _pick_lang(rng)
        conv.lang = lang
        e = rng.choice(["Jalisco", "Nuevo León", "Oaxaca", "Chiapas", "Colima", "Yucatán", "Sonora", "Puebla",
                        "Guerrero", "Michoacán", "Querétaro", "Tamaulipas", "Veracruz", "Zacatecas"])
        e2 = rng.choice(["Colima", "Nayarit", "Durango", "Sinaloa", "Hidalgo", "Tlaxcala"])
        T = {"es": ["Población absoluta y relativa, 2020 (escala: estatal)", "hazme el mapa de densidad de población de México",
                    "Crecimiento de la población, 2010-2020 (escala: estatal)", "mapa del crecimiento de la población por municipio",
                    "pirámide de población de México", "pirámide de población de %(e)s", "haz la pirámide de edades de %(e)s",
                    "Población urbana, 2020 (escala: localidad)", "muestra la población urbana de México por estado",
                    "mapa de la población indígena de México por estado", "Población hablante de lengua indígena, 2020 (escala: municipal)",
                    "mapa de los afrodescendientes en México", "Población afromexicana, 2020 (escala: municipal)",
                    "quiero un mapa de la migración interna por estado", "Saldo neto migratorio, 2020 (escala: estatal)",
                    "dame el mapa de la PEA de México", "Población Económicamente Activa, 2020 (escala: estatal)",
                    "mapa de viviendas con internet de México por estado",
                    "haz un mapa del grado promedio de escolaridad por municipio de todo el país",
                    "mapa de viviendas sin agua de México por municipio",
                    "quiero el mapa de la población con discapacidad por estado",
                    "crecimiento de la población de %(e)s y %(e2)s por municipio",
                    "haz el mapa del crecimiento de la población de %(e)s", "mapa de la población urbana de %(e)s"],
             "en": ["population pyramid of Mexico", "map of population growth in Mexico by state",
                    "make a map of net migration in Mexico", "map of households with internet in Mexico by state",
                    "population density map of Mexico"],
             "pt": ["mapa da população urbana do México", "pirâmide etária do México",
                    "mapa do crescimento populacional do México por estado"],
             "fr": ["carte de la population afro-mexicaine", "pyramide des âges du Mexique",
                    "carte de la population urbaine du Mexique"]}[lang]
        text = rng.choice(T) % {"e": e, "e2": e2}
        ctx = proj.context()
        sp = text if lang == "es" else to_spanish(text, lang, ctx)
        r = parse_intent(sp or text, ctx)
        if not r or r[0] != "plan" or r[1]["steps"][0]["tool"] != "make_population_map":
            return None
        step = r[1]["steps"][0]
        a = step["args"]
        conv.user(vary(text, rng) if lang == "es" else text)
        L = {"es": 0, "en": 1, "pt": 2, "fr": 3}[lang]
        act(conv, ("Hago el mapa con los datos del Censo de INEGI (bajo lo que falte una sola vez).",
                   "Making the map with INEGI's Census data (downloading what is missing only once).",
                   "Faço o mapa com os dados do Censo do INEGI (baixo o que faltar uma só vez).",
                   "Je fais la carte avec les données du recensement de l'INEGI (je télécharge ce qui manque une "
                   "seule fois).")[L], [{"tool": "make_population_map", "args": a}])
        topic = a.get("topic")
        first = ("Bajé de INEGI (sólo esta vez; quedan en D:/Descargas/INEGI_Censo/nacional): ITER 2020 nacional.\n\n"
                 if rng.random() < 0.4 else "")
        if topic == "piramide":
            st = a.get("state") or "Estados Unidos Mexicanos"
            msg = first + ("Pirámide de población 2020 de %s:\n- 0 a 14 años: %d %%; 15 a 64: %d %%; 65 y más: %d %%.\n"
                           "Imagen: D:/Descargas/INEGI_Censo/mapas_mexico/piramide.png" % (
                               st, rng.randint(22, 30), rng.randint(62, 68), rng.randint(6, 11)))
        else:
            lv = a.get("level") or PO.level_for(topic, variable=a.get("variable"))
            try:
                title = PO.title_for(topic, variable=a.get("variable"))
            except Exception:  # noqa: BLE001
                title = "Mapa de población"
            per = {"estados": "por estado", "municipios": "por municipio", "localidades": "por localidad"}.get(lv, "")
            msg = first + "Mapa listo: «%s» (%s).\nArchivo: D:/Descargas/INEGI_Censo/mapas_mexico/%s_%s.gpkg\n" \
                "Para imprimirlo pídeme «haz el mapa con norma»." % (title, per, a.get("variable") or topic, lv)
        conv.results(("make_population_map", True, {"message": msg}))
        conv.assistant("answer", msg)
        return conv

    def t_lab(rng):
        """Ejercicios tipo «Laboratorio de SIG 1» (2.42.0) con datos SIEMPRE distintos: otro estado u otro país,
        otros nombres de capas y de campos. Marcadores, visibilidad por escala, relaciones, formato condicional,
        alias, calculadora de campos, selección por atributos y por ubicación, diagramas, capa vacía, cruces,
        disolver sumando, mar territorial, kernel, reclasificar, ráster a polígonos, tabla dinámica, barras apiladas,
        tabla en el layout. Plan desde las reglas del complemento (lab_rules)."""
        from scenarios import _layer_id
        from owen.providers.rules import parse_intent

        class L:
            def __init__(self, name, geom, fields, count, crs):
                self.name, self.geometry, self.count, self.crs = name, geom, count, crs
                self.id = _layer_id(name, rng)
                self.fields = [(f, t, "") for f, t in fields]
                self.visible = True
                self.kind = "tabla" if geom == "NoGeometry" else "lab"

            def describe(self):
                fs = ", ".join("%s:%s" % (n, t) for n, t, _r in self.fields)
                if self.geometry == "raster":
                    return "- %s [id=%s] raster, SRC %s, visible, 1 banda" % (self.name, self.id, self.crs)
                if self.geometry == "NoGeometry":
                    return "- %s [id=%s] vector/NoGeometry, SRC ?, visible, %d entidades, campos: %s" % (
                        self.name, self.id, self.count, fs)
                return "- %s [id=%s] vector/%s, SRC %s, visible, %d entidades, campos: %s" % (
                    self.name, self.id, self.geometry, self.crs, self.count, fs)

        place = rng.choice([("Oaxaca", "oax"), ("Sonora", "son"), ("Yucatán", "yuc"), ("Chiapas", "chis"),
                            ("Guanajuato", "gto"), ("Nayarit", "nay"), ("Chile", "chl"), ("Colombia", "col"),
                            ("Perú", "per"), ("Corea del Sur", "kor")])
        pn, ab = place
        crs = rng.choice(["EPSG:6372", "EPSG:32614", "EPSG:32613", "EPSG:5179", "EPSG:32718", "EPSG:3116"])
        nm = rng.choice(["NOMGEO", "NOMBRE", "NOM_MUN", "NAME", "MUNICIPIO"])
        pop = rng.choice(["POBTOT", "POB_TOTAL", "POBLACION", "POB2020"])
        men, wom = rng.choice([("POBMAS", "POBFEM"), ("POB_HOM", "POB_MUJ"), ("HOMBRES", "MUJERES")])
        reg = rng.choice(["REGION", "DISTRITO", "PROVINCIA", "ZONA"])
        mun = L(rng.choice(["Municipios %s" % pn, "municipios_%s" % ab, "Comunas %s" % pn, "Division municipal"]),
                "MultiPolygon", [("fid", "Integer64"), ("CVEGEO", "String"), (nm, "String"), (pop, "Integer"),
                                 (men, "Integer"), (wom, "Integer"), ("HOGARES", "Integer"), (reg, "String")],
                rng.randint(20, 570), crs)
        ptname, ptfields = rng.choice([
            ("escuelas", [("fid", "Integer64"), ("NOMBRE", "String"), ("NIVEL", "String"), ("SOSTENIMIENTO", "String"),
                          ("MUNICIPIO", "String"), ("ALUMNOS", "Integer")]),
            ("hospitales", [("fid", "Integer64"), ("NOMBRE", "String"), ("TIPO", "String"), ("INSTITUCION", "String"),
                            ("MUNICIPIO", "String"), ("CAMAS", "Integer")]),
            ("pozos", [("fid", "Integer64"), ("CLAVE", "String"), ("USO", "String"), ("ACUIFERO", "String"),
                       ("MUNICIPIO", "String"), ("PROFUNDIDAD", "Real")]),
            ("localidades", [("fid", "Integer64"), ("NOM_LOC", "String"), ("AMBITO", "String"), ("MUNICIPIO", "String"),
                             (pop, "Integer"), (men, "Integer"), (wom, "Integer")])])
        pts = L(rng.choice([ptname, ptname.capitalize(), "%s_%s" % (ptname, ab)]), "Point", ptfields,
                rng.randint(40, 4000), crs)
        rv = L(rng.choice(["rios", "Hidrografia", "corrientes"]), "MultiLineString",
               [("fid", "Integer64"), ("NOMBRE", "String"), ("CONDICION", "String")], rng.randint(100, 3000), crs)
        rd = L(rng.choice(["carreteras", "Vias", "red vial", "autopistas"]), "MultiLineString",
               [("fid", "Integer64"), ("TIPO", "String"), ("CARRILES", "Integer")], rng.randint(100, 2000), crs)
        isl = L(rng.choice(["islas", "Islas %s" % pn, "islas_%s" % ab]), "MultiPolygon", [("fid", "Integer64"),
                                                                                       ("NOMBRE", "String")],
                rng.randint(2, 60), crs)
        ras = L(rng.choice(["Densidad kernel %s" % pts.name, "IDW precipitacion", "MDE %s" % pn]), "raster", [], 1, crs)
        tab = L(rng.choice(["datos_censo", "tabla_%s" % ab, "Indicadores"]), "NoGeometry",
                [("CVEGEO", "String"), ("IM_2020", "Real"), ("GM_2020", "String")], mun.count, "")
        layers = [mun, pts, rv, rd, isl, ras, tab]
        rng.shuffle(layers)
        proj = Project(rng, kinds=[], layouts=0, raster=False)
        proj.layers = layers
        proj.map_crs = crs
        proj.active = None
        conv = Conv(proj, "course_lab", rng)
        conv.lang = "es"
        n1, n2 = rng.sample(range(10, 900), 2)
        lo, hi = sorted((n1, n2))
        f1 = ptfields[2][0]
        val = {"NIVEL": "Primaria", "TIPO": "Hospital general", "USO": "Agrícola", "AMBITO": "Urbana"}.get(f1, "Primaria")
        sc_a, sc_b = rng.choice([(1000000, 50000), (2000000, 100000), (500000, 20000), (4000000, 250000)])
        fmt = lambda v: format(v, ",").replace(",", " ")  # noqa: E731
        num = [f for f, t in ptfields if t in ("Integer", "Real")][0]
        options = [
            ("crea un marcador espacial llamado %s" % rng.choice(["Zona de estudio", "Centro de %s" % pn, "Costa"]), None),
            ("haz que %s sólo se vea entre 1:%s y 1:%s" % (pts.name, fmt(sc_a), fmt(sc_b)), None),
            ("que los %s no se vean a escalas menores de 1:%s" % (rv.name, fmt(sc_a)), None),
            ("agrega 1:%s y 1:%s a las escalas predefinidas" % (fmt(sc_b), fmt(sc_a)), None),
            ("resalta las filas de %s cuyo %s sea %s" % (pts.name, f1.lower(), val), None),
            ("ponle alias a %s: %s como Nombre, %s como Población total" % (mun.name, nm, pop), None),
            ("crea un campo %s que una %s y %s con un guion" % (rng.choice(["ETIQUETA", "Descrip", "NOM_REG"]), nm, reg),
             None),
            ("calcula personas por hogar dividiendo %s entre HOGARES" % pop, None),
            ("en %s crea un campo que diga Alta si %s es mayor que %d y si no Baja" % (mun.name, pop, hi * 10), None),
            ("agrega a %s un campo %s llamado %s" % (pts.name, rng.choice(["entero", "decimal", "texto"]),
                                                   rng.choice(["Clase", "OBS", "Valor2"])), None),
            ("calcula la densidad de población de %s en habitantes por km2" % mun.name, None),
            ("pon gráficas de pastel con %s y %s en cada municipio, tamaño según %s" % (men, wom, pop), None),
            ("haz un mapa graduado de densidad de población de %s en %d clases" % (mun.name, rng.choice([4, 5, 6, 7])),
             None),
            ("crea una capa nueva de %s llamada %s en %s" % (rng.choice(["puntos", "líneas", "polígonos"]),
                                                           rng.choice(["muestreo", "senderos", "parcelas", "cabeceras"]),
                                                           crs), None),
            ("saca los centroides de %s" % mun.name, None),
            ("encuentra los puntos donde los %s cruzan las %s" % (rv.name, rd.name), None),
            ("agrupa los %s por %s sumando el área" % (mun.name, reg.lower()), None),
            ("haz el mar territorial de las %s: buffer de 22.2 km sin las islas" % isl.name, None),
            ("selecciona los %s cuyo %s contenga %s" % (pts.name, ptfields[1][0].lower(),
                                                       rng.choice(["San", "Santa", "Del", "La"])), None),
            ("selecciona los %s con %s entre %d y %d" % (pts.name, num.lower(), lo, hi), None),
            ("selecciona los %s que estén a menos de %d km de las %s" % (pts.name, rng.randint(1, 30), rd.name), None),
            ("selecciona los %s fuera de %d km de las %s de 4 o más carriles" % (pts.name, rng.randint(5, 60), rd.name),
             None),
            ("haz una densidad kernel de %s con radio de %d km y píxel de %d m" % (pts.name, rng.randint(2, 30),
                                                                               rng.choice([100, 250, 500, 1000])), None),
            ("reclasifica %s: <%d, %d-%d, >%d" % (ras.name, lo, lo, hi, hi), None),
            ("convierte el ráster %s a polígonos" % ras.name, None),
            ("haz una gráfica de barras apiladas de %s por municipio y %s" % (pts.name, f1.lower()), None),
            ("haz una tabla dinámica de %s con municipio en filas y %s en columnas" % (pts.name, f1.lower()), None),
            ("crea una relación entre %s y %s por CVEGEO" % (mun.name, tab.name), None),
        ]
        text, _ = rng.choice(options)
        ctx = proj.context()
        r = parse_intent(text, ctx)
        if not r or r[0] != "plan" or not r[1].get("steps"):
            return None
        steps = r[1]["steps"]
        conv.user(vary(text, rng))
        act(conv, r[1]["message"], steps)
        res = []
        for st in steps:
            tool = st["tool"]
            msg = {"select_features": "%d entidad(es) seleccionadas en '%s'." % (rng.randint(1, 300), pts.name),
                   "select_by_location": "Seleccioné %d entidad(es)." % rng.randint(1, 300),
                   "field_calculator": "Creé y llené el campo '%s' en %d entidad(es)." % (st["args"].get("field"),
                                                                                         rng.randint(10, 500)),
                   "kernel_density": "Densidad de Kernel lista: valores de 0 a %.2f por km²." % rng.uniform(1, 900),
                   "reclassify_raster": "Reclasifiqué el ráster en %d clases." % (len(st["args"].get("breaks") or
                                                                                      [1, 2]) + 1),
                   "pivot_table": "Tabla resumen lista (%d filas × %d columnas)." % (rng.randint(2, 9),
                                                                                    rng.randint(2, 6))}.get(
                tool, "Listo: %s." % tool)
            res.append((tool, True, {"message": msg}))
        conv.results(*res)
        conv.assistant("answer", " ".join(m[2]["message"] for m in res))
        return conv

    def t_global_raster(rng):
        proj = Project(rng, kinds=["cuenca"])
        conv = Conv(proj, "global_raster", rng)
        key, label = rng.choice([("copernicus_dem", "Copernicus DEM"), ("sentinel2", "Sentinel-2"),
                                 ("worldcover", "WorldCover")])
        code = rng.choice(["F14B24", "G14C67", "E14A39"])
        tool = "download_" + key
        args = {"codes": [code]}
        period = ""
        if key == "sentinel2":
            period = " entre 2025-01-01 y 2025-01-31"
            args.update(start="2025-01-01", end="2025-01-31")
        conv.user("descarga %s de la carta %s%s" % (label, code, period))
        act(conv, "Descargo el recorte de la fuente mundial.", [{"tool": tool, "args": args}])
        msg = "%s recortado en UTM." % label
        conv.results((tool, True, {"message": msg}))
        conv.assistant("answer", msg)
        return conv

    EXTRA_TEMPLATES[:] = [(t_global_raster, 8), (t_menus, 10), (t_plugin_option, 6), (t_notes, 6), (t_inegi, 7), (t_inegi_load, 8), (t_open_features, 8), (t_wdpa, 4), (t_inegi_area, 7), (t_smn, 10), (t_climate, 12), (t_sgm, 10), (t_connections, 10), (t_wada, 10), (t_review, 10), (t_normed, 8), (t_practice, 8), (t_sgm_layers, 8), (t_countries, 10), (t_mexico, 10), (t_census, 8), (t_world_census, 8), (t_landuse, 8), (t_conabio, 8), (t_ssn, 10), (t_population, 8), (t_lab, 12), (t_recipes, 8), (t_checks, 5), (t_coverage, 45), (t_plugin, 12), (t_vision, 11), (t_code_more, 22), (t_help_more, 18),
                          (t_error_more, 22), (t_ambiguous, 34)]
    return EXTRA_TEMPLATES
