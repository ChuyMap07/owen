"""La comparación única con las cartas reservadas: alteración, separación de 1 km y candidato, contra el mismo control. Reglas en `PLAN_ALTERACION.md`.

    python training/oro/alteracion_final.py <medidas .pkl> <zonas de alteración .json> <sitios .csv> <final.csv de final.py> <salida.csv>

Cada <CARTA>.json es {"epsg": …, "zonas": [WKT, …]}, lo que deja `alteracion_leer.py`. Una carta sin ese archivo detiene la corrida: no se supone
que no tiene alteración."""
import csv
import glob
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from osgeo import ogr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import experimentos as E
import visitas as V

REACH, WEIGHT, MEAN, SPREAD = 500.0, 0.744, 0.149, 0.314       # `owen/core/alteration.py` del PR 195, sin cambios
SEED, LEAST, TIMES = 20261228, 0.15, 20000
MAPS = {"control": False, "alteracion": True}
GAPS = {"500m": 500.0, "1km": 1000.0}


def altered(d, zones, smallest=0.0):
    """Término de alteración del PR 195, en la malla de la carta."""
    shapes = [bytes(g.ExportToWkb()) for g in map(ogr.CreateGeometryFromWkt, zones) if g.GetArea() >= smallest]
    wide, n = V.raster.widen(d["grid"])
    mask = V.raster.burn(shapes, wide, d["epsg"]) > 0 if shapes else None
    if mask is None or not mask.any():
        return np.zeros(d["ok"].shape), np.zeros(d["ok"].shape, bool)
    core = np.s_[n:n + d["grid"][2], n:n + d["grid"][1]]
    near = np.exp(-V.raster.distance(mask)[core] / REACH)
    return WEIGHT * (near - MEAN) / SPREAD, mask[core]


