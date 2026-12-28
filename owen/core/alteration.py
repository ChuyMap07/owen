"""Zonas de alteración de las cartas geológico-mineras del SGM: el rayado negro y delgado, con rótulos como «ARGI-OXID», que se dibuja encima de las unidades.

Sin QGIS: numpy y OGR. La carta no trae el contorno de esas zonas, sólo rayas sueltas. Por eso el borde es aproximado (celdas de `CELL` metros).
La receta (`strokes` + `parallel`) es la que se comprobó el 28-dic-2026 en 132 cartas 1:50 000; si cambia, hay que volver a medir `TERM` y `TESTED`.
El rótulo no interviene para encontrar la zona: una sin rótulo queda «sin rótulo (revisar)», porque un rayado parecido puede ser otra cosa.
"""

import math
import re
import unicodedata

CELL = 100.0                    # metros
MIN_KM2 = 0.3
MAX_INK, MAX_WIDTH = 0.35, 0.4  # rayas oscuras y delgadas (puntos de PDF)
LENGTH = (8.0, 400.0)
SPACING = (1.0, 16.0)           # separación entre rayas de un mismo rayado
ROWS = 4                        # rayas paralelas distintas que debe tener alrededor
NEAR_LABEL = 500.0              # metros del rótulo a su zona

# Uso opcional en `gold_targets`: un término que se suma al puntaje de `gold_sites` sin tocar sus pesos, con los puntos separados `GAP`. Se ajustó con 22
# cartas y se probó una sola vez en 212 que nadie había usado (`training/oro/INFORME.md`): esa muestra ya no sirve para confirmar otra receta. `big` cuenta sólo
# las zonas de 3 km² o más: las chicas suelen estar dibujadas alrededor de una mina, así que parte del acierto es reconocer minas ya conocidas.
REACH = 500.0                   # metros
GAP = 1000.0                    # metros entre visitas
TERM = {"weight": 0.744, "mean": 0.149, "spread": 0.314}
# with, without y big: % de los sitios en el 20 % mejor, media por carta. reached: sistemas alcanzados con 15 visitas; zero: cartas donde no alcanzó ninguno
TESTED = {"charts": 212, "with": 62, "without": 48, "big": 55, "reached": 312, "reached_without": 157, "zero": 68}

NO_LABEL = "sin rótulo (revisar)"
TYPES = (("ARGI", "argilización"), ("OXID", "oxidación"), ("SILI", "silicificación"), ("FILI", "fílica"), ("SERI", "sericitización"),
         ("PROP", "propilitización"), ("CLOR", "cloritización"), ("EPID", "epidotización"), ("PIRI", "piritización"), ("CAOL", "caolinización"),
         ("CARB", "carbonatación"), ("POTA", "potásica"), ("HEMA", "hematización"), ("SKAR", "skarn"))
_NAMES = dict(TYPES)


def types_in(word):
    """«ARGI-OXID» -> [«ARGI», «OXID»]. Vacío si alguna parte no es una abreviatura («CARBONERAS» o «PROP. PRIVADA» no lo son)."""
    plain = "".join(c for c in unicodedata.normalize("NFKD", str(word or "")) if not unicodedata.combining(c)).upper()
    parts = [p for p in re.split(r"[^A-Z]+", plain) if p]
    return parts if parts and all(p in _NAMES for p in parts) else []


def describe(codes):
    return ", ".join(_NAMES[c] for c, _n in TYPES if c in codes) or NO_LABEL


