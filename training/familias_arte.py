"""Ejemplos de los mapas dibujados (2.74.0), como los de John Nelson: design_map y edit_layout_page con estilo, trato del lugar, papel, vista
del planeta, relieve oblicuo, barras por año y tamaño de los puntos.

La idea que debe aprender: el estilo dibujado va en `style` y Owen consigue el terreno solo; «como los de John Nelson» es un estilo; lo que se
dice del lugar («que flote», «lo demás en gris») va en `focus_effect` junto con `focus`; con un layout ya hecho sólo se manda lo que cambia.
"""
from ejemplos import cap, case, project, step

PREFIX = "arte_"
TOPICS = ("nelson", "relieve", "filtro", "resaltar", "papel", "planeta", "tiempo", "cambio", "ajuste", "idioma")
D, E = "design_map", "edit_layout_page"
OK = ("Hago el mapa con ese dibujo; el terreno lo consigo yo.", "Dibujo el mapa como lo pides, sin tocar tus capas.", "Preparo el mapa y te lo abro.")

WORDS = (
    dict(nelson=("haz un mapa como los de John Nelson", "quiero un mapa al estilo de John Nelson", "hazme uno de esos mapas de John Nelson"),
         relief=(("haz un mapa tipo Tierra Media", "fantasia"), ("un mapa a plumilla, con achurado", "plumilla"), ("un mapa con sombras dramáticas", "dramatico"),
                 ("un mapa tipo cartel de parque nacional", "cartel"), ("un mapa con las curvas iluminadas de Tanaka", "iluminado"),
                 ("un mapa de puras crestas, tipo Joy Division", "crestas"), ("un mapa del fondo del mar", "marino")),
         paint=(("en acuarela", "acuarela"), ("dibujado a lápiz", "boceto"), ("de bloques de LEGO", "bloques"), ("hecho sólo de palabras", "tipografico")),
         focus=(("que {p} flote", "elevado"), ("con {p} a color y lo demás en gris", "gris"), ("{p} hundido, como si lo hubieran recortado", "hundido"),
                ("enfoca {p} y desenfoca el resto", "desenfoque"), ("con una franja de color por dentro del límite de {p}", "banda")),
         places=("Jalisco", "Nuevo León", "Oaxaca", "Tamaulipas"), areas=("Estados", "Municipios", "Cuencas"),
         paper=(("en papel doblado", "doblado"), ("como hoja arrugada", "arrugado"), ("con las orillas oscuras", "vineta")),
         view=(("visto desde el polo sur", "polo sur"), ("en un globo", "globo"), ("de todo el mundo en un planisferio", "mundo")),
         points=("Terremotos", "Huracanes", "Volcanes"), years=("con barras por año", "y abajo cuántos hubo cada año"),
         other=(("pásalo a {s}", None), ("mejor en {s}", None))),
    dict(nelson=("me gustan los mapas de John Nelson, hazme uno así", "¿puedes hacer algo como lo de John Nelson con esto?"),
         relief=(("quiero algo como los mapas del Señor de los Anillos", "fantasia"), ("que parezca un grabado antiguo con achurados", "plumilla"),
                 ("un relieve bien cinematográfico", "dramatico"), ("algo como los afiches viejos de los parques", "cartel")),
         paint=(("pintado con acuarelas", "acuarela"), ("como si lo hubiera hecho a mano", "boceto"), ("como de ladrillitos LEGO", "bloques")),
         focus=(("haz que {p} se vea levantado", "elevado"), ("deja {p} a color y el resto en blanco y negro", "gris"), ("lo que rodea a {p}, borroso", "desenfoque")),
         places=("Chiapas", "Sonora"), areas=("Regiones",), paper=(("en una hoja con dobleces", "doblado"), ("en papel gastado", "gastado")),
         view=(("centrado en el polo norte", "polo norte"), ("como se vería desde el espacio", "globo")), points=("Incendios", "Meteoritos"),
         years=("con una línea de tiempo al pie",), other=(("cámbialo a {s}", None),)),
    dict(nelson=("un mapa con el estilo de John Nelson, por favor",), relief=(("como mapa de cuento de fantasía", "fantasia"), ("con el terreno a pura tinta", "plumilla")),
         paint=(("a la acuarela", "acuarela"), ("tipo boceto a lápiz", "boceto")), focus=(("con {p} elevado sobre lo demás", "elevado"), ("y todo gris menos {p}", "gris")),
         places=("Puebla",), areas=("Distritos",), paper=(("sobre papel viejo", "gastado"),), view=(("mirando al polo sur", "polo sur"),), points=("Tornados",),
         years=("y una gráfica de cada año abajo",), other=(("ahora en {s}", None),)),
)
FOREIGN = (("en", "make a map of {a} like the ones by John Nelson", "I'll draw the map in that style.", "john nelson"),
           ("pt", "faça um mapa de {a} em aquarela", "Faço o mapa em aquarela.", "acuarela"), ("fr", "fais une carte de {a} comme la Terre du Milieu", "Je dessine la carte.", "fantasia"))
NAMES = {"acuarela": "acuarela", "boceto": "boceto a lápiz", "plumilla": "plumilla", "fantasia": "estilo Tierra Media", "dramatico": "relieve dramático"}


def _past(ctx, title, **args):
    return (ctx, "haz un mapa bonito titulado «%s»" % title, [step(D, title=title, **args)],
            {"message": "Hice el mapa '%s' con estilo %s (carta horizontal, escala 1:2 000 000)." % (title, args.get("style", "claro")), "reply": OK[2]})