def others(d, path):
    """Celdas con el símbolo de una mina sin oro."""
    out = np.zeros(d["ok"].shape, bool)
    with open(path, encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["au"] == "0" and r["evidencia"] == "simbolo":
                i, j = int((d["grid"][0][3] - float(r["y"])) // V.gold.CELL), int((float(r["x"]) - d["grid"][0][0]) // V.gold.CELL)
                if 0 <= i < out.shape[0] and 0 <= j < out.shape[1]:
                    out[i, j] = True
    return out & d["ok"] & ~V.site_mask(d)


def one(args):
    path, folder, places = args
    d = E.read(path)
    if d["count"] < E.MIN_SITES:
        return None
    with open(os.path.join(folder, d["key"] + ".json"), encoding="utf-8") as fh:
        z = json.load(fh)
    if z["zonas"] and int(z["epsg"]) != d["epsg"]:
        raise ValueError("%s: las zonas vienen en otro sistema de referencia" % d["key"])
    base, sites = E.published(d["x"]), V.site_mask(d)
    extra, mask = altered(d, z["zonas"])
    row = {"carta": d["key"], "celdas_con_sitio": d["count"], "sistemas": len({s["sistema"] for s in d["sites"]}), "zonas": len(z["zonas"]),
           "sitios_dentro": int((sites & mask).sum()), "esperados_dentro": float((mask & d["ok"]).sum() / d["ok"].sum() * d["count"])}
    scores = {"control": base, "alteracion": base + extra, "zonas_grandes": base + altered(d, z["zonas"], 3e6)[0]}
    plain = others(d, os.path.join(places, d["key"] + ".csv"))
    row["otras_minas"] = int(plain.sum())
    for name, s in scores.items():
        row[name + "_contra_otras"] = E.auc(s, sites | plain, sites) if plain.sum() >= 3 else np.nan
        row[name + "_auc"] = E.auc(s, d["ok"], sites)
        for q in (5, 10, 20):
            row["%s_captura%d" % (name, q)] = V.capture(s, d["ok"], sites, q / 100)[0]
    for name in MAPS:
        for gap, metres in GAPS.items():
            V.GAP = metres
            p = V.current(d, scores[name])
            row["%s_%s_puntos" % (name, gap)] = len(p)
            for n in (5, 10, 15):
                row["%s_%s_%d" % (name, gap, n)] = V.reached(d, p[:n])
    V.GAP = 500.0
    row.update(E.azar((d, int.from_bytes(d["key"].encode(), "big") % 2 ** 32)))
    return row


def by_district(d, group):
    names = np.unique(group)
    return np.array([(d[group == g].sum(), (group == g).sum()) for g in names])


def holm(p):
    order, out, top = np.argsort(p), np.zeros(len(p)), 0
    for i, k in enumerate(order):
        top = max(top, min(1, p[k] * (len(p) - i)))
        out[k] = top
    return out


def test(d, group):
    """Media por carta, intervalo del 95 % sacando distritos con repetición y p de dos colas cambiando el signo de distritos completos."""
    lo, hi = V.bootstrap(d, group, np.random.default_rng(SEED))
    s = by_district(d, group)[:, 0]
    flip = np.random.default_rng(SEED).choice((-1, 1), (TIMES, len(s))) @ s
    return d.mean(), lo, hi, (1 + (np.abs(flip) >= abs(s.sum()) - 1e-9).sum()) / (TIMES + 1)


def main(folder, zones, places, final, out):
    files = sorted(glob.glob(os.path.join(folder, "*.pkl")))
    with ProcessPoolExecutor(4) as ex:
        rows = [r for r in ex.map(one, [(f, zones, places) for f in files], chunksize=4) if r]
    with open(final, encoding="utf-8-sig") as fh:
        first = {r["carta"]: r for r in csv.DictReader(fh)}
    group = V.districts([r["carta"] for r in rows], V.sheets(), E.FAR_KM)
    if set(first) != set(group):
        raise ValueError("final.csv y las medidas no traen las mismas cartas: %s" % sorted(set(first) ^ set(group)))
    for r in rows:
        if int(float(first[r["carta"]]["control15"])) != r["control_500m_15"]:
            raise ValueError("%s: el control no coincide con el de final.py" % r["carta"])
        r["candidato_15"], r["candidato_captura20"] = float(first[r["carta"]]["candidato15"]), float(first[r["carta"]]["candidato_captura20"])
    rows = [{"carta": r["carta"], "distrito": group[r["carta"]], **r} for r in rows]
    with open(out, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    t = {k: np.array([r[k] for r in rows], float) for k in rows[0] if k != "carta"}
    g, n = t["distrito"], t["celdas_con_sitio"]
    print("%d cartas (%d con zonas), %d distritos, %d celdas con sitio, %d sistemas, %d otras minas" % (
        len(rows), (t["zonas"] > 0).sum(), len(set(g)), n.sum(), t["sistemas"].sum(), t["otras_minas"].sum()))

    def line(label, r, p, ok=None):
        print("  %-46s %+.3f por carta [%.3f, %.3f]  p %.4f%s" % (label, *r[:3], p, "" if ok is None else "  SE CONFIRMA" if ok else "  no se confirma"))
    print("PRINCIPAL. Sistemas con 15 visitas, contra el control a 500 m (p con Holm entre las cuatro)")
    arms = (("candidato (greenfield)", "candidato_15"), ("control a 1 km (greenfield)", "control_1km_15"), ("alteración (brownfield)", "alteracion_500m_15"),
            ("alteración a 1 km (brownfield)", "alteracion_1km_15"))
    got = [test(t[k] - t["control_500m_15"], g) for _l, k in arms]
    for (label, _k), r, p in zip(arms, got, holm(np.array([r[3] for r in got]))):
        line(label, r, p, bool(r[0] >= LEAST and r[1] > 0 and p < 0.05))
    r = test(t["alteracion_captura20"] - t["control_captura20"], g)
    print("SEGUNDA PREGUNTA. ¿El mapa con alteración junta más sitios en el 20 % mejor?")
    line("alteración - control, captura al 20 %", r, r[3], bool(r[0] >= 0.05 and r[1] > 0 and r[3] < 0.05))
    print("DESCRIPTIVO")
    r = test(t["alteracion_1km_15"] - t["alteracion_500m_15"], g)
    line("con alteración, 1 km contra 500 m", r, r[3])
    print("Mapa: AUC | captura al 5, 10 y 20 %, media por carta / total (sitios) | cartas que no pasan del azar | oro contra otras minas")
    for a in ("control", "alteracion", "zonas_grandes"):
        c = {q: t["%s_captura%d" % (a, q)] for q in (5, 10, 20)}
        print("  %-14s %.3f | " % (a, np.nanmean(t[a + "_auc"])) + "  ".join("%.1f / %.1f (%d)" % (100 * v.mean(), 100 * (v * n).sum() / n.sum(), round((v * n).sum())) for v in c.values())
              + " | %d | %.3f" % ((c[20] <= 0.2 + 1e-9).sum(), np.nanmean(t[a + "_contra_otras"])))
    print("  sitios dentro de zonas %d, esperados %.1f" % (t["sitios_dentro"].sum(), t["esperados_dentro"].sum()))
    print("Sistemas alcanzados con 5, 10 y 15 visitas")
    print("  %-18s %s" % ("azar", "  ".join("%.0f" % t["azar%d" % k].sum() for k in (5, 10, 15))))
    for a in MAPS:
        for gap in GAPS:
            print("  %-18s %s | cupos vacíos %d" % (a + " " + gap, "  ".join("%d" % t["%s_%s_%d" % (a, gap, k)].sum() for k in (5, 10, 15)), (15 - t["%s_%s_puntos" % (a, gap)]).sum()))


if __name__ == "__main__":
    main(*sys.argv[1:6])
