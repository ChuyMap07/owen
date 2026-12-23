"""Trazo de carreteras y vías férreas (2.71.0): Python y numpy, sin QGIS. Todo en metros (UTM).

Pasos: 1) `find_path` busca el corredor en una malla del terreno (Dijkstra con tramos cortos que siguen el suelo y tramos largos que
lo cruzan en corte, terraplén, túnel o puente, siempre dentro de la pendiente); 2) `optimize` convierte ese camino en tangentes y
mueve sus vértices para bajar el costo; 3) `horizontal` arma espiral-círculo-espiral; 4) `vertical` calcula la rasante con curvas
parabólicas; 5) `sections` mide cortes y terraplenes; 6) `review` compara cada elemento con la norma, midiendo sobre lo ya trazado.

El costo es relativo (1 = un metro de camino a nivel): sirve para comparar rutas, no es un presupuesto.
"""

import heapq
import math
from dataclasses import dataclass, field

import numpy as np

from . import route_norms as N

EARTH = 200.0            # m³ de tierra que cuestan lo mismo que un metro de camino a nivel
STRUCTURE = 14.0         # un metro de puente o túnel, en metros de camino a nivel
COVER = {50: 10.0, 80: STRUCTURE, 90: 3.0, 95: 6.0}      # ESA WorldCover: construido, agua, humedal, manglar
TALL = 60.0              # viaductos más altos que esto se evitan y se avisan (criterio de Owen)
STEP = 20.0              # cadenamiento cada 20 m


class RouteError(Exception):
    pass


@dataclass
class Ground:
    """Malla cuadrada del terreno. `z` por filas de norte a sur; `cover` con clases de WorldCover; `avoid` lo que no se puede tocar."""
    x0: float
    y1: float
    cell: float
    z: np.ndarray
    cover: np.ndarray = None
    avoid: np.ndarray = None

    def sample(self, x, y):
        """Elevación bilineal; nan fuera de la malla."""
        c = (np.asarray(x, float) - self.x0) / self.cell - .5
        r = (self.y1 - np.asarray(y, float)) / self.cell - .5
        h, w = self.z.shape
        inside = (c > -.5) & (r > -.5) & (c < w - .5) & (r < h - .5)
        c, r = np.clip(c, 0, w - 1.001), np.clip(r, 0, h - 1.001)
        i, j = r.astype(int), c.astype(int)
        a, b = r - i, c - j
        z = self.z
        out = (z[i, j] * (1 - a) * (1 - b) + z[i + 1, j] * a * (1 - b) + z[i, j + 1] * (1 - a) * b + z[i + 1, j + 1] * a * b)
        return np.where(inside, out, np.nan)

    def pick(self, grid, x, y, outside=0):
        if grid is None:
            return np.full(np.shape(x), outside)
        c = np.floor((np.asarray(x, float) - self.x0) / self.cell).astype(int)
        r = np.floor((self.y1 - np.asarray(y, float)) / self.cell).astype(int)
        h, w = grid.shape
        inside = (c >= 0) & (r >= 0) & (c < w) & (r < h)
        return np.where(inside, grid[np.clip(r, 0, h - 1), np.clip(c, 0, w - 1)], outside)


def earth(h, p):
    """Costo por metro de separarse `h` metros del terreno (+ corte, − terraplén), con tope en túnel o puente."""
    a = np.abs(h)
    slope = np.where(h > 0, p["cut"], p["fill"])
    tall = np.where(h < -TALL, STRUCTURE * (1 + (a - TALL) / TALL), 0)       # un viaducto cuesta más cuanto más alto
    return np.maximum(np.minimum((p["corona"] * a + slope * a * a) / EARTH, STRUCTURE), tall)


def side_cost(slope, p):
    """Costo por metro de cortar la ladera para que quepa la corona. Con laderas de 45° o más ya hacen falta muros."""
    w = p["corona"] + p["ditch"]
    return np.minimum(w * w * slope / (2 * np.maximum(.1, 1 - slope * p["cut"])) / EARTH, 6.0)


def classify_terrain(ground):
    """Plano, lomerío o montañoso por la pendiente media del suelo (criterio de Owen: 5 % y 12 %)."""
    k = max(1, int(round(90 / ground.cell)))
    z = _blocks(ground.z, k, np.nanmean)
    gy, gx = np.gradient(z, ground.cell * k)
    s = np.nanmedian(np.hypot(gx, gy))
    return "plano" if s < .05 else "lomerio" if s < .12 else "montanoso"


