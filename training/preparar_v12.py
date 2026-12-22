"""Inventarios, búsquedas por zona y complementos con repaso de las versiones anteriores."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory

import preparar_v11 as v11

HERE = Path(__file__).resolve().parent
TOPICS = ("recuento", "orden", "mapa", "tabla", "clave", "atributo", "medicion", "lineas", "umbral",
          "eventos", "estaciones", "zona", "catalogo", "opcion", "ambiguedad")
EXAM = {"examen12_"+t for t in TOPICS} | {"examen11_"+t for t in v11.TOPICS}


def context(first, second, key, field, i, kind="Point"):
    left, right = "ini"+str(i), "fin"+str(i)
    feature = f"vector/{kind}, campos: {key}:String, {field}:String, zona:String"
    ctx = (f"SRC del mapa: EPSG:32614\nCapas:\n- {first} [id={left}] {feature}\n"
           f"- {second} [id={right}] {feature}")
    return ctx, dict(before=left, after=right, key=key, field=field)


def examples(split, i, rng):
    place = rng.choice((("Roble", "Naranjo", "Fresno"), ("Pino", "Encino"), ("Cedro", "Sauce"))[split])
    key = rng.choice(("folio", "codigo", "cve", "serie", "referencia"))
    field = rng.choice(("estado", "tipo", "material", "responsable", "uso"))
    noun, kind = rng.choice((("Pozos", "Point"), ("Predios", "Polygon"), ("Tramos", "LineString")))
    a, b = (f"{noun} {place} {i} {month}" for month in ("marzo", "julio"))
    first = rng.choice(("Compara versiones", "Altas y bajas entre", "Compara las versiones de"))
    ctx, args = context(a, b, key, field, i, kind)
    rev = dict(args, before=args["after"], after=args["before"])
    yield ctx, [
        ("recuento", f'{first} "{a}" y "{b}" por {key}, campo {field}.',
         "Comparo las versiones sin editar las capas.", [v11.step("compare_versions", **args)]),
        ("orden", f'Necesito las altas y bajas en orden inverso. Usa "{b}" como anterior y "{a}" como nueva. '
         f'Clave {key}, atributo {field}.', "Tomo julio como referencia inicial.",
         [v11.step("compare_versions", **rev)]),
        ("mapa", f'Mapa de cambios entre "{a}" y "{b}" por {key}, campo {field}.',
         "Propongo una capa temporal de diferencias.", [v11.step("map_version_changes", **args)]),
        ("clave", f'Compara versiones de "{a}" y "{b}" para {field}. ¿Cómo identifico las filas?',
         "¿Qué campo es la clave única en las dos versiones?", []),
        ("atributo", f'Busca altas y bajas entre "{a}" y "{b}" por {key}. También me interesan los cambios.',
         "¿Qué atributo de las dos versiones quieres comparar?", [])]
    a, b = f"Lista {place} {i} inicial", f"Lista {place} {i} final"
    ctx, args = context(a, b, key, field, str(i)+"t", "NoGeometry")
    yield ctx, [("tabla", f'Revisa las versiones de las tablas "{a}" y "{b}" por {key}, campo {field}. '
                 "No crees una capa.", "Cuento las diferencias en las tablas.",
                 [v11.step("compare_versions", **args)])]
    a, b = f"Control {place} {i} inicial", f"Control {place} {i} final"
    ctx, args = context(a, b, key, field, str(i)+"p")
    args.pop("field")
    m = args["threshold_m"] = rng.choice([0, 0.25, 0.5, 1.5, 3, 5, 10, 50])
    yield ctx, [
        ("medicion", f'Mide desplazamientos entre "{a}" y "{b}" por {key}, más de {m} m',
         "Cuento los pares que superan el umbral.", [v11.step("measure_point_shifts", **args)]),
        ("lineas", f'Mapa de desplazamientos entre "{a}" y "{b}" por {key}, más de {m} m',
         "Propongo líneas temporales.", [v11.step("map_point_shifts", **args)]),
        ("umbral", f'Calcula los desplazamientos entre "{a}" y "{b}" por {key}',
         "¿Qué umbral en metros uso para los desplazamientos?", [])]
    region = f"Reserva {place} {i}"
    lid = "res"+str(i)
    days = rng.choice([1, 3, 5, 7, 10, 15, 30, 60, 90])
    event, category = rng.choice([("incendios", "wildfires"), ("tormentas", "severeStorms"),
                                  ("volcanes", "volcanoes"), ("inundaciones", "floods")])
    ctx = f"SRC del mapa: EPSG:4326\nCapas:\n- {region} [id={lid}] vector/Polygon, campos: zona:String"
    yield ctx, [
        ("eventos", f"Busca {event} de NASA EONET en {region} durante los últimos {days} días.",
         "Propongo enviar los límites a EONET y recortar en QGIS.",
         [v11.step("search_zone", source="eonet", area=lid, topic=category, days=days)]),
        ("estaciones", rng.choice(["Consulta METAR en la vista actual.", "Busca estaciones NOAA en el mapa visible.",
                                   "Muestra informes METAR de la extensión actual.", "Trae METAR del mapa visible."]),
         "Propongo buscar informes recientes dentro de la vista.",
         [v11.step("search_zone", source="metar", area="canvas")]),
        ("zona", f"Busca {event} de NASA EONET de los últimos {days} días.",
         "¿Uso la vista actual o una capa de polígonos?", [])]
    plugin = f"{rng.choice(['Control', 'Levantamiento', 'Estudio'])} {place} {i}"
    option = f"campo{i}:" + rng.choice(["metros", "perfiles", "curvas", "pendientes"])
    ctx = f"SRC del mapa: EPSG:32614\nCapas:\n- Muestra {i} [id=pt{i}] vector/Point, campos: id:Integer"
    yield ctx, [
        ("catalogo", f"¿Qué puede hacer el complemento {plugin}?",
         "Consultaré las opciones que QGIS reconoce en esta instalación.",
         [v11.step("list_plugins", plugin=plugin)]),
        ("opcion", f"Abre el plugin {plugin}: {option}",
         "Comprobaré el identificador y propondré abrir el formulario para revisarlo.",
         [v11.step("open_plugin_tool", plugin=plugin, option=option)]),
        ("ambiguedad", f"Usa el plugin {plugin}. Tiene dos acciones llamadas Calcular. Ejecuta una.",
         "¿Cuál es la ruta completa o el identificador de la opción que quieres?", [])]


def reserved():
    """Peticiones escritas aparte. Sin valores ni claves obtenidos de archivos del usuario."""
    ctx, args = context("Red vieja", "Red revisada", "tramo", "pavimento", "r", "LineString")
    rev = dict(args, before=args["after"], after=args["before"])
    yield ctx, [
        ("recuento", "¿Cuántas altas y bajas hubo de Red vieja a Red revisada? Usa tramo y revisa pavimento.",
         "Cuento las diferencias por tramo.", [v11.step("compare_versions", **args)]),
        ("orden", "Para auditar el retroceso, compara versiones de Red revisada a Red vieja por tramo y pavimento.",
         "Parto de Red revisada.", [v11.step("compare_versions", **rev)]),
        ("mapa", "Mapa de cambios entre Red vieja y Red revisada por tramo, campo pavimento. Hazlo en memoria.",
         "Propongo una copia temporal.", [v11.step("map_version_changes", **args)]),
        ("clave", "Compara versiones de Red vieja y Red revisada por pavimento. No sé qué clave comparten.",
         "¿Qué campo identifica unívocamente cada tramo?", []),
        ("atributo", "Comparar versiones de Red vieja y Red revisada. La llave es tramo, aún no elegí atributo.",
         "¿Qué atributo comparo?", [])]
    ctx, args = context("Directorio base", "Directorio actualizado", "registro", "turno", "t", "NoGeometry")
    yield ctx, [("tabla", "Sólo un resumen de las altas y bajas de Directorio base a Directorio actualizado "
                 "por registro. Revisa turno en las dos tablas.", "Reviso las tablas.",
                 [v11.step("compare_versions", **args)])]
    ctx, args = context("Mojones A", "Mojones B", "placa", "zona_id", "p")
    args.pop("field")
    yield ctx, [
        ("medicion", "¿Cuántos desplazamientos de Mojones A a Mojones B exceden 2,5 m? Vincula por placa.",
         "Mido las posiciones por placa.", [v11.step("measure_point_shifts", threshold_m=2.5, **args)]),
        ("lineas", "Dibuja los desplazamientos mayores de 8 metros de Mojones A a Mojones B usando placa.",
         "Preparo líneas en memoria.", [v11.step("map_point_shifts", threshold_m=8, **args)]),
        ("umbral", "Analiza los desplazamientos de Mojones A a Mojones B por placa. Falta definir la tolerancia.",
         "¿A partir de qué distancia en metros quieres contar desplazamientos?", [])]
    yield "Capas:\n- Cuenca Alta [id=rio] vector/Polygon, campos: nombre:String", [
        ("eventos", "Busca inundaciones de EONET dentro de Cuenca Alta de los últimos 12 días.",
         "Propongo recortar los reportes en la cuenca.",
         [v11.step("search_zone", source="eonet", area="rio", topic="floods", days=12)]),
        ("estaciones", "Necesito los informes METAR de la extensión actual.",
         "Propongo consultar las estaciones de la vista.", [v11.step("search_zone", source="metar", area="canvas")]),
        ("zona", "Busca los eventos de EONET de los últimos dos días. Aún no te indiqué el lugar.",
         "¿Qué área debo consultar?", [])]
    yield "Capas:\n- Red vial [id=red] vector/LineString, campos: calle:String", [
        ("catalogo", "Describe el plugin Caminos rurales usando lo que hay instalado.",
         "Compruebo qué opciones están disponibles.", [v11.step("list_plugins", plugin="Caminos rurales")]),
        ("opcion", "Usa el complemento Senderos para rutas:perfil",
         "Propongo abrir el formulario para revisar las entradas.",
         [v11.step("open_plugin_tool", plugin="Senderos", option="rutas:perfil")]),
        ("ambiguedad", "El plugin Caminos tiene dos opciones Trazar con distinta ruta. Abre una de ellas.",
         "¿Qué ruta exacta quieres que abra?", [])]


def interleave(new, old):
    paired = [r for pair in zip(new, old) for r in pair]
    n = len(paired)//2
    return paired + new[n:] + old[n:]


def build(out, conversations=5000, seed=2029):
    if out.exists():
        raise FileExistsError("Elige una carpeta nueva para v12.")
    # Reutiliza el generador de la versión integrada, incluidos los refuerzos que añadió #115.
    with TemporaryDirectory() as folder:
        previous = Path(folder)/"repaso"
        v11.build(previous, conversations, seed)
        v11.verify(previous)
        import generate_dataset as g
        exam = [row for j, case in enumerate(reserved()) for row in
                v11.new_rows(g, case, random.Random(12), 900000+j, "examen12_")]
        exam.extend(v11.load(previous/"reserva.jsonl"))
        out.mkdir(parents=True)
        v11.write(out/"reserva.jsonl", exam)
        summary = {}
        for split, name in enumerate(v11.SPLITS):
            rng = random.Random(seed+split)
            old = [r for r in v11.load(previous/(name+".jsonl"))
                   if not r["meta"]["template"].startswith("examen11_")]
            fresh = []
            for j in range(max(3, conversations//(100, 800, 500)[split])):
                i = 400000+split*10000+5*j
                for k, case in enumerate(examples(split, i, rng)):
                    fresh.extend(v11.new_rows(g, case, rng, i+k, "v12_"))
            rng.shuffle(fresh)
            if name == "test":
                rows = exam + interleave(fresh, old)
            else:
                rows = old + fresh
                rng.shuffle(rows)
            v11.write(out/(name+".jsonl"), rows)
            summary[name] = dict(Counter(r["meta"]["template"] for r in rows))
        (out/"resumen_v12.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf8")
        (out/".incremental").write_text("v12\n", encoding="utf8")
    verify(out)
    return summary


def verify(out):
    """Tras traducir se conserva una sola copia de cada caso reservado al principio de test."""
    if (out/".incremental").read_text(encoding="utf8").strip() != "v12":
        raise ValueError("Se requiere un directorio de v12.")
    exam = v11.load(out/"reserva.jsonl")
    if len(exam) != len(EXAM) or {r["meta"]["template"] for r in exam} != EXAM:
        raise ValueError("Examen incompleto.")
    seen = set()
    for name in ("train", "val", "test"):
        rows = v11.load(out/(name+".jsonl"))
        reserved_rows = [r for r in rows if r["meta"]["template"].startswith(("examen11_", "examen12_"))]
        if name != "test" and reserved_rows:
            raise ValueError("Hay preguntas reservadas en "+name)
        if name == "test":
            if any(r not in reserved_rows for r in exam):
                raise ValueError("Faltan preguntas originales en test.")
            new = [r for r in rows if r["meta"]["template"].startswith("v12_")]
            old = [r for r in rows if not r["meta"]["template"].startswith(("v12_", "examen11_", "examen12_"))]
            rows = exam + interleave(new, old)
        families = {r["meta"]["template"] for r in rows}
        if (any("v12_"+k not in families for k in TOPICS) or
                any(not any(t.startswith(p) for t in families) for p in ("v9_", "v10_", "v11_"))):
            raise ValueError("Cobertura incompleta en "+name)
        keys = {v11.signature(r) for r in rows}
        if keys & seen:
            raise ValueError("Hay entradas compartidas entre particiones.")
        seen.update(keys)
        if name == "test":
            tmp = out/"test.v12.tmp"
            v11.write(tmp, rows)
            tmp.replace(out/"test.jsonl")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE/"data_v12")
    parser.add_argument("--conversations", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=2029)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify(args.out)
    else:
        build(args.out, args.conversations, args.seed)
    print("OK · v12 verificada")
