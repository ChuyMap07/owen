"""Sitios de una carta del SGM: el rótulo de sustancias («Au,Ag»), su nombre y el símbolo de mina que le toca.

    python training/oro/sitios.py carta.pdf carta.json salida.csv

carta.json es lo que deja el lector de Owen: hoja en puntos (frame), transformación (T), desplazamiento de datum (shift) y EPSG de ida y vuelta.
El rótulo va a unos 570 m de su mina, así que la posición es la del símbolo; si no se reconoce, la del rótulo, y se dice en «evidencia».
El reconocimiento de símbolos es del hilo «Revisar sitios con oro no detectados»."""
import csv
import json
import math
import os
import re
import sys

import numpy as np
import pymupdf
from osgeo import osr

ELEMENTS = re.compile(r"(?:[A-Z][a-z]{0,2}\.?\s*,\s*)*(?:Au|Ag|Pb|Zn|Cu|Fe|Mn|Hg|Sb|Sn|W|Mo|U|F|Ba|S|As|Bi|Ni|Co|Cr|Ti|Fl|Ca|Si|Al|Cd|Te|V|Mg|P|Cz|Ar|Sr|Ta|Li|Pt)"
                      r"(?:\s*,\s*[A-Z][a-z]{0,2}\.?)*")
REACH, LEADER = 32, 7            # puntos entre el símbolo y el borde del rótulo; entre el símbolo y la punta de la línea guía (1 pt = 17.6 m)


def symbols(drawings):
    """(x, y, forma) de los picos cruzados llenos o de contorno, los tajos, las barras de veta y los puntos."""
    heads, found, strokes = [], [], []
    for d in drawings:
        r, n, dark = d["rect"], len(d["items"]), d.get("fill")
        w, h, middle = r.width, r.height, ((d["rect"].x0 + d["rect"].x1) / 2, (d["rect"].y0 + d["rect"].y1) / 2)
        if d["type"] in ("f", "fs") and dark and max(dark) < 0.35:
            if d["type"] == "fs" and 25 <= n <= 50 and 11 < w < 19 and 11 < h < 19:
                found.append((*middle, "grande"))
            elif d["type"] == "f" and n <= 5 and 9 < h < 12.5 and 5 < w < 9.5:
                found.append((*middle, "barra"))
            elif d["type"] == "fs" and 15 <= n <= 30 and 1.3 < w < 2.8 and 1.3 < h < 2.8:
                found.append((*middle, "punto"))
            elif 9 <= n <= 16 and 5 < w < 9 and 4 < h < 7:
                heads.append(tuple(round(v, 1) for v in r))
        line = d.get("color")
        if d["type"] in ("s", "fs") and line and max(line) < 0.35:
            for i in d["items"]:
                if i[0] == "l":
                    a, b = sorted(((i[1].x, i[1].y), (i[2].x, i[2].y)), key=lambda p: p[0])
                    if 1.5 < b[0] - a[0] < 3.4 and 1 < abs(b[1] - a[1]) < 2.9:
                        strokes.append((*a, *b))
    picks = []
    heads = sorted(set(heads))
    for i, a in enumerate(heads):                           # las dos cabezas del pico lleno
        picks += [((a[2] + b[0]) / 2, min(a[1], b[1]) + 7.5, "llena") for b in heads[i + 1:] if abs(a[1] - b[1]) < 1 and -1.2 < b[0] - a[2] < 2.2]
    s = np.array(strokes).reshape(-1, 4)                    # el pico de contorno: un trazo que sube y otro que baja
    slope = np.abs(s[:, 2] - s[:, 0] - 2.4) < 0.35
    up, down = s[slope & (np.abs(s[:, 3] - s[:, 1] + 1.9) < 0.35)], s[slope & (np.abs(s[:, 3] - s[:, 1] - 1.9) < 0.35)]
    picks += [(u[2] + 0.25, u[3] + 8, "contorno") for u in up if ((np.abs(down[:, 0] - u[2] - 0.5) < 0.35) & (np.abs(down[:, 1] - u[3]) < 0.35)).any()]
    out = []
    for m in picks + [m for k in ("grande", "barra", "punto") for m in found if m[2] == k]:
        if all(math.hypot(m[0] - o[0], m[1] - o[1]) > 4 for o in out):
            out.append(m)
    return out


def leaders(drawings):
    """Líneas que pueden llevar de un rótulo a su símbolo, en los dos sentidos."""
    out = []
    for d in drawings:
        line = d.get("color")
        if d["type"] in ("s", "fs") and line and max(line) < 0.35:
            for i in d["items"]:
                if i[0] == "l" and 12 < math.hypot(i[2].x - i[1].x, i[2].y - i[1].y) < 220:
                    out += [(i[1].x, i[1].y, i[2].x, i[2].y), (i[2].x, i[2].y, i[1].x, i[1].y)]
    return np.array(out).reshape(-1, 4)


