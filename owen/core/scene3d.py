"""Modelos 3D de un terreno con sus edificios, sin QGIS: mallas, página web que se abre sin Internet, GLB y STL.

Una escena (`Scene`) es la cuadrícula de alturas de un rectángulo en metros, los edificios como polígonos con altura y la imagen del
mapa que se le pone encima. Las coordenadas se miden desde el centro del rectángulo: x al este, y al norte, z en metros sobre el punto
más bajo. La exageración vertical estira el relieve, no los edificios: es lo mismo que hace la vista 3D de QGIS.
"""
import base64
import json
import math
import os
import re
import struct

import numpy as np

LAST = {}                       # lo último que se pidió, para «ahora desde el norte» o «guárdalo para imprimir en 3D»
MAX_SIDE = 400                  # celdas por lado en los archivos: más no se nota y ya no abre en un teléfono
MAX_BUILDINGS = 20000
FLOOR = 3.2                     # metros por piso cuando sólo se sabe cuántos tiene
UNKNOWN = 4.0                   # altura de un edificio del que no hay dato
# Desde dónde se mira → rumbo hacia el que apunta la cámara (0 = al norte)
SIDES = {"sur": 0, "suroeste": 45, "oeste": 90, "noroeste": 135, "norte": 180, "noreste": 225, "este": 270, "sureste": 315}
FORMATS = {"pagina": "vista_3d.html", "glb": "modelo.glb", "stl": "maqueta.stl"}
HEIGHT_FIELD = re.compile(r"(?i)^(?:altura(?:_m)?|alto|height|h|alt_?edif|elev_?max|hauteur|building_?height)$")
FLOOR_FIELD = re.compile(r"(?i)^(?:pisos?|niveles?|num_?(?:pisos|niveles|floors)|plantas?|floors?|levels?|andares|etages?|building_?levels)$")


class SceneError(ValueError):
    pass


_WORDS = (("arriba", r"arriba|above|\btop\b|en? cima|de cima|dessus|cenital"),
          ("noroeste", r"noroeste|north-? ?west|nord-? ?ouest"), ("noreste", r"nor[td]?este|nordeste|north-? ?east|nord-? ?est"),
          ("suroeste", r"su[rd]oeste|south-? ?west|sud-? ?ouest"), ("sureste", r"su[rd]este|south-? ?east|sud-? ?est"),
          ("norte", r"norte|north|nord"), ("sur", r"sur|sul|south|sud"), ("oeste", r"oeste|poniente|west|ouest"), ("este", r"este|leste|oriente|east|est"))


def side_of(text):
    """«desde el norte», «north», «sud-ouest» → clave de SIDES, "arriba" o None."""
    n = str(text or "").lower()
    return next((key for key, rx in _WORDS if re.search(r"\b(?:%s)\b" % rx, n)), None)


def auto_exaggeration(z, side):
    """Un relieve suave casi no se ve a escala real: se estira hasta que ocupe cerca de una décima parte del ancho."""
    drop = float(np.nanmax(z) - np.nanmin(z))
    if drop <= 1 or side <= 0:
        return 1.0
    want = 0.10 * side / drop
    return next((v for v in (1.0, 1.5, 2.0, 3.0, 4.0, 5.0) if want <= v), 5.0)


def shrink(z, cell, limit=MAX_SIDE):
    """La cuadrícula con a lo más `limit` nodos por lado (interpolación bilineal). → (z, paso en x, paso en y)"""
    rows, cols = z.shape
    r, c = min(rows, limit), min(cols, limit)
    if (r, c) != (rows, cols):
        y, x = np.linspace(0, rows - 1, r), np.linspace(0, cols - 1, c)
        y0, x0 = np.minimum(y.astype(int), rows - 2), np.minimum(x.astype(int), cols - 2)
        fy, fx = (y - y0)[:, None], (x - x0)[None, :]
        z = (z[np.ix_(y0, x0)] * (1 - fy) * (1 - fx) + z[np.ix_(y0, x0 + 1)] * (1 - fy) * fx
             + z[np.ix_(y0 + 1, x0)] * fy * (1 - fx) + z[np.ix_(y0 + 1, x0 + 1)] * fy * fx)
    return z, cell * (cols - 1) / (c - 1), cell * (rows - 1) / (r - 1)


