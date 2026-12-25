"""Estructuras geológicas de una carta en PDF vectorial: fallas (normal, inversa, lateral; ciertas e inferidas),
anticlinales y sinclinales.

En las cartas del SGM (ArcInfo) cada estructura es un trazo oscuro cuyo símbolo va dibujado como pedazos del
mismo trazo: la línea principal y, encima, sus marcas. Se reconocen por la forma de esas marcas, igual que en
la leyenda:

- falla normal: rayitas perpendiculares (una punta sobre la línea);
- falla inversa / cabalgadura: dientes en V (las dos puntas sobre la línea);
- falla lateral: medias flechas paralelas a la línea, a un lado;
- anticlinal: barrita perpendicular con puntas de flecha hacia afuera del eje;
- sinclinal: puntas de flecha que tocan el eje (hacia adentro);
- «inferida»: la línea principal viene cortada en tramos (guiones).

Las curvas de nivel, ríos, caminos y contactos no llevan esas marcas y se ignoran.
"""

import math
from collections import defaultdict

_DEBUG = False
MAX_WIDTH = 3.0          # pt; las fallas principales de algunas ediciones pasan de 2 pt
TYPES = {
    "falla_normal": "Falla normal",
    "falla_inversa": "Falla inversa o cabalgadura",
    "falla_lateral": "Falla lateral",
    "falla": "Falla",
    "falla_fractura": "Falla o fractura (sin símbolo)",
    "anticlinal": "Anticlinal",
    "sinclinal": "Sinclinal",
    "anticlinal_recumbente": "Anticlinal recumbente",
    "sinclinal_recumbente": "Sinclinal recumbente",
    "fractura": "Fractura",
    "dique": "Dique",
}


def _dark(c):
    return c is not None and max(c[:3]) < 0.35


def _red(c):
    """Rojo de falla. El magenta no: con él dibuja el SGM los contactos."""
    return c is not None and c[0] > 0.6 and max(c[1], c[2]) < 0.35


def _dashed(d):
    """¿El trazo lleva guiones propios del PDF? («[4 2] 0»; «[] 0» es continuo)"""
    inside = str(d.get("dashes") or "").split("]")[0].strip("[ ")
    return any(float(v) > 0 for v in inside.replace(",", " ").split())


def _ribbon(d, max_width=2.4):
    """Línea exportada como contorno relleno (una cinta delgada) -> su eje como segmentos, o None."""
    segs = _segments(d)
    if len(segs) < 4:
        return None
    ring = [segs[0][0]]
    for a, b in segs:
        if math.hypot(a[0] - ring[-1][0], a[1] - ring[-1][1]) > 0.05:
            return None                     # varios contornos: letras o tramas
        ring.append(b)
    if math.hypot(ring[0][0] - ring[-1][0], ring[0][1] - ring[-1][1]) < 0.05:
        ring.pop()
    n = len(ring)
    if n < 4:
        return None
    perim = sum(math.hypot(ring[i][0] - ring[i - 1][0], ring[i][1] - ring[i - 1][1]) for i in range(n))
    area = abs(sum(ring[i - 1][0] * ring[i][1] - ring[i][0] * ring[i - 1][1] for i in range(n))) / 2
    width = 2 * area / perim if perim else 0.0
    if not 0.05 < width <= max_width or perim / 2 < 3 * width:
        return None
    # las puntas de la cinta son sus dos lados cortos más opuestos
    caps = [i for i in range(n) if math.hypot(ring[i][0] - ring[i - 1][0], ring[i][1] - ring[i - 1][1])
            <= 1.8 * width]
    caps = sorted(caps, key=lambda i: math.hypot(ring[i][0] - ring[i - 1][0], ring[i][1] - ring[i - 1][1]))[-14:]
    best = None
    for i in caps:
        for j in caps:
            if i < j:
                one = _polylen(ring[i:j])
                two = _polylen(ring[j:] + ring[:i])
                if one and two and (best is None or abs(one - two) < best[0]):
                    best = (abs(one - two), i, j, max(one, two))
    if best is None or best[0] > 0.15 * best[3]:
        return None
    _e, i, j, _l = best
    left, right = ring[i:j], (ring[j:] + ring[:i])[::-1]
    k = max(len(left), len(right), 2)
    axis = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(_resample(left, k), _resample(right, k))]
    return [s for s in zip(axis, axis[1:]) if s[0] != s[1]]


def _resample(line, k):
    total = _polylen(line) or 1.0
    out, acc, i = [line[0]], 0.0, 0
    for m in range(1, k - 1):
        want = total * m / (k - 1)
        while i < len(line) - 2 and acc + math.hypot(line[i + 1][0] - line[i][0], line[i + 1][1] - line[i][1]) < want:
            acc += math.hypot(line[i + 1][0] - line[i][0], line[i + 1][1] - line[i][1])
            i += 1
        h = math.hypot(line[i + 1][0] - line[i][0], line[i + 1][1] - line[i][1]) or 1.0
        t = min(1.0, (want - acc) / h)
        out.append((line[i][0] + t * (line[i + 1][0] - line[i][0]), line[i][1] + t * (line[i + 1][1] - line[i][1])))
    return out + [line[-1]]


def _segments(d):
    """Segmentos de un trazo (las curvas se aproximan por su cuerda; los cuadriláteros por sus lados)."""
    out = []
    for it in d["items"]:
        k = it[0]
        if k in ("l", "c"):
            a, b = it[1], it[-1]
            out.append(((a.x, a.y), (b.x, b.y)))
        elif k == "qu":
            q = it[1]
            pts = [(q.ul.x, q.ul.y), (q.ur.x, q.ur.y), (q.lr.x, q.lr.y), (q.ll.x, q.ll.y)]
            out += [(pts[i], pts[(i + 1) % 4]) for i in range(4)]
        elif k == "re":
            r = it[1]
            pts = [(r.x0, r.y0), (r.x1, r.y0), (r.x1, r.y1), (r.x0, r.y1)]
            out += [(pts[i], pts[(i + 1) % 4]) for i in range(4)]
    return [s for s in out if s[0] != s[1]]


def _components(segs, tol=0.06):
    """Agrupa segmentos que comparten extremos -> [[segmentos]]."""
    key = lambda p: (round(p[0] / tol), round(p[1] / tol))  # noqa: E731
    parent = list(range(len(segs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    at = {}
    for i, (a, b) in enumerate(segs):
        for p in (a, b):
            k = key(p)
            if k in at:
                ra, rb = find(i), find(at[k])
                if ra != rb:
                    parent[ra] = rb
            else:
                at[k] = i
    groups = defaultdict(list)
    for i in range(len(segs)):
        groups[find(i)].append(segs[i])
    return list(groups.values())


def _parts(segs, max_len=5.0):
    """Como _components, pero suelta las rayitas que nacen justo en un vértice de la línea: si no, la línea y sus
    marcas salen como una sola pieza y la falla no se reconoce."""
    out = []
    for comp in _components(segs):
        if len(comp) < 3:
            out.append(comp)
            continue
        key = lambda p: (round(p[0] / 0.06), round(p[1] / 0.06))  # noqa: E731
        at = defaultdict(set)
        for i, (a, b) in enumerate(comp):
            at[key(a)].add(i)
            at[key(b)].add(i)
        loose = set()
        for i, (a, b) in enumerate(comp):
            h = math.hypot(b[0] - a[0], b[1] - a[1])
            if h > max_len:
                continue
            ka, kb = key(a), key(b)
            if len(at[ka]) == 1:
                joint = kb
            elif len(at[kb]) == 1:
                joint = ka
            else:
                continue
            others = [comp[j] for j in at[joint] if j != i and j not in loose]
            if len(others) < 2:
                continue                    # es la punta de la propia línea
            if all(abs((b[0] - a[0]) * (q[0] - p[0]) + (b[1] - a[1]) * (q[1] - p[1])) <
                   0.6 * h * math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in others):
                loose.add(i)
        out.append([sg for i, sg in enumerate(comp) if i not in loose])
        out += [[comp[i]] for i in sorted(loose)]
    return out


def _length(comp):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in comp)


def _dist_seg(p, a, b):
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L2))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy), (dx, dy)


