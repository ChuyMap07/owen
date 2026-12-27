"""Ajusta y prueba los tres pesos de `owen/core/gold_sites.py`.

    python training/oro/ajustar.py <carpeta con los .gpkg del SGM vectorizados por Owen> <sitios.csv>

Necesita GDAL (osgeo), numpy, scipy y scikit-learn; no forma parte del complemento. Los .gpkg son los `contactos.gpkg` que deja Owen, llamados
`<algo>_<CLAVE>_GM.gpkg`; el CSV lleva las columnas carta, lat y lon de los sitios marcados «Au» en esas mismas cartas.

La prueba es por carta: cada una se califica con pesos ajustados sin ella y sin ninguna a menos de 60 km. Los sitios se comparan sólo con la roca de
su propia carta, porque así se usa el mapa: ordenar dentro de una zona."""
import csv
import glob
import os
import re
import sys

import numpy as np
from osgeo import gdal, ogr, osr
from scipy import ndimage
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
from owen.core import gold_sites as gold

gdal.UseExceptions()
ogr.UseExceptions()
FAR_KM, NEAR_CELLS, SAMPLE, MIN_SITES = 60, 4, 1500, 3


def burn(rows, box, shape, sr, touched=False):
    ds = gdal.GetDriverByName("MEM").Create("", shape[1], shape[0], 1, gdal.GDT_Int32)
    ds.SetGeoTransform((box[0], gold.CELL, 0, box[3], 0, -gold.CELL))
    ds.SetProjection(sr.ExportToWkt())
    mem = ogr.GetDriverByName("Memory").CreateDataSource("m")
    lyr = mem.CreateLayer("m", sr, ogr.wkbUnknown)
    lyr.CreateField(ogr.FieldDefn("n", ogr.OFTInteger))
    for geom, n in rows:
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetField(0, n)
        f.SetGeometry(geom)
        lyr.CreateFeature(f)
    gdal.RasterizeLayer(ds, [1], lyr, options=["ATTRIBUTE=n"] + (["ALL_TOUCHED=TRUE"] if touched else []))
    return ds.ReadAsArray()


def distance(mask):
    return ndimage.distance_transform_edt(~mask) * gold.CELL if mask.any() else None


def read(path, sites):
    ds = ogr.Open(path)
    units, lines = ds.GetLayerByName("unidades"), ds.GetLayerByName("estructuras")
    sr, wgs = units.GetSpatialRef(), osr.SpatialReference()
    wgs.ImportFromEPSG(4326)
    for s in (sr, wgs):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    x0, x1, y0, y1 = units.GetExtent()
    c = gold.CELL
    box = [np.floor(x0 / c) * c, np.floor(y0 / c) * c, np.ceil(x1 / c) * c, np.ceil(y1 / c) * c]
    shape = int((box[3] - box[1]) / c), int((box[2] - box[0]) / c)
    rows, kinds, numbers, names = [], [0], [0], {}
    for i, f in enumerate(units, 1):
        key, desc = f["clave"] or "", f["descripcion"] or ""
        rows.append((f.GetGeometryRef().Clone(), i))
        kinds.append(gold.kind(key, desc))
        numbers.append(names.setdefault(key or desc, len(names) + 1))
    index = burn(rows, box, shape, sr)
    rock, unit = np.array(kinds)[index], np.array(numbers)[index]
    faults = [(f.GetGeometryRef().Clone(), 1) for f in lines or [] if gold.FAULT.match(f["tipo"] or "")]
    fault = burn(faults, box, shape, sr, True) > 0
    parts = gold.features(rock, gold.contacts(unit, rock), distance(rock == gold.INTRUSIVE), distance(fault))
    seen, there = np.zeros(shape, bool), osr.CoordinateTransformation(wgs, sr)
    for lon, lat in sites:
        x, y, _z = there.TransformPoint(lon, lat)
        r, k = int((box[3] - y) // c), int((x - box[0]) // c)
        if 0 <= r < shape[0] and 0 <= k < shape[1]:
            seen[r, k] = True
    ok = gold.visible(rock)
    near = ndimage.distance_transform_edt(~seen) <= NEAR_CELLS if seen.any() else seen      # la etiqueta queda a unos cientos de metros del sitio
    return {"x": np.stack([parts[k] for k in gold.FEATURES], -1), "ok": ok, "sites": seen & ok, "near": near, "at": np.mean(sites, axis=0)}


def sample(d, rng):
    yes, no = np.argwhere(d["near"] & d["ok"]), np.argwhere(d["ok"] & ~d["near"])
    yes, no = (a[rng.permutation(len(a))[:SAMPLE]] for a in (yes, no))
    m = np.sqrt(d["sites"].sum())                      # una carta con cien sitios no debe mandar sobre las demás
    return (np.r_[d["x"][yes[:, 0], yes[:, 1]], d["x"][no[:, 0], no[:, 1]]], np.r_[np.ones(len(yes)), np.zeros(len(no))],
            np.r_[np.full(len(yes), m / len(yes)), np.full(len(no), m / len(no))])


def fit(samples):
    x, y, w = (np.concatenate([s[i] for s in samples]) for i in range(3))
    mean, spread = x.mean(0), x.std(0)
    return mean, spread, LogisticRegression(C=0.05).fit((x - mean) / spread, y, sample_weight=w / w.mean()).coef_[0]


def main(folder, table):
    sites = {}
    with open(table, encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            sites.setdefault(r["carta"], []).append((float(r["lon"]), float(r["lat"])))
    charts = {}
    for path in sorted(glob.glob(os.path.join(folder, "*.gpkg"))):
        m = re.search(r"_([A-I]\d\d-[A-F]\d\d)_", os.path.basename(path))
        if m and m[1] in sites:
            d = read(path, sites[m[1]])
            if d["sites"].sum() >= MIN_SITES:
                charts[m[1]] = d
    rng = np.random.default_rng(0)
    samples = {k: sample(d, rng) for k, d in charts.items()}
    result = []
    for k, d in charts.items():
        away = [o for o in charts if np.hypot(*((charts[o]["at"] - d["at"]) * (105, 111))) > FAR_KM]
        mean, spread, w = fit([samples[o] for o in away])
        s = ((d["x"] - mean) / spread) @ w
        best = s >= np.quantile(s[d["ok"]], 0.8)
        result.append((roc_auc_score(d["sites"][d["ok"]], s[d["ok"]]), (best & d["sites"]).sum() / d["sites"].sum()))
    a = np.array(result)
    print("cartas %d, sitios en roca %d" % (len(charts), sum(d["sites"].sum() for d in charts.values())))
    print("AUC %.3f; el 20 %% mejor junta el %.0f %% de los sitios; cartas que no pasan del azar: %d" % (a[:, 0].mean(), 100 * a[:, 1].mean(), (a[:, 1] <= 0.2).sum()))
    mean, spread, w = fit(list(samples.values()))
    for name, values in (("WEIGHTS", w), ("MEAN", mean), ("SPREAD", spread)):
        print(name, "=", {k: round(float(v), 3) for k, v in zip(gold.FEATURES, values)})


if __name__ == "__main__":
    main(*sys.argv[1:3])
