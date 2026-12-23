"""Ejemplos de los procedimientos (2.63.0): guardar lo que se acaba de hacer y repetirlo con otras capas, claves o valores.

La idea que debe aprender: el nombre y lo que necesita cada procedimiento están en el contexto; se pasan las capas en el orden en que las pide
y sólo los valores que la persona cambia. Un archivo ajeno primero se revisa; se importa cuando la persona ya vio qué hace.
"""
from ejemplos import cap, case, project, step

PREFIX = "procedimientos_"
TOPICS = ("guardar", "varias", "reemplazar", "sin_nombre", "lista", "explicar", "usar", "usar_valor", "usar_claves", "repetir", "exportar", "revisar", "importar",
          "borrar", "idioma")
R = "run_procedure"
OK = ("Uso ese procedimiento con lo que me diste.", "Repito los pasos guardados con esas capas.", "Va, aplico el procedimiento. Revisa los pasos antes de aceptar.")
NAME = "¿Con qué nombre lo guardo? Por ejemplo, «Zona de servicio»."

WORDS = (
    dict(names=("Zona de servicio", "Mapa de entrega", "Limpieza de predios", "Franja de protección", "Lámina base", "Cobertura por barrio"),
         save=("guarda los pasos como procedimiento «{p}»", "guarda lo que hiciste como un procedimiento llamado {p}", "graba estos pasos con el nombre {p}",
               "quiero repetir esto después: guárdalo como «{p}»"),
         use=("usa el procedimiento {p} con {c}", "aplica «{p}» a {c}", "repite {p} con {c}", "corre el procedimiento {p} sobre {c}"),
         about=("¿qué hace el procedimiento {p}?", "explícame {p} antes de usarlo", "¿qué necesita «{p}»?"),
         points=("Hospitales", "Escuelas", "Pozos", "Mercados"), areas=("Municipios", "Colonias", "Ejidos"), folders=("D:/Descargas", "C:/Trabajo")),
    dict(names=("Control de linderos", "Ficha rápida"), save=("deja guardado este flujo como «{p}»",), use=("haz {p} usando {c}",), about=("dime para qué sirve {p}",),
         points=("Tomas de agua", "Paraderos"), areas=("Sectores",), folders=("E:/Compartido",)),
    dict(names=("Entorno escolar", "Revisión de caminos"), save=("apréndete estos pasos, se llaman {p}",), use=("lo mismo de {p}, pero con {c}",), about=("¿en qué consiste {p}?",),
         points=("Bibliotecas", "Miradores"), areas=("Parroquias",), folders=("F:/Equipo",)),
)
FOREIGN = (("en", "run the procedure «{p}» with {c}", "I'll repeat those steps with that layer."), ("pt", "use o procedimento «{p}» com {c}", "Repito esses passos com essa camada."),
           ("fr", "utilise la procédure «{p}» avec {c}", "Je répète ces étapes avec cette couche."))


def _context(rng, layers, saved):
    return project(rng, layers, extra="Procedimientos guardados (run_procedure): " + "; ".join("«%s» (%s)" % x for x in saved))


def _made(ctx, lid, name, distance):
    """La petición que se acaba de hacer y que se quiere guardar."""
    return (ctx, "Haz un buffer de %d m a %s" % (distance, name), [step("buffer_layer", layer=lid, distance=distance)],
            {"message": "Capa creada: %s %d m" % (name, distance), "reply": "Creo el área de influencia."})


