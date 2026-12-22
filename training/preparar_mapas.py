"""Agrega familias de ejemplos (`familias_*.py`) a la preparación de la versión anterior, con repaso y examen aparte.

    python training/preparar_mapas.py --out training/data
    python training/preparar_mapas.py --out training/data --verify      # después de traducir

El repaso sale de `preparar_v12.py` si ya está integrado con sus herramientas; si no, de `preparar_v11.py`. Cada módulo
`familias_<tema>.py` se suma solo: basta con dejarlo en esta carpeta con `PREFIX`, `TOPICS`, `examples(split, i, rng)`
y `reserved()` (ver `familias_mapas.py`).

Las frases de prueba usan palabras, lugares y temas que no están en entrenamiento, y el examen reservado está escrito a
mano: lo que se mide es si el modelo entiende peticiones nuevas, no si recuerda las de los ejemplos."""
import argparse
from collections import Counter
import importlib
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import preparar_v11 as v11

HERE = Path(__file__).resolve().parent
ROUNDS = (75, 5, 8)         # vueltas de cada familia por partición, con 5 000 conversaciones de base


def families():
    return [importlib.import_module(p.stem) for p in sorted(HERE.glob("familias_*.py"))]


def cases(found):
    """Una familia puede dar objetos con topic, context, request…, o (contexto, [(tema, petición, respuesta, pasos)])."""
    if isinstance(found, tuple) and len(found) == 2 and isinstance(found[0], str):
        context, rows = found
        return [SimpleNamespace(topic=t, context=context, request=q, reply=a, steps=s, lang="es", history=()) for t, q, a, s in rows]
    return list(found)


def previous_version():
    try:
        return importlib.import_module("preparar_v12"), "v12"
    except ImportError:
        return v11, "v11"


def row(g, case, prefix, rng, number):
    """Fila de entrenamiento con el mismo texto de sistema que verá el modelo dentro de QGIS."""
    before = case.context
    if case.history:
        before = case.history[0]
    world = SimpleNamespace(context=lambda: before)
    conv = g.Conv(world, prefix + case.topic, rng)
    conv.lang = case.lang
    if case.history:
        _ctx, text, steps, result = case.history
        conv.user(text)
        conv.assistant("tools", "Armo el mapa con diseño.", steps)
        conv.results((steps[-1]["tool"], True, result))
        conv.assistant("answer", result["message"])
        world.context = lambda: case.context
    conv.user(case.request)
    conv.assistant("tools" if case.steps else "ask", case.reply, case.steps)
    messages = g.to_messages(conv.samples[-1])
    for s in json.loads(messages[-1]["content"]).get("steps") or []:
        g.REGISTRY.get(s["tool"]).validate(s["args"])
        if s["tool"] not in messages[0]["content"]:
            raise LookupError("El enrutador no ofreció %s en: %s" % (s["tool"], case.request))
    return {"messages": messages, "meta": dict(template=prefix + case.topic, conversation=number, turn=len(messages) // 2 - 1,
                                                   lang=case.lang)}


def interleave(new, old):
    paired = [r for pair in zip(new, old) for r in pair]
    n = len(paired) // 2
    return paired + new[n:] + old[n:]


def is_exam(r):
    return r["meta"]["template"].startswith("examen")


def build(out, conversations=5000, seed=2030):
    if out.exists():
        raise FileExistsError("Elige una carpeta nueva.")
    base, label = previous_version()
    mods = families()
    with TemporaryDirectory() as folder:
        previous = Path(folder) / "repaso"
        base.build(previous, conversations, seed)
        base.verify(previous)
        import generate_dataset as g
        exam = [row(g, case, "examen_" + m.PREFIX, random.Random(13), 990000 + k)
                for m in mods for k, case in enumerate(cases(m.reserved()))]
        exam += v11.load(previous / "reserva.jsonl")
        seen = {v11.signature(r) for r in exam}
        requests = {r["messages"][-2]["content"] for r in exam}
        out.mkdir(parents=True)
        v11.write(out / "reserva.jsonl", exam)
        summary = {}
        for split in (2, 1, 0):             # primero la prueba: lo que esté ahí ya no entra a entrenamiento
            name = v11.SPLITS[split]
            rng = random.Random(seed + split)
            old = [r for r in v11.load(previous / (name + ".jsonl")) if not is_exam(r)]
            fresh = []
            rounds = max(2, round(ROUNDS[split] * conversations / 5000))
            wanted = {m.PREFIX + t for m in mods for t in m.TOPICS}
            for j in range(rounds + 40):        # vueltas extra sólo para temas que la prueba dejó sin ejemplo
                have = {r["meta"]["template"] for r in fresh}
                if j >= rounds and (split == 2 or wanted <= have):
                    break
                for m in mods:
                    for k, case in enumerate(cases(m.examples(split, j, rng))):
                        if j >= rounds and m.PREFIX + case.topic in have:
                            continue
                        r = row(g, case, m.PREFIX, rng, 500000 + split * 100000 + j * 100 + k)
                        sig, text = v11.signature(r), r["messages"][-2]["content"]
                        if sig in seen or (split != 2 and text in requests):
                            continue
                        seen.add(sig)
                        if split == 2:
                            requests.add(text)
                        fresh.append(r)
            rng.shuffle(fresh)
            if split == 2:
                rows = exam + interleave(fresh, old)
            else:
                rows = old + fresh
                rng.shuffle(rows)
            v11.write(out / (name + ".jsonl"), rows)
            summary[name] = dict(Counter(r["meta"]["template"] for r in rows))
        (out / "resumen_mapas.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf8")
        (out / ".incremental").write_text("mapas sobre %s\n" % label, encoding="utf8")
    verify(out)
    return summary


def verify(out):
    """Cobertura de cada familia, examen completo al principio de la prueba y ninguna fila repetida entre particiones."""
    if not (out / ".incremental").read_text(encoding="utf8").startswith("mapas"):
        raise ValueError("Se requiere un directorio de preparar_mapas.py.")
    mods = families()
    prefixes = tuple(m.PREFIX for m in mods)
    exam = v11.load(out / "reserva.jsonl")
    wanted = {"examen_" + m.PREFIX + t for m in mods for t in m.TOPICS}
    if wanted - {r["meta"]["template"] for r in exam}:
        raise ValueError("Examen incompleto.")
    seen = set()
    for name in v11.SPLITS:
        rows = v11.load(out / (name + ".jsonl"))
        if name != "test" and any(is_exam(r) for r in rows):
            raise ValueError("Hay preguntas reservadas en " + name)
        if name == "test":                  # la traducción pudo cambiarlas o moverlas: vuelven las originales
            new = [r for r in rows if r["meta"]["template"].startswith(prefixes)]
            rows = exam + interleave(new, [r for r in rows if not is_exam(r) and not r["meta"]["template"].startswith(prefixes)])
        have = {r["meta"]["template"] for r in rows}
        missing = [m.PREFIX + t for m in mods for t in m.TOPICS if m.PREFIX + t not in have]
        if missing:
            raise ValueError("Faltan en %s: %s" % (name, ", ".join(missing)))
        keys = {v11.signature(r) for r in rows}
        if keys & seen:
            raise ValueError("Hay entradas compartidas entre particiones.")
        seen |= keys
        if name == "test":
            tmp = out / "test.tmp"
            v11.write(tmp, rows)
            tmp.replace(out / "test.jsonl")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=HERE / "data_mapas")
    parser.add_argument("--conversations", type=int, default=5000)
    parser.add_argument("--seed", type=int, default=2030)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify(args.out)
    else:
        build(args.out, args.conversations, args.seed)
    print("OK · ejemplos verificados")
