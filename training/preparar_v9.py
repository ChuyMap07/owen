"""Genera el conjunto incremental de v9 sin acceder a Drive ni descargar modelos."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NEW = ("v9_", "global_raster", "world_census", "open_features", "wdpa_local")
REQUIRED = {"import_field_data", "field_report", "species_richness", "georeference_image", "terrain_profile", "viewshed", "travel_time_area", "compare_periods", "review_field_project",
            "prepare_field_project", "prepare_offline_data", "download_biodiversity", "download_osm",
            "download_census_country", "download_worldcover", "download_copernicus_dem", "download_sentinel2"}


def examples(g, index):
    """Variar ejemplos y validar cada llamada contra el registro incluido en el ZIP."""
    from owen.providers.rules import parse_intent
    from types import SimpleNamespace
    from owen.core import toolset
    rng = random.Random(index)
    name = rng.choice(["Sendero", "Transecto", "Ruta norte"])
    city = rng.choice(["Colima", "Morelos", "Jalisco"])
    title = rng.choice(["árboles", "GPS", "uso de suelo", "afloramientos", "riesgos", "muestreo de suelos"])
    year = rng.choice([2015, 2016, 2017, 2018])
    ctx = ("SRC del mapa: EPSG:32614\nCapas:\n"
           "- %s [id=ln%d] vector/LineString, campos: fid:Integer\n"
           "- calles [id=net%d] vector/LineString, campos: fid:Integer\n"
           "- observador [id=pt%d] vector/Point, campos: fid:Integer\n"
           "- MDE [id=dem%d] raster, 1 banda\n"
           "- Sentinel-2 %d [id=b%d] raster, 12 bandas\n"
           "- Sentinel-2 %d [id=a%d] raster, 12 bandas\n"
           "- registros GBIF [id=gb%d] vector/Point, campos: speciesKey:Integer, species:String\n"
           "- cuenca [id=cu%d] vector/Polygon, campos: fid:Integer" %
           (name, index, index, index, index, year, index, year+5, index, index, index))
    folder = rng.choice(["D:/Campo/%s_%d" % (title.replace(" ", "_"), year), "C:/QField/salida_%d" % index,
                         "D:/Descargas/Campo_%s" % city])
    lon, lat = round(rng.uniform(-110, -88), 3), round(rng.uniform(15, 31), 3)
    rain = rng.choice([2019, 2020, 2021, 2022, 2023])
    cells = rng.choice([1, 2, 5, 10])
    x0, y0 = rng.randint(400000, 700000), rng.randint(2000000, 3000000)
    crosses = " ".join("[%d,%d,%d,%d]" % (c, r, x0 + c * 10, y0 - r * 10)
                       for c, r in [(0, 0), (1000, 0), (0, 1000), (1000, 1000)])
    for tool, request in [
            ("terrain_profile", "perfil de terreno sobre %s con exageración %d" % (name, rng.randint(1, 6))),
            ("viewshed", "cuenca visual de observador con radio de %d m" % rng.randint(200, 5000)),
            ("travel_time_area", "isócrona a %d minutos a pie desde observador por calles" % rng.randint(3, 35)),
            ("compare_periods", "compara Sentinel-2 %d con %d" % (year, year+5)),
            ("review_field_project", "revisa mi proyecto de campo en QField"),
            ("prepare_field_project", "prepara QField para " + title),
            ("prepare_offline_data", "prepara un paquete sin conexión de " + city),
            ("download_ssn_quakes", "sismos de Chile en %d" % year),
            ("import_field_data", rng.choice(["importa las capturas de QField de", "recibe lo que capturé en QField en",
                                              "sincroniza el paquete de campo de"]) + ' "%s"' % folder),
            ("field_report", rng.choice(["haz las fichas de campo en PDF de", "fichas PDF de QField de",
                                         "arma las fichas de campo de"]) + ' "%s"' % folder),
            ("species_richness", rng.choice(["riqueza de especies de registros GBIF en celdas de %d km",
                                             "calcula la riqueza de especies con registros GBIF cada %d km"]) % cells),
            ("georeference_image", 'georreferencia la imagen "D:/Escaneos/carta_%d.tif" EPSG:32614 %s' % (index, crosses)),
            ("classify_climate", rng.choice(["clima de WorldClim en %s, %s", "qué clima da WorldClim en %s, %s"]) % (lon, lat)),
            ("make_climograph", "climograma de WorldClim en %s, %s" % (lon, lat)),
            ("classify_climate", "clima de WorldClim de cuenca con lluvia de CHIRPS %d" % rain)]:
        action, plan = parse_intent(request, ctx)
        if action != "plan" or plan["steps"][0]["tool"] != tool:
            raise RuntimeError("Revisar la regla de %s para %s" % (tool, request))
        conv = g.Conv(SimpleNamespace(context=lambda: ctx), "v9_"+tool, rng)
        conv.user(request)
        conv.assistant("tools", plan["message"], plan["steps"])
        for sample in conv.samples:
            message = json.loads(g.to_messages(sample)[-1]["content"])
            for step in message["steps"]:
                if step["tool"] in toolset.GENERAL:
                    toolset.route(step["tool"], step["args"])
            yield sample


def build(out, conversations, seed):
    subprocess.run([sys.executable, str(HERE/"export_specs_mock.py")], check=True, cwd=ROOT)
    import generate_dataset as g
    from owen.core import toolset
    toolset.DATASET_API = 2
    missing = REQUIRED - set(g.REGISTRY.names())
    if missing:
        raise RuntimeError("Usa el ZIP integrado de v9. Faltan herramientas: "+", ".join(sorted(missing)))
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise RuntimeError("Elige una carpeta vacía para conservar los conjuntos anteriores.")
    for j, (name, n, extra) in enumerate([
            ("train", conversations, max(4, conversations//100)),
            ("val", max(20, conversations//15), max(2, conversations//1500)),
            ("test", max(30, conversations//10), max(3, conversations//600))]):
        samples = g.generate(n, seed+j)
        for k in range(extra):
            for sample in examples(g, seed+j*100000+k):
                sample.update(conversation=n+1, turn=0)
                n += 1
                samples.append(sample)
        g.write_split(samples, str(out/(name+".jsonl")))
        if name == "train":
            with (out/"train.jsonl").open("a", encoding="utf-8") as stream:
                for row in g.real_cases():
                    for _ in range(5):
                        stream.write(g.dumps(row)+"\n")
        del samples
    subprocess.run([sys.executable, str(HERE/"make_incremental.py"), "--data", str(out),
                    "--new", ",".join(NEW), "--replay", "2.0", "--min-per-template", "12"], check=True)
    summary = {}
    for split in ("train", "val", "test"):
        with (out/(split+".jsonl")).open(encoding="utf-8") as f:
            counts = Counter(json.loads(line)["meta"]["template"] for line in f)
        if not any(k.startswith(NEW) for k in counts) or not any(not k.startswith(NEW) for k in counts):
            raise RuntimeError("Faltan ejemplos nuevos o de repaso en "+split)
        summary[split] = dict(counts)
    (out/"resumen_v9.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=HERE/"data")
    ap.add_argument("--conversations", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=2026)
    args = ap.parse_args()
    build(args.out.resolve(), args.conversations, args.seed)
