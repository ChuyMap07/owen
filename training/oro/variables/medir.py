"""Mide las 13 variables con la regla de `PLAN.md`: ajuste en las 22 cartas, una sola medida en las 64.

    python medir.py <carpeta de trabajo> <VAR.pkl> <carpeta de salida>"""
import csv
import glob
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy import ndimage as nd
from scipy.stats import rankdata, wilcoxon
from sklearn.linear_model import LogisticRegression

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import visitas as V
from calcular import GROUPS

BASE, ALT = ["Owen intrusivo", "Owen contactos", "Owen falla"], "alteracion"
MODES = {"greenfield": BASE, "brownfield": BASE + [ALT]}
MINES = {"Ocampo": "H12-D88", "Los Filos": "E14-C17", "Palmarejo": "G12-B38", "San Francisco": "H12-A79"}
ALL = [c for g in GROUPS.values() for c in g]


def cells(d, want):
    """Celdas con mina: «au» o «otra» (sin oro y con símbolo reconocido)."""
    m = np.zeros(d["ok"].shape, bool)
    for s in d["s"]:
        q = (s["sim"] or s["lab"]) if want == "au" else s["sim"]
        if s["au"] == (want == "au") and q and 0 <= q[0] < m.shape[0] and 0 <= q[1] < m.shape[1]:
            m[q] = True
    return m


def load(folder, var):
    extra, keep = pickle.load(open(var, "rb")), {}
    for name in ("F22.pkl", "F110.pkl"):
        for k, d in pickle.load(open(os.path.join(folder, name), "rb")).items():
            if k in extra:
                d["X"] = {n: d["X"][n] for n in BASE + [ALT]} | extra[k]["x"]
                gold = cells(d, "au")
                d["buried"] = int((gold & ~d["ok"]).sum())
                d["M"] = gold & d["ok"]
                d["other"] = cells(d, "otra") & d["ok"] & ~gold
                d["fit"] = name == "F22.pkl"
                keep[k] = d
    return keep


def far(a, b):
    return np.hypot((a["c"][0] - b["c"][0]) * 105, (a["c"][1] - b["c"][1]) * 111) > 60


def sample(d, near=2):
    """La misma muestra del punto de partida: 200 m alrededor de cada sitio contra el resto de la roca evaluable."""
    y = (nd.distance_transform_edt(~d["M"]) <= near) & d["ok"]
    p, q = np.argwhere(y), np.argwhere(d["ok"] & ~y)
    rng = np.random.default_rng(0)
    p, q = (a[rng.permutation(len(a))[:1000]] for a in (p, q))
    m, z = np.sqrt(d["M"].sum()), np.r_[p, q]
    return ({n: v[z[:, 0], z[:, 1]] for n, v in d["X"].items()}, np.r_[np.ones(len(p)), np.zeros(len(q))],
            np.r_[np.full(len(p), m / len(p)), np.full(len(q), m / len(q))])


def fit(parts, names):
    x = np.concatenate([np.stack([p[0][n] for n in names], -1) for p in parts])
    y, w = (np.concatenate([p[i] for p in parts]) for i in (1, 2))
    mean, spread = x.mean(0), x.std(0) + 1e-6
    return names, mean, spread, LogisticRegression(C=0.02, max_iter=400).fit((x - mean) / spread, y, sample_weight=w / w.mean()).coef_[0]


def score(d, model):
    names, mean, spread, w = model
    out = np.full(d["ok"].shape, -1e9)
    v = d["ok"]
    out[v] = ((np.stack([d["X"][n][v] for n in names], -1) - mean) / spread) @ w
    return out


def percentile(d, s):
    out, v = np.full(s.shape, np.nan), d["ok"]
    a = np.sort(s[v])
    out[v] = (np.searchsorted(a, s[v], "left") + np.searchsorted(a, s[v], "right")) / 2 / len(a)
    return out


def auc(pos, neg):
    r = rankdata(np.r_[pos, neg])
    return (r[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg))


def judge(d, model):
    p = percentile(d, score(d, model))
    g, o = p[d["M"]], p[d["other"]]
    return auc(g, p[d["ok"] & ~d["M"]]), (g >= 0.8).sum(), len(g), auc(g, o) if len(g) >= 3 and len(o) >= 3 else np.nan, (o >= 0.8).sum(), len(o)


def _trip(args):
    """Sistemas alcanzados con 15 visitas, a 500 m y a 1 km."""
    d, s, sites = args
    out = []
    for gap in (500.0, 1000.0):
        V.GAP = gap
        pts = V.current({"ok": d["ok"]}, s)
        out.append(V.reached({"sites": sites, "grid": ((d["box"][0], 0, 0, d["box"][3]),)}, pts))
    return out


def as_sites(d):
    out = []
    for s in d["s"]:
        q = s["sim"] or s["lab"]
        if s["au"] and 0 <= q[0] < d["ok"].shape[0] and 0 <= q[1] < d["ok"].shape[1]:
            out.append({"nombre": s["nom"] or "", "x": d["box"][0] + (q[1] + 0.5) * 100, "y": d["box"][3] - (q[0] + 0.5) * 100, "evidencia": "simbolo" if s["sim"] else "rotulo"})
    for s, n in zip(out, V.systems(out)):
        s["sistema"] = n
    return out


def holm(p):
    order, out, top = np.argsort(p), np.zeros(len(p)), 0
    for i, k in enumerate(order):
        top = max(top, min(1, p[k] * (len(p) - i)))
        out[k] = top
    return out


