"""Peticiones parecidas sobre un mismo proyecto que requieren herramientas o salidas distintas."""
import random

from ejemplos import case, layer_id, project, step
from familias_cadenas import Plan

PREFIX = "decisiones_"
TOPICS = ("contar", "seleccionar", "extraer", "frecuencia", "suma", "aclarar",
          "dentro", "fuera", "cruzar", "filtrar")
DESCRIBE = True

# Dos capas con los mismos campos. Cuando se omite el nombre, no basta con el orden del panel.
PROJECTS = (
    (("Huertos", "Fincas", "árboles", "variedad", "Distrito", "sector"),
     ("Colonias", "Localidades", "viviendas", "zona", "Municipio", "delegacion"),
     ("Potreros", "Ranchos", "cabezas", "raza", "Reserva", "region"),
     ("Manzanas", "Barrios", "negocios", "tipo", "Área urbana", "subzona")),
    (("Lotes", "Predios", "plantas", "cultivo", "Ejido", "tramo"),),
    (("Zonas de reparto", "Áreas de venta", "pedidos", "turno", "Cobertura", "sucursal"),),
)


def examples(split, i, rng):
    a, b, number, group, zone, region = rng.choice(PROJECTS[split])
    a, b, zone = (f"{name} {i}" for name in (a, b, zone))
    if rng.randrange(2):
        a, b = b, a
    x, y, z = (layer_id(rng, name) for name in (a, b, zone))
    fields = f"{number}:Integer, {group}:String"
    layers = [(a, x, "Polygon", fields), (b, y, "Polygon", fields), (zone, z, "Polygon", f"{region}:String")]
    rng.shuffle(layers)
    ctx = project(rng, layers, rng.choice(("EPSG:32613", "EPSG:32614")))
    n = rng.randint(4, 98)
    op, words = rng.choice(((">", ("más de", "por encima de", "mayor que")),
                            ("<", ("menos de", "por debajo de", "menor que")),
                            (">=", ("al menos", "a partir de", "mayor o igual que")),
                            ("<=", ("como máximo", "hasta", "menor o igual que"))))
    cond = f"{words[split]} {n} {number}" if split == 0 else f"{number} {words[split]} {n}"
    expr = f'"{number}" {op} {n}'
    intro = rng.choice((("En", "Para", "De la capa"), ("Trabajando con",), ("Respecto a",))[split])
    start = f"{intro} {a}, "
    then = rng.choice(((" y después ", ". Luego ", " y "), (", a continuación ",), (". Sobre el resultado ",))[split])

    def task(topic, phrases, p):
        return case(topic, ctx, start + phrases[split], p.reply(), *p.steps)

    p = Plan()
    p.add("cuento las entidades que cumplen la condición", "count_features", layer=x, expression=expr)
    yield task("contar", (f"¿cuántos registros hay con {cond}?", f"cuenta las filas con {cond}.",
                          f"sólo quiero la cifra de registros con {cond}."), p)
    p = Plan()
    p.add("selecciono los registros", "select_features", layer=x, expression=expr)
    yield task("seleccionar", (f"selecciona los registros con {cond}.", f"marca las filas con {cond}.",
                               f"deja seleccionadas las entidades con {cond}."), p)
    p = Plan()
    out = p.add("creo una capa con las coincidencias", "extract_to_new_layer", layer=x, expression=expr)
    p.add(f"la pinto por {group}", "set_style", layer=out, kind="categorized", field=group)
    style = (f"pinta por {group}", f"colorea por {group}", f"asigna un color a cada {group}")[split]
    yield task("extraer", (f"crea otra capa con los registros con {cond}{then}{style}.",
                           f"separa en una capa las filas con {cond}{then}{style}.",
                           f"copia a otra capa lo que tenga {cond}{then}{style}."), p)
    p = Plan()
    p.add(f"cuento los registros por {group}", "summarize_by_field", layer=x, group_field=group)
    yield task("frecuencia", (f"dime cuántas filas hay por {group}.", f"cuenta los registros de cada {group}.",
                              f"¿qué frecuencia tiene cada valor de {group}?"), p)
    p = Plan()
    p.add(f"sumo {number} por {group}", "summarize_by_field", layer=x, group_field=group, value_field=number, stat="suma")
    yield task("suma", (f"suma {number} por {group}.",
                        f"totaliza {number} para cada {group}.", f"¿cuánto suma el campo {number} agrupado por {group}?"), p)
    yield case("aclarar", ctx, (f"¿Cuántos registros hay con {cond}?", f"Cuenta las filas con {cond}.",
                                f"Sólo quiero la cifra de registros con {cond}.")[split],
               f"¿En qué capa hago el conteo, {a} o {b}?")

    area = ("agrega las hectáreas por polígono", "mide cada pieza en ha", "calcula la superficie individual en hectáreas")[split]
    for topic, tool, mask, said, phrases in (
        ("dentro", "clip_layer", "mask", "recorto",
         (f"conserva la parte dentro de {zone}", f"recorta al borde de {zone}", f"limita la geometría al interior de {zone}")),
        ("fuera", "difference_layers", "overlay", "resto la zona",
         (f"conserva la parte fuera de {zone}", f"quita el área que cubre {zone}", f"excluye el interior de {zone}")),
    ):
        p = Plan()
        cut = p.add(said, tool, layer=x, **{mask: z})
        p.add("calculo las hectáreas", "polygon_areas", layer=cut, units="ha")
        yield task(topic, [phrase + then + area + "." for phrase in phrases], p)
    p = Plan()
    cut = p.add("intersecto las dos capas", "intersect_layers", layer=x, overlay=z)
    p.add("calculo las hectáreas", "polygon_areas", layer=cut, units="ha")
    p.add(f"las sumo por {region}", "summarize_by_field", layer=cut, group_field=region, value_field="area_ha", stat="suma")
    yield task("cruzar", (f"cruza con {zone} conservando los campos de ambas capas{then}{area} y suma por {region}.",
                          f"intersecta con {zone}{then}{area} y suma las hectáreas de cada {region}.",
                          f"incluye los atributos de {zone} en la parte común{then}{area} y dame el total por {region}."), p)
    p = Plan()
    sub = p.add("extraigo los registros", "extract_to_new_layer", layer=x, expression=expr)
    cut = p.add("recorto la nueva capa", "clip_layer", layer=sub, mask=z)
    p.add(f"clasifico el recorte por {group}", "set_style", layer=cut, kind="categorized", field=group)
    yield task("filtrar", (f"separa en otra capa los registros con {cond}, recorta con {zone}{then}{style}.",
                           f"extrae las filas con {cond}, córtalas al límite de {zone}{then}{style}.",
                           f"copia las entidades con {cond} a una capa, limítala a {zone}{then}{style}."), p)


