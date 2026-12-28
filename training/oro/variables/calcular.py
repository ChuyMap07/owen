"""Calcula las 13 variables de `PLAN.md` en la malla de 100 m de cada carta.

    python calcular.py <carpeta de trabajo> <manifiesto_desarrollo.csv> <salida.pkl>

La carpeta de trabajo lleva F22.pkl y F110.pkl (unidades, sitios y alteración de cada carta), grids.json (sus mallas), las cartas vectorizadas en cv/ y
gp/, y en rs/ el relieve de 30 m con 4 km de margen (<CARTA>_dem.npy) y el Landsat de 50 m (<CARTA>_ls.npz)."""
import csv
import glob
import json
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from osgeo import gdal, ogr
from scipy import ndimage as nd
from scipy.spatial import cKDTree

gdal.UseExceptions()
ogr.UseExceptions()
CELL, MARGIN, DEM = 100.0, 4000.0, 30.0
HALO = ((0, 500), (500, 1000), (1000, 3000), (3000, 5000))
GROUPS = {
    "halo de intrusivos": ["halo %d-%d m" % b for b in HALO], "quiebres de falla": ["quiebres"], "cruces de falla": ["cruces"],
    "junto al relleno": ["relleno"], "posición 300 m": ["tpi300"], "posición 1.5 km": ["tpi1500"], "posición 3 km": ["tpi3000"],
    "rugosidad 300 m": ["rug300"], "rugosidad 1.5 km": ["rug1500"], "curvatura": ["curvatura"], "ruptura de pendiente": ["ruptura"],
    "óxidos en suelo desnudo": ["oxidos"], "arcillas en suelo desnudo": ["arcillas"]}


