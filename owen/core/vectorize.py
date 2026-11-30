"""Motor de vectorización al estilo Vector Magic, pensado para SIG (solo numpy; GDAL lo pone la herramienta).

Pasos:
1. ``quantize``: detecta la paleta de la imagen (k-means en espacio Lab) y asigna cada píxel a un color.
   Los colores de antialias/ruido (pocos píxeles o casi iguales a otro) se funden con el más parecido.
2. ``majority``: filtro de moda para quitar el «grano» del escaneo sin mover los bordes.
3. ``class_shape``: mide el grosor típico de cada color para decidir si es área (polígono) o trazo (línea).
4. ``skeleton`` + ``trace_lines``: adelgaza los trazos a 1 píxel (Zhang-Suen) y los convierte en polilíneas
   conectadas (cortadas en cruces y extremos).

Los polígonos se sacan con GDAL (Polygonize, que comparte bordes entre clases: sin huecos ni encimados) y se
simplifican/suavizan en la herramienta. Si en el futuro hay un modelo de segmentación entrenado (p. ej. para
cartas topográficas), su ráster de clases sustituye a ``quantize`` y el resto del proceso es el mismo.
"""

import numpy as np


# ------------------------------------------------------------------ color
def rgb_to_lab(rgb):
    """rgb uint8 (..., 3) -> Lab float32 (..., 3) (D65)."""
    c = rgb.astype(np.float32) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]], np.float32)
    xyz = c @ m.T / np.array([0.95047, 1.0, 1.08883], np.float32)
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    lab = np.empty_like(f)
    lab[..., 0] = 116.0 * f[..., 1] - 16.0
    lab[..., 1] = 500.0 * (f[..., 0] - f[..., 1])
    lab[..., 2] = 200.0 * (f[..., 1] - f[..., 2])
    return lab


def _kmeans(x, k, iters=25, seed=0):
    rng = np.random.default_rng(seed)
    # k-means++
    centers = [x[rng.integers(len(x))]]
    d2 = ((x - centers[0]) ** 2).sum(1)
    for _ in range(1, k):
        if d2.sum() <= 0:
            break
        centers.append(x[rng.choice(len(x), p=d2 / d2.sum())])
        d2 = np.minimum(d2, ((x - centers[-1]) ** 2).sum(1))
    c = np.array(centers, np.float32)
    for _ in range(iters):
        lab = _assign(x, c)
        new = np.array([x[lab == i].mean(0) if (lab == i).any() else c[i] for i in range(len(c))], np.float32)
        if np.abs(new - c).max() < 0.1:
            c = new
            break
        c = new
    return c


def _assign(x, centers, chunk=400000):
    out = np.empty(len(x), np.int32)
    for i in range(0, len(x), chunk):
        part = x[i:i + chunk]
        d = ((part[:, None, :] - centers[None, :, :]) ** 2).sum(2)
        out[i:i + chunk] = d.argmin(1)
    return out


