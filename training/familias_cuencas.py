"""Ejemplos de la geomorfología de cuencas en Excel (2.75.0): basin_geomorphology.

La idea que debe aprender: «parámetros geomorfológicos», «morfometría» o «qué forma tiene mi cuenca» con un MDE es una sola herramienta que lo
entrega todo; las corrientes sólo se mandan si hay una capa de ríos; varias cuencas van juntas en `basins`; sin capas y con «plantilla» es template=true.
"""
from ejemplos import cap, case, project, step

PREFIX = "cuencas_"
TOPICS = ("una", "sin_rios", "varias", "franjas", "campo", "plantilla", "cambio", "idioma")
T = "basin_geomorphology"
OK = ("Mido la cuenca y te entrego el Excel con sus gráficas.", "Calculo los parámetros y los dejo en un libro de Excel.", "Preparo el Excel con el proceso completo.")

WORDS = (
    dict(one=("mide la forma de {b} y dámela en Excel con sus gráficas", "saca los parámetros geomorfológicos de {b}", "¿qué tan alargada es {b}? quiero ver las gráficas",
              "quiero el estudio de geomorfología fluvial de {b}", "hazme el libro de Excel con la curva hipsométrica y los índices de {b}"),
         basins=("Cuenca Río Verde", "Subcuenca El Salto", "Cuenca alta", "Microcuenca Los Pinos"), rivers=("Corrientes", "Red de drenaje", "Ríos"),
         dem=("MDE 15 m", "CEM recortado", "Copernicus DEM"), many=("compara la forma de {a} y {b} en Excel", "geomorfología de {a} y {b} en un solo libro"),
         step=("con franjas de {m} m", "usando un intervalo altimétrico de {m} metros"), field=("los nombres están en {f}", "usa {f} como nombre de cada cuenca"),
         blank=("dame la hoja de geomorfología vacía para llenarla yo", "quiero el machote de Excel de los parámetros de cuencas"),
         again=("repítelo cada {m} m", "mejor con franjas de {m} metros")),
    dict(one=("necesito los índices de forma de {b} con su tabla y gráficas",), basins=("Cuenca del Pilón", "Subcuenca Norte"), rivers=("Arroyos",), dem=("Elevación",),
         many=("pon en el mismo Excel la geomorfología de {a} y de {b}",), step=("en rangos de {m} m",), field=("cada cuenca se llama como dice {f}",),
         blank=("pásame el formato en blanco para calcular la geomorfología de una cuenca",), again=("ahora en rangos de {m} m",)),
    dict(one=("prepárame en Excel cómo es {b}: compacidad, elongación, altitudes",), basins=("Cuenca Purificación", "Cuenca Tamesí"), rivers=("Hidrografía",), dem=("Relieve",),
         many=("¿cuál es más compacta, {a} o {b}? dámelo en Excel",), step=("dividida cada {m} m",), field=("identifícalas con {f}",),
         blank=("¿tienes un formato vacío de Excel para la geomorfología de cuencas?",), again=("hazlo otra vez, cada {m} m",)),
)
FOREIGN = (("en", "work out the shape indices of {b} and give me the Excel with charts", "I'll measure the basin and give you the workbook."),
           ("pt", "calcule os índices de forma de {b} e me dê o Excel com gráficos", "Meço a bacia e entrego a planilha."),
           ("fr", "calcule les indices de forme de {b} et donne-moi l'Excel avec les graphiques", "Je mesure le bassin et je te donne le classeur."))


def _past(ctx, name, args):
    return (ctx, "saca los parámetros geomorfológicos de %s" % name, [step(T, **args)],
            {"message": "Hice el Excel con los parámetros geomorfológicos de 1 cuenca(s), en franjas de 100 m:\n- %s: 41.20 km², Kc 1.310, elongación 0.640." % name, "reply": OK[0]})


