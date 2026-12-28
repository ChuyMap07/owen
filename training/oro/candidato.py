"""Congela el candidato del plan con las 115 cartas de desarrollo.

    python training/oro/candidato.py <carpeta de .pkl de desarrollo> <carpeta de .gpkg> candidato.json

Nueve medidas: las tres de Owen, promediadas en 500 m y sin contar «fracturas», y qué parte de los 900 m a la redonda es cada tipo de roca."""
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import experimentos as E
import tipos as T

NAMES = list(E.gold.FEATURES) + T.NAMES[:6]


def measures(d):
    return np.concatenate([E.features(d, "fino"), d["x"][..., 3:9]], -1).astype("float32")


def score(d, model):
    return ((measures(d) - np.array(model["media"])) / np.array(model["desviacion"])) @ np.array(model["pesos"])


def main(folder, charts, out):
    with ProcessPoolExecutor(2) as ex:
        data = [d for d in ex.map(T.one, [(f, charts) for f in sorted(glob.glob(os.path.join(folder, "*.pkl")))], chunksize=4) if d]
    rng = np.random.default_rng(0)
    mean, spread, w = E.fit([E.sample(d, measures(d), "control", rng) for d in data])
    model = {"medidas": NAMES, "media": [round(float(v), 4) for v in mean], "desviacion": [round(float(v), 4) for v in spread], "pesos": [round(float(v), 4) for v in w],
             "cartas": [d["key"] for d in data], "semilla": 0}
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(model, fh, ensure_ascii=False, indent=1)
    print({k: (m, p) for k, m, p in zip(NAMES, model["media"], model["pesos"])})


if __name__ == "__main__":
    main(*sys.argv[1:4])
