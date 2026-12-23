"""Ejemplos de reconocer objetos (2.64.0): detectar con condiciones, revisar uno por uno, terminar la revisión y medir aciertos.

La idea que debe aprender: medir aciertos necesita una capa de referencia (si falta, se pregunta); durante la revisión, «correcto» o «ése no es»
son respuestas para el objeto que se está viendo; terminar la revisión es otra herramienta.
"""
from ejemplos import cap, case, project, step

PREFIX = "objetos_"
TOPICS = ("detectar", "condiciones", "zona", "raster", "revisar", "revisar_capa", "respuesta", "terminar", "medir", "medir_opciones", "sin_referencia", "idioma")
A, V, E = "run_ai_model", "review_objects", "evaluate_objects"
OK = ("Paso el modelo por la imagen y dejo un polígono por objeto.", "Reconozco los objetos; después conviene revisarlos.", "Va, los marco con su confianza.")
ASK = "¿Con qué capa comparo? Necesito una con los objetos reales, en polígonos o puntos."
FIELDS = "fid:Integer64, clase:String, confianza:Real, area_m2:Real, revision:String"
KINDS = (("edificios", "edificios"), ("casas", "edificios"), ("árboles", "arboles"), ("autos", "autos"))

WORDS = (
    dict(images=("Ortofoto", "Vuelo de dron", "Mosaico RGB"), refs=("Edificios verificados", "Levantamiento en campo", "Construcciones dibujadas"), zones=("Manzanas", "Colonia", "Área del plano"),
         find=("detecta {k} en {m}", "reconoce {k} de la imagen {m}", "encuentra {k} en {m}", "marca {k} que se ven en {m}"),
         check=("revisa los objetos uno por uno", "vamos a revisar los objetos detectados", "quiero comprobar lo que detectaste"),
         end=("termina la revisión", "ya acabé de revisar", "quita los incorrectos"), measure=("compara los objetos detectados con {r}", "¿qué tan bien detectó? compáralo con {r}", "calcula los aciertos con {r}")),
    dict(images=("Foto aérea",), refs=("Verdad de terreno",), zones=("Lote",), find=("busca {k} dentro de {m}",), check=("enséñame los objetos para calificarlos",), end=("cierra la revisión",),
         measure=("evalúa la detección usando {r}",)),
    dict(images=("Imagen 30 cm",), refs=("Muestra de control",), zones=("Cuadra",), find=("quiero {k} de {m} como capa",), check=("pásame cada objeto para decirte si está bien",),
         end=("hasta aquí la revisión, dame la capa limpia",), measure=("¿cuántos le atinó si lo comparas con {r}?",)),
)
ANSWERS = ((("correcto", "correcto"), ("está bien", "correcto"), ("incorrecto", "incorrecto"), ("eso no es un edificio", "incorrecto"), ("no sé", "dudoso"), ("siguiente", "siguiente")),
           (("sí es", "correcto"), ("está mal", "incorrecto"), ("dudoso", "dudoso")), (("ese sí", "correcto"), ("te equivocaste en ése", "incorrecto"), ("no se distingue", "dudoso"), ("sáltalo", "siguiente")))
FOREIGN = (("en", "detect the buildings in {m}", "I'll run the model and draw one polygon per object."), ("pt", "detecte os edifícios em {m}", "Vou reconhecer os objetos na imagem."),
           ("fr", "détecte les bâtiments dans {m}", "Je reconnais les objets dans l'image."))


def _run(model, **args):
    """Bajar el modelo (si ya está, no se repite) y pasarlo por la imagen: así lo hace Owen siempre."""
    return step("download_ai_model", name=model), step(A, model=model, **args)


def _asked(ctx, layer, n, total):
    text = "Objeto %d de %d en '%s': edificio, confianza 0.%d. ¿Está bien? Contesta «correcto», «incorrecto», «dudoso» o «siguiente»." % (n, total, layer, 51 + n % 40)
    return (ctx, "Revisa los objetos detectados", [step(V)], {"message": text, "reply": "Empiezo por los menos seguros."})


