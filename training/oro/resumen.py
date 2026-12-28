"""Resume el CSV de `experimentos.py` o `final.py`: por carta, por total, diferencias emparejadas e intervalo del 95 % remuestreando distritos.

    python training/oro/resumen.py resultados.csv control control_actual otra otra_actual …   (pares «columna base» que se comparan con la primera)
"""
import csv
import os
import re
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from visitas import bootstrap


def table(path):
    with open(path, encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    return {k: np.array([r[k] for r in rows]) if k == "carta" else np.array([float(r[k] or "nan") for r in rows]) for k in rows[0]}


def seeds(t, plan, name):
    """Media entre semillas de una columna «plan_sN_nombre»."""
    return np.mean([t[k] for k in t if re.fullmatch(re.escape(plan) + r"_s\d+_" + re.escape(name), k)], axis=0)


def compare(a, b, group, rng):
    d = b - a
    lo, hi = bootstrap(d, group, rng)
    return "%+.3f por carta [%.3f, %.3f]; gana %d, pierde %d, igual %d" % (d.mean(), lo, hi, (d > 1e-9).sum(), (d < -1e-9).sum(), (abs(d) <= 1e-9).sum())


def main(path):
    t, rng = table(path), np.random.default_rng(20261228)
    n, g, sites = len(t["carta"]), t["distrito"], t["celdas_con_sitio"]
    plans = sorted({re.match(r"(.+)_s\d+_", k)[1] for k in t if re.match(r"(.+)_s\d+_", k)}, key=lambda p: (p != "publicado", p != "control", p))
    print("%d cartas, %d distritos, %d celdas con sitio, %d sistemas" % (n, len(set(g)), sites.sum(), t["sistemas"].sum()))
    print("\nMAPA (captura: media por carta / total agrupado)\n%-15s %6s %15s %15s %15s %s" % ("", "AUC", "5 %", "10 %", "20 %", "≤20 % en el 20 %"))
    for p in plans:
        c = {q: seeds(t, p, "captura%d" % q) for q in (5, 10, 20)}
        print("%-15s %6.3f " % (p, np.nanmean(seeds(t, p, "auc"))) + " ".join("%6.1f / %5.1f" % (100 * c[q].mean(), 100 * (c[q] * sites).sum() / sites.sum()) for q in c)
              + "  %d" % (c[20] <= 0.2 + 1e-9).sum())
    print("\nVISITAS (sistemas distintos: media por carta con 5, 10 y 15 puntos; total con 15; cupos vacíos)")
    print("%-28s %s   total %.0f" % ("al azar", " ".join("%5.2f" % t["azar%d" % k].mean() for k in (5, 10, 15)), t["azar15"].sum()))
    base = seeds(t, plans[0], "actual15")
    for p in plans:
        for s in ("actual", "nueva", "ponderada"):
            if any(k.startswith(p + "_s0_" + s) for k in t):
                v = {k: seeds(t, p, "%s%d" % (s, k)) for k in (5, 10, 15)}
                print("%-28s %s   total %.0f  vacíos %.0f  %s" % (p + " + " + s, " ".join("%5.2f" % v[k].mean() for k in v), v[15].sum(),
                                                                 (15 - seeds(t, p, s + "_puntos")).sum(), compare(base, v[15], g, rng)))
    v = seeds(t, plans[0], "actual15")
    print("%s contra el azar: %s" % (plans[0], compare(t["azar15"], v, g, rng)))


if __name__ == "__main__":
    main(sys.argv[1])
