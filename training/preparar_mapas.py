"""Prepara los ejemplos de cada versión desde la v12: familias nuevas (`familias_*.py`), repaso de las anteriores y examen aparte.

    python training/preparar_mapas.py --version v13 --out training/data
    python training/preparar_mapas.py --version v13 --out training/data --verify      # después de traducir

`versiones.json` dice qué familias estrena cada versión; sin `--version` se prepara la última. El resto del repaso sale de
`preparar_v12.py`. Una familia nueva es un módulo `familias_<tema>.py` con `PREFIX`, `TOPICS`, `examples(split, i, rng)` y
`reserved()` (ver `familias_mapas.py`) anotado en `versiones.json`.

Las frases de prueba usan palabras, lugares y temas que no están en entrenamiento, y el examen reservado está escrito a
mano: lo que se mide es si el modelo entiende peticiones nuevas, no si recuerda las de los ejemplos."""
import argparse
from collections import Counter
import importlib
import json
from pathlib import Path
import random
import re
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import preparar_v11 as v11

HERE = Path(__file__).resolve().parent
VERSIONS = json.loads((HERE / "versiones.json").read_text(encoding="utf8"))
# Vueltas de cada familia por partición, con 5 000 conversaciones de base: lo que se estrena y lo que sólo se repasa.
ROUNDS = (32, 4, 8)
REVIEW = (8, 1, 3)
RESULTS = "RESULTADOS DE HERRAMIENTAS"
# «refuerzo» de versiones.json = lo que se ajusta con el resultado de la versión anterior: {familia o tema: cuántas veces más repaso}. Una lista
# vale por el doble. Los temas que no son de una familia (`imagen`, `basemap_grid`…) son plantillas del repaso de siempre.
BOOST = 2


def latest():
    return list(VERSIONS)[-1]


def boosted(version):
    """{familia o tema: factor} de lo que esa versión repasa más."""
    extra = VERSIONS[version]["refuerzo"]
    return dict(extra) if isinstance(extra, dict) else {f: BOOST for f in extra}


def base_boost(version):
    """Los temas del repaso de siempre que esa versión refuerza."""
    own = {f for info in VERSIONS.values() for f in info["familias"]}
    return set(boosted(version)) - own


def families(version=None):
    """[(módulo, vueltas por partición)] de lo que conoce esa versión: lo suyo completo y lo de antes en repaso."""
    version = version or latest()
    if version not in VERSIONS:
        raise ValueError("No conozco la versión %s. Hay: %s" % (version, ", ".join(VERSIONS)))
    out, more = [], boosted(version)
    # Un adelanto usa parte de las vueltas de una familia futura. No cuenta como estreno
    # del buscador y la familia conserva su entrenamiento completo en la versión prevista.
    preview = VERSIONS[version].get("adelanto", [])
    # Cada cuaderno puede renovar la redacción de una familia sin modificar versiones previas.
    generators = VERSIONS[version].get("generadores", {})
    for name, info in VERSIONS.items():
        for f in info["familias"] + (preview if name == version else []):
            rounds = ROUNDS if name == version and f not in preview else REVIEW
            if rounds is REVIEW and f in more:
                rounds = (REVIEW[0] * more[f],) + REVIEW[1:]
            out.append((importlib.import_module(generators.get(f, "familias_" + f)), rounds))
        if name == version:
            return out


def cases(found):
    """Una familia puede dar objetos con topic, context, request…, o (contexto, [(tema, petición, respuesta, pasos)])."""
    if isinstance(found, tuple) and len(found) == 2 and isinstance(found[0], str):
        context, rows = found
        return [SimpleNamespace(topic=t, context=context, request=q, reply=a, steps=s, lang="es", history=()) for t, q, a, s in rows]
    return list(found)


def describes(mod):
    return getattr(mod, "DESCRIBE", False)


def previous_version():
    try:
        return importlib.import_module("preparar_v12"), "v12"
    except ImportError:
        return v11, "v11"


def asked(r):
    """La petición de la persona en esa fila (lo último pudo ser el resultado de describe_tools)."""
    return next(m["content"] for m in reversed(r["messages"]) if m["role"] == "user" and not m["content"].startswith(RESULTS))


def rows_of(g, case, prefix, rng, number, describe=False):
    """Filas de un caso. Con `describe`, si el prompt no trae los parámetros de una herramienta son dos: pedirlos y, ya con ellos, el paso."""
    direct = row(g, case, prefix, rng, number, as_seen=describe)
    if not describe:
        return [direct]
    shown = "\n" + direct["messages"][0]["content"].split("DETALLADAS PARA ESTA PETICIÓN:")[-1].replace("\n- ", "\n")
    steps = json.loads(direct["messages"][-1]["content"]).get("steps") or []
    names = list(dict.fromkeys(s["tool"] for s in steps if "\n%s(" % s["tool"] not in shown))
    if not names:
        return [direct]
    return [row(g, case, prefix, rng, number, names, k, True) for k in (0, 1)]


