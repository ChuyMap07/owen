"""Ejemplos de cambios entre fechas (2.62.0): Sentinel-2, dos mapas de clases, puntos para revisar y exactitud.

La idea que debe aprender: si las imágenes ya están abiertas es compare_periods; si Owen debe buscarlas, satellite_change; dos mapas de clases,
class_change. Siempre hacen falta dos fechas y una zona: lo que falte se pregunta.
"""
from ejemplos import cap, case, project, step

PREFIX = "cambios_"
TOPICS = ("vista", "capa", "carta", "estado", "tema", "opciones", "sin_fecha", "sin_zona", "clases", "abiertas", "puntos", "exactitud", "idioma")
T = "satellite_change"
OK = ("Busco dos imágenes de la misma época y comparo.", "Comparo las dos fechas con Sentinel-2.", "Busco imágenes despejadas y marco lo dudoso aparte.")
WHEN = "¿Qué dos fechas comparo? Por ejemplo, 2019 y 2024."
WHERE = "¿En qué zona? Puede ser esta vista, una capa de polígonos o la clave de una carta."
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre")
STATES = (("Colima", "Tlaxcala", "Morelos", "Querétaro"), ("Aguascalientes",), ("Nayarit",))

WORDS = (
    dict(ask=("¿qué cambió en {z} entre {a} y {b}?", "compara con satélite {z} de {a} a {b}", "detecta los cambios de {z} con Sentinel de {a} a {b}",
              "quiero ver con imágenes de satélite qué pasó en {z} entre {a} y {b}"),
         zones=("Zona de estudio", "Ejido", "Cuenca", "Límite municipal"), points=("crea {n} puntos para revisar los cambios", "pon {n} puntos por clase para comprobar el mapa de cambios"),
         exact=("calcula la exactitud del mapa de cambios", "¿qué tan exacto quedó el mapa de cambios?"),
         classes=("compara {x} con {y} y marca las zonas dudosas", "matriz de cambios entre {x} y {y}")),
    dict(ask=("revisa por satélite cómo se transformó {z} entre {a} y {b}",), zones=("Parque",), points=("necesito {n} puntos al azar en cada clase para validar los cambios",),
         exact=("saca la exactitud global con los puntos que revisé",), classes=("¿qué clases ganaron y perdieron entre {x} y {y}?",)),
    dict(ask=("usa imágenes satelitales para decirme qué es distinto en {z} de {a} a {b}",), zones=("Reserva",), points=("dame {n} sitios por clase para checar los cambios a ojo",),
         exact=("ya llené los puntos: ¿cuánto acierta el mapa?",), classes=("pasa de {x} a {y} y dime qué clase se volvió cuál",)),
)
SUBJECTS = ((("deforestación", "vegetacion"), ("vegetación perdida", "vegetacion"), ("construcciones nuevas", "construccion"), ("crecimiento urbano", "construccion"),
             ("cambios en el agua", "agua")), (("pérdida de vegetación", "vegetacion"), ("obra nueva", "construccion")), (("terrenos construidos", "construccion"), ("cuerpos de agua que cambiaron", "agua")))
FOREIGN = (("en", "what changed in this view between {a} and {b}? use satellite images", "I'll look for two clear Sentinel-2 images and compare them."),
           ("pt", "compare com satélite as mudanças nesta vista entre {a} e {b}", "Procuro duas imagens Sentinel-2 e comparo."),
           ("fr", "compare par satellite les changements de cette vue entre {a} et {b}", "Je cherche deux images Sentinel-2 et je compare."))