class Scene:
    """z: alturas con la fila 0 al norte, en los nodos; cell: metros entre nodos. NaN = sin dato (mar): queda al nivel más bajo."""

    def __init__(self, z, cell, title="", image=None, credit="", exaggeration=1.0):
        z = np.asarray(z, dtype="float64")
        if z.ndim != 2 or min(z.shape) < 2 or not np.isfinite(z).any():
            raise SceneError("No hay relieve en la zona.")
        self.low, self.high = float(np.nanmin(z)), float(np.nanmax(z))
        self.empty = float(np.mean(~np.isfinite(z)))
        z, self.dx, self.dy = shrink(np.where(np.isfinite(z), z, self.low) - self.low, cell)
        self.z, self.title, self.image, self.credit, self.ex = z, title, image, credit, float(exaggeration)
        self.width, self.depth = self.dx * (z.shape[1] - 1), self.dy * (z.shape[0] - 1)
        self.buildings, self.skipped = [], 0

    def ground(self, pts):
        """Altura del terreno en puntos locales."""
        p = np.asarray(pts, dtype="float64")
        rows, cols = self.z.shape
        c = np.clip((p[:, 0] + self.width / 2) / self.dx, 0, cols - 1)
        r = np.clip((self.depth / 2 - p[:, 1]) / self.dy, 0, rows - 1)
        c0, r0 = np.minimum(c.astype(int), cols - 2), np.minimum(r.astype(int), rows - 2)
        fc, fr, z = c - c0, r - r0, self.z
        return (z[r0, c0] * (1 - fr) * (1 - fc) + z[r0, c0 + 1] * (1 - fr) * fc + z[r0 + 1, c0] * fr * (1 - fc) + z[r0 + 1, c0 + 1] * fr * fc)

    def add_building(self, rings, height):
        """rings: [exterior, huecos…] en coordenadas locales. Los que salen del terreno no se ponen: quedarían en el aire."""
        rings = [r for r in (_clean(r) for r in rings) if len(r) >= 3]
        if not rings or not height or not math.isfinite(height) or height <= 0:
            return False
        outer = np.asarray(rings[0])
        if (np.abs(outer[:, 0]) > self.width / 2).any() or (np.abs(outer[:, 1]) > self.depth / 2).any():
            self.skipped += 1
            return False
        rings = [r if (_area(r) > 0) == (i == 0) else r[::-1] for i, r in enumerate(rings)]
        points, tri = triangulate(rings)
        if not tri:
            self.skipped += 1
            return False
        g = self.ground(points)
        self.buildings.append((rings, points, tri, float(g.min()), float(g.mean()), float(height)))
        return True


# ------------------------------------------------------------------ polígonos
def _area(r):
    p = np.asarray(r)
    q = np.roll(p, -1, axis=0)
    return float((p[:, 0] * q[:, 1] - q[:, 0] * p[:, 1]).sum()) / 2


def _clean(ring):
    out = []
    for x, y in ring:
        if not out or abs(x - out[-1][0]) > 1e-3 or abs(y - out[-1][1]) > 1e-3:
            out.append((float(x), float(y)))
    while len(out) > 1 and abs(out[0][0] - out[-1][0]) <= 1e-3 and abs(out[0][1] - out[-1][1]) <= 1e-3:
        out.pop()
    return out


def _cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _inside(p, a, b, c):
    return _cross(a, b, p) >= 0 and _cross(b, c, p) >= 0 and _cross(c, a, p) >= 0


def _meets(a, b, c, d):
    """¿El segmento a-b corta a c-d por dentro?"""
    return _cross(a, b, c) * _cross(a, b, d) < 0 and _cross(c, d, a) * _cross(c, d, b) < 0