def reserved():
    import random
    rng = random.Random(4)
    ctx = project(rng, [("Vuelo Tixtla", "vue", "raster", "3 bandas"), ("Casas censadas", "cen", "Point", ""), ("Barrio alto", "bar", "Polygon", "")], "EPSG:32614")
    one = project(rng, [("Vuelo Tixtla", "vue", "raster", "3 bandas"), ("Casas censadas", "cen", "Point", ""), ("edificios en Vuelo Tixtla", "ded", "Polygon", FIELDS)],
                  "EPSG:32614")
    two = project(rng, [("Vuelo Tixtla", "vue", "raster", "3 bandas"), ("Casas censadas", "cen", "Point", ""), ("edificios en Vuelo Tixtla", "ded", "Polygon", FIELDS),
                        ("arboles en Vuelo Tixtla", "dar", "Polygon", FIELDS)], "EPSG:32614")
    return [
        case("detectar", ctx, "Con la foto del Vuelo Tixtla, sácame los árboles.", OK[0], *_run("arboles", image="vue")),
        case("condiciones", ctx, "Edificios del Vuelo Tixtla, sólo los que pasen de 40 m² y con seguridad de 0.75 para arriba.", OK[2],
             *_run("edificios", image="vue", confidence=0.75, min_area=40)),
        case("zona", ctx, "Construcciones del Vuelo Tixtla, nada más las del Barrio alto.", OK[1], *_run("edificios", image="vue", area="bar")),
        case("raster", ctx, "Edificios del Vuelo Tixtla, pero déjalo como mapa de clases, no quiero polígonos.", "Dejo el mapa de clases en ráster.",
             *_run("edificios", image="vue", output="raster")),
        case("revisar", two, "Ayúdame a ver cuáles de los que marcaste son de verdad.", "Empiezo por los menos seguros.", step(V)),
        case("revisar_capa", two, "Empecemos a calificar los árboles que encontraste.", "Reviso los árboles.", step(V, layer="dar")),
        case("respuesta", two, "Nada que ver, es una sombra.", "Lo anoto y paso al siguiente.", step(V, mark="incorrecto"), history=_asked(two, "edificios en Vuelo Tixtla", 5, 61)),
        case("terminar", two, "Ya me cansé, quédate con los buenos.", "Hago la capa sin los incorrectos y calculo la precisión.", step("finish_object_review"),
             history=_asked(two, "edificios en Vuelo Tixtla", 33, 61)),
        case("medir", one, "Las Casas censadas son las reales: ¿cuántas encontró y cuántas se le pasaron?", "Comparo contra las reales.", step(E, reference="cen")),
        case("medir_opciones", two, "Mide los edificios en Vuelo Tixtla contra Casas censadas, sólo dentro de donde el censo está completo, el Barrio alto.", "Comparo sólo en esa zona.",
             step(E, detected="ded", reference="cen", area="Barrio alto")),
        case("sin_referencia", one, "¿Qué porcentaje le atinaste?", ASK),
        case("idioma", ctx, "Find the trees in Vuelo Tixtla", "I'll run the tree model on that image.", *_run("arboles", image="vue"), lang="en")]