def reserved():
    import random
    rng = random.Random(7)
    ctx = project(rng, [("Rancho viejo", "pre", "Polygon", "")], "EPSG:32614")
    maps = project(rng, [("Suelo 2016", "s16", "raster", ""), ("Suelo 2022", "s22", "raster", "")], "EPSG:32614")
    photos = project(rng, [("Mosaico marzo", "mar", "raster", "4 bandas"), ("Mosaico octubre", "oct", "raster", "4 bandas")], "EPSG:32614")
    done = project(rng, [("Cambios Rancho viejo · 2018-03-02 → 2025-03-05", "cam", "raster", "")], "EPSG:32614")
    checked = project(rng, [("Cambios Rancho viejo · 2018-03-02 → 2025-03-05", "cam", "raster", ""),
                            ("Puntos para revisar Cambios Rancho viejo", "pts", "Point", "mapa:String, real:String")], "EPSG:32614")
    return [
        case("vista", ctx, "Aquí donde estoy viendo, ¿se nota desde el espacio algo distinto del 2018 al 2025?", OK[0], step(T, before="2018", after="2025", area="vista")),
        case("capa", ctx, "Con imágenes satelitales, ¿cómo cambió el Rancho viejo de marzo de 2018 a marzo de 2025?", OK[1], step(T, before="2018-03", after="2025-03", area="pre")),
        case("carta", ctx, "Cambios por satélite en la E14A39, 2020 contra 2024.", OK[2], step(T, before="2020", after="2024", codes=["E14A39"])),
        case("estado", ctx, "Compara todo Baja California Sur con Sentinel, 2019 y 2023.", OK[1], step(T, before="2019", after="2023", state="Baja California Sur")),
        case("tema", ctx, "¿Cuántas casas nuevas aparecieron en el Rancho viejo entre 2017 y 2024, visto por satélite?", OK[0],
             step(T, before="2017", after="2024", area="pre", topic="construccion")),
        case("opciones", ctx, "Cambios por satélite del Rancho viejo de 2019 a 2024, ignora lo menor a 2 hectáreas y no uses escenas con más de 10 % de nubes.", OK[2],
             step(T, before="2019", after="2024", area="pre", min_area_ha=2, max_cloud=10)),
        case("sin_fecha", ctx, "Dime por satélite qué cambió en el Rancho viejo.", WHEN), case("sin_zona", ctx, "Compara imágenes de satélite de 2018 y 2023.", WHERE),
        case("clases", maps, "Del Suelo 2016 al Suelo 2022, ¿qué se volvió qué?", "Comparo los dos mapas de clases.", step("class_change", before="s16", after="s22")),
        case("abiertas", photos, "Las imágenes ya están abiertas: compara el Mosaico marzo con el Mosaico octubre.", "Comparo las dos imágenes que ya están abiertas.",
             step("compare_periods", before="mar", after="oct", kind="imagenes")),
        case("puntos", done, "Quiero comprobar yo mismo el mapa, ponme 40 sitios por clase.", "Pongo puntos al azar en cada clase.", step("change_check_points", per_class=40)),
        case("exactitud", checked, "Listo, contesté todos los puntos. ¿Cómo salió?", "Calculo la exactitud con tus respuestas.", step("change_accuracy")),
        case("idioma", ctx, "Show me the satellite changes inside Rancho viejo from 2019 to 2023", "I'll compare two Sentinel-2 images.",
             step(T, before="2019", after="2023", area="pre"), lang="en")]


