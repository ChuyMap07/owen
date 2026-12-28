"""La comparación única de `PLAN.md`: control y candidato en cartas que nadie había usado.

    python training/oro/final.py <carpeta de .pkl> <carpeta de .gpkg> <salida.csv>"""
import csv
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candidato as C
import experimentos as E
import resumen
import tipos as T
import visitas as V

REACH = 700.0
ARMS = ("control", "solo_seleccion", "solo_mapa", "candidato", "tal_cual")


def one(args):
    path, charts, model, index = args
    d = T.one((path, charts), every=True)
    old, new = E.published(d["x"]), C.score(d, model)
    asis = V.load(d["key"], os.path.join(charts, d["key"] + ".gpkg"), None, index, is_fault=lambda t: bool(V.pros.FAULT.match(t or "")))
    sheet = max(1, int(d["inside"].sum()))
    row = {"carta": d["key"], "celdas_con_sitio": d["count"], "sistemas": len({q["sistema"] for q in d["sites"]}), "sitios": len(d["sites"]),
           "sin_evaluar_pct": round(100 * (1 - d["ok"].sum() / sheet), 1), "se_abstiene": int(not V.gold.contrast(old, d["ok"]))}
    points = dict.fromkeys(ARMS, [])
    if not row["se_abstiene"]:
        points = {"control": V.current(d, old), "solo_seleccion": V.spread(d, old, reach=REACH), "solo_mapa": V.current(d, new),
                  "candidato": V.spread(d, new, reach=REACH), "tal_cual": V.current(d, E.published(asis["x"]))}
    for name, p in points.items():
        row[name + "_puntos"] = len(p)
        for n in (5, 10, 15):
            row["%s%d" % (name, n)] = V.reached(d, p[:n])
        for r in (300, 1000):
            row["%s15_a_%d_m" % (name, r)] = V.reached(d, p, radius=r)
        row[name + "15_simbolo"] = V.reached(d, p, only="simbolo")
    if d["count"]:
        sites = V.site_mask(d)
        for name, s in (("control", old), ("candidato", new), ("tal_cual", E.published(asis["x"]))):
            row[name + "_auc"] = E.auc(s, d["ok"], sites)
            for q in (5, 10, 20):
                row["%s_captura%d" % (name, q)], row["%s_area%d" % (name, q)] = V.capture(s, d["ok"], sites, q / 100)
        row.update(E.azar((d, int.from_bytes(d["key"].encode(), "big") % 2 ** 32)))
    return row


def main(folder, charts, out):
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "candidato.json"), encoding="utf-8") as fh:
        model = json.load(fh)
    index = V.sheets()
    files = sorted(glob.glob(os.path.join(folder, "*.pkl")))
    with ProcessPoolExecutor(4) as ex:
        rows = list(ex.map(one, [(f, charts, model, index) for f in files], chunksize=4))
    blank = [r for r in rows if r["celdas_con_sitio"] < E.MIN_SITES]
    rows = [r for r in rows if r["celdas_con_sitio"] >= E.MIN_SITES]
    if blank:
        print("%d cartas con menos de %d celdas con sitio: %.0f %% de la hoja sin evaluar en promedio, %d sin una sola propuesta, %d sin contraste" % (
            len(blank), E.MIN_SITES, np.mean([r["sin_evaluar_pct"] for r in blank]), sum(not r["control_puntos"] for r in blank), sum(r["se_abstiene"] for r in blank)))
        with open(out[:-4] + "_sin_sitios.csv", "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, list(blank[0]), extrasaction="ignore")
            w.writeheader()
            w.writerows(blank)
    if not rows:
        return
    group = V.districts([r["carta"] for r in rows], index, E.FAR_KM)
    rows = [{"carta": r["carta"], "distrito": group[r["carta"]], **r} for r in rows]
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    t = {k: np.array([r[k] for r in rows], float) for k in rows[0] if k != "carta"}
    say = lambda a, b: resumen.compare(t[a], t[b], t["distrito"], np.random.default_rng(20261228))
    print("%d cartas, %d distritos, %d celdas con sitio, %d sistemas" % (len(rows), len(set(group.values())), t["celdas_con_sitio"].sum(), t["sistemas"].sum()))
    print("PRINCIPAL  candidato - control:", say("control15", "candidato15"))
    print("candidato - solo_seleccion:    ", say("solo_seleccion15", "candidato15"))
    print("solo_seleccion - control:      ", say("control15", "solo_seleccion15"))
    print("solo_mapa - control:           ", say("control15", "solo_mapa15"))
    print("control - azar:                ", say("azar15", "control15"))
    print("candidato - azar:              ", say("azar15", "candidato15"))
    print("candidato - tal_cual:          ", say("tal_cual15", "candidato15"))
    print("\n%-15s 5, 10 y 15 puntos: media por carta (total) | a 300 m, a 1000 m y sólo símbolos con 15 | cupos vacíos" % "")
    for a in ("azar",) + ARMS:
        text = "  ".join("%.2f (%d)" % (t["%s%d" % (a, n)].mean(), round(t["%s%d" % (a, n)].sum())) for n in (5, 10, 15))
        if a != "azar":
            text += " | %d  %d  %d | %d" % (*(t[a + "15_" + n].sum() for n in ("a_300_m", "a_1000_m", "simbolo")), (15 - t[a + "_puntos"]).sum())
        print("%-15s %s" % (a, text))
    n = t["celdas_con_sitio"]
    print("\n%-15s AUC   captura al 5, 10 y 20 %%: media por carta / total agrupado (sitios) | cartas que no pasan del azar" % "")
    for a in ("control", "candidato", "tal_cual"):
        c = {q: t["%s_captura%d" % (a, q)] for q in (5, 10, 20)}
        print("%-15s %.3f " % (a, np.nanmean(t[a + "_auc"])) + "  ".join("%.1f / %.1f (%d)" % (100 * v.mean(), 100 * (v * n).sum() / n.sum(), round((v * n).sum())) for v in c.values())
              + " | %d" % (c[20] <= 0.2 + 1e-9).sum())
    print("superficie sin evaluar: %.0f %% en promedio" % t["sin_evaluar_pct"].mean())


if __name__ == "__main__":
    main(*sys.argv[1:4])
