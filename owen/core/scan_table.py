"""Tablas en páginas escaneadas (los informes viejos del SGM): se endereza la página, se encuentran las líneas de la
tabla, se borran para que no estorben al OCR y cada palabra queda en su celda.

Necesita numpy y PyMuPDF; el OCR es el de `pdfmap` (Tesseract o RapidOCR).
"""

import os
import re

DPI = 300


def _gray(page, dpi):
    import numpy as np
    import pymupdf as fitz
    s = dpi / 72.0
    pm = page.get_pixmap(matrix=fitz.Matrix(s, s), alpha=False, colorspace=fitz.csGRAY)
    return np.frombuffer(pm.samples, np.uint8).reshape(pm.height, pm.stride)[:, :pm.width].copy()


def _runs(dark, size, full=0.97):
    """Máscara de los tramos horizontales oscuros de al menos ``size`` píxeles."""
    import numpy as np
    h, w = dark.shape
    if w <= size:
        return np.zeros_like(dark)
    c = np.cumsum(np.pad(dark.astype(np.int32), ((0, 0), (1, 0))), 1)
    start = (c[:, size:] - c[:, :-size]) >= full * size
    m = np.zeros((h, w + 1), np.int32)
    m[:, :start.shape[1]] += start
    m[:, size:size + start.shape[1]] -= start
    return np.cumsum(m, 1)[:, :w] > 0


def skew(dark, most=0.02):
    """Inclinación de la página (pendiente de los renglones), la que junta más tinta en menos filas."""
    import numpy as np
    d = dark[::2, ::4].astype(np.int32)
    x = np.arange(d.shape[1]) * 4
    ys, xs = np.nonzero(d)
    best = None
    for t in np.arange(-most, most + 1e-9, 0.001):
        p = np.bincount((ys + most * x[-1] / 2 - t * x[xs] / 2 + 1).astype(np.int64)).astype(np.float64)
        score = (float((p ** 2).sum()), -abs(float(t)), float(t))
        best = score if best is None else max(best, score)
    return best[2]


def _shear(g, t):
    """Sube o baja cada columna para enderezar los renglones y corre cada fila para las verticales."""
    import numpy as np
    if abs(t) < 5e-4:
        return g
    h, w = g.shape
    out = np.full_like(g, 255)
    for x0 in range(0, w, max(1, int(1 / abs(t)))):
        x1, dy = min(w, x0 + max(1, int(1 / abs(t)))), int(round(t * x0))
        a, b = max(0, dy), min(h, h + dy)
        out[a - dy:b - dy, x0:x1] = g[a:b, x0:x1]
    g, out = out, np.full_like(g, 255)
    step = max(1, int(1 / abs(t)))
    for y0 in range(0, h, step):
        y1, dx = min(h, y0 + step), -int(round(t * y0))
        a, b = max(0, dx), min(w, w + dx)
        out[y0:y1, a - dx:b - dx] = g[y0:y1, a:b]
    return out


def _positions(count, least, near):
    """Centros de los grupos de filas (o columnas) con al menos ``least`` píxeles de línea."""
    import numpy as np
    out = []
    for i in np.nonzero(count >= least)[0]:
        if out and i - out[-1][1] <= near:
            out[-1][1] = int(i)
        else:
            out.append([int(i), int(i)])
    return [(a + b) / 2.0 for a, b in out]


def grid(page, dpi=DPI):
    """-> (imagen sin líneas, filas, columnas) en píxeles, o None si la página no tiene una tabla."""
    import numpy as np
    g = _gray(page, dpi)
    if not (g < 170).any():
        return None
    g = _shear(g, skew(g < 170))
    dark = g < 170
    across, down = _runs(dark, int(0.45 * dpi)), _runs(dark.T, int(0.3 * dpi)).T
    cols = _positions(down.sum(0), 0.12 * g.shape[0], 0.04 * dpi)
    rows = _positions(across.sum(1), 0.3 * g.shape[1], 0.03 * dpi)
    if len(cols) < 5 or len(rows) < 4:
        return None
    for m, ax in ((across, 0), (down, 1)):
        g[m | np.roll(m, 1, ax) | np.roll(m, -1, ax)] = 255
    return g, rows, cols


