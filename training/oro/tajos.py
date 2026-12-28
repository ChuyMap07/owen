"""Qué parte de la superficie excavada de cada tajo queda en lo mejor puntuado. Ni concesiones, ni rectángulos, ni centros.

    python training/oro/tajos.py <carpeta de .pkl> <tajos.csv> [salida.csv]

tajos.csv: mina, carta, lon, lat de cada celda de 30 m excavada (SRTM del 2000 menos Copernicus del 2011-2015: relieve que bajó más que el ruido)."""
import collections
import csv
import os
import sys

import numpy as np
from osgeo import osr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import visitas as V
from experimentos import published, read


def main(folder, table, out=None):
    pits = collections.defaultdict(list)
    with open(table, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            pits[r["mina"], r["carta"]].append((float(r["lon"]), float(r["lat"])))
    rows = []
    for (mine, key), points in sorted(pits.items()):
        if not os.path.exists(os.path.join(folder, key + ".pkl")):
            print("falta la carta", key, "de", mine)
            continue
        d = read(os.path.join(folder, key + ".pkl"))
        go = osr.CoordinateTransformation(V.raster._reference(4326), V.raster._reference(d["epsg"]))
        xy = np.array([p[:2] for p in go.TransformPoints(points)])
        x0, y1 = d["grid"][0][0], d["grid"][0][3]
        r, c = ((y1 - xy[:, 1]) // 100).astype(int), ((xy[:, 0] - x0) // 100).astype(int)
        s = published(d["x"])
        ok = d["ok"][r, c]
        v = s[d["ok"]]
        row = {"mina": mine, "carta": key, "tajo_km2": round(len(points) * 9e-4, 2), "evaluable_pct": round(100 * ok.mean())}
        for q in (5, 10, 20):
            row["en_el_%d_pct" % q] = round(100 * (ok & (s[r, c] >= np.quantile(v, 1 - q / 100))).mean())
        for name, pick in (("actual", V.current), ("nueva", V.spread)):
            p = np.array([(x0 + (b + .5) * 100, y1 - (a + .5) * 100) for a, b in pick(d, s)])
            row["visita_%s_a_m" % name] = round(float(np.hypot(p[:, None, 0] - xy[None, :, 0], p[:, None, 1] - xy[None, :, 1]).min()))
        rows.append(row)
        print(row)
    for q in (5, 10, 20):
        print("en el %d %%: media por tajo %.0f %%" % (q, np.mean([r["en_el_%d_pct" % q] for r in rows])))
    if out:
        with open(out, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main(*sys.argv[1:])
