"""Cartas en PDF vectorial (p. ej. las geológico-mineras del SGM exportadas de ArcInfo) -> capas SIG.

Una carta así no necesita «vectorizarse» por píxeles: el PDF ya trae los polígonos rellenos de cada unidad,
las líneas y las etiquetas como texto. Aquí:

1. ``georef``: encuentra la cuadrícula UTM dibujada (líneas casi rectas que llegan al marco) y su rotulación
   (360000, 65, 70… / 2125000, 20, 15…), calcula las intersecciones y ajusta una transformación afín
   página -> UTM con su error (RMS). El marco del mapa sale de la propia cuadrícula: lo de fuera (leyenda,
   columna, cortes, márgenes) no se toca.
2. ``unit_polygons``: polígonos rellenos dentro del marco (regla par-impar, con huecos), agrupados por color,
   sin los rellenos diminutos de las tramas.
3. ``labels``: claves de unidad escritas en el mapa (Qal, TomPR, KapaMCz−MLu…) con su posición.
4. ``legend``: muestras de color de la leyenda y su texto (clave + descripción) leído con OCR, porque en
   estas cartas la leyenda viene dibujada como curvas.

Solo depende de PyMuPDF (se instala con pip) y de GDAL/OGR (viene con QGIS).
"""

import os
import logging as _logging
_logging.getLogger("PIL").setLevel(_logging.WARNING)
import math
import re

_CODE = re.compile(r"^(?:(?:[QTKJPCMDSOЄ]|p[TЄC])[a-zA-Z0-9(?)\-−–Є]*[A-Z][a-zA-Z0-9(?)\-−–]*|Q(?:ho|pt|pl)?al|Qgv|Q(?:ho|pt|pl)[a-z]{1,4})$")


# ------------------------------------------------------------------ OCR (Tesseract si está; si no, RapidOCR)
_RAPID = None


def _tesseract():
    import os
    import shutil
    exe = shutil.which("tesseract")
    if exe:
        return exe
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", ""),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        cand = os.path.join(base, "Tesseract-OCR", "tesseract.exe")
        if base and os.path.exists(cand):
            return cand
    return None


def ocr_backend():
    """'tesseract', 'rapidocr' o None."""
    if _tesseract():
        return "tesseract"
    try:
        import rapidocr_onnxruntime  # noqa: F401
    except ImportError:
        return None
    return "rapidocr"


def _ocr_lines(path, mode="block", lang="spa"):
    """Texto de una imagen como líneas [(texto, x0, y0, x1, y1)] en píxeles."""
    import subprocess
    be = ocr_backend()
    if be == "tesseract":
        psm = {"block": "6", "page": "3", "column": "4", "sparse": "11"}[mode]
        try:
            tsv = subprocess.run([_tesseract(), path, "-", "-l", lang, "--psm", psm, "tsv"], capture_output=True,
                                 text=True, timeout=300,
                                 env=dict(os.environ, OMP_THREAD_LIMIT="1"),      # con varios hilos tarda más
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        except (OSError, subprocess.SubprocessError):
            return []
        out = []
        for row in tsv.splitlines()[1:]:    # palabra por palabra (así se separa la clave de la descripción)
            c = row.split("\t")
            if len(c) < 12 or not c[11].strip() or float(c[10]) < 30:
                continue
            x, y, w, h = (float(v) for v in c[6:10])
            out.append((c[11].strip(), x, y, x + w, y + h))
        return out
    if be == "rapidocr":
        global _RAPID
        if _RAPID is None:
            from rapidocr_onnxruntime import RapidOCR
            _RAPID = RapidOCR()
        res, _ = _RAPID(path)
        out = []
        for box, text, conf in res or []:
            if float(conf) < 0.4:
                continue
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            out.append((fix_text(text), min(xs), min(ys), max(xs), max(ys)))
        return out
    return []


_ACC = None


def _plain(w):
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFKD", w) if not unicodedata.combining(c))


_GEO_WORDS = ("aluvión", "grava", "andesita", "brecha", "basáltica", "basalto", "piroclástico", "lahar",
              "ignimbrita", "riolita", "conglomerado", "polimíctico", "metalutita", "metaarenisca", "metacaliza",
              "metavolcánico", "sedimentario", "metaandesita", "esquisto", "pizarra", "pórfido", "riolítico",
              "granito", "diorita", "metagranito", "toba", "dacita", "caliza", "lutita", "arenisca", "limolita",
              "marga", "dolomía", "yeso", "gneis", "filita", "mármol", "cuarcita", "granodiorita", "tonalita",
              "gabro", "traquita", "latita", "riodacita", "volcanoclástico", "epiclástico", "lacustre", "eólico",
              "coluvión", "travertino", "cretácico", "jurásico", "triásico", "pérmico", "neógeno", "paleógeno",
              "ígneas", "intrusivas", "extrusivas", "volcánico", "metamórfico", "andesítico", "dacítico",
              "calcáreo", "arcillosa", "lítico", "precámbrico", "cuaternario", "terciario", "aglomerado",
              "derrame", "domo", "tufita", "skarn", "hornfels", "milonita", "serpentinita", "esquistos")


def _vocab():
    """{palabra sin acentos: palabra con acentos} del vocabulario de Owen + términos geológicos."""
    global _ACC
    if _ACC is None:
        import os
        import unicodedata
        _ACC = {}
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources",
                            "vocabulario.txt")
        try:
            with open(path, encoding="utf-8") as fh:
                for line in fh:
                    w = line.strip().split("\t")[0].lower()
                    plain = "".join(c for c in unicodedata.normalize("NFKD", w) if not unicodedata.combining(c))
                    if plain != w and plain not in _ACC:
                        _ACC[plain] = w
        except OSError:
            pass
        for w in _GEO_WORDS + ("época", "geológico", "méxico", "edición", "cartografía"):
            _ACC[_plain(w)] = w
    return _ACC


def _vocab_words():
    global _ALL
    if _ALL is None:
        import os
        _ALL = set(_vocab())
        path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources",
                            "vocabulario.txt")
        try:
            with open(path, encoding="utf-8") as fh:
                _ALL.update(_plain(line.strip().split("\t")[0].lower()) for line in fh if line.strip())
        except OSError:
            pass
    return _ALL


_ALL = None


def _fix_word(w):
    """Una palabra del OCR: acento, separación de palabras pegadas o una letra mal leída."""
    low = _plain(w.lower())
    words = _vocab_words()
    acc = _vocab()
    if low in words or len(low) < 5:
        return [acc.get(low, low)]
    # pegadas: «brechabasaltica» -> «brecha basáltica»
    for i in range(3, len(low) - 2):
        a, b = low[:i], low[i:]
        if a in words and b in words and (a in acc or len(a) > 3) and (b in acc or len(b) > 3):
            return [acc.get(a, a), acc.get(b, b)]
    # una letra mal leída (prioridad a los términos geológicos)
    letters = "abcdefghijklmnopqrstuvwxyzñ"
    cands = set()
    for i in range(len(low) + 1):
        for c in letters:
            cands.add(low[:i] + c + low[i:])
            if i < len(low):
                cands.add(low[:i] + c + low[i + 1:])
        if i < len(low):
            cands.add(low[:i] + low[i + 1:])
    geo = [c for c in cands if _plain(c) in {_plain(g) for g in _GEO_WORDS}]
    hit = geo or [c for c in cands if c in words]
    if hit:
        best = sorted(hit)[0]
        return [acc.get(best, best)]
    return [w]


def fix_text(text):
    """Texto del OCR -> con acentos y palabras separadas/corregidas, conservando mayúsculas."""
    def fix(m):
        word = m.group(0)
        parts = _fix_word(word)
        if word.isupper():
            parts = [p.upper() for p in parts]
        elif word[0].isupper():
            parts = [p[0].upper() + p[1:] for p in parts]
        return " ".join(parts)
    return re.sub(r"[A-Za-zÁÉÍÓÚÑÜáéíóúñü]{3,}", fix, text)


# ------------------------------------------------------------------ utilidades geométricas
def _fit_affine(src, dst):
    """Mínimos cuadrados: dst ≈ A·src + t. Devuelve (a, b, c, d, e, f) con X = a·x + b·y + c, Y = d·x + e·y + f."""
    n = len(src)
    sx = sum(p[0] for p in src) / n
    sy = sum(p[1] for p in src) / n
    sX = sum(p[0] for p in dst) / n
    sY = sum(p[1] for p in dst) / n
    sxx = sum((p[0] - sx) ** 2 for p in src)
    syy = sum((p[1] - sy) ** 2 for p in src)
    sxy = sum((p[0] - sx) * (p[1] - sy) for p in src)
    det = sxx * syy - sxy * sxy
    if abs(det) < 1e-9 * max(sxx * syy, 1e-12):   # puntos alineados: no definen una transformación
        return None
    out = []
    for k, m in ((0, sX), (1, sY)):
        sxv = sum((p[0] - sx) * (q[k] - m) for p, q in zip(src, dst))
        syv = sum((p[1] - sy) * (q[k] - m) for p, q in zip(src, dst))
        a = (sxv * syy - syv * sxy) / det
        b = (syv * sxx - sxv * sxy) / det
        out += [a, b, m - a * sx - b * sy]
    return tuple(out)


def apply(T, x, y):
    a, b, c, d, e, f = T
    return a * x + b * y + c, d * x + e * y + f


def _intersect(l1, l2):
    """Líneas dadas como (x0, y0, dx, dy)."""
    x1, y1, dx1, dy1 = l1
    x2, y2, dx2, dy2 = l2
    den = dx1 * dy2 - dy1 * dx2
    if abs(den) < 1e-12:
        return None
    t = ((x2 - x1) * dy2 - (y2 - y1) * dx2) / den
    return x1 + t * dx1, y1 + t * dy1


# ------------------------------------------------------------------ georreferenciación con la cuadrícula
def _words(page):
    out = []
    for b in page.get_text("dict")["blocks"]:
        for ln in b.get("lines", []):
            t = "".join(s["text"] for s in ln["spans"]).strip()
            if t:
                x0, y0, x1, y1 = ln["bbox"]
                out.append({"text": t, "x": (x0 + x1) / 2, "y": (y0 + y1) / 2, "bbox": ln["bbox"],
                            "dir": ln["dir"]})
    return out


def _grid_labels(words):
    """Rótulos de la cuadrícula: completos (360000 / 2125000) y abreviados (65 / 20)."""
    full_e, full_n, short = [], [], []
    for w in words:
        t = re.sub(r"\s*m\.?\s*[EN]\.?$", "", w["text"]).replace(",", "").strip()
        if re.fullmatch(r"\d{6}", t):
            full_e.append((int(t), w))
        elif re.fullmatch(r"\d{7}", t):
            full_n.append((int(t), w))
        elif re.fullmatch(r"\d{2}", t):
            short.append((t, w))
    return full_e, full_n, short


