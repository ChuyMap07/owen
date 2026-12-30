"""Datos sintéticos de v11 con examen separado y repaso de las versiones anteriores."""
import argparse
from collections import Counter
import hashlib
import inspect
import make_incremental
import json
from pathlib import Path
import random
import sys
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import subprocess
import zlib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import preparar_v10 as v10
import preparar_v9 as v9

TOPICS = ("calidad", "buffer", "distancia", "lote", "tendencia", "fechas", "mapas", "fuente")
REQUIRED = {"ndvi_trend", "verify_result", "comparison_layout", "buffer_layer"}
SPLITS = ("train", "val", "test")
# Doble repaso: el curso (como en v10) y lo que bajó al evaluar v10 (20-dic-2026):
# course_concept 50→0, v10_peligros 25→0, cobertura_inspect 100→66.7, geo_new 100→75.
BOOST = {"course", "course_ask", "course_chain", "course_concept", "v10_peligros", "cobertura_inspect", "geo_new"}


def step(tool, **args):
    return {"tool": tool, "args": args}


def reserved():
    """Examen redactado aparte. Se mantiene al inicio de test incluso después de traducir."""
    context = ("SRC del mapa: EPSG:32614\nCapas:\n"
               "- Brigadas [id=brig] vector/Point\n- Pozos [id=poz] vector/Point\n"
               "- Otoño [id=ot] raster, 1 banda NDVI\n- Invierno [id=inv] raster, 1 banda NDVI\n"
               "- Verano [id=ver] raster, 1 banda NDVI")
    return context, [
        ("calidad", "¿Qué tal la calidad de Pozos? Comprueba una muestra.", "Compruebo la muestra.",
         [step("verify_result", layer="poz")]),
        ("buffer", "Genera un buffer de 1250 m en Brigadas sin disolver.", "Propongo un buffer en metros.",
         [step("buffer_layer", layer="brig", distance=1250, unit="m", dissolve=False)]),
        ("distancia", "Necesito un buffer alrededor de Pozos, se me olvidó el radio.", "¿Qué radio y unidad uso?", []),
        ("lote", "Verifica la calidad de Pozos y a continuación de Brigadas.", "Reviso las dos en ese orden.",
         [step("verify_result", layer="poz"), step("verify_result", layer="brig")]),
        ("tendencia", "Estima la tendencia del NDVI de Verano 2021-08-15, Otoño 2021-11-09 e Invierno 2022-01-03.",
         "Comparo las tres fechas.", [step("ndvi_trend", layers=["ver","ot","inv"],
                                         dates=["2021-08-15","2021-11-09","2022-01-03"])]),
        ("fechas", "Quiero la tendencia de NDVI de Otoño, Verano e Invierno. No recuerdo las fechas.",
         "¿Cuál fue la fecha de adquisición de cada capa?", []),
        ("mapas", "Haz un diseño A3 comparativo titulado Inventario, fuente Trabajo de campo. "
         "Pon Pozos a la izquierda y Brigadas a la derecha.", "Preparo ambos paneles.",
         [step("comparison_layout", left="poz", right="brig", title="Inventario", source="Trabajo de campo")]),
        ("fuente", "Prepara un diseño A3 comparativo de Brigadas y Pozos titulado Agua. Pregunta por los créditos.",
         "¿Qué fuente debo citar?", [])]


