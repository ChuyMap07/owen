"""Mapas de las cartas donde más cambian los puntos: dos paneles por carta, con el mismo fondo.

    python training/oro/mapas.py salida.png <carpeta de .pkl> <carpeta de .gpkg> CLAVE [CLAVE …]   control contra candidato
    python training/oro/mapas.py salida.png <pkl antes> <pkl después> TITULO1 TITULO2    la misma carta con dos lectores"""
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import ListedColormap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import candidato as C
import experimentos as E
import tipos as T
import visitas as V

LEVELS = ListedColormap(["#ffffff", "#ece9e2", "#f3dfa6", "#e3a93c"])
FOUND, POINT, MISS = "#0b6e4f", "#1f4e9e", "#8a8a8a"


def panel(ax, d, title, pick, score):
    s = score(d)
    place = V.pros.rank(s, d["ok"])
    level = np.where(d["ok"], 1 + (place >= 0.80) + (place >= 0.95), 0)
    h, w = level.shape
    ax.imshow(level, cmap=LEVELS, vmin=0, vmax=3, extent=(0, w / 10, 0, h / 10), interpolation="nearest")
    if d["to_fault"] is not None:
        ax.contourf(np.arange(w) / 10 + 0.05, h / 10 - np.arange(h) / 10 - 0.05, d["to_fault"] <= 0, levels=[0.5, 1.5], colors=["#b9b2a6"], alpha=0.8)
    p = pick(d, s)
    x0, y0 = d["grid"][0][0], d["grid"][0][1]
    xy = np.array([((c + 0.5) / 10, (h - r - 0.5) / 10) for r, c in p]).reshape(-1, 2)
    hit = set()
    for q in d["sites"]:
        a, b = (q["x"] - x0) / 1000, (q["y"] - y0) / 1000
        if len(xy) and np.hypot(xy[:, 0] - a, xy[:, 1] - b).min() * 1000 <= V.RADIUS[q["evidencia"]]:
            hit.add(q["sistema"])
    for q in d["sites"]:
        good = q["sistema"] in hit
        ax.plot((q["x"] - x0) / 1000, (q["y"] - y0) / 1000, "D", ms=5, mfc=FOUND if good else "white", mec=FOUND if good else MISS, mew=1.2)
    ax.plot(xy[:, 0], xy[:, 1], "o", ms=9, mfc="none", mec=POINT, mew=1.8)
    n = "" if not d["sites"] else ": %d sistemas" % V.reached(d, p)
    ax.set_title(title + n, fontsize=11, loc="left")
    ax.set(xlim=(0, w / 10), ylim=(0, h / 10), aspect="equal")
    ax.tick_params(labelsize=8, length=2, colors="#666666")
    for side in ax.spines.values():
        side.set_color("#cccccc")
    return p


def main(out, *args):
    if args[0].endswith(".pkl"):
        a, b = E.read(args[0]), E.read(args[1])
        plain = lambda d: E.published(d["x"])
        jobs = [(a, args[2], V.current, plain), (b, args[3], V.current, plain)]
    else:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "candidato.json"), encoding="utf-8") as fh:
            model = json.load(fh)
        jobs = []
        for k in args[2:]:
            d = T.one((os.path.join(args[0], k + ".pkl"), args[1]), every=True)
            jobs += [(d, k + ", control", V.current, lambda d: E.published(d["x"])),
                     (d, k + ", candidato", lambda d, s: V.spread(d, s, reach=700.0), lambda d: C.score(d, model))]
    rows = (len(jobs) + 3) // 4 if len(jobs) > 2 else 1
    cols = min(4, len(jobs))
    fig, axes = plt.subplots(rows, cols, figsize=(4.4 * cols, 4.0 * rows + 0.7), squeeze=False, layout="constrained")
    for ax, (d, title, pick, score) in zip(axes.flat, jobs):
        panel(ax, d, title, pick, score)
    for ax in axes.flat[len(jobs):]:
        ax.axis("off")
    sites = any(d["sites"] for d, _t, _p, _s in jobs)
    keys = [Patch(color="#e3a93c", label="5 % mejor puntuado"), Patch(color="#f3dfa6", label="20 % mejor"), Patch(color="#ece9e2", label="resto de la roca"),
            Line2D([], [], color="#b9b2a6", lw=2, label="fallas"), Line2D([], [], marker="o", ls="", ms=9, mfc="none", mec=POINT, mew=1.8, label="visita propuesta")]
    if sites:
        keys += [Line2D([], [], marker="D", ls="", mfc=FOUND, mec=FOUND, label="sitio Au alcanzado"), Line2D([], [], marker="D", ls="", mfc="white", mec=MISS, label="sitio Au no alcanzado")]
    fig.legend(handles=keys, loc="outside lower center", ncol=4, fontsize=9, frameon=False)
    fig.text(0.01, 0.01, "Ejes en kilómetros", fontsize=9, color="#666666")
    fig.savefig(out, dpi=130)


if __name__ == "__main__":
    main(*sys.argv[1:])
