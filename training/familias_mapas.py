"""Ejemplos para que el modelo APRENDA a hacer y corregir mapas con diseño (2.48.0 a 2.53.0), no a repetir los de muestra.

Cada ejemplo se arma al azar: tema, lugar, nombres de capas, campos, SRC, layouts que ya existen y sólo los datos que la
persona decide dar. La frase se compone con pedazos intercambiables y en distinto orden, y el plan sale de los datos, no
de las reglas del complemento: así hay peticiones que las reglas no entienden. Las palabras se reparten: las de prueba
(`split` 2) no salen en entrenamiento, y tampoco sus lugares ni sus temas.

La usa `preparar_mapas.py`. Interfaz de una familia: `PREFIX`, `TOPICS`, `examples(split, i, rng)` y `reserved()`, que dan
casos `Case(tema, contexto, petición, respuesta, pasos, idioma, historial)`.
"""
from collections import namedtuple

PREFIX = "mapas_"
TOPICS = ("nuevo", "uso", "resaltar", "elemento", "varios", "textos", "leyenda", "hoja", "pastel", "wada", "poblacion",
          "corrige", "pregunta", "cual", "otra")
Case = namedtuple("Case", "topic context request reply steps lang history")
Case.__new__.__defaults__ = ("es", ())


def step(tool, **args):
    return {"tool": tool, "args": {k: v for k, v in args.items() if v is not None}}


# Más formas de decir lo mismo, sólo para entrenar (v13): son los temas donde la v12 falló más. La clave es la primera frase de cada lista.
MORE = {
    "cambia el título a «%s»": ("ese título no va, el bueno es «%s»", "arriba tiene que decir «%s»", "de encabezado quiero «%s»", "sustituye el título por «%s»", "me equivoqué en el título, es «%s»", "el rótulo principal: «%s»"),
    "agrega el subtítulo «%s»": ("le falta una línea chica bajo el título: «%s»", "segundo renglón del título: «%s»", "bajo el encabezado escribe «%s»", "mete «%s» como subtítulo", "el subtítulo cámbialo por «%s»"),
    "pon que la fuente es %s": ("aclara en el layout que los datos vienen de %s", "da crédito a %s por los datos en el layout", "abajo anota que la información es de %s", "la procedencia de los datos es %s, inclúyela en el layout",
                                "en el pie menciona a %s como fuente", "los datos me los pasó %s, que se note en el layout"),
    "pon que lo elaboró %s": ("el layout lo dibujó %s, anótalo", "que aparezca %s como autor en el layout", "crédito de autoría para %s en el layout", "responsable del mapa: %s", "quien lo hizo fue %s, ponlo en el layout"),
    "ponle la fecha": ("anota en el layout qué día es hoy", "que el layout diga de cuándo es", "agrega el día de hoy a la lámina", "fecha del día en el layout"),
    "agrega una nota que diga «%s» %s": ("hace falta un letrero «%s» %s del layout", "quiero un texto chiquito «%s» %s", "ponle la leyenda de advertencia «%s» %s", "inserta el texto «%s» %s de la hoja"),
    "titula la leyenda «%s»": ("el cuadro de símbolos se debe llamar «%s»", "cambia el nombre de la leyenda a «%s»", "encima de los símbolos escribe «%s»", "la leyenda encabézala con «%s»"),
    "quita el título de la leyenda": ("a la leyenda le sobra el título", "la leyenda empieza directo con los símbolos, sin título", "elimina el rótulo de la leyenda"),
    "quita %s de la leyenda": ("%s sobra en la leyenda", "elimina %s del cuadro de símbolos", "no menciones %s en la leyenda", "oculta %s en la simbología del layout"),
    "en la leyenda deja sólo %s": ("de la leyenda conserva %s y quita lo demás", "en el cuadro de símbolos nada más %s", "la simbología que traiga %s y ya", "reduce la leyenda a %s"),
    "en la leyenda cambia %s por «%s»": ("en vez de %s, que la leyenda ponga «%s»", "a %s llámale «%s» en la leyenda", "la simbología muestra %s; debería leerse «%s»", "corrige la leyenda: %s se llama «%s»",
                                         "para la leyenda, %s es «%s»", "que en la leyenda se lea, en lugar de %s, «%s»"),
    "que la leyenda sólo tenga lo que se ve en el mapa": ("borra de la leyenda las clases que no están en el mapa", "la leyenda sólo con lo que hay en pantalla", "no pongas en la leyenda lo que no se dibuja"),
    "pásame el layout a algo %s": ("dale otro aire al layout: %s", "transforma el layout, que quede %s", "me gustaría ver el layout %s", "cámbiale el estilo al layout, %s", "haz el layout de nuevo, %s"),
    "resalta %s en el layout": ("en el layout que se note %s", "haz que %s llame la atención en el layout", "atenúa todo salvo %s", "dale el foco a %s en el layout", "señala %s en la lámina"),
    "ya no resaltes nada en el layout": ("quítale el foco a esa zona del layout", "que el layout se vea parejo, sin nada resaltado"),
    "pon la hoja en %s": ("acomoda el layout en %s", "la hoja está al revés, va en %s", "gira la página, la quiero en %s", "necesito la lámina en %s"),
    "cambia la hoja a %s": ("la impresora es de %s, ajusta el layout", "que el layout quepa en una hoja %s", "redimensiona la lámina a %s", "el papel es %s", "lo pidieron en %s, cambia el tamaño del layout"),
    "adapta el layout %s": ("me pidieron el layout %s", "acomoda la lámina %s", "reacomoda el layout %s", "ese layout lo voy a usar %s", "prepara el mismo layout %s"),
    "la hoja de color %s": ("tiñe la página de %s", "quiero el papel del layout %s", "que el fondo de la lámina sea %s", "atrás de todo en el layout, %s"),
    "agrega al layout la lista de los más altos": ("en el layout falta la lista de los que van primero", "ponle al layout quiénes tienen más", "suma al layout una tabla corta con los mayores"),
    "agrega el mapa de ubicación": ("que se vea en qué parte del país está, con un mapita en el layout", "ponle su mapa de localización a la lámina", "quiero un recuadro de ubicación en el layout"),
    "agrega otra página al layout": ("el layout necesita dos páginas", "súmale una hoja al layout", "crea una página nueva en ese layout"),
    "ponle al layout %s": ("los colores del layout van con %s", "pinta el layout con %s", "que la lámina lleve %s"),
    "pinta %s en pastel": ("suaviza los colores de %s con pastel", "%s se ve muy fuerte, pásalo a pastel", "tonos pastel en %s", "a %s ponle colores pastel"),
    "pinta %s por %s en colores pastel": ("%s: colores pastel según %s", "divide %s por %s y usa pastel", "de %s quiero ver %s, en tonos pastel", "haz %s temático por %s, paleta pastel", "muestra %s con %s en pastelitos", "%s, tonos pastel, por %s"),
    " y hazme el mapa para imprimir": (", y enseguida el layout en pastel", " y ya con eso la lámina", ", además arma el mapa", " y termina con el layout", ", con su lámina"),
    "mapa de México con %s": ("¿en qué partes de México hay más y menos? muéstrame %s", "pinta el país según %s", "quiero comparar en todo México %s", "ponme en un mapa del país %s", "distribución de %s en México", "un mapa nacional con %s",
                              "¿cómo anda el país en %s? hazlo mapa", "un mapa de México completo, con %s"),
    "pon %s en %s": ("%s se ve mejor con la letra %s", "tipo de letra de %s: %s", "ponle a %s la fuente %s"), "haz más grande %s": ("crece %s", "%s debe verse de lejos, agrándalo", "dale más tamaño a %s"),
    "haz más chico %s": ("encoge %s", "%s se ve demasiado, redúcelo", "quítale tamaño a %s"), "mueve %s %s": ("%s va mejor %s", "recorre %s %s", "%s estorba, ponlo %s", "traslada %s %s", "cambia de lugar %s, va %s"),
    "quita %s": ("%s está de más", "no hace falta %s, quítalo", "deshazte de %s", "retira %s"), "la leyenda en %s columnas": ("la leyenda está muy larga, repártela en %s columnas", "leyenda de %s columnas"),
    "la barra de escala en %s": ("cambia las unidades de la barra de escala a %s", "que la escala gráfica marque %s"), "ponle marco %s a %s": ("dibuja un marco %s en %s", "ponle un contorno %s a %s"),
}


def part(split, items):
    """Reparto de palabras: 4 de cada 6 para entrenar, 1 para validar y 1 para la prueba."""
    items = list(items)
    if len(items) < 6:
        return items
    keep = [x for k, x in enumerate(items) if (k % 6 < 4, k % 6 == 4, k % 6 == 5)[split]]
    return (keep or items) + (list(MORE.get(items[0], ())) if split == 0 and isinstance(items[0], str) else [])