def examples(split, i, rng):
    place = rng.choice([("Pinar", "Bosque", "Valle", "Lago"), ("Sierra", "Litoral"), ("Delta", "Cuenca")][split])
    key = f"{place} {i}"
    a, b = rng.choice([("Centros","Escuelas"), ("Parques","Mercados"), ("Estaciones","Puntos")])
    a, b = a+" "+key, b+" "+key
    rasters = [f"NDVI {key} {k}" for k in "ABC"]
    ids = [f"r{i}{k}" for k in "abc"]
    left, right = "a"+str(i), "b"+str(i)
    context = (f"SRC del mapa: EPSG:32614\nCapas:\n- {a} [id={left}] vector/Point\n- {b} [id={right}] vector/Point\n"
               + "\n".join(f"- {n} [id={lid}] raster, 1 banda NDVI" for n,lid in zip(rasters, ids)))
    year = rng.randint(2016, 2021)
    dates = [f"{year+j}-05-{rng.randint(1,28):02d}" for j in (0, 1, 3)]
    pairs = ", ".join(f'"{n}" {d}' for n,d in zip(rasters,dates))
    radius = rng.choice([25, 80, 125, 250, 350, 500, 750, 1100, 2000])
    dissolve = rng.choice([True, False])
    title, credit = "Servicios "+key, rng.choice(["Censo local", "Trabajo municipal", "Muestreo"])+f" {year}"
    return context, [
        ("calidad", rng.choice(["Verifica la calidad de", "Comprueba la calidad de la capa"])+f' "{a}"',
         "Compruebo una muestra de la capa.", [step("verify_result", layer=left)]),
        ("buffer", f'Crea un buffer de {radius} metros para "{b}" '+("y disuelve" if dissolve else "sin disolver"),
         "Propongo un área de influencia.", [step("buffer_layer", layer=right, distance=radius, unit="m",
                                                  dissolve=dissolve)]),
        ("distancia", f'Haz un buffer de "{a}"', "¿Qué distancia y unidad necesitas?", []),
        ("lote", f'Revisa la calidad de "{a}" y luego la de "{b}"', "Propongo comprobar ambas capas.",
         [step("verify_result", layer=left), step("verify_result", layer=right)]),
        ("tendencia", rng.choice(["Calcula la tendencia anual del NDVI de ", "Tendencia de NDVI para "])+pairs,
         "Estimo la tendencia sobre píxeles válidos comunes.", [step("ndvi_trend", layers=ids, dates=dates)]),
        ("fechas", "Calcula la tendencia de NDVI de "+", ".join(rasters),
         "¿Qué fecha de adquisición corresponde a cada imagen?", []),
        ("mapas", f'Diseño A3 comparativo con "{a}" a la izquierda y "{b}" a la derecha. '
         f'Título "{title}", fuente "{credit}".', "Preparo la comparación en A3.",
         [step("comparison_layout", left=left, right=right, title=title, source=credit)]),
        ("fuente", f'Diseño A3 comparativo titulado "{title}" con "{a}" y "{b}"', "¿Qué fuente debo citar?", [])]


def new_rows(g, case, rng, group, prefix="v11_"):
    ctx, cases = case
    for j, (tag, request, reply, steps) in enumerate(cases):
        conv = g.Conv(SimpleNamespace(context=lambda: ctx), prefix+tag, rng)
        conv.user(request)
        conv.assistant("tools" if steps else "ask", reply, steps)
        messages = g.to_messages(conv.samples[0])
        for s in json.loads(messages[-1]["content"])["steps"]:
            g.REGISTRY.get(s["tool"]).validate(s["args"])
            if s["tool"] not in messages[0]["content"]:
                raise RuntimeError("Herramienta ausente del contexto: "+s["tool"]+" en "+request)
        yield {"messages": messages, "meta": dict(template=prefix+tag, conversation=group*100+j, turn=0, lang="es")}


def signature(row):
    txt = json.dumps(row["messages"][:-1], sort_keys=True)
    return hashlib.sha256(txt.encode()).hexdigest()


def write(path, rows):
    with path.open("w", encoding="utf8") as stream:
        for row in rows:
            stream.write(json.dumps(row, ensure_ascii=False)+"\n")


def load(path):
    with path.open(encoding="utf8") as stream:
        return [json.loads(line) for line in stream]


def setup():
    import generate_dataset as g
    from specs import load_registry
    from owen.core import toolset
    # La base congelada de v11 tiene menos plantillas de repaso que la integración final.
    with TemporaryDirectory() as folder:
        path = Path(folder)/"tools.json"
        subprocess.run([sys.executable, str(HERE/"export_specs_mock.py"), str(HERE.parent), str(path)], check=True)
        current = load_registry(path)
        # Las plantillas capturan este objeto al importarse y registran herramientas temporales en él.
        # Mantener su identidad permite validar también los ejemplos de otros complementos.
        for name in current.names():
            g.REGISTRY.register(current.get(name))
    toolset.DATASET_API = 2
    return g


