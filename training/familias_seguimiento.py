"""Ejemplos de seguir la conversación: lo que se pide es la petición anterior con algo distinto, o algo sobre lo que acaba de salir.

La idea que debe aprender: «lo mismo con X», «ahora a 2 km», «no, la otra» repiten la herramienta de antes y sólo cambian lo dicho; «recórtalo»,
«píntala de azul» se refieren a la capa que salió del último resultado; «la geológica» y «cárgala» hablan de la carta de la que se venía hablando;
si de verdad no se sabe a qué se refiere, se pregunta.
"""
from ejemplos import cap, case, layer_id, project, step

PREFIX = "sigue_"
TOPICS = ("otra_capa", "otro_valor", "corrige", "resultado", "carta", "cargar", "cadena", "no_se", "idioma")
OK = ("Repito el paso con ese cambio.", "Va, sólo cambio eso.", "Lo hago con lo que acaba de salir.")
DESCRIBE = True
ASK = "¿A qué te refieres? Dime el nombre de la capa o qué quieres que haga."

WORDS = (
    dict(layers=("Ríos", "Caminos", "Canales", "Ductos"), points=("Pozos", "Escuelas", "Clínicas"), area=("Reserva", "Zona urbana", "Ejido"), dem=("MDE", "CEM"),
         same=("lo mismo con {b}", "ahora con {b}", "haz igual con {b}", "y también {b}"), value=("ahora a {m} m", "mejor de {m} metros", "repítelo con {m} m"),
         fix=("no, me refería a {b}", "ésa no, la de {b}", "me equivoqué: era {b}"), paint=("píntala de {c}", "ponle color {c}", "ésa que salió, en {c}"),
         cut=("recórtala con {z}", "ahora córtala al límite de {z}"), save=("guárdala en shapefile", "expórtala a shp"),
         other=(("descarga también la geológica", "sgm"), ("baja la geológica de esa misma", "sgm"), ("y la topográfica de INEGI", "inegi")),
         load=("cárgala al mapa", "ponla en QGIS", "ábrela"), chain=("recórtala con {z} y píntala de {c}", "córtala con {z} y luego ponla en {c}"),
         vague=("haz lo otro", "ahora sí, lo que te dije", "cámbiale eso"), colors=("azul", "verde", "rojo", "morado")),
    dict(layers=("Arroyos", "Brechas"), points=("Bodegas",), area=("Parque",), dem=("Terreno",), same=("repite eso para {b}",), value=("sube la distancia a {m} m",),
         fix=("perdón, quise decir {b}",), paint=("cámbiale el color a {c}",), cut=("déjala sólo dentro de {z}",), save=("pásala a shapefile",),
         other=(("trae además la carta geológica de ahí", "sgm"),), load=("agrégala al proyecto",), chain=("limítala a {z} y coloréala de {c}",), vague=("mejor de la otra forma",), colors=("naranja",)),
    dict(layers=("Veredas", "Acueductos"), points=("Mercados",), area=("Polígono minero",), dem=("Altitudes",), same=("eso mismo, pero para {b}",), value=("que sean {m} m, no los de antes",),
         fix=("no era ésa sino {b}",), paint=("me gustaría en {c}",), cut=("quítale lo que queda fuera de {z}",), save=("la necesito en shp",),
         other=(("¿y de geología qué hay de esa carta? bájala", "sgm"),), load=("ya que la bajaste, ponla en el mapa",), chain=("déjala dentro de {z} y en color {c}",), vague=("hazle como quedamos",), colors=("café",)),
)
FOREIGN = (("en", "now do the same with {b}", "I'll repeat it with that layer."), ("pt", "agora faça o mesmo com {b}", "Repito com essa camada."),
           ("fr", "maintenant la même chose avec {b}", "Je recommence avec cette couche."))


def _with(ctx, name, lid, kind="Polygon"):
    """El proyecto con la capa que dejó el paso anterior, arriba de las demás."""
    return ctx.replace("Capas:\n", "Capas:\n- %s [id=%s] vector/%s, SRC EPSG:32614, visible, 120 entidades, campos: id:Integer64\n" % (name, lid, kind), 1)


def _buffered(ctx, name, lid, m, bid):
    """Lo anterior fue un buffer: (contexto de ahora, historia)."""
    made = "Buffer %d m %s" % (m, name)
    return _with(ctx, made, bid), (ctx, "haz un buffer de %d m a %s" % (m, name), [step("buffer_layer", layer=lid, distance=m, unit="m")],
                                     {"message": "Creé la capa '%s' con 120 polígonos." % made, "reply": "Hago el buffer."})


def _downloaded(ctx, code, source, other=None):
    line = "Cartas de INEGI descargadas (usa load_downloaded para cargar sus capas): %s; la más reciente: %s" if source == "inegi" else "Cartas geológicas del SGM descargadas: %s; la más reciente: %s"
    seen = ctx.replace("Layouts:", (line % (code, code)) + "\nLayouts:")
    asked = "descarga la carta %s de INEGI" if source == "inegi" else "descarga la carta geológica %s"
    return seen, (ctx, asked % code, [step("download_data", source=source, codes=[code])], {"message": "Descargué la carta %s." % code, "reply": "Descargo la carta."})


def _code(rng, dash):
    return "%s%d%s%s%d%d" % (rng.choice("FGH"), rng.randint(11, 15), "-" if dash else "", rng.choice("ABCD"), rng.randint(1, 8), rng.randint(1, 9))