# ------------------------------------------------------------------------------------------------------ datos ficticios
PLACES = [("Colima", 6369), ("la cuenca del Pánuco", 32614), ("Sonora", 32612), ("Boyacá", 9377), ("Chiapas", 32615),
          ("Oaxaca", 6372), ("Cusco", 32719), ("Mendoza", 5344), ("Yucatán", 32616), ("Bahía de Banderas", 32613),
          ("Antioquia", 9377), ("Durango", 6372), ("Reynosa", 32614), ("Minas Gerais", 31983), ("la Huasteca", 32614),
          ("Valparaíso", 32719), ("Hidalgo", 6372), ("Cuenca", 32717), ("Nayarit", 32613), ("Baja California", 32611),
          ("Petén", 32616), ("Guanacaste", 5367), ("Puebla", 32614), ("Quintana Roo", 32616)]
# tema, nombres posibles de su capa, geometría, campos numéricos, campos de texto
THEMES = [
    ("ríos", ("Ríos", "rios_principales", "Corrientes de agua", "Red hídrica"), "MultiLineString", ("longitud_k", "caudal"), ("nombre", "tipo")),
    ("municipios", ("Municipios", "mun_2020", "Límite municipal", "00mun"), "MultiPolygon", ("POBTOT", "densidad", "AREA_KM2"), ("NOMGEO", "region")),
    ("escuelas", ("Escuelas", "centros_educativos", "Planteles"), "Point", ("alumnos", "docentes"), ("nivel", "turno")),
    ("carreteras", ("Carreteras", "red_vial", "Vialidades"), "MultiLineString", ("carriles", "transito"), ("tipo", "jurisdicc")),
    ("uso del suelo", ("Uso de suelo", "usv_s7", "Cobertura 2023"), "MultiPolygon", ("hectareas",), ("clase", "grupo")),
    ("hospitales", ("Hospitales", "clues_2024", "Unidades médicas"), "Point", ("camas", "consultas"), ("institucion", "nivel_at")),
    ("sismos", ("Sismos", "epicentros", "sismos_2015_2025"), "Point", ("magnitud", "profundidad"), ("clase_prof",)),
    ("zonas de cultivo", ("Cultivos", "parcelas_riego", "Zonas agrícolas"), "MultiPolygon", ("rendimiento", "superficie"), ("cultivo", "ciclo")),
    ("áreas protegidas", ("ANP", "Áreas protegidas", "reservas_nat"), "MultiPolygon", ("ha_total",), ("categoria", "decreto")),
    ("curvas de nivel", ("Curvas de nivel", "curvas_20m", "Contornos"), "MultiLineString", ("ELEV",), ("tipo",)),
    ("pozos de agua", ("Pozos", "aprovechamientos", "pozos_repda"), "Point", ("caudal", "prof_m"), ("uso", "acuifero")),
    ("pobreza", ("Pobreza municipal", "indicadores_social", "rezago"), "MultiPolygon", ("pct_pobre", "rezago_ind"), ("NOMGEO", "grado")),
    ("colonias", ("Colonias", "colonias_urb", "Barrios"), "MultiPolygon", ("viviendas", "habitantes"), ("nombre", "sector")),
    ("rutas de transporte", ("Rutas", "rutas_camion", "Transporte público"), "MultiLineString", ("pasajeros", "frecuencia"), ("ruta", "empresa")),
    ("incendios forestales", ("Incendios", "puntos_calor", "incendios_2024"), "Point", ("ha_quemad",), ("causa", "estado")),
    ("cuencas", ("Cuencas", "subcuencas", "RH_cuencas"), "MultiPolygon", ("area_km2", "escurrim"), ("nom_cuenca",)),
    ("ciclovías", ("Ciclovías", "red_ciclista", "carriles_bici"), "MultiLineString", ("km", "aforo"), ("estatus",)),
    ("sitios arqueológicos", ("Sitios arqueológicos", "zonas_inah", "vestigios"), "Point", ("visitantes",), ("periodo", "cultura")),
]
LAYOUTS = ("Mapa 1", "Mapa", "Localización", "Lámina final", "Entrega", "Carta base", "Plano general", "Tesis fig 3", "Reporte",
           "Hidrografía", "Mapa de riesgo", "Propuesta")
PEOPLE = ("Ana Torres", "Luis Peña", "Chuy Mora", "Equipo de catastro", "Marta Ríos", "Brigada Norte", "Dra. Salas", "J. Quispe")
SOURCES = ("INEGI 2020", "CONAGUA", "trabajo de campo 2024", "IGN Perú", "IDEAM", "SGM", "Catastro municipal", "OpenStreetMap")
STATES = ("Jalisco", "Sonora", "Veracruz", "Puebla", "Michoacán", "Chihuahua", "Tabasco", "Nuevo León", "Guerrero", "Zacatecas",
          "Campeche", "Sinaloa")
FONTS = ("Georgia", "Arial", "Montserrat", "Calibri", "Times New Roman", "Verdana", "Garamond", "Roboto")
COLORS = ("rojo", "azul marino", "verde", "gris", "negro", "blanco", "morado", "naranja", "café", "#1f4e79")


class World:
    """Proyecto ficticio: capas con nombre, id y campos, y los layouts que ya existen."""

    def __init__(self, split, i, rng, layouts=0, layers=None, polygon=False):
        self.place, self.crs = rng.choice(part(split, PLACES))
        themes = part(split, THEMES)
        first = [t for t in themes if not polygon or t[2] == "MultiPolygon"] or [t for t in THEMES if t[2] == "MultiPolygon"]
        chosen = [rng.choice(first)]
        rest = [t for t in themes if t is not chosen[0]]
        rng.shuffle(rest)
        chosen += rest[:(layers or rng.randint(1, 4)) - 1]
        self.layers, lines = [], []
        for k, (theme, names, geom, nums, texts) in enumerate(chosen):
            name = rng.choice(names)
            if rng.random() < 0.35:
                name += " " + self.place.replace("la ", "").replace("cuenca del ", "")
            lid = "%s_%04x" % ("".join(c if c.isalnum() else "_" for c in name), rng.randrange(65536))
            layer = dict(theme=theme, name=name, id=lid, geom=geom, nums=nums, texts=texts)
            self.layers.append(layer)
            fields = ", ".join(["%s:String" % f for f in texts] + ["%s:Real" % f for f in nums])
            lines.append("- %s [id=%s] vector/%s, SRC EPSG:%d, %s, %d entidades, campos: %s" % (
                name, lid, geom, self.crs, "visible" if rng.random() < 0.9 or not k else "oculta", rng.randint(12, 3000), fields))
        self.main = self.layers[0]
        self.layouts = rng.sample(part(split, LAYOUTS) if layouts <= 2 else LAYOUTS, layouts)
        sheets = ["- layout '%s': 1 página(s), %s mm, 0 guías" % (n, rng.choice(("279.4 x 215.9", "215.9 x 279.4", "420.0 x 297.0")))
                  for n in self.layouts]
        self.context = "SRC del mapa: EPSG:%d\nCapa activa: %s [id=%s]\nCapas:\n%s\nLayouts:%s" % (
            self.crs, self.main["name"], self.main["id"], "\n".join(lines), "\n" + "\n".join(sheets) if sheets else " ninguno")

    def title(self, rng):
        t = self.main["theme"]
        return rng.choice(("%s de %s", "%s en %s", "%s · %s")) % (t[:1].upper() + t[1:], self.place)


def join(rng, head, bits):
    """Pega los pedazos de una petición en orden variable, con la puntuación floja de un chat."""
    bits = [b for b in bits if b]
    rng.shuffle(bits)
    out = head
    for b in bits:
        out += rng.choice((" ", ", ", " ", ", ")) + b
    if rng.random() < 0.3:
        out = out[:1].upper() + out[1:]
    return out + rng.choice(("", "", "", ".", " por favor", " porfa"))


# ----------------------------------------------------------------------------------------------- mapa nuevo con diseño
MAKE = ("hazme un mapa", "quiero un mapa", "ármame un mapa", "necesito un mapa listo para entregar", "prepara el mapa",
        "genera una lámina", "crea un mapa presentable", "me ayudas con un mapa", "haz un mapa que se vea profesional",
        "saca un mapa bonito", "diseña una lámina", "monta un mapa bien hecho")
