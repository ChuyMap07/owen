"""Ejemplos de mapas en serie y dashboards (2.56.0) para que el modelo también los sepa pedir.

Lo suma preparar_mapas.py: PREFIX, TOPICS, examples(split, i, rng) y reserved(), igual que familias_mapas.py. Las palabras, las
capas y los lugares se reparten por split (train, val, test) y el examen reservado está escrito a mano con otros datos y otras
frases: así se mide si aprendió la idea y no el ejemplo."""

PREFIX = "atlas_"
TOPICS = ("serie", "elegidos", "primeros", "hojas", "aspecto", "exportar", "tablero", "tablero_datos", "cambiar", "paleta", "falta",
          "descarga", "idioma")

# (polígonos, su singular, puntos o líneas que caen dentro, campo del nombre, campos numéricos)
_THEMES = (
    (("Municipios", "municipio", "Clínicas", "NOMGEO", ("POBTOT", "VIVTOT")),
     ("Colonias", "colonia", "Escuelas", "NOMBRE", ("HABITANTES", "VIVIENDAS")),
     ("Cuencas", "cuenca", "Presas", "CUENCA", ("ESCURRIM", "AREA_KM2")),
     ("Distritos", "distrito", "Casillas", "DISTRITO", ("ELECTORES", "VOTOS")),
     ("Ejidos", "ejido", "Pozos", "EJIDO", ("EJIDATARIOS", "SUP_HA")),
     ("Regiones", "región", "Aeropuertos", "REGION", ("PIB", "EMPLEOS"))),
    (("Sectores", "sector", "Hidrantes", "SECTOR", ("USUARIOS", "TOMAS")),
     ("Parques", "parque", "Senderos", "PARQUE", ("VISITAS", "ARBOLES"))),
    (("Barrios", "barrio", "Mercados", "BARRIO", ("HOGARES", "COMERCIOS")),
     ("Zonas de riego", "zona de riego", "Canales", "ZONA", ("VOLUMEN", "PARCELAS"))))
_PLACES = (("de Colima", "de Reynosa", "del norte", "de la costa", "de Durango", "2024", "del estudio", "de Ameca"),
           ("de Tepic", "del valle", "2022"), ("de Saltillo", "del oriente", "2021"))
_NAMES = (("Las Flores", "El Pozo", "San Isidro", "La Loma", "Centro", "Agua Fría", "El Naranjo", "Buenavista"),
          ("La Joya", "Santa Rita", "El Carmen"), ("Los Pinos", "Río Verde", "La Palma"))
_SERIES = (("Haz un mapa por cada {u}", "Quiero un mapa de cada {u}", "Genera mapas en serie de {c}", "Una lámina por cada {u} de {c}",
            "Automatiza un mapa para cada {u}", "Hazme los mapas de todos los elementos de {c}, uno por uno"),
           ("Arma un atlas de {c}", "Necesito una página por cada {u}"), ("Saca un mapa individual de cada {u}", "Produce en masa los mapas de {c}"))
_BOARDS = (("Hazme un dashboard de {c}", "Crea un tablero de {c}", "Arma un panel de indicadores de {c}", "Quiero ver las estadísticas de {c} en un dashboard"),
           ("Prepara un cuadro de mando de {c}", "Diseña una infografía de {c}"), ("Necesito un tablero con cifras y gráficas de {c}", "Monta un dashboard para {c}"))
_STYLES = (("oscuro", "claro", "pastel", "suizo"), ("academico", "brillo"), ("recorte", "atlas"))


def step(tool, **args):
    return {"tool": tool, "args": args}


def _context(polygons, inside, name, numbers, layouts=(), n=24):
    return ("SRC del mapa: EPSG:32613\nCapa activa: %s [id=%s]\nCapas:\n"
            "- %s [id=%s] vector/MultiPolygon, SRC EPSG:32613, visible, %d entidades, campos: %s:String, %s\n"
            "- %s [id=%s] vector/%s, SRC EPSG:32613, visible, 180 entidades, campos: nombre:String, tipo:String\nLayouts: %s" % (
                polygons[0], polygons[1], polygons[0], polygons[1], n, name, ", ".join("%s:Integer" % x for x in numbers),
                inside[0], inside[1], "MultiLineString" if inside[0].startswith(("Canales", "Senderos")) else "Point",
                "\n" + "\n".join("- layout '%s': 1 página(s), 279.4 x 215.9 mm, 0 guías, %s de %d páginas" % (
                    x, "dashboard" if x.startswith("Dash") else "atlas", n) for x in layouts)
                if layouts else "ninguno"))