def georef(page, drawings=None):
    """-> dict(T=afín página->UTM, frame=(x0, y0, x1, y1), rms_m, gcps=[(x, y, E, N)], spacing_m) o None."""
    drawings = drawings if drawings is not None else page.get_drawings()
    words = _words(page)
    full_e, full_n, short = _grid_labels(words)
    if not full_e or not full_n:
        return None
    # Segmentos rectos largos (cuadrícula y marco).
    segs = []
    for d in drawings:
        if d.get("type") not in ("s", "fs"):
            continue
        for it in d["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                L = math.hypot(b.x - a.x, b.y - a.y)
                if L > 120:
                    segs.append((a.x, a.y, b.x, b.y))
    vert = [s for s in segs if abs(s[2] - s[0]) < 0.05 * abs(s[3] - s[1])]
    horz = [s for s in segs if abs(s[3] - s[1]) < 0.05 * abs(s[2] - s[0])]

    ref_y = page.rect.height / 2.0
    ref_x = page.rect.width / 2.0

    def cluster(ss, vertical):
        """Agrupa tramos de una misma línea (aunque cada tramo tenga una inclinación algo distinta): se comparan
        por su posición a media hoja."""
        groups = []
        for s in ss:
            x0, y0, x1, y1 = s
            if vertical:
                slope = (x1 - x0) / (y1 - y0)
                key = x0 + (ref_y - y0) * slope
            else:
                slope = (y1 - y0) / (x1 - x0)
                key = y0 + (ref_x - x0) * slope
            for g in groups:
                if abs(g["key"] - key) < 4.0 and abs(g["slope"] - slope) < 0.01:
                    g["segs"].append(s)
                    break
            else:
                groups.append({"key": key, "slope": slope, "segs": [s]})
        for g in groups:   # recta ajustada con todos los extremos de sus tramos
            pts = [(s[0], s[1]) for s in g["segs"]] + [(s[2], s[3]) for s in g["segs"]]
            if vertical:
                ys = [q[1] for q in pts]
                xs = [q[0] for q in pts]
            else:
                ys = [q[0] for q in pts]
                xs = [q[1] for q in pts]
            n = len(pts)
            my, mx = sum(ys) / n, sum(xs) / n
            vy = sum((y - my) ** 2 for y in ys)
            b = sum((y - my) * (x - mx) for y, x in zip(ys, xs)) / vy if vy else 0.0
            g["slope"], g["c"] = b, mx - b * my       # x = c + b·y (vertical) / y = c + b·x (horizontal)
            g["key"] = g["c"] + b * (ref_y if vertical else ref_x)
        return groups

    vg, hg = cluster(vert, True), cluster(horz, False)
    if not vg or not hg:
        return None
    # Valores de los rótulos abreviados a partir de los completos (65 -> 365000; 20 -> 2120000).
    # Cada rótulo corto se completa con el rótulo completo más cercano en la hoja y, de las centenas de miles
    # posibles (la cuadrícula puede cruzar 400000 -> «95» es 395000 pero «05» es 405000), con la más cercana
    # a ese valor y del lado correcto.
    e_labels = [(v, w) for v, w in full_e]
    n_labels = [(v, w) for v, w in full_n]

    def complete(t, w, fulls, horizontal):
        near = min(fulls, key=lambda f: abs(f[1]["x"] - w["x"]) + abs(f[1]["y"] - w["y"]))
        V, fw = near
        d = (w["x"] - fw["x"]) if horizontal else (fw["y"] - w["y"])   # N crece hacia arriba
        base = V // 100000
        cands = [(b * 100000 + int(t) * 1000) for b in (base - 1, base, base + 1)]
        same_side = [c for c in cands if (c - V) * d >= 0 or abs(c - V) < 1]
        return min(same_side or cands, key=lambda c: abs(c - V))

    for t, w in short:
        if abs(w["dir"][0]) < 0.5:   # texto vertical: no es rótulo corto
            continue
        e_try = complete(t, w, full_e, True)
        n_try = complete(t, w, full_n, False)
        # Arriba/abajo del mapa -> E; a los lados -> N (se decide por cercanía a una línea).
        e_labels.append((e_try, w))
        n_labels.append((n_try, w))

    def line_of(g, vertical):
        if vertical:
            return (g["c"], 0.0, g["slope"], 1.0)
        return (0.0, g["c"], 1.0, g["slope"])

    def x_at(g, y):
        return g["c"] + g["slope"] * y

    def y_at(g, x):
        return g["c"] + g["slope"] * x

    def span(g, vertical):
        k = 1 if vertical else 0
        vals = [s[k] for s in g["segs"]] + [s[k + 2] for s in g["segs"]]
        return min(vals), max(vals)

    e_lines, n_lines = {}, {}
    for v, w in e_labels:
        cand = []
        for g in vg:
            lo, hi = span(g, True)
            # el rótulo está en una punta de la línea o más allá (hacia afuera), no a media línea
            at_end = (lo - 130 < w["y"] < lo + 30) or (hi - 30 < w["y"] < hi + 130)
            if at_end and hi - lo > 300:
                cand.append((abs(x_at(g, w["y"]) - w["x"]), g))
        if cand:
            dist, g = min(cand, key=lambda c: c[0])
            if dist < 22 and v not in e_lines:
                e_lines[v] = g
    for v, w in n_labels:
        cand = []
        for g in hg:
            lo, hi = span(g, False)
            at_end = (lo - 130 < w["x"] < lo + 30) or (hi - 30 < w["x"] < hi + 130)
            if at_end and hi - lo > 300:
                cand.append((abs(y_at(g, w["x"]) - w["y"]), g))
        if cand:
            dist, g = min(cand, key=lambda c: c[0])
            if dist < 22 and v not in n_lines:
                n_lines[v] = g
    # Los rótulos cortos se probaron como E y como N, y un rótulo puede caer junto a una línea ajena: se queda
    # solo con los valores que avanzan de forma uniforme a lo largo de la cuadrícula (valor = c + m·posición).
    def coherent(d):
        """Consenso (RANSAC): valor = c + m·posición de la línea. Se queda con el modelo que explica más rótulos
        con un error menor a 4 pt sobre la hoja (los números sueltos —echados, cotas— no encajan)."""
        items = [(v, g["key"], g) for v, g in d.items()]
        if len(items) < 3:
            return d
        best = None
        for i, (v1, k1, _g1) in enumerate(items):
            for v2, k2, _g2 in items[i + 1:]:
                if abs(k1 - k2) < 20 or v1 == v2:
                    continue
                m = (v1 - v2) / (k1 - k2)
                if not 5 < abs(m) < 600:          # metros por punto: escalas de 1:15 000 a 1:1 500 000
                    continue
                c = v1 - m * k1
                inl = [(v, g) for v, k, g in items if abs(v - (c + m * k)) / abs(m) < 4.0]
                err = sum(abs(v - (c + m * g["key"])) for v, g in inl)
                score = (len({id(g) for _v, g in inl}), -err)
                if best is None or score > best[0]:
                    best = (score, m, c, inl)
        if best is None:
            return d
        _s, m, c, inl = best
        used = {}
        for v, g in sorted(inl, key=lambda it: abs(it[0] - (c + m * it[1]["key"]))):
            if id(g) not in used and v not in used.values():   # una línea, un valor
                used[id(g)] = v
        return {v: g for v, g in inl if used.get(id(g)) == v}
    e_lines, n_lines = coherent(e_lines), coherent(n_lines)
    gcps = []
    for E, ge in e_lines.items():
        for N, gn in n_lines.items():
            p = _intersect(line_of(ge, True), line_of(gn, False))
            if p:
                gcps.append((p[0], p[1], float(E), float(N)))
    if len(gcps) < 4:
        return None

    def fit(points):
        T = _fit_affine([(g[0], g[1]) for g in points], [(g[2], g[3]) for g in points])
        if T is None:
            return None, [1e9] * len(points)
        return T, [math.hypot(apply(T, g[0], g[1])[0] - g[2], apply(T, g[0], g[1])[1] - g[3]) for g in points]
    T, res = fit(gcps)
    # Quita uno por uno los puntos peor ajustados (rótulo mal emparejado) mientras quede algo dudoso.
    while T is not None and max(res) > 25 and len(gcps) > 6:
        worst = res.index(max(res))
        gcps = gcps[:worst] + gcps[worst + 1:]
        T, res = fit(gcps)
    if T is None:
        return None
    rms = math.sqrt(sum(r * r for r in res) / len(res))
    used = list(e_lines.values()) + list(n_lines.values())
    xs = [v for g in used for s in g["segs"] for v in (s[0], s[2])]
    ys = [v for g in used for s in g["segs"] for v in (s[1], s[3])]
    frame = (min(xs), min(ys), max(xs), max(ys))
    scale = math.hypot(T[0], T[3]) / 0.0254 * 72   # metros por pulgada -> escala 1:N
    vals = sorted(e_lines)
    srt = sorted(res)
    return {"T": T, "frame": frame, "rms_m": rms, "gcps": gcps, "scale": scale,
            "err_min": srt[0], "err_max": srt[-1], "err_p95": srt[min(len(srt) - 1, int(0.95 * len(srt)))],
            "spacing_m": min(b - a for a, b in zip(vals, vals[1:])) if len(vals) > 1 else None}


# ------------------------------------------------------------------ georreferenciación por la clave de la hoja
_BAND_N = {"D": 16, "E": 20, "F": 24, "G": 28, "H": 32, "I": 36}   # latitud del borde norte del bloque


def sheet_bounds(code):
    """Clave INEGI -> (oeste, sur, este, norte) en grados. 1:50 000 «F14C58» (20'×15'); 1:250 000 «F14-12»
    (2°×1°, 12 por bloque de 6°×4°)."""
    c = code.upper().replace(" ", "").replace("−", "-").replace("–", "-")
    m = re.fullmatch(r"([D-I])(1[1-6])-?([A-D])(\d)(\d)", c)
    if m:
        lon0 = -180 + (int(m.group(2)) - 1) * 6
        top = _BAND_N[m.group(1)]
        qx, qy = {"A": (0, 0), "B": (1, 0), "C": (0, 1), "D": (1, 1)}[m.group(3)]
        row, col = int(m.group(4)), int(m.group(5))
        if not (1 <= row <= 8 and 1 <= col <= 9):
            return None
        w = lon0 + qx * 3 + (col - 1) / 3.0
        n = top - qy * 2 - (row - 1) * 0.25
        return w, n - 0.25, w + 1 / 3.0, n
    m = re.fullmatch(r"([D-I])(1[1-6])-(\d{1,2})", c)
    if m and 1 <= int(m.group(3)) <= 12:
        lon0 = -180 + (int(m.group(2)) - 1) * 6
        k = int(m.group(3)) - 1
        w = lon0 + (k % 3) * 2
        n = _BAND_N[m.group(1)] - k // 3
        return w, n - 1, w + 2, n
    return None


def sheet_code(pdf_path, page):
    """Clave de la hoja: del nombre del archivo o, si no, la que más se repite en el texto (el título la trae
    varias veces; las hojas vecinas del diagrama, una)."""
    import os
    from collections import Counter
    pat = r"([D-I])\s?(1[1-6])\s?[-−–]?\s?(?:([A-D])\s?(\d)\s?(\d)|(\d{1,2}))(?![\d])"

    def norm(m):
        if m.group(3):
            return "%s%s-%s%s%s" % (m.group(1), m.group(2), m.group(3), m.group(4), m.group(5))
        return "%s%s-%s" % (m.group(1), m.group(2), m.group(6))
    m = re.search(pat, os.path.basename(pdf_path).upper())
    if m and sheet_bounds(norm(m)):
        return norm(m)
    cnt = Counter(norm(m) for m in re.finditer(pat, page.get_text().upper()) if sheet_bounds(norm(m)))
    if cnt:
        code, k = cnt.most_common(1)[0]
        if k >= 2:
            return code
    return None


def _map_frame(page, drawings):
    """Rectángulo del recuadro del mapa: el mayor par de líneas horizontales largas con el mismo tramo que
    encierra rellenos de color. -> (x0, y0, x1, y1)"""
    W, H = page.rect.width, page.rect.height
    hs = []
    for d in drawings:
        if d.get("type") not in ("s", "fs"):
            continue
        for it in d["items"]:
            if it[0] == "l":
                a, b = it[1], it[2]
                if abs(a.y - b.y) < 1 and abs(b.x - a.x) > 0.3 * W:
                    hs.append((min(a.x, b.x), max(a.x, b.x), a.y))
            elif it[0] == "re":
                r = it[1]
                if r.width > 0.3 * W and r.height > 0.3 * H:
                    hs += [(r.x0, r.x1, r.y0), (r.x0, r.x1, r.y1)]
    fills = [d["rect"] for d in drawings if d.get("type") in ("f", "fs") and d.get("fill") and
             max(d["fill"]) - min(d["fill"]) > 0.08 and d["rect"].width * d["rect"].height > 500]
    best = None
    for i, (a0, a1, ya) in enumerate(hs):
        for b0, b1, yb in hs[i + 1:]:
            if abs(a0 - b0) > 3 or abs(a1 - b1) > 3 or abs(ya - yb) < 0.3 * H:
                continue
            y0, y1 = min(ya, yb), max(ya, yb)
            area = sum(r.width * r.height for r in fills if r.x0 >= a0 - 1 and r.x1 <= a1 + 1 and
                       r.y0 >= y0 - 1 and r.y1 <= y1 + 1)
            if area and (best is None or area > best[0]):
                best = (area, (a0, y0, a1, y1))
    return best[1] if best else (0, 0, W, H)


def georef_sheet(page, drawings, bounds, epsg_geo, epsg_utm):
    """Georreferencia sin rótulos de texto (cartas con los números convertidos en curvas): las 4 esquinas del
    mapa son las de la hoja (clave INEGI) y después se afina con las líneas de la cuadrícula UTM, que caen en
    kilómetros redondos. -> dict como georef() o None."""
    from osgeo import osr
    F = _map_frame(page, drawings)
    pts = []
    for d in drawings:
        if d.get("type") in ("f", "fs") and d.get("fill") and max(d["fill"]) - min(d["fill"]) > 0.08:
            r = d["rect"]
            if r.x0 >= F[0] - 1 and r.x1 <= F[2] + 1 and r.y0 >= F[1] - 1 and r.y1 <= F[3] + 1 and \
                    r.width * r.height > 500:
                for it in d["items"]:
                    for q in it[1:]:
                        if hasattr(q, "x"):
                            pts.append((q.x, q.y))
    if len(pts) < 4:
        return None
    corners = [min(pts, key=lambda p: p[0] + p[1]), min(pts, key=lambda p: -p[0] + p[1]),
               max(pts, key=lambda p: p[0] + p[1]), max(pts, key=lambda p: -p[0] + p[1])]
    src, dst = osr.SpatialReference(), osr.SpatialReference()
    src.ImportFromEPSG(epsg_geo)
    dst.ImportFromEPSG(epsg_utm)
    for sr in (src, dst):
        sr.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ct = osr.CoordinateTransformation(src, dst)
    w, s, e, n = bounds
    utm = [ct.TransformPoint(lo, la)[:2] for lo, la in ((w, n), (e, n), (e, s), (w, s))]
    T = _fit_affine(corners, utm)
    if T is None:
        return None
    res = [math.hypot(apply(T, *c)[0] - u[0], apply(T, *c)[1] - u[1]) for c, u in zip(corners, utm)]
    if max(res) > 60:
        return None      # las esquinas no forman la hoja: no es esa carta o el marco no se encontró
    gcps = [(c[0], c[1], u[0], u[1]) for c, u in zip(corners, utm)]
    # afinado con la cuadrícula: líneas rectas largas que caen en kilómetros redondos
    x0 = min(c[0] for c in corners)
    x1 = max(c[0] for c in corners)
    y0 = min(c[1] for c in corners)
    y1 = max(c[1] for c in corners)
    ve, hn = {}, {}
    for d in drawings:
        if d.get("type") not in ("s", "fs"):
            continue
        for it in d["items"]:
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            if math.hypot(b.x - a.x, b.y - a.y) < 100 or not (x0 < a.x < x1 and y0 < a.y < y1):
                continue
            A, B = apply(T, a.x, a.y), apply(T, b.x, b.y)
            if abs(A[0] - B[0]) < 15 and abs(A[1] - B[1]) > 500:
                v = round((A[0] + B[0]) / 2000.0) * 1000
                if abs((A[0] + B[0]) / 2 - v) < 120:
                    ve.setdefault(v, []).extend([(a.x, a.y), (b.x, b.y)])
            elif abs(A[1] - B[1]) < 15 and abs(A[0] - B[0]) > 500:
                v = round((A[1] + B[1]) / 2000.0) * 1000
                if abs((A[1] + B[1]) / 2 - v) < 120:
                    hn.setdefault(v, []).extend([(a.x, a.y), (b.x, b.y)])

    def fitline(pp, vertical):
        us = [p[1] if vertical else p[0] for p in pp]
        ws = [p[0] if vertical else p[1] for p in pp]
        mu, mw = sum(us) / len(us), sum(ws) / len(ws)
        vu = sum((u - mu) ** 2 for u in us)
        bb = sum((u - mu) * (q - mw) for u, q in zip(us, ws)) / vu if vu else 0.0
        c = mw - bb * mu
        return (c, 0.0, bb, 1.0) if vertical else (0.0, c, 1.0, bb)
    for E, pe in ve.items():
        for N, pn in hn.items():
            p = _intersect(fitline(pe, True), fitline(pn, False))
            if p and x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
                gcps.append((p[0], p[1], float(E), float(N)))
    T2 = _fit_affine([(g[0], g[1]) for g in gcps], [(g[2], g[3]) for g in gcps])
    if T2 is not None:
        T = T2
    res = [math.hypot(apply(T, g[0], g[1])[0] - g[2], apply(T, g[0], g[1])[1] - g[3]) for g in gcps]
    while max(res) > 25 and len(gcps) > 8:
        k = res.index(max(res))
        gcps = gcps[:k] + gcps[k + 1:]
        T = _fit_affine([(g[0], g[1]) for g in gcps], [(g[2], g[3]) for g in gcps])
        res = [math.hypot(apply(T, g[0], g[1])[0] - g[2], apply(T, g[0], g[1])[1] - g[3]) for g in gcps]
    srt = sorted(res)
    return {"T": T, "frame": (x0, y0, x1, y1), "rms_m": math.sqrt(sum(r * r for r in res) / len(res)),
            "gcps": gcps, "scale": math.hypot(T[0], T[3]) / 0.0254 * 72, "err_min": srt[0], "err_max": srt[-1],
            "err_p95": srt[min(len(srt) - 1, int(0.95 * len(srt)))], "spacing_m": None, "by_sheet": True,
            "corners": corners}


# ------------------------------------------------------------------ polígonos de unidades
def _rings(d):
    """Anillos (listas de puntos) de un trayecto de PyMuPDF."""
    rings, cur = [], []
    for it in d["items"]:
        kind = it[0]
        if kind == "re":
            r = it[1]
            if cur:
                rings.append(cur)
                cur = []
            rings.append([(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)])
            continue
        if kind == "qu":
            q = it[1]
            if cur:
                rings.append(cur)
                cur = []
            rings.append([(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y)])
            continue
        a, b = it[1], it[-1]
        if cur and (abs(cur[-1][0] - a.x) > 1e-3 or abs(cur[-1][1] - a.y) > 1e-3):
            rings.append(cur)
            cur = []
        if not cur:
            cur.append((a.x, a.y))
        if kind == "c":       # curva de Bézier: unos puntos intermedios
            p0, p1, p2, p3 = it[1], it[2], it[3], it[4]
            for k in range(1, 5):
                t = k / 4.0
                mt = 1 - t
                cur.append((mt ** 3 * p0.x + 3 * mt * mt * t * p1.x + 3 * mt * t * t * p2.x + t ** 3 * p3.x,
                            mt ** 3 * p0.y + 3 * mt * mt * t * p1.y + 3 * mt * t * t * p2.y + t ** 3 * p3.y))
        else:
            cur.append((b.x, b.y))
    if cur:
        rings.append(cur)
    return [r for r in rings if len(r) >= 3]


def _ogr_polygon(ring, T):
    from osgeo import ogr
    lr = ogr.Geometry(ogr.wkbLinearRing)
    for x, y in ring:
        X, Y = apply(T, x, y)
        lr.AddPoint_2D(X, Y)
    X, Y = apply(T, ring[0][0], ring[0][1])
    lr.AddPoint_2D(X, Y)
    g = ogr.Geometry(ogr.wkbPolygon)
    g.AddGeometry(lr)
    return g if g.IsValid() else g.Buffer(0)


def _is_water(hexcol):
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return b > 200 and b > r + 15 and g > r


def _is_dark(c):
    return max(c) < 0.25


def unit_polygons(drawings, geo, min_area_pt2=25.0, progress=None, canceled=None):
    """-> [(color_hex, geometría OGR en UTM, orden de pintado)] de los rellenos dentro del marco."""
    x0, y0, x1, y1 = geo["frame"]
    T = geo["T"]
    frame = geo.get("clip") or _ogr_polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], T)
    # El marco geográfico puede salirse un poco del rectángulo de la cuadrícula: amplía la búsqueda.
    x0, y0, x1, y1 = x0 - 25, y0 - 25, x1 + 25, y1 + 25
    out = []
    fills = [(i, d) for i, d in enumerate(drawings) if d.get("fill") and "f" in (d.get("type") or "")]
    for k, (i, d) in enumerate(fills):
        if canceled and canceled():
            return None
        if progress and k % 200 == 0:
            progress(k / max(len(fills), 1))
        r = d["rect"]
        if r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        if r.width * r.height < min_area_pt2 or _is_dark(d["fill"]) or min(d["fill"][:3]) > 0.985:
            continue   # trazos/tramas diminutos, negro y blanco puro (fondos de etiquetas)
        rings = _rings(d)
        if not rings:
            continue
        g = None
        for ring in rings:
            p = _ogr_polygon(ring, T)
            if p is None or p.IsEmpty():
                continue
            g = p if g is None else (g.SymDifference(p) if d.get("even_odd", True) else g.Union(p))
        if g is None or g.IsEmpty():
            continue
        g = g.Intersection(frame)
        if g is None or g.IsEmpty() or g.GetArea() <= 0:
            continue
        col = "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in d["fill"][:3])
        out.append((col, g, i))
    return out


