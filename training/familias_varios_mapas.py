"""Ejemplos para los mapas con pestañas (`list_maps`, `show_maps`, `manage_map`, `send_layers_to_map`, `create_maps_layout`):
reconocer de qué mapa se habla, no confundirlo con una capa ni con un layout, y preguntar cuando no está claro.

`preparar_mapas.py` lo suma solo. Entrenamiento, validación y prueba usan mapas, capas y lugares distintos.
"""

from types import SimpleNamespace

PREFIX = "varios_mapas_"
TOPICS = ("lista", "cambiar", "lado", "enlazar", "cerrar", "nuevo", "renombrar", "duplicar", "mover", "copiar", "mover_nuevo",
          "hoja", "hoja_algunos", "uno_solo", "otra_pestana", "ambiguo")
OK = ("Lo preparo.", "Va.", "Lo hago.")

WORDS = (
    dict(maps=("Relieve", "Vegetación", "Población", "Hidrografía", "Riesgos", "Propuesta"),
         layers=("Manantiales", "Brechas", "Rodales", "Colonias", "Bordos", "Linderos"), places=("Norte", "Costa", "Sierra"),
         go=("cámbiate al mapa {m}", "abre la pestaña {m}", "quiero trabajar en el mapa de {m}"),
         side=("pon {a} y {b} lado a lado", "quiero ver {a} junto a {b}", "compara los mapas {a} y {b} en pantalla"),
         move=("pasa {l} al mapa {m}", "mueve la capa {l} a la pestaña {m}"),
         copy=("copia {l} al mapa {m}", "deja {l} aquí y ponla también en {m}"),
         sheet=("junta todos mis mapas en una sola hoja", "un layout con todos los mapas del proyecto")),
    dict(maps=("Clima", "Suelos", "Vialidad", "Catastro", "Patrimonio", "Servicios"),
         layers=("Pozos", "Andadores", "Manzanas viejas", "Miradores", "Antenas", "Terrazas"), places=("Oriente", "Bahía"),
         go=("ahora el mapa {m}", "llévame a la pestaña {m}"), side=("muestra {a} al lado de {b}", "divide la pantalla con {a} y {b}"),
         move=("manda {l} al mapa {m}", "cambia {l} de mapa: va en {m}"), copy=("duplica {l} en el mapa {m} sin quitarla de aquí",),
         sheet=("haz una lámina con todos los mapas que tengo abiertos",)),
    dict(maps=("Geomorfología", "Fauna", "Turismo", "Predios", "Drenaje", "Escuelas"),
         layers=("Cuevas", "Veredas", "Nidos", "Cenotes", "Luminarias", "Faros"), places=("Poniente", "Laguna"),
         go=("regresa al mapa de {m}", "déjame ver {m}, la otra pestaña"), side=("quiero {a} a la izquierda y {b} a la derecha",),
         move=("{l} no va aquí, llévala al mapa {m}",), copy=("también necesito {l} en el mapa {m}",),
         sheet=("imprime en una misma página los mapas del proyecto",)),
)


def step(tool, **args):
    return {"tool": tool, "args": args}


def _context(crs, layers, maps):
    """Como lo escribe el complemento: las capas del mapa activo y, aparte, qué hay en las otras pestañas."""
    lines = ["SRC del mapa: EPSG:%d" % crs, "Capas:"]
    lines += ["- %s [id=%s] vector/%s, visible, campos: nombre:String, tipo:String" % x for x in layers]
    lines.append("Mapas del proyecto (pestañas; las capas listadas son sólo las del mapa activo):")
    lines += ["- mapa '%s'%s" % (name, " (activo)" if not other else ": " + other) for name, other in maps]
    return "\n".join(lines)


