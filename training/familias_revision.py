"""Tras un error del motor, corregir una referencia inequívoca o preguntar antes de seguir."""
import random

from ejemplos import case, layer_id, project, step

PREFIX = "revision_"
TOPICS = ("identificador", "orden", "ambigua", "ausente", "verificar")
DESCRIBE = True


def failed(example, attempt, error):
    example.retry = attempt, error
    return example


def examples(split, i, rng):
    name, second, field = rng.choice((
        (("Barrios", "Parques", "pob"), ("Parcelas", "Ejidos", "ha"), ("Manzanas", "Lotes", "casas")),
        (("Distritos", "Sectores", "familias"),), (("Cuarteles", "Predios", "edificios"),)
    )[split])
    layer = f"{name} {i}"
    lid, alt = layer_id(rng, layer), layer_id(rng, second)
    a, b = field + "_2015", field + "_2025"
    layers = [(layer, lid, "Polygon", f"{a}:Integer, {b}:Integer"), (second, alt, "Polygon", "clave:String")]
    rng.shuffle(layers)
    ctx = project(rng, layers)
    n = rng.randint(2, 8)
    down = rng.choice((True, False))
    degree = "mayores" if down else "menores"
    chosen = rng.choice((a, b))
    verb = rng.choice((("Dame", "Busca", "Muéstrame"), ("Quiero ver",), ("Enlista",))[split])
    missing = "No existe el campo '%s'. Campos disponibles en %s: %s, %s." % (field, layer, a, b)
    bad_order = step("query_features", layer=lid, order_by=field, descending=down, limit=n)
    yield failed(case("identificador", ctx, f"¿Cuántas entidades hay en {layer}?", "Uso el identificador actual de esa capa.",
                      step("count_features", layer=lid)), step("count_features", layer=lid + "_viejo"),
                 "No se encuentra esa capa. Consulta los identificadores del proyecto.")
    yield failed(case("orden", ctx, f"{verb} los {n} valores {degree} de {chosen} de {layer}.",
                      "Corrijo el campo y conservo el orden pedido.",
                      step("query_features", layer=lid, order_by=chosen, descending=down, limit=n)), bad_order, missing)
    yield failed(case("ambigua", ctx, f"{verb} los {n} valores {degree} de {field} en {layer}.",
                      f"¿Qué campo uso para ordenar, {a} o {b}?"), bad_order, missing)
    yield failed(case("ausente", ctx, f"{verb} el conteo de la capa {name} históricos {i}.", "¿Puedes cargar la capa o indicar su nombre actual?"),
                 step("count_features", layer=f"{name} históricos {i}"), "No se encontró la capa solicitada.")
    yield case("verificar", ctx, f"Antes de exportar, {verb.lower()} sólo la revisión de extensión y geometrías de {layer}.",
               "Compruebo la capa.", step("verify_result", layer=lid))


def reserved():
    ctx = project(random.Random(17), [("Rodales", "r11", "Polygon", "vol_seco:Real, vol_humedo:Real"),
                                      ("Montes", "m17", "Polygon", "")])
    err = "El campo vol no existe. Se encontraron vol_seco, vol_humedo."
    wrong = step("query_features", layer="r11", order_by="vol", descending=True, limit=3)
    return [
        failed(case("identificador", ctx, "Me interesa saber el total de Rodales.", "Consulto la capa por su id vigente.",
                    step("count_features", layer="r11")), step("count_features", layer="r01"), "No encontré la capa r01."),
        failed(case("orden", ctx, "Los tres Rodales con mayor vol_seco, por favor.", "Cambio al campo solicitado.",
                    step("query_features", layer="r11", order_by="vol_seco", descending=True, limit=3)), wrong, err),
        failed(case("ambigua", ctx, "Los tres Rodales con el vol más alto.", "¿Ordeno por vol_seco o vol_humedo?"), wrong, err),
        failed(case("ausente", ctx, "Cuenta las Parcelas desmontadas.", "¿Puedes cargar esa capa o darme su nombre actual?"),
               step("count_features", layer="Parcelas desmontadas"), "Capa inexistente."),
        case("verificar", ctx, "Inspecciona el SRC y las geometrías de Montes. Todavía no guardes nada.", "Verifico Montes.",
             step("verify_result", layer="m17")),
    ]