def reserved():
    import random
    rng = random.Random(43)
    ctx = project(rng, [("Gasoducto", "gas", "LineString", ""), ("Oleoducto", "ole", "LineString", ""), ("Antenas", "ant", "Point", ""), ("Concesión", "con", "Polygon", "")], "EPSG:32614")
    seen, past = _buffered(ctx, "Gasoducto", "gas", 200, "buf")
    down, bought = _downloaded(ctx, "G14C16", "inegi")
    geo, mined = _downloaded(ctx, "H12-B34", "sgm")
    return [
        case("otra_capa", seen, "Perfecto. Ahora el Oleoducto igual.", OK[0], step("buffer_layer", layer="ole", distance=200, unit="m"), history=past),
        case("otro_valor", seen, "Se ve muy angosto, que sean 350 m.", OK[1], step("buffer_layer", layer="gas", distance=350, unit="m"), history=past),
        case("corrige", seen, "Ah, no: era para las Antenas.", OK[1], step("buffer_layer", layer="ant", distance=200, unit="m"), history=past),
        case("resultado", seen, "Esa franja la quiero en amarillo.", OK[2], step("set_layer_color", layer="buf", color="amarillo"), history=past),
        case("carta", down, "Y de esa misma carta quiero la geología del SGM.", OK[1], step("download_data", source="sgm", codes=["G14-C16"]), history=bought),
        case("cargar", geo, "Órale, échala al mapa.", OK[2], step("load_downloaded", source="sgm", codes=["H12-B34"]), history=mined),
        case("cadena", seen, "Quédate con la parte que cae en la Concesión y ponla en verde.", OK[2],
             step("clip_layer", layer="buf", mask="con"), step("set_style", layer="{paso-1.1}", kind="simple", color="verde"), history=past),
        case("no_se", ctx, "Déjalo como la vez pasada.", ASK),
        case("idioma", seen, "Same thing for Antenas, please.", FOREIGN[0][2], step("buffer_layer", layer="ant", distance=200, unit="m"), lang="en", history=past)]


def examples(split, i, rng):
    w = WORDS[split]
    first, second = ("%s %d" % (n, i) for n in rng.sample(w["layers"], 2))
    points, area, dem = ("%s %d" % (rng.choice(w[k]), i) for k in ("points", "area", "dem"))
    li, lj, pt, ar, de, buf = (layer_id(rng, n) for n in (first, second, points, area, dem, "Buffer " + first))
    ctx = project(rng, [(first, li, "LineString", "NOMBRE:String"), (second, lj, "LineString", "NOMBRE:String"), (points, pt, "Point", "CVE:String"),
                        (area, ar, "Polygon", ""), (dem, de, "raster", "1 banda")], "EPSG:32614")
    m, more = rng.sample((50, 100, 200, 250, 500, 800, 1000), 2)
    color = rng.choice(w["colors"])
    b, bid = rng.choice(((second, lj), (points, pt)))
    seen, past = _buffered(ctx, first, li, m, buf)

    def say(key, **kw):
        return cap(rng, rng.choice(w[key]).format(**dict(dict(b=b, m=more, c=color, z=area), **kw)))
    asked, source = rng.choice(w["other"])
    had = "sgm" if source == "inegi" else "inegi"
    code = _code(rng, had == "sgm")
    down, bought = _downloaded(ctx, code, had)
    wanted = code.replace("-", "") if source == "inegi" else code[:3] + "-" + code[3:]
    origin = rng.choice(("inegi", "sgm"))
    mine = _code(rng, origin == "sgm")
    there, got = _downloaded(ctx, mine, origin)
    after = rng.choice(((say("paint"), step("set_layer_color", layer=buf, color=color)), (say("cut"), step("clip_layer", layer=buf, mask=ar)),
                        (say("save"), step("export_layer", layer=buf, format="shp"))))
    interval = rng.choice((10, 20, 50))
    curves = (ctx, "curvas de nivel cada %d m con %s" % (interval, dem), [step("contours", dem=de, interval=interval)],
              {"message": "Creé las curvas de nivel cada %d m." % interval, "reply": "Saco las curvas."})
    value = (seen, say("value"), step("buffer_layer", layer=li, distance=more, unit="m"), past) if rng.random() < 0.7 else (
        _with(ctx, "Curvas %d %s" % (interval, dem), "cur", "LineString"), cap(rng, "ahora cada %d m" % (interval * 2)), step("contours", dem=de, interval=interval * 2), curves)
    lang, foreign, reply = FOREIGN[(i + split) % 3]
    return [
        case("otra_capa", seen, say("same"), OK[0], step("buffer_layer", layer=bid, distance=m, unit="m"), history=past),
        case("otro_valor", value[0], value[1], rng.choice(OK[:2]), value[2], history=value[3]),
        case("corrige", seen, say("fix"), OK[1], step("buffer_layer", layer=bid, distance=m, unit="m"), history=past),
        case("resultado", seen, after[0], OK[2], after[1], history=past),
        case("carta", down, cap(rng, asked), OK[1], step("download_data", source=source, codes=[wanted]), history=bought),
        case("cargar", there, say("load"), OK[2], step("load_downloaded", source=origin, codes=[mine]), history=got),
        case("cadena", seen, say("chain"), "Recorto la capa y pinto el resultado.",
             step("clip_layer", layer=buf, mask=ar), step("set_style", layer="{paso-1.1}", kind="simple", color=color), history=past),
        case("no_se", ctx, say("vague"), ASK),
        case("idioma", seen, foreign.format(b=b), reply, step("buffer_layer", layer=bid, distance=m, unit="m"), lang=lang, history=past)]
