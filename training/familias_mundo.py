"""Ejemplos del buscador mundial (2.60.0): saber qué fuentes hay, compararlas, bajar datos de cualquier lugar y conectar servicios.

La idea que debe aprender: «¿qué datos hay de…?» no descarga nada (find_data_sources); «descarga / cuánta gente vive / cuánto bosque se
perdió» sí (download_world_data), con el lugar tal como lo escribió la persona; una dirección web se conecta; sin lugar, se pregunta.
"""
from ejemplos import cap, case, project, step

PREFIX = "mundo_"
TOPICS = ("buscar", "buscar_anio", "comparar", "comparar_lista", "bajar_lista", "vectores", "lugares", "limites", "cobertura", "cambio", "bosque",
          "luz", "gente", "coordenadas", "sin_zona", "servicio", "servicio_capa", "servicio_lista", "portal", "idioma")
D, F, C, S, P = "download_world_data", "find_data_sources", "compare_data_sources", "connect_data_service", "search_open_portal"
ASK = "¿De qué zona? Escribe un lugar («Reynosa, Tamaulipas»), el nombre de una capa, «esta vista» o «26.08, -98.28, 5 km»."
OK = ("Lo bajo sólo de esa zona.", "Consigo esos datos abiertos.", "Va, descargo lo de ese lugar.")
SEEK = ("Busco qué fuentes hay.", "Reviso el catálogo de fuentes.")

# split → lugares, frases y direcciones. Nada se repite entre train, val y test.
WORDS = (
    dict(places=("Reynosa, Tamaulipas", "Bogotá", "Cali, Colombia", "Arequipa", "Quito", "Mérida, Yucatán", "Tegucigalpa", "San José, Costa Rica",
                 "Rosario, Argentina", "Curitiba", "Tijuana", "Nairobi", "Sevilla", "Oaxaca de Juárez", "la isla de Cozumel", "Chiapas"),
         seek=("¿qué datos hay de {t} en {z}?", "¿dónde consigo información de {t} de {z}?", "¿qué fuentes de {t} existen para {z}?",
               "busca fuentes de datos de {t} en {z}", "¿hay datos abiertos de {t} para {z}?"),
         get=("descarga {x} de {z}", "necesito {x} de {z}", "bájame {x} de {z}", "quiero {x} de {z} en el mapa", "consígueme {x} de {z}"),
         people=("¿cuánta gente vive en {z}?", "¿cuántas personas habrá en {z}, más o menos?"), layers=("zona de estudio", "Microcuenca", "Polígono del proyecto"),
         hosts=("https://mapas.ejemplo.org/geoserver/wms", "https://sig.municipio.example/arcgis/rest/services", "https://datos.ejemplo.mx/ows/wfs"),
         names=("ríos", "uso de suelo", "caminos rurales"), portal=("busca {x} en {p}", "¿hay {x} en {p}?"), files=("hospitales", "límites", "ríos", "escuelas")),
    dict(places=("Valparaíso", "Ciudad Victoria", "Belice", "La Paz, Bolivia"),
         seek=("averigua qué información existe de {t} en {z}",), get=("trae {x} de {z}", "carga desde internet {x} de {z}"),
         people=("estima la población que vive en {z}",), layers=("Área de interés",), hosts=("https://geo.prueba.org/wmts",), names=("parcelas",),
         portal=("encuentra {x} dentro de {p}",), files=("carreteras", "puertos")),
    dict(places=("Asunción", "Morelia, Michoacán", "Dakar", "Guayaquil"),
         seek=("para un trabajo sobre {t} en {z}, ¿qué fuentes me sirven?",), get=("me hacen falta {x} de {z}", "ayúdame a obtener {x} de {z}"),
         people=("¿como cuántos habitantes caben en {z}?",), layers=("Límite del rancho",), hosts=("https://servicios.demo.net/geoserver/ows",),
         names=("acuíferos",), portal=("mira si {p} tiene {x}",), files=("aeropuertos", "presas")),
)
THEMES = (("población", "poblacion"), ("bosque", "bosque"), ("cobertura del suelo", "cobertura"), ("ríos y lagos", "agua"), ("relieve", "relieve"),
          ("clima", "clima"), ("edificios", "edificios"), ("límites administrativos", "limites"), ("imágenes de satélite", "imagenes"),
          ("luz nocturna", "luz"), ("geología", "geologia"), ("suelos", "suelos"), ("incendios", "incendios"), ("biodiversidad", "biodiversidad"))