def strokes(drawings, frame, margin=15.0):
    """Rayas rectas sueltas (sin otra pegada a sus puntas) dentro del marco: matriz de (x0, y0, x1, y1) en puntos."""
    import numpy as np
    x0, y0, x1, y1 = frame[0] - margin, frame[1] - margin, frame[2] + margin, frame[3] + margin

    def joined(p, q):
        return abs(p.x - q.x) + abs(p.y - q.y) < 0.05
    out = []
    for d in drawings:
        ink = d.get("color")
        if d.get("type") != "s" or not ink or max(ink) > MAX_INK or (d.get("width") or 0) > MAX_WIDTH:
            continue
        items = d["items"]
        for i, it in enumerate(items):
            if it[0] != "l":
                continue
            a, b = it[1], it[2]
            if not LENGTH[0] <= math.hypot(b.x - a.x, b.y - a.y) <= LENGTH[1]:
                continue
            if min(a.x, b.x) <= x0 or max(a.x, b.x) >= x1 or min(a.y, b.y) <= y0 or max(a.y, b.y) >= y1:
                continue
            if i and items[i - 1][0] == "l" and joined(items[i - 1][2], a):
                continue
            if i + 1 < len(items) and items[i + 1][0] == "l" and joined(items[i + 1][1], b):
                continue
            out.append((a.x, a.y, b.x, b.y))
    return np.array(out, "float64").reshape(-1, 4)


def parallel(segs, canceled=None):
    """Las rayas que forman parte de un rayado: las que tienen `ROWS` o más paralelas a distinta separación."""
    import numpy as np
    if len(segs) < ROWS:
        return segs[:0]
    d = segs[:, 2:] - segs[:, :2]
    angle = np.degrees(np.arctan2(d[:, 1], d[:, 0])) % 180
    order = np.argsort(angle, kind="stable")
    segs, angle, length = segs[order], angle[order], np.hypot(*d[order].T)
    mid = (segs[:, :2] + segs[:, 2:]) / 2
    n = len(segs)
    round_angle = np.concatenate([angle - 180, angle, angle + 180])       # 179° y 1° son casi paralelas
    first, last = np.searchsorted(round_angle, angle - 4, "right"), np.searchsorted(round_angle, angle + 4, "left")
    keep = np.zeros(n, bool)
    for i in range(n):
        if canceled and i % 2000 == 0 and canceled():
            return None
        if last[i] - first[i] <= ROWS:
            continue
        near = np.arange(first[i], last[i]) % n
        c, s = math.cos(math.radians(angle[i])), math.sin(math.radians(angle[i]))
        vx, vy = mid[near, 0] - mid[i, 0], mid[near, 1] - mid[i, 1]
        off = vy * c - vx * s
        ok = (np.abs(off) > SPACING[0]) & (np.abs(off) < SPACING[1]) & (np.abs(vx * c + vy * s) < (length[near] + length[i]) / 2)
        keep[i] = len(np.unique(np.round(off[ok]))) >= ROWS
    return segs[keep]


def _close(mask, times=2):
    """Junta las rayas en una mancha: engorda y adelgaza `times` celdas."""
    import numpy as np

    def grow(m):
        out = m.copy()
        out[1:] |= m[:-1]
        out[:-1] |= m[1:]
        out[:, 1:] |= m[:, :-1]
        out[:, :-1] |= m[:, 1:]
        return out
    m = np.pad(mask, times + 1)
    for _ in range(times):
        m = grow(m)
    m = ~m
    for _ in range(times):
        m = grow(m)
    return ~m[times + 1:-times - 1, times + 1:-times - 1]


