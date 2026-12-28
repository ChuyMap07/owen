"""Ejemplos de prospección minera (2.82.0 y 2.83.0): mineral_targets y gold_targets.

La idea que debe aprender: buscar dónde hay más interés minero es una sola herramienta que baja sus imágenes y la geología; siempre hace falta una
zona (si no la dicen, se pregunta); las fallas, las rocas o las minas propias sólo se mandan si las nombran; nunca se promete que hay mineral. Sólo si piden comparar
con sitios, minas o yacimientos de oro ya conocidos va gold_targets, y `alteration` sólo si nombran las zonas de alteración (`rocks`, sólo si piden el mapa por roca y fallas); «¿dónde hay oro?» sigue siendo mineral_targets.
"""
from ejemplos import cap, case, layer_id, project, step

PREFIX = "prospeccion_"
DESCRIBE = True          # «ahora con 25 puntos» no nombra el tema: el modelo debe pedir la descripción
TOPICS = ("carta", "capa", "vista", "lugar", "puntos", "propias", "conocidas", "sin_zona", "cambio", "idioma", "parecido", "parecido_propias", "alteracion", "roca_y_fallas")
T, GOLD = "mineral_targets", "gold_targets"
SAME = ("Comparo la geología con la de los sitios donde ya se marcó oro y ordeno dónde revisar primero. No es una probabilidad.",
        "Busco la roca que más se parece a la de los sitios con oro conocidos. No confirma que haya oro.")
ALIKE = (("busca en {z} zonas parecidas a los sitios con oro conocidos", "¿qué partes de {z} se parecen a las minas de oro?", "aplica el modelo de oro en {z}"),
         ("ordena {z} según los yacimientos de oro que ya se conocen",), ("¿en {z} hay rocas similares a las de otras vetas de oro?",))
ALTERED = (("{a} con las zonas de alteración de la carta", "{a}, y toma en cuenta las zonas de alteración"), ("{a} sumando la alteración que dibuja el SGM",), ("{a} y usa también lo rayado como alteración",))
ALTERED_OK = "Comparo la geología con la de los sitios con oro y sumo las zonas de alteración de la carta. Muchas rodean minas ya conocidas: parte del acierto viene de ahí."
ROCKS = (("{a} por roca y fallas", "{a}, contando el tipo de roca y las fallas"), ("{a} según la roca y la clase de falla",), ("{a}; fíjate también en qué roca es y qué fallas hay",))
ROCKS_OK = "Uso el mapa por roca y fallas: cuenta también el tipo y la edad de la roca, la clase de falla y el tamaño del intrusivo. Acierta algo más que el normal; no confirma que haya oro."
OK = ("Busco señales de alteración y las junto con las fallas y rocas. Ordena dónde mirar primero; no confirma que haya mineral.",
      "Comparo varias imágenes de satélite con la geología y propongo dónde muestrear. El campo tiene la última palabra.",
      "Marco las zonas donde coinciden alteración, fallas e intrusivos. Son lugares para revisar, no yacimientos comprobados.")
ASK = "¿De qué zona? Puede ser la clave de una carta 1:50 000, una capa de polígonos, un lugar o «esta vista»."

