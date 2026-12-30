"""Ejemplos de GIF y video en el tiempo (2.55.0), para sumarlos a cualquier preparación con la forma de `preparar_v11`.

`examples(split, i, rng)` da (contexto, casos) y `reserved()` el examen, escrito a mano con otros datos y otras frases. Cada
caso es (tema, petición, respuesta, pasos). Las palabras se reparten por split: lo que se examina no se vio al entrenar.
La idea que debe aprender: mirar en el contexto QUÉ guarda el tiempo (un campo con fecha, una columna por año o una capa por
fecha) y pasar sólo lo que la persona pidió; lo demás lo averigua la herramienta.
"""
from ejemplos import layer_id

PREFIX = "animacion_"
TOPICS = ("eventos", "columnas", "capas", "tabla", "video", "opciones", "periodo", "zona", "consulta", "sin_fechas")
TOOL = "make_time_animation"
OK = ("Hago la animación con sus fechas.", "Preparo un cuadro por cada fecha.", "Armo la animación en el tiempo.")

# split → lo que se dice, lo que se mapea y los nombres. Nada se repite entre train, val y test.
WORDS = (
    dict(gif=("haz un GIF de {c}", "hazme un gif animado con {c}", "quiero ver cómo cambia {c} con los años",
              "anima {c}", "muéstrame la evolución de {c} en el tiempo", "crea un mapa animado de {c}",
              "¿cómo ha cambiado {c} a lo largo del tiempo? hazme un mapa que se mueva",
              "quiero un mapa animado con {c}", "ponme {c} en una animación", "arma la animación de {c}", "un gif de {c}, por favor",
              "enséñame cómo avanza {c} con el tiempo", "anímame {c} según su fecha", "saca un gif con el avance de {c}"),
         video=("haz un video de {c}", "quiero un video de {c} para WhatsApp", "saca un mp4 de {c}",
                "hazme un timelapse de {c}", "necesito {c} en video", "pásame {c} a video mp4", "un clip en mp4 de {c}"),
         ask=("¿qué capas puedo animar?", "¿cuáles capas tienen fechas para un GIF?", "¿de qué capas puedes hacer una animación?", "revisa cuáles capas se pueden animar",
              "¿hay algo en el proyecto que cambie con el tiempo para hacer un gif?", "dime qué se puede animar aquí"),
         events=(("Incendios", "fecha", "Point"), ("Accidentes", "fecha_hora", "Point"), ("Denuncias", "FECHA_REG", "Point"),
                 ("Permisos de obra", "fecha_inicio", "Polygon"), ("Pozos perforados", "anio", "Point"),
                 ("Fugas de agua", "reportada", "Point"), ("Talas", "fecha_det", "Polygon"), ("Quemas", "FECHA", "Point"), ("Visitas de campo", "dia_visita", "Point"),
                 ("Licencias", "expedida", "Polygon"), ("Árboles plantados", "plantado_en", "Point"), ("Derrumbes", "fecha_evento", "Point")),
         stems=(("POB", "la población"), ("VIV", "las viviendas"), ("PROD", "la producción"), ("HAB", "los habitantes"), ("TON", "las toneladas"), ("SUP", "la superficie"),
                ("MATR", "la matrícula"), ("CONS", "el consumo"), ("VENTAS", "las ventas"), ("NAC", "los nacimientos"), ("DEF", "las defunciones"), ("AUTOS", "los autos"),
                ("GANADO", "el ganado"), ("DENS", "la densidad"), ("GASTO", "el gasto"), ("POZOS", "los pozos"), ("DELITOS", "los delitos"), ("TASA", "la tasa")),
         zones=("Municipios", "Localidades", "Distritos", "Ejidos", "Sectores", "Provincias", "Cuencas", "Zonas escolares"),
         rasters=("NDVI", "Lluvia", "Temperatura", "Bosque", "Mancha urbana", "Nivel del lago", "Humo", "Salinidad", "Costa", "Hielo", "Sequía", "Turbidez"),
         tables=(("Casos por municipio", "casos"), ("Cosecha por ejido", "toneladas"), ("Ventas por sector", "monto"), ("Ocupación por hotel", "cuartos"),
                 ("Lecturas por cuenca", "gasto_m3"), ("Afiliados por clínica", "afiliados")),
         plain=("Ríos", "Caminos", "Curvas de nivel", "Límites", "Bardas", "Líneas de alta tensión", "Muelles"),
         places=("Sierra", "Bosque", "Valle", "Costa", "Cuenca", "Llano", "Isla", "Ciudad"),
         series=("{r} {p} con las {n} fechas", "{r} {p}", "las {n} capas de {r} {p}", "{r} {p} usando sus {n} fechas", "lo de {r} {p}, son {n} capas"),
         columns=("{q} de {z}", "{q} en {z}", "{q} por año en {z}", "{z} según {q} de cada año", "{q}, con las columnas de {z}")),
    dict(gif=("arma un gif con {c}", "enséñame cómo fue creciendo {c} año con año", "pon en movimiento {c} por fecha con un gif"),
         video=("grábame un video corto de {c}", "exporta a video mp4 {c}"),
         ask=("¿con qué capas se puede hacer un video en el tiempo?",),
         events=(("Encharcamientos", "dia", "Point"), ("Robos", "FECHA", "Point")),
         stems=(("EMP", "el empleo"), ("ESC", "las escuelas")), zones=("Colonias", "Regiones"),
         rasters=("Humedad", "NDWI"), tables=(("Consumo de agua por colonia", "m3"),),
         plain=("Manzanas", "Presas"), places=("Laguna", "Meseta"),
         series=("{r} {p} con esas {n} capas",), columns=("{q} de los polígonos de {z}",)),
    dict(gif=("necesito un gif donde se vea {c}", "que se vea cómo avanzó {c} con el paso de los años",
              "un mapa temporal de {c}, por favor"),
         video=("me sirve un clip mp4 con {c}", "prepara un video animado de {c}"),
         ask=("¿qué puedo animar de este proyecto?",),
         events=(("Deslaves", "ocurrio", "Point"), ("Brotes", "fec_sintomas", "Point"), ("Concesiones", "otorgada", "Polygon")),
         stems=(("ING", "el ingreso"), ("TUR", "los turistas")), zones=("AGEB", "Comarcas"),
         rasters=("Clorofila", "Nieve"), tables=(("Matrícula por zona", "alumnos"),),
         plain=("Parcelas", "Vías férreas"), places=("Delta", "Altiplano"),
         series=("{r} {p} en sus {n} fechas",), columns=("{q} que hay en {z}",)),
)