def triangulate(rings):
    """Corta un polígono con huecos en triángulos (por orejas). → (puntos, [(i, j, k)]); sin triángulos si el contorno se cruza."""
    points, starts = [], []
    for r in rings:
        starts.append(len(points))
        points += r
    loops = [list(range(s, s + len(r))) for s, r in zip(starts, rings)]
    poly = loops[0]
    edges = [(points[a], points[b]) for lp in loops for a, b in zip(lp, lp[1:] + lp[:1])]
    for hole in sorted(loops[1:], key=lambda h: -max(points[i][0] for i in h)):     # cada hueco se une al borde con un corte de ida y vuelta
        at = max(range(len(hole)), key=lambda i: points[hole[i]][0])
        p = points[hole[at]]
        near = sorted(range(len(poly)), key=lambda i: (points[poly[i]][0] - p[0]) ** 2 + (points[poly[i]][1] - p[1]) ** 2)
        pick = next((i for i in near if not any(_meets(p, points[poly[i]], a, b) for a, b in edges)), None)
        if pick is None:
            continue
        edges.append((p, points[poly[pick]]))
        poly = poly[:pick + 1] + hole[at:] + hole[:at + 1] + poly[pick:]
    out, total = [], sum(_area(r) for r in rings)
    guard = 0
    while len(poly) > 3 and guard < len(poly):
        guard += 1
        a, b, c = poly[-1], poly[0], poly[1]
        A, B, C = points[a], points[b], points[c]
        turn = _cross(A, B, C)
        if abs(turn) < 1e-9 and a != c:
            poly.pop(0)
            guard = 0
        elif turn > 0 and not any(points[i] not in (A, B, C) and _inside(points[i], A, B, C) for i in poly):
            out.append((a, b, c))
            poly.pop(0)
            guard = 0
        else:
            poly.append(poly.pop(0))
    if len(poly) == 3:
        out.append(tuple(poly))
    got = sum(abs(_cross(points[a], points[b], points[c])) for a, b, c in out) / 2
    return points, out if out and abs(got - total) <= 0.02 * total + 0.01 else []


# ------------------------------------------------------------------ mallas
def _grid(scene, ex):
    rows, cols = scene.z.shape
    x = np.linspace(-scene.width / 2, scene.width / 2, cols)
    y = np.linspace(scene.depth / 2, -scene.depth / 2, rows)
    X, Y = np.meshgrid(x, y)
    pts = np.stack([X, Y, scene.z * ex], -1).reshape(-1, 3)
    a = (np.arange(rows - 1)[:, None] * cols + np.arange(cols - 1)[None, :]).ravel()
    tri = np.concatenate([np.stack([a, a + cols, a + 1], 1), np.stack([a + 1, a + cols, a + cols + 1], 1)])
    return pts, tri


def _walls(scene, floor, ex):
    """Costados y piso del bloque, para que se vea macizo y se pueda imprimir."""
    rows, cols = scene.z.shape
    pts, _t = _grid(scene, ex)
    grid = np.arange(rows * cols).reshape(rows, cols)
    edge = np.concatenate([grid[-1, :], grid[-2::-1, -1], grid[0, -2::-1], grid[1:-1, 0]])       # contrario a las manecillas, visto de arriba
    top, n = pts[edge], len(edge)
    low = top.copy()
    low[:, 2] = floor
    nxt = np.roll(np.arange(n), -1)
    sides = np.concatenate([np.stack([low, low[nxt], top], 1), np.stack([top, low[nxt], top[nxt]], 1)])
    mid = np.broadcast_to(np.array([0.0, 0.0, floor]), low.shape)
    return np.concatenate([sides, np.stack([low[nxt], low, mid], 1)])


