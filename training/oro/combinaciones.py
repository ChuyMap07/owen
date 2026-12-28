"""Mapa por selección, en las cartas de desarrollo y siempre en distritos no vistos: de aquí salió el candidato del plan.

    python training/oro/combinaciones.py <carpeta de .pkl> <carpeta de .gpkg>

«fino» promedia en 500 m; «roca» agrega el tipo de roca; «sitio» da el mismo peso a cada sistema y no expande el sitio. Para cada mapa se prueban la
selección actual y la nueva a 500 y 700 m. Diferencias contra los pesos publicados con la selección actual (semilla 0; intervalo por distritos)."""
import glob
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candidato as C
import experimentos as E
import tipos as T
import visitas as V

MAPS = {"publicado": None, "control": (lambda d: d["x"][..., :3], "control"), "fino": (lambda d: E.features(d, "fino"), "control"),
        "roca": (lambda d: d["x"][..., :9], "control"), "sitio, fino": (lambda d: E.features(d, "fino"), "sitio"),
        "sitio, fino y roca": (C.measures, "sitio"), "fino y roca (candidato)": (C.measures, "control")}


def judge(args):
    d, s = args
    out = []
    for p in (V.current(d, s), V.spread(d, s, reach=500.0), V.spread(d, s, reach=700.0)):
        out += [V.reached(d, p[:k]) for k in (5, 10, 15)]
    sites = V.site_mask(d)
    return out + [E.auc(s, d["ok"], sites)] + [V.capture(s, d["ok"], sites, q)[0] for q in (0.05, 0.1, 0.2)]


def main(folder, charts):
    with ProcessPoolExecutor(3) as ex:
        data = [d for d in ex.map(T.one, [(f, charts) for f in sorted(glob.glob(os.path.join(folder, "*.pkl")))], chunksize=4) if d]
        group = V.districts([d["key"] for d in data], V.sheets())
        where = [group[d["key"]] for d in data]
        base = None
        for name, plan in MAPS.items():
            if plan is None:
                work = [(d, E.published(d["x"])) for d in data]
            else:
                rng = np.random.default_rng(0)
                parts = {d["key"]: E.sample(d, plan[0](d), plan[1], rng) for d in data}
                models = {g: E.fit([p for k, p in parts.items() if group[k] != g]) for g in set(where)}
                work = [(d, ((plan[0](d) - models[g][0]) / models[g][1]) @ models[g][2]) for d, g in zip(data, where)]
            r = np.array(list(ex.map(judge, work, chunksize=4)))
            base = r[:, 2] if base is None else base
            print("%-24s AUC %.3f; al 5, 10 y 20 %%: %s" % (name, r[:, 9].mean(), " ".join("%.1f" % v for v in 100 * r[:, 10:].mean(0))), flush=True)
            for i, pick in enumerate(("actual", "nueva 500 m", "nueva 700 m")):
                v = r[:, 3 * i + 2] - base
                print("   %-12s sistemas con 5, 10 y 15: %d %d %d; diferencia %+.3f [%.3f, %.3f]; gana %d, pierde %d" % (
                    pick, *r[:, 3 * i:3 * i + 3].sum(0), v.mean(), *V.bootstrap(v, where, np.random.default_rng(1)), (v > 0).sum(), (v < 0).sum()), flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:3])
