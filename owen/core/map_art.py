"""Dibujo artístico de mapas (2.74.0): relieve dramático, curvas iluminadas, plumilla, fantasía, cartel, bloques, crestas,
acuarela, boceto y papel. Sólo numpy, sin QGIS: recibe alturas o una imagen y devuelve otra imagen.

Las técnicas son las que John Nelson explica en su blog y las clásicas en que se apoya (Imhof, Tanaka, Lehmann, Raisz); el
código, los colores y las recetas son propios. `tools/map_art_tools.py` consigue el terreno y coloca el resultado.

Convenio: `z` es una matriz de alturas en metros con el norte arriba (NaN = sin dato), `cell` el tamaño del pixel en metros y
`mm` cuántos pixeles mide un milímetro de la hoja, para que los trazos salgan igual de gruesos a cualquier tamaño.
"""
import math

import numpy as np


# ------------------------------------------------------------------------------------------------------------ piezas
def rgb(color):
    """«#RRGGBB» → tres números de 0 a 1."""
    return np.array([int(color[i:i + 2], 16) for i in (1, 3, 5)], "float32") / 255.0


def ramp(t, colors, stops=None):
    """Imagen de colores para `t` (0 a 1) con los colores repartidos por igual o en `stops`."""
    c = np.array([rgb(x) for x in colors])
    at = np.linspace(0, 1, len(colors)) if stops is None else np.asarray(stops, "float32")
    t = np.clip(np.nan_to_num(t), 0, 1)
    return np.stack([np.interp(t, at, c[:, i]) for i in range(3)], -1).astype("float32")


def _box(a, r):
    """Promedio móvil horizontal de radio r; los bordes se repiten."""
    pad = np.pad(a, ((0, 0), (r + 1, r)), mode="edge").astype("float64")
    s = np.cumsum(pad, axis=1)
    return ((s[:, 2 * r + 1:] - s[:, :-2 * r - 1]) / (2 * r + 1)).astype("float32")


def blur(a, sigma):
    """Desenfoque casi gaussiano (tres promedios móviles). Acepta matrices o imágenes de color."""
    if a.ndim == 3:
        return np.stack([blur(a[..., i], sigma) for i in range(a.shape[2])], -1)
    r = int(round((math.sqrt(4 * sigma * sigma + 1) - 1) / 2))
    if r < 1:
        return a.astype("float32")
    out = a.astype("float32")
    for _ in range(3):
        out = _box(_box(out, r).T, r).T
    return out


def resize(a, shape):
    """Cambia de tamaño con interpolación bilineal."""
    h, w = a.shape[:2]
    y, x = np.linspace(0, h - 1, shape[0]), np.linspace(0, w - 1, shape[1])
    y0, x0 = np.clip(y.astype(int), 0, max(h - 2, 0)), np.clip(x.astype(int), 0, max(w - 2, 0))
    y1, x1 = np.minimum(y0 + 1, h - 1), np.minimum(x0 + 1, w - 1)
    fy, fx = (y - y0)[:, None], (x - x0)[None, :]
    if a.ndim == 3:
        fy, fx = fy[..., None], fx[..., None]
    top = a[y0][:, x0] * (1 - fx) + a[y0][:, x1] * fx
    low = a[y1][:, x0] * (1 - fx) + a[y1][:, x1] * fx
    return (top * (1 - fy) + low * fy).astype("float32")


def noise(shape, size, seed=0, octaves=3):
    """Manchas suaves de unos `size` pixeles, de 0 a 1 y con media 0.5."""
    rng = np.random.default_rng(seed)
    out, total = np.zeros(shape, "float32"), 0.0
    for o in range(octaves):
        s = max(size / 2 ** o, 1.0)
        g = rng.random((int(shape[0] / s) + 3, int(shape[1] / s) + 3)).astype("float32")
        weight = 0.5 ** o
        out += resize(blur(g, 1.0) if min(g.shape) > 4 else g, shape) * weight
        total += weight
    out = (out / total - out.mean() / total) / max(float(out.std()) / total, 1e-6)
    return np.clip(0.5 + out * 0.2, 0, 1)


def multiply(a, b):
    return a * b


def screen(a, b):
    return 1 - (1 - a) * (1 - b)


def overlay(a, b):
    return np.where(a < 0.5, 2 * a * b, 1 - 2 * (1 - a) * (1 - b))


def soft_light(a, b):
    """Luz suave: `b` aclara u oscurece `a` sin quemarlo."""
    g = np.where(a <= 0.25, ((16 * a - 12) * a + 4) * a, np.sqrt(np.clip(a, 0, 1)))
    return np.where(b <= 0.5, a - (1 - 2 * b) * a * (1 - a), a + (2 * b - 1) * (g - a))


def mix(a, b, t):
    """De `a` a `b` según `t` (número o matriz)."""
    t = np.asarray(t, "float32")
    if t.ndim == 2 and (np.ndim(a) == 3 or np.ndim(b) == 3 or np.ndim(b) == 1):
        t = t[..., None]
    return a + (b - a) * t


def grey(m):
    return np.repeat(m[..., None], 3, -1)


