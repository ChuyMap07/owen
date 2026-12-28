"""Comprobaciones posteriores (descriptivas, no deciden): ¿el resultado nulo es real o viene de un error o de las 22 cartas de ajuste?

    python comprobar.py <carpeta de trabajo> <VAR.pkl> <carpeta de resultados>"""
import os
import pickle
import sys
import warnings

import numpy as np
from scipy import ndimage as nd
from scipy.stats import wilcoxon

warnings.filterwarnings("ignore")
import medir as M


def alone(ds, n, other=False):
    """AUC de una sola variable, dentro de cada carta: sitios con oro contra la roca, o contra otras minas."""
    out = []
    for d in ds:
        v = d["X"][n]
        g, o = v[d["M"]], v[d["other"]] if other else v[d["ok"] & ~d["M"]]
        if len(g) >= 3 and len(o) >= 3:
            out.append(M.auc(g, o))
    out = np.array(out)
    return out.mean(), wilcoxon(out - 0.5).pvalue if np.ptp(out) else 1.0


def main(folder, var, out):
    D = M.load(folder, var)
    raw = pickle.load(open(var, "rb"))
    a, b = [d for d in D.values() if d["fit"]], [d for d in D.values() if not d["fit"]]
    print("1. Cada variable sola: AUC en las 22, en las 64 (p corregida) y contra otras minas (p corregida)")
    names = M.BASE + [M.ALT] + M.ALL
    r = [(alone(a, n)[0], *alone(b, n), *alone(b, n, True)) for n in names]
    h1, h2 = M.holm(np.array([x[2] for x in r])), M.holm(np.array([x[4] for x in r]))
    for n, x, p, q in zip(names, r, h1, h2):
        print("  %-18s %.3f  %.3f (%.4f)   %.3f (%.4f)" % (n, x[0], x[1], p, x[3], q))

    print("2. ¿Relieve y carta casan? Corrimiento (m, este y norte) que mejor separa relleno y roca por posición topográfica a 1.5 km")
    best = []
    for k, d in D.items():
        cover = d["K"] == 1
        core = np.zeros(cover.shape, bool)
        core[12:-12, 12:-12] = True
        edge = core & (nd.distance_transform_edt(cover) <= 3) & (nd.distance_transform_edt(~cover) <= 3) & (d["K"] > 0)      # sólo a 300 m del límite
        if cover[edge].sum() < 1500:
            continue
        z = raw[k]["raw"]["tpi300"]
        s = {}
        for i in range(-8, 9):
            for j in range(-8, 9):
                w = np.roll(z, (i, j), (0, 1))[edge]
                s[i, j] = w[~cover[edge]].mean() - w[cover[edge]].mean()
        i, j = max(s, key=s.get)
        best.append((k, -j * 100, i * 100))
    e = np.array([x[1:] for x in best])
    print("  %d cartas; mediana %s; a 200 m o menos: %d; lejos: %s" % (len(e), np.median(e, 0), (np.hypot(*e.T) <= 224).sum(), [x for x in best if np.hypot(*x[1:]) > 300]))

    print("3. Lo mismo, ajustando con las 85 cartas (cada una sin las que están a menos de 60 km)")
    parts = {k: M.sample(d) for k, d in D.items() if d["M"].sum() >= 3}
    test = [k for k, d in D.items() if not d["fit"]]
    for mode, base in M.MODES.items():
        ref = None
        for g, c in [("punto de partida", [])] + list(M.GROUPS.items()) + [("las 13 juntas", M.ALL)]:
            r = np.array([M.judge(D[k], M.fit([p for o, p in parts.items() if M.far(D[o], D[k])], base + c)) for k in test])
            ref = r if ref is None else ref
            p = 1 if r is ref else wilcoxon(r[:, 0], ref[:, 0]).pvalue
            print("  %-10s %-26s %d/%d  AUC %.3f  p %.4f  oro contra otras %.3f" % (mode, g, r[:, 1].sum(), r[:, 2].sum(), r[:, 0].mean(), p, np.nanmean(r[:, 3])), flush=True)

    print("4. Separación de 1 km contra 500 m (sistemas por carta, intervalo del 95 % por distrito) y cambios de visitas frente al punto de partida")
    rows, keys = pickle.load(open(os.path.join(out, "detalle.pkl"), "rb")), pickle.load(open(os.path.join(out, "cartas.pkl"), "rb"))
    group = M.V.districts(keys, M.V.sheets(), 20.0)
    g = [group[k] for k in keys]
    systems = [len({s["sistema"] for s in M.as_sites(D[k])}) for k in keys]
    print("  %d cartas, %d distritos, %d sistemas" % (len(keys), len(set(g)), sum(systems)))
    for mode in M.MODES:
        R = [r for r in rows if r["modo"] == mode]
        t = R[0]["t"]
        print("  %-10s 500 m %d, 1 km %d: %+.2f por carta %s" % (mode, t[:, 0].sum(), t[:, 1].sum(), (t[:, 1] - t[:, 0]).mean(), np.round(M.V.bootstrap(t[:, 1] - t[:, 0], g, np.random.default_rng(0)), 2)))
        for r in R[1:]:
            d = r["t"][:, 1] - t[:, 1]
            print("     a 1 km, %-32s %+d sistemas %s" % (r["variable"][:32], d.sum(), np.round(M.V.bootstrap(d, g, np.random.default_rng(0)), 2)))
    rng = np.random.default_rng(0)
    for gap in (500.0, 1000.0):
        M.V.GAP = gap
        c = [np.mean([M.V.reached({"sites": M.as_sites(D[k]), "grid": ((D[k]["box"][0], 0, 0, D[k]["box"][3]),)}, M.V.chance({"ok": D[k]["ok"]}, rng)) for _ in range(20)]) for k in keys]
        print("  al azar, %d m: %.0f sistemas" % (gap, sum(c)))


if __name__ == "__main__":
    main(*sys.argv[1:4])
