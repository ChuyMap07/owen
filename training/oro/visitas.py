"""Mide lo que ve la persona: cuántos sistemas auríferos distintos alcanzan las primeras 15 propuestas de una carta. Sólo numpy, scipy y GDAL.

Lo usan `experimentos.py` (desarrollo) y `final.py` (la comparación única). Las reglas de cotejo están escritas en `PLAN.md`."""
import csv
import json
import os
import re
import sys

import numpy as np
from osgeo import gdal, ogr
from scipy import ndimage
from scipy.optimize import linear_sum_assignment

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from owen.core import gold_raster as raster
from owen.core import gold_sites as gold
from owen.core import prospecting as pros

gdal.UseExceptions()
ogr.UseExceptions()
RADIUS = {"simbolo": 500.0, "rotulo": 750.0}      # √(500² + 540²): el rótulo queda a unos 540 m de su símbolo
GROUP = 1000.0                                     # labores a menos de esto son un mismo sistema
COUNT, GAP, REACH = 15, 500.0, 500.0
INDEX = os.path.join(os.path.dirname(os.path.abspath(raster.__file__)), "..", "resources", "indices", "sgm_cartas.json")


def sheets():
    with open(INDEX, encoding="utf-8") as fh:
        return {c[0]: c for c in json.load(fh)["cartas"] if c[2] == 50000}


def gap_km(a, b):
    """Distancia entre los bordes de dos hojas (0 si se tocan), no entre sus centros."""
    dx = max(0.0, max(a[0], b[0]) - min(a[2], b[2])) * 111.32 * np.cos(np.radians((a[1] + b[1]) / 2))
    return float(np.hypot(dx, max(0.0, max(a[1], b[1]) - min(a[3], b[3])) * 110.9))


def districts(keys, index, km=20.0):
    """Cartas separadas por menos de `km` entre bordes = un mismo distrito: {clave: número}."""
    keys = sorted(keys)
    group = {k: i for i, k in enumerate(keys)}
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if group[a] != group[b] and gap_km(index[a][4], index[b][4]) < km:
                old, new = group[b], group[a]
                group = {k: new if v == old else v for k, v in group.items()}
    return group


def _stem(name):
    """«LOS CERRITOS II» y «LOS CERRITOS 1» son el mismo nombre."""
    return re.sub(r"[\s\-]*(?:\b[IVX]+|\d+|\b[A-D])$", "", name.strip().upper()).strip()


def systems(sites):
    """Número de sistema de cada sitio: juntos si están a menos de 1 km, o a menos de 3 km con el mismo nombre."""
    n = len(sites)
    of = list(range(n))
    for i in range(n):
        for j in range(i + 1, n):
            d = np.hypot(sites[i]["x"] - sites[j]["x"], sites[i]["y"] - sites[j]["y"])
            same = len(_stem(sites[i]["nombre"])) > 3 and _stem(sites[i]["nombre"]) == _stem(sites[j]["nombre"])
            if (d <= GROUP or (same and d <= 3 * GROUP)) and of[i] != of[j]:
                old, new = of[j], of[i]
                of = [new if v == old else v for v in of]
    return of