# ------------------------------------------------------------------------------------------------------------ terreno
def fill_gaps(z):
    """(alturas sin huecos, máscara de lo que sí tenía dato)."""
    ok = np.isfinite(z)
    if ok.all():
        return z.astype("float32"), ok
    if not ok.any():
        raise ValueError("sin datos")
    out = np.where(ok, z, 0).astype("float32")
    w = ok.astype("float32")
    done = ok.copy()
    s = 3.0
    while not done.all() and s < 4 * max(z.shape):
        a, b = blur(out * w, s), blur(w, s)
        new = ~done & (b > 1e-3)
        out[new] = a[new] / b[new]
        done |= new
        s *= 2
    out[~done] = float(np.nanmin(z))
    return out, ok


def gradient(z, cell):
    """(pendiente hacia el este, pendiente hacia el norte)."""
    gy, gx = np.gradient(z, cell)
    return gx.astype("float32"), -gy.astype("float32")


def exaggeration(z, cell, land=None, target=30.0):
    """Cuánto estirar las alturas para que las laderas fuertes se vean de unos `target` grados. Así se lee el relieve
    igual en un cerro que en todo un país."""
    gx, gy = gradient(z, cell)
    s = np.hypot(gx, gy)
    s = s[land] if land is not None and land.any() else s
    steep = float(np.percentile(s, 92)) if s.size else 0.0
    if steep < 1e-5:
        return 1.0
    return float(np.clip(math.tan(math.radians(target)) / steep, 0.4, 60.0))


def light(z, cell, azimuth=315.0, altitude=45.0, zf=1.0):
    """Sombreado de 0 (sombra) a 1 (luz de frente)."""
    gx, gy = gradient(z, cell)
    gx, gy = gx * zf, gy * zf
    az, al = math.radians(azimuth), math.radians(altitude)
    lx, ly, lz = math.sin(az) * math.cos(al), math.cos(az) * math.cos(al), math.sin(al)
    return np.clip((lz - gx * lx - gy * ly) / np.sqrt(1 + gx * gx + gy * gy), 0, 1).astype("float32")


def soft_shade(z, cell, zf=1.0):
    """Luz de seis direcciones, con más peso al noroeste."""
    out = 0.0
    for azimuth, w in ((315, .30), (270, .2), (0, .2), (225, .12), (45, .12), (135, .06)):
        out = out + w * light(z, cell, azimuth, 45, zf)
    return out


def cast_shadow(z, cell, azimuth=315.0, altitude=22.0, zf=1.0, reach=90):
    """Sombra que proyectan las montañas con el sol bajo: 0 a la luz, 1 en la sombra."""
    drop = math.tan(math.radians(altitude)) * cell / zf
    dx, dy = -math.sin(math.radians(azimuth)), math.cos(math.radians(azimuth))   # hacia dónde cae la sombra (y hacia abajo)
    top = z.copy()
    h, w = z.shape
    step = 1
    while step <= reach:                                    # cada vuelta duplica el alcance
        sx, sy = int(round(dx * step)), int(round(dy * step))
        moved = np.full_like(z, -1e9)
        far = math.hypot(sx, sy)
        ys, yd = (slice(0, h - sy), slice(sy, h)) if sy >= 0 else (slice(-sy, h), slice(0, h + sy))
        xs, xd = (slice(0, w - sx), slice(sx, w)) if sx >= 0 else (slice(-sx, w), slice(0, w + sx))
        if h > abs(sy) and w > abs(sx):
            moved[yd, xd] = top[ys, xs] - drop * far
        top = np.maximum(top, moved)
        step *= 2
    return blur(np.clip((top - z) / (drop * 4), 0, 1), 1.2)


def hollows(z, cell, zf, mm):
    """Fondos de valle oscuros y crestas claras: 0.5 es neutro."""
    out = 0.0
    for r, w in ((0.8, .3), (2.5, .4), (7.0, .3)):
        s = max(r * mm, 1.0)
        out = out + w * np.tanh((z - blur(z, s)) * zf / (s * cell) * 2.2)
    return np.clip(0.5 + 0.5 * out, 0, 1)


def levels(z, land):
    """Altura de 0 a 1 dentro de lo que se ve, sin que los extremos manden."""
    v = z[land] if land.any() else z
    low, high = np.percentile(v[::7] if v.size > 700 else v, (0.5, 99.7))
    return np.clip((z - low) / max(high - low, 1e-6), 0, 1)


def sea_mask(z, ok):
    """Mar: cero o menos. Un valle bajo el nivel del mar sin costa es raro; se acepta."""
    return ok & (z <= 0)


def nice_interval(span, classes=14):
    raw = max(float(span), 1e-6) / classes
    base = 10 ** math.floor(math.log10(raw))
    return next(base * k for k in (1, 2, 2.5, 5, 10) if raw <= base * k * 1.0001)


def _span(z, land):
    v = z[land] if land.any() else z
    return float(np.percentile(v, 0.5)), float(np.percentile(v, 99.8))