ABOUT = ("de %s", "con %s", "de la capa %s", "que muestre %s", "sobre %s", "donde salga %s")
STYLE = {       # estilo → formas de pedirlo, casi todas sin nombrarlo
    "oscuro": ("con fondo negro", "en modo oscuro", "oscurito", "con la hoja negra y letras claras", "tipo noche", "de fondo oscuro"),
    "atlas": ("como de atlas antiguo", "que parezca libro viejo", "en papel crema", "con aire clásico y letra con serifa",
              "estilo atlas", "con las líneas de agua en la costa"),
    "pastel": ("en colores pastel", "con tonos suavecitos", "en pastel como los mapas estadísticos", "con colores claros y tiernos",
               "estilo pastel", "con colores pastelitos"),
    "brillo": ("que las líneas brillen", "tipo luciérnagas", "con efecto neón", "como luces de ciudad en la noche",
               "estilo brillante", "que resplandezca"),
    "recorte": ("como papel recortado", "con efecto de recorte y sombra", "que parezca collage de papel", "estilo recorte",
                "como hecho con cartulina", "con sombritas de papel"),
    "suizo": ("con relieve tipo suizo", "al estilo Imhof", "como los mapas alpinos suizos", "con ese relieve cálido de los suizos",
              "estilo suizo", "con luz de montaña a la suiza"),
    "academico": ("para mi tesis, con coordenadas", "de aspecto académico", "como de artículo científico",
                  "sobrio, con contornos finos y coordenadas", "estilo académico", "para una revista científica"),
    "claro": ("limpio y blanco", "minimalista", "sencillo y claro", "con fondo blanco", "estilo claro", "moderno y con mucho aire"),
}
SCREEN = {
    "cuadrado": ("para subirlo a Instagram", "cuadrado para redes", "para mi página de Facebook", "en formato cuadrado",
                 "para una publicación", "para LinkedIn"),
    "historia": ("para una historia", "vertical para stories", "para un reel", "en formato de historia", "para TikTok",
                 "para mis historias de Instagram"),
    "presentacion": ("para una diapositiva", "para mi presentación", "en 16:9", "para PowerPoint", "para proyectarlo en la junta",
                     "a pantalla de proyector"),
}
PAPER = {"doble carta": ("en doble carta", "tamaño tabloide"), "oficio": ("en oficio", "en hoja oficio"), "a3": ("en A3", "tamaño A3"),
         "a4": ("en A4", "hoja A4"), "a0": ("en A0 para póster",), "carta": ("en carta", "tamaño carta")}
ORIENT = {"vertical": ("en vertical", "parado", "con la hoja vertical"), "horizontal": ("en horizontal", "apaisado", "acostado")}
TITLE = ("con el título «%s»", "titulado «%s»", "que se llame «%s»", "título: «%s»", "ponle de título «%s»", "que diga «%s» arriba")
SUB = ("subtítulo «%s»", "abajo del título pon «%s»", "con «%s» de subtítulo", "y de subtítulo «%s»")
BY = ("elaborado por %s", "autor %s", "lo hizo %s", "a nombre de %s", "elaboró: %s", "con el crédito de %s")
FROM = ("fuente: %s", "los datos son de %s", "citando a %s", "con fuente %s", "pon que la fuente es %s", "datos de %s")
NOINSET = ("sin mapita de ubicación", "no pongas mapa de localización", "sin el recuadro de ubicación")
RANK = ("con la lista de los más altos", "agrega el ranking", "y a un lado los primeros lugares", "con los cinco más altos")
FOCUS = ("resalta %s", "que destaque %s y lo demás apagado", "enfocado en %s", "con %s iluminado", "que sólo %s se vea con color",
         "poniendo atención en %s")
KEEP = ("sin cambiar mis colores", "respeta los colores que ya puse", "deja los colores como están")
REPLY = {"es": ("Armo el mapa con diseño.", "Preparo la lámina con lo que pediste.", "Hago el mapa y dejo tus capas como están."),
         "en": ("I'll lay out the map.",), "pt": ("Monto o mapa com design.",), "fr": ("Je compose la carte.",)}


def quote(rng, text):
    return text if rng.random() < 0.7 else text.replace("«", '"').replace("»", '"')


def new_map(split, rng, w, style=None, screen=None, count=None):
    """(petición, argumentos) de design_map con una mezcla de datos al azar."""
    def one(items):
        return rng.choice(part(split, items))
    args, bits = {}, []
    m = w.main
    if rng.random() < 0.75:                 # con el nombre de la capa o sólo con el tema: hay una capa que lo es
        spoken = m["name"] if rng.random() < 0.5 else m["theme"]
        args["layer"] = m["id"]
        head = one(MAKE) + " " + one(ABOUT) % spoken
    else:
        head = one(MAKE)
    style = style or (rng.choice(list(STYLE)) if rng.random() < 0.6 else None)
    if style:
        args["style"] = style
        bits.append(one(STYLE[style]))
    if screen or rng.random() < 0.2:
        screen = screen or rng.choice(list(SCREEN))
        args["size"] = screen
        bits.append(one(SCREEN[screen]))
    else:
        if rng.random() < 0.35:
            p = rng.choice(list(PAPER))
            args["size"] = p
            bits.append(rng.choice(PAPER[p]))
        if rng.random() < 0.3:
            o = rng.choice(list(ORIENT))
            args["orientation"] = o
            bits.append(rng.choice(ORIENT[o]))
    if rng.random() < 0.4:
        args["title"] = w.title(rng)
        bits.append(quote(rng, one(TITLE) % args["title"]))
        if rng.random() < 0.3:
            args["subtitle"] = rng.choice(("Escala regional", "Datos de 2024", "Avance preliminar", "Zona de estudio", "Versión 2"))
            bits.append(quote(rng, rng.choice(SUB) % args["subtitle"]))
    if rng.random() < 0.2:
        args["author"] = one(PEOPLE)
        bits.append(one(BY) % args["author"])
    if rng.random() < 0.2:
        args["source"] = one(SOURCES)
        bits.append(one(FROM) % args["source"])
    if rng.random() < 0.15:
        s = rng.choice((5000, 10000, 20000, 50000, 75000, 100000, 250000, 1000000))
        args["scale"] = s
        bits.append(rng.choice(("a escala 1:%s", "1:%s", "en escala 1:%s")) % rng.choice(("%d" % s, "{:,}".format(s), "{:,}".format(s).replace(",", " "))))
    if rng.random() < 0.1:
        args["inset"] = False
        bits.append(rng.choice(NOINSET))
    if rng.random() < 0.08:
        args["keep_colors"] = True
        bits.append(rng.choice(KEEP))
    if m["geom"] == "MultiPolygon" and rng.random() < 0.12:
        args["ranking"] = True
        bits.append(rng.choice(RANK))
    return join(rng, head, bits), args


OTHER = {       # frases nativas; los datos se rellenan igual que en español
    "en": (("make a %s map of %s", "I need a %s map showing %s", "design a %s print map of %s", "put together a %s map with %s"),
           {"oscuro": ("dark", "night-style"), "atlas": ("vintage atlas", "old-book style"), "pastel": ("pastel", "soft pastel"),
            "brillo": ("glowing", "firefly"), "recorte": ("paper-cut", "cut-paper"), "suizo": ("Swiss-style relief", "Imhof-like"),
            "academico": ("scholarly", "thesis-style"), "claro": ("clean", "minimal white")},
           {"cuadrado": "for Instagram", "historia": "as a story", "presentacion": "for my slides"},
           'titled "%s"', "source: %s", "highlight %s"),
    "pt": (("faça um mapa %s de %s", "preciso de um mapa %s com %s", "monte um mapa %s mostrando %s", "crie um mapa %s de %s"),
           {"oscuro": ("escuro", "com fundo preto"), "atlas": ("de atlas antigo", "estilo atlas"), "pastel": ("em tons pastel", "pastel"),
            "brillo": ("brilhante", "estilo vaga-lume"), "recorte": ("de papel recortado", "estilo recorte"), "suizo": ("de relevo suíço", "estilo suíço"),
            "academico": ("acadêmico", "para tese"), "claro": ("limpo", "claro e minimalista")},
           {"cuadrado": "para o Instagram", "historia": "para stories", "presentacion": "para a minha apresentação"},
           "com o título «%s»", "fonte: %s", "destaque %s"),
    "fr": (("fais une carte %s de %s", "il me faut une carte %s avec %s", "prépare une carte %s montrant %s", "crée une carte %s de %s"),
           {"oscuro": ("sombre", "à fond noir"), "atlas": ("façon atlas ancien", "style atlas"), "pastel": ("aux tons pastel", "pastel"),
            "brillo": ("lumineuse", "style luciole"), "recorte": ("en papier découpé", "style papier découpé"), "suizo": ("en relief suisse", "style suisse"),
            "academico": ("académique", "pour ma thèse"), "claro": ("épurée", "claire et sobre")},
           {"cuadrado": "pour Instagram", "historia": "pour une story", "presentacion": "pour mes diapositives"},
           "intitulée « %s »", "source : %s", "mets en évidence %s"),
}


