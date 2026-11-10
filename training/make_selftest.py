"""Genera copiloto/resources/autoexamen.jsonl: ~36 casos variados (no usados al entrenar).

    python training/make_selftest.py
"""

import json
import os
import random
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import generate_dataset as gen  # noqa: E402

OUT = os.path.join(os.path.dirname(HERE), "copiloto", "resources", "autoexamen.jsonl")


def main(per_template=2, total=36, seed=7777):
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
    chosen = chosen[:total]
    with open(OUT, "w", encoding="utf-8") as fh:
        for s in chosen:
            fh.write(json.dumps({"messages": gen.to_messages(s), "meta": {"template": s["template"]}},
                                ensure_ascii=False) + "\n")
    print("%d casos -> %s (%d KB)" % (len(chosen), OUT, os.path.getsize(OUT) // 1024))


if __name__ == "__main__":
    main()