def faults(path):
    """Fallas con símbolo, como líneas de puntos cada 100 m. Las «fracturas» y lo dudoso no cuentan."""
    ds = ogr.Open(path)
    out = []
    for f in ds.GetLayerByName("estructuras") or []:
        t = f["tipo"] or ""
        if not t.startswith("falla") or "fractura" in t or "revisar" in (f["fuente"] or ""):
            continue
        g = f.GetGeometryRef()
        for part in ([g.GetGeometryRef(i) for i in range(g.GetGeometryCount())] if g.GetGeometryCount() else [g]):
            p = np.array(part.GetPoints())[:, :2]
            s = np.r_[0, np.hypot(*np.diff(p, axis=0).T).cumsum()]
            if s[-1] >= 100:
                at = np.linspace(0, s[-1], int(s[-1] // 100) + 1 if s[-1] >= 200 else 2)
                out.append(np.c_[np.interp(at, s, p[:, 0]), np.interp(at, s, p[:, 1])])
    return out


def turn(a, b):
    """Ángulo entre dos rumbos sin sentido, de 0 a 90°."""
    d = abs(a - b) % 180
    return np.minimum(d, 180 - d)


def bends(lines, reach=5):
    pts = []
    for p in lines:
        if len(p) < 2 * reach + 1:
            continue
        back, ahead = p[reach:-reach] - p[:-2 * reach], p[2 * reach:] - p[reach:-reach]
        a = np.degrees(np.arctan2(back[:, 1], back[:, 0]) - np.arctan2(ahead[:, 1], ahead[:, 0]))
        a = abs((a + 180) % 360 - 180)
        top = (a == nd.maximum_filter1d(a, 2 * reach + 1)) & (a >= 15) & (a <= 60)
        pts += list(p[reach:-reach][top])
    return pts


def crossings(lines):
    """Donde dos fallas distintas pasan a 100 m o menos con rumbos que difieren más de 25°."""
    if len(lines) < 2:
        return []
    p, who, az = [], [], []
    for i, q in enumerate(lines):
        d = np.gradient(q, axis=0)
        p.append(q), who.append(np.full(len(q), i)), az.append(np.degrees(np.arctan2(d[:, 1], d[:, 0])))
    p, who, az = np.concatenate(p), np.concatenate(who), np.concatenate(az)
    pairs = cKDTree(p).query_pairs(100, output_type="ndarray")
    if not len(pairs):
        return []
    a, b = pairs.T
    keep = (who[a] != who[b]) & (turn(az[a], az[b]) > 25)
    return list((p[a[keep]] + p[b[keep]]) / 2)


def near_points(pts, box, shape, reach=500.0):
    m = np.zeros(shape, bool)
    for x, y in pts:
        i, j = int((box[3] - y) // CELL), int((x - box[0]) // CELL)
        if 0 <= i < shape[0] and 0 <= j < shape[1]:
            m[i, j] = True
    return near(m, reach)


def near(m, reach=500.0):
    return np.exp(-nd.distance_transform_edt(~m) * CELL / reach) if m.any() else np.zeros(m.shape)


def disc(r):
    y, x = np.ogrid[-r:r + 1, -r:r + 1]
    k = (x * x + y * y <= r * r).astype("f4")
    return k / k.sum()


def mean(z, metres):
    from scipy.signal import fftconvolve
    r = int(round(metres / DEM))
    return fftconvolve(np.pad(z, r, mode="edge"), disc(r), "same")[r:-r, r:-r]


def at_cells(a, x0, y1, step, box, shape, move):
    """Valor de un ráster en el centro de cada celda (promedio de 3 × 3 puntos), con la corrección de datum de la carta."""
    o = np.array([-CELL / 3, 0, CELL / 3])
    out = np.zeros(shape)
    for dy in o:
        for dx in o:
            x = box[0] + (np.arange(shape[1]) + 0.5) * CELL + dx + move[0]
            y = box[3] - (np.arange(shape[0]) + 0.5) * CELL + dy + move[1]
            r, c = np.meshgrid((y1 - y) / step - 0.5, (x - x0) / step - 0.5, indexing="ij")
            out = out + nd.map_coordinates(a, [r, c], order=1, mode="nearest", cval=np.nan)
    return out / 9


def in_rock(a, rock, ok, valid=None):
    """Lugar (0 a 1) del valor entre las celdas de su misma roca en su carta; lo que no se puede medir vale 0.5."""
    out = np.full(a.shape, 0.5)
    valid = ok & np.isfinite(a) if valid is None else ok & np.isfinite(a) & valid
    for r in np.unique(rock[valid]):
        m = valid & (rock == r)
        if m.sum() >= 50:
            v = a[m]
            out[m] = (np.searchsorted(np.sort(v), v, "left") + np.searchsorted(np.sort(v), v, "right")) / 2 / len(v)
    return out


def one(job):
    k, d, folder, path, move = job
    box, shape, ok, rock = d["box"], d["ok"].shape, d["ok"], d["L"]
    x = {}
    body = nd.distance_transform_edt(d["K"] != 2) * CELL if (d["K"] == 2).any() else np.full(shape, 1e9)
    for (a, b), n in zip(HALO, GROUPS["halo de intrusivos"]):
        x[n] = ((body > a) if a else (body > 0)) & (body <= b)
    lines = faults(path)
    x["quiebres"], x["cruces"] = near_points(bends(lines), box, shape), near_points(crossings(lines), box, shape)
    x["relleno"] = near(d["K"] == 1)
    z = np.load(os.path.join(folder, "rs", k + "_dem.npy")).astype("f8")
    z = np.where(np.isfinite(z), z, np.nanmedian(z))
    r = {"tpi%d" % m: z - mean(z, m) for m in (300, 1500, 3000)}
    flat = z - nd.gaussian_filter(z, 1500 / DEM / 2)
    fine = z - nd.gaussian_filter(z, 300 / DEM / 2)
    r["rug300"] = np.sqrt(np.maximum(mean(fine ** 2, 300) - mean(fine, 300) ** 2, 0))
    r["rug1500"] = np.sqrt(np.maximum(mean(flat ** 2, 1500) - mean(flat, 1500) ** 2, 0))
    g = nd.gaussian_filter(z, 90 / DEM)
    gy, gx = np.gradient(g, DEM)
    slope = np.degrees(np.arctan(np.hypot(gx, gy)))
    r["curvatura"] = -(np.gradient(gx, DEM, axis=1) + np.gradient(gy, DEM, axis=0))
    r["ruptura"] = nd.maximum_filter(np.hypot(*np.gradient(slope, DEM)), int(300 / DEM) + 1)
    raw = {n: at_cells(v, box[0] - MARGIN, box[3] + MARGIN, DEM, box, shape, move) for n, v in r.items()}
    a = np.load(os.path.join(folder, "rs", k + "_ls.npz"))["A"]
    b1, _b2, b3, b4, b5, b7 = np.clip(a, 0.005, 1)
    s = [at_cells(np.where(np.isfinite(v), v, np.nan), box[0], box[3], 50.0, box, shape, move)
         for v in ((b4 - b3) / (b4 + b3), np.log(b3 / b1), np.log(b5 / b7), b5)]
    bare = (s[0] < 0.30) & (s[3] > 0.04)
    raw["oxidos"], raw["arcillas"] = s[1], s[2]
    for n, v in raw.items():
        x[n] = in_rock(v, rock, ok, bare if n in ("oxidos", "arcillas") else None)
    weight = np.maximum(nd.uniform_filter(ok.astype("f8"), 3), 1e-9)
    x = {n: (nd.uniform_filter(np.where(ok, v, 0).astype("f8"), 3) / weight).astype("f4") for n, v in x.items()}
    return k, {"x": x, "raw": {n: v.astype("f4") for n, v in raw.items()}, "desnudo": float(bare[ok].mean()), "fallas": len(lines),
               "quiebres": len(bends(lines)), "cruces": len(crossings(lines))}


def main(folder, manifest, out):
    grids = json.load(open(os.path.join(folder, "grids.json")))
    moves = {}
    for r in csv.DictReader(open(manifest, encoding="utf-8-sig")):
        if r["corrida_x_m"] and r["corrida_y_m"]:
            moves[r["carta"]] = float(r["corrida_x_m"]), float(r["corrida_y_m"])
    jobs = []
    for name in ("F22.pkl", "F110.pkl"):
        for k, d in pickle.load(open(os.path.join(folder, name), "rb")).items():
            if k in grids:
                path = (glob.glob(os.path.join(folder, "gp", "*_%s_GM.gpkg" % k)) or [os.path.join(folder, "cv", k + ".gpkg")])[0]
                mv = moves.get(k, (0.0, 0.0))
                if path.split(os.sep)[-2] == "gp":              # las 22 se leyeron aparte: su corrida es contra la carta guardada en cv/
                    e = [ogr.Open(p) for p in (path, os.path.join(folder, "cv", k + ".gpkg"))]
                    a, b = (q.GetLayerByName("unidades").GetExtent() for q in e)
                    mv = mv[0] + b[0] - a[0], mv[1] + b[2] - a[2]
                if np.hypot(*mv) > 15:
                    print("corrección de datum", k, np.round(mv))
                jobs.append((k, {n: d[n] for n in ("box", "ok", "K", "L")}, folder, path, mv))
    with ProcessPoolExecutor(4) as ex:
        res = dict(ex.map(one, jobs))
    pickle.dump(res, open(out, "wb"))
    v = list(res.values())
    print(len(v), "cartas; suelo desnudo medio %.0f %%; fallas %d, quiebres %d, cruces %d" % (
        100 * np.mean([r["desnudo"] for r in v]), *(sum(r[n] for r in v) for n in ("fallas", "quiebres", "cruces"))))


if __name__ == "__main__":
    main(*sys.argv[1:4])
