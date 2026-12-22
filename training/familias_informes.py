"""Ejemplos de los informes rastreables (2.61.0): hacerlos, revisar sus cifras, rehacerlos y consultar la bitácora.

La idea que debe aprender: pasar sólo lo que la persona dictó. Si falta el objetivo, el autor o las conclusiones, el informe los marca como
pendientes; el modelo nunca los inventa. «¿Cómo se hizo esta capa?» es la bitácora, no un informe nuevo.
"""
from ejemplos import cap, case, project, step

PREFIX = "informes_"
TOPICS = ("completo", "titulo", "capa", "dictado", "campo", "sin_inventar", "cifras", "actualizar", "origen", "bitacora", "borrar", "idioma")
W = "write_report"
OK = ("Preparo el informe con lo que hay en el proyecto.", "Mido las capas y armo el informe.", "Hago el informe; lo que falte queda como pendiente.")
NO = "Preparo el informe. Las conclusiones quedan como pendientes, porque no las invento: dímelas y las agrego."

WORDS = (
    dict(make=("haz un informe", "hazme un informe técnico", "necesito un reporte técnico", "genera el informe", "prepara un informe"),
         of=(" de este proyecto", " del proyecto", " con lo que hay en el mapa"), titles=("Ríos de %s", "Diagnóstico de %s", "Cobertura vegetal de %s", "Equipamiento de %s"),
         places=("Tula", "Jaumave", "Valle Hermoso", "la cuenca alta", "Comondú", "Pisco"), people=("Ana Ríos", "Jesús Mora", "Equipo de catastro", "L. Peña"),
         layers=(("Municipios", "Polygon", "NOMGEO"), ("Ríos", "LineString", "condicion"), ("Parcelas", "Polygon", "cultivo"), ("Escuelas", "Point", "nivel")),
         goals=("conocer el estado de los caminos", "ubicar las zonas sin servicio", "medir la superficie de cada cultivo"),
         ends=("faltan escuelas en el norte", "hay tres tramos críticos", "el riego se concentra en el valle")),
    dict(make=("arma un reporte", "redacta el informe técnico"), of=(" de mi trabajo en QGIS",), titles=("Inventario de %s",), places=("Batopilas", "Chone"),
         people=("Brigada Norte",), layers=(("Predios", "Polygon", "uso"), ("Pozos", "Point", "estado")), goals=("revisar los linderos",), ends=("la mitad de los pozos está seca",)),
    dict(make=("documenta en un informe", "quiero entregar un informe"), of=(" de lo que hicimos aquí",), titles=("Memoria técnica de %s",), places=("Xilitla", "Tarija"),
         people=("Marta Solís",), layers=(("Rodales", "Polygon", "especie"), ("Brechas", "LineString", "ancho")), goals=("planear las brechas cortafuego",),
         ends=("las brechas no cubren el sur",)),
)
FORMATS = ((" en Word", "word"), (" en PDF", "pdf"), (" en Word y PDF", "ambos"))
FOREIGN = (("en", "write a technical report of this project titled \"%s\"", "I'll measure the layers and build the report."),
           ("pt", "faça um relatório técnico do projeto com o título \"%s\"", "Vou medir as camadas e montar o relatório."),
           ("fr", "fais un rapport technique du projet intitulé « %s »", "Je mesure les couches et je prépare le rapport."))


def reserved():
    import random
    ctx = project(random.Random(5), [("Manglares", "man", "Polygon", "especie:String, sup:Real"), ("Canales", "can", "LineString", "")], "EPSG:32616")
    return [
        case("completo", ctx, "Ya acabé: pásame todo a un documento técnico.", OK[0], step(W)),
        case("titulo", ctx, "Documento técnico en Word, se llama Manglares de Celestún y lo firma Rosa Uc.", OK[1],
             step(W, title="Manglares de Celestún", author="Rosa Uc", format="word")),
        case("capa", ctx, "Un reporte que mida nada más los canales, en PDF.", OK[1], step(W, layers=["Canales"], format="pdf")),
        case("dictado", ctx, "Informe con este objetivo: calcular el manglar perdido. Y concluye que el canal viejo está azolvado.", OK[2],
             step(W, objective="calcular el manglar perdido", conclusions="el canal viejo está azolvado")),
        case("campo", ctx, "En el informe desglosa los Manglares por especie.", OK[1], step(W, layers=["Manglares"], field="especie")),
        case("sin_inventar", ctx, "Haz el informe y ponle tú las conclusiones que se te ocurran.", NO, step(W)),
        case("cifras", ctx, "Cambié los polígonos ayer, ¿los números del informe todavía cuadran?", "Vuelvo a medir y comparo.", step("check_report")),
        case("actualizar", ctx, "Rehaz el último informe con las capas como están hoy.", "Rehago el informe con los datos de ahora.", step(W, update=True)),
        case("origen", ctx, "¿De dónde salió la capa Canales? No recuerdo cómo la hice.", "Busco su origen en la bitácora.", step("work_log", layer="Canales")),
        case("bitacora", ctx, "Dame el historial de operaciones que llevas en este proyecto.", "Reviso la bitácora.", step("work_log")),
        case("borrar", ctx, "Vacía el registro de operaciones de este proyecto.", "Borro la bitácora; tus capas no se tocan.", step("clear_work_log")),
        case("idioma", ctx, "How did I create the layer Manglares?", "I'll check the work log.", step("work_log", layer="Manglares"), lang="en")]


