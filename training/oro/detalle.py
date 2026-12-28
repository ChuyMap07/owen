"""¿El modelo sólo encuentra dónde se dibujó más? Compara cada sitio con roca de su carta que tiene la MISMA cantidad de líneas dibujadas.

    python training/oro/detalle.py <carpeta de .pkl>

Detalle = todo borde de unidad (también con el relleno) y toda falla o fractura en 3 km a la redonda. Se parte la roca de cada carta en cinco
grupos de igual detalle y se calcula el AUC dentro de cada grupo; 0.5 = no distingue nada más que el detalle."""
import glob
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import experimentos as E
import visitas as V
from visitas import gold


def one(path):
    d = E.read(path)
    if d["count"] < E.MIN_SITES:
        return None
    u, ok, sites = d["unit"], d["ok"], V.site_mask(d)
    line = np.zeros(ok.shape, bool)
    line[:, 1:] |= u[:, 1:] != u[:, :-1]
    line[1:] |= u[1:] != u[:-1]
    if d["to_fault"] is not None:
        line |= d["to_fault"] <= 0
    detail = gold.average(line, gold.WINDOW, d["inside"])
    group = np.digitize(detail, np.quantile(detail[ok], (0.2, 0.4, 0.6, 0.8)))
    out = {"detalle": (E.auc(detail, ok, sites), None)}
    for name, s in [("modelo", E.published(d["x"]))] + [(k, d["x"][..., i]) for i, k in enumerate(gold.FEATURES)]:
        parts = [(E.auc(s, ok & (group == g), sites), (sites & (group == g)).sum()) for g in range(5)]
        parts = [(a, n) for a, n in parts if a == a and n]
        out[name] = E.auc(s, ok, sites), sum(a * n for a, n in parts) / sum(n for _a, n in parts)
    return d["key"], out


def main(folder):
    with ProcessPoolExecutor(3) as ex:
        rows = [r for r in ex.map(one, sorted(glob.glob(os.path.join(folder, "*.pkl"))), chunksize=8) if r]
    group = V.districts([r[0] for r in rows], V.sheets())
    print(len(rows), "cartas\nmedida      AUC    con el mismo detalle [intervalo del 95 %]")
    for k in rows[0][1]:
        a = np.array([r[1][k][0] for r in rows])
        if rows[0][1][k][1] is None:
            print("%-10s %.3f" % (k, np.nanmean(a)))
            continue
        b = np.array([r[1][k][1] for r in rows])
        print("%-10s %.3f  %.3f [%.3f, %.3f]" % (k, a.mean(), b.mean(), *V.bootstrap(b, [group[r[0]] for r in rows], np.random.default_rng(0))))


if __name__ == "__main__":
    main(sys.argv[1])