def quantize(rgb, colors=None, max_colors=12, min_share=0.002, merge_delta=12.0, sample=150000, seed=0, mask=None):
    """Paleta y etiquetas de una imagen RGB uint8 (H, W, 3).

    colors: número fijo de colores; None = automático (como Vector Magic): parte de `max_colors` y funde los que
    se parecen (ΔE < merge_delta) o casi no aparecen (< min_share de los píxeles; típicos del antialias).
    mask: píxeles válidos (los demás quedan con etiqueta 255: fuera de la zona o sin datos).
    Devuelve (labels uint8 (H, W), palette uint8 (n, 3), share float (n,)) ordenados de más a menos frecuente.
    """
    h, w, _ = rgb.shape
    lab = rgb_to_lab(rgb).reshape(-1, 3)
    rng = np.random.default_rng(seed)
    valid = np.ones(len(lab), bool) if mask is None else mask.reshape(-1)
    pool = np.flatnonzero(valid)
    if not len(pool):
        raise NothingFound("La zona elegida no tiene píxeles con datos.")
    idx = pool[rng.choice(len(pool), min(sample, len(pool)), replace=False)]
    k = int(colors) if colors else int(max_colors)
    k = max(2, min(k, 32))
    centers = _kmeans(lab[idx], k, seed=seed)
    if not colors:
        while len(centers) > 2:
            share = np.bincount(_assign(lab[idx], centers), minlength=len(centers)) / float(len(idx))
            d = np.sqrt(((centers[:, None] - centers[None]) ** 2).sum(2)) + np.eye(len(centers)) * 1e9
            i, j = np.unravel_index(d.argmin(), d.shape)
            small = share.argmin()
            if d[i, j] < merge_delta:
                keep, drop = (i, j) if share[i] >= share[j] else (j, i)
            elif share[small] < min_share:
                drop = small
                keep = d[small].argmin()
            else:
                break
            centers[keep] = (centers[keep] * share[keep] + centers[drop] * share[drop]) / max(
                share[keep] + share[drop], 1e-9)
            centers = np.delete(centers, drop, 0)
    labels = _assign(lab, centers).reshape(h, w)
    vmask = valid.reshape(h, w)
    if not colors:
        labels, centers = _drop_blends(np.where(vmask, labels, -1), lab.reshape(h, w, 3), centers, merge_delta)
    share = np.bincount(labels[vmask].ravel(), minlength=len(centers)) / float(vmask.sum())
    order = np.argsort(-share)
    remap = np.empty(len(order), np.int32)
    remap[order] = np.arange(len(order))
    labels = np.where(vmask, remap[np.clip(labels, 0, None)], 255).astype(np.uint8)
    palette = np.array([rgb.reshape(-1, 3)[labels.ravel() == i].mean(0) if (labels == i).any() else (0, 0, 0)
                        for i in range(len(order))]).round().astype(np.uint8)
    return labels, palette, share[order]


def _drop_blends(labels, lab, centers, delta):
    """Quita los colores «de mezcla» del antialias: una clase delgada cuyo color cae entre otras dos
    (p. ej. el halo azul claro alrededor de un río) se reparte entre ellas."""
    while len(centers) > 2:
        shape = class_shape(labels, len(centers))
        total = float((labels >= 0).sum())
        worst = None
        for c in range(len(centers)):
            area, thick = shape[c]
            if not area or area / total > 0.05 or thick > 3.0:
                continue
            for a in range(len(centers)):
                for b in range(a + 1, len(centers)):
                    if c in (a, b):
                        continue
                    ab = centers[b] - centers[a]
                    t = float(np.dot(centers[c] - centers[a], ab) / max(np.dot(ab, ab), 1e-9))
                    if not 0.08 < t < 0.92:
                        continue
                    dist = float(np.linalg.norm(centers[a] + t * ab - centers[c]))
                    if dist < delta and (worst is None or dist < worst[0]):
                        worst = (dist, c, a, b)
        if worst is None:
            break
        _, c, a, b = worst
        m = labels == c
        da = ((lab[m] - centers[a]) ** 2).sum(1)
        db = ((lab[m] - centers[b]) ** 2).sum(1)
        labels[m] = np.where(da <= db, a, b)
        keep = [i for i in range(len(centers)) if i != c]
        remap = np.zeros(len(centers), np.int32)
        remap[keep] = np.arange(len(keep))
        labels = np.where(labels >= 0, remap[np.clip(labels, 0, None)], labels)
        centers = centers[keep]
    return labels, centers


# ------------------------------------------------------------------ limpieza
def _box_sum(a, r):
    """Suma en ventana (2r+1)² con borde replicado (tabla integral)."""
    p = np.pad(a, r, mode="edge").astype(np.int32)
    s = np.zeros((p.shape[0] + 1, p.shape[1] + 1), np.int32)
    s[1:, 1:] = p.cumsum(0).cumsum(1)
    n = 2 * r + 1
    return s[n:, n:] - s[:-n, n:] - s[n:, :-n] + s[:-n, :-n]


def majority(labels, radius=1, iterations=1):
    """Filtro de moda: cada píxel toma la clase más frecuente de su vecindad (quita el grano del escaneo)."""
    if radius < 1:
        return labels
    n = int(labels.max()) + 1
    out = labels
    for _ in range(iterations):
        best = np.zeros(out.shape, np.int32)
        cls = out.copy()
        for c in range(n):
            cnt = _box_sum((out == c).astype(np.int32), radius)
            better = cnt > best
            best[better] = cnt[better]
            cls[better] = c
        out = cls.astype(labels.dtype)
    return out