def _sea(z, sea, cell, mm, shallow, deep):
    """Mar con fondo: claro junto a la costa, oscuro mar adentro y con el relieve apenas insinuado."""
    d = np.where(sea, -z, 0)
    top = float(np.percentile(d[sea], 97)) if sea.any() else 1.0
    t = (d / max(top, 30.0)) ** 0.5
    near = blur((~sea).astype("float32"), 2.2 * mm)
    img = ramp(t - near * .25, (shallow, deep))
    floor = np.where(sea, np.minimum(z, -1), 0)
    zf = exaggeration(floor, cell, sea, 22) if sea.any() else 1
    return img * (0.72 + 0.42 * grey(light(blur(floor, 1.0), cell, 315, 45, zf))), near


# ------------------------------------------------------------------------------------------------------------ relieve
def dramatic(z, ok, cell, mm, colors, mist=True):
    """Relieve dramático: tintas de altura, luz cálida, sombras frías y proyectadas, bruma en los valles y filos marcados."""
    sea = sea_mask(z, ok)
    land = ok & ~sea
    zs = blur(z, 0.7)
    zf = exaggeration(np.where(sea, 0, zs), cell, land, 34)
    body = np.where(sea, 0, zs)
    t = levels(z, land)
    img = ramp(t, colors)
    img = soft_light(img, ramp(t, ("#3B1C4A", "#8C3B4A", "#E07A3F", "#FFE9B0")) * .45 + .30)
    main = light(body, cell, 315, 45, zf)
    img = overlay(img, grey(np.clip(0.5 + (main - math.sin(math.radians(45))) * 0.85, 0, 1)))
    around = soft_shade(body, cell, zf)
    img = multiply(img, ramp(np.clip((around - .25) / .6, 0, 1), ("#4A4668", "#B9AFC0", "#FFFFFF")))
    low = light(body, cell, 300, 20, zf * 1.2)
    img = soft_light(img, grey(np.clip(0.28 + low * .62, 0, 1)))
    img = soft_light(img, grey(np.clip(.12 + .8 * hollows(body, cell, zf, mm), 0, 1)))
    shade = cast_shadow(body, cell, 315, 24, zf, reach=int(14 * mm))
    img = mix(img, img * rgb("#4B4A78"), shade * .72)
    gx, gy = gradient(body, cell)
    slope = np.arctan(np.hypot(gx, gy) * zf)
    img = soft_light(img, ramp(slope / 1.0, ("#6A7FA0", "#808080", "#D9B36A")) * .6 + .2)
    edge = light(blur(slope, 0.8) * cell * 6, cell, 315, 45, 1.0)
    img = soft_light(img, grey(np.clip(.5 + (edge - .707) * 1.1, 0, 1)))
    if mist:
        fog = np.clip((.40 - t) / .40, 0, 1) ** 1.6 * np.clip(1 - slope / .45, 0, 1)
        fog = blur(fog, 1.4 * mm) * (.55 + .9 * (noise(z.shape, 16 * mm, 3) - .5))
        img = mix(img, rgb("#DDE6EE"), np.clip(fog, 0, 1) * .42)
    if sea.any():
        water, near = _sea(zs, sea, cell, mm, "#6FB3BF", "#12304A")
        a = blur(sea.astype("float32"), .5)
        img = mix(img, water, a)
        img = mix(img, rgb("#E9F5F1"), np.clip(near * 1.6 - .62, 0, 1) * a * .5)
    return np.clip(img * 1.06 - .015, 0, 1)


def poster(z, ok, cell, mm, colors, water="#5F9EA0"):
    """Cartel de parque nacional: pocos colores planos, luz y sombra recortadas y formas simplificadas."""
    sea = sea_mask(z, ok)
    land = ok & ~sea
    zs = blur(np.where(sea, 0, z), .55 * mm)
    zf = exaggeration(zs, cell, land, 34)
    t = levels(zs, land)
    n = len(colors)
    v = zs[land] if land.any() else zs
    cuts = np.quantile(v, np.linspace(0, 1, n + 1)[1:-1] ** 1.05)
    band = np.zeros(z.shape, "float32")
    for c in cuts:                                          # bordes suavizados de un pixel
        g = np.maximum(np.hypot(*np.gradient(zs)), 1e-6)
        band += np.clip((zs - c) / g + .5, 0, 1)
    base = ramp(band / (n - 1), colors)
    shine = blur(light(zs, cell, 315, 42, zf), .25 * mm)
    flat = math.sin(math.radians(42))

    def cut(level):                                         # 1 donde la luz pasa de `level`, con borde nítido
        g = np.maximum(np.hypot(*np.gradient(shine)), 1e-4)
        return np.clip((shine - level) / g + .5, 0, 1)
    img = mix(base * rgb("#4C4470"), base * rgb("#9A8FA8"), cut(flat - .30))
    img = mix(img, base, cut(flat - .10))
    img = mix(img, base + (rgb("#FFF3D0") - base) * .55, cut(flat + .17))
    if sea.any():
        near = blur((~sea).astype("float32"), 1.6 * mm)
        ring = rgb(water) + (1 - rgb(water)) * .35
        g = np.maximum(np.hypot(*np.gradient(near)), 1e-4)
        w = mix(np.broadcast_to(rgb(water), img.shape), ring, np.clip((near - .12) / g + .5, 0, 1))
        img = mix(img, w, blur(sea.astype("float32"), .6))
    return np.clip(img, 0, 1), t