def load(key, gpkg, sites, index, is_fault=gold.is_fault):
    """Una carta: medidas del modelo en la malla común y sus sitios Au."""
    ds = ogr.Open(gpkg)
    units, lines = ds.GetLayerByName("unidades"), ds.GetLayerByName("estructuras")
    epsg = int(units.GetSpatialRef().GetAuthorityCode(None))
    rows = [(bytes(f.GetGeometryRef().ExportToWkb()), f["clave"] or "", f["descripcion"] or "") for f in units]
    faults = [bytes(f.GetGeometryRef().ExportToWkb()) for f in lines or [] if is_fault(f["tipo"])]
    x0, y0, x1, y1 = index[key][4]
    sheet = {"type": "Polygon", "coordinates": [[[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0]]]}
    geom = ogr.CreateGeometryFromJson(json.dumps(sheet))
    from osgeo import osr
    geom.Segmentize(0.01)
    geom.Transform(osr.CoordinateTransformation(raster._reference(4326), raster._reference(epsg)))
    e = geom.GetEnvelope()
    g = raster.grid((e[0], e[2], e[1], e[3]))
    m = raster.measure(rows, faults, g, epsg)
    m["inside"] = raster.inside(sheet, g, epsg)
    m["ok"] &= m["inside"]
    m.update(key=key, grid=g, epsg=epsg, x=np.stack([m["parts"][k] for k in gold.FEATURES], -1).astype("float32"))
    del m["parts"]
    m["sites"] = []
    if sites and os.path.exists(sites):
        with open(sites, encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r["au"] == "1":
                    x, y = float(r["x"]), float(r["y"])
                    i, j = int((g[0][3] - y) // gold.CELL), int((x - g[0][0]) // gold.CELL)
                    m["sites"].append({"nombre": r["nombre"], "x": x, "y": y, "cell": (i, j), "evidencia": r["evidencia"]})
    for s, n in zip(m["sites"], systems(m["sites"])):
        s["sistema"] = n
    return m


def site_mask(d, where="ok"):
    out = np.zeros(d["ok"].shape, bool)
    for s in d["sites"]:
        i, j = s["cell"]
        if 0 <= i < out.shape[0] and 0 <= j < out.shape[1]:
            out[i, j] = True
    return out & d[where]


def capture(score, ok, sites, share):
    """(parte de las celdas con sitio dentro de la fracción mejor puntuada, área de verdad ocupada). Si varias celdas empatan en el corte, cuentan
    en proporción a lo que falta para completar la fracción: un mapa constante captura exactamente lo que el azar."""
    v, s = score[ok], sites[ok]
    if not len(v) or not s.any():
        return np.nan, 0.0
    need = share * len(v)
    cut = np.sort(v)[::-1][max(0, int(np.ceil(need)) - 1)]
    above, tie = v > cut, v == cut
    part = (need - above.sum()) / tie.sum()
    return float((s & above).sum() + part * (s & tie).sum()) / s.sum(), float(above.sum() + part * tie.sum()) / len(v)


def zones(place, ok):
    """Las mismas zonas admisibles que dibuja QGIS (`prospecting_tools._zones`): [(filas, columnas, puntaje)] en orden de prioridad, y su nivel."""
    cls = pros.levels(place, np.ones(ok.shape, "float32"), ok, ok)
    lab, n = ndimage.label(cls > 0, np.ones((3, 3)))
    out = []
    for i, box in enumerate(ndimage.find_objects(lab), 1):
        r, c = np.nonzero(lab[box] == i)
        if len(r) * gold.CELL ** 2 < 25e4 * 0.999:
            continue
        r, c = r + box[0].start, c + box[1].start
        v = place[r, c]
        core = int((cls[r, c] == 3).sum())
        out.append((r, c, v, 3 if core * gold.CELL ** 2 >= 5000 else 2, float(np.sort(v)[-max(1, len(v) // 10):].mean()) * 100 + 3 * np.log10(1 + core)))
    out.sort(key=lambda z: (-z[3], -z[4]))
    return [z[:3] for z in out[:40]], cls


def current(d, score, count=COUNT):
    """La selección de la 2.83.1, tal cual: por turnos entre zonas, siempre lo de más puntaje."""
    place = pros.rank(score, d["ok"])
    cells = []
    for i, (r, c, v) in enumerate(zones(place, d["ok"])[0], 1):
        best = np.argsort(-v)[:400]
        cells += [(i, float(v[k]), float(c[k]), -float(r[k])) for k in best]
    return [(int(-y), int(x)) for _i, _v, x, y in pros.choose(cells, count, GAP / gold.CELL)]


def spread(d, score, count=COUNT, reach=REACH, weighted=False):
    """La selección nueva sobre el mismo mapa y las mismas zonas: cada punto es el que más terreno alto añade a los ya elegidos."""
    place = pros.rank(score, d["ok"])
    allowed = np.zeros(d["ok"].shape, bool)
    for r, c, _v in zones(place, d["ok"])[0]:
        allowed[r, c] = True
    value = np.where(allowed, np.clip((place - 0.95) / 0.05, 0, 1) if weighted else 1.0, 0.0)
    return gold.visits(value, allowed, place, count, GAP, reach)


def chance(d, rng, count=COUNT, allowed=None):
    """Puntos al azar en la misma roca evaluable y con la misma separación."""
    r, c = np.nonzero(d["ok"] if allowed is None else allowed)
    out = []
    for k in rng.permutation(len(r)):
        if all((r[k] - a) ** 2 + (c[k] - b) ** 2 >= (GAP / gold.CELL) ** 2 for a, b in out):
            out.append((int(r[k]), int(c[k])))
            if len(out) == count:
                break
    return out


def reached(d, points, radius=None, only=None):
    """Sistemas distintos alcanzados: cada punto cuenta para un solo sistema y cada sistema una sola vez."""
    sites = [s for s in d["sites"] if only is None or s["evidencia"] == only]
    if not points or not sites:
        return 0
    x0, y1 = d["grid"][0][0], d["grid"][0][3]
    p = np.array([(x0 + (c + 0.5) * gold.CELL, y1 - (r + 0.5) * gold.CELL) for r, c in points])
    names = sorted({s["sistema"] for s in sites})
    hit = np.zeros((len(p), len(names)))
    for s in sites:
        near = np.hypot(p[:, 0] - s["x"], p[:, 1] - s["y"]) <= (radius or RADIUS[s["evidencia"]])
        hit[near, names.index(s["sistema"])] = 1
    i, j = linear_sum_assignment(-hit)
    return int(hit[i, j].sum())


def bootstrap(diff, group, rng, times=5000):
    """Intervalo del 95 % de la diferencia media por carta, sacando distritos completos con repetición."""
    diff, names = np.asarray(diff, float), np.asarray(group)
    sums = np.array([(diff[names == g].sum(), (names == g).sum()) for g in np.unique(names)])
    pick = rng.integers(0, len(sums), (times, len(sums)))
    t = sums[pick].sum(1)
    return np.quantile(t[:, 0] / t[:, 1], (0.025, 0.975))
