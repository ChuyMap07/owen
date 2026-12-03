"""Prepara los datos del entrenamiento INCREMENTAL (v6 en adelante): se parte del LoRA del modelo anterior y se
entrena con lo nuevo más un REPASO de todo lo que ya sabía, para que no lo olvide.

    python training/generate_dataset.py --conversations 5000 --out training/data
    python training/make_incremental.py --data training/data --new course --replay 1.5

- Nuevo: todas las filas de las plantillas cuyo nombre empieza con alguno de los prefijos de --new.
- Repaso: filas del resto de plantillas, en proporción --replay respecto a lo nuevo, repartidas entre TODAS las
  plantillas (cada una con un mínimo, para que ninguna habilidad quede sin practicar). Los casos reales («real»)
  van completos.
- Prueba (test): mitad nuevo y mitad repaso, mezclados, para medir a la vez lo aprendido y lo olvidado.
Reescribe train/val/test en la misma carpeta y deja el original en <carpeta>/completo/.
"""

import argparse
import json
import os
import random
import shutil
from collections import defaultdict


def read(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(l) for l in fh if l.strip()]


def write(path, rows):
    with open(path, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def tpl(row):
    return (row.get("meta") or {}).get("template", "?")


def mix(rows, prefixes, replay, min_per_tpl, rng, keep_all=("real",)):
    new = [r for r in rows if tpl(r).startswith(prefixes)]
    old = [r for r in rows if not tpl(r).startswith(prefixes)]
    keep = [r for r in old if tpl(r) in keep_all]
    pool = defaultdict(list)
    for r in old:
        if tpl(r) not in keep_all:
            pool[tpl(r)].append(r)
    target = max(0, int(len(new) * replay) - len(keep))
    total_old = sum(len(v) for v in pool.values()) or 1
    picked = []
    for t, items in pool.items():
        rng.shuffle(items)
        k = max(min(min_per_tpl, len(items)), round(target * len(items) / total_old))
        picked += items[:k]
    out = new + keep + picked
    rng.shuffle(out)
    return out, len(new), len(keep) + len(picked), len(pool)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--new", default="course", help="prefijos de plantilla nuevos, separados por comas")
    ap.add_argument("--replay", type=float, default=1.5, help="filas de repaso por cada fila nueva")
    ap.add_argument("--min-per-template", type=int, default=8)
    ap.add_argument("--seed", type=int, default=606)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    prefixes = tuple(p.strip() for p in args.new.split(",") if p.strip())
    full = os.path.join(args.data, "completo")
    flag = os.path.join(args.data, ".incremental")
    os.makedirs(full, exist_ok=True)
    fresh = not os.path.exists(flag)          # datos recién generados: se guarda el conjunto completo
    for split in ("train", "val", "test"):
        src = os.path.join(full, split + ".jsonl")
        if fresh or not os.path.exists(src):
            shutil.copy(os.path.join(args.data, split + ".jsonl"), src)
        rows = read(src)
        if split == "test":
            new = [r for r in rows if tpl(r).startswith(prefixes)]
            old = [r for r in rows if not tpl(r).startswith(prefixes)]
            rng.shuffle(new)
            rng.shuffle(old)
            n = min(len(new), len(old))
            out = [x for pair in zip(new[:n], old[:n]) for x in pair]   # alternados: cualquier corte queda 50/50
            write(os.path.join(args.data, "test.jsonl"), out)
            print("test: %d (%d nuevos + %d de repaso, alternados)" % (len(out), n, n))
            continue
        out, n_new, n_old, n_tpl = mix(rows, prefixes, args.replay, args.min_per_template if split == "train" else 2,
                                       rng)
        write(os.path.join(args.data, split + ".jsonl"), out)
        print("%s: %d (%d nuevos + %d de repaso de %d plantillas)" % (split, len(out), n_new, n_old, n_tpl))
    open(flag, "w").write("mezclado\n")


if __name__ == "__main__":
    main()