def examples(split, i, rng):
    w = WORDS[split]
    image, zone, ref = ("%s %d" % (rng.choice(w[k]), i) for k in ("images", "zones", "refs"))
    im, zo, re_ = "im%d" % i, "zo%d" % i, "re%d" % i
    base = [(image, im, "raster", "3 bandas"), (zone, zo, "Polygon", ""), (ref, re_, rng.choice(("Point", "Polygon")), "")]
    ctx = project(rng, base, "EPSG:%d" % rng.choice((32613, 32614, 32615)))
    (kind, model), (kind2, model2) = rng.sample(KINDS[1:], 2)
    names = ["%s en %s" % (m, image) for m in (model, model2)]
    found = project(rng, base + [(names[0], "da%d" % i, "Polygon", FIELDS), (names[1], "db%d" % i, "Polygon", FIELDS)], "EPSG:32614")
    single = project(rng, base + [(names[0], "da%d" % i, "Polygon", FIELDS)], "EPSG:32614")
    say = lambda text_, **k: cap(rng, text_.format(**k))  # noqa: E731
    article = lambda k: ("las " if k == "casas" else "los ") + k  # noqa: E731
    (a, ma), (b, mb), (c, mc) = (rng.choice(KINDS) for _ in range(3))
    conf, size = rng.choice((0.4, 0.6, 0.7, 0.8, 0.9)), rng.choice((10, 20, 30, 50, 80, 100))
    text, args = rng.choice(((" con confianza %s" % conf, dict(confidence=conf)), (" de más de %d m²" % size, dict(min_area=size)),
                             (" de más de %d m² con confianza de %s" % (size, conf), dict(min_area=size, confidence=conf))))
    word, mark = rng.choice(ANSWERS[split])
    total = rng.randint(20, 300)
    past = _asked(found, names[0], rng.randint(2, 19), total)
    where, area = rng.choice(((" dentro de la capa " + zone, zo), (" sólo en lo que se ve en pantalla", "vista")))
    over = rng.choice((0.3, 0.4, 0.6, 0.7))
    lang, foreign, reply = FOREIGN[(i + split) % 3]
    return [
        case("detectar", ctx, say(rng.choice(w["find"]), k=article(a), m=image), rng.choice(OK), *_run(ma, image=im)),
        case("condiciones", ctx, say(rng.choice(w["find"]), k=article(b), m=image) + text, rng.choice(OK), *_run(mb, image=im, **args)),
        case("zona", ctx, say(rng.choice(w["find"]), k=article(c), m=image) + where, rng.choice(OK), *_run(mc, image=im, area=area)),
        case("raster", ctx, say(rng.choice(w["find"]), k="los edificios", m=image) + rng.choice(((" como ráster", " en un mapa de clases"), (" y déjalo en ráster",), (", en ráster y no en polígonos",))[split]),
             "Dejo el mapa de clases en ráster.", *_run("edificios", image=im, output="raster")),
        case("revisar", found, say(rng.choice(w["check"])), "Empiezo por los menos seguros.", step(V)),
        case("revisar_capa", found, say(rng.choice((("revisa los objetos de {n}", "revisa uno por uno {n}"), ("califiquemos {n}",), ("toca revisar {n}",))[split]), n=names[1]), "Reviso esa capa.",
             step(V, layer="db%d" % i)),
        case("respuesta", found, say(word), "Lo anoto y paso al siguiente.", step(V, mark=mark), history=past),
        case("terminar", found, say(rng.choice(w["end"])), "Hago la capa sin los incorrectos y calculo la precisión.", step("finish_object_review"), history=past),
        case("medir", single, say(rng.choice(w["measure"]), r=ref), "Comparo contra los objetos reales.", step(E, reference=re_)),
        case("medir_opciones", single, say(rng.choice(w["measure"]), r=ref) + rng.choice((" con %d %% de encimado", " y cuenta como acierto desde %d %% de encimado")) % round(over * 100),
             "Comparo con ese encimado mínimo.", step(E, reference=re_, overlap=over)),
        case("sin_referencia", single, say(rng.choice((("evalúa los objetos detectados", "¿qué tan bien detectó los objetos?", "calcula la precisión de la detección"), ("mide los aciertos de la IA",),
                                                      ("¿qué tanto le puedo creer a la detección?",))[split])), ASK),
        case("idioma", ctx, foreign.format(m=image), reply, *_run("edificios", image=im), lang=lang)]