def flatten(polys, canceled=None):
    """Lo pintado después tapa lo anterior: resta a cada polígono los que se pintaron encima (cobertura limpia,
    sin encimados). Solo se comparan los que se tocan."""
    out = []
    env = [p[1].GetEnvelope() for p in polys]
    for k, (col, g, order) in enumerate(polys):
        if canceled and canceled():
            return None
        e = env[k]
        for j in range(k + 1, len(polys)):
            f = env[j]
            if f[0] > e[1] or f[1] < e[0] or f[2] > e[3] or f[3] < e[2]:
                continue
            if polys[j][1].Intersects(g):
                g = g.Difference(polys[j][1])
                if g is None or g.IsEmpty():
                    break
        if g is not None and not g.IsEmpty() and g.GetArea() > 1.0:
            out.append((col, g, order))
    return out


# ------------------------------------------------------------------ etiquetas y leyenda
def labels(page, geo, known=None):
    """Claves de unidad escritas en el mapa -> [(clave, X, Y)]. Une las claves partidas tras un guion
    («KaceCz-» + «Do») y acepta también las que estén en la leyenda (`known`) aunque no tengan la forma típica
    (Qhoal, QptLh1)."""
    x0, y0, x1, y1 = geo["frame"]
    x0, y0, x1, y1 = x0 - 25, y0 - 25, x1 + 25, y1 + 25
    known_n = {_norm_code(k) for k in (known or []) if k}
    import difflib

    cache = {}

    def is_known(t, strict=True):
        n = _norm_code(t)
        if n in known_n:
            return True
        if strict or not (3 <= len(n) <= 24) or not re.match(r"^(?:[QTKJPCMDSOЄ]|p[TЄC])", t):
            return False
        if n not in cache:
            cache[n] = any(abs(len(n) - len(k)) <= 3 and difflib.SequenceMatcher(None, n, k).ratio() >= 0.85
                           for k in known_n)
        return cache[n]

    _pref_re = re.compile(r"^(?:[QTKJPCMDSO]|p[TЄC])[a-zЄ0-9]{1,5}$")    # prefijo de edad suelto: «Qho», «Kap», «Qpt», «Kcess»
    _common = {"qho", "qpt", "qpl", "tom", "tpa", "tpae", "tpl", "tm", "tmpl", "to", "te", "ka", "kap", "kapa",
               "ki", "ks", "kace", "kcess", "kss", "kas", "kase", "kvh", "knap", "kcm", "ji", "js", "jm", "tr"}

    class prefix:   # noqa: N801 - se usa como regex
        @staticmethod
        def match(t):
            if not _pref_re.match(t):
                return False
            n = _norm_code(t)
            if known_n:
                return any(k.startswith(n) and len(k) > len(n) + 1 for k in known_n)
            return n in _common

    raw = [tuple(w) for w in page.get_text("words")]
    # Claves partidas tras un guion («TmTA−» + «A»): se unen por posición (la terminación puede venir en otro
    # renglón del PDF y hasta encimarse unas décimas sobre el guion).
    dash = [i for i, w in enumerate(raw) if w[4].endswith(("-", "−", "–"))]
    gone = set()
    for i in dash:
        w = raw[i]
        best = None
        for j, v in enumerate(raw):
            if j == i or j in gone or abs(v[1] - w[1]) > 2.0 or not -2.0 <= v[0] - w[2] < 2.5:
                continue
            if best is None or abs(v[0] - w[2]) < abs(raw[best][0] - w[2]):
                best = j
        if best is not None:
            v = raw[best]
            raw[i] = (w[0], min(w[1], v[1]), v[2], max(w[3], v[3]), w[4] + v[4]) + tuple(w[5:])
            gone.add(best)
    words = sorted((w for k, w in enumerate(raw) if k not in gone), key=lambda w: (w[5], w[6], w[7]))
    merged = []
    for w in words:
        if merged:
            prev = merged[-1]
            same_line = prev[5] == w[5] and prev[6] == w[6]
            gap = w[0] - prev[2]
            joined = (prev[4] + w[4]).replace("−", "-").replace("–", "-")
            hyphen = prev[4].endswith(("-", "−", "–")) and 0 <= gap < 2.0
            # «Kap Cz-Lu», «Qho Pc»: dos palabras del mismo renglón que juntas forman una clave de la leyenda
            spaced = 0 <= gap < 6.0 and not is_known(prev[4]) and (
                (known_n and is_known(joined, strict=False) and not is_known(w[4])) or
                                         (prefix.match(prev[4]) and re.match(r"^[A-Z][A-Za-z0-9(?)\-−–]*$", w[4])
                                          and len(w[4]) <= 14))
            if same_line and (hyphen or spaced):
                merged[-1] = (prev[0], min(prev[1], w[1]), w[2], max(prev[3], w[3]), joined) + tuple(prev[5:])
                continue
        merged.append(tuple(w))
    inside = [w for w in merged if x0 < (w[0] + w[2]) / 2 < x1 and y0 < (w[1] + w[3]) / 2 < y1]

    def tidy(t):
        t = t.strip().replace("−", "-").replace("–", "-")
        t = re.sub(r"^(?:[A-Z][a-z]?\.)+(?=[A-Za-zЄ])", "", t)    # «C.Qptgv-a» (abreviatura pegada)
        if "(" not in t:
            t = t.strip(")")
        if ")" not in t:
            t = t.strip("(")
        return t

    # Claves apiladas en dos renglones («Kcess» sobre «Cz-Lu»): se unen si juntas forman una clave de la leyenda.
    used, out = set(), []
    tops = [(j, v) for j, v in enumerate(inside) if prefix.match(v[4]) or (len(v[4]) <= 6 and v[4][:1].isupper())]
    if known_n:
        for i, w in enumerate(inside):
            if i in used or is_known(tidy(w[4])) or not w[4][:1].isupper():
                continue
            for j, v in tops:
                if i == j or j in used:
                    continue
                gap = w[1] - v[3]
                if -1.0 < gap < 3.5 and abs((v[0] + v[2]) / 2 - (w[0] + w[2]) / 2) < 8:
                    cand = tidy(v[4] + w[4])
                    if is_known(cand, strict=False):
                        used.update((i, j))
                        cx = (min(v[0], w[0]) + max(v[2], w[2])) / 2
                        cy = (v[1] + w[3]) / 2
                        X, Y = apply(geo["T"], cx, cy)
                        out.append((cand, X, Y))
                        break
    for i, w in enumerate(inside):
        if i in used:
            continue
        cx, cy = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        t = tidy(w[4])
        ok = (_CODE.match(t) and not t.isupper()) or (_norm_code(t) in known_n and len(t) >= 2)
        if ok:
            X, Y = apply(geo["T"], cx, cy)
            out.append((t, X, Y))
    return out