def reserved():
    context = _context(6372, (("Faros viejos", "far", "Point"), ("Arrecifes", "arr", "Polygon"), ("Rutas de lancha", "rut", "LineString")),
                       (("Litoral", ""), ("Pesca", "Zonas de captura, Muelles"), ("Oleaje 2019", "Boyas"), ("Oleaje 2024", "Boyas nuevas")))
    return context, [
        ("lista", "¿Qué tengo en cada pestaña del proyecto?", "Reviso tus mapas.", [step("list_maps")]),
        ("cambiar", "Ya terminé con el litoral, vámonos al de pesca.", OK[1], [step("show_maps", maps=["Pesca"])]),
        ("lado", "Quiero comparar el oleaje de 2019 con el de 2024, uno junto al otro y que se muevan juntos.", OK[0],
         [step("show_maps", maps=["Oleaje 2019", "Oleaje 2024"], link="escala")]),
        ("enlazar", "Enséñame pesca junto al litoral, pero que cada mapa se mueva solo.", OK[1],
         [step("show_maps", maps=["Pesca", "Litoral"], link="no")]),
        ("cerrar", "Ya no necesito ver los otros mapas al lado.", OK[2], [step("show_maps", maps=[])]),
        ("renombrar", "Lo de Pesca mejor que diga Pesquerías.", OK[1],
         [step("manage_map", action="renombrar", map="Pesca", new_name="Pesquerías")]),
        ("duplicar", "Sácale una copia a la pestaña Pesca, le pones Pesca borrador.", OK[0],
         [step("manage_map", action="duplicar", map="Pesca", new_name="Pesca borrador")]),
        ("mover_nuevo", "Los arrecifes y los faros merecen su propio mapa: Conservación.", OK[2],
         [step("send_layers_to_map", layers=["arr", "far"], map="Conservación", create=True)]),
        ("hoja_algunos", "En una hoja litoral y pesca, sin leyenda.", OK[1],
         [step("create_maps_layout", maps=["Litoral", "Pesca"], legend=False)]),
        ("otra_pestana", "Las boyas de Oleaje 2019 las quiero amarillas.", OK[0],
         [step("show_maps", maps=["Oleaje 2019"]), step("set_layer_color", layer="Boyas", color="amarillo")]),
        ("nuevo", "Ábreme otra pestaña para el turismo.", OK[2], [step("manage_map", action="nuevo", new_name="Turismo")]),
        ("mover", "Las rutas de lancha van con lo de pesca, no aquí.", OK[1],
         [step("send_layers_to_map", layers=["rut"], map="Pesca")]),
        ("copiar", "Necesito los arrecifes también en el mapa de pesca.", OK[0],
         [step("send_layers_to_map", layers=["arr"], map="Pesca", copy=True)]),
        ("hoja", "Pon los dos de oleaje en una hoja para imprimir, se llama Antes y después.", OK[2],
         [step("create_maps_layout", maps=["Oleaje 2019", "Oleaje 2024"], title="Antes y después")]),
        ("uno_solo", "Hazme un mapa bonito del litoral para imprimir.", OK[0], [step("design_map", title="Litoral")]),
        ("ambiguo", "Pasa los faros viejos al mapa de oleaje.", "Hay dos mapas de oleaje: Oleaje 2019 y Oleaje 2024. ¿A cuál la paso?", [])]


