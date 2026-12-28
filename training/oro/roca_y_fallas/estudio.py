"""Ajusta y comprueba el mapa de oro «por roca y fallas» (`owen/core/gold_rocks.py`) con las minas de oro marcadas en las cartas del SGM.

    python estudio.py medir minas.csv carpeta_de_cartas[,otra] medidas      # GDAL y numpy: un .npz por carta
    python estudio.py ajustar medidas                                       # scikit-learn: pesos con las cartas «ajuste», acierto en las «prueba»

`partes.csv` dice qué carta va en cada parte: distritos completos (cuadros de 1° x 2°) apartados al azar antes de mirar nada; las de ajuste quedan a 60 km o más
de las de prueba. `minas.csv` sale de los símbolos de las cartas (columnas carta, lat, lon, minerales, situacion)."""
import csv
import glob
import os
import sys
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", ".."))
from owen.core import gold_raster as raster
from owen.core import gold_rocks as rocks
from owen.core import gold_sites as gold

SAMPLE = 15000                  # celdas de roca al azar por carta: bastan para saber en qué lugar queda una mina
MINES = ("produccion", "abandonada", "reactivacion")


def parts():
    with open(os.path.join(HERE, "partes.csv"), encoding="utf-8") as fh:
        return {r["carta"]: r for r in csv.DictReader(fh)}


def chart(path):
    """(unidades con edad, líneas con tipo y largo, malla, EPSG) de una carta vectorizada."""
    from osgeo import ogr
    ds = ogr.Open(path)
    layer = ds.GetLayerByName("unidades")
    x0, x1, y0, y1 = layer.GetExtent()
    epsg = int(layer.GetSpatialRef().GetAuthorityCode(None))
    units = [(bytes(f.GetGeometryRef().ExportToWkb()), f["clave"] or "", f["descripcion"] or "", f["edad"] or "") for f in layer]
    names = [ds.GetLayer(i).GetName() for i in range(ds.GetLayerCount())]
    rows = [(bytes(f.GetGeometryRef().ExportToWkb()), f["tipo"] or "", f.GetGeometryRef().Length()) for f in ds.GetLayerByName("estructuras")] if "estructuras" in names else []
    return units, rows, raster.grid((x0, y0, x1, y1)), epsg