def legend_swatches(drawings, geo, size=(15, 60)):
    """Muestras de color de la leyenda: rectángulos rellenos medianos fuera del marco del mapa."""
    x0, y0, x1, y1 = geo["frame"]
    out = []
    for d in drawings:
        if not d.get("fill") or _is_dark(d["fill"]):
            continue
        r = d["rect"]
        if not (size[0] <= r.width <= size[1] and size[0] <= r.height <= size[1]):
            continue
        if x0 - 5 < r.x0 < x1 + 5 and y0 - 5 < r.y0 < y1 + 5:
            continue
        if abs(r.width / max(r.height, 1e-6) - 1) > 0.6:
            continue
        col = "#%02x%02x%02x" % tuple(int(round(v * 255)) for v in d["fill"][:3])
        out.append((col, r))
    # sin repetidos (mismo color, misma posición)
    seen, uniq = set(), []
    for col, r in out:
        key = (col, round(r.x0), round(r.y0))
        if key not in seen:
            seen.add(key)
            uniq.append((col, r))
    return uniq


# ------------------------------------------------------------------ marco geográfico, datum y SRC
_DEG = re.compile(r"^(\d{1,3})\s*(?:°|º|\s)\s*(\d{1,2})\s*(?:['’′]|$)\s*(\d{1,2}(?:\.\d+)?)?\s*(?:[\"”″])?$")


def neatline_geo(page, frame):
    """Límites geográficos de la hoja leídos de los rótulos en grados pegados al marco del mapa: arriba/abajo
    son longitudes, a los lados latitudes (se ignoran echados «60°» y los grados del mapa de localización).
    -> (lon0, lon1, lat0, lat1) (oeste negativo; supone hemisferio norte y oeste, como en México) o None."""
    from collections import Counter
    x0, y0, x1, y1 = frame
    lons, lats = Counter(), Counter()
    for w in _words(page):
        t = w["text"]
        m = _DEG.match(t)
        if not m or not re.search(r"['’′]|\d\s+\d{2}$", t):
            continue
        v = int(m.group(1)) + int(m.group(2)) / 60.0 + (float(m.group(3)) / 3600.0 if m.group(3) else 0)
        x, y = w["x"], w["y"]
        # la cuadrícula puede quedar hasta ~100 pt por dentro del marco geográfico
        inside_x = x0 - 160 < x < x1 + 160
        inside_y = y0 - 130 < y < y1 + 130
        top_bottom = inside_x and (y < y0 + 30 and y > y0 - 120 or y > y1 - 30 and y < y1 + 120)
        sides = inside_y and (x < x0 + 70 and x > x0 - 150 or x > x1 - 70 and x < x1 + 150)
        if top_bottom and not sides and v >= 60:
            lons[round(v, 6)] += 1
        elif sides and not top_bottom and v < 40:
            lats[round(v, 6)] += 1
        elif top_bottom and sides:          # esquina: decide el valor
            (lons if v >= 60 else lats)[round(v, 6)] += 1
    if len(lons) < 2 or len(lats) < 2:
        return None
    return (-max(lons), -min(lons), min(lats), max(lats))


DATUM_EPSG = {   # datum -> (EPSG geográfico, EPSG base UTM norte, zona -> EPSG)
    "NAD27": (4267, lambda z: 26700 + z),
    "ITRF92": (4483, lambda z: {11: 4484, 12: 4485, 13: 4486, 14: 4487, 15: 4488, 16: 4489}[z]),
    "ITRF2008": (6365, lambda z: {11: 6366, 12: 6367, 13: 6368, 14: 6369, 15: 6370, 16: 6371}[z]),
    "WGS84": (4326, lambda z: 32600 + z),
}
SHIFT_N, SHIFT_E = (150.0, 250.0), 120.0   # de NAD27 a ITRF92 en México: unos 200 m al norte y menos de 100 al este u oeste