def illuminated(z, ok, cell, mm, colors, classes=16):
    """Curvas iluminadas de Tanaka: cada curva es blanca hacia la luz y oscura hacia la sombra, y más gruesa cuanto más de
    frente la recibe. Parece una maqueta de capas. → (imagen, intervalo)"""
    sea = sea_mask(z, ok)
    land = ok & ~sea
    zs = blur(np.where(sea, 0, z), .5 * mm)
    low, high = _span(zs, land)
    step = nice_interval(high - low, classes)
    q = zs / step
    level = np.floor(q)
    first, last = math.floor(low / step), max(math.floor(high / step), math.floor(low / step) + 1)
    img = ramp((level - first) / (last - first), colors)
    gy, gx = np.gradient(q)
    g = np.maximum(np.hypot(gx, gy), 1e-5)
    # luz del noroeste: la ladera que mira hacia allá (sube hacia el sureste) queda clara
    facing = (gx + gy) / g / math.sqrt(2)
    near = np.round(q)
    d = np.abs(q - near) / g                                 # distancia a la curva, en pixeles
    width = (.10 + .42 * np.abs(facing)) * mm
    a = np.clip(width / 2 - d + .5, 0, 1) * land
    # donde la ladera es tan fuerte que las curvas se empalman, el trazo se aligera
    a *= np.clip(1.6 / np.maximum(g * width, 1.0), 0.25, 1)
    below = (q - near < 0) & (facing < 0)                    # el pie del escalón, del lado de la sombra
    fall = np.clip(1 - d / (1.1 * mm), 0, 1) ** 2 * below * np.abs(facing) * land
    img = img * (1 - .34 * fall[..., None])
    tone = np.clip(.5 + .5 * facing, 0, 1)
    ink = np.where((facing > 0)[..., None], mix(img, rgb("#FFFFFF"), .85 * tone + .1), img * rgb("#4A4552"))
    img = mix(img, ink, a)
    if sea.any():
        water, _near = _sea(z, sea, cell, mm, "#A9CDD6", "#4F8197")
        img = mix(img, water, blur(sea.astype("float32"), .6))
    return np.clip(img, 0, 1), step


def seafloor(z, ok, cell, mm, colors):
    """Fondo del mar como protagonista: relieve submarino iluminado y tierra apagada."""
    sea = sea_mask(z, ok)
    if not sea.any():
        raise ValueError("no hay mar")
    zs = blur(np.minimum(z, 0), .8)
    zf = exaggeration(zs, cell, sea, 36)
    t = levels(zs, sea)
    img = ramp(t, colors)
    img = overlay(img, grey(np.clip(.5 + (light(zs, cell, 315, 40, zf) - .64) * .95, 0, 1)))
    img = multiply(img, ramp(np.clip((soft_shade(zs, cell, zf) - .25) / .6, 0, 1), ("#5B6C8C", "#C6D3DC", "#FFFFFF")))
    img = soft_light(img, grey(np.clip(.15 + .75 * hollows(zs, cell, zf, mm), 0, 1)))
    shade = cast_shadow(zs, cell, 315, 24, zf, int(10 * mm))
    img = mix(img, img * rgb("#2B3F66"), shade * .6)
    img = mix(img, rgb("#0B2A45"), (1 - t) ** 1.7 * .5)     # el agua se come la luz con la profundidad
    land = blur((~sea).astype("float32"), .5)
    dry = np.where(sea, 0, z)
    ground = ramp(light(blur(dry, .8), cell, 315, 45, exaggeration(dry, cell, ~sea, 26)), ("#16181B", "#2C2F33", "#4A4E52"))
    halo = np.clip(blur((~sea).astype("float32"), 1.5 * mm) * 1.7, 0, 1)
    img = mix(img, rgb("#BFEDE6"), halo * .32)
    return np.clip(mix(img, ground, land), 0, 1)


def oblique(img, z, factor):
    """Relieve en oblicuo: cada punto sube en la hoja según su altura (`factor` = pixeles por metro) y las montañas tapan lo
    que tienen detrás, como en los panoramas. El mapa sigue siendo plano: el este y el oeste no se mueven."""
    h, w = z.shape
    rows = np.arange(h, dtype="float32")[:, None]
    where = rows - np.maximum(z, 0) * factor
    front = np.minimum.accumulate(where[::-1], axis=0)[::-1]        # lo más alto que tapa todo lo que está al frente
    out = np.empty_like(img)
    want = np.arange(h, dtype="float32")
    for c in range(w):
        col = front[:, c]
        i = np.clip(np.searchsorted(col, want, side="right") - 1, 0, h - 1)
        j = np.minimum(i + 1, h - 1)
        gap = col[j] - col[i]
        f = np.where(gap > 1e-4, (want - col[i]) / np.where(gap > 1e-4, gap, 1), 0)
        f = np.clip(np.where(gap > 3, 0, f), 0, 1)[:, None]
        out[:, c] = img[i, c] * (1 - f) + img[j, c] * f
    return out


