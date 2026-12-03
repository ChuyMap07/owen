"""Genera owen/resources/autoexamen.jsonl: 36 casos variados + casos del diseñador (no usados al entrenar).

    python training/make_selftest.py               # conserva los 36 casos base y renueva los del diseñador
    python training/make_selftest.py --regenerate  # vuelve a sortear también los 36 casos base

Los 36 casos base se conservan para que el resultado siga siendo comparable entre modelos. En la 1.8.0 se
regeneraron (las herramientas de geoproceso dedicadas cambiaron las respuestas correctas): no comparar con v1/v2. Los casos de plantillas nuevas se añaden aparte (EXTRA).
"""

import json
import os
import random
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import generate_dataset as gen  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "owen", "resources", "autoexamen.jsonl")


# plantilla -> casos que se añaden a los 36 base (los de la 1.7.0 prueban las herramientas nuevas: consultas a la
# tabla, medir, campos calculados, uniones, vista/proyecto, ráster y simbología temática)
EXTRA = {"designer": 7, "layer_by_name": 3,
         "data_count": 2, "data_query": 3, "data_summary": 2, "data_measure": 2, "calc_field": 3, "join_csv": 2,
         "view_project": 5, "raster_new": 4, "theme_new": 2, "superlative_action": 2,
         "geo_new": 10, "geoai": 10, "course": 20}


def _extra_cases(seed):
    samples = gen.generate(1200, seed + 1)
    out = []
    for tpl, k in EXTRA.items():
        group = [s for s in samples if s["template"] == tpl and json.loads(s["target"])["action"] == "tools"]
        random.Random(seed).shuffle(group)
        seen, picked = set(), []
        for smp in group:  # herramientas distintas: mover, escala, título, quitar…
            tool = json.loads(smp["target"])["steps"][0]["tool"]
            if tool not in seen:
                seen.add(tool)
                picked.append(smp)
        out += picked[:k]
    return [{"messages": gen.to_messages(s), "meta": {"template": s["template"]}} for s in out]


def main(per_template=2, total=36, seed=7777):
    if "--regenerate" not in sys.argv and os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as fh:
            base = [json.loads(l) for l in fh if l.strip()]
        base = [c for c in base if c.get("meta", {}).get("template") not in EXTRA][:total]
        cases = base + _extra_cases(seed)
        with open(OUT, "w", encoding="utf-8") as fh:
            for c in cases:
                fh.write(json.dumps(c, ensure_ascii=False) + "\n")
        print("%d casos (%d base + %d nuevos) -> %s (%d KB)" % (len(cases), len(base), len(cases) - len(base), OUT,
                                                              os.path.getsize(OUT) // 1024))
        return
    samples = gen.generate(400, seed)  # semilla distinta a train/val/test
    by_tpl = defaultdict(list)
    for s in samples:
        by_tpl[s["template"]].append(s)
    rng = random.Random(seed)
    chosen = []
    for tpl in sorted(by_tpl):
        group = by_tpl[tpl]
        rng.shuffle(group)
        # Preferir decisiones que requieren herramientas o preguntas (lo difícil).
        group.sort(key=lambda s: json.loads(s["target"])["action"] == "answer")
        chosen += group[:per_template]
    rng.shuffle(chosen)
    chosen = [s for s in chosen if s["template"] not in EXTRA][:total]
    cases = [{"messages": gen.to_messages(s), "meta": {"template": s["template"]}} for s in chosen]
    cases += _extra_cases(seed)
    with open(OUT, "w", encoding="utf-8") as fh:
        for c in cases:
            fh.write(json.dumps(c, ensure_ascii=False) + "\n")
    print("%d casos -> %s (%d KB)" % (len(cases), OUT, os.path.getsize(OUT) // 1024))


if __name__ == "__main__":
    main()