def zones(segs, T):
    """Rayas (puntos de PDF) -> polígonos OGR en el SRC de la carta. `T` pasa de puntos a metros."""
    import numpy as np
    from osgeo import gdal, ogr
    if not len(segs):
        return []
    dots = []
    for x0, y0, x1, y1 in segs:
        t = np.linspace(0, 1, max(2, int(math.hypot(x1 - x0, y1 - y0) / 2)))
        dots.append(np.c_[x0 + (x1 - x0) * t, y0 + (y1 - y0) * t])
    p = np.concatenate(dots)
    X, Y = T[0] * p[:, 0] + T[1] * p[:, 1] + T[2], T[3] * p[:, 0] + T[4] * p[:, 1] + T[5]
    left, top = math.floor(X.min() / CELL) * CELL, math.ceil(Y.max() / CELL) * CELL
    col, row = ((X - left) // CELL).astype(int), ((top - Y) // CELL).astype(int)
    mask = np.zeros((row.max() + 1, col.max() + 1), bool)
    mask[row, col] = True
    mask = _close(mask).astype("uint8")
    ds = gdal.GetDriverByName("MEM").Create("", mask.shape[1], mask.shape[0], 1, gdal.GDT_Byte)
    ds.SetGeoTransform((left, CELL, 0, top, 0, -CELL))
    band = ds.GetRasterBand(1)
    band.WriteRaster(0, 0, mask.shape[1], mask.shape[0], mask.tobytes())
    mem = ogr.GetDriverByName("Memory").CreateDataSource("z")
    lyr = mem.CreateLayer("z", None, ogr.wkbPolygon)
    gdal.Polygonize(band, band, lyr, -1, [])
    out = []
    for f in lyr:
        g = f.GetGeometryRef()
        if g.GetArea() < MIN_KM2 * 1e6 - 1:
            continue
        smooth = g.SimplifyPreserveTopology(CELL * 0.75)      # quita los escalones de las celdas
        out.append(smooth if smooth is not None and smooth.IsValid() and not smooth.IsEmpty() else g.Clone())
    return sorted(out, key=lambda g: -g.GetArea())


def extract(drawings, geo, words=(), canceled=None):
    """Zonas de alteración de la carta -> [(geometría OGR en el SRC de la carta, [«ARGI», …])]; None si se detuvo. `words`: (x0, y0, x1, y1, texto, …)."""
    from osgeo import ogr
    segs = parallel(strokes(drawings, geo["frame"]), canceled)
    if segs is None:
        return None
    T, clip, found = geo["T"], geo.get("clip"), []
    for g in zones(segs, T):
        if clip is not None:
            g = g.Intersection(clip)
        if g is not None and not g.IsEmpty() and g.GetArea() >= MIN_KM2 * 1e6 / 2:
            found.append((g, set()))
    x0, y0, x1, y1 = geo["frame"]
    for w in words:
        codes = types_in(w[4])
        x, y = (w[0] + w[2]) / 2, (w[1] + w[3]) / 2
        if not codes or not (x0 < x < x1 and y0 < y < y1):
            continue
        p = ogr.Geometry(ogr.wkbPoint)
        p.AddPoint_2D(T[0] * x + T[1] * y + T[2], T[3] * x + T[4] * y + T[5])
        far, near = min(((g.Distance(p), i) for i, (g, _s) in enumerate(found)), default=(None, 0))
        if far is not None and far <= NEAR_LABEL:
            found[near][1].update(codes)
    return [(g, [c for c, _n in TYPES if c in s]) for g, s in found]


def nearness(distance):
    """Cercanía a una zona de alteración, de 0 a 1. `distance` en metros."""
    import numpy as np
    return np.exp(-np.asarray(distance, "float64") / REACH)


def term(near):
    """Lo que se suma a `gold_sites.score`."""
    return TERM["weight"] * (near - TERM["mean"]) / TERM["spread"]


def write(ds, srs, found):
    """Capa `alteracion` del GeoPackage. `found`: [(geometría ya en el SRC de salida, códigos)]."""
    from osgeo import ogr
    lyr = ds.CreateLayer("alteracion", srs, ogr.wkbMultiPolygon)
    for name, kind in (("tipo", ogr.OFTString), ("rotulo", ogr.OFTString), ("area_km2", ogr.OFTReal), ("fuente", ogr.OFTString)):
        lyr.CreateField(ogr.FieldDefn(name, kind))
    for g, codes in found:
        g = ogr.ForceToMultiPolygon(g)
        f = ogr.Feature(lyr.GetLayerDefn())
        f.SetGeometry(g)
        f.SetField("tipo", describe(codes))
        f.SetField("rotulo", "-".join(codes))
        f.SetField("area_km2", round(g.GetArea() / 1e6, 3))
        f.SetField("fuente", "rayado de la carta (borde aproximado, ±%d m)" % CELL)
        lyr.CreateFeature(f)
    return lyr.GetFeatureCount()