def pit(folder, mine, d):
    """Celdas evaluables del tajo y parte del tajo que lo es."""
    import pyproj
    z = np.load(os.path.join(folder, "dem_%s.npz" % mine.replace(" ", "_")))
    i, j = np.nonzero(z["pit"])
    x, y = pyproj.Transformer.from_crs(int(z["e"]), d["e"], always_xy=True).transform(float(z["x0"]) + 30 * (j + .5), float(z["y1"]) - 30 * (i + .5))
    r, c = ((d["box"][3] - y) // 100).astype(int), ((x - d["box"][0]) // 100).astype(int)
    ok = d["ok"][r, c]
    u = np.unique(np.c_[r[ok], c[ok]], axis=0)
    return u[:, 0], u[:, 1], ok.mean()


def main(folder, var, out):
    D = load(folder, var)
    train = {k: d for k, d in D.items() if d["fit"] and d["M"].sum() >= 3}
    test = {k: d for k, d in D.items() if not d["fit"]}
    parts = {k: sample(d) for k, d in train.items()}
    print("ajuste %d, medida %d cartas; sitios %d, tapados por relleno %d; otras minas %d" % (
        len(train), len(test), sum(d["M"].sum() for d in test.values()), sum(d["buried"] for d in test.values()), sum(d["other"].sum() for d in test.values())))
    sites = {k: as_sites(d) for k, d in test.items()}
    rows, mines = [], []
    pits = {m: (k,) + pit(folder, m, D[k]) for m, k in MINES.items()}
    with ProcessPoolExecutor(4) as ex:
        for mode, base in MODES.items():
            def run(label, names):
                model = fit(list(parts.values()), names)
                a = np.array([judge(d, model) for d in test.values()])
                t = np.array(list(ex.map(_trip, [({n: d[n] for n in ("ok", "box")}, score(d, model), sites[k]) for k, d in test.items()], chunksize=4)))
                r = {"modo": mode, "variable": label, "a": a, "t": t, "peso": dict(zip(model[0], np.round(model[3], 3)))}
                for m, (k, i, j, _part) in pits.items():
                    own = fit([parts[o] for o in train if far(D[o], D[k])], names)
                    r[m] = float(np.median(percentile(D[k], score(D[k], own))[i, j]))
                return r
            ref = run("punto de partida", base)
            got = [run(g, base + c) for g, c in GROUPS.items()]
            p = np.array([wilcoxon(r["a"][:, 0], ref["a"][:, 0]).pvalue for r in got])
            for r, q, h in zip(got, p, holm(p)):
                r["p"], r["holm"] = q, h
                gain = (r["a"][:, 1].sum() - ref["a"][:, 1].sum()) / r["a"][:, 2].sum()
                sep = np.nanmean(r["a"][:, 3]) - np.nanmean(ref["a"][:, 3])
                r["pasa"] = gain >= 0.03 and h < 0.05 and sep >= -0.01 and r["a"][:, 0].mean() > ref["a"][:, 0].mean()
            won = [r["variable"] for r in got if r["pasa"]]
            final = run("COMBINACIÓN: " + ", ".join(won) if won else "las 13 juntas (descriptivo)", base + [c for g in won or GROUPS for c in GROUPS[g]])
            rows += [ref] + got + [final]
    table = []
    for r in rows:
        a, t = r["a"], r["t"]
        table.append({"modo": r["modo"], "variable": r["variable"], "sitios_20": int(a[:, 1].sum()), "de": int(a[:, 2].sum()), "pct": round(100 * a[:, 1].sum() / a[:, 2].sum(), 1),
                      "auc": round(a[:, 0].mean(), 3), "p": round(r.get("p", np.nan), 4), "p_holm": round(r.get("holm", np.nan), 4), "oro_vs_otras": round(np.nanmean(a[:, 3]), 3),
                      "otras_20_pct": round(100 * a[:, 4].sum() / a[:, 5].sum(), 1), "visitas_500m": int(t[:, 0].sum()), "visitas_1km": int(t[:, 1].sum()),
                      **{m: round(100 * r[m]) for m in MINES}, "pasa": r.get("pasa", "")})
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "resultado.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, list(table[0]))
        w.writeheader(), w.writerows(table)
    print("\t".join(table[0]))
    for t in table:
        print("\t".join(str(v) for v in t.values()))
    # valor de cada variable en el tajo: lugar dentro de su carta, y cuánto suma o resta al puntaje
    with open(os.path.join(out, "cuatro_minas.csv"), "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["mina", "carta", "parte_del_tajo_evaluable", "variable", "valor_en_el_tajo", "promedio_de_la_carta", "lugar_en_la_carta_0_100", "aporte_al_puntaje_sola"])
        for m, (k, i, j, part) in pits.items():
            d = D[k]
            for n in BASE + [ALT] + ALL:
                v, model = d["X"][n], fit([parts[o] for o in train if far(D[o], D[k])], BASE + ([n] if n not in BASE else []))
                q = model[0].index(n)
                a, med = v[d["ok"]], float(np.median(v[i, j]))
                w.writerow([m, k, round(part, 2), n, round(med, 3), round(float(a.mean()), 3), round(100 * float((a < med).mean() + (a == med).mean() / 2)), round(float((med - a.mean()) / model[2][q] * model[3][q]), 3)])
    pickle.dump([{k: v for k, v in r.items()} for r in rows], open(os.path.join(out, "detalle.pkl"), "wb"))
    pickle.dump(list(test), open(os.path.join(out, "cartas.pkl"), "wb"))


if __name__ == "__main__":
    main(*sys.argv[1:4])