def _cases(split, i, rng):
    """Peticiones de un proyecto distinto; las que tienen dos formas llevan (texto, argumentos) y los pasos en None."""
    plural, unit, inside, name, numbers = rng.choice(_THEMES[split])
    cover = "%s %s" % (plural, rng.choice(_PLACES[split]))
    if rng.random() < 0.6:
        cover += " %d" % (i % 97 + 1)
    points = inside + (" %d" % (i % 13 + 1) if rng.random() < 0.4 else "")
    pid, sid = "pol%d" % i, "sub%d" % i
    atlas, board = "Atlas " + cover, "Dashboard " + cover
    context = _context((cover, pid), (points, sid), name, numbers, (atlas, board), rng.randint(6, 90))
    a, b = rng.sample(_NAMES[split], 2)
    top, sheets = rng.randint(3, 15), rng.choice([4, 6, 8, 9, 12, 16, 20])
    scale = rng.choice([5000, 10000, 20000, 25000, 50000, 100000])
    style = rng.choice(_STYLES[split])
    paper, orient = rng.choice(["carta", "a4", "a3", "oficio"]), rng.choice(["vertical", "horizontal"])
    number, wada = rng.choice(numbers), rng.randint(1, 348)
    fmt, single = rng.choice([("pdf", True), ("pdf", False), ("png", None)])
    say = lambda bank: rng.choice(bank[split]).format(u=unit, c=cover)  # noqa: E731
    out = {"format": fmt}
    if single is not None:
        out["single_pdf"] = single
    how = {("pdf", True): "en un solo PDF", ("pdf", False): "en un PDF por página", ("png", None): "como imágenes PNG"}[(fmt, single)]
    lang = rng.choice([("Make a map for each feature of %s in PDF, a single file", "I’ll make the map series and export it."),
                       ("Faça um mapa para cada feição de %s em um só PDF", "Faço os mapas em série e exporto."),
                       ("Fais une carte pour chaque entité de %s dans un seul PDF", "Je fais les cartes en série et je les exporte.")])
    return context, [
        ("serie", say(_SERIES), "Hago un mapa por cada entidad.", [step("create_atlas", layer=pid)]),
        ("elegidos", "%s, sólo %s y %s" % (say(_SERIES), a, b), "Hago los mapas de esos dos lugares.",
         [step("create_atlas", layer=pid, names=[a, b])]),
        ("primeros", rng.choice(["Mapas de los %d primeros de %s según %s", "Un mapa para cada uno de los %d con mayor valor de %s, campo %s"]) % (
            top, cover, number), "Hago los mapas de los más altos.", [step("create_atlas", layer=pid, top=top, by=number)]),
        ("hojas", rng.choice([("Divide %s en %d hojas" % (cover, sheets), dict(grid=sheets)),
                              ("Cubre %s con hojas a escala 1:%d" % (cover, scale), dict(grid=0, scale=scale))]),
         "Divido la zona en hojas y hago un mapa de cada una.", None),
        ("aspecto", "%s en estilo %s, hoja %s %s, con el título «%s {%s}»" % (say(_SERIES), style, paper, orient, unit.capitalize(), name),
         "Hago los mapas con ese diseño.",
         [step("create_atlas", layer=pid, style=style, size=paper, orientation=orient, title="%s {%s}" % (unit.capitalize(), name))]),
        ("exportar", "Exporta %s %s" % (rng.choice(["el atlas " + cover, "todas las páginas de " + atlas]), how), "Exporto todas las páginas.",
         [step("export_atlas", layout=atlas, **out)]),
        ("tablero", say(_BOARDS), "Armo el dashboard.", [step("create_dashboard", layer=pid)]),
        ("tablero_datos", "%s con %s, %s y lo que hay de %s dentro" % (say(_BOARDS), numbers[0], numbers[1], points),
         "Armo el dashboard con esos datos.", [step("create_dashboard", layer=pid, fields=list(numbers), related=[sid])]),
        ("cambiar", rng.choice([("Pon el dashboard en estilo %s" % style, dict(style=style)),
                                ("Agrega una gráfica de dona y una tabla al dashboard", dict(charts=["+dona", "+tabla"])),
                                ("El dashboard en una hoja %s" % orient, dict(orientation=orient))]),
         "Rehago el dashboard con ese cambio.", None),
        ("paleta", rng.choice(["%s con la combinación %d de Wada", "%s, usa la paleta %d de Sanzo Wada"]) % (
            say(_SERIES if i % 2 else _BOARDS), wada), "Lo armo con esos colores de Wada.",
         [step("create_atlas" if i % 2 else "create_dashboard", layer=pid, palette=str(wada))]),
        ("falta", rng.choice(["Haz un mapa por cada %s", "Quiero un dashboard de cada %s", "Una lámina por cada %s, por favor"]) % rng.choice(
            ["predio", "hotel", "pozo", "parcela", "escuela", "clínica", "mercado", "vivero", "panteón", "rancho"]),
         "No veo esa capa en el proyecto. ¿Qué capa uso?", []),
        ("descarga", "Baja los municipios de %s y haz un mapa de cada uno" % (("Colima", "Jalisco", "Nayarit", "Sonora"),
                                                                              ("Durango",), ("Coahuila",))[split][i % (4 if split == 0 else 1)],
         "Bajo los municipios de INEGI y hago un mapa de cada uno.", None),
        ("idioma", lang[0] % cover, lang[1], [step("create_atlas", layer=pid, export=True, format="pdf", single_pdf=True)]),
    ]


