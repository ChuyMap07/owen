"""Qué parte de la superficie excavada de cada tajo queda en lo mejor puntuado. Ni concesiones, ni rectángulos, ni centros.

    python training/oro/tajos.py <carpeta de .pkl> <carpeta de .gpkg> <tajos.csv> [salida.csv]

tajos.csv: mina, carta, lon, lat de cada celda de 30 m excavada (SRTM del 2000 menos Copernicus del 2011-2015: relieve que bajó más que el ruido)."""
import collections
import csv
import json
import os
import sys

import numpy as np
from osgeo import osr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candidato as C
import tipos as T
import visitas as V
from experimentos import published


def main(folder, charts, table, out=None):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "candidato.json"), encoding="utf-8") as fh:
        model = json.load(fh)
    pits = collections.defaultdict(list)
    with open(table, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            pits[r["mina"], r["carta"]].append((float(r["lon"]), float(r["lat"])))
    rows = []
    for (mine, key), points in sorted(pits.items()):
        if not os.path.exists(os.path.join(folder, key + ".pkl")):
            print("falta la carta", key, "de", mine)
            continue
        d = T.one((os.path.join(folder, key + ".pkl"), charts), every=True)
        go = osr.CoordinateTransformation(V.raster._reference(4326), V.raster._reference(d["epsg"]))
        xy = np.array([p[:2] for p in go.TransformPoints(points)])
        x0, y1 = d["grid"][0][0], d["grid"][0][3]
        r, c = ((y1 - xy[:, 1]) // 100).astype(int), ((xy[:, 0] - x0) // 100).astype(int)
        ok = d["ok"][r, c]
        row = {"mina": mine, "carta": key, "tajo_km2": round(len(points) * 9e-4, 2), "evaluable_pct": round(100 * ok.mean())}
        for name, s, pick in (("control", published(d["x"]), V.current), ("candidato", C.score(d, model), lambda d, s: V.spread(d, s, reach=700.0))):
            for q in (5, 10, 20):
                row["%s_en_el_%d_pct" % (name, q)] = round(100 * (ok & (s[r, c] >= np.quantile(s[d["ok"]], 1 - q / 100))).mean())
            p = np.array([(x0 + (b + .5) * 100, y1 - (a + .5) * 100) for a, b in pick(d, s)])
            row[name + "_visita_a_m"] = round(float(np.hypot(p[:, None, 0] - xy[None, :, 0], p[:, None, 1] - xy[None, :, 1]).min()))
        rows.append(row)
        print(row)
    for name in ("control", "candidato"):
        print(name, *("en el %d %%: %.0f %% de cada tajo en promedio;" % (q, np.mean([r["%s_en_el_%d_pct" % (name, q)] for r in rows])) for q in (5, 10, 20)),
              "con una visita a 500 m o menos: %d de %d" % (sum(r[name + "_visita_a_m"] <= 500 for r in rows), len(rows)))
    if out:
        with open(out, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, list(rows[0]))
            w.writeheader()
            w.writerows(rows)


if __name__ == "__main__":
    main(*sys.argv[1:])