def foreign_map(split, rng, w, lang):
    heads, styles, screens, title, source, focus = OTHER[lang]
    style = rng.choice(list(styles))
    args = {"layer": w.main["id"], "style": style}
    text = heads[{0: rng.randrange(2), 1: 2, 2: 3}[split]] % (rng.choice(styles[style]), w.main["name"])
    if rng.random() < 0.4:
        s = rng.choice(list(screens))
        args["size"] = s
        text += " " + screens[s]
    if rng.random() < 0.4:
        args["title"] = w.title(rng)
        text += ", " + title % args["title"]
    if rng.random() < 0.3:
        args["source"] = rng.choice(SOURCES)
        text += ", " + source % args["source"]
    if rng.random() < 0.25:
        args["focus"] = rng.choice(part(split, STATES))
        text += ", " + focus % args["focus"]
    return text, args


# --------------------------------------------------------------------------------------------- cambios a un layout
ITEMS = {"titulo": ("el título", "el encabezado", "el titular"), "subtitulo": ("el subtítulo",),
         "leyenda": ("la leyenda", "la simbología", "el cuadro de símbolos"), "norte": ("el norte", "la flecha del norte", "la rosa de los vientos"),
         "escala": ("la barra de escala", "la escala gráfica"), "ubicacion": ("el mapa de ubicación", "el mapita de localización"),
         "mapa": ("el mapa",), "creditos": ("los créditos",), "logo": ("el logo",), "textos": ("todas las letras", "los textos")}
SPOTS = {"arriba-izquierda": ("arriba a la izquierda", "en la esquina superior izquierda"), "arriba-derecha": ("arriba a la derecha", "en la esquina superior derecha"),
         "abajo-izquierda": ("abajo a la izquierda", "en la esquina inferior izquierda"), "abajo-derecha": ("abajo a la derecha", "en la esquina inferior derecha"),
         "arriba": ("hasta arriba",), "abajo": ("hasta abajo",), "centro": ("al centro", "en medio")}


def item_change(split, rng, kinds=None):
    """(frase, paso) de un cambio a un elemento."""
    def say(item):
        return rng.choice(ITEMS[item])

    def words(*options):
        return rng.choice(part(split, options))
    kind = rng.choice(kinds or ("font", "size", "smaller", "pt", "color", "bold", "move", "remove", "frame", "background", "columns", "units",
                                "segments", "rotate", "inside", "below", "align", "opacity", "grid"))
    if kind == "font":
        it, f = rng.choice(("titulo", "leyenda", "textos", "subtitulo")), rng.choice(FONTS)
        return words("pon %s en %s", "cambia la letra de %s a %s", "usa en %s la tipografía %s", "quiero %s con letra %s",
                     "que %s vaya en %s", "pásame %s a %s") % (say(it), f), step("edit_layout_item", item=it, font=f)
    if kind == "size":
        it = rng.choice(("titulo", "leyenda", "norte", "escala", "ubicacion", "textos"))
        return words("haz más grande %s", "agranda %s", "%s se ve chiquito, súbele", "%s casi no se lee, hazlo mayor", "auméntale a %s",
                     "%s más grandecito") % say(it), step("edit_layout_item", item=it, size_percent=130)
    if kind == "smaller":
        it = rng.choice(("titulo", "leyenda", "norte", "escala", "ubicacion"))
        return words("haz más chico %s", "achica %s", "%s está enorme, bájale", "reduce %s", "%s ocupa demasiado, hazlo menor",
                     "%s un poco más pequeño") % say(it), step("edit_layout_item", item=it, size_percent=77)
    if kind == "pt":
        it, n = rng.choice(("titulo", "subtitulo", "leyenda", "textos")), rng.choice((8, 9, 10, 12, 14, 18, 24, 28, 36))
        return words("pon %s en %d puntos", "%s a %d pt", "letra de %s de %d puntos", "que %s mida %d puntos", "%s en tamaño %d",
                     "deja %s a %d puntos") % (say(it), n), step("edit_layout_item", item=it, size_pt=n)
    if kind == "color":
        it, c = rng.choice(("titulo", "subtitulo", "norte", "escala", "textos")), rng.choice(COLORS)
        return words("pon %s en %s", "%s de color %s", "cambia %s a %s", "quiero %s %s", "pinta %s de %s", "que %s sea %s") % (
            say(it), c), step("edit_layout_item", item=it, color=c)
    if kind == "bold":
        it = rng.choice(("titulo", "subtitulo", "leyenda"))
        on = rng.random() < 0.7
        return (words("pon %s en negritas", "%s con letra gruesa", "remarca %s en negrita", "%s más gordito de letra", "negritas para %s",
                      "engruesa %s") if on else words("quítale las negritas a %s", "%s sin negritas")) % say(it), \
            step("edit_layout_item", item=it, bold=on)
    if kind == "move":
        it, s = rng.choice(("leyenda", "norte", "escala", "ubicacion", "logo", "titulo")), rng.choice(list(SPOTS))
        return words("mueve %s %s", "pon %s %s", "pásame %s %s", "quiero %s %s", "coloca %s %s", "acomoda %s %s") % (
            say(it), rng.choice(SPOTS[s])), step("edit_layout_item", item=it, position=s)
    if kind == "remove":
        it = rng.choice(("norte", "escala", "ubicacion", "subtitulo", "logo", "creditos"))
        return words("quita %s", "elimina %s", "%s no lo necesito, bórralo", "saca %s", "sin %s", "ya no quiero %s") % say(it), \
            step("remove_layout_item", item=it)
    if kind == "frame":
        it, c = rng.choice(("mapa", "leyenda", "ubicacion")), rng.choice(COLORS[:6])
        if rng.random() < 0.4:
            return words("quita el marco de %s", "%s sin borde", "bórrale el recuadro a %s") % say(it), step("edit_layout_item", item=it, frame="no")
        return words("ponle marco %s a %s", "un borde %s para %s", "enmarca en %s %s", "recuadro %s alrededor de %s", "contorno %s a %s",
                     "marco color %s en %s") % (c, say(it)), step("edit_layout_item", item=it, frame=c)
    if kind == "background":
        it, c = rng.choice(("leyenda", "titulo", "escala")), rng.choice(COLORS[:7])
        return words("fondo %s para %s", "pon fondo %s a %s", "que tenga fondo %s %s", "rellena de %s %s", "ponle atrás un %s a %s",
                     "un fondito %s en %s") % (c, say(it)), step("edit_layout_item", item=it, background=c)
    if kind == "columns":
        n = rng.choice((2, 3))
        return words("la leyenda en %s columnas", "parte la simbología en %s columnas", "acomoda la leyenda en %s columnas",
                     "que la leyenda tenga %s columnas", "simbología a %s columnas", "divide la leyenda en %s") % ("dos", "tres")[n - 2], \
            step("edit_layout_item", item="leyenda", columns=n)
    if kind == "units":
        u, s = rng.choice((("millas", "mi"), ("metros", "m"), ("kilómetros", "km"), ("pies", "ft")))
        return words("la barra de escala en %s", "cambia la escala gráfica a %s", "que la barra diga %s", "usa %s en la barra de escala",
                     "la escala gráfica que mida en %s", "barra en %s") % u, step("edit_layout_item", item="escala", units=s)
    if kind == "segments":
        n = rng.choice((2, 3, 4, 5))
        return words("la barra de escala con %d segmentos", "divide la escala gráfica en %d partes", "%d segmentos en la barra de escala",
                     "que la barra tenga %d tramos", "pon %d divisiones a la barra de escala", "barra de escala de %d segmentos") % n, \
            step("edit_layout_item", item="escala", segments=n)
    if kind == "rotate":
        n = rng.choice((10, 15, 30, 45, 90, 180))
        return words("gira el mapa del layout %d grados", "rota %d grados el mapa del layout", "inclina el mapa del layout %d°",
                     "dale %d grados de giro al mapa del layout", "voltea el mapa del layout %d grados", "mapa del layout girado %d grados") % n, \
            step("edit_layout_item", item="mapa", rotation=n)
    if kind == "inside":
        it = rng.choice(("leyenda", "norte", "escala", "ubicacion"))
        return words("mete %s dentro del mapa", "que %s quede encima del mapa", "pon %s adentro del mapa", "quiero %s dentro del mapa",
                     "%s que vaya sobre el mapa", "acomoda %s dentro del recuadro del mapa") % say(it), step("edit_layout_item", item=it, inside="mapa")
    if kind == "below":
        a, b = rng.sample(("leyenda", "escala", "norte", "ubicacion"), 2)
        return words("pon %s debajo de %s", "%s abajo de %s", "baja %s para que quede bajo %s", "acomoda %s debajo de %s", "que %s esté debajo de %s",
                     "%s justo debajo de %s") % (say(a), say(b)), step("edit_layout_item", item=a, next_to=b, side="abajo")
    if kind == "align":
        it, a = rng.choice(("titulo", "subtitulo")), rng.choice(("izquierda", "centro", "derecha"))
        return words("alinea %s a la %s", "%s cargado a la %s", "texto de %s a la %s", "justifica %s a la %s", "%s pegado a la %s",
                     "que %s empiece a la %s").replace("a la %s", "al %s" if a == "centro" else "a la %s") % (say(it), a), \
            step("edit_layout_item", item=it, align=a)
    if kind == "opacity":
        n = rng.choice((30, 50, 70, 80))
        text = words("deja la leyenda al %d %% de opacidad", "logo al %d %% de opacidad", "haz la leyenda semitransparente, %d %%",
                     "opacidad de %d %% para la leyenda", "baja la opacidad de la leyenda a %d %%", "la leyenda con %d %% de opacidad") % n
        return text, step("edit_layout_item", item="logo" if "logo" in text else "leyenda", opacity=n / 100)
    return words("quita la cuadrícula del mapa", "sin cuadrícula en el layout", "borra las coordenadas del marco", "no quiero la retícula en el mapa",
                 "elimina la cuadrícula", "saca la retícula del layout"), step("remove_map_grid")