PAIRS = (("WorldPop", "HRSL", "worldpop", "hrsl"), ("el censo de INEGI", "WorldPop", "inegi_censo", "worldpop"), ("WorldCover", "MapBiomas", "worldcover", "mapbiomas"),
         ("CHIRPS", "WorldClim", "chirps", "worldclim"), ("Sentinel-2", "Landsat", "sentinel2", "landsat"), ("OpenStreetMap", "DENUE", "osm", "denue"),
         ("GHSL", "HRSL", "ghsl", "hrsl"))
VECTORS = (("los edificios", "edificios"), ("las calles", "calles"), ("los ríos y lagos", "agua"), ("el uso del suelo de Overture", "uso_suelo"))
SHOPS = ("farmacias", "hospitales", "escuelas", "restaurantes", "hoteles", "gasolineras", "bancos")
LEVELS = (("los municipios", "municipios"), ("los barrios", "colonias"), ("las localidades", "localidades"), ("las provincias", "estados"))
MONTHS = ("enero", "marzo", "junio", "agosto", "octubre", "diciembre")
ABROAD = (("Bogotá", "Arequipa", "Quito", "Nairobi", "Sevilla", "Curitiba", "Ecuador", "Honduras"), ("Belice", "Valparaíso"), ("Dakar", "Asunción"))
PORTALS = (("HDX", "hdx"), ("datos.gob.mx", "mexico"), ("el portal de datos abiertos de Chile", "chile"), ("el portal de Perú", "peru"))
FOREIGN = (
    (("en", "download the buildings of {z}", D, dict(source="edificios")), ("en", "what data is there on forests in {z}?", F, dict(topic="bosque")),
     ("pt", "baixe as ruas de {z}", D, dict(source="calles")), ("fr", "télécharge les pharmacies de {z}", D, dict(source="lugares", category="farmacias"))),
    (("en", "get me the rivers and lakes of {z}", D, dict(source="agua")), ("pt", "quais dados existem de clima em {z}?", F, dict(topic="clima"))),
    (("en", "I need every hospital in {z}", D, dict(source="lugares", category="hospitales")), ("fr", "je voudrais les bâtiments de {z}", D, dict(source="edificios"))))


def _found(rng, theme, key, place, ctx):
    """La búsqueda anterior, con la lista numerada que ve la persona."""
    text = "Fuentes de %s para %s:\n1. Conteo oficial · 2020\n2. Cuadrícula mundial · 30 m\n3. Estimación por año · 100 m" % (theme, place)
    return (ctx, "¿Qué datos hay de %s en %s?" % (theme, place), [step(F, topic=key, zone=place)], {"message": text, "reply": SEEK[0]})