def thin_strips(labels, classes):
    """Píxeles de las clases de área que forman tiras de 1-2 px (halos de antialias junto a un trazo): no
    sobreviven a una apertura morfológica 3×3."""
    out = np.zeros(labels.shape, bool)
    for c in classes:
        m = labels == c
        er = _box_sum(m.astype(np.int32), 1) == 9
        op = _box_sum(er.astype(np.int32), 1) > 0
        out |= m & ~op
    return out


def bridge(mask, other, r=4):
    """Une los cortes de un trazo donde otro color lo cruza (una carretera sobre una curva de nivel): añade los
    píxeles de ese otro elemento (nunca del papel) que quedan a menos de r píxeles del trazo; el esqueleto pasa
    por ahí y las ramitas que sobran se podan después (clean_network)."""
    dil = _box_sum(mask.astype(np.int32), r) > 0
    return mask | (dil & other)


def fill_under(labels, hide, n, max_iter=40, todo=None):
    """Rellena los píxeles de las clases `hide` (trazos) con la clase de área vecina más frecuente, para que los
    polígonos sigan por debajo de ríos, caminos o curvas (como en el mapa original). `todo`: además, estos
    píxeles (máscara)."""
    out = labels.copy()
    todo = np.isin(out, list(hide)) | (todo if todo is not None else False)
    keep = [c for c in range(n) if c not in hide]
    for _ in range(max_iter):
        if not todo.any():
            break
        best = np.zeros(out.shape, np.int32)
        cls = out.copy()
        for c in keep:
            cnt = _box_sum(((out == c) & ~todo).astype(np.int32), 1)
            better = todo & (cnt > best)
            best[better] = cnt[better]
            cls[better] = c
        done = todo & (best > 0)
        out[done] = cls[done]
        todo &= ~done
    return out


# ------------------------------------------------------------------ forma de cada clase
def class_shape(labels, n):
    """Por clase: (píxeles, grosor típico en px ≈ 2·área/perímetro)."""
    out = []
    for c in range(n):
        m = labels == c
        area = int(m.sum())
        if not area:
            out.append((0, 0.0))
            continue
        edge = (m[1:, :] != m[:-1, :]).sum() + (m[:, 1:] != m[:, :-1]).sum()
        edge += m[0, :].sum() + m[-1, :].sum() + m[:, 0].sum() + m[:, -1].sum()
        out.append((area, 2.0 * area / max(edge, 1)))
    return out


# ------------------------------------------------------------------ esqueleto y trazos
def skeleton(mask, max_iter=200):
    """Adelgazamiento Zhang-Suen (vectorizado) de una máscara booleana -> esqueleto de 1 píxel."""
    img = np.pad(mask.astype(np.uint8), 1)
    for _ in range(max_iter):
        changed = False
        for step in (0, 1):
            p2, p3, p4 = img[:-2, 1:-1], img[:-2, 2:], img[1:-1, 2:]
            p5, p6, p7 = img[2:, 2:], img[2:, 1:-1], img[2:, :-2]
            p8, p9 = img[1:-1, :-2], img[:-2, :-2]
            nb = [p2, p3, p4, p5, p6, p7, p8, p9]
            b = sum(x.astype(np.int32) for x in nb)
            seq = nb + [p2]
            a = sum(((seq[i] == 0) & (seq[i + 1] == 1)).astype(np.int32) for i in range(8))
            if step == 0:
                c1, c2 = p2 * p4 * p6, p4 * p6 * p8
            else:
                c1, c2 = p2 * p4 * p8, p2 * p6 * p8
            core = img[1:-1, 1:-1]
            rm = (core == 1) & (b >= 2) & (b <= 6) & (a == 1) & (c1 == 0) & (c2 == 0)
            if rm.any():
                core[rm] = 0
                changed = True
        if not changed:
            break
    return img[1:-1, 1:-1].astype(bool)


_NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