def step(tool, **args):
    return {"tool": tool, "args": args}


def _line(name, lid, geom, fields):
    """Como la escribe el complemento en su contexto."""
    return "- %s [id=%s] vector/%s, visible, campos: %s" % (name, lid, geom, ", ".join(fields))


def reserved():
    context = "\n".join((
        "SRC del mapa: EPSG:6372", "Capas:",
        _line("Avistamientos de ballena", "bal", "Point", ("especie:String", "visto_el:DateTime", "crias:Integer")),
        _line("Cabeceras del altiplano", "cab", "Polygon", ("NOM:String", "HAB_1990:Integer", "HAB_2005:Integer",
                                                             "HAB_2020:Integer")),
        _line("Dengue semanal", "den", "Polygon", ("cve:String", "semana:DateTime", "positivos:Integer")),
        "- Glaciar 1985 [id=g85] raster, visible, 1 banda", "- Glaciar 2003 [id=g03] raster, visible, 1 banda",
        "- Glaciar 2024 [id=g24] raster, visible, 1 banda", _line("Puentes", "pue", "Point", ("nombre:String", "largo:Real"))))
    return context, [
        ("eventos", "Con los avistamientos de ballena hazme un gif, un cuadro por mes.", OK[0],
         [step(TOOL, layer="bal", step="mes")]),
        ("columnas", "¿Me enseñas cómo fueron creciendo los habitantes de las cabeceras entre 1990 y 2020?", OK[1],
         [step(TOOL, layer="cab", value="HAB")]),
        ("capas", "El glaciar se ha ido achicando: ponlo en una animación con las tres fechas que tengo.", OK[2],
         [step(TOOL, layers=["g85", "g03", "g24"])]),
        ("tabla", "Anima los positivos de dengue semana a semana.", OK[0],
         [step(TOOL, layer="den", value="positivos", step="semana")]),
        ("video", "De las ballenas prefiero un mp4 en vertical, para historias.", OK[1],
         [step(TOOL, layer="bal", format="mp4", size="historia")]),
        ("opciones", "Gif de los habitantes de las cabeceras, fondo oscuro, que dure 15 segundos y se titule Se vacía el campo.",
         OK[2], [step(TOOL, layer="cab", value="HAB", style="oscuro", seconds=15, title="Se vacía el campo")]),
        ("periodo", "Sólo los avistamientos de 2018 a 2021, sin que se acumulen, en gif.", OK[0],
         [step(TOOL, layer="bal", start="2018", end="2021", mode="periodo")]),
        ("zona", "Haz la animación del dengue (positivos) nada más de lo que estoy viendo en pantalla.", OK[1],
         [step(TOOL, layer="den", value="positivos", extent="vista")]),
        ("consulta", "¿Alguna de mis capas sirve para un video en el tiempo?", "Reviso qué capas tienen fechas.",
         [step("list_time_layers")]),
        ("sin_fechas", "Hazme un gif de cómo han cambiado los puentes.",
         "La capa Puentes sólo tiene nombre y largo: no dice de cuándo es cada uno. ¿Tienes un campo o una capa con el año?", [])]