WORDS = (
    dict(ask=("busca zonas con potencial minero en {z}", "haz la prospección minera de {z}", "¿dónde puede haber {m} en {z}?", "¿qué partes de {z} conviene explorar por {m}?",
              "quiero un mapa de favorabilidad minera de {z}"), zones=("Concesión", "Lote minero", "Área de exploración", "Ejido"), towns=("Taxco, Guerrero", "Mazapil, Zacatecas", "Álamos, Sonora"),
         points=("propón {n} puntos para muestrear", "dame {n} sitios de muestreo"), none=("¿dónde hay {m}?", "quiero hacer prospección minera", "busca zonas mineralizadas"),
         faults=("usa mis fallas de {f}", "toma en cuenta {f}"), known=("compruébalo con {k}", "revisa si acierta con {k}"), again=("ahora con {n} puntos", "repítelo con {n} puntos de muestreo")),
    dict(ask=("señala los blancos de exploración de {z}", "¿en qué lugares de {z} se ve la roca alterada?"), zones=("Polígono minero",), towns=("Sombrerete, Zacatecas",), points=("con {n} lugares para tomar muestras",),
         none=("ayúdame a encontrar {m}",), faults=("incluye las fracturas de {f}",), known=("y mide si coincide con {k}",), again=("lo mismo pero {n} puntos",)),
    dict(ask=("si fueras geólogo, ¿por dónde empezarías a buscar {m} en {z}?", "ubica alteración hidrotermal en {z}"), zones=("Fundo",), towns=("Parral, Chihuahua",), points=("necesito {n} coordenadas para ir a muestrear",),
         none=("¿por dónde empiezo a buscar {m}?",), faults=("considera también {f}",), known=("compara el resultado con {k}",), again=("mejor que sean {n} puntos",)),
)
FOREIGN = (("en", "find the best places to look for gold in {z}", "I'll combine satellite alteration signals with the geology. It ranks where to look first; it does not prove there is ore."),
           ("pt", "procure áreas com potencial mineral em {z}", "Junto sinais de alteração com a geologia. Indica onde olhar primeiro; não confirma minério."),
           ("fr", "cherche les zones à potentiel minier dans {z}", "Je combine l'altération vue par satellite et la géologie. Cela indique où regarder d'abord, pas un gisement prouvé."))


def _past(ctx, name, args):
    return (ctx, "haz la prospección minera de %s" % name, [step(T, **args)],
            {"message": "Encontré 24 zonas para revisar en «%s»: 10 de prioridad alta y 14 media.\nPropongo 15 puntos de muestreo, con sus coordenadas en puntos_muestreo.csv." % name,
             "reply": OK[0]})


def reserved():
    import random
    rng = random.Random(31)
    ctx = project(rng, [("Título San Judas", "tsj", "Polygon", ""), ("Fallas de campo", "fdc", "LineString", "tipo:String"), ("Socavones", "soc", "Point", "")])
    return [
        case("carta", ctx, "En la G13-D25, ¿qué cerros valdría la pena explorar por plata?", OK[0], step(T, codes=["G13D25"])),
        case("capa", ctx, "Quiero saber por dónde buscar cobre dentro del Título San Judas.", OK[1], step(T, area="tsj")),
        case("vista", ctx, "¿Se ve alteración de la roca en lo que tengo en pantalla?", OK[2], step(T, area="vista")),
        case("lugar", ctx, "Prospección minera alrededor de Santa María del Oro, Durango.", OK[1], step(T, area="Santa María del Oro, Durango")),
        case("puntos", ctx, "Blancos de exploración del Título San Judas; voy a tomar 40 muestras.", OK[0], step(T, area="tsj", points=40)),
        case("propias", ctx, "Potencial minero del Título San Judas con las Fallas de campo que levanté.", OK[2], step(T, area="tsj", faults="fdc")),
        case("conocidas", ctx, "Potencial minero del Título San Judas y dime si atina con los Socavones.", OK[1], step(T, area="tsj", known="soc")),
        case("sin_zona", ctx, "Quiero encontrar oro.", ASK),
        case("cambio", ctx, "Otra vez, con 60 puntos.", "Lo repito con 60 puntos.", step(T, area="tsj", points=60), history=_past(ctx, "Título San Judas", dict(area="tsj"))),
        case("idioma", ctx, "Where should I sample for copper inside Título San Judas?", FOREIGN[0][2], step(T, area="tsj"), lang="en"),
        case("parecido", ctx, "Compara la G13-D25 con los lugares donde ya se halló oro y dime por dónde empezar.", SAME[0], step(GOLD, codes=["G13D25"])),
        case("parecido_propias", ctx, "¿Qué hay en el Título San Judas que se parezca a depósitos de oro conocidos? Verifícalo con los Socavones.", SAME[1],
             step(GOLD, area="tsj", known="soc")),
        case("alteracion", ctx, "Modelo de oro para la G13-D25, contando la alteración que trae la carta.", ALTERED_OK, step(GOLD, codes=["G13D25"], alteration=True)),
        case("roca_y_fallas", ctx, "Modelo de oro del Título San Judas, pero que tome en cuenta qué roca es y qué clase de falla hay.", ROCKS_OK, step(GOLD, area="tsj", rocks=True))]