def reserved():
    import random
    rng = random.Random(3)
    ctx = project(rng, [("Cuenca del Papaloapan", "cpa", "Polygon", ""), ("Pueblos", "pue", "Point", "")], "EPSG:32615")
    url = "https://catastro.ejemplo.gob/geoserver/wms"
    return [
        case("buscar", ctx, "Voy a estudiar los suelos de Honduras y no sé de dónde sacar información.", SEEK[0], step(F, topic="suelos", zone="Honduras")),
        case("buscar_anio", ctx, "¿Qué hay publicado del clima de Guatemala para 2015?", SEEK[1], step(F, topic="clima", zone="Guatemala", year=2015)),
        case("comparar", ctx, "¿Se vale mezclar Hansen con MapBiomas en el mismo análisis?", "Reviso fechas, detalle y método de las dos.",
             step(C, sources=["hansen", "mapbiomas"])),
        case("comparar_lista", ctx, "¿Y puedo juntar la primera con la tercera?", "Comparo esas dos.", step(C, sources=[1, 3]),
             history=_found(rng, "población", "poblacion", "Tabasco", ctx)),
        case("bajar_lista", ctx, "Me quedo con la de la cuadrícula, bájala.", OK[0], step(D, source="poblacion_malla", zone="Tabasco"),
             history=_found(rng, "población", "poblacion", "Tabasco", ctx)),
        case("vectores", ctx, "Ocupo todas las construcciones de Antigua Guatemala como polígonos.", OK[1], step(D, source="edificios", zone="Antigua Guatemala")),
        case("lugares", ctx, "¿Qué farmacias hay en Santa Cruz de la Sierra? Ponlas en el mapa.", OK[2],
             step(D, source="lugares", category="farmacias", zone="Santa Cruz de la Sierra")),
        case("limites", ctx, "Quiero la división en provincias de Ecuador.", OK[0], step(D, source="limites", level="estados", zone="Ecuador")),
        case("cobertura", ctx, "¿Cómo estaba cubierto el suelo de Tapachula en 2021?", OK[1], step(D, source="cobertura", zone="Tapachula", year=2021)),
        case("cambio", ctx, "Mide cuánto se extendió la ciudad de Puebla de 2017 a 2023.", OK[2], step(D, source="cobertura", zone="Puebla", year=2017, year2=2023)),
        case("bosque", ctx, "¿Cuántas hectáreas de árboles perdió Petén desde 2012?", OK[1], step(D, source="bosque", zone="Petén", year=2012)),
        case("luz", ctx, "Enséñame las luces de noche de Managua en abril de 2021.", OK[0], step(D, source="luz_nocturna", zone="Managua", year=2021, month=4)),
        case("gente", ctx, "¿Cuántas personas viven dentro de la Cuenca del Papaloapan?", OK[1], step(D, source="poblacion_malla", zone="Cuenca del Papaloapan")),
        case("coordenadas", ctx, "Baja los edificios que estén a 3 km de 19.18, -96.14.", OK[2], step(D, source="edificios", zone="19.18, -96.14, 3 km")),
        case("sin_zona", ctx, "Baja la pérdida de bosque, porfa.", ASK),
        case("servicio", ctx, "El catastro me pasó esto, ¿qué trae? " + url, "Reviso qué capas ofrece.", step(S, url=url)),
        case("servicio_capa", ctx, "De %s abre la de predios" % url, "Abro esa capa.", step(S, url=url, layer="predios")),
        case("servicio_lista", ctx, "La última, la de manzanas.", "Abro esa capa.", step(S, layer="3"),
             history=(ctx, "Conecta " + url, [step(S, url=url)], {"message": "Capas del servicio:\n1. calles\n2. predios\n3. manzanas\n\n¿Cuál abro?", "reply": "Reviso el servicio."})),
        case("portal", ctx, "Checa en HDX si tienen escuelas de Haití.", "Busco en ese portal.", step(P, text="escuelas de Haití", portal="hdx")),
        case("idioma", ctx, "How many people live in San Pedro Sula?", "I estimate it from open population data.",
             step(D, source="poblacion_malla", zone="San Pedro Sula"), lang="en")]