def examples(split, i, rng):
    w = WORDS[split]
    place = "%s %d" % (rng.choice(w["places"]), i)
    ev, date, geom = rng.choice(w["events"])
    stem, what = rng.choice(w["stems"])
    zone, ras, plain = rng.choice(w["zones"]), rng.choice(w["rasters"]), rng.choice(w["plain"])
    table, col = rng.choice(w["tables"])
    y0 = rng.randint(1980, 2005)
    gap = rng.choice((1, 5, 10))
    years = [y0 + gap * k for k in range(rng.randint(3, 5))]
    shots = sorted(rng.sample(range(2008, 2026), rng.randint(2, 5)))
    column = rng.choice(("%s_%d", "%s_%d", "%s%d", "%s %d"))
    shown = rng.choice((stem, stem, stem.lower(), stem.capitalize()))
    named = rng.choice(("{r} {p} {y}", "{r} {y} {p}", "{y} {r} {p}"))
    names = {k: "%s %s" % (v, place) for k, v in dict(e=ev, z=zone, t=table, p=plain).items()}
    e, z, t, p = (layer_id(rng, names[k]) for k in "eztp")
    rasters = [named.format(r=ras, p=place, y=y) for y in shots]
    ids = [layer_id(rng, n) for n in rasters]
    lines = [_line(names["e"], e, geom, ("id:Integer", "%s:%s" % (date, "Integer" if date == "anio" else "DateTime"), "tipo:String")),
             _line(names["z"], z, "Polygon", ["NOMBRE:String"] + [(column + ":Integer") % (shown, y) for y in years]),
             _line(names["t"], t, "Polygon", ("clave:String", "anio:Integer", "%s:Real" % col)),
             _line(names["p"], p, "LineString", ("id:Integer", "nombre:String"))]
    lines += ["- %s [id=%s] raster, visible, 1 banda" % (n, k) for n, k in zip(rasters, ids)]
    rng.shuffle(lines)
    context = "SRC del mapa: EPSG:%d\nCapas:\n%s" % (rng.choice((32613, 32614, 6372, 4326)), "\n".join(lines))

    def say(kind, c, extra=""):
        s = rng.choice(w[kind]).format(c=c) + extra
        return s[0].upper() + s[1:] if rng.random() < 0.5 else s

    first, last = rng.randint(2006, 2012), rng.randint(2014, 2022)
    every, word = rng.choice((("mes", ", mes por mes"), ("ano", ", un cuadro por año"), ("5 años", ", cada 5 años")))
    if date == "anio" and every == "mes":
        every, word = "ano", ", un cuadro por año"
    size, sized = rng.choice((("cuadrado", " en cuadrado"), ("historia", " en vertical"), ("presentacion", " en 16:9")))
    style, styled = rng.choice((("oscuro", "fondo oscuro"), ("pastel", "colores pastel"), ("atlas", "estilo atlas"),
                                ("brillo", "estilo brillo")))
    secs = rng.choice((6, 8, 10, 12, 20, 30))
    title = "%s de %s" % (rng.choice(("Historia", "Cambios", "Memoria")), place)
    # Alternar series de columnas y capas con fecha para que el estilo no determine el origen de los datos.
    by_field = split == 0 and i % 2 == 1
    target = "%s de %s" % (what, names["z"]) if by_field else names["e"]
    source = dict(layer=z, value=shown) if by_field else dict(layer=e)
    return context, [
        ("eventos", say("gif", names["e"], word), rng.choice(OK), [step(TOOL, layer=e, step=every)]),
        ("columnas", say("gif", rng.choice(w["columns"]).format(q=what, z=names["z"])), rng.choice(OK), [step(TOOL, layer=z, value=shown)]),
        ("capas", say("gif", rng.choice(w["series"]).format(r=ras, p=place, n=("dos", "tres", "cuatro", "cinco")[len(ids) - 2])), rng.choice(OK), [step(TOOL, layers=ids)]),
        ("tabla", say("gif", "%s de %s" % (col, names["t"])), rng.choice(OK), [step(TOOL, layer=t, value=col)]),
        ("video", say("video", names["e"], sized), rng.choice(OK), [step(TOOL, layer=e, format="mp4", size=size)]),
        ("opciones", say("gif", target, ', %s, de %d segundos y con el título "%s"' % (styled, secs, title)), rng.choice(OK),
         [step(TOOL, **source, style=style, seconds=secs, title=title)]),
        ("periodo", say("gif", names["e"], " de %d a %d, sin acumular" % (first, last)), rng.choice(OK),
         [step(TOOL, layer=e, start=str(first), end=str(last), mode="periodo")]),
        ("zona", say("video", target, ", sólo de la vista actual"), rng.choice(OK),
         [step(TOOL, **source, format="mp4", extent="vista")]),
        ("consulta", rng.choice(w["ask"]), "Reviso qué capas tienen fechas.", [step("list_time_layers")]),
        ("sin_fechas", say("gif", names["p"]), "%s no tiene fechas ni años en sus campos. ¿Hay otro campo o capa que diga "
         "de cuándo es cada elemento?" % names["p"], [])]
