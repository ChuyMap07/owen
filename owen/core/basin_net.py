"""Red de drenaje y contorno de una cuenca, en Python puro: orden de Strahler, cauce principal, perfil y longitud máxima."""

import heapq
import math

AZIMUTHS = ("norte", "noreste", "este", "sureste", "sur", "suroeste", "oeste", "noroeste")


def length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


def _split(lines, key):
    """Parte cada línea donde le llega el extremo de otra (redes digitalizadas sin cortar en las confluencias)."""
    ends = {key(p) for pts in lines for p in (pts[0], pts[-1])}
    out = []
    for pts in lines:
        piece = [pts[0]]
        for i, p in enumerate(pts[1:], 1):
            piece.append(p)
            if i == len(pts) - 1 or key(p) in ends:
                if length(piece) > 0:
                    out.append(piece)
                piece = [p]
    return out


def analyze(lines, height, tol=.5):
    """`lines`: listas de (x, y) en metros; `height(x, y)` → altitud o None. Cada red se orienta hacia su punto más bajo.

    Devuelve {orders: [(orden, corrientes, km)], total_km, main: puntos del cauce principal desde donde nace, main_km, parts: redes sueltas}."""
    key = lambda p: (int(math.floor(p[0] / tol + .5)), int(math.floor(p[1] / tol + .5)))  # noqa: E731
    segs = _split([l for l in lines if len(l) > 1], key)
    if not segs:
        return None
    nodes, where = {}, {}
    for i, pts in enumerate(segs):
        for p in (pts[0], pts[-1]):
            nodes.setdefault(key(p), []).append(i)
            where.setdefault(key(p), p)
    size = [length(s) for s in segs]
    dist, main, parts = {}, (0.0, None, None), 0
    level = {k: height(*where[k]) for k in nodes}
    seen = set()
    for start in nodes:
        if start in seen:
            continue
        parts += 1
        group, stack = [], [start]
        seen.add(start)
        while stack:
            k = stack.pop()
            group.append(k)
            for i in nodes[k]:
                for q in (key(segs[i][0]), key(segs[i][-1])):
                    if q not in seen:
                        seen.add(q)
                        stack.append(q)
        tips = [k for k in group if len(nodes[k]) == 1] or group
        outlet = min(tips, key=lambda k: (level[k] is None, level[k] if level[k] is not None else 0))
        dist[outlet], back, heap, done = 0.0, {}, [(0.0, outlet)], set()
        while heap:
            d, k = heapq.heappop(heap)
            if k in done:
                continue
            done.add(k)
            for i in nodes[k]:
                a, b = key(segs[i][0]), key(segs[i][-1])
                q = b if a == k else a
                if d + size[i] < dist.get(q, float("inf")):
                    dist[q], back[q] = d + size[i], (i, k)
                    heapq.heappush(heap, (d + size[i], q))
        far = max(group, key=lambda k: dist.get(k, 0))
        if dist[far] > main[0]:
            main = (dist[far], far, back)
    # orden de Strahler: del nodo más lejano hacia la salida
    flow = []
    for i, pts in enumerate(segs):
        a, b = key(pts[0]), key(pts[-1])
        flow.append((a, b) if dist[a] >= dist[b] else (b, a))
    into = {}
    for i, (_a, b) in enumerate(flow):
        into.setdefault(b, []).append(i)
    order, table = {}, {}
    for i in sorted(range(len(segs)), key=lambda i: -dist[flow[i][0]]):
        ups = [order[j] for j in into.get(flow[i][0], []) if j in order]
        top = max(ups) if ups else 0
        order[i] = 1 if not ups else top + 1 if ups.count(top) > 1 else top
        row = table.setdefault(order[i], [0, 0.0])
        row[0] += order[i] not in ups                 # empieza una corriente de ese orden
        row[1] += size[i]
    path, k = [], main[1]
    while k in (main[2] or {}):
        i, nxt = main[2][k]
        pts = segs[i] if key(segs[i][0]) == k else segs[i][::-1]
        path += pts if not path else pts[1:]
        k = nxt
    return {"orders": [(o, table[o][0], table[o][1] / 1000.0) for o in sorted(table)], "total_km": sum(size) / 1000.0, "main": path, "main_km": main[0] / 1000.0,
            "parts": parts}


def profile(points, height, count=60):
    """[(km desde donde nace, m)] con `count` puntos repartidos sobre la línea."""
    total = length(points)
    out, walked, i = [], 0.0, 0
    for n in range(count):
        goal = total * n / (count - 1)
        while i < len(points) - 2 and walked + math.dist(points[i], points[i + 1]) < goal:
            walked += math.dist(points[i], points[i + 1])
            i += 1
        step = math.dist(points[i], points[i + 1])
        t = min(1.0, (goal - walked) / step) if step else 0
        z = height(points[i][0] + t * (points[i + 1][0] - points[i][0]), points[i][1] + t * (points[i + 1][1] - points[i][1]))
        if z is not None:
            out.append((goal / 1000.0, z))
    return out


def farthest(points):
    """(distancia, a, b): los dos vértices más separados."""
    return max(((math.dist(a, b), a, b) for i, a in enumerate(points) for b in points[i + 1:]), key=lambda x: x[0])


def axis_text(high, low):
    """«Noreste 35° a suroeste 215°», del extremo alto al bajo. Los grados se miden desde el norte."""
    az = math.degrees(math.atan2(high[0] - low[0], high[1] - low[1])) % 360
    name = lambda a: AZIMUTHS[int(((a % 360) + 22.5) // 45) % 8]  # noqa: E731
    return "%s %.0f° a %s %.0f°" % (name(az).capitalize(), az, name(az + 180), (az + 180) % 360)


def stair_step(ring):
    """Lado de la celda si el contorno viene de un ráster (todo en escalones); si no, 0."""
    sides = [(abs(b[0] - a[0]), abs(b[1] - a[1])) for a, b in zip(ring, ring[1:])]
    total = sum(math.hypot(*s) for s in sides)
    if len(sides) < 12 or not total:
        return 0.0
    straight = [max(s) for s in sides if min(s) <= 1e-3 * max(s) and max(s) > 0]
    return min(straight) if sum(straight) >= .98 * total else 0.0