def reserved():
    import random
    rng = random.Random(9)
    layers = [("Albergues", "alb", "Point", "cupo:Integer"), ("Refugios temporales", "ref", "Point", "cupo:Integer"), ("Delegaciones", "del", "Polygon", "NOM:String")]
    ctx = _context(rng, layers, (("Alcance de albergues", "puntos, polígonos, distancia"), ("Carta lista", "claves"), ("Revisar cupo", "puntos")))
    path = "D:/Correo/pendientes de Luis.owen.json"
    return [
        case("guardar", ctx, "Me gustó cómo quedó. Que no se pierda la receta: ponle Alcance rápido.", "Guardo los pasos con ese nombre.",
             step("save_procedure", name="Alcance rápido"), history=_made(ctx, "alb", "Albergues", 800)),
        case("varias", ctx, "Junta mis 4 pedidos anteriores en un procedimiento que se llame Atención completa.", "Guardo esas cuatro peticiones juntas.",
             step("save_procedure", name="Atención completa", turns=4), history=_made(ctx, "alb", "Albergues", 800)),
        case("reemplazar", ctx, "Guárdalo encima de Alcance de albergues, el viejo ya no sirve.", "Reemplazo la versión anterior.",
             step("save_procedure", name="Alcance de albergues", replace=True), history=_made(ctx, "alb", "Albergues", 800)),
        case("sin_nombre", ctx, "Guarda estos pasos para la próxima.", NAME, history=_made(ctx, "alb", "Albergues", 800)),
        case("lista", ctx, "¿Qué recetas mías tienes guardadas?", "Te digo cuáles hay.", step("list_procedures")),
        case("explicar", ctx, "No me acuerdo qué hacía Revisar cupo.", "Te explico sus pasos.", step("describe_procedure", name="Revisar cupo")),
        case("usar", ctx, "Haz lo de Alcance de albergues, ahora con los Refugios temporales y las Delegaciones.", OK[0],
             step(R, name="Alcance de albergues", layers=["ref", "del"])),
        case("usar_valor", ctx, "Alcance de albergues otra vez, Albergues con Delegaciones, pero a 1200 metros.", OK[1],
             step(R, name="Alcance de albergues", layers=["alb", "del"], values={"distance": 1200})),
        case("usar_claves", ctx, "Déjame la Carta lista de la F13D18.", OK[2], step(R, name="Carta lista", codes=["F13D18"])),
        case("repetir", ctx, "Pásale Revisar cupo a los Albergues y también a los Refugios temporales.", OK[0], step(R, name="Revisar cupo", layers=["alb", "ref"])),
        case("exportar", ctx, "Le quiero mandar Carta lista a una compañera.", "La exporto a un archivo.", step("export_procedure", name="Carta lista")),
        case("revisar", ctx, "Luis me mandó este: %s" % path, "Primero reviso qué hace, sin guardarlo.", step("preview_procedure_file", path=path)),
        case("importar", ctx, "Se ve bien, agrégalo a los míos.", "Lo guardo.", step("import_procedure"),
             history=(ctx, "Importa el procedimiento «%s»" % path, [step("preview_procedure_file", path=path)],
                      {"message": "Revisé el archivo. Todavía no lo guardo.\nProcedimiento «Pendientes» de Luis.\n\nSi estás de acuerdo escribe «impórtalo».", "reply": "Reviso el archivo."})),
        case("borrar", ctx, "Ya no uso Revisar cupo, quítalo de la lista.", "Borro ese procedimiento; tus capas siguen igual.", step("delete_procedure", name="Revisar cupo")),
        case("idioma", ctx, "Do Revisar cupo again, this time on Refugios temporales", "I'll repeat those steps on that layer.",
             step(R, name="Revisar cupo", layers=["ref"]), lang="en")]


