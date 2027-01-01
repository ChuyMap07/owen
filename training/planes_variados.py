"""Práctica de v16 con redacciones independientes para entrenamiento, validación y prueba."""
import random

from ejemplos import case, layer_id, project, step
from familias_cadenas import Plan
from familias_planes import PREFIX, TOPICS as PREVIOUS, reserved as previous_reserved
from familias_revision import failed

DESCRIBE = True
TOPICS = PREVIOUS + ("excluir", "agrupar", "seleccion", "corregir")

# Línea, límite, polígonos que se analizan, categoría, cantidad y división del límite.
PROJECTS = (
    (("Brechas", "Perímetro", "Rodales", "especie", "arboles", "sector"),
     ("Acequias", "Distrito", "Parcelas", "cultivo", "plantas", "zona"),
     ("Caminos", "Parque", "Predios", "uso", "locales", "region"),
     ("Vías", "Polígono urbano", "Manzanas", "clase", "viviendas", "barrio")),
    (("Andadores", "Barrio", "Plazas", "material", "bancas", "cuadra"),),
    (("Ciclovías", "Reserva", "Fincas", "sistema", "pozos", "comunidad"),),
)


def examples(split, i, rng):
    line, zone, lots, field, num, area = rng.choice(PROJECTS[split])
    line, zone, lots = [f"{name} {i}" for name in (line, zone, lots)]
    r, z, a = [layer_id(rng, name) for name in (line, zone, lots)]
    layers = [(line, r, "LineString", ""), (zone, z, "Polygon", f"{area}:String"),
              (lots, a, "Polygon", f"{field}:String, {num}:Integer")]
    rng.shuffle(layers)
    ctx = project(rng, layers, rng.choice(("EPSG:32613", "EPSG:32614", "EPSG:32615")))
    m, n = rng.randint(5, 600), rng.randint(2, 80)
    band = rng.choice(("franja", "zona de influencia", "banda", "área de influencia"))
    expr = f'"{num}" > {n}'

    def task(topic, first, second, validation, test, plan):
        # Recorrer el producto de las dos listas antes de repetir parejas.
        if split == 0:
            start = first[i % len(first)]
            end = second[(i // len(first)) % len(second)]
            prefix = rng.choice(("", "Luego ", "Después ", "A continuación "))
            if prefix and not end.startswith("¿"):
                end = prefix + end[:1].lower() + end[1:]
            text = start + (" " if start.endswith("?") else ". ") + end
        else:
            text = validation if split == 1 else test
        if isinstance(plan, str):
            return case(topic, ctx, text, plan)
        return case(topic, ctx, text, plan.reply(), *plan.steps)

    p = Plan()
    out = p.add("creo la franja", "buffer_layer", layer=r, distance=m, unit="m")
    p.add("limito el resultado", "clip_layer", layer=out, mask=z)
    yield task("limite",
               [f"Haz un buffer de {m} m de {line}", f"Necesito una {band} de {m} metros alrededor de {line}",
                f"Dale a todo {line} un margen de {m} m", f"Expande {line} {m} m a cada lado"],
               [f"Recorta el resultado con {zone}.", f"Que la {band} termine en el borde de {zone}.",
                f"Del buffer conserva únicamente lo que cae en {zone}.", f"No dejes nada de la {band} fuera de {zone}.",
                f"Usa {zone} como máscara del buffer."],
               f"Trunca en {zone} el buffer de {m} metros ya calculado sobre todo {line}.",
               f"El producto final debe caber en {zone}. Obtenlo cortando un buffer de {line} de {m} m.", p)

    p = Plan()
    out = p.add("recorto la red", "clip_layer", layer=r, mask=z)
    p.add("ensacho los tramos", "buffer_layer", layer=out, distance=m, unit="m")
    yield task("origen",
               [f"Empieza recortando {line} por {zone}", f"Separa los tramos de {line} dentro de {zone}",
                f"De {line} me interesa sólo el tramo interior de {zone}", f"Usa {zone} para cortar {line}"],
               [f"Haz un buffer de {m} m del recorte.", f"Rodea esos tramos con una {band} de {m} metros.",
                f"Dales un margen de {m} m a los segmentos resultantes.", f"Calcula la {band} de {m} m sobre las líneas recortadas.",
                f"Extiende el resultado {m} m hacia ambos lados."],
               f"El buffer de {m} m se aplica a las líneas de {line} previamente cortadas al borde de {zone}.",
               f"Antes de ampliar {line} en {m} metros por lado, elimina los tramos exteriores a {zone}.", p)

    cut = [f"Recorta {lots} con {zone}", f"Limita {lots} al interior de {zone}",
           f"Corta {lots} al borde de {zone}", f"Usa {zone} de máscara sobre {lots}"]
    paint = [f"Pinta el resultado por {field}.", f"Clasifica la salida según {field}.",
             f"Asigna un color por cada valor de {field} en la capa obtenida.", f"Colorea la capa nueva por {field}.",
             f"Simboliza por categorías de {field} lo que salió."]
    p = Plan()
    out = p.add("hago el recorte", "clip_layer", layer=a, mask=z)
    p.add("clasifico", "set_style", layer=out, kind="categorized", field=field)
    p.add("verifico el recorte", "verify_result", layer=out)
    yield task("comprobar", cut, [s + " Al final comprueba extensión y geometrías del recorte." for s in paint],
               f"Quiero {lots} dentro de {zone} con colores por {field} y una revisión geométrica final de la salida.",
               f"Entrega el recorte de {lots} al contorno de {zone}, simbolizado por {field} y después verificado.", p)

    p = Plan()
    p.add("mido las líneas", "measure_features", layer=r)
    p.add("cuento las entidades", "count_features", layer=a)
    yield task("independiente",
               [f"Mide la longitud de {line}", f"¿Cuántos kilómetros suma {line}?", f"Dame el largo total de {line}",
                f"Calcula cuánto mide la red de {line}"],
               [f"Aparte cuenta los registros de {lots}.", f"También quiero el número de polígonos de {lots}.",
                f"En {lots}, ¿cuántas filas hay?", f"Cuenta además las entidades originales de {lots}.",
                f"El otro dato que necesito es el conteo de {lots}."],
               f"Dos totales por separado, kilómetros en {line} y filas en {lots}.",
               f"Para mi ficha anota primero la longitud conjunta de {line} y en otro renglón el tamaño de la tabla de {lots} en filas.", p)

    yield task("distancia",
               [f"Necesito una {band} alrededor de {line}", f"Haz un buffer para {line}",
                f"Dale un margen a {line}", f"Expande {line} a ambos lados"],
               [f"Corta la salida con {zone}.", f"Quiero el buffer dentro de {zone}.", f"Que respete el perímetro de {zone}.",
                f"El límite del resultado es {zone}.", f"Del resultado deja la porción interior de {zone}."],
               f"¿Me dejas dentro de {zone} un área de influencia en torno a {line}?",
               f"Ajusta al contorno de {zone} el corredor que debes generar a partir de {line}.",
               "¿Qué distancia y unidad uso para el buffer?")

    p = Plan()
    out = p.add("quito el área cubierta", "difference_layers", layer=a, overlay=z)
    p.add("calculo las hectáreas", "polygon_areas", layer=out, units="ha")
    p.add("verifico la salida", "verify_result", layer=out)
    yield task("excluir",
               [f"Resta {zone} de {lots}", f"Deja de {lots} sólo lo exterior a {zone}",
                f"Descuenta de {lots} la parte cubierta por {zone}", f"Quita a {lots} la superficie que ocupa {zone}"],
               ["Mide en hectáreas cada resto y comprueba la salida.", "Agrega las ha a cada pieza y verifica la capa.",
                "Calcula superficies individuales en ha y revisa las geometrías obtenidas.",
                "Pon el área en ha a cada polígono restante y verifica el resultado.",
                "Tras calcular las hectáreas por entidad, revisa la extensión y las geometrías."],
               f"Verifica la diferencia de {lots} menos {zone} después de medir en ha cada polígono de salida.",
               f"Para cada parte de {lots} que no cubra {zone}, agrega su superficie en ha. Termina con una revisión geométrica.", p)

    p = Plan()
    out = p.add("intersecto", "intersect_layers", layer=a, overlay=z)
    p.add("calculo las áreas", "polygon_areas", layer=out, units="ha")
    p.add("sumo por división", "summarize_by_field", layer=out, group_field=area, value_field="area_ha", stat="suma")
    yield task("agrupar",
               [f"Intersecta {lots} con {zone}", f"Cruza {lots} con {zone} conservando atributos de ambas",
                f"Parte {lots} por {zone} con los campos de las dos capas", f"Obtén la intersección de {lots} y {zone}"],
               [f"Mide en ha los trozos y suma por {area}.", f"Agrega las hectáreas por pieza y acumúlalas por {area}.",
                f"Calcula el área en ha de cada parte y totaliza por {area}.", f"Tras medir cada polígono en ha dame el total por {area}.",
                f"Quiero el campo de hectáreas y una suma para cada {area}."],
               f"Para sumar hectáreas por {area}, intersecta {lots} con {zone} y calcula la superficie de cada fragmento.",
               f"La tabla final debe mostrar ha totales por {area}. Sácala de las áreas que calcules al cruzar {lots} y {zone}.", p)

    p = Plan()
    out = p.add("extraigo los registros", "extract_to_new_layer", layer=a, expression=expr)
    out = p.add("recorto", "clip_layer", layer=out, mask=z)
    p.add("clasifico el recorte", "set_style", layer=out, kind="categorized", field=field)
    yield task("seleccion",
               [f"De {lots} copia a otra capa lo que pase de {n} en {num}",
                f"Separa en una capa nueva las filas de {lots} con más de {n} {num}",
                f"Crea una capa a partir de {lots} donde {num} supere {n}",
                f"Extrae de {lots} los polígonos con {num} mayor que {n}"],
               [f"Recorta esa capa con {zone}. " + s for s in paint],
               f"Quiero por {field} el recorte con {zone} de la capa que extraigas de {lots} para {num} superior a {n}.",
               f"De {lots} genera una capa cuando {num} exceda {n}. El borde lo pone {zone} y los colores los determina {field}.", p)

    p = Plan()
    out = p.add("corrijo la capa", "clip_layer", layer=a, mask=z)
    p.add("compruebo el recorte", "verify_result", layer=out)
    retry = task("corregir", cut,
                 ["Verifica el recorte.", "Comprueba las geometrías obtenidas.", "Revisa la extensión y geometrías de la salida.",
                  "Confirma que la capa nueva tenga geometrías válidas.", "Pon a prueba la geometría del resultado."],
                 f"Quiero verificado el resultado de limitar {lots} a {zone}.",
                 f"Me hace falta una comprobación geométrica tras el corte de {lots} por {zone}.", p)
    yield failed(retry, step("clip_layer", layer=a + "_anterior", mask=z), "No existe la capa de entrada con ese identificador.")


def reserved():
    # Se conserva la referencia de v15 y se agregan tareas escritas aparte de las plantillas.
    ctx = project(random.Random(16), [("Jardines", "j", "Polygon", "riego:String, bancos:Integer"),
                                     ("Recintos", "r", "Polygon", "sala:String")], "EPSG:32614")
    out = "{paso-1.1}"
    clip = step("clip_layer", layer="j", mask="r")
    ha = step("polygon_areas", layer=out, units="ha")
    verify = step("verify_result", layer="{paso-2.1}")
    return previous_reserved() + [
        case("excluir", ctx, "En Jardines me quedo con el exterior de Recintos. Añade hectáreas por pieza y comprueba la capa resultante.",
             "Resto, mido y verifico.", step("difference_layers", layer="j", overlay="r"), ha, verify),
        case("agrupar", ctx, "¿Qué superficie de Jardines corresponde a cada sala? Intersecta con Recintos, añade las ha y dame las sumas.",
             "Cruzo, mido y sumo.", step("intersect_layers", layer="j", overlay="r"), ha,
             step("summarize_by_field", layer="{paso-2.1}", group_field="sala", value_field="area_ha", stat="suma")),
        case("seleccion", ctx, "Aparta en otra capa los Jardines de más de 12 bancos. Ajústala a Recintos y distingue el riego por colores.",
             "Extraigo, corto y coloreo.", step("extract_to_new_layer", layer="j", expression='"bancos" > 12'),
             step("clip_layer", layer=out, mask="r"), step("set_style", layer=out, kind="categorized", field="riego")),
        failed(case("corregir", ctx, "Corta Jardines al contorno de Recintos y asegúrate de que el resultado sea válido.",
                    "Corrijo el identificador y verifico.", clip, step("verify_result", layer=out)),
               step("clip_layer", layer="j_2021", mask="r"), "No se encontró esa capa."),
    ]