def build(out, conversations=5000, seed=2028):
    if out.exists():
        raise FileExistsError("Elige un directorio nuevo para v11.")
    if not 20 <= conversations <= 50000:
        raise ValueError("Usa entre 20 y 50 000 conversaciones de base.")
    g = setup()
    if REQUIRED - set(g.REGISTRY.names()):
        raise RuntimeError("Integra las herramientas de v11 antes de preparar ejemplos.")
    exam = list(new_rows(g, reserved(), random.Random(11), 0, "examen11_"))
    seen = {signature(row) for row in exam}
    out.mkdir(parents=True)
    write(out/"reserva.jsonl", exam)
    summary = {}
    for j in (2, 1, 0):
        split = SPLITS[j]
        rng = random.Random(seed+j)
        n = [conversations, max(30, conversations//15), max(100, conversations//10)][j]
        fresh, replay = [], []
        for k in range(max([4,2,3][j], n//50)):
            idx = 100000*(j+1)+k
            fresh.extend(new_rows(g, examples(j, idx, rng), rng, idx))
        base = g.generate(n, seed+j)
        for k in range(max(2, n//100)):
            idx = 100000*(j+1)+k
            base.extend(v10.examples(g, j, idx))
            base.extend(v9.examples(g, idx))
        for i, sample in enumerate(base):
            row = {"messages": g.to_messages(sample), "meta": {
                "template": sample["template"], "conversation": sample.get("conversation", n+i+1),
                "turn": sample.get("turn",0), "lang": sample.get("lang") or "es"}}
            sig = signature(row)
            if sig not in seen:
                seen.add(sig)
                # Durante el muestreo sólo se consulta la plantilla. Guardar en memoria el texto
                # comprimido evita retener miles de listas de herramientas que luego se descartan.
                if j == 0:
                    system = row["messages"][0]
                    system["content"] = zlib.compress(system["content"].encode("utf8"), level=1)
                replay.append(row)
        del base
        for row in fresh:
            sig = signature(row)
            if sig in seen:
                raise RuntimeError("Contexto de v11 duplicado.")
            seen.add(sig)
        rng.shuffle(fresh)
        rng.shuffle(replay)
        if j == 2:
            rows = list(exam)
            for k in range(max(len(fresh),len(replay))):
                if k < len(fresh):
                    rows.append(fresh[k])
                if k < len(replay):
                    rows.append(replay[k])
        else:
            extra = {}
            if j == 0 and "boost" in inspect.signature(make_incremental.mix).parameters:
                extra = {"boost": BOOST, "factor": 2.0}
            rows, *_ = make_incremental.mix(fresh+replay, ("v11_",), 2.0, 12 if j == 0 else 2, rng, **extra)
        del replay
        if j == 0:
            for row in rows:
                system = row["messages"][0]
                if isinstance(system["content"], bytes):
                    system["content"] = zlib.decompress(system["content"]).decode("utf8")
        counts = Counter(r["meta"]["template"] for r in rows)
        if (any("v11_"+k not in counts for k in TOPICS)
                or any(not any(k.startswith(p) for k in counts) for p in ("v9_", "v10_"))):
            raise RuntimeError("Cobertura incompleta en "+split)
        write(out/(split+".jsonl"), rows)
        summary[split] = dict(counts)
    (out/"resumen_v11.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf8")
    (out/".incremental").write_text("v11\n", encoding="utf8")
    return summary


def verify(out):
    """Tras la traducción conserva las ocho preguntas originales al principio de la evaluación."""
    if (out/".incremental").read_text(encoding="utf8").strip() != "v11":
        raise ValueError("Sólo se puede verificar un directorio de v11.")
    exam = load(out/"reserva.jsonl")
    if len(exam) != len(TOPICS) or {r["meta"]["template"] for r in exam} != {"examen11_"+k for k in TOPICS}:
        raise ValueError("Examen incompleto.")
    seen = set()
    for split in SPLITS:
        rows = load(out/(split+".jsonl"))
        if split == "test":
            fresh = [r for r in rows if r["meta"]["template"].startswith("v11_")]
            replay = [r for r in rows if not r["meta"]["template"].startswith(("v11_", "examen11_"))]
            pairs = [r for pair in zip(fresh, replay) for r in pair]
            n = len(pairs)//2
            rows = exam + pairs + fresh[n:] + replay[n:]
        elif any(r["meta"]["template"].startswith("examen11_") for r in rows):
            raise ValueError("Examen en entrenamiento o validación.")
        keys = {signature(r) for r in rows}
        if not keys or keys & seen:
            raise ValueError("Particiones vacías o con entradas compartidas.")
        seen.update(keys)
        if split == "test":
            tmp = out/"test.v11.tmp"
            write(tmp, rows)
            tmp.replace(out/"test.jsonl")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=HERE/"data_v11")
    parser.add_argument("--seed", type=int, default=2028)
    parser.add_argument("--conversations", type=int, default=5000)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if not args.verify:
        build(args.out, args.conversations, args.seed)
    verify(args.out)
    print("OK · v11 verificada")