def trace_lines(skel, min_len=3):
    """Esqueleto -> lista de polilíneas [(fila, col), …] en coordenadas de píxel (centro).

    Se corta en extremos y cruces (nodos con ≠ 2 vecinos) para que la red quede conectada; los anillos
    cerrados (curvas de nivel) salen como una línea cerrada.
    """
    pts = set(zip(*np.nonzero(skel)))
    if not pts:
        return []

    def neigh(p):
        return [(p[0] + dy, p[1] + dx) for dy, dx in _NB if (p[0] + dy, p[1] + dx) in pts]

    # Vecinos sin «esquinas» redundantes: si hay vecino ortogonal que también toca al diagonal, ignora el diagonal.
    def links(p):
        ns = neigh(p)
        out = []
        for q in ns:
            if q[0] != p[0] and q[1] != p[1]:
                if (p[0], q[1]) in pts or (q[0], p[1]) in pts:
                    continue
            out.append(q)
        return out

    deg = {p: len(links(p)) for p in pts}
    nodes = {p for p, d in deg.items() if d != 2}
    used = set()
    lines = []

    def walk(a, b):
        line = [a, b]
        used.add((a, b))
        used.add((b, a))
        prev, cur = a, b
        while cur not in nodes:
            nxt = [q for q in links(cur) if q != prev and (cur, q) not in used]
            if not nxt:
                break
            prev, cur = cur, nxt[0]
            used.add((prev, cur))
            used.add((cur, prev))
            line.append(cur)
            if cur == line[0]:
                break
        return line

    for n in nodes:
        for q in links(n):
            if (n, q) not in used:
                lines.append(walk(n, q))
    # Anillos sin nodos (p. ej. una curva de nivel cerrada).
    for p in pts:
        if p in nodes:
            continue
        for q in links(p):
            if (p, q) not in used:
                nodes.add(p)
                lines.append(walk(p, q))
                nodes.discard(p)
    return clean_network(lines, min_len)


def clean_network(lines, min_len, spur=14):
    """Quita fragmentos sueltos cortos (< min_len) y ramitas (un extremo libre, < spur) y vuelve a unir las líneas
    que quedan continuas en un nodo (dos líneas que se tocan sin más), para no dejar cortes en los cruces."""
    from collections import defaultdict
    for _ in range(3):
        ends = defaultdict(int)
        for ln in lines:
            ends[ln[0]] += 1
            ends[ln[-1]] += 1
        keep = []
        for ln in lines:
            free = (ends[ln[0]] == 1) + (ends[ln[-1]] == 1) if ln[0] != ln[-1] else 0
            if free == 2 and len(ln) < min_len:
                continue
            if free == 1 and len(ln) < spur:
                continue
            keep.append(ln)
        changed = len(keep) != len(lines)
        lines = keep
        # unir en nodos de grado 2
        at = defaultdict(list)
        for i, ln in enumerate(lines):
            if ln[0] != ln[-1]:
                at[ln[0]].append(i)
                at[ln[-1]].append(i)
        dead = set()
        for node, ids in at.items():
            ids = [i for i in ids if i not in dead]
            if len(ids) != 2 or ids[0] == ids[1]:
                continue
            a, b = lines[ids[0]], lines[ids[1]]
            if a[-1] != node:
                a = a[::-1]
            if b[0] != node:
                b = b[::-1]
            lines[ids[0]] = a + b[1:]
            dead.add(ids[1])
            # actualizar el índice del otro extremo de b
            other = lines[ids[0]][-1]
            at[other] = [ids[0] if i == ids[1] else i for i in at[other]]
            changed = True
        lines = [ln for i, ln in enumerate(lines) if i not in dead]
        if not changed:
            break
    return [ln for ln in lines if len(ln) >= min(min_len, 3) and not (len(ln) < min_len and ln[0] != ln[-1] and
                                                                     False)]


# ------------------------------------------------------------------ utilidades
def hex_color(rgb):
    return "#%02x%02x%02x" % tuple(int(v) for v in rgb)


def color_name(rgb):
    """Nombre aproximado en español de un color (para etiquetar las clases y reconocer las partes de una carta)."""
    import colorsys
    r, g, b = [int(v) / 255.0 for v in rgb]
    h, sat, val = colorsys.rgb_to_hsv(r, g, b)
    h *= 360
    if sat < 0.18 or (val - min(r, g, b)) < 0.08:
        return "blanco" if val > 0.85 else "negro" if val < 0.42 else "gris"
    if h < 15 or h >= 345:
        return "rosa" if sat < 0.45 and val > 0.8 else "café" if val < 0.45 else "rojo"
    if h < 65:
        return "café" if val < 0.75 else "naranja" if h < 42 else "amarillo"
    if h < 170:
        return "verde"
    if h < 200:
        return "cian"
    if h < 260:
        return "azul"
    if h < 300:
        return "morado"
    return "rosa"