def labels(page, frame):
    """Rótulos de sustancias dentro de la hoja: centro, renglones, texto, nombre y clase."""
    lines = [(b["bbox"], "".join(s["text"] for s in b["spans"]).strip()) for t in page.get_text("dict")["blocks"] for b in t.get("lines", [])]
    out = []
    for box, text in lines:
        if not (frame[0] < box[0] < frame[2] and frame[1] < box[1] < frame[3]) or ("," not in text and not re.fullmatch(r"[A-Z][a-z]?", text)) or not ELEMENTS.fullmatch(text):
            continue
        cx = (box[0] + box[2]) / 2
        close = [(y, q) for y, q in lines if abs((y[0] + y[2]) / 2 - cx) < 14]
        name = [(y, q) for y, q in close if 0 < box[1] - y[1] < 10 and q != text]
        kind = [(y, q) for y, q in close if 0 < y[1] - box[1] < 10 and q.startswith("(")]
        if "," not in text and not kind:                    # un «Au» suelto sin «(VT,07,OX)» debajo puede ser otra cosa
            continue
        out.append({"centro": (cx, (box[1] + box[3]) / 2), "renglones": [box] + [y for y, _q in name[-1:] + kind[:1]], "sustancias": text,
                    "nombre": name[-1][1] if name else "", "clase": kind[0][1] if kind else ""})
    return out


def pair(rows, marks, lines):
    """{rótulo: símbolo}. Primero por su línea guía; luego el más cercano. Cada símbolo va con un solo rótulo."""
    out, taken = {}, set()
    p = np.array([m[:2] for m in marks]).reshape(-1, 2)
    if len(p) and len(lines):
        for i, r in enumerate(rows):
            best = None
            for x0, y0, x1, y1 in r["renglones"]:
                level = np.abs(lines[:, 1] - (y0 + y1) / 2) < 3
                right = (lines[:, 0] > x1 - 1) & (lines[:, 0] < x1 + 6) & (lines[:, 2] > lines[:, 0] - 3)
                left = (lines[:, 0] < x0 + 1) & (lines[:, 0] > x0 - 6) & (lines[:, 2] < lines[:, 0] + 3)
                for tip in lines[level & (right | left)][:, 2:]:
                    d = np.hypot(*(p - tip).T)
                    j = int(d.argmin())
                    if d[j] < LEADER and j not in taken and (best is None or d[j] < best[0]):
                        best = d[j], j
            if best:
                out[i] = best[1]
                taken.add(best[1])
    options = []
    for i, r in enumerate(rows):
        b = np.array(r["renglones"])
        x0, y0, x1, y1 = b[:, 0].min(), b[:, 1].min(), b[:, 2].max(), b[:, 3].max()
        options += [(math.hypot(max(x0 - x, 0, x - x1), max(y0 - y, 0, y - y1)), i, j) for j, (x, y) in enumerate(p)]
    for d, i, j in sorted(options):
        if d > REACH:
            break
        if i not in out and j not in taken:
            out[i] = j
            taken.add(j)
    return out


def main(pdf, sheet, out):
    osr.UseExceptions()
    with open(sheet, encoding="utf-8") as fh:
        info = json.load(fh)
    t, refs = info["T"], []
    for code in (info["epsg_src"], info["epsg_out"]):
        refs.append(osr.SpatialReference())
        refs[-1].ImportFromEPSG(code)
        refs[-1].SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    go = osr.CoordinateTransformation(*refs)

    def ground(p):
        x, y = t[0] * p[0] + t[1] * p[1] + t[2], t[3] * p[0] + t[4] * p[1] + t[5]
        return (x + info["shift"][0], y + info["shift"][1]) if info["shift"] else go.TransformPoint(x, y)[:2]

    page = pymupdf.open(pdf)[0]
    drawings = page.get_drawings()
    rows, marks = labels(page, info["frame"]), symbols(drawings)
    mine = pair(rows, marks, leaders(drawings))
    key = os.path.basename(out)[:-4]
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow("carta nombre sustancias clase au x y evidencia dist_rotulo_m x_rotulo y_rotulo epsg".split())
        for i, r in enumerate(rows):
            a = ground(r["centro"])
            p = ground(marks[mine[i]]) if i in mine else a
            w.writerow([key, r["nombre"], r["sustancias"], r["clase"], int(bool(re.search(r"\bAu\b", r["sustancias"]))), round(p[0], 1), round(p[1], 1),
                        "simbolo" if i in mine else "rotulo", round(math.dist(p, a)) if i in mine else "", round(a[0], 1), round(a[1], 1), info["epsg_out"]])
    print(key, len(rows), "rótulos,", len(marks), "símbolos,", len(mine), "parejas", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:4])