def reserved():
    import random
    rng = random.Random(23)
    ctx = project(rng, [("Cuenca Guayalejo", "gua", "Polygon", ""), ("Cuenca Corona", "cor", "Polygon", ""), ("Escurrimientos", "esc", "LineString", ""), ("Modelo de elevación", "mod", "raster", "")])
    dry = project(rng, [("Cuenca Guayalejo", "gua", "Polygon", ""), ("Modelo de elevación", "mod", "raster", "")])
    full = dict(basins=["gua"], dem="mod", streams="esc")
    return [
        case("una", ctx, "De la Cuenca Guayalejo quiero todos los índices morfológicos, en Excel y con gráficas.", OK[0], step(T, **full)),
        case("sin_rios", dry, "Analiza la forma de la Cuenca Guayalejo y ponlo en Excel.", OK[1], step(T, basins=["gua"], dem="mod")),
        case("varias", ctx, "Un Excel que compare la geomorfología de Cuenca Guayalejo y Cuenca Corona.", OK[2], step(T, basins=["gua", "cor"], dem="mod", streams="esc")),
        case("plantilla", ctx, "Solo quiero el Excel vacío de geomorfología, yo pongo los datos.", "Te hago la plantilla en blanco.", step(T, template=True)),
        case("franjas", ctx, "Geomorfología de la Cuenca Corona en Excel, separando el relieve por rangos de 75 m.", OK[1],
             step(T, basins=["cor"], dem="mod", streams="esc", interval=75)),
        case("campo", dry.replace("campos: id:Integer64, nombre:String", "campos: id:Integer64, rotulo:String"),
             "Parámetros de forma de Cuenca Guayalejo en Excel, con los nombres de la columna rotulo.", OK[0], step(T, basins=["gua"], dem="mod", name_field="rotulo")),
        case("idioma", ctx, "I need the shape parameters of Cuenca Guayalejo in a workbook with charts.", "I'll measure the basin and give you the workbook.",
             step(T, **full), lang="en"),
        case("cambio", ctx, "Otra vez, pero en franjas de 40 m.", "Lo repito con franjas de 40 m.", step(T, interval=40, **full), history=_past(ctx, "Cuenca Guayalejo", full))]


def examples(split, i, rng):
    w = WORDS[split]
    a, b = ("%s %d" % (rng.choice(w["basins"]), i + k) for k in (0, 40))
    ia, ib, r, d = "ca%d" % i, "cb%d" % i, "ri%d" % i, "de%d" % i
    field = rng.choice(("NOMBRE", "nom_cuenca", "CVE_SUBC", "clave"))
    river = (rng.choice(w["rivers"]), r, "LineString", "")
    dem = (rng.choice(w["dem"]), d, "raster", "")
    one, two = (a, ia, "Polygon", ""), (b, ib, "Polygon", "")
    ctx, dry = project(rng, [one, river, dem]), project(rng, [one, dem])
    both = project(rng, [one, two, river, dem])
    group = project(rng, [("Subcuencas %d" % i, ia, "Polygon", "%s:String, area:Real" % field), river, dem])
    metres = rng.choice((10, 20, 25, 50, 100, 200))
    ask = lambda n: cap(rng, rng.choice(w["one"]).format(b=n))  # noqa: E731
    full = dict(basins=[ia], dem=d, streams=r)
    lang, foreign, reply = FOREIGN[(i + split) % 3]
    return [
        case("una", ctx, ask(a), rng.choice(OK), step(T, **full)),
        case("sin_rios", dry, ask(a), rng.choice(OK), step(T, basins=[ia], dem=d)),
        case("varias", both, cap(rng, rng.choice(w["many"]).format(a=a, b=b)), rng.choice(OK), step(T, basins=[ia, ib], dem=d, streams=r)),
        case("franjas", ctx, "%s, %s" % (ask(a), rng.choice(w["step"]).format(m=metres)), rng.choice(OK), step(T, interval=metres, **full)),
        case("campo", group, "%s; %s" % (ask("Subcuencas %d" % i), rng.choice(w["field"]).format(f=field)), rng.choice(OK), step(T, name_field=field, **full)),
        case("plantilla", ctx, cap(rng, rng.choice(w["blank"])), "Te hago la plantilla de Excel en blanco.", step(T, template=True)),
        case("cambio", ctx, cap(rng, rng.choice(w["again"]).format(m=metres)), "Lo repito con franjas de %d m." % metres, step(T, interval=metres, **full), history=_past(ctx, a, full)),
        case("idioma", ctx, foreign.format(b=a), reply, step(T, **full), lang=lang)]
