"""Las cuatro ideas, una por una, en las cartas que ya se usaron (desarrollo). Los ajustes se califican siempre en distritos que no vieron.

    python training/oro/experimentos.py <carpeta con un .pkl por carta (visitas.load)> <salida.csv> [semillas]
"""
import csv
import glob
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from scipy import ndimage
from scipy.stats import rankdata
from sklearn.linear_model import LogisticRegression

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import visitas as V
from visitas import gold

SAMPLE, MIN_SITES, FAR_KM = 1500, 3, 20.0
near = lambda d, reach, shape: np.zeros(shape) if d is None else np.exp(-d / reach)


def soft(a, d, size):
    return gold.average(a, size, d["inside"])


def features(d, plan):
    """Medidas de cada mapa: «control» son las de Owen; las otras salen de las mismas capas."""
    if plan in ("control", "sitio"):
        return d["x"]
    shape = d["ok"].shape
    if plan == "fino":                                                       # B: predictores promediados en 500 m, no en 900
        contact = np.sqrt(gold.average(d["contact"], gold.WINDOW, d["rock"] > gold.NOTHING))
        return np.stack([soft(near(d["to_body"], 2000, shape), d, 5), soft(contact, d, 5), soft(near(d["to_fault"], 1000, shape), d, 5)], -1)
    body = d["body"]                                                         # C: borde del intrusivo, interior y cruce con falla
    edge = body & ~ndimage.binary_erosion(body, np.ones((3, 3)), border_value=1)
    to_edge = V.raster.distance(edge)
    e, f = near(to_edge, 1000, shape), near(d["to_fault"], 1000, shape)
    cols = [soft(e, d, gold.SMOOTH), d["x"][..., 1], d["x"][..., 2], soft(body, d, gold.SMOOTH)]
    return np.stack(cols + ([soft(e * f, d, gold.SMOOTH)] if plan == "borde_x_falla" else []), -1)


def positives(d, plan):
    """[(fila, columna, peso)]. Control: todas las celdas a 400 m de un sitio valen igual. «sitio»: cada sistema pesa 1 en total."""
    h, w = d["ok"].shape
    if plan != "sitio" and plan != "fino":
        seen = np.zeros((h, w), bool)
        for s in d["sites"]:
            i, j = s["cell"]
            if 0 <= i < h and 0 <= j < w:
                seen[i, j] = True
        at = (ndimage.distance_transform_edt(~seen) <= 4) & d["ok"]
        r, c = np.nonzero(at)
        return r, c, np.full(len(r), 1 / max(1, len(r))), at
    weight = np.zeros((h, w))
    size = {}
    good = [s for s in d["sites"] if 0 <= s["cell"][0] < h and 0 <= s["cell"][1] < w and d["ok"][s["cell"]]]     # nada de sitios fuera de la máscara
    for s in good:
        size[s["sistema"]] = size.get(s["sistema"], 0) + 1
    y, x = np.ogrid[:h, :w]
    for s in good:
        reach = 1 if s["evidencia"] == "simbolo" else 5                       # el símbolo está en su lugar; el rótulo, a unos 540 m
        disc = ((y - s["cell"][0]) ** 2 + (x - s["cell"][1]) ** 2 <= reach * reach) & d["ok"]
        weight[disc] += 1 / size[s["sistema"]] / disc.sum()
    r, c = np.nonzero(weight)
    p = weight[r, c]
    return r, c, p / max(p.sum(), 1e-9), np.zeros((h, w), bool)


def sample(d, x, plan, rng):
    r, c, p, taken = positives(d, plan)
    if len(r) > SAMPLE:
        k = rng.permutation(len(r))[:SAMPLE]
        r, c, p = r[k], c[k], p[k] / p[k].sum()
    n = np.argwhere(d["ok"] & ~taken)                                        # en «sitio» es fondo SIN etiqueta: puede tener oro que nadie registró
    n = n[rng.permutation(len(n))[:SAMPLE]]
    m = np.sqrt(d["count"])
    return np.r_[x[r, c], x[n[:, 0], n[:, 1]]], np.r_[np.ones(len(r)), np.zeros(len(n))], np.r_[p * m, np.full(len(n), m / len(n))]