def measure(job):
    from osgeo import ogr, osr
    key, path, mines, out = job
    units, rows, g, epsg = chart(path)
    m = raster.measure([u[:3] for u in units], [w for w, t, _n in rows if gold.is_fault(t)], g, epsg)
    x = raster.rocks(m, units, rows, epsg)
    ok, (x0, _y0, _x1, y1) = m["ok"], g[0]
    here, there = osr.SpatialReference(), osr.SpatialReference()
    here.ImportFromEPSG(4326), there.ImportFromEPSG(epsg)
    for s in (here, there):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    move, cells = osr.CoordinateTransformation(here, there), []
    for lon, lat in mines:
        p = ogr.CreateGeometryFromWkt("POINT(%r %r)" % (lon, lat))
        p.Transform(move)
        r, c = int((y1 - p.GetY()) // gold.CELL), int((p.GetX() - x0) // gold.CELL)
        if 0 <= r < g[2] and 0 <= c < g[1] and ok[r, c]:
            cells.append(r * g[1] + c)
    free = np.flatnonzero(ok)
    if not cells or not len(free):
        return key, 0
    at = np.concatenate([cells, np.random.default_rng(int.from_bytes(key.encode(), "big") % 2 ** 32).choice(free, min(SAMPLE, len(free)), False)])
    np.savez(os.path.join(out, key + ".npz"), n=len(cells), x=np.stack([v.ravel()[at] for v in x.values()], 1), names=np.array(list(x)))
    return key, len(cells)


def place(scores, n):
    """Lugar de cada mina (las primeras `n`) dentro de la roca de su carta, de 0 a 1; los empates comparten lugar."""
    s = np.sort(scores[n:])
    return (np.searchsorted(s, scores[:n], "left") + np.searchsorted(s, scores[:n], "right")) / 2 / len(s)


def fit(data):
    from sklearn.linear_model import LogisticRegression
    rng, x, y, w = np.random.default_rng(1), [], [], []
    for n, v in data:
        rows, c = n + rng.choice(len(v) - n, min(1200, len(v) - n), False), min(n, 10)      # una carta con muchas minas no manda
        x += [v[:n], v[rows]]
        y += [np.ones(n), np.zeros(len(rows))]
        w += [np.full(n, c / n), np.full(len(rows), c / len(rows))]
    x = np.concatenate(x).astype("float64")
    mean, spread = x.mean(0), x.std(0) + 1e-6
    model = LogisticRegression(C=0.02, max_iter=500).fit((x - mean) / spread, np.concatenate(y), sample_weight=np.concatenate(w))
    return model.coef_[0], mean, spread


def study(folder):
    who, data = parts(), {}
    for path in sorted(glob.glob(os.path.join(folder, "*.npz"))):
        z = np.load(path)
        data[os.path.basename(path)[:-4]] = int(z["n"]), z["x"]
        names = [str(k) for k in z["names"]]
    train, test = ([k for k in data if who[k]["parte"] == p] for p in ("ajuste", "prueba"))
    weight, mean, spread = fit([data[k] for k in train])
    print("LEARNED = %r" % {"charts": len(train), "mines": sum(data[k][0] for k in train)})
    print("MODEL = {" + ",\n         ".join('"%s": (%.4f, %.4f, %.4f)' % row for row in zip(names, weight, mean, spread)) + "}")
    normal = lambda v: sum(gold.WEIGHTS[k] * v[:, names.index(k)] / gold.SPREAD[k] for k in gold.FEATURES)  # noqa: E731
    a = {k: place(normal(data[k][1]), data[k][0]) >= 0.8 for k in test}
    b = {k: place(((data[k][1] - mean) / spread) @ weight, data[k][0]) >= 0.8 for k in test}
    blocks, total, rng = defaultdict(list), sum(len(v) for v in a.values()), np.random.default_rng(0)
    for k in test:
        blocks[who[k]["distrito"]].append((b[k].sum() - a[k].sum(), len(a[k])))
    rows, boot = [np.array(v).sum(0) for v in blocks.values()], []
    for _ in range(2000):
        s = np.array([rows[i] for i in rng.integers(0, len(rows), len(rows))]).sum(0)
        boot.append(100.0 * s[0] / s[1])
    hits = [sum(int(v.sum()) for v in x.values()) for x in (a, b)]
    print("prueba: %d cartas, %d distritos, %d minas; mapa normal %d (%.1f %%), por roca y fallas %d (%.1f %%); mejora %+.1f [%.1f, %.1f]" % (
        len(test), len(rows), total, hits[0], 100 * hits[0] / total, hits[1], 100 * hits[1] / total, 100 * (hits[1] - hits[0]) / total, *np.percentile(boot, [2.5, 97.5])))
    with open(os.path.join(HERE, "resultado.csv"), "w", encoding="utf-8", newline="") as fh:
        out = csv.writer(fh)
        out.writerow(["carta", "distrito", "minas", "mapa_normal", "por_roca_y_fallas"])
        out.writerows([k, who[k]["distrito"], len(a[k]), int(a[k].sum()), int(b[k].sum())] for k in test)


def main():
    if sys.argv[1] == "ajustar":
        return study(sys.argv[2])
    table, folders, out = sys.argv[2], sys.argv[3].split(","), sys.argv[4]
    os.makedirs(out, exist_ok=True)
    mines = defaultdict(list)
    with open(table, encoding="utf-8-sig") as fh:
        for r in csv.DictReader(fh):
            if r["situacion"] in MINES and "Au" in r["minerales"].split(","):
                mines[r["carta"]].append((float(r["lon"]), float(r["lat"])))
    jobs = []
    for key in parts():
        path = next((p for p in (os.path.join(f, key + ".gpkg") for f in folders) if os.path.exists(p)), None)
        if path is None:
            print("falta", key)
        else:
            jobs.append((key, path, mines[key], out))
    with Pool(int(os.environ.get("NP", 3))) as pool:
        for key, n in pool.imap_unordered(measure, jobs):
            print(key, n, flush=True)


if __name__ == "__main__":
    main()