def reserved():
    fields = "camas:Integer, servicio:String"
    ctx = project(random.Random(741), [("Clínicas", "cl", "Polygon", fields), ("Hospitales", "ho", "Polygon", fields),
                                       ("Distritos", "di", "Polygon", "sede:String")], "EPSG:32615")
    expr = '"camas" > 16'
    out = "{paso-1.1}"
    extract = step("extract_to_new_layer", layer="ho", expression=expr)
    paint = step("set_style", layer=out, kind="categorized", field="servicio")
    area = step("polygon_areas", layer=out, units="ha")
    return [
        case("contar", ctx, "Si el mínimo son 17 camas, ¿cuántos Hospitales cumplen?", "Cuento los hospitales.",
             step("count_features", layer="ho", expression='"camas" >= 17')),
        case("seleccionar", ctx, "Resalta en la tabla de Hospitales los que superen 16 camas.", "Los selecciono.",
             step("select_features", layer="ho", expression=expr)),
        case("extraer", ctx, "Los Hospitales que rebasen las 16 camas los quiero aparte y con colores según servicio.",
             "Los extraigo y clasifico.", extract, paint),
        case("frecuencia", ctx, "Número de Clínicas de cada servicio.", "Cuento las clínicas por servicio.",
             step("summarize_by_field", layer="cl", group_field="servicio")),
        case("suma", ctx, "Número de camas de las Clínicas de cada servicio.", "Sumo las camas por servicio.",
             step("summarize_by_field", layer="cl", group_field="servicio", value_field="camas", stat="suma")),
        case("aclarar", ctx, "¿Cuántos edificios superan las 16 camas?", "¿Reviso Clínicas u Hospitales?"),
        case("dentro", ctx, "De Clínicas deja lo cubierto por Distritos y pon a cada fragmento sus ha.",
             "Recorto y mido.", step("clip_layer", layer="cl", mask="di"), area),
        case("fuera", ctx, "De Clínicas deja lo que no cubren los Distritos y pon a cada fragmento sus ha.",
             "Resto y mido.", step("difference_layers", layer="cl", overlay="di"), area),
        case("cruzar", ctx, "Cruza Clínicas y Distritos con sus atributos. Calcula las ha de cada pieza y el acumulado por sede.",
             "Intersecto, mido y agrupo.", step("intersect_layers", layer="cl", overlay="di"), area,
             step("summarize_by_field", layer="{paso-2.1}", group_field="sede", value_field="area_ha", stat="suma")),
        case("filtrar", ctx, "Haz una copia de los Hospitales de más de 16 camas, córtala por Distritos y simboliza el corte por servicio.",
             "Extraigo, recorto y clasifico.", extract, step("clip_layer", layer=out, mask="di"), paint),
    ]
