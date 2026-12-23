"""Ejemplos de trazar carreteras y vías férreas (2.71.0): design_route y route_standards.

La idea que debe aprender: con el tipo de obra y los dos extremos basta (la herramienta consigue el terreno y calcula todo); sólo se agregan la
velocidad, el tipo, la pendiente, los puntos intermedios o la capa que se evita si la persona los dice; si faltan los extremos, se pregunta; una
línea o unos puntos ya dibujados van en `line`; «¿qué pide la norma…?» no traza nada.
"""
from ejemplos import cap, case, project, step

PREFIX = "trazos_"
TOPICS = ("carretera", "ferrocarril", "opciones", "por_donde", "evitar", "linea_propia", "mde_propio", "norma", "sin_lugar", "cambio", "idioma")
D, N = "design_route", "route_standards"
OK = ("Busco la mejor ruta en el terreno y la reviso contra las normas.", "Trazo el eje, la rasante y las obras, y reviso todo con la norma.",
      "Preparo el anteproyecto con sus curvas, pendientes y volúmenes.")
ASK = "¿De dónde a dónde va el trazo? También puedo seguir una línea que hayas dibujado: dime el nombre de su capa."
SHOW = "Te muestro los valores y de qué documento sale cada uno."

WORDS = (
    dict(road=("traza una carretera de {a} a {b}", "diseña una carretera entre {a} y {b}", "¿por dónde pasaría una carretera de {a} a {b}?",
               "propón un camino nuevo que conecte {a} con {b}", "necesito el trazo de una carretera de {a} a {b}"),
         rail=("traza una vía férrea de {a} a {b}", "diseña un ferrocarril entre {a} y {b}", "haz el trazo de una vía de tren de {a} a {b}",
               "busca la mejor ruta para un tren de {a} a {b}"),
         towns=("Tula, Tamaulipas", "Ocampo, Tamaulipas", "Jaumave, Tamaulipas", "Matehuala, San Luis Potosí", "Tecomán, Colima", "Uruapan, Michoacán",
                "Pinotepa Nacional, Oaxaca", "Santa Rosalía, Baja California Sur"),
         middle=("Miquihuana", "Palmillas", "El Naranjo", "La Huerta"), avoid=("Reserva", "Humedales", "Zona arqueológica"),
         line=("Eje preliminar", "Trazo a mano"), points=("Puntos de paso", "Estaciones propuestas"), dem=("MDE lidar", "Modelo de elevación"),
         norm=("¿qué pide la norma para {k}?", "dime el radio mínimo y la pendiente máxima para {k}", "¿qué valores de proyecto lleva {k}?"),
         none=("quiero trazar una carretera nueva", "ayúdame a trazar una vía de tren", "traza una carretera tipo B"),
         change=("ahora a {v} km/h", "repítelo a {v} km/h", "lo mismo pero a {v} km/h")),
    dict(road=("haz el anteproyecto de una carretera de {a} a {b}",), rail=("propón por dónde llevar el tren de {a} a {b}",),
         towns=("Ébano, San Luis Potosí", "Ciudad Mante, Tamaulipas", "Zacapu, Michoacán"), middle=("Xicoténcatl",), avoid=("Manglar",), line=("Polilínea de campo",),
         points=("Paraderos",), dem=("Terreno del dron",), norm=("¿cuáles son las especificaciones de {k}?",), none=("me encargaron el trazo de un libramiento",),
         change=("prueba con {v} km/h",)),
    dict(road=("hay que comunicar {a} con {b} por carretera: propón la ruta",), rail=("¿qué ruta seguiría un ferrocarril de {a} a {b}?",),
         towns=("Tamuín, San Luis Potosí", "Altamira, Tamaulipas", "Apatzingán, Michoacán"), middle=("González",), avoid=("Ejido en conflicto",), line=("Dibujo del ingeniero",),
         points=("Paradas deseadas",), dem=("Elevaciones finas",), norm=("¿con qué curvas y pendientes se diseña {k}?",), none=("tengo que proyectar un camino, ¿me ayudas?",),
         change=("¿y a {v} km/h cómo queda?",)),
)
KINDS = (("una carretera tipo B", dict(kind="carretera", type="B")), ("una carretera tipo D", dict(kind="carretera", type="D")),
         ("una vía férrea de carga", dict(kind="ferrocarril", type="carga")), ("un tren de pasajeros", dict(kind="ferrocarril", type="pasajeros")))
FOREIGN = (("en", "design a road from {a} to {b}", "I'll look for the best route and check it against the standards."),
           ("pt", "trace uma rodovia de {a} a {b}", "Procuro a melhor rota e a confiro com as normas."),
           ("fr", "trace une route de {a} à {b}", "Je cherche le meilleur tracé et je le vérifie avec les normes."))


def _after(ctx, a, b):
    """El proyecto después de trazar: con las capas que dejó design_route."""
    made = ("- Eje Carretera %s - %s [id=eje] vector/LineStringZ, SRC EPSG:32614, visible, 1 entidades, campos: nombre:String\n"
            "- Cortes y terraplenes [id=cyt] vector/Polygon, SRC EPSG:32614, visible, 40 entidades, campos: tipo:String\n" % (a.split(",")[0], b.split(",")[0]))
    return ctx.replace("Capas:\n", "Capas:\n" + made, 1)


def _past(ctx, a, b, **args):
    """Un trazo recién hecho: lo que se pide después es un cambio a ése."""
    return (ctx, "traza una carretera de %s a %s" % (a, b), [step(D, kind="carretera", start=a, end=b, **args)],
            {"message": "Carretera %s - %s: 41.3 km." % (a.split(",")[0], b.split(",")[0]), "reply": OK[0]})