# ------------------------------------------------------------------------------------------------------------ trazos
def hachures(z, ok, cell, mm, seed=1):
    """Trazos que bajan por la ladera, en hileras entre curvas, más gruesos donde es más fuerte o da la sombra.
    → [(puntos, grueso en pixeles)] con puntos (n, 2) en columna, fila."""
    sea = sea_mask(z, ok)
    land = ok & ~sea
    zs = blur(np.where(sea, 0, z), 1.25 * mm)
    low, high = _span(zs, land)
    zf = exaggeration(zs, cell, land, 35)
    gy, gx = np.gradient(zs)
    g = np.maximum(np.hypot(gx, gy), 1e-6)
    steep = np.clip(np.arctan(g / cell * zf) / math.radians(40), 0, 1.2)
    # hileras: curvas separadas para que una ladera fuerte tenga trazos de unos 1.6 mm
    strong = float(np.percentile(g[land], 80)) if land.any() else 1.0
    step = max(strong * 1.7 * mm, (high - low) / 60.0, 1e-3)
    q = zs / step
    lev = np.floor(q)
    line = np.zeros(z.shape, bool)
    line[:-1] |= lev[:-1] != lev[1:]
    line[:, :-1] |= lev[:, :-1] != lev[:, 1:]
    line &= land & (steep > .22)
    r, c = np.nonzero(line)
    if not len(r):
        return []
    # un trazo por casilla: a lo largo de la curva quedan parejos
    rng = np.random.default_rng(seed)
    order = rng.permutation(len(r))
    r, c = r[order], c[order]
    s = max(.58 * mm, 1.5)
    key = (r / s).astype(int) * (int(z.shape[1] / s) + 2) + (c / s).astype(int)
    _u, first = np.unique(key, return_index=True)
    r, c = r[first].astype("float32"), c[first].astype("float32")
    y, x = r.copy(), c.copy()
    y0, x0 = r.astype(int), c.astype(int)
    start = zs[y0, x0]
    lit = (gx + gy)[y0, x0] / g[y0, x0] / math.sqrt(2)       # 1 = mira a la luz
    wide = (.06 + .19 * steep[y0, x0] ** 1.5) * (1 - .62 * np.clip(lit, -.5, 1)) * mm
    pieces = 7
    stride = 2.6 * mm / pieces
    path = np.empty((len(r), pieces + 1, 2), "float32")
    path[:, 0] = np.stack([x, y], -1)
    alive = np.ones(len(r), bool)
    count = np.ones(len(r), int)
    for i in range(1, pieces + 1):
        yi, xi = np.clip(y.round().astype(int), 0, z.shape[0] - 1), np.clip(x.round().astype(int), 0, z.shape[1] - 1)
        alive &= (start - zs[yi, xi] < step * .92) & land[yi, xi]
        x = np.where(alive, x - gx[yi, xi] / g[yi, xi] * stride, x)
        y = np.where(alive, y - gy[yi, xi] / g[yi, xi] * stride, y)
        path[:, i] = np.stack([x, y], -1)
        count += alive
    return [(path[i, :count[i]], float(wide[i])) for i in range(len(r)) if count[i] >= 3]


def stipple(z, ok, cell, mm, seed=2):
    """Puntos de tinta para las partes suaves en sombra y las cañadas. → [(columna, fila, radio)]"""
    sea = sea_mask(z, ok)
    zs = blur(np.where(sea, 0, z), .8 * mm)
    zf = exaggeration(zs, cell, ok & ~sea, 35)
    dark = np.clip(.78 - soft_shade(zs, cell, zf), 0, .5) * 1.4 * (ok & ~sea)
    rng = np.random.default_rng(seed)
    n = int(z.size / (mm * mm) * 6)
    r, c = rng.integers(0, z.shape[0], n), rng.integers(0, z.shape[1], n)
    keep = rng.random(n) < dark[r, c]
    return [(float(x), float(y), .07 * mm) for x, y in zip(c[keep], r[keep])]