# ------------------------------------------------------------------ partes de una carta (convenciones INEGI)
# parte -> (colores que la representan, forma: "line", "poly" o None = según su grosor, nombre para mensajes)
FEATURES = {
    "curvas": (("café", "naranja", "amarillo"), "line", "curvas de nivel"),
    "rios": (("azul", "cian"), "line", "ríos y arroyos"),
    "cuerpos_agua": (("azul", "cian"), "poly", "cuerpos de agua"),
    "agua": (("azul", "cian"), None, "agua"),
    "vegetacion": (("verde",), "poly", "vegetación"),
    "urbano": (("rosa", "naranja", "gris", "rojo"), "poly", "zona urbana"),
    "caminos": (("rojo", "negro"), "line", "caminos y carreteras"),       # usa todos sus colores
    "limites": (("negro", "morado", "gris"), "line", "límites"),
}
ALL_COLORS = ("caminos",)   # partes que se dibujan con varios colores a la vez (carreteras rojas, terracerías negras)
COLOR_WORDS = ("café", "azul", "cian", "verde", "rosa", "naranja", "gris", "rojo", "negro", "morado", "amarillo",
               "blanco")


def _base(name):
    return name.rsplit(" ", 1)[0] if name.rsplit(" ", 1)[-1].isdigit() else name


def pick_classes(names, wanted, thick=None):
    """wanted: partes de FEATURES o colores («café», «café 2»). -> ({clase: forma o None}, [no encontrados]).
    Una parte toma su primer color presente, con todos sus tonos («café», «café 2»: curvas ordinarias y maestras).
    Si la parte es de líneas o de áreas (ríos frente a presas, ambos azules), prefiere los tonos con esa forma
    según `thick` (grosor típico en píxeles de cada clase)."""
    out, missing = {}, []
    for w in wanted:
        w = str(w).strip().lower()
        w = {"cafe": "café"}.get(w, w)
        if w in FEATURES:
            colors, kind, _label = FEATURES[w]
            hit = []
            for col in colors:
                hit = [i for i, nm in enumerate(names) if _base(nm) == col]
                if hit and kind and thick is not None:
                    fit = [i for i in hit if (thick[i] < 6.5) == (kind == "line")]
                    hit = fit or hit
                if hit and w not in ALL_COLORS:
                    break
                if w in ALL_COLORS:
                    for i in hit:
                        out[i] = kind
            if w in ALL_COLORS:
                hit = [i for i, nm in enumerate(names) if _base(nm) in colors]
            if not hit:
                missing.append(w)
            for i in hit:
                out[i] = kind
        else:
            hit = [i for i, nm in enumerate(names) if nm == w or (w in COLOR_WORDS and _base(nm) == w)]
            if not hit:
                missing.append(w)
            for i in hit:
                out[i] = None
    return out, missing


# ------------------------------------------------------------------ proceso completo (GDAL)
def _sieve_mask(mask, min_px):
    """Quita de una máscara las manchas de menos de min_px píxeles (píxeles sueltos del antialias)."""
    from osgeo import gdal
    ds = gdal.GetDriverByName("MEM").Create("", mask.shape[1], mask.shape[0], 1, gdal.GDT_Byte)
    band = ds.GetRasterBand(1)
    band.WriteArray(mask.astype(np.uint8))
    gdal.SieveFilter(band, band, band, int(min_px), 8)
    return band.ReadAsArray() > 0


class Cancelled(Exception):
    pass


class NothingFound(Exception):
    pass