def examples(split, i, rng):
    w = WORDS[split]
    one, two = ("%s %d" % (x, i) for x in rng.sample(w["points"], 2))
    area = "%s %d" % (rng.choice(w["areas"]), i)
    ids = ["p%d" % i, "q%d" % i, "a%d" % i]
    layers = [(one, ids[0], "Point", ""), (two, ids[1], "Point", ""), (area, ids[2], "Polygon", "")]
    names = [n + rng.choice(("", " %d" % rng.randint(2, 9), " norte", " B")) for n in (rng.sample(w["names"], 2))]
    chart = rng.choice(("Carta lista", "Pendientes de la carta", "Relieve de la carta")) + " %d" % i
    saved = [(names[0], "puntos, polígonos, distancia"), (names[1], "puntos"), (chart, "claves")]
    rng.shuffle(saved)
    ctx = _context(rng, layers, saved)
    done = _made(ctx, ids[0], one, rng.choice((150, 200, 300, 400, 500)))
    say = lambda text_, **k: cap(rng, text_.format(**k))  # noqa: E731
    pick = lambda *options: rng.choice(options[split])  # noqa: E731
    fresh = "%s %s" % (rng.choice(w["names"]), rng.choice(("%d" % (i + 20), "sur %d" % i, "versión %d" % (i + 2))))
    n, metres = rng.randint(2, 6), rng.choice((250, 350, 600, 750, 900, 1500))
    code = "%s%d%s%d%d" % (rng.choice("DEFGH"), rng.randint(12, 15), rng.choice("ABCD"), rng.randint(1, 8), rng.randint(1, 9))
    path = "%s/%s %d.owen.json" % (rng.choice(w["folders"]), rng.choice(("mapa", "pasos", "receta")), i)
    chosen, lid = rng.choice(((one, ids[0]), (two, ids[1])))
    lang, text, reply = FOREIGN[(i + split) % 3]
    return [
        case("guardar", ctx, say(rng.choice(w["save"]), p=fresh), "Guardo los pasos con ese nombre.", step("save_procedure", name=fresh), history=done),
        case("varias", ctx, say(pick(("guarda las últimas {n} peticiones como procedimiento «{p}»", "junta las últimas {n} peticiones en el procedimiento {p}"),
                                     ("haz un procedimiento {p} con mis {n} peticiones anteriores",), ("lo de mis {n} peticiones pasadas guárdalo como {p}",)), n=n, p=fresh),
             "Guardo esas peticiones juntas.", step("save_procedure", name=fresh, turns=n), history=done),
        case("reemplazar", ctx, say(rng.choice(w["save"]) + pick((" y reemplaza el anterior", " sustituyendo el que ya existe"), (", encima del que ya está",), ("; borra la versión vieja",)), p=names[1]),
             "Reemplazo la versión anterior.", step("save_procedure", name=names[1], replace=True), history=done),
        case("sin_nombre", ctx, say(pick(("guarda esto como procedimiento", "guarda los pasos para usarlos otra vez", "quiero guardar este procedimiento"), ("graba lo que acabas de hacer",),
                                         ("que se quede grabado lo que hicimos",))), NAME, history=done),
        case("lista", ctx, say(pick(("mis procedimientos", "¿qué procedimientos tengo?", "lista mis procedimientos guardados"), ("enséñame los procedimientos",), ("¿cuáles procedimientos puedo usar?",))),
             "Te digo cuáles hay.", step("list_procedures")),
        case("explicar", ctx, say(rng.choice(w["about"]), p=names[0]), "Te explico sus pasos.", step("describe_procedure", name=names[0])),
        case("usar", ctx, say(rng.choice(w["use"]), p=names[0], c="%s y %s" % (chosen, area)), rng.choice(OK), step(R, name=names[0], layers=[lid, ids[2]])),
        case("usar_valor", ctx, say(rng.choice(w["use"]) + rng.choice((", distancia %d", " a %d metros", " con distancia de %d")) % metres, p=names[0], c="%s y %s" % (chosen, area)), rng.choice(OK),
             step(R, name=names[0], layers=[lid, ids[2]], values={"distance": metres})),
        case("usar_claves", ctx, say(rng.choice(w["use"]), p=chart, c="la " + code), rng.choice(OK), step(R, name=chart, codes=[code])),
        case("repetir", ctx, say(rng.choice(w["use"]), p=names[1], c="%s y %s" % (one, two)), "Lo repito con cada una de las dos capas.", step(R, name=names[1], layers=ids[:2])),
        case("exportar", ctx, say(pick(("exporta el procedimiento {p}", "quiero compartir el procedimiento {p}"), ("pasa {p} a un archivo",), ("saca {p} para mandarlo por correo",)), p=names[0]),
             "Lo exporto a un archivo sin rutas de tu equipo.", step("export_procedure", name=names[0])),
        case("revisar", ctx, say(pick(("importa el procedimiento «{f}»", "agrega a mis procedimientos el archivo {f}"), ("trae este procedimiento: {f}",), ("¿puedo usar el procedimiento de {f}?",)), f=path),
             "Primero reviso qué hace, sin guardarlo.", step("preview_procedure_file", path=path)),
        case("importar", ctx, say(pick(("impórtalo", "sí, impórtalo", "de acuerdo, guárdalo"), ("está bien, importa el archivo",), ("adelante, quédate con él",))), "Lo guardo.", step("import_procedure"),
             history=(ctx, "Importa el procedimiento «%s»" % path, [step("preview_procedure_file", path=path)],
                      {"message": "Revisé el archivo. Todavía no lo guardo.\nProcedimiento «%s».\n\nSi estás de acuerdo escribe «impórtalo»." % fresh, "reply": "Reviso el archivo."})),
        case("borrar", ctx, say(pick(("borra el procedimiento {p}", "elimina «{p}» de mis procedimientos"), ("deshazte del procedimiento {p}",), ("ya no quiero el procedimiento {p}",)), p=names[1]),
             "Borro ese procedimiento; tus capas siguen igual.", step("delete_procedure", name=names[1])),
        case("idioma", ctx, text.format(p=names[1], c=chosen), reply, step(R, name=names[1], layers=[lid]), lang=lang)]