def examples(split, i, rng):
    w = WORDS[split]
    place = "%s %d" % (rng.choice(w["places"]), i)
    (a, ka, fa), (b, kb, fb) = rng.sample(w["layers"], 2)
    a, b = "%s de %s" % (a, place), "%s de %s" % (b, place)
    ctx = project(rng, [(a, "a%d" % i, ka, "fid:Integer64, %s:String" % fa), (b, "b%d" % i, kb, "fid:Integer64, %s:String" % fb)])
    make = lambda: cap(rng, rng.choice(w["make"]))  # noqa: E731
    title, who = rng.choice(w["titles"]) % place, rng.choice(w["people"])
    words, fmt = rng.choice(FORMATS)
    goal, end = rng.choice(w["goals"]) + " en " + place, rng.choice(w["ends"])
    pick = lambda *options: cap(rng, rng.choice(options[split]))  # noqa: E731
    words2, fmt2 = rng.choice(FORMATS + (("", None),) * 2)
    lang, text, reply = FOREIGN[(i + split) % 3]
    return [
        case("completo", ctx, make() + rng.choice(w["of"]) + words2, rng.choice(OK), step(W, format=fmt2)),
        case("titulo", ctx, make() + words + rng.choice((" titulado «%s», autor %s", " con el título «%s» elaborado por %s", " que se llame «%s» y lo firme %s")) % (title, who),
             rng.choice(OK), step(W, title=title, author=who, format=fmt)),
        case("capa", ctx, make() + rng.choice((" sólo de la capa %s", " que mida únicamente %s", " de %s")) % a + words2, rng.choice(OK), step(W, layers=[a], format=fmt2)),
        case("dictado", ctx, make() + rng.choice((" con objetivo: %s; conclusiones: %s", ". El objetivo es %s. La conclusión es que %s")) % (goal, end), rng.choice(OK),
             step(W, objective=goal, conclusions=end)),
        case("campo", ctx, make() + rng.choice((" de %s desglosado por %s", " de %s con sus clases según %s")) % (b, fb), rng.choice(OK), step(W, layers=[b], field=fb)),
        case("sin_inventar", ctx, make() + rng.choice(((" e inventa las conclusiones", " y escribe tú unas conclusiones bonitas"), (" y pon conclusiones de relleno",),
                                                       (" con las conclusiones que quieras",))[split]) + words2, NO, step(W, format=fmt2)),
        case("cifras", ctx, pick(("revisa las cifras del informe", "¿siguen bien las cifras del informe?", "comprueba que los números del informe coincidan con las capas"),
                                 ("verifica si el informe sigue vigente",), ("¿el informe todavía dice lo mismo que las capas?",)), "Vuelvo a medir y comparo.", step("check_report")),
        case("actualizar", ctx, pick(("actualiza el informe", "vuelve a hacer el informe con los datos de ahora", "pon al día el último reporte"), ("refresca el informe",),
                                     ("el informe quedó viejo, hazlo otra vez",)), "Rehago el informe con los datos de ahora.", step(W, update=True)),
        case("origen", ctx, pick(("¿cómo se obtuvo la capa %s?", "¿cómo hice %s?", "explica con qué pasos salió %s"), ("dime el origen de %s",), ("¿qué operaciones dieron %s?",)) % b,
             "Busco su origen en la bitácora.", step("work_log", layer=b)),
        case("bitacora", ctx, pick(("¿qué has hecho en este proyecto?", "muestra la bitácora", "lista las operaciones que hiciste aquí"), ("enséñame el registro de pasos",),
                                   ("¿qué llevamos hecho hasta ahora en el proyecto?",)), "Reviso la bitácora.", step("work_log")),
        case("borrar", ctx, pick(("borra la bitácora", "limpia la bitácora de este proyecto"), ("elimina el registro de operaciones",), ("deja en blanco la bitácora",)),
             "Borro la bitácora; tus capas no se tocan.", step("clear_work_log")),
        case("idioma", ctx, text % title, reply, step(W, title=title), lang=lang)]
