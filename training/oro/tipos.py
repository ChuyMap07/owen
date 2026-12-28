"""Idea aparte (del hilo de las minas no detectadas): ¿ayuda saber QUÉ roca y QUÉ tipo de falla? Sólo con la carta 1:50 000, en desarrollo.

    python training/oro/tipos.py <carpeta de .pkl> <carpeta de .gpkg> salida.csv"""
import csv
import glob
import os
import re
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from osgeo import ogr
from scipy import ndimage

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import experimentos as E
import visitas as V
from owen.core.text import normalize
from visitas import gold, raster

ROCKS = (("andesita", r"andesit"), ("riolita", r"riolit|ignimbrit|riodacit"), ("basalto", r"basalt"), ("sedimentaria", r"caliz|lutit|arenisc|limolit|conglomer|dolomi|marga"),
         ("metamorfica", r"gneis|esquisto|cuarcit|meta|filita|pizarra|milonit"))
FAULTS = (("normal", r"falla_normal"), ("inversa", r"falla_inversa|cabalg"), ("lateral", r"falla_lateral"), ("sin_tipo", r"falla_fractura|falla$|lineamiento"))
NAMES = ["roca intrusiva"] + ["roca " + r[0] for r in ROCKS] + ["falla " + f[0] for f in FAULTS] + ["relleno cerca", "borde andesita-riolita"]
SETS = {"control": [], "roca": list(range(6)), "fallas_y_bordes": list(range(6, 12)), "roca_y_fallas": list(range(12))}


def rock_of(kind, text):
    if kind != gold.ROCK:
        return 0 if kind != gold.INTRUSIVE else 1
    found = [(m.start(), i) for i, (_n, rx) in enumerate(ROCKS, 2) for m in [re.search(rx, normalize(text))] if m]
    return min(found)[1] if found else 7


def one(args, every=False):
    path, folder = args
    d = E.read(path)
    if d["count"] < E.MIN_SITES and not every:
        return None
    ds = ogr.Open(os.path.join(folder, d["key"] + ".gpkg"))
    wide, n = raster.widen(d["grid"])
    core = np.s_[n:n + d["grid"][2], n:n + d["grid"][1]]
    rows = [(bytes(f.GetGeometryRef().ExportToWkb()), rock_of(gold.kind(f["clave"], f["descripcion"]), f["descripcion"] or "")) for f in ds.GetLayerByName("unidades")]
    rock = raster.burn([r[0] for r in rows], wide, d["epsg"], values=[r[1] + 1 for r in rows]) - 1
    lines = [(bytes(f.GetGeometryRef().ExportToWkb()), f["tipo"] or "") for f in ds.GetLayerByName("estructuras") or []]
    near = lambda m, reach: np.zeros(rock.shape) if not m.any() else np.exp(-raster.distance(m) / reach)
    x = [gold.average(rock == i, gold.SMOOTH) for i in range(1, 7)]
    for _name, rx in FAULTS:
        w = [g for g, t in lines if re.match(rx, t)]
        x.append(gold.average(near(raster.burn(w, wide, d["epsg"], touched=True) > 0, 1000), gold.SMOOTH))
    x.append(near(rock == 0, 1500))
    x.append(near(ndimage.binary_dilation(rock == 2) & ndimage.binary_dilation(rock == 3), 1000))
    d["x"] = np.concatenate([d["x"], np.stack([v[core] for v in x], -1).astype("float32")], -1)
    return d


def judge(args):
    d, s = args
    return E.judge(d, s, ("actual",))


def main(folder, charts, out):
    with ProcessPoolExecutor(2) as ex:
        data = [d for d in ex.map(one, [(f, charts) for f in sorted(glob.glob(os.path.join(folder, "*.pkl")))], chunksize=4) if d]
        group = V.districts([d["key"] for d in data], V.sheets(), E.FAR_KM)
        rows = {d["key"]: {"carta": d["key"], "distrito": group[d["key"]], "celdas_con_sitio": d["count"], "sistemas": len({s["sistema"] for s in d["sites"]}),
                           "azar5": 0, "azar10": 0, "azar15": 0} for d in data}
        for name, extra in SETS.items():
            cols = [0, 1, 2] + [3 + i for i in extra]
            rng = np.random.default_rng(0)
            parts = {d["key"]: E.sample(d, d["x"][..., cols], "control", rng) for d in data}
            models = {g: E.fit([parts[k] for k in parts if group[k] != g]) for g in set(group.values())}
            work = [(d, ((d["x"][..., cols] - m[0]) / m[1]) @ m[2]) for d in data for m in [models[group[d["key"]]]]]
            for (d, _s), r in zip(work, ex.map(judge, work, chunksize=4)):
                rows[d["key"]].update({"%s_s0_%s" % (name, k): v for k, v in r.items()})
            w = E.fit(list(parts.values()))[2]
            print(name, [((list(gold.FEATURES) + NAMES)[c], round(float(w[i]), 2)) for i, c in enumerate(cols)], flush=True)
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, list(next(iter(rows.values()))))
        w.writeheader()
        w.writerows(rows.values())


if __name__ == "__main__":
    main(*sys.argv[1:4])