def text_change(split, rng, w):
    def words(*options):
        return rng.choice(part(split, options))
    role = rng.choice(("titulo", "subtitulo", "fuente", "autor", "fecha", "nota"))
    if role == "titulo":
        t = w.title(rng)
        return words("cambia el título a «%s»", "que el título diga «%s»", "el título debe ser «%s»", "corrige el título: «%s»", "ponle «%s» como título",
                     "renombra el título del layout como «%s»") % t, step("set_layout_text", role=role, text=t)
    if role == "subtitulo":
        t = rng.choice(("Avance de marzo", "Zona de estudio", "Escala regional", "Resultados preliminares", "Datos de 2024"))
        return words("agrega el subtítulo «%s»", "debajo del título pon «%s»", "subtítulo: «%s»", "que lleve de subtítulo «%s»", "ponle «%s» abajo del título",
                     "falta el subtítulo, que diga «%s»") % t, step("set_layout_text", role=role, text=t)
    if role == "fuente":
        t = rng.choice(part(split, SOURCES))
        return words("pon que la fuente es %s", "fuente de los datos: %s", "agrega la fuente %s", "cita la fuente: %s", "los datos son de %s, ponlo en el layout",
                     "que diga fuente %s") % t, step("set_layout_text", role=role, text=t)
    if role == "autor":
        t = rng.choice(part(split, PEOPLE))
        return words("pon que lo elaboró %s", "agrega mi nombre: %s", "autor del layout: %s", "que diga elaboró %s", "firma el layout como %s",
                     "en el layout pon de autor a %s") % t, step("set_layout_text", role=role, text=t)
    if role == "fecha":
        return words("ponle la fecha", "agrega la fecha de hoy al layout", "falta la fecha en el layout", "que salga la fecha", "incluye la fecha actual en el layout",
                     "el layout necesita fecha"), step("set_layout_text", role=role)
    t = rng.choice(("Mapa preliminar", "Prohibida su reproducción", "Coordenadas en UTM", "Límites no oficiales", "Uso interno"))
    s = rng.choice(list(SPOTS)[:4])
    return words("agrega una nota que diga «%s» %s", "pon el texto «%s» %s", "escribe «%s» %s del layout", "una notita «%s» %s", "añade «%s» %s como nota",
                 "nota: «%s», %s") % (t, rng.choice(SPOTS[s])), step("set_layout_text", role=role, text=t, position=s)


def legend_change(split, rng, w):
    def words(*options):
        return rng.choice(part(split, options))
    names = [l["name"] for l in w.layers]
    kind = rng.choice(("title", "notitle", "remove", "rename", "visible") + (("keep",) if len(names) > 1 else ()))
    a = rng.choice(names)
    if kind == "title":
        t = rng.choice(("Simbología", "Signos convencionales", "Leyenda", "Elementos", "Clases", "Referencias"))
        return words("titula la leyenda «%s»", "que la leyenda se llame «%s»", "encabezado de la leyenda: «%s»", "el título de la leyenda debe ser «%s»",
                     "arriba de la simbología pon «%s»", "ponle «%s» de título a la leyenda") % t, step("edit_layout_legend", title=t)
    if kind == "notitle":
        return words("quita el título de la leyenda", "la leyenda sin título", "no quiero encabezado en la simbología", "borra lo que dice arriba de la leyenda",
                     "leyenda sin encabezado", "la simbología que no lleve título"), step("edit_layout_legend", title="")
    if kind == "remove":
        return words("quita %s de la leyenda", "en la simbología no debe salir %s", "saca %s de la leyenda", "la leyenda sin %s", "borra %s de la simbología",
                     "que %s no aparezca en la leyenda") % a, step("edit_layout_legend", remove=[a])
    if kind == "keep":
        k = rng.sample(names, rng.randint(1, max(1, len(names) - 1)))
        return words("en la leyenda deja sólo %s", "que la simbología muestre únicamente %s", "leyenda sólo con %s", "sólo quiero %s en la leyenda",
                     "limita la simbología a %s", "la leyenda nada más con %s") % " y ".join(k), step("edit_layout_legend", keep=k)
    if kind == "rename":
        t = rng.choice(("Zona de estudio", "Red principal", "Datos 2024", "Infraestructura", "Unidades", "Cobertura"))
        return words("en la leyenda cambia %s por «%s»", "que %s salga como «%s» en la leyenda", "renombra %s a «%s» en la simbología", "la leyenda dice %s, pon «%s»",
                     "en la simbología, %s debe decir «%s»", "ponle a %s el nombre «%s» sólo en la leyenda") % (a, t), \
            step("edit_layout_legend", rename={a: t})
    return words("que la leyenda sólo tenga lo que se ve en el mapa", "quita de la leyenda lo que no aparece", "leyenda filtrada a lo visible",
                 "en la simbología sólo lo que sale en el mapa", "la leyenda trae cosas que ni se ven, límpiala", "ajusta la leyenda a lo que se alcanza a ver"), \
        step("edit_layout_legend", only_visible=True)


def page_change(split, rng):
    def words(*options):
        return rng.choice(part(split, options))
    kind = rng.choice(("style", "style", "focus", "focus", "nofocus", "orientation", "size", "both", "screen", "background", "ranking", "inset", "add", "wada"))
    if kind == "style":
        s = rng.choice(list(STYLE))
        return words("pásame el layout a algo %s", "ese mismo layout pero %s", "cambia el layout, lo quiero %s", "rehaz el layout %s", "el layout mejor %s",
                     "y si el layout fuera %s") % rng.choice(part(split, STYLE[s])), step("edit_layout_page", style=s)
    if kind == "focus":
        p = rng.choice(part(split, STATES))
        return words("resalta %s en el layout", "que destaque %s y lo demás se apague", "ilumina sólo %s", "quiero que la atención caiga en %s",
                     "opaca todo menos %s", "pon a %s como protagonista del mapa") % p, step("edit_layout_page", focus=p)
    if kind == "nofocus":
        return words("ya no resaltes nada en el layout", "quita el resaltado del layout", "regresa el layout a como estaba sin enfoque", "que ya no haya un lugar destacado",
                     "sin zona iluminada en el layout", "apaga el enfoque del layout"), step("edit_layout_page", focus="no")
    if kind == "orientation":
        o = rng.choice(("vertical", "horizontal"))
        return words("pon la hoja en %s", "voltea el layout a %s", "la página en %s", "quiero el layout en %s", "cambia la orientación a %s", "la lámina mejor en %s") % o, \
            step("edit_layout_page", orientation=o)
    if kind == "size":
        p = rng.choice(("a3", "a4", "oficio", "doble carta", "carta"))
        return words("cambia la hoja a %s", "pasa el layout a tamaño %s", "lo voy a imprimir en %s, ajusta la hoja", "hoja %s para el layout", "la página tamaño %s",
                     "el layout en %s") % p, step("edit_layout_page", size=p)
    if kind == "both":
        p, o = rng.choice(("a3", "a4", "oficio", "doble carta", "carta")), rng.choice(("vertical", "horizontal"))
        return words("el layout en %s y %s", "cambia la hoja del layout a %s en %s", "página %s, %s, para el layout", "quiero la lámina en %s, orientación %s", "pon el layout tamaño %s, en %s",
                     "deja la hoja del layout en %s %s") % (p, o), step("edit_layout_page", size=p, orientation=o)
    if kind == "screen":
        s = rng.choice(list(SCREEN))
        return words("adapta el layout %s", "quiero ese layout %s", "ajusta la lámina %s", "el layout, ahora %s", "convierte el layout %s", "deja el layout listo %s") % \
            rng.choice(part(split, SCREEN[s])), step("edit_layout_page", size=s)
    if kind == "background":
        c = rng.choice(("crema", "gris claro", "blanco", "azul claro", "negro", "beige"))
        return words("la hoja de color %s", "pon la página %s", "fondo del layout %s", "que el papel sea %s", "cambia el color de la hoja a %s", "hoja %s de fondo") % c, \
            step("edit_layout_page", background=c)
    if kind == "ranking":
        on = rng.random() < 0.7
        return (words("agrega al layout la lista de los más altos", "pon el ranking en el layout", "que salgan los primeros lugares en el layout",
                      "quiero ver los cinco mayores a un lado", "incluye un top en el layout", "mete los valores más altos en una lista del layout") if on else
                words("quita el ranking del layout", "sin la lista de los más altos")), step("edit_layout_page", ranking=on)
    if kind == "inset":
        return words("agrega el mapa de ubicación", "falta el mapita de localización, ponlo", "que el layout traiga su mapa de ubicación", "ponle un recuadro que diga dónde está",
                     "incluye un mapa de localización", "el layout necesita mapa de ubicación"), step("edit_layout_page", inset=True)
    if kind == "add":
        return words("agrega otra página al layout", "necesito una segunda hoja", "ponle una página más", "una hoja extra al layout", "añade una página en blanco",
                     "el layout con otra hoja"), step("edit_layout_page", add_page=True)
    spec, said = wada_spec(split, rng)
    return words("ponle al layout %s", "cambia los colores del layout a %s", "que el layout use %s", "el layout con %s", "aplica al layout %s", "recolorea el layout con %s") % said, \
        step("edit_layout_page", palette=spec)


