"""Trazos gruesos y mediciones de una carta del SGM en PDF vectorial.

Muchas ediciones no dibujan las fallas con una línea gruesa: la repiten de 3 a 14 veces con trazo muy fino,
desplazada unas décimas de punto. Vistas una por una parecen curvas de nivel y se perdían. ``merge_bundles`` junta
esas copias en un solo trazo con su grosor real.

``thick_lines`` encadena los trazos gruesos (los guiones de una inferida, los tramos de una misma falla) y les
pone tipo con sus símbolos, su rótulo («FALLA SAN ISIDRO», «SINCLINAL PROVIDENCIA») o, si no hay ninguno, los deja
como «falla o fractura».

``measures`` lee los símbolos de rumbo y echado dibujados en el mapa, con su número.
"""

import math
import re
from collections import defaultdict

try:
    from . import structures as st
except ImportError:                       # usado como módulo suelto
    import structures as st


class _Rect:
    __slots__ = ("x0", "y0", "x1", "y1", "width", "height")

    def __init__(self, x0, y0, x1, y1):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.width, self.height = x1 - x0, y1 - y0


def _subpaths(d):
    """Pedazos continuos de un trazo, en el orden en que se dibujaron -> [[puntos]]."""
    out = []
    for a, b in st._segments(d):
        if out and abs(out[-1][-1][0] - a[0]) < 0.02 and abs(out[-1][-1][1] - a[1]) < 0.02:
            out[-1].append(b)
        else:
            out.append([a, b])
    return out


def _as_drawing(line, base, **extra):
    xs, ys = [p[0] for p in line], [p[1] for p in line]
    P = _Pt
    return dict({"type": "s", "color": base.get("color"), "dashes": base.get("dashes"), "width": base.get("width"),
                 "items": [("l", P(*a), P(*b)) for a, b in zip(line, line[1:])],
                 "rect": _Rect(min(xs), min(ys), max(xs), max(ys))}, **extra)


class _Pt:
    __slots__ = ("x", "y")

    def __init__(self, x, y):
        self.x, self.y = x, y