def peaks(z, ok, cell, mm, size=11.0):
    """Dónde dibujar montañas: [(columna, fila de la base, alto en pixeles, 'monte'|'loma')], del fondo al frente.

    Primero las cumbres que más sobresalen, grandes y con aire alrededor; luego lomas donde el terreno es quebrado."""
    sea = sea_mask(z, ok)
    land = ok & ~sea
    body = np.where(sea, 0, z)
    zs = blur(body, .8 * mm)
    rise = zs - blur(body, 7 * mm)                          # cuánto sobresale de su alrededor
    spread = np.sqrt(np.maximum(blur(zs * zs, 4 * mm) - blur(zs, 4 * mm) ** 2, 0))
    if not land.any():
        return []
    top = float(np.percentile(rise[land], 99.6))
    broken = float(np.percentile(spread[land], 97))
    if top <= 0 or broken <= 0:
        return []
    f = max(int(mm * .7), 1)
    up, rough, dry = np.clip(rise / top, 0, 1)[::f, ::f], np.clip(spread / broken, 0, 1)[::f, ::f], land[::f, ::f]
    taken = ~dry
    out = []

    def place(score, least, tall_of, kind, wide, deep, most):
        order = np.argsort(np.where(dry, score, -1), axis=None)[::-1]
        for r, c in zip(*np.unravel_index(order[:200000], score.shape)):
            v = float(score[r, c])
            if v < least or len(out) >= most:
                break
            if taken[r, c]:
                continue
            tall = tall_of(v) * mm
            out.append((float(c * f), float(r * f + tall * .30), tall, kind))
            y0, y1 = int(max(r - tall * deep / f, 0)), int(r + tall * deep / f) + 1
            x0, x1 = int(max(c - tall * wide / f, 0)), int(c + tall * wide / f) + 1
            taken[y0:y1, x0:x1] = True
    place(up * (.35 + .65 * rough), .20, lambda v: size * (.30 + .70 * min(v, 1) ** .8), "monte", 1.15, .62, 420)
    place(rough, .42, lambda v: size * (.18 + .13 * v), "loma", 2.8, 1.5, 700)
    out.sort(key=lambda p: p[1])
    return out


def ridgelines(z, ok, cell, mm, gap=2.4, tall=9.0):
    """Perfiles apilados de norte a sur. → [(fila base, alturas en pixeles por columna)]"""
    zs = blur(z, .3 * mm)
    v = zs[ok]
    low, high = np.percentile(v, (.5, 99.9))
    if high <= low:
        raise ValueError("plano")
    n = max(int(z.shape[0] / (gap * mm)), 4)
    out = []
    for i in range(n):
        r = int((i + .5) * z.shape[0] / n)
        band = zs[max(r - int(mm), 0):r + int(mm) + 1]
        h = np.clip((band.mean(0) - low) / (high - low), 0, 1.2) * tall * mm
        out.append((r, np.where(ok[r], h, np.nan)))
    return out


# ------------------------------------------------------------------------------------------------------------ filtros
def wobble(img, mm, amount=.6, size=7.0, seed=4):
    """Mueve los bordes un poco, como hechos a mano."""
    h, w = img.shape[:2]
    dy = (noise((h, w), size * mm, seed) - .5) * 5 * amount * mm + (noise((h, w), 1.6 * mm, seed + 1) - .5) * 1.6 * amount * mm
    dx = (noise((h, w), size * mm, seed + 2) - .5) * 5 * amount * mm + (noise((h, w), 1.6 * mm, seed + 3) - .5) * 1.6 * amount * mm
    r = np.clip(np.arange(h)[:, None] + dy, 0, h - 1).round().astype(int)
    c = np.clip(np.arange(w)[None, :] + dx, 0, w - 1).round().astype(int)
    return img[r, c]


def borders(img):
    """Fuerza de los cambios de color (0 a 1)."""
    out = 0
    for i in range(3):
        gy, gx = np.gradient(img[..., i])
        out = np.maximum(out, np.hypot(gx, gy))
    return np.clip(out * 4, 0, 1)


def paper_grain(shape, mm, seed=11):
    """Grano de papel: 0.5 es liso."""
    fine = np.random.default_rng(seed).random(shape).astype("float32")
    tooth = blur(fine, max(.09 * mm, .6))
    tooth = (tooth - tooth.mean()) / max(float(tooth.std()), 1e-6)
    return np.clip(.5 + .16 * tooth + .22 * (noise(shape, 5 * mm, seed + 1) - .5), 0, 1)


def watercolor(img, alpha, mm, paper="#FBF8F0"):
    """Acuarela: el pigmento se junta en las orillas, se aclara en manchas y deja ver el grano y el blanco del papel."""
    both = wobble(np.dstack([img, alpha]), mm, .55)
    img, alpha = both[..., :3], both[..., 3]
    shape = alpha.shape
    edge = np.maximum(borders(blur(img, .5)), np.clip(np.hypot(*np.gradient(blur(alpha, .5))) * 4, 0, 1))
    inner = blur(edge, .95 * mm)
    inner = inner / max(float(np.percentile(inner, 99)), 1e-6)
    wash = noise(shape, 20 * mm, 21, 4)
    bloom = noise(shape, 6 * mm, 25, 3)
    density = .74 + .85 * (wash - .5) + .45 * (bloom - .5) + .50 * np.clip(inner, 0, 1)
    rim = np.abs(bloom - .56)                               # orillas de secado dentro de la mancha
    density += .16 * np.clip(1 - rim / .02, 0, 1)
    density += .55 * (paper_grain(shape, mm) - .5)
    density = np.clip(density, .18, 1.75)[..., None]
    # el pigmento se resta de la luz: más capas, más oscuro y más saturado
    body = np.clip(img, .02, 1) ** density
    gap = np.clip(blur(edge, .14 * mm) * 2.4 - .25, 0, 1)   # hilo de papel entre dos colores
    cover = np.clip(alpha, 0, 1) * (1 - .82 * gap)
    page = rgb(paper) * (.965 + .07 * (paper_grain(shape, mm, 31) - .5))[..., None]
    return np.clip(mix(page, body * page, cover), 0, 1)