def _solid(b, ex, sink=0.0):
    """Triángulos de un edificio cerrado: techo, paredes y piso."""
    rings, points, tri, lowest, mean, height = b
    base, top = lowest * ex - sink, mean * ex + height
    p = np.asarray(points)
    t = np.asarray(tri)
    roof = np.dstack([p[t], np.full(t.shape, top)])
    floor = np.dstack([p[t[:, ::-1]], np.full(t.shape, base)])
    walls = []
    for r in rings:
        a = np.asarray(r)
        c = np.roll(a, -1, axis=0)
        lo, lo2 = np.column_stack([a, np.full(len(a), base)]), np.column_stack([c, np.full(len(a), base)])
        hi, hi2 = np.column_stack([a, np.full(len(a), top)]), np.column_stack([c, np.full(len(a), top)])
        walls += [np.stack([lo, lo2, hi], 1), np.stack([hi, lo2, hi2], 1)]
    return np.concatenate([roof, floor] + walls)


def _normals(tri):
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    size = np.linalg.norm(n, axis=1, keepdims=True)
    return n / np.where(size > 0, size, 1)


def write_stl(scene, path, size_mm=150.0, base_mm=3.0):
    """Maqueta maciza para impresora 3D: el lado mayor mide `size_mm`. Los edificios van encajados 1 mm en el terreno. → escala 1:N"""
    if not 20 <= size_mm <= 1000:
        raise SceneError("La maqueta puede medir de 20 a 1000 mm por lado.")
    k = size_mm / max(scene.width, scene.depth)
    pts, tri = _grid(scene, scene.ex)
    parts = [pts[tri], _walls(scene, -base_mm / k, scene.ex)] + [_solid(b, scene.ex, 1 / k) for b in scene.buildings]
    faces = np.concatenate(parts) * k
    faces[:, :, 2] += base_mm
    rec = np.zeros(len(faces), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"], rec["v"] = _normals(faces), faces
    with open(path, "wb") as fh:
        fh.write(b"Owen".ljust(80, b" ") + struct.pack("<I", len(rec)))
        fh.write(rec.tobytes())
    return 1000 / k


def write_glb(scene, path):
    """Modelo con la imagen del mapa, para Blender, el Visor 3D de Windows y otros programas (glTF 2.0: metros, y hacia arriba)."""
    pts, tri = _grid(scene, scene.ex)
    rows, cols = scene.z.shape
    gy, gx = np.gradient(scene.z * scene.ex, scene.dy, scene.dx)
    nrm = np.stack([-gx, gy, np.ones_like(gx)], -1).reshape(-1, 3)
    nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
    u, v = np.meshgrid(np.linspace(0, 1, cols), np.linspace(0, 1, rows))
    up = lambda a: np.stack([a[..., 0], a[..., 2], -a[..., 1]], -1).astype("<f4")  # noqa: E731
    blob, views, accessors = bytearray(), [], []

    def add(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), **({"target": target} if target else {})})
        blob.extend(data)
        return len(views) - 1

    def access(a, kind, comp, target, bounds=False):
        flat = a.reshape(-1, a.shape[-1]) if kind != "SCALAR" else a.reshape(-1, 1)
        accessors.append({"bufferView": add(a.tobytes(), target), "componentType": comp, "count": len(flat), "type": kind,
                          **({"min": flat.min(0).tolist(), "max": flat.max(0).tolist()} if bounds else {})})
        return len(accessors) - 1

    def soup(faces, material):
        n = np.repeat(_normals(faces)[:, None, :], 3, axis=1)
        return {"attributes": {"POSITION": access(up(faces).reshape(-1, 3), "VEC3", 5126, 34962, True),
                               "NORMAL": access(up(n).reshape(-1, 3), "VEC3", 5126, 34962)}, "material": material}
    paint = lambda c, **more: {"pbrMetallicRoughness": {"baseColorFactor": c, "metallicFactor": 0, "roughnessFactor": 1, **more}}  # noqa: E731
    terrain = {"attributes": {"POSITION": access(up(pts), "VEC3", 5126, 34962, True), "NORMAL": access(up(nrm), "VEC3", 5126, 34962),
                              "TEXCOORD_0": access(np.stack([u, v], -1).reshape(-1, 2).astype("<f4"), "VEC2", 5126, 34962)},
               "indices": access(tri.astype("<u4").ravel(), "SCALAR", 5125, 34963), "material": 0}
    block = soup(_walls(scene, -block_depth(scene), scene.ex), 1)
    doc = {"asset": {"version": "2.0", "generator": "Owen", **({"copyright": scene.credit} if scene.credit else {})}, "scene": 0,
           "materials": [paint([1, 1, 1, 1]) if scene.image else paint([.62, .66, .52, 1]), paint([.45, .38, .31, 1]), paint([.86, .82, .76, 1])],
           "meshes": [{"name": "Terreno", "primitives": [terrain, block]}], "nodes": [{"name": "Terreno", "mesh": 0}]}
    if scene.image:
        doc["images"] = [{"bufferView": add(scene.image), "mimeType": "image/jpeg"}]
        doc["samplers"] = [{"wrapS": 33071, "wrapT": 33071}]
        doc["textures"] = [{"source": 0, "sampler": 0}]
        doc["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"] = {"index": 0}
    if scene.buildings:
        doc["meshes"].append({"name": "Edificios", "primitives": [soup(np.concatenate([_solid(b, scene.ex, .5) for b in scene.buildings]), 2)]})
        doc["nodes"].append({"name": "Edificios", "mesh": 1})
    doc["scenes"] = [{"nodes": list(range(len(doc["nodes"])))}]
    while len(blob) % 4:
        blob.append(0)
    doc.update(buffers=[{"byteLength": len(blob)}], bufferViews=views, accessors=accessors)
    head = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    head += b" " * (-len(head) % 4)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<4sII", b"glTF", 2, 28 + len(head) + len(blob)))
        fh.write(struct.pack("<I4s", len(head), b"JSON") + head)
        fh.write(struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))