def _ocr(img, mode):
    import tempfile
    import pymupdf as fitz
    from . import pdfmap
    fd, path = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        fitz.Pixmap(fitz.csGRAY, img.shape[1], img.shape[0], img.tobytes(), False).save(path)
        return pdfmap._ocr_lines(path, mode)
    finally:
        os.remove(path)


def _join(ws, near):
    """Palabras de una celda en orden de lectura."""
    lines = []
    for w in sorted(ws, key=lambda w: w[2] + w[4]):
        yc = (w[2] + w[4]) / 2
        if lines and yc - lines[-1][0] < near:
            lines[-1][1].append(w)
        else:
            lines.append((yc, [w]))
    return " ".join(w[0] for _y, ln in lines for w in sorted(ln, key=lambda w: w[1]))


def _again(g, rows, col, dpi, how=""):
    """Otra lectura de una columna: sus celdas, una debajo de otra y bien separadas; ``how``: "bold" con el trazo más
    grueso, "big" al doble de tamaño. -> {fila: texto}"""
    import numpy as np
    x0, x1 = int(col[0]) + 3, int(col[1]) - 3
    pad, parts, spans, y = int(0.08 * dpi), [], [], 0
    for i in range(1, len(rows)):
        cell = g[int(rows[i - 1]) + 3:int(rows[i]) - 2, x0:x1]
        ink = np.nonzero((cell < 150).any(1))[0]
        if cell.shape[0] < 8 or not len(ink):
            continue
        cell = cell[max(0, ink[0] - 4):ink[-1] + 5]
        spans.append((y, y + pad + cell.shape[0], i))
        parts += [np.full((pad, x1 - x0), 255, np.uint8), cell]
        y += pad + cell.shape[0]
    if not parts:
        return {}
    img = np.vstack(parts + [np.full((pad, x1 - x0), 255, np.uint8)])
    img = np.pad(img, ((0, 0), (pad, pad)), constant_values=255)
    k = 1
    if how == "big":
        k = 2
        img = img.repeat(2, 0).repeat(2, 1)
        soft = img.astype(np.uint16)
        soft = (soft + np.roll(soft, 1, 0) + np.roll(soft, 1, 1) + np.roll(np.roll(soft, 1, 0), 1, 1)) // 4
        img = soft.astype(np.uint8)
    elif how == "bold":
        img = np.minimum(img, np.roll(img, 1, 1))
        img = np.where(img < 140, 0, 255).astype(np.uint8)
    got = {}
    for w in _ocr(img, "block"):
        yc = (w[2] + w[4]) / 2 / k
        i = next((i for a, b, i in spans if a <= yc < b + pad / 2), None)
        if i is not None:
            got.setdefault(i, []).append(w)
    return {i: _join(ws, 0.04 * dpi * k) for i, ws in got.items()}


# Lo que sí puede ir en esas columnas sin ser un valor: encabezados, «vertical», «N-S», «90°».
_PLAIN_CELL = re.compile(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]{4}|^\W*[NE]\W*[SW]\W*$|^\W*90\W*$|^\W*[XxYy]{1,2}\W*$")


def _vote(reads):
    """El valor en que coinciden dos lecturas; si no coinciden, None."""
    good = [r for r in reads if r]
    return next((r for r in good if good.count(r) > 1), None)


