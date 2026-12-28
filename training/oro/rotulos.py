"""Qué evidencia de oro hay detrás de cada positivo: rótulo con «Au», símbolo de mina, relleno encima, celdas repetidas y sistemas.

    python training/oro/rotulos.py <carpeta de .pkl> <carpeta de sitios .csv> salida.csv"""
import collections
import csv
import glob
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from experimentos import read
from visitas import gold


def main(folder, sites, out):
    rows, far = [], []
    for path in sorted(glob.glob(os.path.join(folder, "*.pkl"))):
        d = read(path)
        with open(os.path.join(sites, d["key"] + ".csv"), encoding="utf-8") as fh:
            all_ = list(csv.DictReader(fh))
        gold_ = [r for r in all_ if r["au"] == "1"]
        far += [float(r["dist_rotulo_m"]) for r in gold_ if r["dist_rotulo_m"]]
        h, w = d["ok"].shape
        n = collections.Counter()
        cells = set()
        for s in d["sites"]:
            i, j = s["cell"]
            if not (0 <= i < h and 0 <= j < w and d["inside"][i, j]):
                n["fuera_de_la_hoja"] += 1
            elif d["rock"][i, j] == gold.COVER:
                n["sobre_relleno"] += 1
            elif not d["ok"][i, j]:
                n["en_orilla_de_roca"] += 1
            elif s["cell"] in cells:
                n["misma_celda"] += 1
            else:
                cells.add(s["cell"])
                n["utiles"] += 1
        rows.append({"carta": d["key"], "sitios_minerales": len(all_), "con_Au_escrito": len(gold_), "otras_sustancias": len(all_) - len(gold_),
                     "con_simbolo": sum(r["evidencia"] == "simbolo" for r in gold_), "solo_rotulo": sum(r["evidencia"] == "rotulo" for r in gold_),
                     **{k: n[k] for k in ("fuera_de_la_hoja", "sobre_relleno", "en_orilla_de_roca", "misma_celda", "utiles")},
                     "sistemas": len({s["sistema"] for s in d["sites"]}), "roca_evaluable_pct": round(100 * d["ok"].sum() / max(1, d["inside"].sum()), 1)})
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "cartas", {k: sum(r[k] for r in rows) for k in rows[0] if k not in ("carta", "roca_evaluable_pct")})
    print("del rótulo a su símbolo, metros (10, 50 y 90 %):", np.percentile(far, (10, 50, 90)).round())


if __name__ == "__main__":
    main(*sys.argv[1:])