def block_depth(scene):
    """Grosor del bloque debajo del punto más bajo."""
    return 0.025 * max(scene.width, scene.depth)


# ------------------------------------------------------------------ página
def write_html(scene, path, words, lang="es", side="sur"):
    """Una sola página con todo adentro: se abre sin Internet en la computadora o el teléfono. `words`: textos ya traducidos."""
    top = max(float(scene.z.max()), 1e-6)
    flat = [p for b in scene.buildings for p in b[1]]
    tri, start = [], 0
    for b in scene.buildings:
        tri += [i + start for t in b[2] for i in t]
        start += len(b[1])
    b64 = lambda a, kind: base64.b64encode(np.asarray(a, dtype=kind).tobytes()).decode("ascii")  # noqa: E731
    yaw = SIDES.get(side, 0)
    data = {"rows": scene.z.shape[0], "cols": scene.z.shape[1], "w": scene.width, "d": scene.depth, "top": top, "ex": scene.ex,
            "deep": block_depth(scene), "yaw": yaw, "pitch": 88 if side == "arriba" else 32,
            "z": b64(np.round(scene.z / top * 65535), "<u2"), "image": base64.b64encode(scene.image).decode("ascii") if scene.image else "",
            "xy": b64(flat, "<f4"), "tri": b64(tri, "<u4"), "rings": b64([len(r) for b in scene.buildings for r in b[0]], "<u4"),
            "b": b64([v for b in scene.buildings for v in (len(b[0]), b[3], b[4], b[5])], "<f4"), "words": words}
    with open(os.path.join(os.path.dirname(__file__), "..", "resources", "visor3d.html"), encoding="utf-8") as fh:
        page = fh.read()
    safe = lambda t: str(t).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")  # noqa: E731
    fill = {"lang": lang, "title": safe(scene.title), "credit": safe(scene.credit), "data": json.dumps(data, ensure_ascii=False).replace("</", "<\\/")}
    fill.update({k: safe(v) for k, v in words.items()})
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(re.sub(r"\{\{(\w+)\}\}", lambda m: fill.get(m[1], ""), page))