def fit(parts):
    x, y, w = (np.concatenate([p[i] for p in parts]) for i in range(3))
    mean, spread = x.mean(0), x.std(0) + 1e-9
    return mean, spread, LogisticRegression(C=0.05, max_iter=500).fit((x - mean) / spread, y, sample_weight=w / w.mean()).coef_[0]


def auc(score, ok, sites):
    r = rankdata(score[ok])
    t = sites[ok]
    n = t.sum()
    return (r[t].sum() - n * (n + 1) / 2) / (n * (len(t) - n)) if 0 < n < len(t) else np.nan


def judge(d, score, select=("actual", "nueva", "ponderada")):
    s = V.site_mask(d)
    out = {"auc": auc(score, d["ok"], s)}
    for q in (5, 10, 20):
        out["captura%d" % q], out["area%d" % q] = V.capture(score, d["ok"], s, q / 100)
    pick = {"actual": V.current, "nueva": V.spread, "ponderada": lambda a, b: V.spread(a, b, weighted=True)}
    for k in select:
        p = pick[k](d, score)
        out[k + "_puntos"] = len(p)
        for n in (5, 10, 15):
            out["%s%d" % (k, n)] = V.reached(d, p[:n])
        out[k + "15_simbolo"] = V.reached(d, p, only="simbolo")
    return out


def published(x):
    return sum(gold.WEIGHTS[k] * (x[..., i] - gold.MEAN[k]) / gold.SPREAD[k] for i, k in enumerate(gold.FEATURES))


def read(path):
    with open(path, "rb") as fh:
        d = pickle.load(fh)
    d["count"] = int(V.site_mask(d).sum())
    return d


def azar(args):
    d, seed = args
    rng = np.random.default_rng(seed)
    runs = [V.chance(d, rng) for _ in range(60)]
    return {"azar%d" % n: float(np.mean([V.reached(d, p[:n]) for p in runs])) for n in (5, 10, 15)}


def one(args):
    d, score, select = args
    return judge(d, score, select)


def main(folder, out, seeds=3):
    charts = {os.path.basename(f)[:-4]: read(f) for f in sorted(glob.glob(os.path.join(folder, "*.pkl")))}
    charts = {k: d for k, d in charts.items() if d["count"] >= MIN_SITES}
    keys, index = list(charts), V.sheets()
    group = V.districts(keys, index, FAR_KM)
    print(len(keys), "cartas,", len(set(group.values())), "distritos,", sum(d["count"] for d in charts.values()), "celdas con sitio", flush=True)
    rows = {k: {"carta": k, "distrito": group[k], "celdas_con_sitio": charts[k]["count"], "sistemas": len({s["sistema"] for s in charts[k]["sites"]})} for k in keys}
    with ProcessPoolExecutor(4) as ex:
        for k, r in zip(keys, ex.map(azar, [(charts[k], i) for i, k in enumerate(keys)])):
            rows[k].update(r)
        jobs = {("publicado", 0): [(charts[k], published(charts[k]["x"]), ("actual", "nueva", "ponderada")) for k in keys]}
        for plan in ("control", "sitio", "fino", "borde", "borde_x_falla"):
            xs = {k: features(charts[k], plan) for k in keys}
            for seed in range(int(seeds)):
                rng = np.random.default_rng(seed)
                parts = {k: sample(charts[k], xs[k], plan, rng) for k in keys}
                models = {g: fit([parts[k] for k in keys if group[k] != g]) for g in set(group.values())}
                jobs[plan, seed] = [(charts[k], ((xs[k] - models[group[k]][0]) / models[group[k]][1]) @ models[group[k]][2], ("actual",)) for k in keys]
                if not seed:
                    print(plan, "pesos", [np.round(v, 3).tolist() for v in fit(list(parts.values()))], flush=True)
        for (plan, seed), work in jobs.items():
            for k, r in zip(keys, ex.map(one, work, chunksize=4)):
                rows[k].update({"%s_s%d_%s" % (plan, seed, n): v for n, v in r.items()})
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, list(rows[keys[0]]))
        w.writeheader()
        w.writerows(rows.values())


if __name__ == "__main__":
    main(*sys.argv[1:4])