def _resolve(cases, pid, board):
    """Las peticiones con dos formas llevan sus argumentos junto al texto: aquí se vuelven pasos."""
    out = []
    for tag, request, reply, steps in cases:
        if isinstance(request, tuple):
            request, args = request
            steps = [step("create_atlas", layer=pid, **args)] if tag == "hojas" else [step("create_dashboard", layout=board, **args)]
        elif tag == "descarga":
            state = request.split(" de ", 1)[1].split(" y ")[0]
            steps = [step("download_data", source="marco", codes=[state], themes=["municipios"]),
                     step("create_atlas", layer="Municipios de " + state)]
        out.append((tag, request, reply, steps))
    return out


def examples(split, i, rng):
    """(contexto, [(tema, petición, respuesta, pasos)])."""
    context, cases = _cases(split, i, rng)
    board = next(x for x in context.split("'") if x.startswith("Dashboard "))
    return context, _resolve(cases, "pol%d" % i, board)


def reserved():
    """Examen escrito a mano: ni las capas ni las frases aparecen en los datos de entrenamiento."""
    context = _context(("Manzanas catastrales", "manz"), ("Luminarias", "lum"), "CLAVE_MZA", ("PREDIOS", "VALOR"),
                       ("Atlas Manzanas catastrales", "Dashboard Manzanas catastrales"), 41)
    return context, [
        ("serie", "Ocupo que cada manzana catastral salga en su propia lámina.", "Hago una lámina por cada manzana.",
         [step("create_atlas", layer="manz")]),
        ("elegidos", "Láminas nada más de las manzanas M-014 y M-022.", "Hago las láminas de esas dos manzanas.",
         [step("create_atlas", layer="manz", names=["M-014", "M-022"])]),
        ("primeros", "De las 7 manzanas con más PREDIOS quiero su mapa, cada una en su hoja.", "Hago los mapas de las siete.",
         [step("create_atlas", layer="manz", top=7, by="PREDIOS")]),
        ("hojas", "Reparte Manzanas catastrales en 10 hojas para imprimirlas.", "Divido la zona en 10 hojas.",
         [step("create_atlas", layer="manz", grid=10)]),
        ("aspecto", "Una lámina por manzana catastral, que parezca pasada por imprenta antigua, en doble carta parada.", "Hago las láminas con ese diseño.",
         [step("create_atlas", layer="manz", style="atlas", size="doble carta", orientation="vertical")]),
        ("paleta", "El tablero de manzanas con la 118 del libro de Wada.", "Armo el dashboard con esos colores.",
         [step("create_dashboard", layer="manz", palette="118")]),
        ("falta", "Necesito una lámina de cada invernadero.", "No veo esa capa en el proyecto. ¿Qué capa uso?", []),
        ("descarga", "No tengo los municipios de Tlaxcala: consíguelos y saca uno por lámina.", "Bajo los municipios de INEGI y hago un mapa de cada uno.",
         [step("download_data", source="marco", codes=["Tlaxcala"], themes=["municipios"]), step("create_atlas", layer="Municipios de Tlaxcala")]),
        ("exportar", "Guárdame el atlas completo en un único PDF.", "Exporto todas las páginas.",
         [step("export_atlas", layout="Atlas Manzanas catastrales", format="pdf", single_pdf=True)]),
        ("tablero", "Que se vea en un tablero cómo va cada manzana catastral.", "Armo el dashboard.",
         [step("create_dashboard", layer="manz")]),
        ("tablero_datos", "Tablero de Manzanas catastrales: PREDIOS, VALOR y cuántas Luminarias hay.", "Armo el dashboard con esos datos.",
         [step("create_dashboard", layer="manz", fields=["PREDIOS", "VALOR"], related=["lum"])]),
        ("cambiar", "Ese dashboard lo quiero con fondo oscuro.", "Rehago el dashboard con ese cambio.",
         [step("create_dashboard", layout="Dashboard Manzanas catastrales", style="oscuro")]),
        ("idioma", "I need one page per block of Manzanas catastrales, exported as PNG.", "I’ll make the map series and export it.",
         [step("create_atlas", layer="manz", export=True, format="png")]),
    ]
