"""Genera un conjunto incremental de Owen v10 en una carpeta nueva sin tocar datos, adaptadores ni pesos de v9."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import subprocess
import sys
from types import SimpleNamespace
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SPLITS = ("train", "val", "test")
REPLAY = {"import_field_data", "field_report", "species_richness", "classify_climate",
          "make_climograph", "georeference_image"}
# Plantillas del curso que bajaron en v9 (clases 82.6 → 78.3 %): reciben el doble de repaso en v10.
COURSE_BOOST = ("course", "course_ask", "course_chain", "course_concept")
REQUIRED = {"preview_join", "project_next_steps", "download_mx_hazards", "municipal_atlas", "add_points_from_table",
            "list_db_connections", "download_country_sheets", "run_recipe"}
CASES = [
    (["Reynosa", "Guadalajara", "Monterrey", "Hermosillo", "Tampico"], ["parcelas","ejidos","predios"],
     ["censo","padrón","inventario"], "2059-I"),
    (["Saltillo", "Victoria"], ["secciones","polígonos"], ["conteos","visitas"], "2060-III"),
    (["Mérida", "Tuxtla Gutiérrez"], ["manzanas","barrios"], ["registros","viviendas"], "2461-III")
]


def setup():
    import preparar_v9
    from specs import load_registry
    from owen.core import countries, recipes, toolset
    with TemporaryDirectory() as tmp:
        path = Path(tmp)/"tools.json"
        subprocess.run([sys.executable, str(HERE/"export_specs_mock.py"), str(ROOT), str(path)], check=True)
        current = load_registry(path)
    missing = (REQUIRED | REPLAY) - set(current.names())
    if missing or not {"cr", "gt"} <= set(countries.COUNTRIES) or "atlas_riesgos" not in recipes.names():
        raise RuntimeError("Integra las ramas de datos, atlas y hojas antes de generar v10. Faltan herramientas: "
                           + ", ".join(sorted(missing)))
    import generate_dataset as g
    for name in current.names():
        g.REGISTRY.register(current.get(name))
    toolset.DATASET_API = 2
    # Las plantillas v9 se vuelven a generar con el registro actual, sin abrir el directorio de datos anterior.
    checks = {s["template"] for s in preparar_v9.examples(g, 871)}
    if not {"v9_"+name for name in REPLAY} <= checks:
        raise RuntimeError("Integra antes las plantillas de campo, controles, biodiversidad y clima de #88.")
    return g


def examples(g, split, index):
    from owen.providers.rules import parse_intent
    from owen.core import toolset
    cities, layers, tables, gt = CASES[split]
    rng = random.Random(index)
    city, layer, table = rng.choice(cities), rng.choice(layers), rng.choice(tables)
    code = rng.choice(["CVEGEO", "CLAVE", "CODIGO", "ID_MUN"])
    zone = "zona_"+str(index)
    ctx = ("SRC del mapa: EPSG:32614\nCapas:\n"
           "- %s [id=dest%d] vector/Polygon, campos: %s:String, superficie:Real\n"
           "- %s [id=src%d] vector/NoGeometry, campos: COD:String, total:Integer\n"
           "- %s [id=z%d] vector/Polygon, campos: clase:String" %
           (layer, index, code, table, index, zone, index))
    join = rng.choice(["¿puedo unir", "revisa antes de unir", "comprueba la unión de"])
    theme = rng.choice(["granizo", "nevadas", "frío", "ciclones", "sequía"])
    requests = [
        ("claves", "preview_join", "%s %s con %s por %s = COD" % (join, layer, table, code)),
        ("aclarar", None, "revisa antes de unir %s con %s" % (layer, table)),
        ("proyecto", "project_next_steps", ["¿Qué puedo hacer con mi proyecto?", "¿Qué le falta a este proyecto?",
                                             "¿Qué debo revisar en mi proyecto?"][split]),
        ("peligros", "download_mx_hazards", "CENAPRED %s de %s" % (theme, city)),
        ("recorte", "download_mx_hazards", "descarga RMGIR %s en %s" % (theme, zone)),
        ("atlas", "run_recipe", "atlas de riesgos de "+city),
        ("inundabilidad", "municipal_atlas", "descarga las zonas de inundación de "+city),
        ("guatemala", "download_country_sheets", "descarga la hoja %s de Guatemala con sus curvas y ríos" % gt),
        ("costa_rica", "show_country_index", "muestra el índice de hojas de Costa Rica"),
        ("postgis", "list_db_connections", "muestra mis conexiones de PostGIS"),
    ]
    for tag, expected, request in requests:
        action, answer = parse_intent(request, ctx)
        steps = answer.get("steps") or []
        if (expected and (action != "plan" or not steps or steps[0]["tool"] != expected)) or (
                not expected and (action != "ask_info" or steps)):
            raise RuntimeError("Revisa el enrutamiento de "+request)
        if tag == "recorte" and steps[0]["args"].get("area") != "z%d" % index:
            raise RuntimeError("El recorte no identifica la capa.")
        if tag == "atlas" and steps[0]["args"].get("name") != "atlas_riesgos":
            raise RuntimeError("Receta incorrecta.")
        conv = g.Conv(SimpleNamespace(context=lambda: ctx), "v10_"+tag, rng)
        conv.user(request)
        conv.assistant("tools" if expected else "ask", answer["message"], steps)
        for sample in conv.samples:
            target = json.loads(g.to_messages(sample)[-1]["content"])
            if tag in ("guatemala", "costa_rica") and target["steps"][0]["args"].get("source") != tag:
                raise RuntimeError("La API general cambió el país de la solicitud.")
            for step in target["steps"]:
                g.REGISTRY.get(step["tool"]).validate(step["args"])
                for name, args in toolset.expand(step["tool"], step["args"], g.REGISTRY):
                    g.REGISTRY.get(name).validate(args)
            yield sample
    path = "D:/practica/puntos_%d.xlsx" % index
    sheet = rng.choice(["Campo", "Sitios", "Estaciones"])
    conv = g.Conv(SimpleNamespace(context=lambda: ctx), "v10_excel", rng)
    conv.user('Crea puntos desde la hoja "%s" de "%s" con X Longitud e Y Latitud en EPSG:4326' % (sheet, path))
    conv.assistant("tools", "Uso las dos columnas de la hoja indicada para crear puntos.",
                   [dict(tool="add_points_from_table", args=dict(path=path, sheet=sheet, crs="EPSG:4326",
                                                                x_field="Longitud", y_field="Latitud"))])
    yield from conv.samples


def build(out, conversations=5000, seed=2027):
    import preparar_v9
    if conversations < 20:
        raise ValueError("Usa al menos 20 conversaciones para la prueba.")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise FileExistsError("Usa una carpeta nueva. Se conservan todas las ejecuciones anteriores.")
    g = setup()
    out.mkdir(parents=True, exist_ok=True)
    summary = {}
    for j, split in enumerate(SPLITS):
        n = [conversations, max(30, conversations//15), max(100, conversations//10)][j]
        samples = g.generate(n, seed+j)
        extra = max([4, 2, 3][j], n//100)
        for k in range(extra):
            index = seed+j*100000+k
            for seq in [examples(g, j, index), preparar_v9.examples(g, index)]:
                for sample in seq:
                    n += 1
                    sample.update(conversation=n, turn=0)
                    samples.append(sample)
        g.write_split(samples, str(out/(split+".jsonl")))
        if split == "train":
            with (out/"train.jsonl").open("a", encoding="utf8") as stream:
                for row in g.real_cases():
                    stream.write(g.dumps(row)+"\n")
        del samples
    subprocess.run([sys.executable, str(HERE/"make_incremental.py"), "--data", str(out),
                    "--new", "v10_,v9_", "--replay", "2", "--min-per-template", "12", "--seed", str(seed),
                    "--boost", ",".join(COURSE_BOOST), "--boost-factor", "2"], check=True)
    expected = {"v10_"+k for k in ("claves","aclarar","proyecto","peligros","recorte","atlas","inundabilidad",
                                   "guatemala","costa_rica","postgis","excel")} | {"v9_"+k for k in REPLAY}
    for split in SPLITS:
        with (out/(split+".jsonl")).open(encoding="utf8") as stream:
            counts = Counter(json.loads(line)["meta"]["template"] for line in stream)
        if expected-set(counts) or not any(not k.startswith(("v9_", "v10_")) for k in counts):
            raise RuntimeError("Cobertura incompleta en "+split+" "+str(sorted(expected-set(counts))))
        summary[split] = dict(counts)
    (out/"resumen_v10.json").write_text(json.dumps(summary, sort_keys=True, indent=2), encoding="utf8")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE/"data_v10")
    parser.add_argument("--conversations", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=2027)
    args = parser.parse_args()
    build(args.out.resolve(), args.conversations, args.seed)