def _near(p, mains, tol):
    best = (1e9, None)
    for comp in mains:
        for a, b in comp:
            d, v = _dist_seg(p, a, b)
            if d < best[0]:
                best = (d, v)
    return best if best[0] <= tol else (None, None)


def _classify_marks(mains, marks, w):
    """Cuenta los tipos de marca alrededor de las líneas principales."""
    tol = max(0.35, w * 0.9)
    votes = defaultdict(int)
    for comp in marks:
        pts = [p for s in comp for p in s]
        uniq = []
        for p in pts:
            if all(math.hypot(p[0] - q[0], p[1] - q[1]) > 0.05 for q in uniq):
                uniq.append(p)
        on = []
        for p in uniq:
            d, v = _near(p, mains, tol)
            if d is not None:
                on.append((p, v))
        n = len(comp)
        L = _length(comp)
        tri = _triangle(comp) if n >= 3 else None
        closed = tri is not None
        if tri is not None and L < 16:
            touching = sum(1 for q in tri if _near(q, mains, tol)[0] is not None)
            if touching >= 2:
                votes["tooth"] += 1            # diente de falla inversa (base sobre la línea)
            elif touching == 1:
                votes["head_on"] += 1          # punta de flecha que toca el eje: sinclinal
            else:
                votes["head_off"] += 1         # punta hacia afuera: anticlinal
            continue
        if n == 1 and len(on) == 1:
            (p, v), = on
            a, b = comp[0]
            sx, sy = b[0] - a[0], b[1] - a[1]
            cosang = abs(sx * v[0] + sy * v[1]) / (math.hypot(sx, sy) * math.hypot(*v) + 1e-9)
            if cosang < 0.4 and L < 4.5:
                votes["tick"] += 1
            elif cosang < 0.4:
                votes["stem"] += 1        # barrita de pliegue
        elif n == 2 and len(on) >= 1 and not closed and L < 7:
            # V: dos segmentos que comparten la punta, apoyados en la línea (en las inferidas, a veces solo uno)
            (a1, b1), (a2, b2) = comp
            shared = [p for p in (a1, b1) for q in (a2, b2) if math.hypot(p[0] - q[0], p[1] - q[1]) < 0.06]
            if shared and _near(shared[0], mains, tol)[0] is None:
                votes["tooth"] += 1
        elif 2 <= n <= 3 and not on and L < 11:
            # media flecha: el segmento largo es paralelo a la línea y está a un lado
            a, b = max(comp, key=lambda s: math.hypot(s[1][0] - s[0][0], s[1][1] - s[0][1]))
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            d, v = _near(mid, mains, 4.0)
            if d is not None and d > 0.6:
                sx, sy = b[0] - a[0], b[1] - a[1]
                cosang = abs(sx * v[0] + sy * v[1]) / (math.hypot(sx, sy) * math.hypot(*v) + 1e-9)
                if cosang > 0.85:
                    votes["half_arrow"] += 1
    return votes


def _decide(votes, n_main, gaps):
    tick, tooth = votes.get("tick", 0), votes.get("tooth", 0)
    head_on, head_off = votes.get("head_on", 0), votes.get("head_off", 0)
    half = votes.get("half_arrow", 0)
    kind = None
    if tooth >= 2 and tooth >= tick and tooth > head_on + head_off:
        kind = "falla_inversa"
    elif head_on + head_off >= 1 and 2 * (head_on + head_off) >= tick:
        kind = "sinclinal" if head_on > head_off else "anticlinal"
    elif tooth >= 2 and tooth >= tick:
        kind = "falla_inversa"
    elif tick >= 2:
        kind = "falla_normal"
    elif half >= 1:
        kind = "falla_lateral"
    if not kind:
        return None, False
    inferred = n_main >= 2 and gaps >= 1
    return kind, inferred