def _blocks(a, k, how):
    if k == 1:
        return a.astype(float)
    h, w = (a.shape[0] // k) * k, (a.shape[1] // k) * k
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return how(a[:h, :w].reshape(h // k, k, w // k, k).astype(float).swapaxes(1, 2).reshape(h // k, w // k, k * k), axis=2)


# ------------------------------------------------------------------ 1. corredor
_DIRS = [(dr, dc) for dr in range(-3, 4) for dc in range(-3, 4) if (dr or dc) and math.gcd(abs(dr), abs(dc)) == 1 and abs(dr) + abs(dc) <= 4]
_FAR = (1, 2, 4, 8, 16)


def _shift(a, dr, dc, fill):
    out = np.full(a.shape, fill, dtype=a.dtype)
    h, w = a.shape
    if abs(dr) >= h or abs(dc) >= w:
        return out
    out[max(0, -dr):h - max(0, dr), max(0, -dc):w - max(0, dc)] = a[max(0, dr):h - max(0, -dr), max(0, dc):w - max(0, -dc)]
    return out


def _search(z, extra, blocked, cell, p, start, goal, tick=None, ease=1.0):
    """Dijkstra. Cada arista es un tramo recto de rasante: su costo sale de la separación con el terreno que cruza."""
    h, w = z.shape
    g = p["gmax"] * .92 * ease
    far = [f for f in _FAR if f == 1 or f * cell <= 3000]
    moves, seen = [], set()
    for dr, dc in _DIRS:
        for f in far:
            a, b = dr * f, dc * f
            length = math.hypot(a, b) * cell
            if (f > 1 and max(abs(dr), abs(dc)) > 2) or (a, b) in seen:
                continue
            seen.add((a, b))
            zb = _shift(z, a, b, np.nan)
            rise = zb - z
            steep = np.maximum(0, np.abs(rise) - g * length)
            cost = np.zeros_like(z)
            n = max(abs(a), abs(b))
            for i in range(1, n + 1):                 # celdas que cruza el tramo
                t = i / n
                rr, cc = int(round(a * t)), int(round(b * t))
                gap = _shift(z, rr, cc, np.nan) - (z + rise * t)
                over = np.where(_shift(blocked, rr, cc, True), np.inf, _shift(extra, rr, cc, np.inf))
                cost += np.maximum(earth(gap, p), np.minimum(over, STRUCTURE)) + np.where(over > STRUCTURE, over, 0)
            cost = length * (1 + cost / n + .6 * np.minimum(1, np.abs(rise) / (g * length)) ** 2) + 40 * steep * (1 + steep / 10)
            moves.append((a * w + b, a, b, np.where(np.isfinite(cost), cost, np.inf).ravel().tolist()))
        if tick:
            tick()
    s, e = start[0] * w + start[1], goal[0] * w + goal[1]
    dist, prev, done = [math.inf] * (h * w), [-1] * (h * w), bytearray(h * w)
    dist[s] = 0.0
    er, ec = goal
    heap = [(math.hypot(start[0] - er, start[1] - ec) * cell, s)]
    count = 0
    while heap:
        _, u = heapq.heappop(heap)
        if done[u]:
            continue
        if u == e:
            break
        done[u] = 1
        count += 1
        if tick and count % 2000 == 0:
            tick()
        d = dist[u]
        for off, a, b, cost in moves:
            c = cost[u]
            if c == math.inf:
                continue
            v = u + off
            if not done[v] and d + c < dist[v]:
                dist[v] = d + c
                prev[v] = u
                r, q = divmod(v, w)
                heapq.heappush(heap, (d + c + math.hypot(r - er, q - ec) * cell, v))
    if not math.isfinite(dist[e]):
        return None
    out = [e]
    while out[-1] != s:
        out.append(prev[out[-1]])
    return [divmod(u, w) for u in reversed(out)]


def _grids(ground, k, p):
    z = _blocks(ground.z, k, np.nanmean)
    extra = np.zeros(z.shape)
    if ground.cover is not None:
        share = np.zeros(z.shape)
        for code, value in COVER.items():
            share += value * _blocks((ground.cover == code).astype(float), k, np.mean)
        extra = share
    gy, gx = np.gradient(z, ground.cell * k)
    extra = np.maximum(extra, side_cost(np.nan_to_num(np.hypot(gx, gy)), p))
    blocked = ~np.isfinite(z)
    if ground.avoid is not None:
        blocked |= _blocks(ground.avoid.astype(float), k, np.max) > 0
    return z, extra, blocked


def _cell_of(ground, k, shape, xy):
    r, c = int((ground.y1 - xy[1]) / (ground.cell * k)), int((xy[0] - ground.x0) / (ground.cell * k))
    if not (0 <= r < shape[0] and 0 <= c < shape[1]):
        raise RouteError("El origen o el destino queda fuera del terreno que se analizó.")
    return r, c


def find_path(ground, p, start, goal, limit=36000, tick=None, ease=1.0):
    """Puntos (x, y) del corredor de menor costo: primero en una malla gruesa, después en una fina alrededor del primer resultado."""
    size = ground.z.size
    k = max(1, math.ceil(math.sqrt(size / float(limit))))
    points, near = None, None
    for kk in [k] + ([max(1, k // 2)] if k > 2 else []):
        z, extra, blocked = _grids(ground, kk, p)
        cell = ground.cell * kk
        s, e = _cell_of(ground, kk, z.shape, start), _cell_of(ground, kk, z.shape, goal)
        if near is not None:                         # sólo a ±5 celdas gruesas del primer camino
            mask = np.zeros(z.shape, bool)
            dense = _resample(np.asarray(near), cell)
            rad = int(5 * k / kk)
            for x, y in dense:
                r, c = int((ground.y1 - y) / cell), int((x - ground.x0) / cell)
                mask[max(0, r - rad):r + rad + 1, max(0, c - rad):c + rad + 1] = True
            blocked = blocked | ~mask
        for name, q in (("origen", s), ("destino", e)):
            if blocked[q]:
                if near is not None:
                    blocked[q] = False
                else:
                    raise RouteError("El %s cae en una zona que pediste evitar o sin datos de terreno." % name)
        path = _search(z, extra, blocked, cell, p, s, e, tick, ease)
        if path is None:
            if near is None:
                raise RouteError("No hay paso entre el origen y el destino sin tocar las zonas que pediste evitar.")
            break
        points = [(ground.x0 + (c + .5) * cell, ground.y1 - (r + .5) * cell) for r, c in path]
        points[0], points[-1] = tuple(start), tuple(goal)
        near = points
    return points, ground.cell * k


def _resample(pts, step):
    d = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    n = max(2, int(math.ceil(d[-1] / step)) + 1)
    t = np.linspace(0, d[-1], n)
    return np.c_[np.interp(t, d, pts[:, 0]), np.interp(t, d, pts[:, 1])]


def simplify(points, tol):
    pts = np.asarray(points, float)
    keep, stack = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        v = pts[b] - pts[a]
        q = pts[a + 1:b] - pts[a]
        n = math.hypot(*v)
        if n < 1e-9:
            d = np.hypot(q[:, 0], q[:, 1])
        else:
            t = np.clip(q @ v / n ** 2, 0, 1)
            d = np.hypot(*(q - t[:, None] * v).T)
        i = int(np.argmax(d))
        if d[i] > tol:
            m = a + 1 + i
            keep.add(m)
            stack += [(a, m), (m, b)]
    return [tuple(pts[i]) for i in sorted(keep)]


# ------------------------------------------------------------------ 3. alineamiento horizontal
def _spiral_xy(s, r, ls):
    """Coordenadas de la clotoide a la distancia s de la tangente (serie; error < 1 mm con giros menores a 1.2 rad)."""
    t = s * s / (2 * r * ls)
    return (s * (1 - t ** 2 / 10 + t ** 4 / 216 - t ** 6 / 9360 + t ** 8 / 685440),
            s * (t / 3 - t ** 3 / 42 + t ** 5 / 1320 - t ** 7 / 75600 + t ** 9 / 6894720))


def _curve(r, ls, delta):
    """(tangente, giro de la espiral, longitud del arco) de una curva espiral-círculo-espiral."""
    th = ls / (2 * r)
    x, y = _spiral_xy(ls, r, ls)
    p, k = y - r * (1 - math.cos(th)), x - r * math.sin(th)
    return (r + p) * math.tan(delta / 2) + k, th, r * (delta - 2 * th)


def _spiral_for(p, r, delta):
    """Radio y espiral que caben en un giro chico: si las dos espirales se comen la curva, el radio crece."""
    for _ in range(60):
        ls = N.spiral(p, r)
        if ls / r <= delta * .8:
            return r, ls
        r *= 1.15
    return r, N.spiral(p, r)


def _turn(a, b, c):
    u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
    return math.atan2(u[0] * v[1] - u[1] * v[0], u[0] * v[0] + u[1] * v[1])


def curves(pis, p, wish=2.5):
    """Radio y espiral de cada vértice. Devuelve (lista, faltante en metros): 0 = todo cabe con sus tangentes mínimas."""
    n = len(pis)
    lens = [math.dist(pis[i], pis[i + 1]) for i in range(n - 1)]
    items = []
    for i in range(1, n - 1):
        d = _turn(pis[i - 1], pis[i], pis[i + 1])
        items.append({"delta": d, "r": p["rmin"] * wish})
    missing = 0.0

    def fit(c, r):
        if abs(c["delta"]) < math.radians(.15):
            return {**c, "r": 0.0, "ls": 0.0, "t": 0.0, "arc": 0.0}
        r, ls = _spiral_for(p, r, abs(c["delta"]))
        t, th, arc = _curve(r, ls, min(abs(c["delta"]), math.radians(170)))
        return {**c, "r": r, "ls": ls, "t": t, "arc": arc}

    def gap(a, b):
        """Tangente mínima entre dos curvas. Manual p. 38: 1.7 V menos la semisuma de las espirales; nula entre curvas inversas."""
        if a is None or b is None or not a["r"] or not b["r"]:
            return 0.0
        if p["mode"] == "carretera":
            return 0.0 if a["delta"] * b["delta"] < 0 else max(0.0, p["tangent"] - (a["ls"] + b["ls"]) / 2)
        return p["tangent"]
    items = [fit(c, c["r"]) for c in items]
    for _ in range(14):                              # achicar radios hasta que las tangentes quepan
        bad = False
        for j, length in enumerate(lens):
            a = items[j - 1] if j > 0 else None
            b = items[j] if j < len(items) else None
            use = (a["t"] if a else 0) + (b["t"] if b else 0) + gap(a, b)
            if use > length + 1e-6:
                bad = True
                for idx, c in ((j - 1, a), (j, b)):
                    if c and c["r"] > p["rmin"]:
                        items[idx] = fit(c, max(p["rmin"], c["r"] * max(.6, min(.95, length / use))))
        if not bad:
            break
    for c in items:
        if c["r"]:                                   # radios de proyecto: múltiplos de 5 m, siempre hacia abajo y nunca menos del mínimo
            r = max(p["rmin"], math.floor(c["r"] / 5) * 5.0)
            if N.spiral(p, r) / r <= abs(c["delta"]) * .8:
                c.update(fit(c, r))
    for j, length in enumerate(lens):
        a = items[j - 1] if j > 0 else None
        b = items[j] if j < len(items) else None
        missing += max(0.0, (a["t"] if a else 0) + (b["t"] if b else 0) + gap(a, b) - length - 1e-6)
    return items, missing


@dataclass
class Axis:
    pis: list
    curves: list
    elements: list = field(default_factory=list)      # dicts: kind, s0, length, x, y, th, r0, r1 (curvaturas), pi
    length: float = 0.0
    missing: float = 0.0

    def at(self, s):
        """x, y, rumbo (rad) y curvatura en los cadenamientos s."""
        s = np.atleast_1d(np.asarray(s, float))
        x, y, th, k = (np.zeros(s.shape) for _ in range(4))
        starts = np.array([e["s0"] for e in self.elements])
        idx = np.clip(np.searchsorted(starts, s, side="right") - 1, 0, len(self.elements) - 1)
        for i in np.unique(idx):
            e, m = self.elements[i], idx == i
            q = s[m] - e["s0"]
            u, v, a, c = _local(e, q)
            co, si = math.cos(e["th"]), math.sin(e["th"])
            x[m], y[m] = e["x"] + u * co - v * si, e["y"] + u * si + v * co
            th[m], k[m] = e["th"] + a, c
        return x, y, th, k

    def stations(self, step=STEP):
        n = int(self.length // step)
        s = np.arange(n + 1) * step
        return np.r_[s, self.length] if self.length - s[-1] > .01 else s


def _local(e, q):
    """Avance, desvío, giro y curvatura dentro del elemento, medidos desde su inicio."""
    kind, sign, r, ln = e["kind"], e["sign"], e["r"], e["length"]
    if kind == "tangente":
        return q, np.zeros(q.shape), np.zeros(q.shape), np.zeros(q.shape)
    if kind == "arco":
        a = q / r
        return r * np.sin(a), sign * r * (1 - np.cos(a)), sign * a, np.full(q.shape, sign / r)
    if e["out"]:                                     # espiral de salida: la de entrada recorrida al revés
        th = ln / (2 * r)
        x1, y1 = _spiral_xy(ln, r, ln)
        w = ln - q
        x, y = _spiral_xy(w, r, ln)
        co, si = math.cos(th), math.sin(th)
        dx, dy = x1 - x, y1 - y
        return dx * co + dy * si, sign * (dx * si - dy * co), sign * (th - w * w / (2 * r * ln)), sign * w / (r * ln)
    x, y = _spiral_xy(q, r, ln)
    return x, sign * y, sign * q * q / (2 * r * ln), sign * q / (r * ln)


def horizontal(pis, p, wish=2.5):
    items, missing = curves(pis, p, wish)
    ax = Axis(list(pis), items, missing=missing)
    s = 0.0
    prev_t = 0.0
    for i in range(len(pis) - 1):
        a, b = pis[i], pis[i + 1]
        c = items[i] if i < len(items) else None
        length = math.dist(a, b)
        th = math.atan2(b[1] - a[1], b[0] - a[0])
        ux, uy = math.cos(th), math.sin(th)
        tan = max(0.0, length - prev_t - (c["t"] if c else 0))
        x, y = a[0] + ux * prev_t, a[1] + uy * prev_t
        if tan > 1e-6 or not ax.elements:
            ax.elements.append(dict(kind="tangente", s0=s, length=tan, x=x, y=y, th=th, r=0.0, sign=0, out=False, pi=None))
            s += tan
        prev_t = 0.0
        if c and c["r"]:
            sign = 1 if c["delta"] > 0 else -1
            x, y = b[0] - ux * c["t"], b[1] - uy * c["t"]
            for kind, ln, out in (("espiral", c["ls"], False), ("arco", c["arc"], False), ("espiral", c["ls"], True)):
                if ln <= 1e-9:
                    continue
                e = dict(kind=kind, s0=s, length=ln, x=x, y=y, th=th, r=c["r"], sign=sign, out=out, pi=i + 1)
                ax.elements.append(e)
                u, v, turn, _ = _local(e, np.array([ln]))
                x, y = x + u[0] * math.cos(th) - v[0] * math.sin(th), y + u[0] * math.sin(th) + v[0] * math.cos(th)
                th += turn[0]
                s += ln
            prev_t = c["t"]
    ax.length = s
    return ax


# ------------------------------------------------------------------ 4. rasante
def _close(a, b):
    return bool(np.max(np.abs(a - b)) <= 1e-6 * max(1.0, np.max(np.abs(b))))        # con NaN da falso


def _probe(n):
    """Vector para comprobar una matriz con productos de matriz por vector, que sí son confiables."""
    return np.cos(np.arange(n) * 1.7) + .3


def _product(a, b):
    """aᵀ·b. OpenBLAS 0.3.20 (el de QGIS 3.28 en Ubuntu) se equivoca en procesadores nuevos: se comprueba y, si hace falta, se calcula sin él."""
    out = a.T @ b
    x = _probe(b.shape[1])
    return out if _close(out @ x, a.T @ (b @ x)) else np.einsum("ij,ik->jk", a, b, optimize=False)


def _inverse(m):
    """Inversa de una matriz simétrica positiva, comprobada igual que `_product`; el respaldo es Gauss-Jordan."""
    x = _probe(len(m))
    try:
        out = np.linalg.inv(m)
        if _close(out @ (m @ x), x):
            return out
    except np.linalg.LinAlgError:
        pass
    out = np.array(m, dtype=float)
    for k in range(len(out)):
        pivot = out[k, k]
        col = out[:, k].copy()
        out[k] /= pivot
        col[k] = 0
        row = out[k].copy()
        out -= col[:, None] * row
        out[:, k] = -col / pivot
        out[k, k] = 1 / pivot
    return out


def _admm(basis, target, weight, rows, low, high, rounds, rho):
    """min |basis·z − target|² con low ≤ rows·z ≤ high. Convexo: siempre llega al mismo resultado."""
    heavy = basis * weight[:, None]
    h = _product(heavy, basis)
    q = heavy.T @ target
    z = _inverse(h + 1e-9 * np.eye(len(h))) @ q
    y = rows @ z
    if (y >= low - 1e-9).all() and (y <= high + 1e-9).all():
        return z                                      # pegado al terreno ya cumple
    y = np.clip(y, low, high)
    u, rho = np.zeros(len(y)), rho * 100
    block = 60
    for turn in range(max(1, rounds // block)):
        rows_r = rows * rho[:, None]
        inv = _inverse(h + _product(rows, rows_r))
        for _ in range(block):
            z = inv @ (q + rows_r.T @ (y - u))
            rz = rows @ z
            mix = 1.6 * rz - .6 * y                   # sobrerrelajación: la mitad de vueltas
            old, y = y, np.clip(mix + u, low, high)
            u += mix - y
        primal, dual = np.max(np.abs(rz - y)), np.max(np.abs(rows_r.T @ (y - old)))
        size = max(np.max(np.abs(rows_r.T @ u)), 1e-9)
        if primal < 2e-4 and dual / size < 1e-4:
            break
        # equilibrar: si lo que falla son los límites, pesan más; si no, menos
        change = math.sqrt((primal / max(np.max(np.abs(y)), 1e-9)) / max(dual / size, 1e-12))
        if turn < 40 and not .5 < change < 2:
            change = min(10.0, max(.1, change))
            rho, u = rho * change, u / change
    return z


def _limits(p, kmean, scale=1.0):
    """Pendiente permitida (fracción) según la curvatura media del tramo: en vía férrea se compensa."""
    return (p["gmax"] - p["compensation"] * np.abs(kmean) * 1145.92) * scale


def _ease(gap, p):
    """Peso de cada estación según su separación (terreno − rasante): la hondura de un túnel no importa; la altura de un puente, sí."""
    return np.where(gap > p["tunnel"], np.maximum(.02, (p["tunnel"] / np.maximum(gap, 1)) ** 1.5), 1.0)


def _nodes(s, z0, z1, ground, kap, p, rounds, scale=.985, passes=2):
    """Como `_solve_nodes`, repitiendo con los pesos de `_ease` cuando hay túneles."""
    st, zt, wt = ground
    z = _solve_nodes(s, z0, z1, ground, kap, p, rounds, scale)
    for _ in range(passes - 1):
        w = _ease(zt - np.interp(st, s, z), p)
        if w.min() == 1:
            break
        z = _solve_nodes(s, z0, z1, (st, zt, wt * w), kap, p, rounds, scale)
    return z


def _solve_nodes(s, z0, z1, ground, kap, p, rounds, scale):
    """Elevación de la rasante en los nodos `s` (cada uno es un vértice de curva vertical). ground = (estaciones, terreno, peso)."""
    st, zt, wt = ground
    n = len(s)
    d = np.diff(s)
    j = np.clip(np.searchsorted(s, st, side="right") - 1, 0, n - 2)
    t = (st - s[j]) / d[j]
    basis = np.zeros((len(st) + 2, n))
    r = np.arange(len(st))
    basis[r, j], basis[r, j + 1] = 1 - t, t
    basis[-2, 0], basis[-1, -1] = 1, 1
    target, weight = np.r_[zt, z0, z1], np.r_[wt, 1e5, 1e5]
    g = _limits(p, kap, scale)
    first = np.zeros((n - 1, n))
    i = np.arange(n - 1)
    first[i, i], first[i, i + 1] = -1 / d, 1 / d
    second = first[1:] - first[:-1]
    room = np.maximum(np.minimum(d[1:], d[:-1]) - 20, 1.0)
    top, sag = room / (100.0 * p["k_crest"]) * scale, room / (100.0 * p["k_sag"]) * scale
    f = 200.0
    rows = np.r_[first, second] * f
    low, high = np.r_[-g, -top] * f, np.r_[g, sag] * f
    rho = np.r_[np.full(n - 1, 3.0), np.full(n - 2, 10.0)] * max(1.0, len(st) / n)
    return _admm(basis, target, weight, rows, low, high, rounds, rho)


def vertical(s, zt, kap, p, water=None, rounds=2500):
    """Rasante con curvas parabólicas. Devuelve dict con los vértices (piv, z, largo de curva) y z en cada estación."""
    length = s[-1]
    clean = np.interp(s, s[np.isfinite(zt)], zt[np.isfinite(zt)])
    space = max(p["vmin"] + 20, 100.0, length / 260.0)
    n = max(2, int(length // space) + 1)
    even = np.linspace(0, length, n)
    wt = np.ones(len(s))

    def kap_of(nodes):
        """Curvatura más cerrada en cada tramo entre vértices."""
        out = np.zeros(len(nodes) - 1)
        for i in range(len(out)):
            m = (s >= nodes[i]) & (s <= nodes[i + 1])
            out[i] = np.max(np.abs(kap[m])) if m.any() else 0
        return out
    if n < 4:
        nodes = np.array([0.0, length])
        z = np.array([clean[0], clean[-1]])
    else:
        z = _nodes(even, clean[0], clean[-1], (s, clean, wt), kap_of(even), p, rounds, passes=6)
        best = None
        for tol in (2.0, 1.2, .7, .35):              # pocos vértices primero; más si la tierra que se mueve crece mucho
            idx = _thin(even, z, tol, max(space, 2.2 * p["vmin"]))
            nodes = even[idx]
            if len(nodes) < 3:
                zz = np.array([clean[0], clean[-1]])
            else:
                zz = _nodes(nodes, clean[0], clean[-1], (s, clean, wt), kap_of(nodes), p, rounds, passes=6)
            prof = _profile(nodes, zz, p)
            move = float(np.sum(earth(clean - _elev(prof, s), p)))
            ok = profile_excess(prof, kap_of(nodes), p) < 1e-4
            key = (not ok, move)
            if best is None or (key[0], key[1] * 1.12) < (best[0][0], best[0][1]):
                best = (key, prof)
        prof = best[1]
        prof["z"] = _elev(prof, s)
        return prof
    prof = _profile(nodes, z, p)
    prof["z"] = _elev(prof, s)
    return prof


def _thin(s, z, tol, space):
    """Índices de los nodos que se quedan: la poligonal no se separa más de `tol` y no quedan tramos más cortos que `space`."""
    pts = np.c_[s, z]
    keep, stack = {0, len(s) - 1}, [(0, len(s) - 1)]
    while stack:
        a, b = stack.pop()
        if b - a < 2:
            continue
        line = z[a] + (z[b] - z[a]) * (s[a + 1:b] - s[a]) / (s[b] - s[a])
        d = np.abs(z[a + 1:b] - line)
        ok = (s[a + 1:b] - s[a] >= space) & (s[b] - s[a + 1:b] >= space)
        if not ok.any():
            continue
        i = int(np.argmax(np.where(ok, d, -1)))
        if d[i] > tol:
            keep.add(a + 1 + i)
            stack += [(a, a + 1 + i), (a + 1 + i, b)]
    del pts
    return sorted(keep)


def _profile(nodes, z, p):
    g = np.diff(z) / np.diff(nodes)
    turn = np.diff(g)
    need = np.where(turn < 0, p["k_crest"], p["k_sag"]) * np.abs(turn) * 100
    curve = np.ceil(np.maximum(need, p["vmin"]) / 20 - 1e-9) * 20
    room = np.minimum(np.diff(nodes)[1:], np.diff(nodes)[:-1]) if len(turn) else np.zeros(0)
    curve = np.where(np.abs(turn) < 5e-5, 0, np.minimum(curve, room))
    return {"s": np.asarray(nodes, float), "pz": np.asarray(z, float), "g": g, "a": turn * 100, "len": curve}


def _elev(prof, s):
    s = np.asarray(s, float)
    z = np.interp(s, prof["s"], prof["pz"])
    for i, ln in enumerate(prof["len"]):
        if ln <= 0:
            continue
        c, a = prof["s"][i + 1], prof["a"][i] / 100
        m = np.abs(s - c) < ln / 2
        z[m] += a / (2 * ln) * (ln / 2 - np.abs(s[m] - c)) ** 2
    return z


def profile_excess(prof, kap, p):
    """Cuánto se pasa la pendiente (fracción) del límite."""
    return float(np.max(np.maximum(0, np.abs(prof["g"]) - _limits(p, kap)))) if len(prof["g"]) else 0.0


# ------------------------------------------------------------------ 2. mover vértices
def _score(pis, ground, p, spots=450):
    """Costo relativo de un trazo: longitud, tierra, puentes, lo que cruza y lo que no cabe en la norma."""
    ax = horizontal(pis, p)
    s = np.linspace(0, ax.length, max(12, min(spots, int(ax.length / 60))))
    x, y, _th, kap = ax.at(s)
    zt = ground.sample(x, y)
    if np.isnan(zt).any():
        return math.inf
    if ground.avoid is not None and ground.pick(ground.avoid, x, y).any():
        return math.inf
    step = ax.length / (len(s) - 1)
    n = max(4, min(90, int(ax.length // max(p["vmin"] + 20, 100)) + 1))
    nodes = np.linspace(0, ax.length, n)
    kk = np.interp((nodes[1:] + nodes[:-1]) / 2, s, np.abs(kap))
    z = _nodes(nodes, zt[0], zt[-1], (s, zt, np.ones(len(s))), kk, p, 120, scale=.97)
    g = np.abs(np.diff(z) / np.diff(nodes))
    over = np.maximum(0, g - _limits(p, kk))
    nx, ny = -np.sin(_th) * 20, np.cos(_th) * 20
    side = np.abs(ground.sample(x + nx, y + ny) - ground.sample(x - nx, y - ny)) / 40
    unit = np.maximum(earth(zt - np.interp(s, nodes, z), p), side_cost(np.nan_to_num(side), p))
    if ground.cover is not None:
        cls = ground.pick(ground.cover, x, y)
        for code, value in COVER.items():
            unit = np.where(cls == code, np.maximum(unit, value), unit)
    tight = sum(1 for c in ax.curves if c["r"] and c["r"] < 1.25 * p["rmin"])
    steep = .6 * np.sum(np.minimum(1, g / p["gmax"]) ** 2) * (nodes[1] - nodes[0])
    return float(ax.length + np.sum(unit) * step + steep + 200 * ax.missing + 60 * len(ax.curves) + 80 * tight
                 + np.sum(over) * (nodes[1] - nodes[0]) * 1500
                 + max(0.0, float(np.mean(g)) - p["governing"] * .97) * ax.length * 600)


def optimize(points, ground, p, cell, fixed=(), budget=1600, tick=None):
    """Vértices del trazo. Determinista: el límite es el número de pruebas, no el reloj."""
    fixed = [tuple(f) for f in fixed]
    keep = lambda q: any(math.dist(q, f) < 1e-6 for f in fixed)  # noqa: E731
    starts = []
    for tol in (cell * .8, cell * 1.8, cell * 3.5):
        pis = []
        groups = [points] if not fixed else _split(points, fixed)
        for g in groups:
            part = simplify(g, tol)
            pis += part if not pis else part[1:]
        starts.append((_score(pis, ground, p), pis))
    best, pis = min(starts, key=lambda t: t[0])
    used = 3
    if not math.isfinite(best):
        pis = [tuple(q) for q in points]
        pis = simplify(pis, cell * .3)
        best = _score(pis, ground, p)
    moves = [(math.cos(a), math.sin(a)) for a in np.arange(8) * math.pi / 4]
    size = cell * 4
    while size > max(8.0, ground.cell * .4) and used < budget:
        changed = False
        i = 1
        while i < len(pis) - 1 and used < budget:
            if keep(pis[i]):
                i += 1
                continue
            trial = pis[:i] + pis[i + 1:]               # ¿sobra este vértice?
            v = _score(trial, ground, p)
            used += 1
            if v < best:
                pis, best, changed = trial, v, True
                continue
            for dx, dy in moves:
                trial = pis[:i] + [(pis[i][0] + dx * size, pis[i][1] + dy * size)] + pis[i + 1:]
                v = _score(trial, ground, p)
                used += 1
                if v < best * (1 - 1e-6):
                    pis, best, changed = trial, v, True
                    break
            if tick:
                tick(used / float(budget))
            i += 1
        if not changed:
            size *= .5
    return pis, best


def _split(points, fixed):
    pts = [tuple(q) for q in points]
    cuts = sorted({min(range(len(pts)), key=lambda i, f=f: math.dist(pts[i], f)) for f in fixed})
    out, a = [], 0
    for c in cuts:
        if 0 < c < len(pts) - 1:
            out.append(pts[a:c + 1])
            a = c
    out.append(pts[a:])
    return out


def bend_long(pis, p, fixed=()):
    """Carreteras: una tangente de más de 72 s cansa y deslumbra (manual, p. 38). Se parte con curvas muy abiertas."""
    if not p["tangent_max"]:
        return pis
    out = [pis[0]]
    side = 1
    for a, b in zip(pis, pis[1:]):
        length = math.dist(a, b)
        n = int(math.ceil(length / (p["tangent_max"] * .97)))
        if n > 1:
            ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
            for i in range(1, n):
                off = side * .025 * length / n
                out.append((a[0] + ux * length * i / n - uy * off, a[1] + uy * length * i / n + ux * off))
                side = -side
        out.append(b)
    return out


# ------------------------------------------------------------------ 5. secciones
def widths(ax, s, kap, p):
    """Media corona a la izquierda y a la derecha en cada estación: la ampliación va por dentro de la curva y crece a lo largo de la espiral."""
    left, right = np.full(len(s), p["corona"] / 2), np.full(len(s), p["corona"] / 2)
    for e in ax.elements:
        c = ax.curves[e["pi"] - 1] if e["pi"] else None
        extra = N.widening(p, c["r"]) if c and c["r"] else 0
        if extra:
            m = (s >= e["s0"]) & (s <= e["s0"] + e["length"])
            side = left if c["delta"] > 0 else right
            side[m] = np.maximum(side[m], p["corona"] / 2 + extra * np.minimum(1, np.abs(kap[m]) * c["r"]))
    return left, right


def sections(ax, s, z, ground, p, reach=90.0, step=3.0):
    """Áreas de corte y terraplén, y hasta dónde llegan los ceros a cada lado, en cada estación."""
    x, y, th, k = ax.at(s)
    halves = widths(ax, s, k, p)
    d = np.arange(0, reach + step, step)
    nx, ny = -np.sin(th), np.cos(th)                    # hacia la izquierda del avance
    cut, fill, sides = np.zeros(len(s)), np.zeros(len(s)), []
    for sign, side in zip((1, -1), halves):
        half = side[:, None]
        g = ground.sample(x[:, None] + sign * nx[:, None] * d, y[:, None] + sign * ny[:, None] * d)
        g = np.where(np.isfinite(g), g, z[:, None])
        out = np.maximum(0, d - half)
        up = np.maximum(0, d - half - p["ditch"])         # en corte, primero la cuneta
        c = np.maximum(0, g - (z[:, None] + up / p["cut"]))
        f = np.maximum(0, (z[:, None] - out / p["fill"]) - g)
        first = d <= half
        # sólo hasta el primer cero fuera de la corona: lo que sigue ya es terreno intacto
        c = np.where(first | (np.cumprod(np.where(first, 1, c > 0), axis=1) > 0), c, 0)
        f = np.where(first | (np.cumprod(np.where(first, 1, f > 0), axis=1) > 0), f, 0)
        w = np.full(len(d), step)
        w[0] = step / 2
        cut += c @ w
        fill += f @ w
        last = np.maximum(side, np.max(np.where((c > 0) | (f > 0), d, 0), axis=1))
        sides.append(np.minimum(last, reach))
    return cut, fill, sides[0], sides[1]


def structures(s, h, water, p):
    """[(tipo, inicio, fin)] con h = terreno − rasante."""
    out = []
    for kind, mask in (("puente", (-h > p["bridge"]) | (np.asarray(water, bool) & (h < p["tunnel"]))), ("tunel", h > p["tunnel"])):
        runs, start = [], None
        for i, m in enumerate(np.r_[mask, False]):
            if m and start is None:
                start = i
            elif not m and start is not None:
                a, b = s[max(0, start - 1)], s[min(len(s) - 1, i)]
                if runs and a - runs[-1][1] < 60:
                    runs[-1][1] = b
                else:
                    runs.append([a, b])
                start = None
        out += [(kind, a, b) for a, b in runs]
    return sorted(out, key=lambda r: r[1])


def culverts(s, zt, z, found, rise=1.5):
    """Puntos bajos del terreno en terraplén: ahí se junta el agua y hace falta una alcantarilla."""
    out = []
    for i in range(1, len(s) - 1):
        a, b = max(0, i - 15), min(len(s), i + 16)
        if zt[i] == np.min(zt[a:b]) and np.max(zt[a:i + 1]) - zt[i] >= rise and np.max(zt[i:b]) - zt[i] >= rise and z[i] >= zt[i] - .5:
            if any(k == "puente" and u <= s[i] <= v for k, u, v in found) or (out and s[i] - out[-1] < 100):
                continue
            out.append(float(s[i]))
    return out


# ------------------------------------------------------------------ 6. todo junto
@dataclass
class Design:
    p: dict
    axis: Axis
    s: np.ndarray
    x: np.ndarray
    y: np.ndarray
    th: np.ndarray
    kap: np.ndarray
    ground: np.ndarray
    prof: dict
    cut: np.ndarray
    fill: np.ndarray
    left: np.ndarray
    right: np.ndarray
    structures: list
    culverts: list
    volume_cut: float = 0.0
    volume_fill: float = 0.0
    mass: np.ndarray = None
    checks: list = field(default_factory=list)

    @property
    def z(self):
        return self.prof["z"]

    @property
    def cost(self):
        """Costo relativo: metros de camino a nivel que costarían lo mismo."""
        built = sum(b - a for _k, a, b in self.structures)
        return self.axis.length + (self.volume_cut + self.volume_fill) / EARTH + built * STRUCTURE

    def built(self, kind):
        return sum(b - a for k, a, b in self.structures if k == kind)


def km(s):
    s = int(round(s))
    return "%d+%03d" % (s // 1000, s % 1000)


def design(pis, ground, p):
    ax = horizontal(pis, p)
    s = ax.stations()
    x, y, th, kap = ax.at(s)
    zt = ground.sample(x, y)
    if np.isnan(zt).any():
        if np.isnan(zt).mean() > .05:
            raise RouteError("El trazo sale del terreno disponible. Usa un MDE que cubra toda la zona.")
        zt = np.interp(s, s[np.isfinite(zt)], zt[np.isfinite(zt)])
    prof = vertical(s, zt, kap, p)
    water = ground.pick(ground.cover, x, y) == 80 if ground.cover is not None else np.zeros(len(s), bool)
    found = structures(s, zt - prof["z"], water, p)
    cut, fill, left, right = sections(ax, s, prof["z"], ground, p)
    for _kind, a, b in found:
        m = (s >= a) & (s <= b)
        cut[m], fill[m] = 0, 0
        left[m], right[m] = p["corona"] / 2, p["corona"] / 2
    ds = np.diff(s)
    vc, vf = (cut[1:] + cut[:-1]) / 2 * ds, (fill[1:] + fill[:-1]) / 2 * ds
    d = Design(p, ax, s, x, y, th, kap, zt, prof, cut, fill, left, right, found, culverts(s, zt, prof["z"], found),
               float(vc.sum()), float(vf.sum()), np.r_[0, np.cumsum(vc - vf)])
    d.checks = review(d)
    return d


def _runs(mask, s):
    out, start = [], None
    for i, m in enumerate(np.r_[mask, False]):
        if m and start is None:
            start = i
        elif not m and start is not None:
            out.append((s[start], s[min(i, len(s) - 1)]))
            start = None
    return out


def _where(runs, top=4):
    near = []
    for a, b in runs:                                # tramos a menos de 200 m se dicen como uno
        if near and a - near[-1][1] < 200:
            near[-1][1] = b
        else:
            near.append([a, b])
    runs = near
    return ", ".join("%s a %s" % (km(a), km(b)) for a, b in runs[:top]) + (" y %d tramos más" % (len(runs) - top) if len(runs) > top else "")


def review(d):
    """[(concepto, encontrado, límite, 'cumple'|'no cumple'|'aviso', dónde, fuente)], medido sobre el eje y la rasante terminados."""
    p, ax, out = d.p, d.axis, []
    is_road = p["mode"] == "carretera"

    def add(name, got, limit, ok, where="", src="manual", soft=False):
        out.append((name, got, limit, "cumple" if ok else "aviso" if soft else "no cumple", "" if ok else where, src))
    cs = [(i, c) for i, c in enumerate(ax.curves, 1) if c["r"]]
    arcs = {e["pi"]: e["s0"] for e in ax.elements if e["kind"] == "arco"}
    spot = lambda items: ", ".join("curva %d (%s)" % (i, km(arcs.get(i, 0))) for i in items[:5])  # noqa: E731
    if cs:
        # el radio se mide en el eje dibujado, no en la tabla
        fine = np.arange(0, ax.length, 5.0)
        kmax = float(np.max(np.abs(ax.at(fine)[3])))
        rgot = 1 / kmax if kmax else math.inf
        bad = [i for i, c in cs if c["r"] < p["rmin"] - .01]
        add("Radio de curva", "mínimo %.0f m (%.2f°)" % (rgot, N.degree(rgot)), "≥ %.0f m" % p["rmin"], not bad and rgot >= p["rmin"] - .1,
            spot(bad), "manual" if is_road else "arema")
        bad = [i for i, c in cs if c["ls"] < N.spiral(p, c["r"]) - .01]
        add("Espirales de transición", "de %.0f a %.0f m" % (min(c["ls"] for _i, c in cs), max(c["ls"] for _i, c in cs)),
            "según V y sobreelevación", not bad, spot(bad), "manual" if is_road else "arema")
        if is_road:
            add("Sobreelevación", "máxima %.1f %%" % (100 * max(N.cant(p, c["r"]) for _i, c in cs)), "≤ 10 %",
                all(N.cant(p, c["r"]) <= N.EMAX + 1e-9 for _i, c in cs))
        else:
            ea, eu = max(N.cant(p, c["r"]) for _i, c in cs), max(N.unbalance(p, c["r"]) for _i, c in cs)
            add("Sobreelevación de la vía", "máxima %.0f mm" % ea, "≤ 152 mm", ea <= 152, src="nom003")
            add("Desbalance", "máximo %.0f mm" % eu, "≤ 76 mm", eu <= 76.01, src="nom003")
        add("Curvas y tangentes sin encimarse", "caben" if ax.missing < .5 else "faltan %.0f m" % ax.missing,
            "tangente mínima %.0f m" % p["tangent"], ax.missing < .5, "junto a las curvas más seguidas", "manual" if is_road else "amtrak")
    if is_road:
        longest = [e for e in ax.elements if e["kind"] == "tangente" and e["length"] > p["tangent_max"] + 1]
        top = max([e["length"] for e in ax.elements if e["kind"] == "tangente"] or [0])
        add("Tangente más larga", "%.0f m" % top, "≤ %.0f m" % p["tangent_max"], not longest,
            _where([(e["s0"], e["s0"] + e["length"]) for e in longest]))
    # pendiente medida en la rasante terminada, cada 20 m, con la compensación del punto
    g = np.diff(d.z) / np.diff(d.s)
    limit = _limits(p, np.minimum(np.abs(d.kap[1:]), np.abs(d.kap[:-1])))
    over = np.abs(g) > limit + 2e-4
    add("Pendiente", "máxima %.2f %%" % (100 * np.max(np.abs(g))), "≤ %g %%%s" % (100 * p["gmax"], "" if is_road else " compensada"),
        not over.any(), _where(_runs(over, d.s[:-1])), "manual" if is_road else "amtrak")
    if is_road:
        mean = float(np.mean(np.abs(g))) * 100
        add("Pendiente media", "%.2f %%" % mean, "≤ %g %% (gobernadora)" % (100 * p["governing"]), mean <= 100 * p["governing"] + .005, "todo el trazo")
        flat = (np.abs(g) < .005) & (d.ground[1:] - d.z[1:] > .5)
        metres = float(np.sum(np.diff(d.s)[flat]))
        add("Pendiente mínima en corte", "%.0f m con menos de 0.5 %%" % metres, "≥ 0.5 %", metres < 60, _where(_runs(flat, d.s[:-1])), soft=True)
    prof = d.prof
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.where(np.abs(prof["a"]) > .005, prof["len"] / np.abs(prof["a"]), np.inf)
    for name, m, need in (("Curvas verticales en cresta", prof["a"] < 0, p["k_crest"]), ("Curvas verticales en columpio", prof["a"] > 0, p["k_sag"])):
        if (m & np.isfinite(k)).any():
            low = m & (k < need * .995)
            add(name, "K mínimo %.0f m/%%" % np.min(k[m]), "≥ %.0f m/%%" % need, not low.any(),
                ", ".join(km(v) for v in prof["s"][1:-1][low][:5]), "manual" if is_road else "arema")
    short = (np.abs(prof["a"]) > .005) & (prof["len"] < p["vmin"] - .01)
    if len(prof["len"]):
        real = prof["len"][prof["len"] > 0]
        if len(real):
            add("Longitud de curvas verticales", "mínima %.0f m" % real.min(), "≥ %.0f m" % p["vmin"], not short.any(),
                ", ".join(km(v) for v in prof["s"][1:-1][short][:5]), "manual" if is_road else "arema")
    tall = d.z - d.ground
    if tall.max() > TALL:
        add("Altura de viaductos", "hasta %.0f m" % tall.max(), "≤ %.0f m" % TALL, False, _where(_runs(tall > TALL, d.s)), "owen", soft=True)
    wide = np.maximum(d.left, d.right) > p["row"]
    add("Obra dentro del derecho de vía", "hasta %.0f m del eje" % max(d.left.max(), d.right.max()), "%g m a cada lado como mínimo" % p["row"],
        not wide.any(), "conviene más ancho en " + _where(_runs(wide, d.s)), "ley_caminos" if is_road else "reglamento", soft=True)
    return out


def route(ground, p, stops, line=False, tick=None):
    """Del origen al destino pasando por `stops`. Con line=True los puntos ya son los vértices que dibujó la persona."""
    tick = tick or (lambda f, text="": None)
    stops = [tuple(map(float, q)) for q in stops]
    if line:
        pis = simplify(stops, 1.0)
        tick(.9, "Calculo curvas, rasante y volúmenes…")
        return design(pis, ground, p)
    parts, fixed, best = len(stops) - 1, stops[1:-1], None
    for turn, ease in enumerate((1.0, .75, .55)):    # si no cumple la pendiente, una ruta que suba más despacio (más larga)
        points, cell = [stops[0]], ground.cell
        base = .3 * turn
        for i, (a, b) in enumerate(zip(stops, stops[1:])):
            tick(.05 + base + .1 * i / parts, "Busco por dónde pasa mejor…" if not turn else "La ruta pasa de la pendiente máxima: busco otra más larga…")
            part, cell = find_path(ground, p, a, b, tick=lambda: tick(.05 + base + .1 * i / parts, ""), ease=ease)
            points += part[1:]
        tick(.15 + base, "Acomodo tangentes y curvas…")
        pis, _cost = optimize(points, ground, p, cell, fixed, tick=lambda f: tick(.15 + base + .18 * f, ""))
        d = design(bend_long(pis, p, fixed), ground, p)
        key = (penalty(d), d.cost)
        if best is None or key < best[0]:
            best = (key, d)
        if key[0] == 0:
            break
    return best[1]


def penalty(d):
    """0 = cumple todo. Si no, qué tan lejos queda: metros que se pasan de pendiente y metros de curva que no caben."""
    if not any(c[3] == "no cumple" for c in d.checks):
        return 0
    g = np.abs(np.diff(d.z) / np.diff(d.s))
    over = np.maximum(0, g - d.p["gmax"])
    return 1 + round(float(np.sum(over * np.diff(d.s))) + d.axis.missing, 0)