def row(g, case, prefix, rng, number, missing=(), sample=-1, as_seen=False):
    """Fila de entrenamiento con el mismo texto de sistema que verá el modelo dentro de QGIS."""
    before = case.context
    retry = getattr(case, "retry", None)
    if case.history:
        before = case.history[0]
    world = SimpleNamespace(context=lambda: before)
    conv = g.Conv(world, prefix + case.topic, rng)
    conv.lang = case.lang
    if case.history:
        _ctx, text, steps, result = case.history
        conv.user(text)
        conv.assistant("tools", result.get("reply", "Armo el mapa con diseño."), steps)
        conv.results((steps[-1]["tool"], True, {k: v for k, v in result.items() if k != "reply"}))
        conv.assistant("answer", result["message"])
        world.context = lambda: case.context
    conv.user(case.request)
    if retry:
        # El plan fallido sólo forma parte del contexto. Nunca se optimiza su respuesta.
        attempt, error = retry
        conv.assistant("tools", "Compruebo la capa.", [attempt])
        conv.results((attempt["tool"], False, error))
        conv.samples.clear()
    if missing:
        conv.samples.clear()
        conv.assistant("tools", "Reviso los parámetros de %s." % ", ".join(missing), [{"tool": "describe_tools", "args": {"names": list(missing)}}])
        conv.results(("describe_tools", True, {n: g.REGISTRY.get(n).describe() for n in missing}))
    conv.assistant("tools" if case.steps else "ask", case.reply, case.steps)
    conv.samples[sample]["as_seen"] = as_seen
    messages = g.to_messages(conv.samples[sample])
    for s in json.loads(messages[-1]["content"]).get("steps") or []:
        g.REGISTRY.get(s["tool"]).validate(s["args"])
        if not as_seen and s["tool"] not in messages[0]["content"]:
            raise LookupError("El enrutador no ofreció %s en: %s" % (s["tool"], case.request))
    return {"messages": messages, "meta": dict(template=prefix + case.topic, conversation=number, turn=len(messages) // 2 - 1,
                                                   lang=case.lang)}


def interleave(new, old):
    paired = [r for pair in zip(new, old) for r in pair]
    n = len(paired) // 2
    return paired + new[n:] + old[n:]


def order(fresh, old, new):
    """La prueba se corta por tiempo: van alternadas las preguntas de lo nuevo con las del repaso."""
    first = [r for r in fresh if r["meta"]["template"].startswith(new)]
    return interleave(first, interleave([r for r in fresh if not r["meta"]["template"].startswith(new)], old))


def first_ones(rows, wanted, each=3):
    """Adelanta unas cuantas de cada tema reforzado: con una sola pregunta por tema no se sabe si se olvidó."""
    head, count = [], Counter()
    for r in rows:
        t = r["meta"]["template"]
        if t in wanted and count[t] < each:
            count[t] += 1
            head.append(r)
    return head + [r for r in rows if not any(r is h for h in head)]


def is_exam(r):
    return r["meta"]["template"].startswith("examen")


def reserved_row(g, case, mod, number, check_first):
    """Conserva la primera petición sin pistas además del plan que se mide tras consultar parámetros."""
    rows = rows_of(g, case, "examen_" + mod.PREFIX, random.Random(13), number, describes(mod))
    final = rows[-1]
    if check_first and len(rows) == 2:
        final["consulta"] = rows[0]["messages"]
    return final


def new_prefixes(version):
    return [x + m.PREFIX for m, r in families(version) if r is ROUNDS for x in ("", "examen_")]


def revised(version):
    return int(version[1:]) >= 14


def exclude_exam(rows):
    """Sólo para excluir coincidencias, incluso preguntas cortas y turnos del historial. No lee las notas."""
    from examen.preguntas import PREGUNTAS
    from owen.core.text import normalize

    def normalized(text):
        return " ".join(re.findall(r"\w+", normalize(text)))

    blocked = {normalized(q.texto) for q in PREGUNTAS}
    return [row for row in rows if not any(
        normalized(m["content"]) in blocked for m in row["messages"]
        if m["role"] == "user" and not m["content"].startswith(RESULTS))]