def reserved():
    import random
    rng = random.Random(9)
    ctx = project(rng, [("Topografía fina", "mde", "raster", "1 banda"), ("Croquis", "cro", "LineString", ""), ("Vedas", "ved", "Polygon", "")], "EPSG:32614")
    a, b = "Cerritos, San Luis Potosí", "Rioverde, San Luis Potosí"
    return [
        case("carretera", ctx, "Entre %s y %s no hay camino directo; ¿me propones uno?" % (a, b), OK[0], step(D, kind="carretera", start=a, end=b)),
        case("ferrocarril", ctx, "La cementera quiere mover su carga en tren de %s a %s. Traza la vía." % (a, b), OK[1],
             step(D, kind="ferrocarril", type="carga", start=a, end=b)),
        case("opciones", ctx, "Autopista de cuatro carriles, a 100, de %s a %s." % (a, b), OK[2], step(D, kind="carretera", type="A4", speed=100, start=a, end=b)),
        case("por_donde", ctx, "Carretera de %s a %s que de paso toque San Ciro de Acosta." % (a, b), OK[1],
             step(D, kind="carretera", start=a, end=b, via=["San Ciro de Acosta"])),
        case("evitar", ctx, "Carretera de %s a %s, y que no se meta en las Vedas." % (a, b), OK[0], step(D, kind="carretera", start=a, end=b, avoid="ved")),
        case("linea_propia", ctx, "El Croquis es por donde quiero la carretera tipo C: ponle curvas y dime si cumple.", OK[1], step(D, kind="carretera", type="C", line="cro")),
        case("mde_propio", ctx, "Vía de tren de %s a %s con mi Topografía fina, que es más detallada." % (a, b), OK[0], step(D, kind="ferrocarril", start=a, end=b, dem="mde")),
        case("norma", ctx, "Antes de trazar nada: ¿qué tan cerrada puede ser una curva en una tipo C a 60?", SHOW, step(N, kind="carretera", type="C", speed=60)),
        case("sin_lugar", ctx, "Me toca proponer un ferrocarril para la materia.", ASK),
        case("cambio", _after(ctx, a, b), "Quedó muy cara; baja la velocidad a 50.", OK[2], step(D, kind="carretera", start=a, end=b, type="C", speed=50),
             history=_past(ctx, a, b, type="C", speed=80)),
        case("idioma", ctx, "I need a freight railway between %s and %s" % (a, b), "I'll design the railway and check it.",
             step(D, kind="ferrocarril", type="carga", start=a, end=b), lang="en")]


def examples(split, i, rng):
    w = WORDS[split]
    a, b = rng.sample(w["towns"], 2)
    avoid, line, points, dem = ("%s %d" % (rng.choice(w[k]), i) for k in ("avoid", "line", "points", "dem"))
    av, li, po, de = "av%d" % i, "li%d" % i, "po%d" % i, "de%d" % i
    ctx = project(rng, [(avoid, av, "Polygon", ""), (line, li, "LineString", ""), (points, po, "Point", "orden:Integer"), (dem, de, "raster", "1 banda")])
    road = lambda: cap(rng, rng.choice(w["road"]).format(a=a, b=b))  # noqa: E731
    rail = lambda: cap(rng, rng.choice(w["rail"]).format(a=a, b=b))  # noqa: E731
    klass, speed, grade = rng.choice("BCD"), rng.choice((50, 60, 70)), rng.choice((4, 5, 6))
    text, more = rng.choice(((", tipo %s, a %d km/h" % (klass, speed), dict(type=klass, speed=speed)),
                             (" a %d km/h" % speed, dict(speed=speed)), (" con pendiente máxima de %d %%" % grade, dict(max_grade=grade))))
    stop, (name, kind) = rng.choice(w["middle"]), rng.choice(KINDS)
    own, lid, said = rng.choice(((line, li, "siguiendo la línea de la capa "), (points, po, "por los puntos de la capa ")))
    new = rng.choice((40, 50, 60, 70, 90))
    lang, foreign, reply = FOREIGN[(i + split) % 3]
    ends = dict(start=a, end=b)
    return [
        case("carretera", ctx, road(), rng.choice(OK), step(D, kind="carretera", **ends)),
        case("ferrocarril", ctx, rail(), rng.choice(OK), step(D, kind="ferrocarril", **ends)),
        case("opciones", ctx, road().rstrip("?") + text, rng.choice(OK), step(D, kind="carretera", **ends, **more)),
        case("por_donde", ctx, road().rstrip("?") + " pasando por " + stop, rng.choice(OK), step(D, kind="carretera", **ends, via=[stop])),
        case("evitar", ctx, rail().rstrip("?") + rng.choice((" evitando la capa ", " sin tocar ")) + avoid, rng.choice(OK), step(D, kind="ferrocarril", **ends, avoid=av)),
        case("linea_propia", ctx, cap(rng, "traza una carretera tipo %s %s%s" % (klass, said, own)), rng.choice(OK), step(D, kind="carretera", type=klass, line=lid)),
        case("mde_propio", ctx, road().rstrip("?") + " usando " + dem, rng.choice(OK), step(D, kind="carretera", **ends, dem=de)),
        case("norma", ctx, cap(rng, rng.choice(w["norm"]).format(k=name)), SHOW, step(N, **kind)),
        case("sin_lugar", ctx, cap(rng, rng.choice(w["none"])), ASK),
        case("cambio", _after(ctx, a, b), cap(rng, rng.choice(w["change"]).format(v=new)), rng.choice(OK), step(D, kind="carretera", **ends, type="C", speed=new),
             history=_past(ctx, a, b, type="C", speed=80)),
        case("idioma", ctx, foreign.format(a=a, b=b), reply, step(D, kind="carretera", **ends), lang=lang)]