def examples(split, i, rng):
    w = WORDS[split]
    zone, zid = "%s %d" % (rng.choice(w["zones"]), i), "zo%d" % i
    ctx = project(rng, [(zone, zid, "Polygon", ""), ("Caminos %d" % i, "ca%d" % i, "LineString", "")])

    def dates():
        """(lo que se escribe, lo que recibe la herramienta) de cada fecha, la primera antes que la segunda."""
        a = rng.randint(2017, 2022)
        b = rng.randint(a + 1, 2026)
        if rng.random() < 0.6:
            return str(a), str(b), str(a), str(b)
        m = rng.randrange(12)
        return "%s de %d" % (MONTHS[m], a), "%s de %d" % (MONTHS[m], b), "%d-%02d" % (a, m + 1), "%d-%02d" % (b, m + 1)

    def ask(place, tail="", **args):
        a, b, before, after = dates()
        return cap(rng, rng.choice(w["ask"]).format(z=place, a=a, b=b)) + tail, step(T, before=before, after=after, **args)

    out = []
    text, plan = ask("esta vista", " Usa imágenes de satélite", area="vista")
    out.append(case("vista", ctx, text, rng.choice(OK), plan))
    text, plan = ask(zone, area=zid)
    out.append(case("capa", ctx, text if "sat" in text.lower() or "sentinel" in text.lower() else text + " Con Sentinel-2", rng.choice(OK), plan))
    code = "%s%d%s%d%d" % (rng.choice("DEFGH"), rng.randint(12, 15), rng.choice("ABCD"), rng.randint(1, 8), rng.randint(1, 9))
    text, plan = ask("la carta " + code, " Con satélite", codes=[code])
    out.append(case("carta", ctx, text, rng.choice(OK), plan))
    state = rng.choice(STATES[split])
    text, plan = ask("el estado de " + state, " Con satélite", state=state)
    out.append(case("estado", ctx, text, rng.choice(OK), plan))
    (what, key), (a, b, before, after) = rng.choice(SUBJECTS[split]), dates()
    where, area = rng.choice((("esta vista", "vista"), (zone, zid)))
    out.append(case("tema", ctx, cap(rng, rng.choice(("%s con imágenes de satélite en %s de %s a %s", "busca %s por satélite en %s entre %s y %s")) % (what, where, a, b)), rng.choice(OK),
                    step(T, before=before, after=after, area=area, topic=key)))
    ha, cloud = rng.choice((0.2, 1, 3, 5)), rng.choice((5, 15, 20, 30))
    text, plan = ask(zone, " Con satélite, manchas desde %s ha y máximo %d %% de nubes" % (ha, cloud), area=zid, min_area_ha=ha, max_cloud=cloud)
    out.append(case("opciones", ctx, text, rng.choice(OK), plan))
    out.append(case("sin_fecha", ctx, cap(rng, rng.choice((("detecta cambios con Sentinel en %s", "¿qué cambió en %s? Usa satélite"), ("cambios vistos por satélite en %s",),
                                                           ("mira por satélite si %s ha cambiado",))[split]) % zone), WHEN))
    a, b, _x, _y = dates()
    out.append(case("sin_zona", ctx, cap(rng, rng.choice((("compara imágenes de satélite de %s y %s", "cambios con Sentinel entre %s y %s"), ("busca diferencias por satélite, %s contra %s",),
                                                          ("quiero los cambios satelitales de %s a %s",))[split]) % (a, b)), WHERE))
    y1 = rng.randint(2000, 2015)
    y2 = y1 + rng.randint(2, 10)
    name = rng.choice(("Cobertura", "Uso del suelo", "Clases")) + " %d" % i
    x, y = "%s · %d" % (name, y1), "%s · %d" % (name, y2)
    maps = project(rng, [(x, "x%d" % i, "raster", ""), (y, "y%d" % i, "raster", "")])
    out.append(case("clases", maps, cap(rng, rng.choice(w["classes"]).format(x=x, y=y)), "Comparo los dos mapas de clases.", step("class_change", before="x%d" % i, after="y%d" % i)))
    x, y = "Imagen %d %d" % (i, y1), "Imagen %d %d" % (i, y2)
    photos = project(rng, [(x, "x%d" % i, "raster", "4 bandas"), (y, "y%d" % i, "raster", "4 bandas")])
    out.append(case("abiertas", photos, cap(rng, rng.choice((("compara las imágenes %s y %s que ya tengo abiertas", "compara dos imágenes que ya abrí: %s y %s"),
                                                            ("usa mis imágenes %s y %s para ver los cambios",), ("no bajes nada: compara %s contra %s",))[split]) % (x, y)),
                    "Comparo las dos imágenes que ya están abiertas.", step("compare_periods", before="x%d" % i, after="y%d" % i, kind="imagenes")))
    layer = "Cambios %s · %d-04-10 → %d-04-12" % (zone, y1 + 17, y2 + 17)
    done = project(rng, [(layer, "cam%d" % i, "raster", "")])
    n = rng.choice((10, 15, 20, 25, 30, 50, 60))
    out.append(case("puntos", done, cap(rng, rng.choice(w["points"]).format(n=n)), "Pongo puntos al azar en cada clase.", step("change_check_points", per_class=n)))
    checked = project(rng, [(layer, "cam%d" % i, "raster", ""), ("Puntos para revisar %s" % layer, "pts%d" % i, "Point", "mapa:String, real:String")])
    out.append(case("exactitud", checked, cap(rng, rng.choice(w["exact"])), "Calculo la exactitud con los puntos revisados.", step("change_accuracy")))
    lang, text, reply = FOREIGN[(i + split) % 3]
    a = rng.randint(2017, 2021)
    b = rng.randint(a + 1, 2026)
    out.append(case("idioma", ctx, text.format(a=a, b=b), reply, step(T, before=str(a), after=str(b), area="vista"), lang=lang))
    return out