def merge_bundles(drawings, max_width=0.32, max_shift=2.6):
    """Cambia cada haz de copias finas por su trazo central, con «width» = grosor que se ve y «bundle» = número de
    copias. Las copias pueden venir como dibujos seguidos o como pedazos de un solo dibujo con todas las fallas de
    la carta. Lo demás queda igual."""
    out, fine = [], []
    for d in drawings:
        if d.get("type") == "s" and st._dark(d.get("color")) and (d.get("width") or 0) <= max_width:
            subs = _subpaths(d)
            fine += [(ln, d) for ln in subs]
        else:
            out.append(d)
    cell, info = defaultdict(list), []
    for i, (ln, _d) in enumerate(fine):
        xs, ys = [p[0] for p in ln], [p[1] for p in ln]
        box = (min(xs), min(ys), max(xs), max(ys))
        info.append((box, st._polylen(ln)))
        if max(box[2] - box[0], box[3] - box[1]) >= 5:
            cell[(int(box[0] // 6), int(box[1] // 6), int(box[2] // 6))].append(i)
    done = set()
    for i, (ln, d) in enumerate(fine):
        box, L = info[i]
        if i in done or max(box[2] - box[0], box[3] - box[1]) < 5:
            continue
        k = [int(box[j] // 6) for j in range(3)]
        same = [j for a in (-1, 0, 1) for b in (-1, 0, 1) for c in (-1, 0, 1)
                for j in cell.get((k[0] + a, k[1] + b, k[2] + c), ())
                if j not in done and all(abs(u - v) < max_shift for u, v in zip(info[j][0], box))
                and abs(info[j][1] - L) < 0.1 * L + 3]
        if len(same) < 3:
            continue
        done.update(same)
        best = min(same, key=lambda j: sum(abs(u - v) for m in same for u, v in zip(info[j][0], info[m][0])))
        spread = max(max(info[j][0][c] for j in same) - min(info[j][0][c] for j in same) for c in range(4))
        out.append(_as_drawing(fine[best][0], d, width=round(spread + (d.get("width") or 0.24), 2),
                               bundle=len(same)))
    total, left, base = defaultdict(int), defaultdict(list), {}
    for i, (ln, d) in enumerate(fine):
        total[id(d)] += 1
        base[id(d)] = d
        if i not in done:
            left[id(d)].append(ln)
    for k, lines in left.items():                 # lo que no era haz vuelve como estaba
        out += [base[k]] if len(lines) == total[k] else [_as_drawing(ln, base[k]) for ln in lines]
    return out


def _heads(drawings, frame):
    """Puntas de flecha de los pliegues: triángulos con la base partida a la mitad (ahí llega el asta).
    -> [(punta, centro de la base, sencilla)]; «sencilla» = triángulo sin partir, que también puede ser un diente."""
    x0, y0, x1, y1 = frame
    segs = []
    for d in drawings:
        r = d["rect"]
        if "s" in (d.get("type") or "") and st._dark(d.get("color")) and (d.get("width") or 0) >= 0.4 and \
                not d.get("bundle") and not (r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1):
            segs += [s for s in st._segments(d) if 0.6 < st._d(*s) < 4.5]
    key = lambda p: (round(p[0] / 0.12), round(p[1] / 0.12))  # noqa: E731
    adj, pt = defaultdict(set), {}
    for a, b in segs:
        ka, kb = key(a), key(b)
        if ka != kb:
            adj[ka].add(kb)
            adj[kb].add(ka)
            pt[ka], pt[kb] = a, b
    out, seen, cell = [], set(), defaultdict(list)

    def near_(p):
        return [h for i in (-1, 0, 1) for j in (-1, 0, 1) for h in cell.get((int(p[0] // 2) + i, int(p[1] // 2) + j), ())]

    def add(h):
        out.append(h)
        cell[(int(h[1][0] // 2), int(h[1][1] // 2))].append(h)
    for m in list(adj):                         # m = centro de la base; u, v = esquinas; w = punta
        for u in adj[m]:
            for v in adj[m]:
                if not u < v:
                    continue
                M, U, V = pt[m], pt[u], pt[v]
                a, b = (U[0] - M[0], U[1] - M[1]), (V[0] - M[0], V[1] - M[1])
                if (a[0] * b[0] + a[1] * b[1]) > -0.9 * math.hypot(*a) * math.hypot(*b):
                    continue
                for w in adj[u] & adj[v]:
                    if w == m:
                        continue
                    W = pt[w]
                    h = st._d(W, M)
                    k = (round(M[0]), round(M[1]))
                    if 1.2 < h < 4 and k not in seen and \
                            abs((W[0] - M[0]) * a[0] + (W[1] - M[1]) * a[1]) < 0.5 * h * math.hypot(*a):
                        seen.add(k)
                        add((W, M, False))
    ends = defaultdict(list)                    # el asta llega al centro de la base; un diente no tiene asta
    for d in drawings:
        r = d["rect"]
        if "s" in (d.get("type") or "") and st._dark(d.get("color")) and (d.get("width") or 0) >= 0.4 and \
                not d.get("bundle") and not (r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1):
            for a, b in st._segments(d):
                if 0.3 < st._d(a, b) < 14:
                    ends[(int(a[0]), int(a[1]))].append((a, b))
                    ends[(int(b[0]), int(b[1]))].append((b, a))

    def shaft(W, M):
        u = (W[0] - M[0], W[1] - M[1])
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for a, b in ends.get((int(M[0]) + i, int(M[1]) + j), ()):
                    v = (a[0] - b[0], a[1] - b[1])
                    if st._d(a, M) < 0.6 and u[0] * v[0] + u[1] * v[1] > 0.8 * math.hypot(*u) * math.hypot(*v):
                        return True
        return False
    for d in drawings:
        r = d["rect"]
        if d.get("type") == "s" and st._dark(d.get("color")) and (d.get("width") or 0) >= 0.4 and \
                1 < max(r.width, r.height) < 4.5 and not (r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1):
            tri = st._triangle(st._segments(d))
            if tri is None:
                continue
            tri = list(tri)[:3]
            i = max(range(3), key=lambda k: min(st._d(tri[k], tri[k - 1]), st._d(tri[k], tri[k - 2])))
            W, U, V = tri[i], tri[i - 1], tri[i - 2]
            M = ((U[0] + V[0]) / 2, (U[1] + V[1]) / 2)
            if 1.2 < st._d(W, M) < 4 and not any(st._d(M, h[1]) < 1.2 for h in near_(M)):
                add((W, M, not shaft(W, M)))
    return out


# ------------------------------------------------------------------------------- rumbos y echados
def _bar(comp):
    """(a, b, largo) si el pedazo es una barra recta corta (el rumbo)."""
    if len(comp) > 4:
        return None
    pts = [p for s in comp for p in s]
    a, b = max(((p, q) for p in pts for q in pts), key=lambda pq: st._d(*pq))
    L = st._d(a, b)
    if not 9 <= L <= 26 or st._length(comp) > 1.06 * L:
        return None
    if any(st._dist_seg(p, a, b)[0] > 0.7 for p in pts):
        return None
    return a, b, L


def _box(pts):
    """(centro, dirección, largo, lados largos) si el relleno es la cajita alargada con que el SGM marca una fractura."""
    pts = [p for i, p in enumerate(pts) if all(st._d(p, q) > 0.2 for q in pts[:i])]
    if len(pts) != 4:
        return None
    c = (sum(p[0] for p in pts) / 4, sum(p[1] for p in pts) / 4)
    pts.sort(key=lambda p: math.atan2(p[1] - c[1], p[0] - c[0]))
    sides = [(pts[i], pts[(i + 1) % 4]) for i in range(4)]
    a, b = sum(st._d(*q) for q in sides[::2]) / 2, sum(st._d(*q) for q in sides[1::2]) / 2
    long_, short = max(a, b), min(a, b)
    if not (4.5 <= long_ <= 11 and 0.9 <= short <= 3.2 and long_ > 2.6 * short):
        return None
    pair = sides[::2] if a > b else sides[1::2]
    return c, pair


def _fractures(boxes, strokes):
    """Cajita rellena pegada a su barra (a veces la barra viene cortada en dos por la caja) -> [(a, b, hacia, punta)]."""
    cell = defaultdict(list)
    for k, (p, q) in enumerate(strokes):
        cell[(int((p[0] + q[0]) / 2 // 12), int((p[1] + q[1]) / 2 // 12))].append(k)
    out = []
    for c, pair in boxes:
        near = [strokes[k] for i in (-1, 0, 1) for j in (-1, 0, 1)
                for k in cell.get((int(c[0] // 12) + i, int(c[1] // 12) + j), ())]
        best = None
        for p, q in pair:
            L = st._d(p, q)
            ux, uy = (q[0] - p[0]) / L, (q[1] - p[1]) / L
            on = [0.0, L]
            for a, b in near:
                off = [abs((z[0] - p[0]) * uy - (z[1] - p[1]) * ux) for z in (a, b)]
                pos = [(z[0] - p[0]) * ux + (z[1] - p[1]) * uy for z in (a, b)]
                if max(off) < 0.6 and min(pos) > -9 and max(pos) < L + 9:
                    on += pos
            size = max(on) - min(on)
            if size > L + 4 and size <= 26 and (best is None or size > best[0]):
                A = (p[0] + ux * min(on), p[1] + uy * min(on))
                B = (p[0] + ux * max(on), p[1] + uy * max(on))
                best = (size, A, B)
        if best:
            _s, A, B = best
            mid = ((A[0] + B[0]) / 2, (A[1] + B[1]) / 2)
            out.append((A, B, (c[0] - mid[0], c[1] - mid[1]), c))
    return out


def _flows(chevrons, strokes):
    """Flecha ancha de flujo: una barra corta y, a unos 8 puntos, una punta abierta que mira al echado."""
    out = []
    for tip, u, v in chevrons:
        m = ((u[0] + v[0]) / 2, (u[1] + v[1]) / 2)
        h = st._d(tip, m)
        if h < 1.5:
            continue
        ax, ay = (tip[0] - m[0]) / h, (tip[1] - m[1]) / h
        for a, b in strokes:
            L = st._d(a, b)
            if not 6 <= L <= 10 or abs((b[0] - a[0]) * ax + (b[1] - a[1]) * ay) > 0.15 * L:
                continue
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            d = (tip[0] - mid[0], tip[1] - mid[1])
            if 6 < d[0] * ax + d[1] * ay < 9.5 and abs(d[0] * ay - d[1] * ax) < 1.0:
                out.append((a, b, d, tip))
                break
    return out


def _crossed(comp):
    """Barra atravesada por su flecha y dibujadas de un solo trazo -> (barra (a, b, largo), flecha, triángulo) o None."""
    if not 5 <= len(comp) <= 14:
        return None
    tri = st._triangle(comp)
    if tri is None:
        return None
    rest = [q for q in comp if not all(any(st._d(z, t) < 0.12 for t in tri) for z in q)]
    lines = []
    for a, b in sorted(rest, key=lambda q: -st._d(*q)):
        L = st._d(a, b)
        for ln in lines:
            if max(st._dist_seg(z, *ln)[0] if st._dist_seg(z, *ln)[0] < 0.3 else
                   abs((z[0] - ln[0][0]) * (ln[1][1] - ln[0][1]) - (z[1] - ln[0][1]) * (ln[1][0] - ln[0][0])) /
                   st._d(*ln) for z in (a, b)) < 0.35:
                ln[:] = max(((p, q) for p in (*ln, a, b) for q in (*ln, a, b)), key=lambda pq: st._d(*pq))
                break
        else:
            if L > 0.8:
                lines.append([a, b])
    if len(lines) != 2:
        return None
    lines.sort(key=lambda q: -st._d(*q))
    L = st._d(*lines[0])
    return ((*lines[0], L), tuple(lines[1]), tri) if 9 <= L <= 26 and 1.8 <= st._d(*lines[1]) <= 11 else None


# Tipo de letra «simbolos» de las cartas recientes: cada símbolo es una letra girada. (tipo, dónde queda el centro
# del símbolo en tamaños de letra a lo largo y a la izquierda del renglón, ¿la barra va atravesada al renglón?)
GLYPHS = {"h": ("foliacion", 0.265, 0.0, False), "!": ("fractura", 0.25, 0.29, True),
          "‰": ("foliacion_magmatica", 0.27, 0.27, False), "é": ("falla", 0.26, 0.0, False),
          "M": ("estratificacion", 0.25, 0.0, False), "i": ("pseudoestratificacion", 0.25, 0.13, False),
          "≈": ("veta", 0.27, 0.06, False)}


LATERALS = "╟╠|}d"                               # las medias flechas de una falla lateral, en el mismo tipo de letra
# Las flechas de los pliegues, también letras: (tipo, dónde queda el eje, a lo largo y a la izquierda del renglón)
FOLD_GLYPHS = {"\\": ("anticlinal", 0.22, 0.29), "]": ("sinclinal", 0.22, 0.29),
               "^": ("anticlinal_recumbente", 0.25, 0.19), "_": ("sinclinal_recumbente", 0.25, 0.19),
               "╟": ("falla_lateral", 0.25, 0.1), "╠": ("falla_lateral", 0.25, 0.1), "|": ("falla_lateral", 0.25, -0.1),
               "}": ("falla_lateral", 0.25, -0.1), "d": ("falla_lateral", 0.25, 0.16)}
TEETH = {"(": 1, ")": 1, ",": -1, "ò": 1}        # dientes de cabalgadura: a qué lado del renglón


def glyph_marks(page, letters=None, font="simbolos"):
    """Letras de un tipo de símbolos de una página -> [(letra, x, y, (dx, dy), tamaño)]."""
    letters = letters or GLYPHS
    name = lambda t: t.lower().replace(" ", "")  # noqa: E731
    if not any(font in name(f[3]) for f in page.get_fonts()):
        return []
    return [(ch["c"], ch["origin"][0], ch["origin"][1], ln["dir"], sp["size"])
            for bl in page.get_text("rawdict")["blocks"] for ln in bl.get("lines", ())
            for sp in ln["spans"] if font in name(sp["font"]) for ch in sp["chars"] if ch["c"] in letters]


def line_marks(page):
    """Marcas de pliegues y cabalgaduras escritas como letras -> [(tipo, (x, y) sobre la línea, rumbo, hacia dónde apunta)]."""
    out = []
    for c, x, y, (dx, dy), z in glyph_marks(page, FOLD_GLYPHS):
        kind, along, left = FOLD_GLYPHS[c]
        out.append((kind, (x + z * (along * dx + left * dy), y + z * (along * dy - left * dx)), (dx, dy), (-dy, dx)))
    teeth = [g for g in glyph_marks(page, TEETH, "esrigeology") if g[0] != "ò"]
    for c, x, y, (dx, dy), _z in teeth + glyph_marks(page, "ò"):         # «ò» suelta es la punta de un pliegue buzante
        way = (dy * TEETH[c], -dx * TEETH[c])
        up = 0.126 * _z if TEETH[c] < 0 else 0.0          # «,» cuelga de la línea; los otros se apoyan en ella
        out.append(("falla_inversa", (x + up * dy, y - up * dx), (dx, dy), way))
    return out


def _from_glyphs(glyphs, frame):
    x0, y0, x1, y1 = frame
    out = []
    for c, x, y, (dx, dy), size in glyphs:
        kind, along, left, across = GLYPHS[c]
        mid = (x + size * (along * dx + left * dy), y + size * (along * dy - left * dx))
        if not (x0 <= mid[0] <= x1 and y0 <= mid[1] <= y1):
            continue                             # la simbología del margen
        ux, uy = (dy, -dx) if across else (dx, dy)
        way = (dx, dy) if across else (dy, -dx)
        r = 0.28 * size
        out.append(((mid[0] - ux * r, mid[1] - uy * r), (mid[0] + ux * r, mid[1] + uy * r), way,
                    (mid[0] + 4 * way[0], mid[1] + 4 * way[1]), kind))
    return out


def measures(drawings, frame, words, glyphs=()):
    """Símbolos de rumbo y echado -> [{x, y, rumbo, dir (vector de página hacia donde inclina) o None, echado,
    tipo, bar}] en coordenadas de página. El echado es el número escrito junto a la rayita (None si no se lee)."""
    x0, y0, x1, y1 = frame
    bars, ticks, tris, boxes, strokes, chevrons = [], [], [], [], [], []
    for d in drawings:
        r = d["rect"]
        if r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        t = d.get("type") or ""
        if "s" in t and st._dark(d.get("color")) and (d.get("width") or 0) >= 0.4 and not (
                d.get("bundle") and max(r.width, r.height) > 26):
            for c in st._parts(st._segments(d), max_len=6.5):
                L = st._length(c)
                b = _bar(c)
                if len(c) == 1 and 2.5 <= L <= 26:
                    strokes.append(c[0])
                elif len(c) == 2 and 6 <= L <= 11 and abs(st._d(*c[0]) - st._d(*c[1])) < 0.6:
                    ends = [(p, q, r) for p, q in (c[0], c[0][::-1]) for z, r in (c[1], c[1][::-1]) if st._d(p, z) < 0.1]
                    if ends and 5 < st._d(ends[0][1], ends[0][2]) < 7.5:
                        chevrons.append(ends[0])
                cross = None if b else _crossed(c)
                if cross:
                    bars.append(cross[0])
                    ticks.append(cross[1])
                    tris.append((cross[2], False))
                    continue
                if b:
                    bars.append(b)
                elif len(c) == 1 and 1.8 <= L <= 7.5:
                    ticks.append(c[0])
                elif st._triangle(c) is not None and L < 16:
                    tris.append((st._triangle(c), False))
        elif t == "f" and st._dark(d.get("fill")) and max(r.width, r.height) < 7:
            segs = st._segments(d)               # un relleno se cierra solo aunque el PDF no repita el primer punto
            tri = st._triangle(segs + [(segs[-1][1], segs[0][0])] if segs else segs)
            if tri is not None and len(tri) == 3 and max(r.width, r.height) > 1.5:
                tris.append((tri, True))
        if t == "f" and st._dark(d.get("fill")) and max(r.width, r.height) < 12 and len(d["items"]) <= 4:
            b = _box([p for q in st._segments(d) for p in q])
            if b:
                boxes.append(b)
    cell = defaultdict(list)
    for k, (a, b) in enumerate(ticks):
        for p in (a, b, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)):
            cell[(int(p[0] // 10), int(p[1] // 10))].append(k)
    tcell = defaultdict(list)
    for tri, filled in tris:
        c = (sum(p[0] for p in tri) / len(tri), sum(p[1] for p in tri) / len(tri))
        tcell[(int(c[0] // 10), int(c[1] // 10))].append((tri, filled, c))
    nums = []
    for w in words or ():
        m = re.fullmatch(r"(\d{1,2})\s*[°º]?", w["text"].strip())
        if m and int(m.group(1)) <= 90:
            nums.append((int(m.group(1)), w["x"], w["y"]))
    ncell = defaultdict(list)
    for n in nums:
        ncell[(int(n[1] // 30), int(n[2] // 30))].append(n)
    out = []
    for a, b, L in bars:
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        cx, cy = int(mid[0] // 10), int(mid[1] // 10)
        found = []
        near = [t for i in (-1, 0, 1) for j in (-1, 0, 1) for t in tcell.get((cx + i, cy + j), ())]
        points = [(((t[0][0] + t[1][0]) / 2, (t[0][1] + t[1][1]) / 2), c) for t, full, c in near if not full for t in (
            (t[0], t[1]), (t[1], t[2]), (t[2], t[0]))]        # puntas de flecha: a dónde les llega el asta
        for k in {k for i in (-1, 0, 1) for j in (-1, 0, 1) for k in cell.get((cx + i, cy + j), ())}:
            p, q = ticks[k]
            h = st._d(p, q)
            if abs((q[0] - p[0]) * ux + (q[1] - p[1]) * uy) > 0.35 * h:
                continue
            sp = (p[0] - a[0]) * uy - (p[1] - a[1]) * ux      # distancia con signo a la barra
            sq = (q[0] - a[0]) * uy - (q[1] - a[1]) * ux
            foot = p if abs(sp) < abs(sq) else q
            along = (foot[0] - a[0]) * ux + (foot[1] - a[1]) * uy
            off = abs(along - L / 2) / L
            head = next((z for z in (p, q) if any(st._d(z, t) < 0.6 or st._d(z, c) < 1.6 for t, c in points)), None)
            if head is not None and off < 0.3 and abs(sp - sq) > 0.8 * h and st._d(head, mid) > 1.2:
                found.append((off, "pseudoestratificacion", (head[0] - mid[0], head[1] - mid[1]), head))
            elif min(abs(sp), abs(sq)) < 0.9 and off < 0.3:
                far = q if foot is p else p
                found.append((off, "tick", (far[0] - foot[0], far[1] - foot[1]), far))
            elif min(abs(sp), abs(sq)) < 0.9 and off > 0.42 and 0.9 * h < abs(sp - sq):
                found.append((off, "remate", None, mid))
            elif min(abs(sp), abs(sq)) < 0.9 and 0.9 * h < abs(sp - sq) and h < 4.5 and off <= 0.42:
                found.append((off, "otra", None, mid))
            elif sp * sq < 0 and abs(abs(sp) - abs(sq)) < 0.35 * h and off < 0.2:
                found.append((off, "vertical", None, mid))
        for tri, filled, c in near:
            if st._d(c, mid) < 7:
                base = [p for p in tri if st._dist_seg(p, a, b)[0] < 0.9]
                if len(base) == 2 and filled:
                    found.append((0.0, "foliacion", (c[0] - mid[0], c[1] - mid[1]), c))
        if any(f[1] == "remate" for f in found) and not any(f[1] in ("foliacion", "pseudoestratificacion") for f in found):
            continue                             # rayita en la punta: tramo del contorno de una zona mineralizada
        if len([f for f in found if f[1] == "otra"]) > 1 and any(f[1] == "tick" for f in found) and L < 20:
            continue                             # tres rayitas repartidas: un guion de una falla normal inferida
        found = [f for f in found if f[1] not in ("remate", "otra")]
        if not found or len([f for f in found if f[1] == "tick"]) > 1 and not any(
                f[1] == "vertical" for f in found):
            ticks_ = [f for f in found if f[1] == "tick"]
            same = len(ticks_) == 2 and ticks_[0][2][0] * ticks_[1][2][0] + ticks_[0][2][1] * ticks_[1][2][1] < 0
            if not same:
                continue                         # varias rayitas de un lado: falla normal, no una medición
            found = [(0.0, "vertical", None, mid)]
        _o, kind, vec, tip = min(found, key=lambda f: (f[1] not in ("foliacion", "pseudoestratificacion"), f[0]))
        out.append((a, b, vec, tip, kind))
    out = [(*m, "fractura") for m in _fractures(boxes, strokes)] + [(*m, "flujo") for m in _flows(chevrons, strokes)] + \
        _from_glyphs(glyphs, frame) + out
    # el mismo símbolo dibujado dos veces
    seen, uniq = [], defaultdict(list)
    for a, b, vec, tip, kind in out:
        x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        key = (int(x // 4), int(y // 4))
        if any(math.hypot(o["x"] - x, o["y"] - y) < 1.0 and abs(_cos(o["strike"], (0, 0), (b[0] - a[0], b[1] - a[1]))) > 0.98
               for i in (-1, 0, 1) for j in (-1, 0, 1) for o in uniq.get((key[0] + i, key[1] + j), ())):
            continue
        m = {"x": x, "y": y, "strike": (b[0] - a[0], b[1] - a[1]), "dir": vec, "echado": 90 if kind == "vertical" else None,
             "tipo": "rumbo_echado" if kind in ("tick", "vertical") else kind, "bar": (a, b), "tip": tip}
        uniq[key].append(m)
        seen.append(m)
    # Cada número es de un solo símbolo: se reparten del más cercano al más lejano.
    pairs = []
    for k, m in enumerate(seen):
        if m["echado"] is not None:
            continue
        tip, vec = m.pop("tip"), m["dir"]
        nx, ny = int(tip[0] // 30), int(tip[1] // 30)
        for v, wx, wy in (n for i in (-1, 0, 1) for j in (-1, 0, 1) for n in ncell.get((nx + i, ny + j), ())):
            dist = math.hypot(wx - tip[0], wy - tip[1])
            if vec is not None and (wx - m["x"]) * vec[0] + (wy - m["y"]) * vec[1] < 0:
                dist += 6                        # el número va del lado al que inclina
            if dist < 22:
                m.setdefault("cerca", []).append(v)      # todos los números escritos junto al símbolo
            if dist < 17:
                pairs.append((dist, k, v, (wx, wy)))
    used = set()
    for _dist, k, v, where in sorted(pairs):
        if seen[k]["echado"] is None and where not in used:
            seen[k]["echado"] = v
            used.add(where)
    return seen


# ---------------------------------------------------------------------------------- trazos gruesos
LONG_GAP = 30.0
_LABEL = (("anticlinal", r"ANTI?L?CLINAL|ANTIFORM"), ("sinclinal", r"SINCLINAL|SINFORM"),
          ("falla_inversa", r"CABALGADURA|FALLA\s*INVERSA|NAPA"), ("falla_normal", r"FALLA\s*NORMAL"),
          ("falla_lateral", r"FALLA\s*(?:LATERAL|DE\s*RUMBO|DEXTRAL|SINI?ESTRAL)"), ("lineamiento", r"LINEAMIENTO"),
          ("falla", r"FALLA|FAULT"), ("fractura", r"FRACTURA"), ("dique", r"\bDIQUES?\b"))


def _simplify(line, tol):
    if len(line) < 3:
        return list(line)
    k, far = max(((i, st._dist_seg(p, line[0], line[-1])[0]) for i, p in enumerate(line[1:-1], 1)),
                 key=lambda t: t[1])
    if far <= tol:
        return [line[0], line[-1]]
    return _simplify(line[:k + 1], tol)[:-1] + _simplify(line[k:], tol)


def _section(line, words):
    """¿Es una línea de sección (A—A')? Muy larga, de tramos rectos y con su letra o su triángulo en la punta."""
    if st._polylen(line) < 250:
        return False
    s = _simplify(line, 1.2)
    legs = [(a, b) for a, b in zip(s, s[1:]) if st._d(a, b) >= 60]
    if not 1 <= len(legs) <= 3 or sum(st._d(*g) for g in legs) < 0.85 * st._polylen(line):
        return False
    hook = len(s) - 1 > len(legs)                    # el triángulo de la punta quedó encadenado
    letter = any(re.fullmatch(r"[A-H]['´`’”\"]*", w["text"].strip()) and
                 min(math.hypot(w["x"] - p[0], w["y"] - p[1]) for p in (legs[0][0], legs[-1][1])) < 45
                 for w in words or ())
    return hook or letter or sum(st._d(*g) for g in legs) > 700


def clean(found, bars, words, drawings=(), sections=True):
    """Quita lo que no es estructura: líneas de sección con sus puntas, y rumbos vecinos encadenados."""
    grid = st._Grid()
    for k, b in enumerate(bars):
        grid.add(b, k)
    ends, out, cuts = [], [], []
    for r in found:
        if sections and _section(r[2], words):
            ends += [r[2][0], r[2][-1]]
            cuts.append(r[2])
        else:
            out.append(r)
    res = []
    guides = [w for kind, w in _labels(words, (-1e9, -1e9, 1e9, 1e9)) if kind == "lineamiento"]
    for r in out:
        size = st._polylen(r[2])
        if r[3] == "trazo" and (_hooks(r[2]) > 1 or _along(r[2], guides)):
            continue                           # triángulos de una línea de sección, o un lineamiento con su rótulo
        if r[3] == "trazo" and size < 80 and (_section_end(r[2], words, cuts) or _end_bars(r[2], drawings)):
            continue
        xs, ys = [p[0] for p in r[2]], [p[1] for p in r[2]]
        if size < 60 and max(max(xs) - min(xs), max(ys) - min(ys)) < 0.45 * size and r[0] != "falla_inversa":
            continue                           # letra o símbolo encadenado, no una línea
        if r[0] == "falla_normal" and r[1] and size < 30:
            continue
        if size < 60:
            pts = st._resample(r[2], 12)
            if sum(1 for p in pts if grid.near(p, 0.8)) >= 0.5 * len(pts):
                continue
            if any(max(st._d(p, e) for p in (r[2][0], r[2][-1])) < 45 for e in ends):
                continue
        res.append(r)
    return continue_axes(res, words)


def _hooks(line):
    """Vueltas hacia atrás de una línea; una falla no las tiene, los triángulos A y A' de una sección sí."""
    return sum(1 for a, b, c in zip(line, line[1:], line[2:])
               if (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0)


def _along(line, labels):
    """¿Corre la línea pegada y paralela a alguno de estos rótulos?"""
    return any(far < 22 and abs(v[0] * w["dir"][0] + v[1] * w["dir"][1]) > 0.96 * math.hypot(*v)
               for w in labels for far, v in [min((st._dist_seg((w["x"], w["y"]), a, b) for a, b in zip(line, line[1:])),
                                                  key=lambda h: h[0])])


_FOLDS = ("anticlinal", "sinclinal", "anticlinal_recumbente", "sinclinal_recumbente")


def continue_axes(found, words):
    """Un eje de pliegue lleva su símbolo una sola vez: los tramos sin símbolo que siguen en la misma dirección (tras un
    hueco, o corridos por la falla que los corta) toman el tipo de su vecino. También nombra ejes con el rótulo
    escrito en horizontal junto a su punta («ANTICLINAL SAN FELIPE»). -> misma lista"""
    found = list(found)
    todo = {i for i, r in enumerate(found) if r[0] in ("falla_fractura", "fractura") and r[3] == "trazo"}
    dirs = [_out_dirs(r[2]) for r in found]
    for kind, w in ((k, w) for k, w in _labels(words, (-1e9, -1e9, 1e9, 1e9)) if k in _FOLDS):
        def dist(i):
            return min(st._dist_seg((w["x"], w["y"]), a, b)[0] for a, b in zip(found[i][2], found[i][2][1:]))
        if abs(w["dir"][1]) > 0.1 or not any(dist(i) < 40 for i in todo):
            continue                             # los rótulos inclinados ya se compararon con su línea
        if any(dist(i) < 40 for i, r in enumerate(found) if r[0] in _FOLDS):
            continue
        i = min(todo, key=dist)
        if min(math.hypot(p[0] - w["x"], p[1] - w["y"]) for p in (found[i][2][0], found[i][2][-1])) < 45 and \
                st._polylen(found[i][2]) > 60:
            found[i] = (kind, found[i][1], found[i][2], "rotulo")
            todo.discard(i)

    def neighbours(i):
        for end, (p, v) in enumerate(dirs[i]):
            for j, r in enumerate(found):
                if j == i or r[0] not in _FOLDS:
                    continue
                for q, u in dirs[j]:
                    dx, dy = q[0] - p[0], q[1] - p[1]
                    ahead, aside = dx * v[0] + dy * v[1], abs(dx * v[1] - dy * v[0])
                    cos = u[0] * v[0] + u[1] * v[1]
                    if -10 < ahead < 45 and aside < 13 and cos < -0.94:
                        yield (aside < 2.5 + 0.15 * max(ahead, 0) and cos < -0.965 and ahead > -3, end,
                               ahead + 3 * aside, r[0])
    while True:
        new = []
        for i in todo:
            near = sorted(neighbours(i), key=lambda t: t[2])
            sure = [n for n in near if n[0]]
            family = {n[3].split("_")[0] for n in (sure or near)}
            if len(family) == 1 and (sure or {n[1] for n in near} == {0, 1}):
                new.append((i, (sure or near)[0][3]))
        for i, kind in new:
            found[i] = (kind, found[i][1], found[i][2], "continuacion")
            todo.discard(i)
        if not new:
            return found


def _end_bars(line, drawings):
    """¿Tiene una barrita atravesada en cada punta (|——|)? Es una obra o una zona medida, no una falla."""
    ends = [(line[0], line[1]), (line[-1], line[-2])]
    ok = [False, False]
    for d in drawings:
        r = d["rect"]
        if d.get("type") != "s" or not st._dark(d.get("color")):
            continue
        for k, (p, q) in enumerate(ends):
            if ok[k] or not (r.x0 - 1 < p[0] < r.x1 + 1 and r.y0 - 1 < p[1] < r.y1 + 1):
                continue
            ok[k] = any(3 < st._d(a, b) < 12 and math.hypot((a[0] + b[0]) / 2 - p[0], (a[1] + b[1]) / 2 - p[1]) < 1.2
                        and _cos(a, b, (q[0] - p[0], q[1] - p[1])) < 0.3 for a, b in st._segments(d))
    return all(ok)


def _section_end(line, words, cuts):
    """Trazo corto que cruza una línea de sección y lleva su letra (A') en la punta."""
    mid = st._resample(line, 3)[1]
    if st._polylen(line) > 80 or not any(st._dist_seg(mid, a, b)[0] < 5 for c in cuts for a, b in zip(c, c[1:])):
        return False
    return any(
        re.fullmatch(r"[A-H]['´`’”\"]", w["text"].strip()) and
        min(math.hypot(w["x"] - p[0], w["y"] - p[1]) for p in (line[0], line[-1])) < 30 for w in words or ())


def orient(found, drawings, frame, hooks, teeth=()):
    """Voltea cada línea para que sus dientes o rayitas (y las puntas de un pliegue recumbente) queden a la derecha de
    su sentido: así la simbología los dibuja del mismo lado que la carta. -> misma lista"""
    grid = st._Grid()
    for k, r in enumerate(found):
        if r[0] in ("falla_normal", "falla_inversa"):
            along = 0.0
            for a, b in zip(r[2], r[2][1:]):
                grid.add((a, b), (k, a, b, along))
                along += st._d(a, b)
    side, bins = defaultdict(float), defaultdict(lambda: defaultdict(int))
    x0, y0, x1, y1 = frame
    if any(r[0] in ("falla_normal", "falla_inversa") for r in found):
        for d in drawings:
            r = d["rect"]
            ink = d.get("color") or d.get("fill")
            if r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1 or not (st._dark(ink) or st._red(ink)) or \
                    (d.get("width") or 1) < 0.4:
                continue
            for p, q in st._segments(d):
                if not 0.8 < st._d(p, q) < 5:
                    continue
                m = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                h = grid.near(m, 3.5)
                if not h or h[0] < 0.35:
                    continue
                k, a, b, along = h[2]
                bins[k][int((along + st._d(a, m)) // _BIN)] += 1 if (b[0] - a[0]) * (m[1] - a[1]) - (
                    b[1] - a[1]) * (m[0] - a[0]) > 0 else -1
    lettered = defaultdict(lambda: defaultdict(int))        # dientes escritos como letras: mandan sobre los trazos vecinos
    for p, n in teeth:
        h = grid.near(p, 2.0)
        if h and found[h[2][0]][0] == "falla_inversa":
            k, a, b, along = h[2]
            lettered[k][int((along + st._d(a, p)) // _BIN)] += 1 if h[1][0] * n[1] - h[1][1] * n[0] > 0 else -1
    bins.update(lettered)
    out = []
    for k, r in enumerate(found):
        if r[0].endswith("_recumbente") and hooks:
            best = min(((*st._dist_seg(m, a, b), n) for m, n in hooks for a, b in zip(r[2], r[2][1:])),
                       key=lambda t: t[0])
            _dist, v, n = best
            side[k] = v[0] * n[1] - v[1] * n[0]
            out.append((r[0], r[1], r[2][::-1], *r[3:]) if side[k] < 0 else r)
            continue
        for sign, line in _by_side(r[2], bins.get(k)):
            out.append((r[0], r[1], line[::-1] if sign < 0 else line, *r[3:]))
    return out


_BIN = 30.0


def _by_side(line, votes):
    """Parte la línea donde sus marcas cambian de lado (dos cabalgaduras que se tocan quedaron en una)."""
    if not votes:
        return [(1, line)]
    n = int(st._polylen(line) // _BIN) + 1
    signs = [(v > 0) - (v < 0) for v in (votes.get(i, 0) for i in range(n))]
    runs = []                                   # [signo, primer tramo, último tramo]
    for i, sg in enumerate(signs):
        if sg and (not runs or runs[-1][0] != sg):
            runs.append([sg, i, i])
        elif runs:
            runs[-1][2] = i
    solid = []
    for run in runs:                            # un tramo suelto de signo contrario es ruido
        if solid and (solid[-1][0] == run[0] or run[2] == run[1]):
            solid[-1][2] = run[2]
        else:
            solid.append(run)
    if len(solid) > 1 and solid[0][1] == solid[0][2]:
        solid.pop(0)
    out, rest, start = [], list(line), 0.0
    for run in solid[1:]:
        cut = run[1] * _BIN - start
        acc = 0.0
        for i, (a, b) in enumerate(zip(rest, rest[1:]), 1):
            acc += st._d(a, b)
            if acc >= cut:
                break
        out.append(rest[:i + 1])
        rest, start = rest[i:], start + acc
    out.append(rest)
    return [(run[0], ln) for run, ln in zip(solid, out) if len(ln) > 1]


def _out_dirs(line, reach=14.0):
    res = []
    for ln in (line, line[::-1]):
        far = next((q for q in ln[1:] if st._d(q, ln[0]) > reach), ln[-1])
        h = st._d(ln[0], far) or 1.0
        res.append((ln[0], ((ln[0][0] - far[0]) / h, (ln[0][1] - far[1]) / h)))
    return res


def thick_lines(drawings, frame, words, known=(), bars=(), max_gap=16.0, hooks=None):
    """-> [(tipo, inferida, puntos, fuente)] de los haces (trazos gruesos) que ``known`` no cubre."""
    x0, y0, x1, y1 = frame
    grid = st._Grid()
    for k, r in enumerate(known):
        for sg in zip(r[2], r[2][1:]):
            grid.add(sg, k)
    bgrid = st._Grid()
    for k, (a, b) in enumerate(bars):
        bgrid.add((a, b), k)
    lines = []
    bundled = any(d.get("bundle") for d in drawings)
    for d in drawings:
        r = d["rect"]
        # sin haces en la carta, cuentan los trazos sueltos de 0.9 pt o más (nada de caminos ni bordes)
        thick = d.get("bundle") or (not bundled and d.get("type") == "s" and st._dark(d.get("color")) and
                                    0.9 <= (d.get("width") or 0) <= st.MAX_WIDTH)
        if not thick or r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1 or max(r.width, r.height) < 5:
            continue
        for comp in st._parts(st._segments(d)):
            L = st._length(comp)
            if L < 5 or st._closed(comp):
                continue
            line = max(st._chain([comp]), key=st._polylen)
            ext = st._d(line[0], line[-1])
            tri = any(st._triangle(c) is not None for c in st._components(st._segments(d)))
            if tri and L > 100:
                continue                       # línea de sección A—A'
            if L > 60 and (st._turning(line) > 0.035 * L or ext < 0.55 * L):
                continue                       # camino, arroyo o contorno
            mid = line[len(line) // 2]
            if L < 26 and (bgrid.near(mid, 0.8) or bgrid.near(line[0], 0.8)):
                continue
            if L < 40 and ext < 0.93 * L:
                continue                       # cortina de una presa o un bordo
            lines.append(line)
    n = len(lines)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    cell, dirs, linked = defaultdict(list), [_out_dirs(ln) for ln in lines], defaultdict(bool)
    for i, ds in enumerate(dirs):
        for k, (p, _v) in enumerate(ds):
            cell[(int(p[0] // LONG_GAP), int(p[1] // LONG_GAP))].append((i, k))
    pairs = []
    for i, ds in enumerate(dirs):
        for k, (p, v) in enumerate(ds):
            c = (int(p[0] // LONG_GAP), int(p[1] // LONG_GAP))
            for j, m in (e for a in (-1, 0, 1) for b in (-1, 0, 1) for e in cell.get((c[0] + a, c[1] + b), ())):
                if j <= i:
                    continue
                q, u = dirs[j][m]
                gap = st._d(p, q)
                # guiones largos dejan huecos largos, pero entonces deben apuntarse mejor
                far = gap > max_gap
                if gap > min(LONG_GAP, 0.4 * min(st._polylen(lines[i]), st._polylen(lines[j]))) and far or \
                        v[0] * u[0] + v[1] * u[1] > (-0.95 if far else -0.86):
                    continue
                if gap > 2 and ((q[0] - p[0]) * v[0] + (q[1] - p[1]) * v[1]) / gap < (0.96 if far else 0.86):
                    continue
                pairs.append((gap, i, k, j, m))
    used = set()
    for gap, i, k, j, m in sorted(pairs):        # cada punta sigue sólo a su vecina más cercana
        if (i, k) in used or (j, m) in used:
            continue
        used.update(((i, k), (j, m)))
        parent[find(i)] = find(j)
        if gap > 1.5:
            linked[i] = linked[j] = True
    groups = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(i)
    lgrid = st._Grid(cell=12.0)
    for i, ln in enumerate(lines):
        for sg in zip(ln, ln[1:]):
            lgrid.add(sg, i)
    total = {g: sum(st._polylen(lines[i]) for i in ids) for g, ids in groups.items()}
    marks = _marks(drawings, frame, lgrid, find, bgrid, hooks if hooks is not None else [])
    kinds = {}
    for g, v in marks.items():
        fold = {k: v[k] for k in ("anticlinal", "sinclinal", "anticlinal_recumbente", "sinclinal_recumbente") if v[k]}
        if fold:
            kinds[g] = max(fold, key=fold.get)
        elif v["half"]:
            kinds[g] = "falla_lateral"
        elif v["tooth"] >= max(3, total[g] / 60):
            kinds[g] = "falla_inversa"
        elif v["tick"] >= max(3, total[g] / 60):
            kinds[g] = "falla_normal"
        else:
            fold = {k[1:]: n for k, n in v.items() if k[0] == "?"}     # puntas sencillas: sólo sin otra marca
            if fold:
                kinds[g] = max(fold, key=fold.get)
    kinds = {g: (k, "simbolo") for g, k in kinds.items()}
    scores = []
    for li, (kind, w) in enumerate(_labels(words, frame)):
        dx, dy = w["dir"]

        def dist(line):
            d, v = min((st._dist_seg((w["x"], w["y"]), a, b) for a, b in zip(line, line[1:])), key=lambda h: h[0])
            cos = abs(v[0] * dx + v[1] * dy) / (math.hypot(*v) * math.hypot(dx, dy) + 1e-9)
            return d if cos > 0.8 else 1e9
        for g, ids in groups.items():
            d = min(dist(lines[i]) for i in ids)
            if d < 30:
                scores.append((d, li, g, kind))
        d = min((dist(r[2]) for r in known if len(r[2]) > 1), default=1e9)
        if d < 30:
            scores.append((d, li, None, kind))      # el rótulo es de una línea ya reconocida
    taken = set()
    for _dist, li, g, kind in sorted(scores, key=lambda t: t[:2]):   # un rótulo nombra una sola línea
        if li in taken:
            continue
        taken.add(li)
        if g is None:
            continue
        old = kinds.get(g, (None, ""))[0]
        if old is None:
            kinds[g] = (kind, "rotulo")
        elif kind in ("anticlinal", "sinclinal") and not old.startswith(kind):
            kinds[g] = (kind, "rotulo")          # la flecha era de un eje vecino: manda el nombre
        elif kind.startswith("falla") and not old.startswith("falla"):
            kinds[g] = (kind, "rotulo")
    out = []
    for g, ids in groups.items():
        size = total[g]
        if size < 12:
            continue
        kind, source = kinds.get(g, (None, "trazo"))
        if kind is None and size < 22:
            continue                           # bordos y otros símbolos de obras
        if kind in (None, "falla"):
            straight = len(ids) == 1 and st._d(lines[ids[0]][0], lines[ids[0]][-1]) > 0.985 * size
            kind = "falla" if kind else ("fractura" if straight and size < 90 else "falla_fractura")
        if kind == "lineamiento" or (len(ids) == 1 and size > 150 and st._graticule_like(lines[ids[0]])):
            continue
        # tramo inferido: guiones cortos de una cadena; los tramos largos son ciertos aunque sigan en guiones
        sizes = sorted(st._polylen(lines[i]) for i in ids if linked[i])
        regular = len(sizes) > 3 and len(sizes) == len(ids) and sizes[-1] < 110
        dash = [i for i in ids if linked[i] and (regular or st._polylen(lines[i]) < 45)]
        solid = [i for i in ids if i not in dash]
        if len(dash) == 1 and solid:
            dash = []
            solid = ids
        for part, inferred, gap in ((solid, False, 1.6), (dash, True, LONG_GAP)):
            for line in _join([lines[i] for i in part], gap):
                if sum(1 for p in line if grid.near(p, 1.6)) < 0.6 * len(line) and st._polylen(line) >= 10:
                    out.append((kind, inferred, line, source))
    return out


def without_spikes(found, drawings):
    """Quita de las fallas las puntas de sus rayitas (al encadenar guiones, la línea se iba por ellas en zigzag) y los
    dientes sueltos que quedaron como una línea cerrada diminuta."""
    drawn = set()
    key = lambda p, q: tuple(sorted(((round(p[0], 1), round(p[1], 1)), (round(q[0], 1), round(q[1], 1)))))  # noqa: E731
    for d in drawings:
        if "s" in (d.get("type") or "") and max(d["rect"].width, d["rect"].height) > 0.8:
            drawn.update(key(a, b) for a, b in st._segments(d))

    def turn(a, b, c):
        u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        h = math.hypot(*u) * math.hypot(*v)
        return h and (u[0] * v[0] + u[1] * v[1]) / h < 0.6
    out = []
    for r in found:
        line = [p for i, p in enumerate(r[2]) if i == 0 or st._d(p, r[2][i - 1]) > 0.05]
        if r[0].startswith("falla") and len(line) > 2:
            if st._d(line[0], line[-1]) < 0.3 and st._polylen(line) < 14:
                continue
            loop = True
            while loop:                          # la línea que da la vuelta a un diente y sigue
                loop = next(((i, j) for i in range(len(line)) for j in range(i + 2, min(i + 6, len(line)))
                             if st._d(line[i], line[j]) < 0.3 and st._polylen(line[i:j + 1]) < 14), None)
                if loop:
                    line = line[:loop[0]] + line[loop[1]:]
            keep = []
            for i, b in enumerate(line):
                a, c = line[i - 1] if i else None, line[i + 1] if i + 1 < len(line) else None
                before, after = a and key(a, b) in drawn, c and key(b, c) in drawn
                spike = False
                if a and c and before != after:
                    spike = st._d(a, b) < 9 and turn(a, b, c) if before else st._d(b, c) < 9 and turn(a, b, c)
                elif not a and after and st._d(b, c) < 3 and len(line) > i + 2:
                    spike = turn(b, c, line[i + 2])
                elif not c and before and st._d(a, b) < 3 and i > 1:
                    spike = turn(line[i - 2], a, b)
                if not spike:
                    keep.append(b)
            line = keep
        if len(line) > 1:
            out.append((*r[:2], line, *r[3:]))
    return out


def symbol_lines(drawings, frame, marks, known=(), hooks=None):
    """Cartas recientes: el eje o la cabalgadura es un trazo sencillo (o guiones) y su símbolo son letras (`line_marks`).
    -> (líneas nuevas [(tipo, inferida, puntos, fuente)], lo ya conocido sin lo que era la misma línea)."""
    x0, y0, x1, y1 = frame
    marks = [m for m in marks if x0 <= m[1][0] <= x1 and y0 <= m[1][1] <= y1]
    if not marks:
        return [], list(known)
    lines, thin = [], set()
    teeth = {(int(p[0] // 12) + u, int(p[1] // 12) + v) for k, p, _d, _w in marks if k == "falla_inversa"
             for u in (-1, 0, 1) for v in (-1, 0, 1)}
    for d in drawings:
        r = d["rect"]
        w = d.get("width") or 0
        if d.get("type") != "s" or not st._dark(d.get("color")) or not 0.1 <= w < 0.9 or \
                r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        # la cabalgadura inferida va en guiones finos, como los caminos: sólo cuentan los que llevan dientes
        if w < 0.45 and (int((r.x0 + r.x1) / 2 // 12), int((r.y0 + r.y1) / 2 // 12)) not in teeth:
            continue
        for comp in st._parts(st._segments(d)):
            if st._length(comp) >= 5:
                for ln in st._chain([comp]):
                    L, chord = st._polylen(ln), st._d(ln[0], ln[-1])
                    if L >= 5 and (L > 40 or chord > max(2, 0.9 * L)):            # ni bordos de presas
                        if w < 0.45 or chord <= 2:         # guion fino, o el contorno cerrado de un klippe
                            thin.add(len(lines))
                        lines.append(ln)
    grid, votes, side = st._Grid(), defaultdict(lambda: defaultdict(int)), defaultdict(float)
    old, alone = st._Grid(), []
    for k, r in enumerate(known):
        for sg in zip(r[2], r[2][1:]):
            old.add(sg, k)

    def taken(line, kinds=None):
        pts = st._resample(line, 2 + int(st._polylen(line) // 10))
        near = [old.near(p, 1.2) for p in pts]
        return sum(1 for h in near if h and (not kinds or known[h[2]][0] in kinds)) >= 0.6 * len(pts)
    for i, line in enumerate(lines):
        for sg in zip(line, line[1:]):
            grid.add(sg, i)
    for kind, p, (dx, dy), way in marks:
        best = None
        for i, a, b in {(i, sg[0], sg[1]) for u in (-1, 0, 1) for v in (-1, 0, 1)
                        for sg, i in grid.cells.get((int(p[0] // grid.cell) + u, int(p[1] // grid.cell) + v), ())}:
            far, v = st._dist_seg(p, a, b)
            if far < (2.0 if kind == "falla_inversa" else 5.0) and \
                    abs(v[0] * dx + v[1] * dy) > (0.8 if kind == "falla_inversa" else 0.9) * math.hypot(*v) and \
                    (best is None or far < best[0]):
                best = (far, i, v)
        if best:
            votes[best[1]][kind] += 1
            if kind == "falla_inversa":
                side[best[1]] += best[2][0] * way[1] - best[2][1] * way[0]
            elif kind.endswith("_recumbente") and hooks is not None:
                hooks.append((p, way))
        elif kind != "falla_inversa":
            alone.append((kind, p, (dx, dy), way))
    for kind, p, (dx, dy), way in alone:         # el símbolo cayó en el hueco entre dos guiones: ahí también va el eje
        sides = {}
        for i, line in enumerate(lines):
            for q, v in _out_dirs(line) if i not in thin else ():
                far = st._d(p, q)
                if 0 < far < 24 and abs(v[0] * dx + v[1] * dy) > 0.85 and \
                        v[0] * (p[0] - q[0]) + v[1] * (p[1] - q[1]) > 0.9 * far:
                    way_in = v[0] * dx + v[1] * dy > 0
                    if way_in not in sides or far < sides[way_in][0]:
                        sides[way_in] = (far, q)
        if len(sides) == 2:
            votes[len(lines)][kind] += 1
            lines.append([sides[True][1], sides[False][1]])
            if kind.endswith("_recumbente") and hooks is not None:
                hooks.append((p, way))
    kinds = {i: max(v, key=v.get) for i, v in votes.items()}
    kinds = {i: k for i, k in kinds.items() if k == "falla_inversa" and votes[i][k] > 1 or
             k != "falla_inversa" and i not in thin}
    # la misma línea sigue tras un hueco (guiones, o el tramo sin símbolo de un eje) si va de frente y no lleva otro símbolo
    # una falla con rayitas y además medias flechas (oblicua) se queda como normal o inversa
    kinds = {i: k for i, k in kinds.items() if k != "falla_lateral" or not taken(lines[i], ("falla_normal", "falla_inversa"))}
    tips = defaultdict(list)
    ends = [_out_dirs(ln) for ln in lines]
    for i, e in enumerate(ends):
        for k, (p, _v) in enumerate(e):
            tips[(int(p[0] // 16), int(p[1] // 16))].append((i, k))
    used, out = set(), []
    for i in sorted(kinds, key=lambda i: -st._polylen(lines[i])):
        if i in used:
            continue
        used.add(i)
        chain, sure, holes = list(lines[i]), side.get(i, 0.0), 0
        for front in (True, False):
            here, which = i, 1 if front else 0
            while True:
                p, v = ends[here][which]
                best = None
                for j, k in ((j, k) for a in (-1, 0, 1) for b in (-1, 0, 1)
                             for j, k in tips.get((int(p[0] // 16) + a, int(p[1] // 16) + b), ())):
                    if j in used or j in thin and j not in kinds or kinds.get(j, kinds[i]) != kinds[i]:
                        continue
                    q, u = ends[j][k]
                    gap = st._d(p, q)
                    curvy = kinds.get(j) == "falla_inversa"           # con dientes en los dos, puede doblar en el hueco
                    if gap > 16 or v[0] * u[0] + v[1] * u[1] > (-0.5 if curvy else -0.9) or \
                            gap > 1 and v[0] * (q[0] - p[0]) + v[1] * (q[1] - p[1]) < (0.7 if curvy else 0.94) * gap or \
                            j not in kinds and taken(lines[j]):
                        continue
                    cost = gap + 20 * (1 + v[0] * u[0] + v[1] * u[1])
                    if gap > 1:                  # de dos que siguen, el que va más de frente
                        cost += 60 * (1 - (v[0] * (q[0] - p[0]) + v[1] * (q[1] - p[1])) / gap)
                    if best is None or cost < best[0]:
                        best = (cost, j, k, gap)
                if best is None:
                    break
                _cost, j, k, gap = best
                used.add(j)
                holes += gap > 1
                nxt = lines[j] if k == 0 else lines[j][::-1]
                sure += side.get(j, 0.0) * ((1 if k == 0 else -1) if front else (1 if k == 1 else -1))
                chain = chain + nxt if front else nxt[::-1] + chain
                here, which = j, 1 - k
        if st._polylen(chain) < 12:
            continue
        if sure < 0:                             # los dientes, a la derecha del sentido de la línea
            chain = chain[::-1]
        out.append((kinds[i], holes >= 2 and holes >= st._polylen(chain) / 60, chain, "simbolo"))
    mine = st._Grid()
    for k, r in enumerate(out):
        for sg in zip(r[2], r[2][1:]):
            mine.add(sg, k)
    rest = []
    for r in known:
        if r[0] == "falla_normal" and st._d(r[2][0], r[2][-1]) < 3 < st._polylen(r[2]) / 10:
            continue                             # contorno cerrado con rayitas hacia adentro: una dolina
        pts = st._resample(r[2], 2 + int(st._polylen(r[2]) // 10))
        if sum(1 for p in pts if mine.near(p, 1.2)) < 0.6 * len(pts):
            rest.append(r)
    return out, rest


def lateral_lines(drawings, frame, glyphs, known=()):
    """Cartas recientes: la falla lateral es un trazo sencillo y sus medias flechas son letras. -> [(tipo, inferida,
    puntos, fuente)]; los demás trazos de ese mismo grosor, sin marca, salen como falla o fractura por revisar."""
    x0, y0, x1, y1 = frame
    marks = [(x + 0.27 * z * dx, y + 0.27 * z * dy, dx, dy) for _c, x, y, (dx, dy), z in glyphs
             if x0 <= x <= x1 and y0 <= y <= y1]
    if not marks:
        return []
    grid = st._Grid()
    for k, r in enumerate(known):
        for sg in zip(r[2], r[2][1:]):
            grid.add(sg, k)
    lines = []
    for d in drawings:
        r, w = d["rect"], d.get("width") or 0
        if d.get("type") != "s" or not st._dark(d.get("color")) or not 0.45 <= w < 0.9 or max(r.width, r.height) < 20 or \
                r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        for comp in st._parts(st._segments(d)):
            if st._length(comp) >= 20 and not st._closed(comp):
                lines += [(ln, w) for ln in st._chain([comp]) if st._polylen(ln) >= 20]     # varias fallas que se tocan
    hit = defaultdict(int)
    for x, y, dx, dy in marks:
        best = None
        for i, (line, _w) in enumerate(lines):
            for a, b in zip(line, line[1:]):
                far, v = st._dist_seg((x, y), a, b)
                if far < 9 and abs(v[0] * dx + v[1] * dy) > 0.94 * math.hypot(*v) and (best is None or far < best[0]):
                    best = (far, i)
        if best:
            hit[best[1]] += 1
    widths = {round(lines[i][1], 2) for i in hit}
    ticks = defaultdict(list)
    for d in drawings:
        if d.get("type") == "s" and st._dark(d.get("color")) and (d.get("width") or 0) >= 0.4:
            for a, b in st._segments(d):
                if 1 < st._d(a, b) < 5:
                    ticks[(int(a[0] // 20), int(a[1] // 20))].append((a, b))

    def ticked(line):
        """Rayitas a escuadra por cada 15 puntos de línea: 1 o más, falla normal; menos, son de otra que la cruza."""
        n = 0
        for a, b in {t for p in st._resample(line, 1 + int(st._polylen(line) // 10)) for i in (-1, 0, 1) for j in (-1, 0, 1)
                     for t in ticks.get((int(p[0] // 20) + i, int(p[1] // 20) + j), ())}:
            for p, q in zip(line, line[1:]):
                near = [st._dist_seg(z, p, q)[0] for z in (a, b)]
                if min(near) < 0.8 and _cos(a, b, (q[0] - p[0], q[1] - p[1])) < 0.4:
                    n += 1
                    break
        return n * 15 / max(1.0, st._polylen(line))
    out = []
    for i, (line, w) in enumerate(lines):
        L = st._polylen(line)
        some = st._resample(line, 1 + int(L // 10))
        owners = [grid.near(p, 1.6) for p in some]
        if sum(1 for h in owners if h) >= 0.6 * len(some):
            if hit[i] and ticked(line) < 1:      # sus rayitas eran de la falla que la cruza
                for k in {h[2] for h in owners if h}:
                    mine = st._Grid()
                    for sg in zip(line, line[1:]):
                        mine.add(sg, 0)
                    old = known[k]
                    pts = st._resample(old[2], 20)
                    if old[0] == "falla_normal" and sum(1 for p in pts if mine.near(p, 1.6)) >= 0.7 * len(pts):
                        known[k] = ("falla_lateral", old[1], old[2], "simbolo")
            continue
        if hit[i]:
            out.append(("falla_lateral", False, line, "simbolo"))
        elif round(w, 2) in widths and L >= 40 and st._turning(line) < 0.035 * L:
            out.append(("falla_normal", False, line, "simbolo") if ticked(line) >= 1 else
                       ("falla_fractura", False, line, "trazo"))
    # la falla normal inferida son guiones sueltos, cada uno con sus rayitas: se encadenan
    short = [k for k, r in enumerate(known) if r[0] == "falla_normal" and st._polylen(r[2]) < 40]
    joined = [ln for ln in _join([known[k][2] for k in short], 14.0, True) if st._polylen(ln) >= 45]
    if joined:
        whole = st._Grid()
        for k, ln in enumerate(joined):
            for sg in zip(ln, ln[1:]):
                whole.add(sg, k)
        for k in sorted(short, reverse=True):
            if whole.near(known[k][2][0], 0.5) and whole.near(known[k][2][-1], 0.5):
                del known[k]
        out += [("falla_normal", True, ln, "simbolo") for ln in joined]
    return _same_fault(out, known)


def ticked_dashes(drawings, frame, shortest=7.0, longest=20.0):
    """Los guiones de una falla normal inferida: un trazo corto con tres rayitas o más del mismo lado. Un símbolo de
    rumbo y echado tiene una sola."""
    grid, bars = st._Grid(), []
    for d in drawings:
        r = d["rect"]
        if d.get("type") != "s" or not st._dark(d.get("color")) or r.x1 < frame[0] or r.x0 > frame[2] or \
                r.y1 < frame[1] or r.y0 > frame[3] or max(r.width, r.height) > longest:
            continue
        segs = st._segments(d)
        size = sum(st._d(a, b) for a, b in segs)
        if len(segs) == 1 and 1.0 < size < 4.0:
            grid.add(segs[0], (segs[0], round(d.get("width") or 0, 2)))
        elif shortest <= size <= longest and all(st._d(a[1], b[0]) < 0.3 for a, b in zip(segs, segs[1:])):
            line = [segs[0][0]] + [s[1] for s in segs]
            if st._d(line[0], line[-1]) > 0.9 * size:
                bars.append((line, round(d.get("width") or 0, 2)))
    out = []
    for line, width in bars:
        length, sides, seen = st._d(line[0], line[-1]), [], set()
        ux, uy = (line[-1][0] - line[0][0]) / length, (line[-1][1] - line[0][1]) / length
        for p in _along_points(line):
            for _seg, (tick, w) in grid.cells.get((int(p[0] // grid.cell), int(p[1] // grid.cell)), ()):
                if w != width or tick in seen:
                    continue
                near, far = sorted(tick, key=lambda q: min(st._dist_seg(q, a, b)[0] for a, b in zip(line, line[1:])))
                v = (far[0] - near[0], far[1] - near[1])
                if min(st._dist_seg(near, a, b)[0] for a, b in zip(line, line[1:])) < 0.6 and \
                        abs(v[0] * ux + v[1] * uy) < 0.35 * math.hypot(*v):
                    seen.add(tick)
                    sides.append(ux * v[1] - uy * v[0] > 0)
        if len(sides) > 2 and len(set(sides)) == 1:
            out.append(("falla_normal", True, line, "simbolo"))
    return out


def _along_points(line, step=1.0):
    for a, b in zip(line, line[1:]):
        n = max(1, int(st._d(a, b) / step))
        for i in range(n + 1):
            yield a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n


def link_dashes(found, extra=(), longest=45.0, gap=11.0):
    """Tres guiones o más, seguidos y del mismo tipo, son una sola falla (inferida, salvo que los huecos sean mínimos).
    «extra» son guiones que sólo cuentan si forman parte de una falla así."""
    def on(line, r):
        return all(min(st._dist_seg(p, a, b)[0] for a, b in zip(line, line[1:])) < 2.6 for p in r[2])

    out = list(found)
    for kind in ("falla_normal", "falla_inversa", "falla_lateral"):
        whole = [r[2] for r in out if r[0] == kind and st._polylen(r[2]) > longest]
        more = [r for r in extra if r[0] == kind and not any(on(line, r) for line in whole)]
        short = [r for r in out if r[0] == kind and 5 < st._polylen(r[2]) <= longest and
                 not any(on(e[2], r) for e in more)] + more
        for line in _join([r[2] for r in short], gap, True):
            points = {(round(p[0], 2), round(p[1], 2)) for p in line}
            mine = [r for r in short if all((round(p[0], 2), round(p[1], 2)) in points for p in r[2])]
            holes = st._polylen(line) - sum(st._polylen(r[2]) for r in mine)
            # las que se tocan son tramos de una falla continua
            if len(mine) > 2 and holes > 2.0 * (len(mine) - 1):
                inferred = holes > 0.12 * st._polylen(line) or all(r[1] for r in mine)
                out = [r for r in out if not (r[0] == kind and st._polylen(r[2]) <= longest and on(line, r))]
                out.append((kind, inferred, line, mine[0][3]))
    return out


def cut_jogs(found):
    """Una falla desplazada por otra viene dibujada como un solo trazo que se va un tramo corto por la que la corta: son
    dos pedazos, cada uno de su lado."""
    out = []
    for r in found:
        line, start = r[2], 0
        if not r[0].startswith("falla") or r[0] == "falla_inversa":      # una cabalgadura sí da vueltas cortas
            out.append(r)
            continue
        for i in range(1, len(line) - 2):
            a, b, c, d = line[i - 1:i + 3]
            if not 0.5 < st._d(b, c) < 16:
                continue
            v, u, w = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1]), (d[0] - c[0], d[1] - c[1])
            sharp = all((p[0] * q[0] + p[1] * q[1]) < 0.7 * math.hypot(*p) * math.hypot(*q) for p, q in ((v, u), (u, w)))
            onward = v[0] * w[0] + v[1] * w[1] > 0.7 * math.hypot(*v) * math.hypot(*w)
            if sharp and onward and i + 1 > start:
                out.append((*r[:2], line[start:i + 1], *r[3:]))
                start = i + 1
        out.append((*r[:2], line[start:], *r[3:]))
    return [r for r in out if len(r[2]) > 1]


def _same_fault(found, known):
    """El tramo sin medias flechas que sigue de frente a una falla lateral (del otro lado de la que lo cruza o corrido por
    ella) es la misma falla."""
    ends = [(p, v) for r in (*found, *known) if r[0] == "falla_lateral" for p, v in _out_dirs(r[2])]
    todo, again = [i for i, r in enumerate(found) if r[3] == "trazo"], True
    while again:
        again = False
        for i in list(todo):
            mine = _out_dirs(found[i][2])
            if any(st._d(p, q) < 16 and v[0] * u[0] + v[1] * u[1] < -0.94 and
                   (st._d(p, q) < 2 or v[0] * (q[0] - p[0]) + v[1] * (q[1] - p[1]) > -0.6 * st._d(p, q))
                   for p, v in mine for q, u in ends):
                found[i] = ("falla_lateral", *found[i][1:3], "continuacion")
                todo.remove(i)
                ends += mine
                again = True
    return found


def _join(lines, gap, ahead=False):
    """Une líneas por sus puntas cercanas; con «ahead», sólo si una sigue de frente a la otra."""
    lines = [list(ln) for ln in lines]
    merged = True
    while merged:
        merged = False
        for i in range(len(lines)):
            for j in range(i + 1, len(lines)):
                a, b = lines[i], lines[j]
                best = min(((st._d(p[-1], q[0]), k) for k, (p, q) in enumerate(
                    ((a, b), (a, b[::-1]), (a[::-1], b), (a[::-1], b[::-1])))))
                if best[0] <= gap and ahead:
                    p, q = ((a, b), (a, b[::-1]), (a[::-1], b), (a[::-1], b[::-1]))[best[1]]
                    (_x, v), (_y, u) = _out_dirs(p)[1], _out_dirs(q)[0]
                    gap_v = (q[0][0] - p[-1][0], q[0][1] - p[-1][1])
                    if v[0] * u[0] + v[1] * u[1] > -0.9 or best[0] > 1 and v[0] * gap_v[0] + v[1] * gap_v[1] < 0.85 * best[0]:
                        continue
                if best[0] <= gap:
                    p, q = ((a, b), (a, b[::-1]), (a[::-1], b), (a[::-1], b[::-1]))[best[1]]
                    lines[i] = p + q
                    del lines[j]
                    merged = True
                    break
            if merged:
                break
    return lines


def _marks(drawings, frame, lgrid, find, bgrid, hooks):
    """Símbolos junto a cada trazo grueso -> {grupo: {marca: cuántas}}."""
    votes = defaultdict(lambda: defaultdict(int))
    heads = [(w, m, p) for w, m, p in _heads(drawings, frame) if not (p and lgrid.near(m, 2.0))]
    small = [d for d in drawings if not d.get("bundle")]
    # flechas de pliegue: una pareja a los lados del eje (o las dos del mismo lado si es recumbente)
    dots = defaultdict(int)
    for d in small:
        if "s" in (d.get("type") or "") and st._dark(d.get("color")) and (d.get("width") or 0) >= 0.4:
            for a, b in st._segments(d):
                if st._d(a, b) < 2.5:
                    dots[(int(a[0] // 2), int(a[1] // 2))] += 1

    def ink(x, y):
        return sum(dots.get((int(x // 2) + i, int(y // 2) + j), 0) for i in (-1, 0, 1) for j in (-1, 0, 1))
    used = set()
    for i, (tip, base, plain) in enumerate(heads):
        for j in range(i + 1, len(heads)):
            if i in used or j in used:
                continue
            tip2, base2, plain2 = heads[j]
            gap = st._d(base, base2)
            if gap > 26:
                continue
            u = (tip[0] - base[0], tip[1] - base[1])
            v = (tip2[0] - base2[0], tip2[1] - base2[1])
            hu, hv = math.hypot(*u), math.hypot(*v)
            cos = (u[0] * v[0] + u[1] * v[1]) / (hu * hv)
            mid = ((base[0] + base2[0]) / 2, (base[1] + base2[1]) / 2)
            w = ((base2[0] - base[0]) / gap, (base2[1] - base[1]) / gap) if gap else (0, 0)
            along = (u[0] * w[0] + u[1] * w[1]) / hu
            h = lgrid.near(mid, 7.0)
            if not h:
                continue
            if cos < -0.85 and abs(along) > 0.85 and h[0] < 2.5 and not (plain or plain2):
                votes[find(h[2])]["sinclinal" if along > 0 else "anticlinal"] += 1
                used.update((i, j))
            elif cos > 0.8 and abs(along) < 0.4 and 5 < gap < 20:
                n = (u[0] / hu, u[1] / hu)
                r = gap / 2
                back = max(ink(mid[0] - n[0] * k, mid[1] - n[1] * k) for k in (r * 0.8, r, r * 1.3, r * 1.7))
                front = max(ink(mid[0] + n[0] * k, mid[1] + n[1] * k) for k in (r * 0.8, r, r * 1.3, r * 1.7))
                if back or front:
                    kind = "anticlinal_recumbente" if back >= front else "sinclinal_recumbente"
                    votes[find(h[2])][("?" if plain or plain2 else "") + kind] += 1
                    used.update((i, j))
                    hooks.append((mid, n))
    segs, _dash = st._collect(small, frame)
    for comp in st._parts(segs):
        L = st._length(comp)
        if L > 22:
            continue
        pts = [p for sg in comp for p in sg]
        if st._is_half_arrow_shape(comp):
            a, b = max(comp, key=lambda sg: st._d(*sg))
            h = lgrid.near(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), 9.0)
            if h and h[0] > 0.6 and _cos(a, b, h[1]) > 0.85:
                votes[find(h[2])]["half"] += 1
        elif st._triangle(comp) is not None and L < 16:
            on = [h for h in (lgrid.near(q, 1.4) for q in st._triangle(comp)) if h]
            if len(on) == 2:
                votes[find(on[0][2])]["tooth"] += 1
        elif len(comp) == 1 and L < 5:
            on = [h for h in (lgrid.near(q, 1.4) for q in comp[0]) if h]
            if len(on) == 1 and _cos(pts[0], pts[1], on[0][1]) < 0.35 and not bgrid.near(pts[0], 1.0) and \
                    not bgrid.near(pts[1], 1.0):
                votes[find(on[0][2])]["tick"] += 1
    return votes


def _cos(a, b, v):
    return abs((b[0] - a[0]) * v[0] + (b[1] - a[1]) * v[1]) / (st._d(a, b) * math.hypot(*v) + 1e-9)


def _spaced(words, frame):
    """Rótulos muy espaciados («S I N C L I N A L   L A   P A L M A»): letra tras letra en la misma dirección."""
    x0, y0, x1, y1 = frame
    ls = [w for w in words or () if 1 <= len(w["text"].strip()) <= 3 and w["text"].strip().isalpha() and
          w["text"].strip().isupper() and x0 < w["x"] < x1 and y0 < w["y"] < y1]
    cell = defaultdict(list)
    for i, w in enumerate(ls):
        cell[(int(w["x"] // 40), int(w["y"] // 40))].append(i)
    nxt, prev = {}, {}
    cand = []
    for i, w in enumerate(ls):
        c = (int(w["x"] // 40), int(w["y"] // 40))
        for j in (k for a in (-1, 0, 1) for b in (-1, 0, 1) for k in cell.get((c[0] + a, c[1] + b), ())):
            if j == i:
                continue
            v = ls[j]
            dx, dy = v["x"] - w["x"], v["y"] - w["y"]
            d = math.hypot(dx, dy) or 1.0
            if d < 38 and (dx * w["dir"][0] + dy * w["dir"][1]) / d > 0.85 and \
                    w["dir"][0] * v["dir"][0] + w["dir"][1] * v["dir"][1] > 0.75:
                cand.append((d, i, j))
    for _dst, i, j in sorted(cand):
        if i not in nxt and j not in prev:
            nxt[i], prev[j] = j, i
    out = []
    for i in range(len(ls)):
        if i in prev or i not in nxt:
            continue
        chain, seen = [i], {i}
        while chain[-1] in nxt and nxt[chain[-1]] not in seen:
            chain.append(nxt[chain[-1]])
            seen.add(chain[-1])
        text = "".join(ls[k]["text"].strip() for k in chain)
        pos = [k for k in chain for _c in ls[k]["text"].strip()]
        for kind, rx in _LABEL:
            for m in re.finditer(rx.replace(r"\b", ""), text):
                part = [ls[k] for k in pos[m.start():m.end()]]
                dx, dy = part[-1]["x"] - part[0]["x"], part[-1]["y"] - part[0]["y"]
                h = math.hypot(dx, dy) or 1.0
                mid = part[len(part) // 2]
                out.append({"text": m.group(0), "x": mid["x"], "y": mid["y"], "dir": (dx / h, dy / h)})
    return out


def _labels(words, frame):
    x0, y0, x1, y1 = frame
    out = []
    for w in list(words or ()) + st._letter_chains(words or (), frame) + _spaced(words, frame):
        if not (x0 < w["x"] < x1 and y0 < w["y"] < y1):
            continue
        t = w["text"].upper()
        kind = next((k for k, rx in _LABEL if re.search(rx, t)), None)
        if kind:
            out.append((kind, w))
    return out