def vectorize_file(path, temp, mode="auto", colors=None, radius=1, min_px=16, tol_px=1.0,
                   keep_background=False, classes_in=None, pal_colors=None, class_color=None,
                   progress=None, canceled=None, features=None):
    """Imagen (o ráster de clases) -> GeoPackage temporal con capas 'poligonos' y/o 'lineas' (campo clase)."""
    import numpy as np
    from osgeo import gdal, ogr, osr
    classes_in = classes_in or {}
    pal_colors = pal_colors or {}
    progress = progress or (lambda *a: None)
    canceled = canceled or (lambda: False)
    ds = gdal.Open(path)
    gt, wkt = ds.GetGeoTransform(), ds.GetProjection()
    nb = ds.RasterCount
    progress(5, "Leyendo la imagen")
    info = {}
    if nb == 1 and (classes_in or ds.GetRasterBand(1).DataType in (gdal.GDT_Byte, gdal.GDT_UInt16,
                                                                 gdal.GDT_Int16, gdal.GDT_Int32)) and \
            len(np.unique(ds.GetRasterBand(1).ReadAsArray()[::7, ::7])) <= 64:
        raw = ds.GetRasterBand(1).ReadAsArray()
        nod = ds.GetRasterBand(1).GetNoDataValue()
        values = [v for v in np.unique(raw) if nod is None or v != nod]
        labels = np.full(raw.shape, 255, np.uint8)
        for i, v in enumerate(values):
            labels[raw == v] = i
        names = [classes_in.get(int(v), str(int(v))) for v in values]
        hexes = [pal_colors.get(int(v)) or (class_color(names[i], i) if class_color else "#%06x" % (hash(names[i]) & 0xffffff)) for i, v in enumerate(values)]
        share = np.array([(labels == i).mean() for i in range(len(values))])
        info["classified"] = True
        background = None
    else:
        arr = np.dstack([ds.GetRasterBand(min(b, nb)).ReadAsArray() for b in (1, 2, 3)])
        vmask = None
        if nb >= 4 and ds.GetRasterBand(nb).GetColorInterpretation() == gdal.GCI_AlphaBand:
            vmask = ds.GetRasterBand(nb).ReadAsArray() > 0
        else:
            nod = ds.GetRasterBand(1).GetNoDataValue()
            if nod is not None:
                vmask = ~np.all(arr == nod, axis=2)
        if arr.dtype != np.uint8:
            lo, hi = np.percentile(arr[::5, ::5], (2, 98))
            arr = np.clip((arr - lo) * 255.0 / max(hi - lo, 1e-9), 0, 255).astype(np.uint8)
        progress(15, "Detectando los colores")
        labels, palette, share = quantize(arr, colors, mask=vmask)
        if canceled():
            raise Cancelled()
        hexes = [hex_color(p) for p in palette]
        names = [color_name(p) for p in palette]
        seen = {}
        for i, n in enumerate(names):
            seen[n] = seen.get(n, 0) + 1
            if seen[n] > 1:
                names[i] = "%s %d" % (n, seen[n])
        # Fondo = el color más abundante si es claro (papel) o si cubre la mayor parte.
        light = rgb_to_lab(palette[:1])[0][0] > 80
        background = 0 if (share[0] > 0.35 and (light or share[0] > 0.6)) else None
    progress(35, "Limpiando el ruido")
    if radius:
        valid = labels != 255
        before = labels
        labels = np.where(valid, majority(np.where(valid, labels, 0).astype(np.uint8), radius), 255)
        # Los trazos finos (curvas de ~2 px) se conservan tal cual: la moda los cortaría.
        after = class_shape(labels, len(names))
        for c, (_a, t) in enumerate(class_shape(before, len(names))):
            if 0 < t < 4.0 and after[c][1] < 6.5:
                labels[before == c] = c
    n = len(names)
    shape = class_shape(labels, n)
    pix = abs(gt[1])
    kinds = {}
    picked = None
    if features:
        picked, missing = pick_classes(names, features, [t for _a, t in shape])
        if missing:
            shown = ", ".join(nm for i, nm in enumerate(names) if i != background) or "solo el fondo"
            raise NothingFound("No encontré en la imagen el color de: %s. Colores que sí tiene: %s. Dime de qué "
                               "color es lo que quieres (p. ej. «vectoriza lo café 2»)." % (
                                   ", ".join(FEATURES[m][2] if m in FEATURES else m for m in missing), shown))
    for c in range(n):
        if not shape[c][0]:
            continue
        if picked is not None:
            if c not in picked:
                continue
        elif c == background and not keep_background:
            continue
        thin = shape[c][1] < 6.5 and not info.get("classified")
        want = picked.get(c) if picked else None
        if mode == "lines" or (mode == "auto" and (want == "line" or (want is None and thin))):
            kinds[c] = "line"
        elif mode in ("auto", "polygons"):
            kinds[c] = "poly"
    if not kinds:
        raise NothingFound("No encontré nada que vectorizar (solo el fondo). Prueba con más detalle o "
                        "con keep_background.")
    drv = gdal.GetDriverByName("GTiff")
    lpath = temp("clases.tif")
    lds = drv.Create(lpath, labels.shape[1], labels.shape[0], 1, gdal.GDT_Byte)
    lds.SetGeoTransform(gt)
    lds.SetProjection(wkt)
    lds.GetRasterBand(1).WriteArray(labels)
    lds.GetRasterBand(1).SetNoDataValue(255)
    band = lds.GetRasterBand(1)
    progress(45, "Quitando manchas pequeñas")
    gdal.SieveFilter(band, None, band, min_px, 8)
    labels = band.ReadAsArray()
    srs = osr.SpatialReference()
    if wkt:
        srs.ImportFromWkt(wkt)
    vpath = temp("vector.gpkg")
    vds = ogr.GetDriverByName("GPKG").CreateDataSource(vpath)
    out = {}
    polys = [c for c, k in kinds.items() if k == "poly"]
    if polys:
        progress(55, "Trazando polígonos")
        # Todo lo que no es área ni fondo (trazos, textos, colores no pedidos) se rellena con el área vecina, y
        # también los halos del antialias; luego se quitan otra vez las manchas pequeñas.
        over = [c for c in range(n) if c not in polys and c != background]
        strips = thin_strips(labels, polys)
        filled = fill_under(labels, set(over), n, todo=strips) if (over or strips.any()) else labels
        band.WriteArray(filled)
        gdal.SieveFilter(band, None, band, min_px * 4, 8)
        filled = band.ReadAsArray()
        mask = np.isin(filled, polys).astype(np.uint8)
        mds = gdal.GetDriverByName("MEM").Create("", labels.shape[1], labels.shape[0], 1, gdal.GDT_Byte)
        mds.GetRasterBand(1).WriteArray(mask)
        pl = vds.CreateLayer("poligonos", srs if wkt else None, ogr.wkbPolygon)
        pl.CreateField(ogr.FieldDefn("clase", ogr.OFTInteger))
        gdal.Polygonize(band, mds.GetRasterBand(1), pl, 0, ["8CONNECTED=8"])
        out["poligonos"] = pl.GetFeatureCount()
        band.WriteArray(labels)
    lines = [c for c, k in kinds.items() if k == "line"]
    if lines:
        ll = vds.CreateLayer("lineas", srs if wkt else None, ogr.wkbLineString)
        ll.CreateField(ogr.FieldDefn("clase", ogr.OFTInteger))
        total = 0
        for j, c in enumerate(lines):
            if canceled():
                raise Cancelled()
            progress(60 + 30.0 * j / len(lines), "Trazando líneas (%s)" % names[c])
            other = (labels != c) & (labels != 255)
            if background is not None:
                other &= labels != background
            sk = skeleton(bridge(_sieve_mask(labels == c, max(min_px, 30)), other))
            for ln in trace_lines(sk, max(3, int(min_px ** 0.5)) if not features else max(20, int(min_px ** 0.5))):
                g = ogr.Geometry(ogr.wkbLineString)
                for r, col in ln:
                    g.AddPoint_2D(gt[0] + (col + 0.5) * gt[1] + (r + 0.5) * gt[2],
                                  gt[3] + (col + 0.5) * gt[4] + (r + 0.5) * gt[5])
                g = g.SimplifyPreserveTopology(tol_px * pix)
                f = ogr.Feature(ll.GetLayerDefn())
                f.SetField("clase", int(c))
                f.SetGeometry(g)
                ll.CreateFeature(f)
                total += 1
        out["lineas"] = total
    vds = None
    return {"vpath": vpath, "names": names, "hexes": hexes, "share": share, "kinds": kinds,
            "out": out, "pix": pix, "classified": info.get("classified", False), "georef": bool(wkt)}