# ------------------------------------------------------------------------------------------------------- colores
TONES = (("verdes suaves", "verde suave"), ("azules", "azul"), ("tonos tierra", "terroso"), ("cálidos", "calido"), ("fríos", "frio"), ("ocres y rojos", "rojo ocre"),
         ("vivos", "vivo"), ("con mucho contraste", "contraste"), ("morados", "morado"), ("rosas claros", "rosa claro"), ("verdes y azules", "verde azul"),
         ("cafés", "cafe"), ("oscuros", "oscuro"), ("azules apagados", "azul suave"), ("amarillos", "amarillo"), ("turquesas", "turquesa"), ("de bosque", "vegetacion"),
         ("de mar", "agua"))


def wada_spec(split, rng):
    """(valor del parámetro, cómo se dijo)."""
    if rng.random() < 0.5:
        n = rng.randint(1, 348)
        while n % 6 not in ((0, 1, 2, 3), (4,), (5,))[split]:
            n = rng.randint(1, 348)
        return "%d" % n, rng.choice(("la combinación %d de Wada", "la paleta %d de Sanzo Wada", "la combinación %d del libro de Wada", "Wada %d")) % n
    said, spec = rng.choice(part(split, TONES))
    return spec, rng.choice(("una paleta de Wada en %s", "colores de Sanzo Wada %s", "una combinación de Wada con %s", "tonos de Wada %s")) % said


def pastel_case(split, rng, w):
    def words(*options):
        return rng.choice(part(split, options))
    m = w.main
    r = rng.random()
    if r < 0.25:
        few = rng.sample(w.layers, min(len(w.layers), rng.randint(1, 3)))
        return words("pinta %s en pastel", "dale colores suaves a %s", "colores pastel para %s", "%s en tonos pastelitos", "quiero %s con colores tenues",
                     "ponle pastel a %s") % " y ".join(l["name"] for l in few), [step("apply_pastel_colors", layers=[l["id"] for l in few])]
    field = rng.choice(m["nums"] if rng.random() < 0.7 else m["texts"])
    args = dict(layers=[m["id"]], field=field)
    text = words("pinta %s por %s en colores pastel", "%s según %s, en pastel", "clasifica %s por el campo %s con tonos suaves", "colorea %s con pastel usando %s",
                 "en %s representa %s con colores pastel", "que %s se pinte por %s, suavecito") % (m["name"], field)
    if rng.random() < 0.3 and field in m["nums"]:
        args["classes"] = rng.choice((3, 4, 6, 7))
        text += rng.choice((" en %d clases", ", %d grupos", " con %d rangos")) % args["classes"]
    if rng.random() < 0.3:
        args["colors"] = rng.choice(("azul", "verde", "morado", "azul y amarillo", "verde y morado"))
        text += rng.choice((", sólo %s", " (en %s)", " tirando a %s")) % args["colors"]
    steps = [step("apply_pastel_colors", **args)]
    if rng.random() < 0.45:
        steps.append(step("design_map", layer=m["id"], style="pastel"))
        text += words(" y hazme el mapa para imprimir", " y arma la lámina en pastel", ", luego prepara el layout con ese estilo", " y saca el mapa ya con título y leyenda",
                      " y déjame el mapa listo", " y de una vez el layout")
    return text, steps


def wada_case(split, rng, w):
    def words(*options):
        return rng.choice(part(split, options))
    m = w.main
    spec, said = wada_spec(split, rng)
    pick = {"palette": int(spec)} if spec.isdigit() else {"query": spec}
    r = rng.random()
    if r < 0.4:                             # mapa completo
        args = {"layer": m["id"], "palette": spec}
        style = rng.choice(("", "", "oscuro", "atlas", "academico", "recorte"))
        text = "%s de %s %s" % (rng.choice(part(split, MAKE)), m["name"], words("con %s", "usando %s", "en %s", "que lleve %s", "y ponle %s", "coloreado con %s") % said)
        if style:
            args["style"] = style
            text += ", " + rng.choice(part(split, STYLE[style]))
        if rng.random() < 0.3:
            args["title"] = w.title(rng)
            text += ", " + rng.choice(part(split, TITLE)) % args["title"]
        return text, [step("design_map", **args)]
    if r < 0.6:
        field = rng.choice(m["texts"] + m["nums"])
        text = words("pinta %s por %s con %s", "%s según %s, usando %s", "clasifica %s por %s con %s", "representa en %s el campo %s con %s", "%s coloreado por %s con %s",
                     "que %s muestre %s con %s") % (m["name"], field, said)
        steps = [step("apply_color_palette", layers=[m["id"]], field=field, **pick)]
        if rng.random() < 0.5:
            steps.append(step("design_map", layer=m["id"], palette=spec))
            text += words(" y hazme el mapa", " y prepara el layout con los mismos colores", " y saca la lámina", " y arma el mapa para imprimir", " y déjalo en un layout",
                          " y luego el mapa completo")
        return text, steps
    if r < 0.8:
        few = rng.sample(w.layers, min(len(w.layers), rng.randint(1, 3)))
        return words("aplica %s a %s", "ponle %s a %s", "usa %s en %s", "dale %s a %s", "quiero %s en %s", "colorea con %s: %s") % (said, " y ".join(l["name"] for l in few)), \
            [step("apply_color_palette", layers=[l["id"] for l in few], **pick)]
    if spec.isdigit():
        return words("enséñame la combinación %s de Wada", "¿cómo es la paleta %s de Wada?", "muéstrame Wada %s", "quiero ver la combinación %s de Sanzo Wada",
                     "¿qué colores trae la combinación %s de Wada?", "a ver la número %s de Wada") % spec, [step("find_color_palettes", query="combinacion " + spec)]
    size = rng.choice((None, None, 2, 3, 4))
    text = words("muéstrame %s", "¿qué opciones hay de %s?", "busca %s", "recomiéndame %s", "sugiere %s", "a ver, %s para escoger") % said
    return text + (" de %d colores" % size if size else ""), [step("find_color_palettes", query=spec, size=size)]


POP = {"poblacion": ("la población", "cuánta gente vive", "los habitantes"), "crecimiento": ("el crecimiento de la población", "cuánto ha crecido la población"),
       "urbana": ("la población urbana",), "indigena": ("los hablantes de lengua indígena", "la población indígena"), "afro": ("la población afromexicana",),
       "migracion": ("la migración entre estados", "el saldo migratorio"), "pea": ("la población económicamente activa",)}
VARS = ("viviendas con internet", "escolaridad", "viviendas con refrigerador", "población con discapacidad", "viviendas con automóvil", "población de 60 años y más")


