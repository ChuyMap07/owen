"""Ejemplos de las escenas 3D (2.72.0): view_3d, export_3d, relief_3d y style_3d.

La idea que debe aprender: con el lugar basta (la herramienta consigue el terreno y los edificios); sin lugar es lo que se ve en el mapa; con
una escena abierta sólo se manda lo que cambia; un archivo para llevarse el modelo es export_3d; las terrazas y las curvas gruesas son relief_3d;
levantar una capa del proyecto dentro de la escena es style_3d.
"""
from ejemplos import cap, case, project, step

PREFIX = "escenas3d_"
TOPICS = ("lugar", "mapa", "opciones", "edificios", "capa", "cambio", "guardar", "volumen", "levantar", "idioma")
V, X, R, S = "view_3d", "export_3d", "relief_3d", "style_3d"
OK = ("Abro la escena 3D; consigo el terreno si hace falta.", "Preparo el relieve y te lo muestro en 3D.", "Lo levanto en 3D en su propia pestaña.")

WORDS = (
    dict(show=("muéstrame {p} en 3D", "quiero ver {p} en tres dimensiones", "haz una escena 3D de {p}", "¿cómo se ve {p} en 3D?", "levanta el relieve de {p}"),
         here=("muéstrame este mapa en 3D", "abre lo que estoy viendo en 3D", "pasa esta vista a 3D"),
         places=("Cerro de la Silla", "Nevado de Toluca", "Barrancas del Cobre", "Real de Catorce, San Luis Potosí", "Sierra de San Carlos, Tamaulipas", "Valle de Bravo"),
         towns=("Reynosa", "San Miguel de Allende", "el centro de Puebla", "Tampico"),
         look=("visto desde el {s}", "mirando desde el {s}"), layer=("Predios", "Naves industriales", "Manzanas centro"),
         turn=("ahora desde el {s}", "gíralo para verlo desde el {s}", "¿y desde el {s}?"), deeper=("estíralo más, a {x}", "ponle el relieve {x} veces"),
         save=(("mándalo a un archivo para Blender", "glb"), ("lo quiero imprimir en 3D", "stl"), ("dame una página web para enseñarlo", "pagina")),
         steps=("haz una maqueta de capas cada {m} m", "ponle terrazas cada {m} metros"), thick=("quiero las curvas de nivel con grosor cada {m} m",),
         up=("levanta {l} con el campo {f}", "dale altura a {l} según {f}")),
    dict(show=("me gustaría recorrer {p} en 3D", "prepara un modelo tridimensional de {p}"), here=("lo que tengo en pantalla, pero en 3D",),
         places=("Pico de Orizaba", "Sierra Gorda, Querétaro", "Cañón del Sumidero"), towns=("Guanajuato", "Ciudad Victoria"), look=("con la cámara al {s}",),
         layer=("Bodegas",), turn=("dale la vuelta, míralo desde el {s}",), deeper=("casi no se nota el relieve: súbelo a {x}",),
         save=(("necesito el archivo para la impresora 3D", "stl"), ("pásalo a algo que abra en el teléfono", "pagina")), steps=("como maqueta de cartón, un nivel cada {m} m",),
         thick=("marca en relieve una curva cada {m} metros",), up=("que {l} salga tan alta como diga {f}",)),
    dict(show=("enséñame el relieve de {p} con volumen, en 3D",), here=("esto mismo en 3D, por favor",), places=("Popocatépetl", "Sierra de Juárez, Oaxaca"), towns=("Morelia",),
         look=("viéndolo desde el {s}",), layer=("Torres",), turn=("prefiero verlo desde el {s}",), deeper=("exagéralo a {x}",), save=(("guárdalo en GLB", "glb"),),
         steps=("conviértelo en escalones de {m} m",), thick=("ponle curvas gruesas cada {m} m",), up=("extruye {l} por {f}",)),
)
FOREIGN = (("en", "show me {p} in 3D", "I'll open the 3D scene."), ("pt", "mostre {p} em 3D", "Abro a cena 3D."), ("fr", "montre-moi {p} en 3D", "J'ouvre la scène 3D."))
SIDES = ("norte", "sur", "este", "oeste", "noreste", "suroeste")


def _past(ctx, place, **args):
    return (ctx, "muéstrame %s en 3D" % place, [step(V, area=place, **args)],
            {"message": "Abrí la escena 3D en su propia pestaña.\n%s: 12.4 × 10.8 km, de 1210 a 2860 m de altitud, con el relieve ×2." % place, "reply": OK[0]})


def _open(ctx, place):
    """El proyecto con la escena ya abierta, como lo describe el complemento."""
    return ctx.replace("Layouts: ", "Escena 3D abierta: «%s» (relieve ×2, vista desde el sur, con paredes)\nLayouts: " % place, 1)