def build(out, conversations=None, seed=2030, version=None):
    if out.exists():
        raise FileExistsError("Elige una carpeta nueva.")
    base, label = previous_version()
    version = version or latest()
    known = families(version)
    if conversations is None:
        conversations = VERSIONS[version].get("base", 5000)
    mods = [m for m, _r in known]
    new = tuple(m.PREFIX for m, rounds in known if rounds is ROUNDS)
    with TemporaryDirectory() as folder:
        previous = Path(folder) / "repaso"
        usual, v11.BOOST = v11.BOOST, v11.BOOST | base_boost(version)
        try:
            base.build(previous, conversations, seed)
        finally:
            v11.BOOST = usual
        base.verify(previous)
        import generate_dataset as g
        exam = [reserved_row(g, case, m, 990000 + k, revised(version))
                for m in sorted(mods, key=lambda m: m.PREFIX not in new) for k, case in enumerate(cases(m.reserved()))]
        exam += v11.load(previous / "reserva.jsonl")
        seen = {v11.signature(r) for r in exam}
        requests = {asked(r) for r in exam}
        out.mkdir(parents=True)
        v11.write(out / "reserva.jsonl", exam)
        summary = {}
        for split in (2, 1, 0):             # primero la prueba: lo que esté ahí ya no entra a entrenamiento
            name = v11.SPLITS[split]
            # Variar los proyectos que se practican sin cambiar la semilla de las pruebas.
            offset = int(version[1:]) if split == 0 and "base" in VERSIONS[version] else 0
            rng = random.Random(seed + split + offset)
            old = [r for r in v11.load(previous / (name + ".jsonl")) if not is_exam(r)]
            fresh = []
            rounds = {m.PREFIX: max(1 + (split != 1), round(r[split] * conversations / 5000)) for m, r in known}
            wanted = {m.PREFIX + t for m in mods for t in m.TOPICS}
            for j in range(max(rounds.values()) + 40):        # vueltas extra sólo para temas que la prueba dejó sin ejemplo
                have = {r["meta"]["template"] for r in fresh}
                if j >= max(rounds.values()) and (split == 2 or wanted <= have):
                    break
                for m in mods:
                    for k, case in enumerate(cases(m.examples(split, j, rng))):
                        if j >= rounds[m.PREFIX] and (split == 2 or m.PREFIX + case.topic in have):
                            continue
                        found = rows_of(g, case, m.PREFIX, rng, 500000 + split * 100000 + j * 100 + k, describes(m))
                        for r in found[-1:] if split == 2 else found:       # la prueba mide los argumentos, no el pedir los parámetros
                            sig, text = v11.signature(r), asked(r)
                            if sig in seen or (split != 2 and text in requests):
                                continue
                            seen.add(sig)
                            if split == 2:
                                requests.add(text)
                            fresh.append(r)
            rng.shuffle(fresh)
            if split == 2:
                rows = exam + order(fresh, first_ones(old, base_boost(version)), new)
            else:
                rows = old + fresh
                rng.shuffle(rows)
                if revised(version):
                    rows = exclude_exam(rows)
            v11.write(out / (name + ".jsonl"), rows)
            summary[name] = dict(Counter(r["meta"]["template"] for r in rows))
        (out / "resumen_mapas.json").write_text(json.dumps(summary, indent=2, sort_keys=True), encoding="utf8")
        (out / "estrena.json").write_text(json.dumps(new_prefixes(version)), encoding="utf8")
        (out / ".incremental").write_text("mapas %s sobre %s\n" % (version, label), encoding="utf8")
    verify(out, version)
    return summary


def verify(out, version=None):
    """Cobertura de cada familia, examen completo al principio de la prueba y ninguna fila repetida entre particiones."""
    mark = (out / ".incremental").read_text(encoding="utf8").split()
    if not mark or mark[0] != "mapas":
        raise ValueError("Se requiere un directorio de preparar_mapas.py.")
    if version and version != mark[1]:
        raise ValueError("Esos datos son de la %s, no de la %s." % (mark[1], version))
    if revised(mark[1]) and json.loads((out / "estrena.json").read_text(encoding="utf8")) != new_prefixes(mark[1]):
        raise ValueError("Las familias de evaluación no corresponden a " + mark[1])
    known = families(mark[1])
    mods, newest = [m for m, _r in known], tuple(m.PREFIX for m, r in known if r is ROUNDS)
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
        if name != "test" and revised(mark[1]) and len(exclude_exam(rows)) != len(rows):
            raise ValueError("Hay frases del examen de QGIS en " + name)
        if name == "test":                  # la traducción pudo cambiarlas o moverlas: vuelven las originales
            new = [r for r in rows if r["meta"]["template"].startswith(prefixes)]
            rows = exam + order(new, [r for r in first_ones(rows, base_boost(mark[1])) if not is_exam(r) and not r["meta"]["template"].startswith(prefixes)], newest)
        have = {r["meta"]["template"] for r in rows}
        missing = [m.PREFIX + t for m in mods for t in m.TOPICS if m.PREFIX + t not in have]
        if missing:
            raise ValueError("Faltan en %s: %s" % (name, ", ".join(missing)))
        keys = {v11.signature(r) for r in rows}
        if name == "test":
            keys.update(v11.signature({"messages": r["consulta"]}) for r in exam if "consulta" in r)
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
    parser.add_argument("--version", choices=list(VERSIONS), default=None, help="por omisión, la última")
    parser.add_argument("--conversations", type=int, help="por omisión usa la base de la versión")
    parser.add_argument("--seed", type=int, default=2030)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        verify(args.out, args.version)
    else:
        build(args.out, args.conversations, args.seed, args.version)
    print("OK · ejemplos verificados")