def examples(split, i, rng):
    w = WORDS[split]
    zone = "%s %d" % (rng.choice(w["layers"]), i)
    ctx = project(rng, [(zone, "zo%d" % i, "Polygon", ""), ("Puntos %d" % i, "pu%d" % i, "Point", "")])
    say = lambda text_, **k: cap(rng, text_.format(**k))  # noqa: E731
    place = lambda: rng.choice(w["places"])  # noqa: E731
    abroad = lambda: rng.choice(ABROAD[split])  # noqa: E731
    out = []

    def add(topic, text, reply, *steps, **more):
        out.append(case(topic, ctx, text, reply, *steps, **more))

    (theme, key), z = rng.choice(THEMES), place()
    add("buscar", say(rng.choice(w["seek"]), t=theme, z=z), rng.choice(SEEK), step(F, topic=key, zone=z))
    (theme, key), z, year = rng.choice(THEMES), place(), rng.randint(2001, 2025)
    add("buscar_anio", say(rng.choice(w["seek"]), t=theme, z=z) + " Me interesa el año %d" % year, rng.choice(SEEK), step(F, topic=key, zone=z, year=year))
    a, b, ka, kb = rng.choice(PAIRS)
    ask = (("compara {a} con {b}", "¿puedo cruzar {a} con {b}?", "¿qué diferencia hay entre los datos de {a} y los de {b}?"),
           ("dime si {a} y {b} son compatibles",), ("¿es correcto combinar {a} con {b}?",))[split]
    add("comparar", say(rng.choice(ask), a=a, b=b) + rng.choice(("", " Es para %s" % zone, " Trabajo en %s" % place())),
        "Reviso fechas, detalle, método y licencia.", step(C, sources=[ka, kb]))
    z = place()
    past = _found(rng, "población", "poblacion", z, ctx)
    one, two = rng.sample((1, 2, 3), 2)
    add("comparar_lista", say(rng.choice((("compara la {a} y la {b}", "¿puedo cruzar la {a} con la {b}?"), ("revisa si la {a} va con la {b}",),
                                         ("¿qué tan distintas son la {a} y la {b}?",))[split]), a=one, b=two), "Comparo esas dos fuentes.", step(C, sources=[one, two]), history=past)
    add("bajar_lista", say(rng.choice((("descarga la 2", "baja la segunda", "quiero la cuadrícula mundial"), ("usa la opción 2",), ("la 2 está bien, tráela",))[split])),
        rng.choice(OK), step(D, source="poblacion_malla", zone=z), history=past)
    (text, source), z = rng.choice(VECTORS), place()
    add("vectores", say(rng.choice(w["get"]), x=text, z=z), rng.choice(OK), step(D, source=source, zone=z))
    shop, z = rng.choice(SHOPS), place()
    add("lugares", say(rng.choice(w["get"]), x="los puntos de %s" % shop if rng.random() < 0.4 else shop, z=z), rng.choice(OK),
        step(D, source="lugares", category=shop, zone=z))
    (text, level), z = rng.choice(LEVELS), abroad()          # los límites de México son del Marco Geoestadístico
    add("limites", say(rng.choice(w["get"]), x="los límites de " + text if rng.random() < 0.4 else text, z=z), rng.choice(OK),
        step(D, source="limites", level=level, zone=z))
    y1 = rng.randint(2017, 2020)
    y2, z = rng.randint(y1 + 1, 2025), rng.choice((place(), zone))
    add("cobertura", say(rng.choice((("cobertura del suelo de {z} en {y}", "mapa de cobertura de {z} del año {y}"), ("clases de cobertura {y} para {z}",),
                                    ("¿qué cubría el suelo de {z} en {y}?",))[split]), z=z, y=y1), rng.choice(OK), step(D, source="cobertura", zone=z, year=y1))
    z = rng.choice((place(), zone))
    add("cambio", say(rng.choice((("cambio de cobertura del suelo en {z} de {a} a {b}", "¿cuánto creció la mancha urbana de {z} entre {a} y {b}?"),
                                 ("compara la cobertura de {z} en {a} contra {b}",), ("¿qué tanto se urbanizó {z} del {a} al {b}?",))[split]), z=z, a=y1, b=y2),
        rng.choice(OK), step(D, source="cobertura", zone=z, year=y1, year2=y2))
    y1, z = rng.randint(2002, 2015), rng.choice((place(), zone))
    y2 = rng.choice((None, rng.randint(2016, 2024)))
    text = (("deforestación en {z}", "¿cuánto bosque perdió {z}", "pérdida de arbolado en {z}"), ("árboles perdidos en {z}",), ("¿qué superficie de bosque desapareció en {z}",))[split]
    text = rng.choice(text) + (" entre {a} y {b}" if y2 else " desde {a}")
    add("bosque", say(text + ("?" if text[0] == "¿" else ""), z=z, a=y1, b=y2), rng.choice(OK), step(D, source="bosque", zone=z, year=y1, year2=y2))
    y1, m, z = rng.randint(2014, 2024), rng.randrange(6), rng.choice((place(), zone))
    add("luz", say(rng.choice((("luz nocturna de {z} en {m} de {y}", "mapa de luces de noche de {z}, {m} de {y}"), ("brillo nocturno de {z} de {m} de {y}",),
                              ("¿qué tan iluminada de noche estaba {z} en {m} de {y}?",))[split]), z=z, m=MONTHS[m], y=y1), rng.choice(OK),
        step(D, source="luz_nocturna", zone=z, year=y1, month=(1, 3, 6, 8, 10, 12)[m]))
    # En México esa pregunta es del Censo: aquí van la vista, una capa u otro país.
    z = rng.choice((zone, "vista", abroad()))
    add("gente", say(rng.choice(w["people"]), z="esta vista" if z == "vista" else z), rng.choice(OK), step(D, source="poblacion_malla", zone=z))
    point = "%.2f, %.2f" % (rng.uniform(-30, 30), rng.uniform(-105, -45))
    km = rng.choice((1, 2, 3, 5, 10, 15))
    (text, source) = rng.choice(VECTORS + (("la población estimada", "poblacion_malla"),))
    add("coordenadas", say(rng.choice((("descarga {x} a {k} km de {p}", "{x} en un radio de {k} km alrededor de {p}"), ("baja {x} cerca de {p}, hasta {k} km",),
                                      ("tengo el punto {p}: tráeme {x} a {k} km a la redonda",))[split]), x=text, k=km, p=point), rng.choice(OK),
        step(D, source=source, zone="%s, %d km" % (point, km)))
    text = rng.choice(("la luz nocturna", "la cobertura del suelo", "la pérdida de bosque", "los edificios", "la población en cuadrícula", "los límites municipales"))
    add("sin_zona", say(rng.choice((("descarga {x}", "bájame {x} de %d" % rng.randint(2017, 2024), "quiero {x}"), ("trae de internet {x}",), ("me hace falta {x}",))[split]), x=text), ASK)
    url, name = rng.choice(w["hosts"]) + "?map=%d" % rng.randint(100, 9999), rng.choice(w["names"])
    add("servicio", say(rng.choice((("conecta {u}", "¿qué capas tiene {u}?", "agrega este servicio: {u}"), ("revisa el servicio {u}",), ("me pasaron esta liga, a ver qué trae: {u}",))[split]), u=url),
        "Reviso qué capas ofrece.", step(S, url=url))
    add("servicio_capa", say(rng.choice((("agrega la capa {n} de {u}", "abre {n} desde {u}"), ("carga {n} del servicio {u}",), ("sólo quiero {n} de {u}",))[split]), n=name, u=url),
        "Abro esa capa.", step(S, url=url, layer=name))
    k = rng.randint(1, 4)
    names = rng.sample(("vialidad", "manzanas", "curvas", "canales", "predios", "zonas verdes"), 4)
    past = (ctx, "Conecta " + url, [step(S, url=url)],
            {"message": "Capas del servicio:\n%s\n\n¿Cuál abro?" % "\n".join("%d. %s" % x for x in enumerate(names, 1)), "reply": "Reviso el servicio."})
    add("servicio_lista", say(rng.choice((("abre la {k}", "la {k}", "agrega la número {k}"), ("carga la opción {k}",), ("quiero la {k}, por favor",))[split]), k=k), "Abro esa capa.",
        step(S, layer=str(k)), history=past)
    (name, portal), what = rng.choice(PORTALS), rng.choice(w["files"])
    what = rng.choice((what, "%s de %s" % (what, place().split(",")[0])))
    add("portal", say(rng.choice(w["portal"]), x=what, p=name), "Busco en ese portal.", step(P, text=what, portal=portal))
    lang, text, tool, args = rng.choice(FOREIGN[split])
    z = place()
    add("idioma", text.format(z=z), {"en": "I'll get open data for that place.", "pt": "Busco dados abertos desse lugar.", "fr": "Je cherche des données ouvertes pour ce lieu."}[lang],
        step(tool, zone=z, **args), lang=lang)
    return out