class _Grid:
    """Índice espacial simple de segmentos (para buscar la línea más cercana a cada marca)."""

    def __init__(self, cell=8.0):
        self.cell = cell
        self.cells = defaultdict(list)

    def add(self, seg, owner):
        (ax, ay), (bx, by) = seg
        c = self.cell
        for i in range(int(min(ax, bx) // c) - 1, int(max(ax, bx) // c) + 2):
            for j in range(int(min(ay, by) // c) - 1, int(max(ay, by) // c) + 2):
                self.cells[(i, j)].append((seg, owner))

    def near(self, p, tol):
        """-> (distancia, dirección del segmento, dueño) del segmento más cercano a menos de tol, o None."""
        c = self.cell
        best = None
        for i in range(int(p[0] // c) - 1, int(p[0] // c) + 2):
            for j in range(int(p[1] // c) - 1, int(p[1] // c) + 2):
                for seg, owner in self.cells.get((i, j), ()):
                    d, v = _dist_seg(p, *seg)
                    if d <= tol and (best is None or d < best[0]):
                        best = (d, v, owner)
        return best


def _mostly(comp, segs):
    return bool(segs) and sum(1 for sg in comp if sg in segs) >= 0.5 * len(comp)


def _collect(drawings, frame, ink=_dark):
    """-> (segmentos, los que van con guiones del PDF). Segmentos de trazos oscuros (0.3-1.6 pt) y contornos de rellenos oscuros pequeños (dientes, flechas)."""
    x0, y0, x1, y1 = frame
    segs, dashed = [], set()
    for d in drawings:
        r = d["rect"]
        if r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        t = d.get("type") or ""
        if "s" in t and ink(d.get("color")) and 0.3 <= (d.get("width") or 0.5) <= MAX_WIDTH:
            if max(r.width, r.height) < 1.0:
                continue          # puntitos de tramas (rellenos con borde de grosor 0)
            sg = _segments(d)
            segs += sg
            if _dashed(d):
                dashed.update(sg)
            continue
        if t != "f" or not ink(d.get("fill")):
            continue
        axis = _ribbon(d) if max(r.width, r.height) >= 1.8 else None
        if axis:
            segs += axis
        elif max(r.width, r.height) < 6:
            sg = _segments(d)
            # dientes y puntas de flecha: 3-5 lados, de más de 1.2 pt y no rectangulares (las letras tienen
            # muchos más lados; los puntitos de las tramas son diminutos o cuadrados)
            if 3 <= len(sg) <= 5 and max(r.width, r.height) >= 1.2 and not all(
                    abs(a[0] - b[0]) < 0.02 or abs(a[1] - b[1]) < 0.02 for a, b in sg):
                segs += sg
    return segs, dashed


def _straightish(comp):
    pts = [p for s in comp for p in s]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    ext = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
    return ext >= 0.8 * _length(comp) and len(comp) <= 3


def _dash_chains(pieces, max_gap=5.0):
    """Une guiones (tramos rectos cortos) alineados en cadenas -> listas de tramos."""
    ends = []
    for k, c in enumerate(pieces):
        a, b = max(((p, q) for s1 in c for s2 in c for p in s1 for q in s2),
                   key=lambda pq: math.hypot(pq[0][0] - pq[1][0], pq[0][1] - pq[1][1]))
        ends.append((a, b))
    parent = list(range(len(pieces)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    cell = defaultdict(list)
    for i, (a, b) in enumerate(ends):
        for p in (a, b):
            cell[(int(p[0] // max_gap), int(p[1] // max_gap))].append(i)
    for i in range(len(pieces)):
        ai, bi = ends[i]
        vi = (bi[0] - ai[0], bi[1] - ai[1])
        cand = set()
        for p in (ai, bi):
            cx, cy = int(p[0] // max_gap), int(p[1] // max_gap)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    cand.update(cell.get((cx + dx, cy + dy), ()))
        for j in sorted(c for c in cand if c > i):
            aj, bj = ends[j]
            gap = min(math.hypot(p[0] - q[0], p[1] - q[1]) for p in (ai, bi) for q in (aj, bj))
            if not 0.5 < gap < max_gap:
                continue
            vj = (bj[0] - aj[0], bj[1] - aj[1])
            cosang = abs(vi[0] * vj[0] + vi[1] * vj[1]) / (math.hypot(*vi) * math.hypot(*vj) + 1e-9)
            if cosang > 0.8:
                parent[find(i)] = find(j)
    groups = defaultdict(list)
    for i in range(len(pieces)):
        groups[find(i)].append(pieces[i])
    return [g for g in groups.values() if len(g) >= 2]


def extract(drawings, frame, min_len=12.0, words=None, with_fractures=True, laterals=(), symbols=()):
    """words: rótulos del mapa [{"text", "x", "y", "dir"}] para reconocer ejes de pliegue sin símbolo (la
    mayoría de las cartas solo escriben «ANTICLINAL …» o «SINCLINAL …» a lo largo de la línea)."""
    try:
        from . import structure_symbols as sym
    except ImportError:                    # usado como módulo suelto
        import structure_symbols as sym
    drawings = sym.merge_bundles(drawings)
    bars = [m["bar"] for m in sym.measures(drawings, frame, words)]
    # los haces llevan su propia lectura: aquí sólo estorban (una falla larga junta marcas de las que cruza)
    single = [d for d in drawings if not d.get("bundle")]
    res = [r + ("simbolo",) for r in _extract_marks(single, frame, min_len) if not _is_bar(r[2], bars)]
    hooks = []
    res += sym.thick_lines(drawings, frame, words, res, bars, hooks=hooks)
    if symbols:
        new, res = sym.symbol_lines(single, frame, symbols, res, hooks)
        res += new
    if laterals:
        res += sym.lateral_lines(single, frame, laterals, res)
        res = sym.cut_jogs(res)
    if words and not any(d.get("bundle") for d in drawings):
        res += [r + ("rotulo",) for r in folds_by_labels(drawings, frame, words, [r[:3] for r in res])]
    if with_fractures:
        res += [r + ("trazo",) for r in fractures(single, frame, words, [r[:3] for r in res])
                if not _is_bar(r[2], bars)]
    if symbols:                            # aquí las fracturas llevan su letra: quita guiones, bordos y aeropistas
        res = [r for r in res if r[0] != "fractura" or r[3] != "trazo" or
               _polylen(r[2]) >= 25 and _d(r[2][0], r[2][-1]) > 0.5 * _polylen(r[2])]
    inside = lambda p: frame[0] <= p[0] <= frame[2] and frame[1] <= p[1] <= frame[3]  # noqa: E731
    res = [r for r in res if r[3] != "trazo" or 2 * sum(map(inside, r[2])) >= len(r[2])]      # el recuadro de la hoja
    res = sym.link_dashes(res, sym.ticked_dashes(single, frame))
    res = sym.without_spikes(sym.clean(res, bars, words, single, sections=not laterals), single)
    res = sym.link_dashes(res)
    return sym.orient(res, single, frame, hooks, [(p, way) for kind, p, _d, way in symbols if kind == "falla_inversa"])


def _is_bar(line, bars):
    """¿Es la barra de un símbolo de rumbo y echado?"""
    if _polylen(line) > 30:
        return False
    mid = ((line[0][0] + line[-1][0]) / 2, (line[0][1] + line[-1][1]) / 2)
    return any(_d(mid, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) < 2.5 for a, b in bars)


def _extract_marks(drawings, frame, min_len=12.0):
    res = [r for r in _extract(drawings, frame, min_len)
           if not _graticule_like(r[2]) and not _section_like(r[0], r[2])]
    # un pliegue encima de una falla es la misma línea leída con un símbolo vecino (minas, rumbos): gana la falla
    grid = _Grid()
    for k, (kind, _inf, line) in enumerate(res):
        if kind.startswith("falla"):
            for sgm in zip(line, line[1:]):
                grid.add(sgm, k)
    out = []
    for kind, inf, line in res:
        if kind in ("anticlinal", "sinclinal"):
            sample = line[::max(1, len(line) // 12)]
            if sum(1 for q in sample if grid.near(q, 1.5)) >= 0.5 * len(sample):
                continue
        out.append((kind, inf, line))
    return out


def _section_like(kind, line):
    """Líneas de sección (A-A', B-B'): rectas, largas y con flechas/triángulos solo en las puntas; se
    confunden con ejes de pliegue. Un eje de pliegue real casi nunca es una recta perfecta de más de 150 pt."""
    if kind not in ("anticlinal", "sinclinal") or len(line) < 2:
        return False
    a, b = line[0], line[-1]
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    if L < 150:
        return False
    dev = max(_dist_seg(p, a, b)[0] for p in line)
    return dev < 1.0


def _extract(drawings, frame, min_len=12.0):
    """-> [(tipo, inferida, [puntos de la línea principal en coordenadas de página])] dentro de `frame`.

    Funciona con las dos formas de dibujo de las cartas: marcas como pedazos del mismo trazo (ediciones de
    ArcInfo) o como dibujos aparte (ediciones recientes). Se usan las dos lecturas y se quitan repetidas."""
    a = extract_paths(drawings, frame, min_len)
    b = extract_global(drawings, frame, min_len)
    grid = _Grid()
    for k, (_kind, _inf, line) in enumerate(a):
        for sgm in zip(line, line[1:]):
            grid.add(sgm, k)
    out = list(a)
    for kind, inf, line in b:
        sample = line[::max(1, len(line) // 12)]
        covered = sum(1 for q in sample if grid.near(q, 1.5))
        if covered < 0.5 * len(sample):
            out.append((kind, inf, line))
    return out + _continue(drawings, frame, out)


def _continue(drawings, frame, found):
    """Tramos sin marcas que siguen a una falla: misma tinta y grosor, tocan su punta y llevan su rumbo. La
    carta sólo pone rayitas en algunos tramos cuando una falla viene partida en varios trazos."""
    faults = [r for r in found if r[0].startswith("falla")]
    if not faults:
        return []
    x0, y0, x1, y1 = frame
    grid = _Grid()
    for k, (_kind, _inf, line) in enumerate(found):
        for sgm in zip(line, line[1:]):
            grid.add(sgm, k)
    styles, free = defaultdict(int), []
    for d in drawings:
        r = d["rect"]
        col = d.get("color")
        if d.get("type") not in ("s", "fs") or not (_dark(col) or _red(col)) or max(r.width, r.height) < 8 or \
                r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        w = round(d.get("width") or 0.5, 2)
        for comp in _parts(_segments(d)):
            if _length(comp) < 8 or _closed(comp):
                continue
            line = _chain([comp])[0]
            sample = line[::max(1, len(line) // 10)]
            if sum(1 for q in sample if grid.near(q, 0.8)) >= 0.5 * len(sample):
                styles[(w, col)] += 1
            else:
                free.append(((w, col), _dashed(d), line))
    ends = defaultdict(list)

    def tips(line):
        """[(punta, rumbo hacia afuera)] medido en los últimos ~10 pt"""
        res = []
        for ln in (line, line[::-1]):
            far = next((q for q in ln[1:] if math.hypot(q[0] - ln[0][0], q[1] - ln[0][1]) > 10), ln[-1])
            v = (ln[0][0] - far[0], ln[0][1] - far[1])
            h = math.hypot(*v) or 1.0
            res.append((ln[0], (v[0] / h, v[1] / h)))
        return res

    def put(kind, line):
        for p, v in tips(line):
            ends[(int(p[0] // 4), int(p[1] // 4))].append((p, v, kind))
    for kind, _inf, line in faults:
        put(kind, line)
    out, free = [], [f for f in free if styles.get(f[0])]
    changed = True
    while changed:
        changed = False
        for f in list(free):
            _st, dash, line = f
            hit = None
            for p, v in tips(line):
                cx, cy = int(p[0] // 4), int(p[1] // 4)
                for q, u, kind in (e for i in (-1, 0, 1) for j in (-1, 0, 1) for e in ends.get((cx + i, cy + j), ())):
                    if math.hypot(p[0] - q[0], p[1] - q[1]) < 1.5 and v[0] * u[0] + v[1] * u[1] < -0.85:
                        hit = kind
            if hit:
                free.remove(f)
                out.append((hit, dash, line))
                put(hit, line)
                changed = True
    return out


def extract_paths(drawings, frame, min_len=12.0):
    """Lectura por trazo: la línea y sus marcas vienen en el mismo dibujo (cartas exportadas de ArcInfo)."""
    x0, y0, x1, y1 = frame
    out = []
    for d in drawings:
        if d.get("type") not in ("s", "fs") or not (_dark(d.get("color")) or _red(d.get("color"))):
            continue
        r = d["rect"]
        if r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        w = d.get("width") or 0.5
        if not 0.25 <= w <= MAX_WIDTH or max(r.width, r.height) < min_len:
            continue
        segs = _segments(d)
        if len(segs) < 3:
            continue
        comps = _parts(segs)
        mains, marks = _split(comps, max(0.35, w * 0.9))
        if not mains or not marks:
            continue
        votes = _classify_marks(mains, marks, w)
        kind, inferred = _decide(votes, len(mains), _gaps(mains))
        inferred = inferred or _dashed(d)
        if not kind:
            continue
        for line in _chain(mains, join_gap=6.0 if inferred else 0.3):
            xs = [q[0] for q in line]
            ys = [q[1] for q in line]
            extent = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
            if extent >= (25.0 if kind in ("anticlinal", "sinclinal") else min_len):
                out.append((_own_kind(kind, votes, line, marks, w), inferred and (_dashed(d) or _in_dashes(line, segs)), line))
    return out


def _in_dashes(line, segs):
    """¿Esta línea va en guiones? Otras del mismo trazo pueden ir en guiones y ésta no."""
    size = _polylen(line)
    if size < 30:
        return True                    # un guion suelto
    drawn = {frozenset(((round(a[0], 1), round(a[1], 1)), (round(b[0], 1), round(b[1], 1)))) for a, b in segs}
    gaps = sum(1 for a, b in zip(line, line[1:]) if _d(a, b) > 0.5 and frozenset(
        ((round(a[0], 1), round(a[1], 1)), (round(b[0], 1), round(b[1], 1)))) not in drawn)
    return gaps > 0 and size / gaps < 60


def _own_kind(kind, votes, line, marks, w):
    """Un mismo trazo del PDF puede traer fallas normales e inversas: cada línea se decide con sus propias marcas."""
    if kind not in ("falla_normal", "falla_inversa") or min(votes.get("tick", 0), votes.get("tooth", 0)) < 2:
        return kind
    x0, y0 = min(p[0] for p in line) - 5, min(p[1] for p in line) - 5
    x1, y1 = max(p[0] for p in line) + 5, max(p[1] for p in line) + 5
    near = [c for c in marks if x0 <= c[0][0][0] <= x1 and y0 <= c[0][0][1] <= y1]
    own = _classify_marks([list(zip(line, line[1:]))], near, w)
    tick, tooth = own.get("tick", 0), own.get("tooth", 0)
    if max(tick, tooth) < 2 or tick == tooth:
        return kind
    return "falla_normal" if tick > tooth else "falla_inversa"


def extract_global(drawings, frame, min_len=12.0):
    """Lectura global: marcas dibujadas aparte, asignadas a la línea más cercana (ediciones recientes)."""
    out = []
    for ink in (_dark, _red):              # cada tinta por separado: un camino rojo no presta marcas a una falla
        segs, dashed = _collect(drawings, frame, ink)
        if segs:
            out += _by_marks(segs, dashed, min_len)
    return out


def _by_marks(segs, dashed_at, min_len):
    comps = _parts(segs)
    # líneas: continuas (largas) o cadenas de guiones
    solid = [c for c in comps if _length(c) >= min_len and not _is_half_arrow_shape(c)]
    short = [c for c in comps if 2.5 <= _length(c) < min_len and _straightish(c) and _triangle(c) is None]
    chains = _dash_chains(short)
    in_chain = {id(c) for ch in chains for c in ch}
    lines = [(c, _mostly(c, dashed_at)) for c in solid] + [([s for c in ch for s in c], True) for ch in chains]
    grid = _Grid()
    for k, (comp, _dashed) in enumerate(lines):
        for sgm in comp:
            grid.add(sgm, k)
    is_line = {id(c) for c in solid}
    marks = [c for c in comps if (_length(c) < 16 or _is_half_arrow_shape(c)) and id(c) not in in_chain and id(c) not in is_line]
    votes, places = defaultdict(lambda: defaultdict(int)), _Grid(cell=16.0)
    for comp in marks:
        if _length(comp) < 9 and grid.near(comp[0][0], 3.0):
            places.add(comp[0], 0)
        pts = []
        for sgm in comp:
            for p in sgm:
                if all(math.hypot(p[0] - q[0], p[1] - q[1]) > 0.05 for q in pts):
                    pts.append(p)
        hits = [(p, grid.near(p, 0.7)) for p in pts]
        on = [(p, h) for p, h in hits if h]
        owner = on[0][1][2] if on else None
        tri = _triangle(comp) if len(comp) >= 3 else None
        L = _length(comp)
        if tri is not None and L < 16:
            touching = [h for q in tri for h in [grid.near(q, 0.75)] if h]
            if len(touching) >= 2:
                votes[touching[0][2]]["tooth"] += 1
            elif len(touching) == 1:
                votes[touching[0][2]]["head_on"] += 1
            else:
                # punta hacia afuera: su barrita llega a un eje
                stem = next((h for p, h in on), None) or next(
                    (h for q in tri for h in [grid.near(q, 9.0)] if h), None)
                if stem:
                    votes[stem[2]]["head_off"] += 1
            continue
        if len(comp) == 1 and len(on) == 1 and owner is not None:
            (a, b), = comp
            v = on[0][1][1]
            cosang = abs((b[0] - a[0]) * v[0] + (b[1] - a[1]) * v[1]) / (math.hypot(b[0] - a[0], b[1] - a[1]) *
                                                                       math.hypot(*v) + 1e-9)
            if cosang < 0.4 and L < 4.5:
                votes[owner]["tick"] += 1
            continue
        if len(comp) == 2 and on and L < 7:
            (a1, b1), (a2, b2) = comp
            shared = [p for p in (a1, b1) for q in (a2, b2) if math.hypot(p[0] - q[0], p[1] - q[1]) < 0.06]
            if shared and not grid.near(shared[0], 0.45):
                votes[owner]["tooth"] += 1
                continue
        if 2 <= len(comp) <= 3 and not on and L < 22 and _is_half_arrow_shape(comp):
            a, b = max(comp, key=lambda sg: math.hypot(sg[1][0] - sg[0][0], sg[1][1] - sg[0][1]))
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            h = grid.near(mid, 4.0 if L < 11 else 8.0)
            if h and h[0] > 0.6:
                v = h[1]
                cosang = abs((b[0] - a[0]) * v[0] + (b[1] - a[1]) * v[1]) / (math.hypot(b[0] - a[0], b[1] - a[1]) *
                                                                           math.hypot(*v) + 1e-9)
                if cosang > 0.85:
                    votes[h[2]]["half_arrow"] += 1
    out = []
    for k, (comp, dashed) in enumerate(lines):
        v = votes.get(k)
        if not v:
            continue
        kind, _inf = _decide(v, 1, 0)
        if kind in ("anticlinal", "sinclinal") and v.get("head_on", 0) + v.get("head_off", 0) < 2:
            continue      # una sola punta suelta no basta (evita símbolos sueltos)
        if not kind:
            continue
        branches = _chain([comp] if not dashed else [[s] for s in comp], join_gap=6.0 if dashed else 0.3)
        for line in branches:
            if len(branches) > 1 and kind.startswith("falla_") and kind != "falla_lateral":
                # la falla puede tocar un contacto: cada rama debe traer sus propias marcas
                probe = _resample(line, max(3, int(_polylen(line) // 8)))
                if sum(1 for q in probe if places.near(q, 14.0)) < 0.7 * len(probe):
                    continue
            xs = [q[0] for q in line]
            ys = [q[1] for q in line]
            extent = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
            if extent >= (25.0 if kind in ("anticlinal", "sinclinal") else min_len):
                out.append((kind, dashed, line))
    return out


def _split(comps, tol):
    """Marca = pedazo que toca (con alguno de sus puntos) un pedazo más largo, o media flecha suelta; línea
    principal = lo demás (incluidos los guiones de una línea inferida, que no se tocan entre sí)."""
    order = sorted(comps, key=_length, reverse=True)
    mains, marks = [], []
    grid, tips = _Grid(), defaultdict(list)          # sólo pedazos más largos que el que se revisa
    for c in order:
        L = _length(c)
        if len(c) <= 3 and L < 11 and _is_half_arrow_shape(c):
            marks.append(c)
            continue
        touches = any(grid.near(p, tol) for s in c for p in s)
        if not touches and L < 16 and _triangle(c) is not None:
            # punta de flecha a la que llega una barrita (la barrita toca la punta, no al revés)
            near = {q for s in c for p in s for i in (-1, 0, 1) for j in (-1, 0, 1)
                    for q in tips.get((int(p[0] // 16) + i, int(p[1] // 16) + j), ())}
            touches = any(_dist_seg(q, a, b)[0] <= tol for q in near for a, b in c)
        if touches or L < 1.5:
            marks.append(c)
        elif L >= 16 or _triangle(c) is None:
            mains.append(c)              # un triángulo suelto es un diente cuya línea quedó en el trazo siguiente
        for sg in c:
            grid.add(sg, 0)
            for q in sg:
                tips[(int(q[0] // 16), int(q[1] // 16))].append(q)
    return mains, marks


def _triangle(comp):
    """Vértices de un triángulo cerrado dentro del pedazo (punta de flecha), o None."""
    key = lambda p: (round(p[0] / 0.06), round(p[1] / 0.06))  # noqa: E731
    adj = defaultdict(set)
    pt = {}
    for a, b in comp:
        ka, kb = key(a), key(b)
        if ka != kb:
            adj[ka].add(kb)
            adj[kb].add(ka)
            pt[ka], pt[kb] = a, b
    for a in adj:
        for b in adj[a]:
            for c in adj[b]:
                if c == a:
                    continue
                if a in adj[c]:
                    return [pt[a], pt[b], pt[c]]
                for d in adj[c]:              # rombo / punta de 4 vértices
                    if d not in (a, b) and a in adj[d]:
                        return [pt[a], pt[b], pt[c], pt[d]]
    return None


def _is_half_arrow_shape(comp):
    """Media flecha de falla lateral: un segmento de ~5-8 pt con un ganchito corto en una punta."""
    lens = sorted(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in comp)
    if len(comp) != 2:
        return False
    if lens[0] < 2.2 and 4.0 < lens[-1] < 9.0:
        return True
    if not (2.2 <= lens[0] < 5.5 and 9.0 <= lens[-1] < 17.0):
        return False
    (a, b), (c, d) = comp                    # flechas grandes: gancho cerrado sobre la propia flecha
    p = next((u for u in (a, b) for v in (c, d) if _d(u, v) < 0.06), None)
    if p is None:
        return False
    u = b if p == a else a
    v = d if _d(p, c) < 0.06 else c
    cos = ((u[0] - p[0]) * (v[0] - p[0]) + (u[1] - p[1]) * (v[1] - p[1])) / (_d(u, p) * _d(v, p) + 1e-9)
    return 0.5 < cos < 0.98


def _gaps(mains):
    """Huecos entre tramos casi colineales (líneas discontinuas = inferidas)."""
    ends = []
    for c in mains:
        pts = [p for s in c for p in s]
        ends.append(pts)
    gaps = 0
    for i, a in enumerate(ends):
        for b in ends[i + 1:]:
            dmin = min(math.hypot(p[0] - q[0], p[1] - q[1]) for p in a[::max(1, len(a) // 6)] for q in
                       b[::max(1, len(b) // 6)])
            if 0.8 < dmin < 7.0:
                gaps += 1
    return gaps


def _chain(mains, join_gap=0.3):
    """Componentes principales -> polilíneas ordenadas (une tramos cuyos extremos quedan a < join_gap)."""
    lines = []
    for comp in mains:
        # ordena los segmentos de la componente en una polilínea (recorrido desde un extremo)
        adj = defaultdict(list)
        key = lambda p: (round(p[0] / 0.06), round(p[1] / 0.06))  # noqa: E731
        pt = {}
        for a, b in comp:
            ka, kb = key(a), key(b)
            adj[ka].append(kb)
            adj[kb].append(ka)
            pt[ka], pt[kb] = a, b
        used, first = set(), True

        def walk(start, nxt):
            path, prev, cur = [start], None, start
            while nxt is not None:
                used.update(((cur, nxt), (nxt, cur)))
                path.append(nxt)
                prev, cur = cur, nxt
                if cur == start:
                    break
                free = [k for k in adj[cur] if (cur, k) not in used]
                # en una bifurcación sigue de frente; la otra rama se recorre después
                u = (pt[cur][0] - pt[prev][0], pt[cur][1] - pt[prev][1])
                ahead = {k: (u[0] * (pt[k][0] - pt[cur][0]) + u[1] * (pt[k][1] - pt[cur][1])) /
                         ((_d(pt[k], pt[cur]) or 1.0) * (math.hypot(*u) or 1.0)) for k in free}
                nxt = max(free, key=ahead.get) if free else None
                if len(free) > 1 and ahead[nxt] < 0.6:
                    nxt = None                   # llegó a otra falla que la corta: no se va por ella
            return [pt[k] for k in path]
        starts = [k for k, v in adj.items() if len(v) == 1] + [k for k, v in adj.items() if len(v) > 2] + \
            [next(iter(adj))]
        for k0 in starts:
            for k1 in list(adj[k0]):
                if (k0, k1) in used:
                    continue
                path = walk(k0, k1)
                if first or _polylen(path) >= 8.0:       # las ramas mínimas son restos de una marca
                    lines.append(path)
                    first = False
    if join_gap <= 0.3:
        return lines
    # une guiones consecutivos
    merged = True
    while merged and len(lines) > 1:
        merged = False
        for i in range(len(lines)):
            for j in range(len(lines)):
                if i == j:
                    continue
                a, b = lines[i], lines[j]
                for ra, rb in ((a, b), (a, b[::-1]), (a[::-1], b), (a[::-1], b[::-1])):
                    if math.hypot(ra[-1][0] - rb[0][0], ra[-1][1] - rb[0][1]) < join_gap:
                        lines[i] = ra + rb
                        del lines[j]
                        merged = True
                        break
                if merged:
                    break
            if merged:
                break
    return lines


def _graticule_like(line):
    """Meridianos/paralelos con marcas de minuto: largos, perfectamente rectos y casi verticales u horizontales."""
    a, b = line[0], line[-1]
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    if L < 100:
        return False
    dev = max(_dist_seg(p, a, b)[0] for p in line)
    ang = abs(math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))) % 90
    return dev < 0.8 and min(ang, 90 - ang) < 2.5


def _turning(line):
    """Giro acumulado (radianes) de una línea remuestreada cada ~6 pt: los caminos y arroyos serpentean."""
    pts = _resample(line, max(3, int(_polylen(line) // 6) + 1))
    tot = 0.0
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        d = math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0])
        tot += abs((d + math.pi) % (2 * math.pi) - math.pi)
    return tot


def _polylen(line):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(line, line[1:]))


def folds_by_labels(drawings, frame, words, known=()):
    """Ejes de pliegue nombrados: la línea oscura larga más cercana a cada rótulo «ANTICLINAL»/«SINCLINAL»
    dentro del mapa (paralela al texto si el texto va girado), que no sea ya una falla ni la cuadrícula."""
    import re
    x0, y0, x1, y1 = frame
    labels = []
    for w in list(words) + _letter_chains(words, frame):
        t = w["text"].upper()
        m = re.search(r"(ANTI|SIN|)CLINAL", t)
        if not m or not (x0 < w["x"] < x1 and y0 < w["y"] < y1):
            continue
        # «ANTICLINAL» (a veces con erratas: «ANTILCLINAL») o «SINCLINAL»
        kind = "anticlinal" if "ANT" in t[max(0, m.start() - 5):m.start() + 4] else "sinclinal"
        labels.append((kind, "INFERID" in t, w))
    if not labels:
        return []
    segs = []
    for d in drawings:        # cualquier trazo oscuro (los ejes pueden ser más delgados que las fallas)
        r = d["rect"]
        if r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        if "s" in (d.get("type") or "") and _dark(d.get("color")) and 0.15 <= (d.get("width") or 0.5) <= 1.6:
            segs += _segments(d)
    comps = [c for c in _components(segs) if _length(c) >= 25]
    taken = _Grid()
    for k, (_kind, _inf, line) in enumerate(known):  # noqa: B007
        for sgm in zip(line, line[1:]):
            taken.add(sgm, k)
    grid = _Grid(cell=16.0)
    for k, c in enumerate(comps):
        for sgm in c:
            grid.add(sgm, k)

    free_cache, dir_cache, box = {}, {}, []
    for c in comps:
        xs = [p[0] for sg in c for p in sg]
        ys = [p[1] for sg in c for p in sg]
        box.append((min(xs), min(ys), max(xs), max(ys)))

    def free(k):
        if k not in free_cache:
            c = comps[k]
            pts = [p for sg in c for p in sg][::max(1, len(c) // 6)]
            free_cache[k] = sum(1 for p in pts if taken.near(p, 1.5)) < 0.5 * len(pts)
        return free_cache[k]

    def direction(k):
        if k not in dir_cache:
            c = comps[k]
            pts = [p for sg in c for p in sg]
            pts = pts[::max(1, len(pts) // 40)] + [pts[-1]]
            dir_cache[k] = max(((p, q) for p in pts for q in pts),
                               key=lambda pq: math.hypot(pq[0][0] - pq[1][0], pq[0][1] - pq[1][1]))
        return dir_cache[k]

    def near_box(k, x, y, r):
        bx0, by0, bx1, by1 = box[k]
        return bx0 - r <= x <= bx1 + r and by0 - r <= y <= by1 + r

    out, used = [], set()
    for kind, inferred, w in labels:
        dx, dy = w["dir"]
        rotated = abs(dy) > 0.15
        best = None
        for k, c in enumerate(comps):
            if k in used or not near_box(k, w["x"], w["y"], 28) or not free(k):
                continue
            d = min(_dist_seg((w["x"], w["y"]), *sgm)[0] for sgm in c)
            if d > 28:
                continue
            a, b = direction(k)
            vx, vy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(vx, vy)
            if L < 40 or (L > 100 and _graticule_like([a, b])) or _closed(c):
                continue      # muy corta, cuadrícula, o contorno cerrado (no es un eje)
            cosang = abs(vx * dx + vy * dy) / (L + 1e-9)
            if rotated and cosang < 0.85:
                continue
            score = d - (10 if cosang > 0.9 else 0)
            if best is None or score < best[0]:
                best = (score, k)
        if best is None:
            continue
        group = {best[1]}
        changed = True
        while changed and len(group) < 60:
            changed = False
            ends = [(p, i) for i in list(group) for p in direction(i)]
            for p, i in ends:
                a1, b1 = direction(i)
                for c2 in range(len(comps)):
                    if c2 in group or c2 in used or not near_box(c2, p[0], p[1], 10) or not free(c2):
                        continue
                    a2, b2 = direction(c2)
                    if not any(math.hypot(p[0] - q[0], p[1] - q[1]) < 10 for q in (a2, b2)):
                        continue
                    v1 = (b1[0] - a1[0], b1[1] - a1[1])
                    v2 = (b2[0] - a2[0], b2[1] - a2[1])
                    cos = abs(v1[0] * v2[0] + v1[1] * v2[1]) / (math.hypot(*v1) * math.hypot(*v2) + 1e-9)
                    if cos > 0.8:      # sigue la misma dirección (no se va por un camino o un arroyo)
                        group.add(c2)
                        changed = True
        used |= group
        # quita copias encimadas (la misma línea dibujada varias veces)
        keep, kgrid = [], _Grid()
        for i in sorted(group, key=lambda j: -_length(comps[j])):
            pts = [p for sg in comps[i] for p in sg][::max(1, len(comps[i]) // 10)]
            if keep and sum(1 for p in pts if kgrid.near(p, 1.2)) >= 0.7 * len(pts):
                continue
            keep.append(comps[i])
            for sg in comps[i]:
                kgrid.add(sg, i)
        for line in _chain(keep, join_gap=10.0):
            xs = [q[0] for q in line]
            ys = [q[1] for q in line]
            ext = math.hypot(max(xs) - min(xs), max(ys) - min(ys))
            ring = math.hypot(line[0][0] - line[-1][0], line[0][1] - line[-1][1]) < 0.2 * ext
            if ring and ext > 0:
                area = abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(line, line[1:] + line[:1]))) / 2
                if area / ext < 1.5:
                    # contorno de una línea gruesa (ida y vuelta): se queda con la mitad, de punta a punta
                    far = max(range(len(line)), key=lambda i: math.hypot(line[i][0] - line[0][0],
                                                                         line[i][1] - line[0][1]))
                    line = line[:far + 1]
                    ring = False
            if _DEBUG:
                print("eje", kind, round(ext), ring, len(line))
            if ext > 60 and _turning(line) > 0.05 * _polylen(line):
                continue                    # camino o arroyo que pasa junto al rótulo
            if ext >= 40 and not ring:      # un eje no se cierra sobre sí mismo (eso es un contorno)
                out.append((kind, inferred, line))
    return out


def _letter_chains(words, frame):
    """Rótulos curvos escritos letra por letra («A», «N», «T», «I C L»…): se encadenan los pedazos vecinos
    con orientación parecida -> palabras sintéticas {"text", "x", "y", "dir"}."""
    x0, y0, x1, y1 = frame
    frags = []
    for w in words:
        t = w["text"].replace(" ", "")
        if 1 <= len(t) <= 5 and t.isalpha() and x0 < w["x"] < x1 and y0 < w["y"] < y1:
            bx0, by0, bx1, by1 = w["bbox"]
            frags.append({"t": t, "x": w["x"], "y": w["y"], "dir": w["dir"], "b": (bx0, by0, bx1, by1),
                          "h": max(4.0, min(bx1 - bx0, by1 - by0))})
    n = len(frags)
    if n < 3:
        return []
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    cell = defaultdict(list)
    for i, f in enumerate(frags):
        cell[(int(f["x"] // 40), int(f["y"] // 40))].append(i)
    for i, f in enumerate(frags):
        cx, cy = int(f["x"] // 40), int(f["y"] // 40)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for j in cell.get((cx + dx, cy + dy), ()):
                    if j <= i:
                        continue
                    g = frags[j]
                    fb, gb = f["b"], g["b"]
                    gap = math.hypot(max(0.0, fb[0] - gb[2], gb[0] - fb[2]), max(0.0, fb[1] - gb[3], gb[1] - fb[3]))
                    cos = f["dir"][0] * g["dir"][0] + f["dir"][1] * g["dir"][1]
                    if gap < 0.9 * max(f["h"], g["h"]) and cos > 0.7:
                        parent[find(i)] = find(j)
    groups = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(frags[i])
    out = []
    for g in groups.values():
        if len(g) < 2:
            continue
        dx = sum(f["dir"][0] for f in g) / len(g)
        dy = sum(f["dir"][1] for f in g) / len(g)
        L = math.hypot(dx, dy) or 1.0
        dx, dy = dx / L, dy / L
        g.sort(key=lambda f: f["x"] * dx + f["y"] * dy)
        out.append({"text": "".join(f["t"] for f in g), "x": sum(f["x"] for f in g) / len(g),
                    "y": sum(f["y"] for f in g) / len(g), "dir": (dx, dy)})
    return out


def _closed(comp):
    """¿El trazo es un anillo (sin puntas libres)?"""
    deg = defaultdict(int)
    for a, b in comp:
        deg[(round(a[0], 1), round(a[1], 1))] += 1
        deg[(round(b[0], 1), round(b[1], 1))] += 1
    return len(comp) >= 3 and all(v % 2 == 0 for v in deg.values())


def fractures(drawings, frame, words=None, known=()):
    """Fracturas (línea negra sencilla y recta; inferida = de guiones). Se descartan: estructuras ya
    reconocidas, contactos (bordes de los rellenos), líneas de llamada y símbolos de rumbo y echado (una punta
    pegada a un rótulo), caminos (sinuosos y conectados a otros), lineamientos (rotulados), la cuadrícula y las
    líneas de sección. -> [("fractura", inferida, puntos)]"""
    import re
    x0, y0, x1, y1 = frame
    pieces, darks, dcell, dsegs = [], [], defaultdict(list), {}
    fills, fcell, fsegs = [], defaultdict(list), {}

    def near_dark(p, tol, own):
        """-> dirección del trazo oscuro ajeno más cercano a menos de tol, o None"""
        best = None
        for i in dcell.get((int(p[0] // 50), int(p[1] // 50)), ()):
            if i == own:
                continue
            r = darks[i]["rect"]
            if not (r.x0 - tol <= p[0] <= r.x1 + tol and r.y0 - tol <= p[1] <= r.y1 + tol):
                continue
            if i not in dsegs:
                gr = _Grid(cell=10.0)
                for sg in _segments(darks[i]):
                    gr.add(sg, i)
                dsegs[i] = gr
            h = dsegs[i].near(p, tol)
            if h and (best is None or h[0] < best[0]):
                best = (h[0], h[1])
        return best

    def on_edge(p, tol=0.8):
        for i in fcell.get((int(p[0] // 100), int(p[1] // 100)), ()):
            r = fills[i]["rect"]
            if not (r.x0 - tol <= p[0] <= r.x1 + tol and r.y0 - tol <= p[1] <= r.y1 + tol):
                continue
            if i not in fsegs:
                gr = _Grid(cell=10.0)
                for sg in _segments(fills[i]):
                    gr.add(sg, i)
                fsegs[i] = gr
            if fsegs[i].near(p, tol):
                return True
        return False
    for d in drawings:
        r = d["rect"]
        if r.x1 < x0 or r.x0 > x1 or r.y1 < y0 or r.y0 > y1:
            continue
        t = d.get("type") or ""
        if "f" in t and d.get("fill") and max(d["fill"]) - min(d["fill"]) > 0.03 and r.width * r.height > 20:
            fills.append(d)
            for gx in range(int(r.x0 // 100), int(r.x1 // 100) + 1):
                for gy in range(int(r.y0 // 100), int(r.y1 // 100) + 1):
                    fcell[(gx, gy)].append(len(fills) - 1)
        dark_fill = "f" in t and _dark(d.get("fill")) and max(r.width, r.height) < 8
        dark_line = "s" in t and _dark(d.get("color")) and max(r.width, r.height) >= 1.0
        if dark_fill or dark_line:       # índice de todos los trazos oscuros (por su rectángulo)
            darks.append(d)
            for gx in range(int(r.x0 // 50), int(r.x1 // 50) + 1):
                for gy in range(int(r.y0 // 50), int(r.y1 // 50) + 1):
                    dcell[(gx, gy)].append(len(darks) - 1)
        if dark_line and 0.3 <= (d.get("width") or 0.5) <= 0.8:
            dashed = bool(str(d.get("dashes") or "").strip("[] 0"))
            pieces.append((_segments(d), d.get("width") or 0.5, dashed, len(darks) - 1))
    taken = _Grid()
    for k, (_kind, _inf, line) in enumerate(known):  # noqa: B007
        for sgm in zip(line, line[1:]):
            taken.add(sgm, k)
    tgrid = defaultdict(list)
    lineaments = []
    for wd in list(words or ()) + _letter_chains(words or (), frame):
        if "bbox" not in wd:
            if re.search(r"LINEAMIENTO", wd["text"].upper()):
                lineaments.append((wd["x"], wd["y"]))
            continue
        bx0, by0, bx1, by1 = wd["bbox"]
        b = (bx0 - 2.5, by0 - 2.5, bx1 + 2.5, by1 + 2.5)
        for gx in range(int(b[0] // 40), int(b[2] // 40) + 1):
            for gy in range(int(b[1] // 40), int(b[3] // 40) + 1):
                tgrid[(gx, gy)].append(b)
        if re.search(r"LINEAMIENTO|L\s?I\s?N\s?E\s?A", wd["text"].upper()):
            lineaments.append((wd["x"], wd["y"]))

    def in_text(p):
        return any(b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]
                   for b in tgrid.get((int(p[0] // 40), int(p[1] // 40)), ()))
    out = []
    for sg, w, dashed, own in pieces:
        for comp in _components(sg):
            if _closed(comp):
                continue
            pts = [p for s_ in comp for p in s_]
            ends = _ends(comp) if not dashed else []
            if dashed or len(ends) < 2:
                ends = [pts[0], pts[-1]]
            a, b = max(((p, q) for p in ends for q in ends), key=lambda pq: _d(*pq))
            ext = _d(a, b)
            L = _length(comp)
            if ext < 8 or ext > 400 or (not dashed and ext < 0.85 * L):
                continue                   # muy corta, muy larga o sinuosa (camino, arroyo, curva)
            sample = pts[::max(1, len(pts) // 12)] + [pts[-1]]
            if sum(1 for p in sample if taken.near(p, 1.5)) >= 0.3 * len(sample):
                continue                   # ya es una falla o un pliegue
            if sum(1 for p in sample if on_edge(p)) >= 0.5 * len(sample):
                continue                   # contacto entre unidades
            if in_text(a) or in_text(b):
                continue                   # línea de llamada, rumbo y echado, línea de sección (A-A')
            if any(near_dark(p, 1.0, own) for p in (a, b)):
                continue                   # los caminos y arroyos se conectan con otros trazos
            if _graticule_like([a, b]) and ext > 100:
                continue
            if any(_dist_seg(q, a, b)[0] < 45 for q in lineaments):
                continue                   # lineamiento rotulado (no es fractura)
            crossed = False                # rumbo y echado / foliación: dos trazos que se cruzan
            for i in range(1, 6):
                q = (a[0] + (b[0] - a[0]) * i / 6, a[1] + (b[1] - a[1]) * i / 6)
                h = near_dark(q, 0.6, own)
                if h:
                    v = h[1]
                    cos = abs(v[0] * (b[0] - a[0]) + v[1] * (b[1] - a[1])) / (math.hypot(*v) * ext + 1e-9)
                    if cos < 0.7:
                        crossed = True
                        break
            if crossed:
                continue
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            if ext < 30 and any(in_text((mid[0] + dx, mid[1] + dy)) for dx in (-6, 0, 6) for dy in (-6, 0, 6)):
                continue                   # rumbo y echado con su número
            out.append([dashed, [a, b] if not dashed else
                        sorted(pts, key=lambda q: (q[0] - a[0]) * (b[0] - a[0]) + (q[1] - a[1]) * (b[1] - a[1]))])
    # tramos alineados con huecos = una línea de guiones (fractura inferida, o lineamiento si está rotulado)
    n = len(out)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(n):
        ai, bi = out[i][1][0], out[i][1][-1]
        vi = (bi[0] - ai[0], bi[1] - ai[1])
        for j in range(i + 1, n):
            aj, bj = out[j][1][0], out[j][1][-1]
            gap = min(_d(p, q) for p in (ai, bi) for q in (aj, bj))
            if gap > 9:
                continue
            vj = (bj[0] - aj[0], bj[1] - aj[1])
            cos = abs(vi[0] * vj[0] + vi[1] * vj[1]) / (math.hypot(*vi) * math.hypot(*vj) + 1e-9)
            if cos > 0.9:
                parent[find(i)] = find(j)
    groups = defaultdict(list)
    for i in range(n):
        groups[find(i)].append(out[i])
    res = []
    for g in groups.values():
        pts = [p for _dsh, line in g for p in line]
        if len(g) >= 3:
            a, b = max(((p, q) for p in pts for q in pts), key=lambda pq: _d(*pq))
            if any(_dist_seg(q, a, b)[0] < 45 for q in lineaments) or _d(a, b) > 200:
                continue                   # lineamiento, o camino de terracería (largo)
            line = sorted(pts, key=lambda q: (q[0] - a[0]) * (b[0] - a[0]) + (q[1] - a[1]) * (b[1] - a[1]))
            res.append(("fractura", True, line))
        else:
            for dsh, line in g:
                res.append(("fractura", dsh, line))
    return res


def _d(p, q):
    return math.hypot(p[0] - q[0], p[1] - q[1])


def _ends(comp):
    deg = defaultdict(int)
    for a, b in comp:
        deg[(round(a[0], 2), round(a[1], 2))] += 1
        deg[(round(b[0], 2), round(b[1], 2))] += 1
    return [p for p, v in deg.items() if v == 1]