def utm_zone(lon):
    return int((lon + 180) // 6) + 1


def find_datum(page, frame, lang="spa"):
    """Busca con OCR en los márgenes el datum y el desplazamiento a ITRF que indican las cartas del SGM/INEGI:
    «…DE DATUM NAD27 A ITRF92… COORDENADAS U.T.M.: RESTAR 31 m. EN E / SUMAR 204 m. EN N».
    -> {"datum": "NAD27"|…, "shift": (dE, dN) o None, "text": fragmento}"""
    import os
    import tempfile
    import pymupdf as fitz
    W, H = page.rect.width, page.rect.height
    x0, y0, x1, y1 = frame
    regions = [fitz.Rect(x1, H * 0.6, W, H), fitz.Rect(0, y1, x1, H), fitz.Rect(x1, 0, W, H * 0.6)]
    text = ""
    tmp = tempfile.mkdtemp()
    for i, r in enumerate(regions):
        if r.is_empty or r.width < 20 or r.height < 20:
            continue
        path = os.path.join(tmp, "m%d.png" % i)
        page.get_pixmap(clip=r, dpi=200, colorspace=fitz.csGRAY).save(path)
        text += " " + " ".join(t[0] for t in _ocr_lines(path, "page", lang))
        if re.search(r"NAD\s*-?\s*27|ITRF|WGS", text, re.I):
            break
    return read_datum(text)


def read_datum(text):
    """Lo que dice la nota de datum de una carta. El SGM la escribe en los dos sentidos: «DE DATUM NAD27 A ITRF92» en las cartas en NAD27 y
    «DE DATUM ITRF92 A NAD27» en las que ya vienen en ITRF92. En éstas el desplazamiento es el de regreso y no se devuelve: aplicarlo las corre
    unos 200 m. El OCR a veces se come «ITRF92» («DE DATUM A NAD27») o un dígito («SUMAR 19 m» por 194)."""
    t = " ".join(text.split())
    up = t.upper()
    nums = {}
    for axis in "EN":
        m = re.search(r"(RESTAR|SUMAR)\s*(\d+(?:[.,]\d+)?)\s*M\.?\s*EN\s*%s(?![A-Z])" % axis, up)
        if m:
            nums[axis] = float(m.group(2).replace(",", ".")) * (-1 if m.group(1) == "RESTAR" else 1)
    dE, dN = nums.get("E"), nums.get("N")
    datum = None
    back = re.search(r"DATUM\s*((?:ITRF|WGS)[\s-]*\d*)?\s*A\s*NAD\W{0,2}27", up)
    m = re.search(r"DATUM\s*(NAD\s*-?\s*27|ITRF\s*-?\s*92|ITRF\s*-?\s*2008|WGS\s*-?\s*84)", up)
    if back:
        name = re.sub(r"[\s-]", "", back.group(1) or "")
        datum = name if name in DATUM_EPSG else "WGS84" if name.startswith("WGS") else "ITRF92"
    elif m:
        datum = re.sub(r"[\s-]", "", m.group(1))
    elif dE is not None and dN is not None and dE > 0 and dN < -SHIFT_N[0]:
        datum = "ITRF92"                                    # la nota no se leyó, pero su desplazamiento es el de regreso a NAD27
    elif "NAD27" in up.replace(" ", ""):
        datum = "NAD27"
    shift = None
    if datum in (None, "NAD27") and dE is not None and dN is not None and SHIFT_N[0] < dN < SHIFT_N[1] and abs(dE) < SHIFT_E:
        shift = (dE, dN)
    k = up.find("DATUM")
    return {"datum": datum, "shift": shift, "text": t[max(0, k - 40):k + 160] if k >= 0 else ""}


def neatline_utm(geo_bounds, epsg_geo, epsg_utm, steps=40):
    """Polígono del marco geográfico (lon/lat) en UTM, con los lados densificados (en UTM son curvas)."""
    from osgeo import ogr, osr
    lon0, lon1, lat0, lat1 = geo_bounds
    a = osr.SpatialReference()
    a.ImportFromEPSG(epsg_geo)
    b = osr.SpatialReference()
    b.ImportFromEPSG(epsg_utm)
    for s in (a, b):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ct = osr.CoordinateTransformation(a, b)
    pts = []
    for i in range(steps):
        pts.append((lon0 + (lon1 - lon0) * i / steps, lat1))
    for i in range(steps):
        pts.append((lon1, lat1 - (lat1 - lat0) * i / steps))
    for i in range(steps):
        pts.append((lon1 - (lon1 - lon0) * i / steps, lat0))
    for i in range(steps):
        pts.append((lon0, lat0 + (lat1 - lat0) * i / steps))
    lr = ogr.Geometry(ogr.wkbLinearRing)
    for lon, lat in pts + [pts[0]]:
        x, y = ct.TransformPoint(lon, lat)[:2]
        lr.AddPoint_2D(x, y)
    g = ogr.Geometry(ogr.wkbPolygon)
    g.AddGeometry(lr)
    return g


def legend_column(swatches):
    """La leyenda de unidades es una columna de muestras del mismo tamaño alineadas a la izquierda: se queda con
    el grupo más grande (descarta logos, mapa de localización, índice de hojas…)."""
    groups = []
    for col, r in swatches:
        for g in groups:
            if abs(g["x0"] - r.x0) < 3 and abs(g["w"] - r.width) < 3 and abs(g["h"] - r.height) < 6:
                g["items"].append((col, r))
                break
        else:
            groups.append({"x0": r.x0, "w": r.width, "h": r.height, "items": [(col, r)]})
    if not groups:
        return []
    best = max(groups, key=lambda g: len(g["items"]))
    return sorted(best["items"], key=lambda it: it[1].y0) if len(best["items"]) >= 3 else []


_AGES = ("CUATERNARIO", "TERCIARIO", "NEÓGENO", "NEOGENO", "PALEÓGENO", "PALEOGENO", "CRETÁCICO", "CRETACICO",
         "JURÁSICO", "JURASICO", "TRIÁSICO", "TRIASICO", "PÉRMICO", "PERMICO", "PALEOZOICO", "PRECÁMBRICO",
         "PRECAMBRICO", "SUPERIOR", "INFERIOR", "MEDIO", "ROCAS", "ÍGNEAS", "IGNEAS", "INTRUSIVAS", "EXTRUSIVAS",
         "PLIOCENO", "MIOCENO", "OLIGOCENO", "EOCENO", "PALEOCENO", "PLEISTOCENO", "HOLOCENO", "CENOZOICO",
         "MESOZOICO")


def read_legend(page, column, lang="spa", text_width=170, drawings=None):
    """Una sola pasada de OCR sobre la columna de la leyenda. -> [{"color", "code", "desc", "age"}] en orden."""
    import os
    import tempfile
    import pymupdf as fitz
    if not column:
        return []
    x0 = min(r.x0 for _c, r in column) - 2
    x1 = max(r.x1 for _c, r in column) + text_width
    if drawings:   # hasta la línea que separa el panel de la leyenda del siguiente (la columna estratigráfica)
        ya, yb = column[0][1].y0, column[-1][1].y1
        for d in drawings:
            for it in d["items"]:
                if it[0] == "l":
                    a, b = it[1], it[2]
                    if abs(a.x - b.x) < 1 and abs(b.y - a.y) > 0.6 * (yb - ya) and \
                            column[0][1].x1 + 30 < a.x < x1 and min(a.y, b.y) < ya and max(a.y, b.y) > yb:
                        x1 = a.x - 1
    y0 = column[0][1].y0 - 120
    y1 = column[-1][1].y1 + 10
    clip = fitz.Rect(x0, max(0, y0), x1, y1)
    dpi = 300
    tmp = tempfile.mkdtemp()
    path = os.path.join(tmp, "leyenda.png")
    page.get_pixmap(clip=clip, dpi=dpi, colorspace=fitz.csGRAY).save(path)
    k = 72.0 / dpi
    words = []
    for t, x0_, y0_, x1_, y1_ in _ocr_lines(path, "column", lang):
        words.append({"t": t, "x": clip.x0 + x0_ * k, "y": clip.y0 + (y0_ + y1_) / 2 * k, "h": (y1_ - y0_) * k,
                      "x1": clip.x0 + x1_ * k})
    out = []
    sw_x1 = max(r.x1 for _c, r in column)
    ages_by_y = []
    for w in words:   # encabezados de edad: a la izquierda, en mayúsculas, entre muestras
        t = w["t"].upper().strip(".,:;")
        if t in _AGES and not any(r.y0 - 2 <= w["y"] <= r.y1 + 2 for _c, r in column):
            ages_by_y.append((w["y"], t.title().replace("Ígneas", "ígneas")))
    for col, r in column:
        desc = [w for w in words if r.y0 - 3 <= w["y"] <= r.y1 + 3 and w["x"] > sw_x1 + 1]
        desc.sort(key=lambda w: (round(w["y"] / 4), w["x"]))
        text = " ".join(w["t"] for w in desc)
        caps = [t for t in re.findall(r"[A-ZÁÉÍÓÚÑÜ][A-ZÁÉÍÓÚÑÜ\-]+(?:\s*-\s*)?", text)
                if len(t.strip(" -")) >= 3 or t.strip() == "-"]
        desc_txt = re.sub(r"\s*-\s*$", "", " ".join(caps)).replace(" - ", " - ").strip()
        desc_txt = re.sub(r"\s*-\s*", " - ", re.sub(r"(\w)-\s+(\w)", r"\1 - \2", desc_txt))
        desc_txt = re.sub(r"\s+", " ", desc_txt)
        code_w = [w["t"] for w in words if r.y0 - 1 <= w["y"] <= r.y1 + 1 and r.x0 - 1 <= w["x"] <= r.x1]
        above = [a for a in ages_by_y if a[0] < r.y0]
        # Edad: el encabezado principal más cercano por encima (y el sub-encabezado, si lo hay)
        heads = [a[1] for a in above]
        mains = ("CUATERNARIO", "TERCIARIO", "CRETÁCICO", "CRETACICO", "JURÁSICO", "JURASICO", "TRIÁSICO",
                 "TRIASICO", "PALEOZOICO", "PÉRMICO", "PERMICO", "PRECÁMBRICO", "ROCAS")
        main = next((h for h in reversed(heads) if h.upper() in mains), None)
        k = max((i for i, h in enumerate(heads) if h == main), default=-1)
        sub = heads[-1] if heads and k < len(heads) - 1 and heads[-1].upper() not in ("ÍGNEAS", "IGNEAS",
                                                                                     "INTRUSIVAS") else None
        if main and main.upper() == "ROCAS":
            age_txt = "Rocas ígneas intrusivas"
        else:
            age_txt = " ".join(x for x in (main, sub) if x) or None
        desc_txt = fix_text(desc_txt) if desc_txt else ""
        out.append({"color": col, "code": _ocr_code(page, r, lang) or "".join(code_w).strip("|"),
                    "desc": desc_txt.title() if desc_txt else "", "age": age_txt})
    return out


def _ocr_code(page, r, lang="spa"):
    """Clave escrita en negro dentro de una muestra de color (aunque el fondo sea oscuro): se binariza por color."""
    import os
    import tempfile
    import pymupdf as fitz
    pix = page.get_pixmap(clip=fitz.Rect(r.x0 + 0.5, r.y0 + 0.5, r.x1 - 0.5, r.y1 - 0.5), dpi=600)
    data = pix.samples
    n = pix.n
    out = bytearray()
    for i in range(0, len(data), n):
        out.append(0 if max(data[i], data[i + 1], data[i + 2]) < 70 else 255)
    gray = fitz.Pixmap(fitz.csGRAY, pix.width, pix.height, bytes(out), False)
    path = os.path.join(tempfile.mkdtemp(), "c.png")
    gray.save(path)
    txt = "".join(t[0] for t in sorted(_ocr_lines(path, "block", lang), key=lambda t: (round(t[2] / 40), t[1])))
    return re.sub(r"[^\w()?\-−]", "", txt.replace("\n", "")).replace("−", "-")


def _norm_code(c):
    return re.sub(r"[^a-z0-9?є]", "", (c or "").lower().replace("−", "-"))


def assign_units(polys, labs, legend=None):
    """Clave, descripción y edad de cada polígono.

    - Etiqueta dentro del polígono, salvo que contradiga lo que dice claramente su color (las etiquetas de
      unidades pequeñas se ponen pegadas al borde y caen en el vecino).
    - Sin etiqueta: la clave más votada de su color. Color sin etiquetas: la clave leída en la leyenda.
    - Descripción y edad: de la entrada de la leyenda de esa clave (si dos unidades comparten color, se
      distinguen por la clave leída en la muestra).
    -> [(geom, clave, color, descripción, edad, fuente)]"""
    import difflib
    from collections import Counter, defaultdict
    from osgeo import ogr
    legend = legend or []
    leg_colors = defaultdict(list)
    for e in legend:
        leg_colors[e["color"]].append(e)
    pts = []
    for code, X, Y in labs:
        p = ogr.Geometry(ogr.wkbPoint)
        p.AddPoint_2D(X, Y)
        pts.append((code, p))
    found = []
    votes = defaultdict(Counter)
    for col, g, _o in polys:
        inside = Counter(code for code, p in pts if g.Contains(p))
        found.append([g, inside, col])
        for code, k in inside.items():
            votes[col][code] += k
    strong = {}
    for col, v in votes.items():
        code, k = v.most_common(1)[0]
        total = sum(v.values())
        if k >= 3 and k >= 0.6 * total:
            strong[col] = code

    def entry_for(code, col):
        cands = leg_colors.get(col, [])
        if len(cands) == 1:
            return cands[0]
        if cands:
            nc = _norm_code(code)
            best = max(cands, key=lambda e: difflib.SequenceMatcher(None, nc, _norm_code(e["code"])).ratio())
            return best
        return {}

    out = []
    for g, inside, col in found:
        code, src = None, None
        water = _is_water(col) and col not in leg_colors
        if water:
            code, src = "H2O", "color (agua)"
        elif inside:
            code = inside.most_common(1)[0][0]
            src = "etiqueta"
            allowed = [e["code"] for e in leg_colors.get(col, []) if e.get("code")]
            if allowed and code not in allowed:
                # La leyenda dice que ese color es otra unidad: la etiqueta es del vecino.
                ok = [c for c in inside if c in allowed]
                code = ok[0] if ok else (allowed[0] if len(allowed) == 1 else
                                         max(allowed, key=lambda c: votes[col].get(c, 0)))
                src = "color (la etiqueta era del vecino)"
            elif not allowed and col in strong and code != strong[col]:
                code, src = strong[col], "color (la etiqueta era del vecino)"
        elif leg_colors.get(col) and any(e.get("code") for e in leg_colors[col]):
            allowed = [e["code"] for e in leg_colors[col] if e.get("code")]
            code = allowed[0] if len(allowed) == 1 else max(allowed, key=lambda c: votes[col].get(c, 0))
            src = "color (leyenda)"
        elif col in strong or col in votes:
            code, src = (strong.get(col) or votes[col].most_common(1)[0][0]), "color"
        if not code:
            cands = leg_colors.get(col, [])
            if len(cands) == 1 and cands[0]["code"]:
                code, src = cands[0]["code"], "leyenda (OCR)"
        e = {"desc": "Cuerpo de agua", "age": ""} if water else entry_for(code or "", col)
        out.append((g, code or "sin clave", col, e.get("desc", ""), e.get("age", "") or "", src or "ninguna"))
    return out


def dissolve(units):
    """Une los polígonos vecinos de la misma clave (ArcInfo los parte en la cuadrícula). -> misma estructura."""
    from collections import defaultdict
    groups = defaultdict(list)
    meta = {}
    for g, code, col, desc, age, src in units:
        groups[(code, col)].append(g)
        meta.setdefault((code, col), (desc, age, src))
    out = []
    for key, gs in groups.items():
        # Las teselas de ArcInfo dejan rendijas de milímetros: se cierran con un buffer de ida y vuelta.
        u = gs[0].Buffer(0.5)
        for g in gs[1:]:
            u = u.Union(g.Buffer(0.5))
        u = u.Buffer(-0.5)
        parts = [u.GetGeometryRef(i).Clone() for i in range(u.GetGeometryCount())] \
            if u.GetGeometryName() in ("MULTIPOLYGON", "GEOMETRYCOLLECTION") else [u]
        for part in parts:
            if part.GetGeometryName() == "POLYGON" and part.GetArea() > 1.0:
                desc, age, src = meta[key]
                out.append((part, key[0], key[1], desc, age, src))
    return out


def color_votes(polys, labs):
    """{color: Counter(clave)} con las etiquetas que caen en los polígonos de cada color."""
    from collections import Counter, defaultdict
    from osgeo import ogr
    pts = []
    for code, X, Y in labs:
        p = ogr.Geometry(ogr.wkbPoint)
        p.AddPoint_2D(X, Y)
        pts.append((code, p))
    votes = defaultdict(Counter)
    for col, g, _o in polys:
        for code, p in pts:
            if g.Contains(p):
                votes[col][code] += 1
    return votes


def fix_legend_codes(legend, labs, votes=None, min_ratio=0.55):
    """Corrige las claves leídas por OCR en la leyenda con las claves exactas escritas en el mapa (texto real):
    «TpaeCep» -> «TpaeCgp», «Ks(3D» -> «Ks(?)D». Si se sabe qué etiquetas caen en ese color (votes), manda el
    mapa: una muestra cuyo color está etiquetado casi siempre con la misma clave toma esa clave."""
    import difflib
    from collections import Counter
    votes = votes or {}
    codes = sorted({c for c, _x, _y in labs})
    per_color = Counter(e["color"] for e in legend)
    sim = lambda a, b: difflib.SequenceMatcher(None, _norm_code(a), _norm_code(b)).ratio()  # noqa: E731
    for e in legend:
        if e["code"] in codes:
            continue
        v = votes.get(e["color"])
        best = None
        if v and per_color[e["color"]] == 1 and not e["code"]:
            # Sin clave legible en la muestra: la que domina claramente en ese color (un polígono grande puede
            # contener etiquetas de muchas unidades vecinas, así que basta con que sea la más votada con ventaja).
            ranked = v.most_common(2)
            top, k = ranked[0]
            second = ranked[1][1] if len(ranked) > 1 else 0
            if k >= 3 and k >= 1.5 * second:
                best = top
        if not best and v and per_color[e["color"]] == 1:
            top, k = v.most_common(1)[0]
            if k >= 2 and k >= 0.5 * sum(v.values()) and (not e["code"] or sim(e["code"], top) >= 0.6 or
                                                           _norm_code(e["code"]) in _norm_code(top)):
                best = top
        if not best and v and e["code"]:
            cand = max(v, key=lambda c: sim(e["code"], c))
            if sim(e["code"], cand) >= 0.7 and v[cand] >= 2:
                best = cand
        if not best and e["code"]:
            # Sin respaldo de las etiquetas de ese color, solo si el parecido es muy alto (errores de 1-2 letras
            # del OCR); «TmB» no se cambia por «TomA».
            cand = max(codes, key=lambda c: sim(e["code"], c), default=None)
            if cand and sim(e["code"], cand) >= 0.8:
                best = cand
        if best:
            e["code_ocr"], e["code"] = e["code"], best
    return legend


# ------------------------------------------------------------------ proceso completo
TARGETS = {"ITRF2008": "ITRF2008", "ITRF92": "ITRF92", "WGS84": "WGS84", "NAD27": "NAD27", "original": None}


def _shifted(g, dx, dy):
    from osgeo import ogr
    wkb = g.Clone()
    def mv(geom):
        n = geom.GetGeometryCount()
        if n:
            for i in range(n):
                mv(geom.GetGeometryRef(i))
        else:
            for i in range(geom.GetPointCount()):
                x, y = geom.GetX(i), geom.GetY(i)
                geom.SetPoint_2D(i, x + dx, y + dy)
    mv(wkb)
    return wkb if wkb.IsValid() else wkb.Buffer(0)
    _ = ogr  # noqa


def hatches(drawings, geo, units):
    """Rayados de color encima de una unidad (PpiCz en H13-C49 es verde con rayas rojas y por eso se ve café).
    -> {(clave, color): (color de las rayas, ángulo de QGIS, separación mm, grosor mm)}. Sólo si el rayado cubre la mitad
    o más de la unidad: el de una zona mineralizada pasa por encima de varias y no es de ninguna."""
    from collections import Counter, defaultdict
    from osgeo import ogr
    try:
        from .structures import _segments
    except ImportError:
        from structures import _segments
    x0, y0, x1, y1 = geo["frame"]
    size = math.hypot(geo["T"][0], geo["T"][3])                  # metros por punto
    env = [(u[0].GetEnvelope(), u) for u in units]
    found = defaultdict(lambda: [0.0, 0.0, 0.0])
    for d in drawings:
        r, ink = d["rect"], d.get("color")
        if d.get("type") != "s" or not ink or max(ink) - min(ink) < 0.25 or len(d["items"]) < 6 or \
                r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        segs = _segments(d)
        angles = Counter(int(math.degrees(math.atan2(a[1] - b[1], b[0] - a[0])) % 180 / 5 + 0.5) % 36 * 5 for a, b in segs)
        if not angles:
            continue
        ang, n = angles.most_common(1)[0]
        if n < 0.8 * len(segs):
            continue
        ux, uy = math.cos(math.radians(ang)), -math.sin(math.radians(ang))
        rows = sorted({round(((a[0] + b[0]) * uy - (a[1] + b[1]) * ux) / 2, 1) for a, b in segs})
        gaps = sorted(v - u for u, v in zip(rows, rows[1:]) if v - u > 0.3)
        if len(gaps) < 4 or not 0.4 <= gaps[len(gaps) // 2] <= 8:
            continue
        gap = gaps[len(gaps) // 2]
        key = ("#%02x%02x%02x" % tuple(int(round(v * 255)) for v in ink[:3]), ang)
        for a, b in segs:
            X, Y = apply(geo["T"], (a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            pt = ogr.Geometry(ogr.wkbPoint)
            pt.AddPoint_2D(X, Y)
            u = next((u for e, u in env if e[0] <= X <= e[1] and e[2] <= Y <= e[3] and u[0].Contains(pt)), None)
            if u:
                f = found[(u[1], u[2]), key]
                f[0] += math.hypot(b[0] - a[0], b[1] - a[1]) * gap * size * size
                f[1], f[2] = gap, d.get("width") or 0.24
    area = Counter()
    for u in units:
        area[u[1], u[2]] += u[0].GetArea()
    out = {}
    for (unit, (ink, ang)), (cover, gap, width) in sorted(found.items(), key=lambda t: t[1][0]):
        if cover >= 0.5 * area[unit]:
            out[unit] = (ink, ang, round(gap * 0.3528, 2), round(width * 0.3528, 2))
    return out


def structure_lines(drawings, geo, page=None):
    """Fallas, anticlinales y sinclinales de la carta -> [(tipo, inferida, geometría OGR en el SRC de la carta)],
    recortadas al marco del mapa."""
    from osgeo import ogr
    try:
        from . import structures, structure_symbols
    except ImportError:  # usado como módulo suelto
        import structures
        import structure_symbols
    x0, y0, x1, y1 = geo["frame"]
    found = structures.extract(drawings, (x0 - 25, y0 - 25, x1 + 25, y1 + 25),
                               words=_words(page) if page is not None else None,
                               laterals=structure_symbols.glyph_marks(page, structure_symbols.LATERALS)
                               if page is not None else (),
                               symbols=structure_symbols.line_marks(page) if page is not None else ())
    T = geo["T"]
    clip = geo.get("clip") or _ogr_polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], T)
    out = []
    for kind, inferred, line, source in found:
        g = ogr.Geometry(ogr.wkbLineString)
        for px, py in line:
            X, Y = apply(T, px, py)
            g.AddPoint_2D(X, Y)
        g = g.Intersection(clip)
        if g is None or g.IsEmpty() or g.Length() < 50:
            continue
        out.append((kind, inferred, g, source))
    return out


def alteration_zones(drawings, geo, page, canceled=None):
    """Zonas rayadas de alteración -> [(geometría OGR en el SRC de la carta, abreviaturas de su rótulo)]."""
    try:
        from . import alteration
    except ImportError:  # usado como módulo suelto
        import alteration
    return alteration.extract(drawings, geo, page.get_text("words"), canceled)


def measure_rows(drawings, geo, page, source=None):
    """Rumbos y echados dibujados en la carta -> renglones con x_original, y_original en el SRC de la carta."""
    try:
        from . import datos_estructurales as datos, structure_symbols as sym
    except ImportError:  # usado como módulo suelto
        import datos_estructurales as datos
        import structure_symbols as sym
    marks = sym.measures(sym.merge_bundles(drawings), geo["frame"], _words(page), sym.glyph_marks(page))
    return datos.from_chart(marks, lambda x, y: apply(geo["T"], x, y), source)


def place_rows(rows, dat, zone, out_sr, shift=None, clip=None, margin=1500.0):
    """Pone X, Y (SRC de salida) a cada medición, con la misma transformación que los contactos. Un informe puede
    venir en otro datum o en la zona UTM vecina a la de su carta: ese renglón usa los suyos. Lo que cae fuera de la hoja se aparta."""
    from osgeo import ogr, osr
    area = clip.Buffer(margin) if clip is not None else None
    out, away, cts = [], 0, {}
    for r in rows:
        d = r.get("datum") if r.get("datum") in DATUM_EPSG else dat
        z = r.get("zona") if r.get("zona") and abs(r["zona"] - zone) == 1 else zone
        if shift and d == dat and z == zone:
            X, Y = r["x_original"] + shift[0], r["y_original"] + shift[1]
        else:
            if (d, z) not in cts:
                sr = osr.SpatialReference()
                sr.ImportFromEPSG(DATUM_EPSG[d][1](z))
                sr.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
                cts[d, z] = None if sr.IsSame(out_sr) else osr.CoordinateTransformation(sr, out_sr)
            X, Y = r["x_original"], r["y_original"]
            if cts[d, z] is not None:
                X, Y = cts[d, z].TransformPoint(X, Y)[:2]
        pt = ogr.Geometry(ogr.wkbPoint)
        pt.AddPoint_2D(X, Y)
        if area is not None and not area.Contains(pt):
            away += 1
            continue
        out.append(dict(r, X=X, Y=Y, datum=d))
    return out, away


def true_datum(chart, rows, dat, zone, out_sr, shift=None, clip=None):
    """Hay informes que dicen un datum y traen las coordenadas en otro (se corren unos 200 m). Los símbolos de la carta
    lo delatan: por documento, si con el otro datum coinciden claramente más, se usa ése. -> (renglones, avisos)."""
    try:
        from . import datos_estructurales as datos
    except ImportError:
        import datos_estructurales as datos
    out, notes, docs = [], [], {}
    for r in rows:
        docs.setdefault(r.get("documento"), []).append(r)
    for doc, mine in docs.items():
        def score(d):
            some = [dict(r, datum=d) if d else r for r in mine]
            return datos.agreeing(chart, place_rows(some, dat, zone, out_sr, shift, clip)[0])
        now = score(None) if chart else 0
        best = max(((score(d), d) for d in ("NAD27", "ITRF92")), default=(0, None)) if chart and now < 0.5 * len(mine) else (0, None)
        if best[0] >= 8 and best[0] > 3 * now:
            said = mine[0].get("datum") or dat
            mine = [dict(r, datum=best[1], nota="; ".join(t for t in (r.get("nota"), "coordenadas en %s, no en %s: así caen "
                         "sobre los símbolos de la carta" % (best[1], said)) if t)) for r in mine]
            notes.append("Las coordenadas de %s están en %s aunque el informe diga %s: así %d de sus %d mediciones caen "
                         "sobre el símbolo que dibuja la carta." % (doc or "el informe", best[1], said, best[0], len(mine)))
        out += mine
    return out, notes


def page_raster(page, geo, out_tif, epsg_src, epsg_out=None, shift=None, dpi=200, margin=8):
    """Renderiza el marco del mapa de la página y lo guarda como GeoTIFF georreferenciado con la misma afín que
    los vectores (página -> UTM de la carta), ya en el SRC de salida. -> ruta del GeoTIFF o None."""
    import os
    import pymupdf as fitz
    from osgeo import gdal, osr
    import numpy as np
    x0, y0, x1, y1 = geo["frame"]
    if geo.get("clip") is not None:              # el marco puede ser el de los cruces, más chico que la hoja
        a, b, c, d, e, f = geo["T"]
        det = a * e - b * d
        ring = geo["clip"].GetGeometryRef(0)
        for X, Y in (ring.GetPoint_2D(i) for i in range(ring.GetPointCount())):
            px, py = (e * (X - c) - b * (Y - f)) / det, (a * (Y - f) - d * (X - c)) / det
            x0, y0, x1, y1 = min(x0, px), min(y0, py), max(x1, px), max(y1, py)
    x0, y0 = max(page.rect.x0, x0 - margin), max(page.rect.y0, y0 - margin)
    x1, y1 = min(page.rect.x1, x1 + margin), min(page.rect.y1, y1 + margin)
    s = dpi / 72.0
    # Que el ráster no pase de ~12 000 px por lado (memoria en equipos de 8 GB).
    s = min(s, 12000.0 / max(1.0, (x1 - x0)), 12000.0 / max(1.0, (y1 - y0)))
    pm = page.get_pixmap(matrix=fitz.Matrix(s, s), clip=fitz.Rect(x0, y0, x1, y1), alpha=False)
    arr = np.frombuffer(pm.samples, dtype=np.uint8).reshape(pm.height, pm.width, pm.n)
    a, b, c, d, e, f = geo["T"]
    # píxel (col, fila) -> página (x0 + col/s, y0 + fila/s) -> UTM con T
    gt = [a * x0 + b * y0 + c, a / s, b / s, d * x0 + e * y0 + f, d / s, e / s]
    if shift:
        gt[0] += shift[0]
        gt[3] += shift[1]
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(epsg_out if shift else epsg_src)
    reproject = bool(epsg_out and epsg_out != epsg_src and not shift)
    tmp = out_tif + (".tmp.tif" if reproject else "")
    for q in (out_tif, tmp):
        if os.path.exists(q):
            os.remove(q)
    drv = gdal.GetDriverByName("GTiff")
    ds = drv.Create(tmp, pm.width, pm.height, 3, gdal.GDT_Byte,
                    ["COMPRESS=DEFLATE", "TILED=YES", "PHOTOMETRIC=RGB"] + ([] if reproject else ["BIGTIFF=IF_SAFER"]))
    ds.SetGeoTransform(gt)
    ds.SetProjection(sr.ExportToWkt())
    for i in range(3):
        ds.GetRasterBand(i + 1).WriteArray(arr[:, :, i])
    ds.FlushCache()
    ds = None
    if reproject:
        dst = osr.SpatialReference()
        dst.ImportFromEPSG(epsg_out)
        w = gdal.Warp(out_tif, tmp, dstSRS=dst.ExportToWkt(), resampleAlg="bilinear",
                      creationOptions=["COMPRESS=DEFLATE", "TILED=YES", "PHOTOMETRIC=RGB"], dstAlpha=True)
        w = None
        try:
            os.remove(tmp)
        except OSError:
            pass
    try:
        gdal.SetConfigOption("COMPRESS_OVERVIEW", "DEFLATE")
        ov = gdal.Open(out_tif, gdal.GA_Update)
        ov.BuildOverviews("AVERAGE", [2, 4, 8, 16])
        ov = None
    except Exception:
        pass
    return out_tif


def _unit_of(rows, units):
    """Anota en «unidad» la clave del polígono donde cae cada medición, si su fuente no la dice."""
    from osgeo import ogr
    boxes = [(g.GetEnvelope(), g, code) for g, code in units]
    for r in rows:
        if r.get("unidad"):
            continue
        pt = ogr.Geometry(ogr.wkbPoint)
        pt.AddPoint_2D(r["X"], r["Y"])
        r["unidad"] = next((code for (a, b, c, d), g, code in boxes
                            if a <= r["X"] <= b and c <= r["Y"] <= d and g.Contains(pt)), None)


def pdf_to_gis(pdf_path, out_path, target="ITRF2008", datum=None, page_no=0, merge=True, progress=None,
               canceled=None, ocr=True, structures=True, background=True, report_rows=None, source=None, measures_from="informe"):
    """Carta en PDF vectorial -> GeoPackage con la capa 'unidades' (clave, descripción, edad, color).

    target: SRC de salida (ITRF2008 = el oficial actual de México, NAD27, WGS84… u «original»).
    datum: el de la carta si ya lo sabes; si no, se busca escrito en el margen (OCR) y si no aparece se
    supone NAD27 (el de las cartas antiguas del INEGI y del SGM).
    report_rows: mediciones de los informes de la carta (sgm_datos), para la capa 'datos_estructurales'.
    measures_from: «informe» (los símbolos de la carta sólo si el informe no trae), «carta» o «ambos».
    source: {documento, cita, liga} de las mediciones que salen de los símbolos de la carta.
    Devuelve un resumen (dict) con lo que encontró y lo que supuso.
    """
    import os
    import pymupdf as fitz
    from collections import Counter
    from osgeo import ogr, osr
    say = progress or (lambda *_a: None)
    stop = canceled or (lambda: False)
    doc = fitz.open(pdf_path)
    page = doc[page_no]
    say(5, "Leyendo los dibujos del PDF")
    drawings = page.get_drawings()
    if stop():
        return None
    say(30, "Georreferenciando con la cuadrícula")
    geo = georef(page, drawings)
    code = sheet_code(pdf_path, page)
    if not geo and code:
        # sin rótulos de texto: por las esquinas de la hoja (clave INEGI) y la cuadrícula
        say(32, "Georreferenciando con las esquinas de la hoja %s" % code)
        b = sheet_bounds(code)
        z = utm_zone((b[0] + b[2]) / 2)
        d0 = (datum or "NAD27").upper().replace(" ", "")
        eg, uf = DATUM_EPSG.get(d0, DATUM_EPSG["NAD27"])
        geo = georef_sheet(page, drawings, b, eg, uf(z))
        if geo and ocr and not datum:
            try:
                fd = find_datum(page, geo["frame"])
            except Exception:  # noqa: BLE001
                fd = {"datum": None}
            if fd.get("datum") and fd["datum"] != d0 and fd["datum"] in DATUM_EPSG:
                eg, uf = DATUM_EPSG[fd["datum"]]
                geo = georef_sheet(page, drawings, b, eg, uf(z)) or geo
            if geo:
                geo["found_datum"] = fd
    if not geo:
        raise ValueError("No encontré la cuadrícula de coordenadas rotulada (UTM) en el PDF%s; sin ella no puedo "
                         "georreferenciar. ¿Es un PDF vectorial de una carta (no un escaneo)?" % (
                             "" if code else " ni la clave de la hoja (p. ej. F14-C58) en el nombre o el título"))
    if geo["rms_m"] > 60 or not (5000 < geo["scale"] < 1500000):
        raise ValueError("La cuadrícula del PDF no cuadra (error de %.0f m, escala 1:%.0f): no la entrego mal "
                         "ubicada. Mándame la carta para revisarla." % (geo["rms_m"], geo["scale"]))
    notes = []
    bounds = neatline_geo(page, geo["frame"])
    if not bounds and code:
        b = sheet_bounds(code)
        bounds = (b[0], b[2], b[1], b[3])
    if geo.get("by_sheet"):
        notes.append("La carta no trae los números de la cuadrícula como texto: la georreferencié con las "
                     "esquinas de la hoja %s y la cuadrícula UTM." % code)
    found = {"datum": None, "shift": None, "text": ""}
    if geo.get("found_datum"):
        found = dict({"shift": None, "text": ""}, **geo["found_datum"])
    elif ocr and not datum:
        say(35, "Buscando el datum en los márgenes")
        try:
            found = find_datum(page, geo["frame"])
        except Exception:  # noqa: BLE001 - sin OCR seguimos con lo supuesto
            found = {"datum": None, "shift": None, "text": ""}
    dat = (datum or found["datum"] or "NAD27").upper().replace(" ", "")
    if not datum and not found["datum"]:
        notes.append("No encontré el datum escrito en la carta: supuse NAD27 (el habitual de las cartas "
                     "antiguas del INEGI y del SGM). Si es otro, dímelo y la reproceso.")
    if bounds:
        zone = utm_zone((bounds[0] + bounds[1]) / 2)
    else:
        # Sin rótulos en grados: la zona UTM sale de la clave INEGI de la hoja (E14-B37 -> zona 14).
        m = re.search(r"\b[A-I]\s?(1[1-6])[\s-]?[A-D]\s?\d{2}\b", os.path.basename(pdf_path).upper() + " " +
                      page.get_text()[:20000].upper())
        zone = int(m.group(1)) if m else 14
        notes.append("No leí los rótulos en grados del marco: usé el contorno de la cuadrícula como marco y la "
                     "zona UTM %d%s." % (zone, " (de la clave de la hoja)" if m else " (supuesta)"))
    if not 11 <= zone <= 16:
        raise ValueError("La zona UTM calculada (%d) no corresponde a México; revisa la carta." % zone)
    epsg_geo, utm_of = DATUM_EPSG.get(dat, DATUM_EPSG["NAD27"])
    epsg_src = utm_of(zone)
    if bounds:
        geo["clip"] = neatline_utm(bounds, epsg_geo, epsg_src)
        fx0, fy0, fx1, fy1 = geo["frame"]
        gx, gy = apply(geo["T"], (fx0 + fx1) / 2, (fy0 + fy1) / 2)
        c = geo["clip"].Centroid()
        off = math.hypot(c.GetX() - gx, c.GetY() - gy)
        if off > 3000:
            raise ValueError("La cuadrícula UTM y el marco en grados de la carta no coinciden (están a %.0f km): "
                             "algún rótulo de la cuadrícula se leyó mal. No la entrego para no dejarla fuera de "
                             "lugar; mándame la carta." % (off / 1000.0))
    say(40, "Extrayendo los polígonos de las unidades")
    polys = unit_polygons(drawings, geo, canceled=stop)
    if polys is None:
        return None
    polys = flatten(polys, canceled=stop)
    if polys is None:
        return None
    legend = []
    if ocr:
        say(70, "Leyendo la leyenda")
        try:
            legend = read_legend(page, legend_column(legend_swatches(drawings, geo)), drawings=drawings)
        except Exception:  # noqa: BLE001
            legend = []
    labs = labels(page, geo, [e["code"] for e in legend])
    if legend:
        legend = fix_legend_codes(legend, labs, color_votes(polys, labs))
    if not legend:
        notes.append("No pude leer la leyenda (OCR): los polígonos llevan la clave pero no la descripción.")
    say(80, "Asignando claves")
    units = assign_units(polys, labs, legend)
    if merge:
        units = dissolve(units)
    try:
        stripes = hatches(drawings, geo, units)
    except Exception:  # noqa: BLE001 - es sólo el aspecto
        stripes = {}
    lines = []
    if structures:
        say(85, "Buscando fallas y pliegues")
        try:
            lines = structure_lines(drawings, geo, page)
        except Exception as e:  # noqa: BLE001 - las unidades se entregan aunque falle esto
            notes.append("No pude leer las estructuras (fallas y pliegues): %s" % e)
    altered = None                                  # None = no se pudieron leer; [] = la carta no trae
    if structures:
        say(87, "Buscando zonas de alteración")
        try:
            altered = alteration_zones(drawings, geo, page, stop)
        except Exception as e:  # noqa: BLE001
            notes.append("No pude leer las zonas de alteración: %s" % e)
    if stop():
        return None
    chart_rows = []
    if structures:
        say(88, "Leyendo los rumbos y echados")
        try:
            chart_rows = measure_rows(drawings, geo, page, dict({"documento": os.path.basename(pdf_path),
                                                                 "pagina": page_no + 1}, **(source or {})))
        except Exception as e:  # noqa: BLE001
            notes.append("No pude leer los rumbos y echados dibujados en la carta: %s" % e)
    # SRC de salida
    tgt = TARGETS.get(target, target)
    shift = None
    if tgt and tgt != dat:
        epsg_out = DATUM_EPSG[tgt][1](zone)
        if dat == "NAD27" and tgt in ("ITRF92", "ITRF2008") and found.get("shift"):
            shift = found["shift"]   # el desplazamiento oficial que trae la propia carta
    else:
        epsg_out = epsg_src
    src_sr = osr.SpatialReference()
    src_sr.ImportFromEPSG(epsg_src)
    out_sr = osr.SpatialReference()
    out_sr.ImportFromEPSG(epsg_out)
    for s in (src_sr, out_sr):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ct = None if (epsg_out == epsg_src or shift) else osr.CoordinateTransformation(src_sr, out_sr)
    say(90, "Guardando")
    if os.path.exists(out_path):
        os.remove(out_path)
    ds = ogr.GetDriverByName("GPKG").CreateDataSource(out_path)
    lyr = ds.CreateLayer("unidades", out_sr, ogr.wkbMultiPolygon)
    for name, kind in (("clave", ogr.OFTString), ("descripcion", ogr.OFTString), ("edad", ogr.OFTString),
                       ("color", ogr.OFTString), ("fuente_clave", ogr.OFTString), ("area_km2", ogr.OFTReal)):
        lyr.CreateField(ogr.FieldDefn(name, kind))

    def moved(g):
        g = g.Clone()
        if shift:
            return _shifted(g, shift[0], shift[1])
        if ct:
            g.Transform(ct)
        return g
    for g, code, col, desc, age, src in units:
        g = ogr.ForceToMultiPolygon(moved(g))
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetGeometry(g)
        for k, v in (("clave", code), ("descripcion", desc), ("edad", age), ("color", col), ("fuente_clave", src)):
            f.SetField(k, v)
        f.SetField("area_km2", round(g.GetArea() / 1e6, 4))
        lyr.CreateFeature(f)
    if lines:
        try:
            from .structures import TYPES
        except ImportError:
            from structures import TYPES
        sl = ds.CreateLayer("estructuras", out_sr, ogr.wkbMultiLineString)
        for name, kind in (("tipo", ogr.OFTString), ("nombre", ogr.OFTString), ("inferida", ogr.OFTInteger),
                           ("fuente", ogr.OFTString), ("longitud_km", ogr.OFTReal)):
            sl.CreateField(ogr.FieldDefn(name, kind))
        for kind, inferred, g, source in lines:
            g = ogr.ForceToMultiLineString(moved(g))
            f = ogr.Feature(sl.GetLayerDefn())
            f.SetGeometry(g)
            f.SetField("tipo", kind)
            f.SetField("nombre", TYPES.get(kind, kind) + (" inferida" if inferred and kind.startswith(("falla",
                                                                                                    "fractura"))
                                                          else " inferido" if inferred else ""))
            f.SetField("inferida", 1 if inferred else 0)
            f.SetField("fuente", {"simbolo": "símbolo", "rotulo": "rótulo (revisar)",
                                  "continuacion": "continuación de una línea con símbolo",
                                  "trazo": "trazo (revisar)"}.get(source, source))
            f.SetField("longitud_km", round(g.Length() / 1000.0, 3))
            sl.CreateFeature(f)
    if altered is not None:                         # la capa va aunque quede vacía: así se sabe que sí se buscaron
        try:
            from . import alteration
        except ImportError:
            import alteration
        alteration.write(ds, out_sr, [(moved(g), codes) for g, codes in altered])
    measures, dropped, compared = [], 0, {}
    if chart_rows or report_rows:
        try:
            from . import datos_estructurales as datos
        except ImportError:
            import datos_estructurales as datos
        clip = moved(geo["clip"]) if geo.get("clip") is not None else None
        near, _out = place_rows(chart_rows, dat, zone, out_sr, shift, clip)
        report_rows, moved_docs = true_datum(near, report_rows or [], dat, zone, out_sr, shift, clip)
        notes += moved_docs
        told, dropped = place_rows(report_rows, dat, zone, out_sr, shift, clip)
        compared = datos.check(near, told) if told and near else {}
        measures = datos.choose(near, told, measures_from)
        _unit_of(measures, [(moved(u[0]), u[1]) for u in units])
        if measures:
            datos.write(ds, out_sr, measures)
    ds = None
    raster = None
    if background:
        say(95, "Guardando la carta de fondo georreferenciada")
        try:
            raster = page_raster(page, geo, os.path.splitext(out_path)[0] + "_carta.tif", epsg_src, epsg_out, shift)
        except Exception as e:  # el fondo es un extra: no tumba la importación
            notes.append("No pude guardar la carta de fondo (%s)." % e)
    src_count = Counter(u[5] for u in units)
    return {
        "path": out_path, "layer": "unidades", "n": len(units), "codes": len({u[1] for u in units}),
        "rms_m": geo["rms_m"], "gcps": len(geo["gcps"]), "scale": geo["scale"], "bounds": bounds,
        "err_min": geo["err_min"], "err_max": geo["err_max"], "err_p95": geo["err_p95"],
        "datum_err_m": (None if not tgt or tgt == dat or shift else
                        (13.0 if dat == "NAD27" else 1.0)),
        "datum": dat, "datum_found": bool(found["datum"]), "epsg_src": epsg_src, "epsg_out": epsg_out,
        "shift": shift, "target": tgt or dat, "legend": len(legend), "labels": len(labs),
        "sources": dict(src_count), "notes": notes,
        "styles": sorted({(u[1], u[2], u[3]) for u in units}), "hatches": stripes,
        "structures": dict(Counter((k, bool(i)) for k, i, _g, _s in lines)),
        "structures_by_label": sum(1 for _k, _i, _g, s in lines if s == "rotulo"),
        "fractures": sum(1 for k, _i, _g, _s in lines if k == "fractura"),
        "structures_layer": "estructuras" if lines else None, "raster": raster,
        "alteration": len(altered or []), "alteration_no_label": sum(1 for _g, codes in altered or [] if not codes),
        "alteration_layer": "alteracion" if altered else None,
        "measures": len(measures), "measures_report": sum(1 for m in measures if m["fuente"] == "informe"),
        "measures_no_dip": sum(1 for m in measures if m["echado"] is None), "measures_away": dropped,
        "measures_compared": compared,
        "measures_layer": "datos_estructurales" if measures else None,
    }