def examples(split, i, rng):
    w = WORDS[split]
    place = "%s %d" % (rng.choice(w["places"]), i)
    active, a, b, c = ["%s %s" % (m, place) for m in rng.sample(w["maps"], 4)]
    names = rng.sample(w["layers"], 5)
    ids = ["%s_%d" % (n[:3].lower(), i) for n in names]
    geoms = [rng.choice(("Point", "LineString", "Polygon")) for _ in names]
    others = [(a, names[3]), (b, names[4]), (c, "sin capas")]
    rng.shuffle(others)
    context = _context(rng.choice((32613, 32614, 6372, 4326)), list(zip(names, ids, geoms))[:3], [(active, "")] + others)
    lay, lid = names[0], ids[0]

    def say(text, **data):
        s = text.format(**data)
        return s[0].upper() + s[1:] if rng.random() < 0.5 else s

    made = "%s %s" % (rng.choice(("Avance", "Prueba", "Entrega")), place)
    title = "%s de %s" % (rng.choice(("Comparación", "Resumen", "Cartel")), place)
    link, linked = rng.choice((("escala", "con la misma escala"), ("centro", "centradas en el mismo lugar"), ("no", "cada una por su cuenta")))
    ask = rng.choice(w["move"])
    twin = [("%s %d" % (a, y), names[3]) for y in (2010, 2020)]
    vague = say(ask, l=lay, m=a)
    rows = [
        ("lista", say(rng.choice(("¿qué mapas tengo además de {m}?", "dime las pestañas del proyecto y sus capas, estoy en {m}")), m=active),
         rng.choice(OK), [step("list_maps")]),
        ("cambiar", say(rng.choice(w["go"]), m=a), rng.choice(OK), [step("show_maps", maps=[a])]),
        ("lado", say(rng.choice(w["side"]), a=a, b=b), rng.choice(OK), [step("show_maps", maps=[a, b])]),
        ("enlazar", say(rng.choice(w["side"]) + ", {k}", a=active, b=c, k=linked), rng.choice(OK),
         [step("show_maps", maps=[active, c], link=link)]),
        ("cerrar", say(rng.choice(("deja sólo el mapa {m} en pantalla", "quita las vistas de al lado, me quedo con {m}")), m=active),
         rng.choice(OK), [step("show_maps", maps=[])]),
        ("nuevo", say(rng.choice(("crea un mapa nuevo que se llame {m}", "agrega otra pestaña: {m}")), m=made), rng.choice(OK),
         [step("manage_map", action="nuevo", new_name=made)]),
        ("renombrar", say("a la pestaña {a} ponle de nombre {m}", a=a, m=made), rng.choice(OK),
         [step("manage_map", action="renombrar", map=a, new_name=made)]),
        ("duplicar", say("haz una copia del mapa {b} y llámala {m}", b=b, m=made), rng.choice(OK),
         [step("manage_map", action="duplicar", map=b, new_name=made)]),
        ("mover", say(ask, l=lay, m=b), rng.choice(OK), [step("send_layers_to_map", layers=[lid], map=b)]),
        ("copiar", say(rng.choice(w["copy"]), l=names[1], m=b), rng.choice(OK),
         [step("send_layers_to_map", layers=[ids[1]], map=b, copy=True)]),
        ("mover_nuevo", say("saca {l} y {k} a un mapa nuevo llamado {m}", l=lay, k=names[2], m=made), rng.choice(OK),
         [step("send_layers_to_map", layers=[lid, ids[2]], map=made, create=True)]),
        ("hoja", say(rng.choice(w["sheet"])) + ', con el título "%s"' % title, rng.choice(OK),
         [step("create_maps_layout", title=title)]),
        ("hoja_algunos", say("una hoja con los mapas {a} y {c}, sin leyendas", a=a, c=c), rng.choice(OK),
         [step("create_maps_layout", maps=[a, c], legend=False)]),
        ("uno_solo", say("hazme un layout bonito de este mapa, se titula {t}", t=title), rng.choice(OK), [step("design_map", title=title)]),
        ("otra_pestana", say("cámbiate al mapa {a} y pinta {l} de rojo", a=a, l=names[3]), rng.choice(OK),
         [step("show_maps", maps=[a]), step("set_layer_color", layer=names[3], color="rojo")]),
    ]
    # Dos pestañas que se llaman casi igual: preguntar, no adivinar.
    question = "Tienes dos mapas que se llaman así: %s y %s. ¿A cuál la paso?" % (twin[0][0], twin[1][0])
    unclear = _context(6372, list(zip(names, ids, geoms))[:3], [(active, "")] + twin)
    return [SimpleNamespace(topic=t, context=x, request=q, reply=r, steps=s, lang="es", history=())
            for x, (t, q, r, s) in [(context, row) for row in rows] + [(unclear, ("ambiguo", vague, question, []))]]