def pencil(img, alpha, mm, paper="#FAF7EF", angle=-38.0):
    """Lápiz de color: rayado a mano con dos direcciones, corrido un poco del contorno."""
    both = wobble(np.dstack([img, alpha]), mm, .5, seed=14)
    img, alpha = both[..., :3], both[..., 3]
    shape = alpha.shape

    def strokes(deg, seed, pitch):
        a = math.radians(deg)
        y, x = np.mgrid[0:shape[0], 0:shape[1]].astype("float32")
        bend = (noise(shape, 14 * mm, seed) - .5) * 5 * mm
        across = -x * math.sin(a) + y * math.cos(a) + bend
        along = x * math.cos(a) + y * math.sin(a)
        lane = np.floor(across / pitch)
        rnd = np.random.default_rng(seed).random(4096).astype("float32")
        weight = rnd[(lane.astype(int) * 37) % 4096]
        breaks = rnd[((along / (13 * mm) + weight * 9).astype(int) * 91 + lane.astype(int) * 53) % 4096]
        wave = .5 + .5 * np.cos((across / pitch - lane - .5) * 2 * math.pi)
        return wave * (.45 + .55 * weight) * (.55 + .45 * breaks)
    hatch = np.maximum(strokes(angle, 41, .62 * mm), .75 * strokes(angle + 14, 47, .85 * mm))
    grain = paper_grain(shape, mm, 51)
    dark = 1 - img.mean(-1)
    press = np.clip(hatch * 1.25 + .55 * dark - .12 + (grain - .5) * 1.3, 0, 1)
    edge = blur(np.maximum(borders(blur(img, .5)), np.clip(np.hypot(*np.gradient(blur(alpha, .5))) * 4, 0, 1)), .22 * mm)
    press = np.clip(press + edge * .8, 0, 1) * np.clip(alpha, 0, 1)
    page = np.broadcast_to(rgb(paper), img.shape) * (.975 + .05 * (grain - .5))[..., None]
    deep = np.clip(img, .03, 1) ** 1.35
    return np.clip(mix(page, deep, press * .92), 0, 1)


def bricks(img, alpha, mm, size=3.0, height=None):
    """Mapa armado con bloques de juguete. `height` (niveles enteros) da escalones con sombra."""
    n = max(int(round(size * mm)), 6)
    h, w = alpha.shape
    rows, cols = int(math.ceil(h / n)), int(math.ceil(w / n))

    def cells(a):
        pad = [(0, rows * n - h), (0, cols * n - w)] + [(0, 0)] * (a.ndim - 2)
        p = np.pad(a, pad, mode="edge")
        return p.reshape((rows, n, cols, n) + a.shape[2:]).mean((1, 3))
    a = cells(alpha)
    c = cells(img * alpha[..., None]) / np.maximum(a, 1e-6)[..., None]
    solid = a > .5
    c = np.clip(np.round(c * 14) / 14, 0, 1)                # plástico: pocos tonos
    rng = np.random.default_rng(5)
    c = np.clip(c * (1 + (rng.random((rows, cols, 1)) - .5) * .07), 0, 1)
    y, x = np.mgrid[0:n, 0:n].astype("float32")
    y, x = (y + .5) / n - .5, (x + .5) / n - .5
    r = np.hypot(x, y)
    soft = 1.2 / n
    stud = np.clip((.31 - r) / soft + .5, 0, 1)
    tile = np.ones((n, n), "float32")
    tile -= .30 * np.clip((np.maximum(x, y) - (.5 - 1.6 / n)) * n, 0, 1)       # junta entre bloques
    tile += .22 * np.clip((-np.minimum(x, y) - (.5 - 1.6 / n)) * n, 0, 1)
    fall = np.clip((.36 - np.hypot(x - .07, y - .07)) / (3 * soft) + .5, 0, 1) * (1 - stud)
    tile -= .30 * fall
    rim = np.clip(1 - np.abs(r - .29) / .045, 0, 1) * stud
    tile += rim * np.clip(-(x + y) / np.maximum(r, 1e-3) / 1.414, -1, 1) * .28
    tile += stud * .05
    big = np.repeat(np.repeat(c, n, 0), n, 1) * np.tile(tile, (rows, cols))[..., None]
    if height is not None:
        lv = np.round(cells(height.astype("float32")))
        step = np.maximum(np.pad(lv, ((1, 0), (0, 0)), mode="edge")[:-1] - lv, np.pad(lv, ((0, 0), (1, 0)), mode="edge")[:, :-1] - lv)
        diag = np.pad(lv, ((1, 0), (1, 0)), mode="edge")[:-1, :-1] - lv
        up, left = np.pad(lv, ((1, 0), (0, 0)), mode="edge")[:-1] - lv, np.pad(lv, ((0, 0), (1, 0)), mode="edge")[:, :-1] - lv
        ty, tx = (np.arange(rows * n) % n) / n, (np.arange(cols * n) % n) / n
        grow = lambda m: np.repeat(np.repeat(np.clip(m, 0, 3), n, 0), n, 1)  # noqa: E731
        sh = np.maximum(np.clip(1 - ty[:, None] / (.22 * np.maximum(grow(up), .01)), 0, 1) * (grow(up) > 0),
                        np.clip(1 - tx[None, :] / (.22 * np.maximum(grow(left), .01)), 0, 1) * (grow(left) > 0))
        corner = (grow(diag) > 0) & (np.maximum(ty[:, None], tx[None, :]) < .22)
        big = big * (1 - .42 * np.maximum(sh, corner * .6))[..., None]
        big = big * (1 + .02 * np.repeat(np.repeat(np.clip(-step, 0, 2), n, 0), n, 1))[..., None]
    out = np.dstack([big, np.repeat(np.repeat(solid, n, 0), n, 1).astype("float32")])
    return np.clip(out[:h, :w], 0, 1)