def _with(ctx, title):
    return ctx.replace("Layouts: ninguno", "Layouts:\n- layout '%s': 1 página(s), 279.4 x 215.9 mm, 0 guías" % title)


def reserved():
    import random
    rng = random.Random(23)
    ctx = project(rng, [("Departamentos", "dep", "Polygon", "NOMBRE:String"), ("Ciclones", "cic", "Point", "viento:Real, fecha:DateTime")], "EPSG:4326")
    seen, past = _with(ctx, "Región"), _past(ctx, "Región", style="claro")
    return [
        case("nelson", ctx, "Quisiera un mapa que parezca de John Nelson.", OK[1], step(D, style="john nelson")),
        case("relieve", ctx, "Dibújame esta zona como un mapa de Tolkien.", OK[0], step(D, style="fantasia")),
        case("filtro", ctx, "Departamentos en acuarela, listo para imprimir.", OK[1], step(D, layer="dep", style="acuarela")),
        case("resaltar", ctx, "Un mapa de Departamentos con Boyacá flotando sobre los demás.", OK[1], step(D, layer="dep", focus="Boyacá", focus_effect="elevado")),
        case("papel", ctx, "Mapa de Departamentos sobre un papel arrugado.", OK[1], step(D, layer="dep", texture="arrugado")),
        case("planeta", ctx, "Ciclones en un mapa centrado en el polo sur.", OK[1], step(D, layer="cic", view="polo sur")),
        case("tiempo", ctx, "Mapa de Ciclones: el círculo según viento, y al pie cuántos por año.", OK[1], step(D, layer="cic", size_by="viento", timeline="fecha")),
        case("cambio", seen, "Prefiero ese mapa a plumilla.", "Cambio el estilo del mapa.", step(E, style="plumilla"), history=past),
        case("ajuste", seen, "Quítale la textura al papel.", "Hago los cambios en el layout.", step(E, texture="no"), history=past),
        case("idioma", ctx, "Could you draw this as a watercolor map?", "I'll paint it as a watercolor.", step(D, style="acuarela"), lang="en")]


def examples(split, i, rng):
    w = WORDS[split]
    area, points, place = "%s %d" % (rng.choice(w["areas"]), i), "%s %d" % (rng.choice(w["points"]), i), rng.choice(w["places"])
    size = rng.choice(("magnitud", "intensidad", "viento", "hectareas"))
    when = rng.choice(("fecha", "FECHA_INI", "anio", "date"))
    ctx = project(rng, [(area, "ar%d" % i, "Polygon", "NOMGEO:String, total:Real"), (points, "pt%d" % i, "Point", "%s:Real, %s:String" % (size, when))])
    title = "%s %d" % (rng.choice(("Mapa de trabajo", "Zona de estudio", "Panorama")), i)
    seen, past = _with(ctx, title), _past(ctx, title, style=rng.choice(("claro", "atlas")))
    (relief, r_key), (paint, p_key), (focus, f_key) = rng.choice(w["relief"]), rng.choice(w["paint"]), rng.choice(w["focus"])
    (paper, t_key), (view, v_key) = rng.choice(w["paper"]), rng.choice(w["view"])
    new = rng.choice([k for k in NAMES])
    lang, foreign, reply, style = FOREIGN[(i + split) % 3]
    nelson = rng.choice(w["nelson"])
    tune = rng.choice(((focus.format(p=place), dict(focus=place, focus_effect=f_key)), ("ponlo " + paper, dict(texture=t_key)),
                       ("quita el lugar resaltado", dict(focus="no")), ("agrégale barras por año", dict(timeline="sí"))))
    return [
        case("nelson", ctx, cap(rng, nelson), rng.choice(OK), step(D, style="john nelson")),
        case("relieve", ctx, cap(rng, relief), OK[0], step(D, style=r_key)),
        case("filtro", ctx, cap(rng, "haz un mapa de %s %s" % (area, paint)), rng.choice(OK[1:]), step(D, layer="ar%d" % i, style=p_key)),
        case("resaltar", ctx, cap(rng, "un mapa de %s, %s" % (area, focus.format(p=place))), rng.choice(OK[1:]),
             step(D, layer="ar%d" % i, focus=place, focus_effect=f_key)),
        case("papel", ctx, cap(rng, "quiero %s %s" % (area, paper)), rng.choice(OK[1:]), step(D, layer="ar%d" % i, texture=t_key)),
        case("planeta", ctx, cap(rng, "haz un mapa de %s %s" % (points, view)), rng.choice(OK[1:]), step(D, layer="pt%d" % i, view=v_key)),
        case("tiempo", ctx, cap(rng, "mapa de %s con el tamaño según %s %s" % (points, size, rng.choice(w["years"]))), rng.choice(OK[1:]),
             step(D, layer="pt%d" % i, size_by=size, timeline=when)),
        case("cambio", seen, cap(rng, rng.choice(w["other"])[0].format(s=NAMES[new])), "Cambio el estilo del mapa.", step(E, style=new), history=past),
        case("ajuste", seen, cap(rng, tune[0]), "Hago los cambios en el layout.", step(E, **tune[1]), history=past),
        case("idioma", ctx, foreign.format(a=area), reply, step(D, layer="ar%d" % i, style=style), lang=lang)]