def examples(split, i, rng):
    w = WORDS[split]
    zone = "%s %d" % (rng.choice(w["zones"]), i + 1)
    lines, mines = "%s %d" % (rng.choice(("Fallas", "Estructuras", "Fracturas")), i + 1), "%s %d" % (rng.choice(("Minas", "Vetas", "Yacimientos")), i + 1)
    z, f, k = layer_id(rng, zone), layer_id(rng, lines), layer_id(rng, mines)
    ctx = project(rng, [(zone, z, "Polygon", ""), (lines, f, "LineString", "tipo:String"), (mines, k, "Point", "")])
    metal = rng.choice(("oro", "plata", "cobre", "zinc", "minerales"))
    code = "%s%d%s%d%d" % (rng.choice("EFGH"), rng.choice((12, 13, 14)), rng.choice("ABCD"), rng.randint(1, 8), rng.randint(1, 9))
    said = code if rng.random() < 0.5 else code[:3] + "-" + code[3:]
    n = rng.choice((5, 10, 20, 25, 30, 50, 80))
    ask = lambda where: cap(rng, rng.choice(w["ask"]).format(z=where, m=metal))  # noqa: E731
    lang, foreign, reply = FOREIGN[(i + split) % 3]
    return [
        case("carta", ctx, ask("la carta " + said), rng.choice(OK), step(T, codes=[code])),
        case("capa", ctx, ask(zone), rng.choice(OK), step(T, area=z)),
        case("vista", ctx, ask("esta vista"), rng.choice(OK), step(T, area="vista")),
        case("lugar", ctx, *(lambda town: (ask(town), rng.choice(OK), step(T, area=town)))(rng.choice(w["towns"]))),
        case("puntos", ctx, "%s; %s" % (ask(zone), rng.choice(w["points"]).format(n=n)), rng.choice(OK), step(T, area=z, points=n)),
        case("propias", ctx, "%s; %s" % (ask(zone), rng.choice(w["faults"]).format(f=lines)), rng.choice(OK), step(T, area=z, faults=f)),
        case("conocidas", ctx, "%s; %s" % (ask(zone), rng.choice(w["known"]).format(k=mines)), rng.choice(OK), step(T, area=z, known=k)),
        case("sin_zona", ctx, cap(rng, rng.choice(w["none"]).format(m=metal)), ASK),
        case("cambio", ctx, cap(rng, rng.choice(w["again"]).format(n=n)), "Lo repito con %d puntos." % n, step(T, area=z, points=n), history=_past(ctx, zone, dict(area=z))),
        case("idioma", ctx, foreign.format(z=zone), reply, step(T, area=z), lang=lang),
        case("parecido", ctx, cap(rng, rng.choice(ALIKE[split]).format(z="la carta " + said if i % 2 else zone)), rng.choice(SAME), step(GOLD, **(dict(codes=[code]) if i % 2 else dict(area=z)))),
        case("parecido_propias", ctx, "%s; %s" % (cap(rng, rng.choice(ALIKE[split]).format(z=zone)), rng.choice(w["known"]).format(k=mines)), rng.choice(SAME), step(GOLD, area=z, known=k)),
        case("alteracion", ctx, cap(rng, rng.choice(ALTERED[split]).format(a=rng.choice(ALIKE[split]).format(z="la carta " + said).strip("¿?"))), ALTERED_OK, step(GOLD, codes=[code], alteration=True)),
        case("roca_y_fallas", ctx, cap(rng, rng.choice(ROCKS[split]).format(a=rng.choice(ALIKE[split]).format(z="la carta " + said if i % 2 else zone).strip("¿?"))), ROCKS_OK,
             step(GOLD, rocks=True, **(dict(codes=[code]) if i % 2 else dict(area=z))))]