def population_case(split, rng):
    def words(*options):
        return rng.choice(part(split, options))
    args = {}
    if rng.random() < 0.6:
        t = rng.choice(list(POP))
        args["topic"], what = t, rng.choice(POP[t])
    else:
        what = rng.choice(part(split, VARS))
        args["topic"], args["variable"] = "variable", what
    text = words("mapa de México con %s", "quiero ver en un mapa del país %s", "hazme el mapa nacional de %s", "cómo se reparte en México %s, en un mapa",
                 "un mapa de todo México sobre %s", "representa %s en el país") % what
    if rng.random() < 0.5:
        args["level"] = rng.choice(("estados", "municipios"))
        text += rng.choice((" por %s", ", a nivel de %s", " por cada %s")).replace("por cada %s", "por %s") % {"estados": "estado", "municipios": "municipio"}[args["level"]]
    elif rng.random() < 0.4:
        s = rng.sample(part(split, STATES), 2)
        args["states"] = s
        text += rng.choice((", sólo %s y %s", " pero nada más de %s y %s")) % tuple(s)
    spec = None
    r = rng.random()
    if r < 0.25:
        spec, said = wada_spec(split, rng)
        args["colors"] = "wada " + spec
        text += ", con " + said
    elif r < 0.4:
        args["colors"] = "vivo"
        text += rng.choice((" con colores vivos", ", en colores fuertes", " y colores intensos"))
    elif r < 0.55:
        args["colors"] = "clasico"
        text += rng.choice((" con los colores clásicos", ", en la rampa clásica", " con colores clásicos, no pastel"))
    steps = [step("make_population_map", **args)]
    if rng.random() < 0.4:
        steps.append(step("design_map", style="pastel", palette=spec) if args.get("colors") not in ("vivo", "clasico") else
                     step("design_map", keep_colors=True))
        text += words(" y prepáralo para imprimir", " y arma la lámina", " y hazle su layout bonito", " y déjalo con título, leyenda y escala", " y saca el layout",
                      " y móntalo en una hoja")
    return text, steps


# ------------------------------------------------------------------------------------------- conversación y preguntas
def follow_up(split, rng, w):
    """Segunda petición que depende de la anterior: «ahora en oscuro», «no, más grande», «y también para historias»."""
    def words(*options):
        return rng.choice(part(split, options))
    text, args = new_map(split, rng, w)
    title = args.get("title") or w.main["name"]
    before = [step("design_map", **args)]
    result = {"message": "Hice el mapa '%s' con estilo %s." % (title, args.get("style", "claro")), "layout": title, "style": args.get("style", "claro")}
    history = (text, before, result)
    r = rng.random()
    if r < 0.3:
        s = rng.choice([x for x in STYLE if x != args.get("style")])
        return history, words("ahora %s", "mejor %s", "¿y si lo pones %s?", "me gustó, pero lo quiero %s", "cámbialo, %s", "otra versión %s") % \
            rng.choice(part(split, STYLE[s])), [step("edit_layout_page", layout=title, style=s)], title
    if r < 0.45:
        s = rng.choice([x for x in SCREEN if x != args.get("size")])
        return history, words("ahora hazlo %s", "también lo necesito %s", "el mismo %s", "y otro %s", "ajústalo %s", "ese mismo pero %s") % \
            rng.choice(part(split, SCREEN[s])), [step("edit_layout_page", layout=title, size=s)], title
    if r < 0.6:
        p = rng.choice(part(split, STATES))
        return history, words("ahora resalta %s", "y que destaque %s", "ilumina %s ahí", "pon la atención en %s", "enfócalo en %s", "apaga todo menos %s") % p, \
            [step("edit_layout_page", layout=title, focus=p)], title
    if r < 0.7:
        spec, said = wada_spec(split, rng)
        return history, words("ahora con %s", "prueba con %s", "cámbiale los colores a %s", "¿cómo se ve con %s?", "ponle %s", "mejor con %s") % said, \
            [step("edit_layout_page", layout=title, palette=spec)], title
    change, s = item_change(split, rng, ("font", "size", "smaller", "color", "move", "remove", "columns", "units"))
    s["args"]["layout"] = title
    return history, rng.choice(("", "ahora ", "ya casi, ", "bien, pero ", "y ")) + change, [s], title


ASK = (     # falta un dato que sólo la persona sabe
    (("cambia el título del layout", "corrige el título del layout", "el título del layout está mal, cámbialo", "ponle otro título al layout",
      "quiero cambiarle el título al layout", "modifica el título del layout"), "¿Qué título le pongo?"),
    (("pon mi logo en el layout", "agrega el logo de la empresa al layout", "falta el logotipo en el layout", "mete nuestro logo al layout", "el layout debe llevar logo",
      "incluye mi logo en la lámina"), "¿Dónde está la imagen del logo? Pásame la ruta del archivo."),
    (("resalta un estado en el layout", "quiero destacar un municipio en el layout", "ilumina una zona del layout", "que un estado sobresalga en el layout",
      "enfoca un lugar en el layout", "haz que destaque uno de los estados en el layout"), "¿Qué lugar quieres que resalte?"),
    (("cambia el color del título del layout", "el título del layout en otro color", "no me gusta el color del título del layout", "píntame el título del layout",
      "ponle color al título del layout", "quiero otro color en el título del layout"), "¿De qué color lo pongo?"),
    (("agrega una nota al layout", "falta un texto en el layout", "pon un comentario en el layout", "quiero escribir algo en el layout", "mete una nota en la lámina",
      "añade un letrero al layout"), "¿Qué debe decir la nota y dónde la pongo?"),
    (("cambia la letra del layout", "otra tipografía para el layout", "no me gusta la fuente de letra del layout", "usa otra letra en el layout",
      "quiero cambiar la tipografía del layout", "el layout con otro tipo de letra"), "¿Qué tipo de letra prefieres? Por ejemplo Georgia, Arial o Montserrat."),
)


def neighbours(split, rng, w):
    """Peticiones parecidas que llevan OTRA herramienta: así no todo lo que dice «mapa» acaba en design_map."""
    def words(*options):
        return rng.choice(part(split, options))
    m = w.main
    r = rng.randrange(4)
    if r == 0:
        args = {"layer": m["id"]}
        text = words("haz un mapa con norma cartográfica de %s", "quiero la lámina normada tipo INEGI de %s", "mapa con cuadrícula UTM y norma de %s", "arma el layout con norma de %s",
                     "un mapa estilo INEGI de %s", "necesito %s en una plantilla con norma cartográfica") % m["name"]
        if rng.random() < 0.5:
            args["scale"] = rng.choice((20000, 50000, 100000))
            text += " a 1:%d" % args["scale"]
        return text, [step("create_normed_layout", **args)], "Armo el mapa con norma cartográfica."
    name = w.layouts[0]
    if r == 1:
        f, dpi = rng.choice(("pdf", "png", "jpg", "svg")), rng.choice((None, 150, 200, 300, 600))
        return words("exporta el layout %s en %s", "guarda el layout %s como %s", "sácame el layout %s en %s", "necesito el layout %s en archivo %s", "imprime el layout %s a %s",
                     "pásame el layout %s a %s") % (name, f) + (" a %d dpi" % dpi if dpi else ""), [step("export_layout", layout=name, format=f, dpi=dpi)], "Exporto el layout."
    if r == 2:
        polys = [l for l in w.layers if l["geom"] == "MultiPolygon" and len(l["nums"]) > 1]
        if polys:
            p = polys[0]
            a, b = rng.sample(p["nums"], 2)
            return words("cruza %s y %s de %s en un mapa bivariado pastel", "mapa bivariado de %s contra %s en %s, en pastel", "quiero ver %s junto con %s en %s, bivariado y suave",
                         "bivariado pastel con %s y %s de %s", "relaciona %s y %s de %s con un bivariado en pastel", "%s y %s de %s en un solo mapa bivariado pastel") % (a, b, p["name"]), \
                [step("bivariate_map", layer=p["id"], field1=a, field2=b, palette="pastel")], "Hago el mapa bivariado en pastel."
    return words("rediseña el layout %s", "el layout %s está muy feo, arréglale el diseño", "embellece el layout %s", "dale una manita de gato al layout %s",
                 "mejora cómo se ve el layout %s", "hazme una versión más bonita del layout %s") % name, [step("design_map", layout=name)], \
        "Hago una versión con diseño y dejo la tuya como está."


