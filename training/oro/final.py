"""La comparación única de `PLAN.md`: control y candidato en cartas que nadie había usado.

    python training/oro/final.py <carpeta de .pkl> <salida.csv>"""
import csv
import glob
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import experimentos as E
import resumen
import visitas as V

REACH = 700.0


def one(path):
    d = E.read(path)
    s = E.published(d["x"])
    sheet = max(1, int(d["inside"].sum()))
    row = {"carta": d["key"], "celdas_con_sitio": d["count"], "sistemas": len({q["sistema"] for q in d["sites"]}), "sitios": len(d["sites"]),
           "sin_evaluar_pct": round(100 * (1 - d["ok"].sum() / sheet), 1)}
    points = {"control": V.current(d, s), "candidato": V.spread(d, s, reach=REACH)} if V.gold.contrast(s, d["ok"]) else {"control": [], "candidato": []}
    for name, p in points.items():
        row[name + "_puntos"] = len(p)
        for n in (5, 10, 15):
            row["%s%d" % (name, n)] = V.reached(d, p[:n])
        for r in (300, 1000):
            row["%s15_a_%d_m" % (name, r)] = V.reached(d, p, radius=r)
        row[name + "15_simbolo"] = V.reached(d, p, only="simbolo")
    if d["count"]:
        sites = V.site_mask(d)
        row["auc"] = E.auc(s, d["ok"], sites)
        for q in (5, 10, 20):
            row["captura%d" % q], row["area%d" % q] = V.capture(s, d["ok"], sites, q / 100)
        row.update(E.azar((d, int.from_bytes(d["key"].encode(), "big") % 2 ** 32)))
    return row


def main(folder, out):
    with ProcessPoolExecutor(4) as ex:
        rows = list(ex.map(one, sorted(glob.glob(os.path.join(folder, "*.pkl"))), chunksize=4))
    blank = [r for r in rows if r["celdas_con_sitio"] < E.MIN_SITES]
    rows = [r for r in rows if r["celdas_con_sitio"] >= E.MIN_SITES]
    group = V.districts([r["carta"] for r in rows], V.sheets(), E.FAR_KM)
    rows = [{"carta": r["carta"], "distrito": group[r["carta"]], **r} for r in rows]
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    t = {k: np.array([r[k] for r in rows], float) for k in rows[0] if k != "carta"}
    rng = np.random.default_rng(20261228)
    print("%d cartas, %d distritos, %d celdas con sitio, %d sistemas; %d cartas no llegan a %d celdas con sitio" % (
        len(rows), len(set(group.values())), t["celdas_con_sitio"].sum(), t["sistemas"].sum(), len(blank), E.MIN_SITES))
    print("PRINCIPAL, 15 puntos: control %.2f, candidato %.2f, azar %.2f por carta (totales %d, %d, %.0f)" % (
        t["control15"].mean(), t["candidato15"].mean(), t["azar15"].mean(), t["control15"].sum(), t["candidato15"].sum(), t["azar15"].sum()))
    print("  candidato - control:", resumen.compare(t["control15"], t["candidato15"], t["distrito"], rng))
    print("  control - azar:     ", resumen.compare(t["azar15"], t["control15"], t["distrito"], rng))
    print("  cupos vacíos: control %d, candidato %d" % ((15 - t["control_puntos"]).sum(), (15 - t["candidato_puntos"]).sum()))
    for n in ("5", "10", "15_a_300_m", "15_a_1000_m", "15_simbolo"):
        print("  descriptivo, %s: control %d, candidato %d; %s" % (n, t["control" + n].sum(), t["candidato" + n].sum(),
                                                                 resumen.compare(t["control" + n], t["candidato" + n], t["distrito"], rng)))
    print("MAPA: AUC %.3f; " % np.nanmean(t["auc"]) + "; ".join("%d %%: %.1f %% por carta, %.1f %% del total (%d de %d)" % (
        q, 100 * t["captura%d" % q].mean(), 100 * (t["captura%d" % q] * t["celdas_con_sitio"]).sum() / t["celdas_con_sitio"].sum(),
        round((t["captura%d" % q] * t["celdas_con_sitio"]).sum()), t["celdas_con_sitio"].sum()) for q in (5, 10, 20)))
    print("  cartas que no pasan del azar en el 20 %%: %d; superficie sin evaluar: %.0f %% en promedio" % ((t["captura20"] <= 0.2).sum(), t["sin_evaluar_pct"].mean()))


if __name__ == "__main__":
    main(*sys.argv[1:3])
