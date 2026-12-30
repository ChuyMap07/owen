"""Distinguir el orden de dos operaciones y la salida que debe leer el tercer paso."""
import random

from ejemplos import case, layer_id, project, step
from familias_cadenas import Plan

PREFIX = "planes_"
TOPICS = ("limite", "origen", "comprobar", "independiente", "distancia")
DESCRIBE = True


def examples(split, i, rng):
    roads, zone, other = rng.choice((
        (("Canales", "Huerta", "Parcelas"), ("Vías", "Zona norte", "Predios"), ("Arroyos", "Reserva", "Colonias")),
        (("Líneas", "Ejido", "Lotes"),), (("Senderos", "Microcuenca", "Barrios"),)
    )[split])
    roads, zone, other = (f"{n} {i}" for n in (roads, zone, other))
    r, z, o = (layer_id(rng, name) for name in (roads, zone, other))
    layers = [(roads, r, "LineString", ""), (zone, z, "Polygon", ""), (other, o, "Polygon", "tipo:String")]
    rng.shuffle(layers)
    ctx = project(rng, layers, "EPSG:32614")
    m = rng.randrange(3, 81) * 10
    band = rng.choice(("franja", "zona de influencia", "banda"))
    start = rng.choice((("Prepara", "Necesito", "Genera"), ("Hazme",), ("Quisiera",))[split])

    def plan(topic, request, p):
        return case(topic, ctx, request, p.reply(), *p.steps)

    p = Plan()
    buf = p.add("creo la franja completa", "buffer_layer", layer=r, distance=m, unit="m")
    p.add("recorto la franja", "clip_layer", layer=buf, mask=z)
    yield plan("limite", f"{start} una {band} de {m} m en {roads}. Conserva sólo la parte de la franja que cae en {zone}.", p)
    p = Plan()
    cut = p.add("recorto las líneas", "clip_layer", layer=r, mask=z)
    p.add("creo la franja sobre el recorte", "buffer_layer", layer=cut, distance=m, unit="m")
    yield plan("origen", f"{start} el recorte de {roads} con {zone}. Al tramo recortado hazle una {band} de {m} m.", p)
    p = Plan()
    cut = p.add("recorto los polígonos", "clip_layer", layer=o, mask=z)
    p.add("pinto por tipo", "set_style", layer=cut, kind="categorized", field="tipo")
    p.add("verifico la capa recortada", "verify_result", layer=cut)
    yield plan("comprobar", f"{start} el recorte de {other} por {zone}, pinta el recorte por tipo y verifica sus geometrías.", p)
    p = Plan()
    p.add("mido las líneas", "measure_features", layer=r)
    p.add("cuento los polígonos originales", "count_features", layer=o)
    yield plan("independiente", f"{start} dos cifras separadas, la longitud de {roads} y el número de entidades en {other}.", p)
    yield case("distancia", ctx, f"{start} una {band} alrededor de {roads} y recórtala con {zone}.",
               "¿A qué distancia de las líneas hago la franja y en qué unidad?")


def reserved():
    ctx = project(random.Random(113), [("Pistas", "p", "LineString", ""), ("Oasis", "o", "Polygon", ""),
                                                     ("Dunas", "d", "Polygon", "suelo:String")], "EPSG:32613")
    out = "{paso-1.1}"
    return [
        case("limite", ctx, "De un buffer de 43 metros de Pistas me interesa lo que esté dentro de Oasis.",
             "Formo el buffer y lo corto.", step("buffer_layer", layer="p", distance=43, unit="m"), step("clip_layer", layer=out, mask="o")),
        case("origen", ctx, "Primero limita las Pistas al Oasis y luego amplía los tramos resultantes 43 metros a cada lado.",
             "Corto las líneas y calculo su buffer.", step("clip_layer", layer="p", mask="o"), step("buffer_layer", layer=out, distance=43, unit="m")),
        case("comprobar", ctx, "Corta Dunas con Oasis, colorea por suelo la nueva capa y revisa su extensión y geometrías.",
             "Recorto, clasifico y verifico el resultado.", step("clip_layer", layer="d", mask="o"),
             step("set_style", layer=out, kind="categorized", field="suelo"), step("verify_result", layer="{paso-2.1}")),
        case("independiente", ctx, "Dame los kilómetros de Pistas y aparte cuántas Dunas hay en su capa.",
             "Mido y cuento por separado.", step("measure_features", layer="p"), step("count_features", layer="d")),
        case("distancia", ctx, "Crea una zona de influencia para Pistas que no se salga de Oasis.", "¿A qué distancia y en qué unidad?"),
    ]