def examples(split, i, rng):
    say = lambda lang="es": rng.choice(REPLY[lang])
    for _ in range(2):
        w = World(split, i, rng, layouts=rng.choice((0, 0, 1)))
        text, args = new_map(split, rng, w)
        yield Case("nuevo", w.context, text, say(), [step("design_map", **args)])
    w = World(split, i, rng)
    lang = rng.choice(("en", "pt", "fr"))
    text, args = foreign_map(split, rng, w, lang)
    yield Case("nuevo", w.context, text, say(lang), [step("design_map", **args)], lang)
    # el uso o el aspecto dicen el formato y el estilo
    w = World(split, i, rng)
    text, args = new_map(split, rng, w, style=rng.choice(list(STYLE)), screen=rng.choice(list(SCREEN)))
    yield Case("uso", w.context, text, say(), [step("design_map", **args)])
    w = World(split, i, rng, polygon=True)
    text, args = new_map(split, rng, w)
    args["focus"] = rng.choice(part(split, STATES))
    yield Case("resaltar", w.context, text.rstrip(".") + ", " + rng.choice(part(split, FOCUS)) % args["focus"], say(), [step("design_map", **args)])
    done = "Hago el cambio en el layout."
    for _ in range(3):
        w = World(split, i, rng, layouts=1)
        text, s = item_change(split, rng)
        yield Case("elemento", w.context, text + (" en el layout" if "layout" not in text and rng.random() < 0.6 else ""), done, [s])
    for _ in range(2):
        w = World(split, i, rng, layouts=1)
        picks, seen = [], set()
        while len(picks) < rng.choice((2, 2, 3)):
            maker = rng.choice((item_change, item_change, text_change, legend_change, page_change))
            text, s = maker(split, rng, w) if maker in (text_change, legend_change) else maker(split, rng)
            mark = (s["tool"], s["args"].get("item"), s["args"].get("role"))
            if mark in seen:
                continue
            seen.add(mark)
            picks.append((text, s))
        glue = rng.choice((" y ", ", ", ", luego ", " y también "))
        text = glue.join(t for t, _s in picks) if len(picks) == 2 else ", ".join(t for t, _s in picks[:-1]) + " y " + picks[-1][0]
        yield Case("varios", w.context, rng.choice(("", "", "en el layout: ")) + text, "Hago los cambios en ese orden.", [s for _t, s in picks])
    w = World(split, i, rng, layouts=1)
    text, s = text_change(split, rng, w)
    yield Case("textos", w.context, text, "Pongo el texto en el layout.", [s])
    w = World(split, i, rng, layouts=1)
    text, s = legend_change(split, rng, w)
    yield Case("leyenda", w.context, text, "Cambio la leyenda del layout.", [s])
    for _ in range(2):
        w = World(split, i, rng, layouts=1)
        text, s = page_change(split, rng)
        yield Case("hoja", w.context, text, "Hago el cambio en la hoja.", [s])
    w = World(split, i, rng, polygon=rng.random() < 0.7)
    text, steps = pastel_case(split, rng, w)
    yield Case("pastel", w.context, text, "Pongo los colores pastel.", steps)
    for _ in range(2):
        w = World(split, i, rng, layouts=rng.choice((0, 1)))
        text, steps = wada_case(split, rng, w)
        yield Case("wada", w.context, text, "Uso colores de Sanzo Wada.", steps)
    w = World(split, i, rng)
    text, steps = population_case(split, rng)
    yield Case("poblacion", w.context, text, "Hago el mapa con los datos del Censo de INEGI.", steps)
    for _ in range(2):
        w = World(split, i, rng)
        history, text, steps, title = follow_up(split, rng, w)
        ctx = w.context.replace("Layouts: ninguno", "Layouts:\n- layout '%s': 1 página(s), 279.4 x 215.9 mm, 0 guías" % title)
        yield Case("corrige", ctx, text, "Lo ajusto en ese mismo mapa.", steps, "es", (w.context,) + history)
    if i < 2 or rng.random() < 0.6:
        w = World(split, i, rng, layouts=1)
        options, question = rng.choice(ASK)
        yield Case("pregunta", w.context, rng.choice(part(split, options)), question, [])
    # varios layouts: con nombre se usa ése; sin nombre se pregunta
    w = World(split, i, rng, layouts=2)
    text, s = item_change(split, rng, ("font", "size", "color", "move", "remove"))
    if rng.random() < 0.65:
        name = rng.choice(w.layouts)
        s["args"]["layout"] = name
        yield Case("cual", w.context, rng.choice(("en el layout %s, %s" % (name, text), "%s del layout «%s»" % (text, name), "%s (layout %s)" % (text, name))), done, [s])
    else:
        yield Case("cual", w.context, text + " en el layout", "¿En cuál layout: «%s» o «%s»?" % tuple(w.layouts), [])
    w = World(split, i, rng, layouts=1, polygon=rng.random() < 0.5)
    text, steps, reply = neighbours(split, rng, w)
    yield Case("otra", w.context, text, reply, steps)


def reserved():
    """Examen escrito a mano, con temas, palabras y datos que no salen en ninguna lista de arriba."""
    ctx = ("SRC del mapa: EPSG:2202\nCapa activa: faros [id=faros_77]\nCapas:\n"
           "- faros [id=faros_77] vector/Point, SRC EPSG:2202, visible, 41 entidades, campos: apodo:String, alcance_mn:Real\n"
           "- Provincias [id=prov_12] vector/MultiPolygon, SRC EPSG:4326, visible, 24 entidades, campos: provincia:String, turistas:Real, hoteles:Real\n"
           "- cables submarinos [id=cab_5] vector/MultiLineString, SRC EPSG:4326, visible, 18 entidades, campos: operador:String\nLayouts:")
    none, one = ctx + " ninguno", ctx + "\n- layout 'Litoral': 1 página(s), 279.4 x 215.9 mm, 0 guías"
    two = one + "\n- layout 'Puertos': 1 página(s), 420.0 x 297.0 mm, 0 guías"
    yield Case("nuevo", none, "Oye, mañana le entrego al director un plano de los faros, que se vea elegante y con aspecto de carta náutica vieja. Encabezado: «Faros del litoral»",
               "Armo el mapa con diseño.", [step("design_map", layer="faros_77", style="atlas", title="Faros del litoral")])
    yield Case("uso", none, "ocupo los cables submarinos como hilos de luz para la diapositiva de apertura", "Armo el mapa con diseño.",
               [step("design_map", layer="cab_5", style="brillo", size="presentacion")])
    yield Case("resaltar", none, "de Provincias arma algo limpio donde se note Entre Ríos y el resto quede tenue", "Armo el mapa con diseño.",
               [step("design_map", layer="prov_12", style="claro", focus="Entre Ríos")])
    yield Case("elemento", one, "la rosa de los vientos estorba allá arriba, bájala a la esquina inferior izquierda", "Hago el cambio en el layout.",
               [step("edit_layout_item", item="norte", position="abajo-izquierda")])
    yield Case("varios", one, "necesito tres arreglos: encabezado en Garamond, simbología a dos columnas y fuera la barra de escala", "Hago los cambios en ese orden.",
               [step("edit_layout_item", item="titulo", font="Garamond"), step("edit_layout_item", item="leyenda", columns=2), step("remove_layout_item", item="escala")])
    yield Case("textos", one, "el pie tiene que reconocer a Prefectura Naval como origen de los datos", "Pongo el texto en el layout.",
               [step("set_layout_text", role="fuente", text="Prefectura Naval")])
    yield Case("leyenda", one, "donde la leyenda pone cab_5... digo, cables submarinos, que se lea «Fibra óptica»", "Cambio la leyenda del layout.",
               [step("edit_layout_legend", rename={"cables submarinos": "Fibra óptica"})])
    yield Case("hoja", one, "se va a imprimir en pliego A3 acostado, acomódalo", "Hago el cambio en la hoja.",
               [step("edit_layout_page", size="a3", orientation="horizontal")])
    yield Case("pastel", none, "Provincias por turistas, seis intervalos, tonos pastel, y de una vez la lámina", "Pongo los colores pastel.",
               [step("apply_pastel_colors", layers=["prov_12"], field="turistas", classes=6), step("design_map", layer="prov_12", style="pastel")])
    yield Case("wada", none, "me late el libro japonés de Wada: la 211 para un mapa de Provincias sobre fondo negro", "Uso colores de Sanzo Wada.",
               [step("design_map", layer="prov_12", palette="211", style="oscuro")])
    yield Case("poblacion", none, "¿dónde hay más hablantes de lengua indígena en México? por municipio y con la combinación 33 de Wada", "Hago el mapa con los datos del Censo de INEGI.",
               [step("make_population_map", topic="indigena", level="municipios", colors="wada 33")])
    yield Case("corrige", one, "está padre, nomás que lo voy a subir a mis historias", "Lo ajusto en ese mismo mapa.",
               [step("edit_layout_page", layout="Litoral", size="historia")], "es",
               (none, "un mapa sobrio del litoral", [step("design_map", title="Litoral", style="claro")], {"message": "Hice el mapa 'Litoral' con estilo claro.", "layout": "Litoral"}))
    yield Case("pregunta", one, "el encabezado del layout no me convence, cámbialo", "¿Qué título le pongo?", [])
    yield Case("cual", two, "en Puertos quita los créditos", "Hago el cambio en el layout.", [step("remove_layout_item", item="creditos", layout="Puertos")])
    yield Case("otra", one, "saca Litoral en svg", "Exporto el layout.", [step("export_layout", layout="Litoral", format="svg")])