def duller(img, dark=False):
    """Lo de alrededor, en gris y con menos contraste."""
    g = grey(img @ np.array([.3, .59, .11], "float32"))
    return np.clip(g * .55 + (.05 if dark else .42), 0, 1)


# ------------------------------------------------------------------------------------------------------------ hoja
def sheet(shape, mm, kind, seed=61):
    """Papel para poner encima de toda la hoja: imagen con transparencia (negro = sombra, blanco = luz).

    `kind`: papel (grano y manchas), doblado (pliegues en tres por dos), arrugado, vineta (orillas oscuras) o gastado."""
    h, w = shape
    s = np.zeros(shape, "float32")                          # negativo oscurece, positivo aclara
    y, x = np.linspace(-1, 1, h, dtype="float32")[:, None], np.linspace(-1, 1, w, dtype="float32")[None, :]
    if kind in ("papel", "doblado", "arrugado", "gastado"):
        s += (paper_grain(shape, mm, seed) - .5) * .17 + (noise(shape, 38 * mm, seed + 3, 4) - .5) * .16
    if kind in ("doblado", "gastado"):
        for axis, parts in ((1, 4 if w > h else 2), (0, 2 if w > h else 4)):
            size = shape[axis]
            pos = np.arange(size, dtype="float32")
            for i in range(1, parts):
                bend = (noise((shape[1 - axis], 1), 40 * mm, seed + 7 + i + 10 * axis)[:, 0] - .5) * 1.2 * mm
                d = pos[None, :] - size * i / parts - bend[:, None]
                side = 1 if (i + axis) % 2 else -1
                fold = side * np.sign(d) * np.exp(-np.abs(d) / (7 * mm)) * .10
                crack = np.exp(-(d / (.22 * mm)) ** 2)
                worn = noise((shape[1 - axis], size), 2.2 * mm, seed + 20 + i + 10 * axis, 2)
                fold = fold + crack * (.10 + .55 * np.clip(worn - .45, 0, 1) * 2)
                s += fold if axis == 1 else fold.T
    if kind in ("arrugado", "gastado"):                     # caras planas de una hoja que se hizo bola
        rng = np.random.default_rng(seed + 40)
        n = 110 if kind == "arrugado" else 45
        q = 4
        gy, gx = np.mgrid[0:h:q, 0:w:q].astype("float32")
        px, py = rng.random(n) * w, rng.random(n) * h
        tilt = rng.normal(0, 1, (n, 2))
        tall = rng.random(n) * 30 * mm
        best = np.full(gy.shape, -1e9, "float32")
        for i in range(n):                                  # techo de muchos planos: aristas rectas y largas
            plane = tall[i] * .25 + ((gx - px[i]) * tilt[i, 0] + (gy - py[i]) * tilt[i, 1]) * .16 - np.hypot(gx - px[i], gy - py[i]) * .32
            best = np.maximum(best, plane)
        by, bx = np.gradient(blur(best, .4 * mm / q), q)
        face = np.clip(-(bx + by) * .9, -1, 1)
        s += resize(face, shape) * (.17 if kind == "arrugado" else .08)
    if kind in ("vineta", "gastado"):
        r = np.sqrt((np.abs(x) ** 2.6 + np.abs(y) ** 2.6) / 2)
        s -= np.clip((r - .55) / .55, 0, 1) ** 1.7 * (.55 if kind == "vineta" else .30)
    warm = rgb("#3A2A18")
    out = np.zeros(shape + (4,), "float32")
    out[..., :3] = np.where((s < 0)[..., None], warm, 1.0)
    out[..., 3] = np.clip(np.abs(s), 0, .8)
    return out


def to_bytes(img, alpha=None):
    """Imagen de 0 a 1 → bytes RGBA."""
    if img.shape[-1] == 4 and alpha is None:
        img, alpha = img[..., :3], img[..., 3]
    out = np.empty(img.shape[:2] + (4,), "uint8")
    out[..., :3] = np.clip(img * 255 + .5, 0, 255)
    out[..., 3] = 255 if alpha is None else np.clip(alpha * 255 + .5, 0, 255)
    return out
