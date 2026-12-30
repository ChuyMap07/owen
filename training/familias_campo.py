"""Práctica de gabinete sobre proyectos ficticios con capas de campo y distintas unidades de análisis."""
import random

from ejemplos import case, layer_id, project, step

PREFIX = "campo_"
TOPICS = ("resumen", "zona", "distancia", "seleccion", "alcance")
DESCRIBE = True


def examples(split, i, rng):
    sites, zones, lines, field, group = rng.choice((
        (("Viveros", "Ejidos", "Caminos", "plantas", "especie"), ("Pozos", "Municipios", "Canales", "caudal", "uso"),
         ("Refugios", "Distritos", "Ríos", "camas", "estado")),
        (("Huertas", "Barrios", "Brechas", "arboles", "fruto"),),
        (("Antenas", "Comunas", "Vías", "altura", "operador"),)
    )[split])
    sites, zones, lines = (f"{name} {i}" for name in (sites, zones, lines))
    p, z, l = (layer_id(rng, n) for n in (sites, zones, lines))
    layers = [(sites, p, "Point", f"{field}:Real, {group}:String"), (zones, z, "Polygon", ""), (lines, l, "LineString", "")]
    rng.shuffle(layers)
    ctx = project(rng, layers, "EPSG:32613")
    m = rng.randint(3, 65) * 25
    scope = rng.choice((("En el levantamiento", "Para el informe de campo"), ("En mi reporte",), ("Para la brigada",))[split])
    yield case("resumen", ctx, f"{scope}, suma {field} de {sites} por {group}.", "Agrupo y sumo la columna indicada.",
               step("summarize_by_field", layer=p, group_field=group, value_field=field, stat="suma"))
    yield case("zona", ctx, f"{scope}, calcula las estadísticas de {field} de {sites} en cada polígono de {zones}.",
               "Resumo los puntos por polígono.", step("stats_by_polygon", layer=p, polygons=z, fields=[field]))
    yield case("distancia", ctx, f"{scope}, saca {sites} a no más de {m} m de {lines}, incluye la distancia y comprueba la capa obtenida.",
               "Calculo la proximidad y verifico la salida.", step("near_features", layer=p, near_layer=l, distance_m=m),
               step("verify_result", layer="{paso-1.1}"))
    yield case("seleccion", ctx, f"{scope}, sólo selecciona {sites} a {m} metros o menos de {lines}, sin crear capas.",
               "Cambio sólo la selección.", step("select_by_location", layer=p, other_layer=l, distance=m, unit="m"))
    yield case("alcance", ctx, f"{scope}, selecciona los puntos de {sites} cercanos a {lines}.",
               "¿Qué distancia máxima y qué unidad definen la cercanía?")


def reserved():
    ctx = project(random.Random(51), [("Sondeos", "s", "Point", "prof:Real, turno:String"), ("Frentes", "f", "Polygon", ""),
                                     ("Túneles", "t", "LineString", "")], "EPSG:32614")
    return [
        case("resumen", ctx, "Con los Sondeos obtén el total de prof para cada turno.", "Sumo por turno.",
             step("summarize_by_field", layer="s", group_field="turno", value_field="prof", stat="suma")),
        case("zona", ctx, "En cada uno de los Frentes resume la columna prof de los Sondeos.", "Cruzo puntos y polígonos.",
             step("stats_by_polygon", layer="s", polygons="f", fields=["prof"])),
        case("distancia", ctx, "Crea una capa con la distancia de Sondeos a Túneles hasta 39 m y revisa el resultado.",
             "Busco los cercanos y compruebo la salida.", step("near_features", layer="s", near_layer="t", distance_m=39),
             step("verify_result", layer="{paso-1.1}")),
        case("seleccion", ctx, "Sin capa adicional, marca los Sondeos a 39 m o menos de Túneles.", "Selecciono por distancia.",
             step("select_by_location", layer="s", other_layer="t", distance=39, unit="m")),
        case("alcance", ctx, "Selecciona Sondeos próximos a Túneles.", "¿Qué distancia máxima y qué unidad uso?"),
    ]