def words(page, dpi=DPI):
    """Palabras de la tabla de una página escaneada, una por celda: [(x0, y0, x1, y1, texto)] en puntos, con la y del
    centro de su fila para que la fila entera quede en un renglón. [] si la página no tiene tabla.

    Las columnas de coordenadas, rumbo y echado se leen de dos a cuatro veces: el valor sólo se acepta si coinciden dos
    lecturas; si no, la celda queda como «?» y su medición no se usa."""
    found = grid(page, dpi)
    if found is None:
        return []
    g, rows, cols = found
    cells = {}
    for w in _ocr(g, "sparse"):
        xc, yc = (w[1] + w[3]) / 2, (w[2] + w[4]) / 2
        if cols[0] - 5 < xc < cols[-1] + 5 and rows[0] - 5 < yc < rows[-1] + 5:
            cells.setdefault((sum(r < yc for r in rows), sum(c < xc for c in cols)), []).append(w)
    cells = {k: _join(ws, 0.04 * dpi) for k, ws in cells.items()}
    for j in range(1, len(cols)):
        mine = {i: t for (i, jj), t in cells.items() if jj == j}
        best = max(((sum(clean(t) is not None for t in mine.values()), n, clean) for n, clean in enumerate(CLEANERS)),
                   default=(0,))
        if best[0] < 2 or best[0] < 0.3 * len(mine):
            continue
        clean, again = best[2], [_again(g, rows, (cols[j - 1], cols[j]), dpi)]
        more = {}
        for i in set(mine) | set(again[0]):
            reads = [clean(mine.get(i, "")), clean(again[0].get(i, ""))]
            if not any(reads):
                text = mine.get(i) or again[0].get(i, "")
                cells[(i, j)] = text if _PLAIN_CELL.search(text) else "?"
                continue
            for how in ("bold", "big"):
                if _vote(reads):
                    break
                if how not in more:
                    more[how] = _again(g, rows, (cols[j - 1], cols[j]), dpi, how)
                reads.append(clean(more[how].get(i, "")))
            cells[(i, j)] = _vote(reads) or "?"
    out, s = [], dpi / 72.0
    for (i, j), text in sorted(cells.items()):
        a, b = (rows[i - 1] if i else rows[0] - 40), (rows[i] if i < len(rows) else rows[-1] + 40)
        left, right = (cols[j - 1] if j else cols[0] - 40), (cols[j] if j < len(cols) else cols[-1] + 40)
        mid = (a + b) / 2 / s
        if text:
            out.append((left / s + 2, mid - 3, right / s - 2, mid + 3, text))
    return out


# ------------------------------------------------------------------ confusiones del OCR en números y rumbos
_LIKE = str.maketrans({"O": "0", "Q": "0", "D": "0", "I": "1", "L": "1", "|": "1", "!": "1", "S": "5", "Z": "2",
                       "B": "8", "G": "6"})


def _digits(text):
    d = re.sub(r"\D", "", text.upper().translate(_LIKE))
    return d[:2] if len(d) == 3 and d[2] in "09" else d          # el «°» leído como 0 o 9


def clean_strike(text):
    """«N5S'E» → «N 55 E», «N40PW» → «N 40 W»; None si no es un rumbo completo."""
    m = re.match(r"^\W*([NS])(.{1,8}?)([EW])[EW]?\W*$", re.sub(r"\s+", "", text), re.I)
    d = _digits(m.group(2)) if m else ""
    return "%s %02d %s" % (m.group(1).upper(), int(d), m.group(3).upper()) if 0 < len(d) <= 2 and 0 < int(d) <= 90 else None


def clean_dip(text):
    """«36"SE» → «36 SE», «1O°NE» → «10 NE»; None si no es un echado con su dirección."""
    m = re.match(r"^\W*(.{1,6}?)([NS])([EW])[EW]?\W*$", re.sub(r"\s+", "", text), re.I)
    d = _digits(m.group(1)) if m else ""
    return "%d %s%s" % (int(d), m.group(2).upper(), m.group(3).upper()) if 0 < len(d) <= 2 and int(d) <= 90 else None


def clean_number(text):
    """Coordenada UTM: «0 308 627», «3224979.» → sus dígitos; None si no lo parece."""
    d = "" if "/" in text.strip("/ ") else re.sub(r"\D", "", text)       # «23/02/99» es una fecha
    if len(d) == 7 and d[0] == "0":
        d = d[1:]
    return d if len(d) in (6, 7) and len(re.sub(r"[\W\d_]", "", text)) <= 1 else None


CLEANERS = (clean_strike, clean_dip, clean_number)