def reserved():
    import random
    rng = random.Random(11)
    ctx = project(rng, [("Lotes", "lot", "Polygon", "niveles:Integer, uso:String"), ("Antenas", "ant", "Point", "altura:Real")], "EPSG:32614")
    p = "Cerro del Bernal"
    seen = _open(ctx, p)
    return [
        case("lugar", ctx, "Nunca he ido al %s; ¿me lo pones en 3D?" % p, OK[0], step(V, area=p)),
        case("mapa", ctx, "Ahora en 3D lo que se ve en pantalla.", OK[1], step(V, area="vista del mapa")),
        case("opciones", ctx, "%s en 3D, con el relieve al triple y desde el oeste." % p, OK[2], step(V, area=p, exaggeration=3, look_from="oeste")),
        case("edificios", ctx, "Colonia Roma en 3D, con sus construcciones.", OK[1], step(V, area="Colonia Roma", buildings=True)),
        case("capa", ctx, "Muestra Lotes en 3D: la altura sale de niveles.", OK[0], step(V, layer="lot", height="niveles")),
        case("cambio", seen, "Mejor desde el sureste.", "Cambio la escena 3D.", step(V, look_from="sureste"), history=_past(ctx, p)),
        case("guardar", seen, "Esto lo quiero llevar a la impresora 3D, de 15 cm.", "Guardo la maqueta para imprimir.", step(X, format="stl", size_mm=150), history=_past(ctx, p)),
        case("volumen", seen, "Hazlo por escalones de 100 m.", "Pongo terrazas apiladas en la escena.", step(R, kind="terrazas", interval=100), history=_past(ctx, p)),
        case("levantar", seen, "Pon las Antenas como conos de 40 m.", "Cambio cómo se ve la capa en 3D.", step(S, layer="ant", form="cono", size=40), history=_past(ctx, p)),
        case("idioma", ctx, "Can I see %s in 3D?" % p, "I'll open the 3D scene.", step(V, area=p), lang="en")]


def examples(split, i, rng):
    w = WORDS[split]
    place, town, side = rng.choice(w["places"]), rng.choice(w["towns"]), rng.choice(SIDES)
    layer, lid, field = "%s %d" % (rng.choice(w["layer"]), i), "ly%d" % i, rng.choice(("pisos", "altura_m", "NIVELES", "poblacion"))
    ctx = project(rng, [(layer, lid, "Polygon", "id:Integer64, %s:Integer" % field), ("Caminos %d" % i, "ca%d" % i, "LineString", "")])
    show = lambda p: cap(rng, rng.choice(w["show"]).format(p=p))  # noqa: E731
    times, metres = rng.choice((2, 3, 4, 5)), rng.choice((20, 25, 50, 100, 200))
    say, fmt = rng.choice(w["save"])
    kind, words = rng.choice((("terrazas", w["steps"]), ("curvas", w["thick"])))
    past, seen = _past(ctx, place), _open(ctx, place)
    change = rng.choice(((rng.choice(w["turn"]).format(s=side), dict(look_from=side)), (rng.choice(w["deeper"]).format(x=times), dict(exaggeration=times)),
                         (rng.choice(("quítale las paredes", "sin paredes en los bordes")), dict(walls=False))))
    lang, foreign, reply = FOREIGN[(i + split) % 3]
    return [
        case("lugar", ctx, show(place), rng.choice(OK), step(V, area=place)),
        case("mapa", ctx, cap(rng, rng.choice(w["here"])), rng.choice(OK), step(V, area="vista del mapa")),
        case("opciones", ctx, "%s, %s y con el relieve %d veces" % (show(place).rstrip("?"), rng.choice(w["look"]).format(s=side), times), rng.choice(OK),
             step(V, area=place, exaggeration=times, look_from=side)),
        case("edificios", ctx, show(town).rstrip("?") + rng.choice((" con edificios", " con sus edificios")), rng.choice(OK), step(V, area=town, buildings=True)),
        case("capa", ctx, "%s en 3D" % cap(rng, rng.choice(w["up"]).format(l=layer, f=field)), rng.choice(OK), step(V, layer=lid, height=field)),
        case("cambio", seen, cap(rng, change[0]), "Cambio la escena 3D.", step(V, **change[1]), history=past),
        case("guardar", seen, cap(rng, say), "Guardo el modelo 3D.", step(X, format=fmt), history=past),
        case("volumen", seen, cap(rng, rng.choice(words).format(m=metres)), "Le doy volumen al relieve de la escena.", step(R, kind=kind, interval=metres), history=past),
        case("levantar", seen, cap(rng, rng.choice(w["up"]).format(l=layer, f=field)), "Levanto la capa en la escena 3D.", step(S, layer=lid, height=field), history=past),
        case("idioma", ctx, foreign.format(p=place), reply, step(V, area=place), lang=lang)]
