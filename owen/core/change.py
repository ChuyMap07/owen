"""Cambios entre fechas: elegir imágenes comparables, clasificar el cambio, marcar lo dudoso y medir la exactitud.

Sin QGIS: sólo Python y numpy. Las imágenes son Sentinel-2 L2A en COG (AWS, sin cuenta). Ideas que siguen todas las funciones:
- comparar la misma época del año y la misma calidad de imagen;
- lo que tapan las nubes no es «sin cambio», es «no se sabe»;
- un cambio pequeño, delgado o cerca del límite se marca como dudoso para revisarlo a la vista;
- la exactitud se estima con puntos revisados y pesos por superficie (Olofsson et al., 2014).
"""

import calendar
import json
import math
import re
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from .text import normalize

STAC = "https://earth-search.aws.element84.com/v1/search"
BUCKET = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/"
FIRST = date(2017, 1, 1)
BANDS = {"blue": "B02", "green": "B03", "red": "B04", "nir": "B08", "swir": "B11", "scl": "SCL"}
MONTHS = {m: i for i, names in enumerate((
    "enero ene january jan janeiro janvier", "febrero feb february fevereiro fevrier", "marzo mar march marco mars",
    "abril abr april apr avril", "mayo may maio mai", "junio jun june junho juin", "julio jul july julho juillet",
    "agosto ago august aug aout", "septiembre setiembre sep sept september setembro septembre", "octubre oct october outubro octobre",
    "noviembre nov november novembro novembre", "diciembre dic december dec dezembro decembre"), 1) for m in names.split()}

# Clases del mapa de cambio: (nombre, color, tema)
CLASSES = {
    1: ("Vegetación perdida", "#c0392b", "vegetacion"),
    2: ("Vegetación con menos vigor", "#f2a65a", "vegetacion"),
    3: ("Vegetación nueva o con más vigor", "#2e9e5b", "vegetacion"),
    4: ("Agua nueva", "#1f78d1", "agua"),
    5: ("Agua que se retiró", "#8c6bb1", "agua"),
    6: ("Suelo desnudo o construcción nueva", "#e6007e", "construccion"),
    7: ("Sin cambio", "#00000000", ""),
}
DOUBTS = {
    1: ("Nubes, sombras o sin dato: no se sabe", "#9e9e9e"),
    2: ("Cambio cerca del límite", "#ffd23f"),
    3: ("Mancha pequeña o delgada", "#ff7f0e"),
    4: ("Junto a una nube", "#c5b0d5"),
}


class ChangeError(Exception):
    pass


# --------------------------------------------------------------------------- fechas

def window(text, today=None):
    """(inicio, fin, 'anio'|'mes'|'dia') de «2019», «2020-01», «enero de 2020» o «2020-03-15»."""
    today = today or date.today()
    n = normalize(str(text))
    try:
        m = re.search(r"((?:19|20)\d\d)[-/](\d{1,2})[-/](\d{1,2})", n)
        if m:
            day = date(*map(int, m.groups()))
            a, b, kind = day - timedelta(days=20), day + timedelta(days=20), "dia"
        else:
            m = re.search(r"((?:19|20)\d\d)[-/](\d{1,2})\b", n)
            word = re.search(r"\b(%s)\b(?: de| del| of)?\s*((?:19|20)\d\d)" % "|".join(sorted(MONTHS, key=len, reverse=True)), n)
            if m or word:
                y, mo = (int(m[1]), int(m[2])) if m else (int(word[2]), MONTHS[word[1]])
                a, b, kind = date(y, mo, 1), date(y, mo, calendar.monthrange(y, mo)[1]), "mes"
            else:
                m = re.search(r"\b((?:19|20)\d\d)\b", n)
                if not m:
                    raise ValueError
                a, b, kind = date(int(m[1]), 1, 1), date(int(m[1]), 12, 31), "anio"
    except ValueError:
        raise ChangeError("No entiendo la fecha «%s». Usa un año, un mes o un día: 2019, 2019-03 o 2019-03-15." % text)
    if b < FIRST:
        raise ChangeError("Sentinel-2 tiene imágenes desde 2017. Para %s usa Landsat." % text)
    if a > today:
        raise ChangeError("La fecha «%s» todavía no llega." % text)
    return max(a, FIRST), min(b, today), kind


def dates_in(text):
    """Las fechas que trae una frase, en orden: ['2019', '2024'] o ['2020-01', '2024-01']."""
    n, out = normalize(text), []
    pattern = r"(?:19|20)\d\d[-/]\d{1,2}(?:[-/]\d{1,2})?|\b(?:%s)\b(?: de| del| of)? ?(?:19|20)\d\d|\b(?:19|20)\d\d\b" % "|".join(
        sorted(MONTHS, key=len, reverse=True))
    for m in re.finditer(pattern, n):
        t = m.group().replace("/", "-")
        word = re.match(r"([a-z]+)\D*(\d{4})", t)
        if word:
            t = "%s-%02d" % (word[2], MONTHS[word[1]])
        if t not in out:
            out.append(t)
    # «de enero a marzo…» no; pero «enero de 2020 y 2024» quiere el mismo mes en los dos años
    if len(out) == 2 and re.fullmatch(r"\d{4}-\d{2}", out[0]) and re.fullmatch(r"\d{4}", out[1]):
        out[1] += out[0][4:]
    return out


# --------------------------------------------------------------------------- búsqueda de escenas

def mgrs_tile(lon, lat):
    """Cuadro MGRS de 100 km («14RNP») donde cae un punto; así están ordenadas las escenas en el servidor."""
    zone = int((lon + 180) // 6) + 1
    a, f, k0 = 6378137.0, 1 / 298.257223563, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    phi, lam = math.radians(lat), math.radians(lon - (zone * 6 - 183))
    nn = a / math.sqrt(1 - e2 * math.sin(phi) ** 2)
    t, c, aa = math.tan(phi) ** 2, ep2 * math.cos(phi) ** 2, math.cos(phi) * lam
    m = a * ((1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256) * phi - (3 * e2 / 8 + 3 * e2 ** 2 / 32 + 45 * e2 ** 3 / 1024) * math.sin(2 * phi)
             + (15 * e2 ** 2 / 256 + 45 * e2 ** 3 / 1024) * math.sin(4 * phi) - 35 * e2 ** 3 / 3072 * math.sin(6 * phi))
    x = k0 * nn * (aa + (1 - t + c) * aa ** 3 / 6 + (5 - 18 * t + t * t + 72 * c - 58 * ep2) * aa ** 5 / 120) + 500000
    y = k0 * (m + nn * math.tan(phi) * (aa * aa / 2 + (5 - t + 9 * c + 4 * c * c) * aa ** 4 / 24
                                        + (61 - 58 * t + t * t + 600 * c - 330 * ep2) * aa ** 6 / 720))
    if lat < 0:
        y += 10000000
    band = "CDEFGHJKLMNPQRSTUVWX"[min(19, int((lat + 80) // 8))]
    col = ("ABCDEFGH", "JKLMNPQR", "STUVWXYZ")[(zone - 1) % 3][int(x // 100000) - 1]
    row = "ABCDEFGHJKLMNPQRSTUV"[(int(y // 100000) + (5 if zone % 2 == 0 else 0)) % 20]
    return "%d%s%s%s" % (zone, band, col, row)


def tiles(bbox):
    """Cuadros que toca un rectángulo pequeño (se prueban puntos cada ~50 km y las esquinas)."""
    w, s, e, n = bbox
    nx, ny = max(1, math.ceil((e - w) / 0.4)), max(1, math.ceil((n - s) / 0.4))
    return sorted({mgrs_tile(w + (e - w) * i / nx, s + (n - s) * j / ny) for i in range(nx + 1) for j in range(ny + 1)})


def _get(url):
    with urllib.request.urlopen(url, timeout=45) as r:  # nosec B310 - servidores fijos
        return r.read(24 * 1024 * 1024).decode("utf-8")


def _scene(item):
    """Datos que importan de un elemento STAC, con las direcciones comprobadas; None si no sirve."""
    try:
        p, assets = item["properties"], item["assets"]
        urls = {}
        for key, name in (("blue", "blue"), ("green", "green"), ("red", "red"), ("nir", "nir"), ("swir", "swir16"), ("scl", "scl")):
            urls[key] = assets[name]["href"]
            if not re.fullmatch(re.escape(BUCKET) + r"sentinel-s2-l2a-cogs/[\w/-]+\.tif", urls[key]):
                return None
        base = tuple(int(x) for x in str(p.get("s2:processing_baseline") or "0").split(".")[:2])
        # Desde la versión 04.00 ESA suma 1000 a los valores; el servidor lo quita y lo dice. Si no lo quitó, se resta aquí.
        offset = 1000 if base >= (4, 0) and not p.get("earthsearch:boa_offset_applied") else 0
        ring = item["geometry"]["coordinates"][0]
        while ring and isinstance(ring[0][0], (list, tuple)):
            ring = ring[0]
        return {"id": item["id"], "day": p["datetime"][:10], "cloud": float(p["eo:cloud_cover"]), "urls": urls, "offset": offset,
                "tile": str(p.get("grid:code", "")).replace("MGRS-", "") or item["id"].split("_")[1], "baseline": base, "ring": ring}
    except (KeyError, TypeError, ValueError, IndexError):
        return None


def _stac(bbox, start, end, max_cloud, get):
    out, token = [], None
    for _page in range(4):
        q = {"collections": "sentinel-2-l2a", "bbox": ",".join("%.6f" % v for v in bbox), "limit": 200,
             "datetime": "%sT00:00:00Z/%sT23:59:59Z" % (start, end), "sortby": "+properties.eo:cloud_cover"}
        if token:
            q["next"] = token
        data = json.loads(get(STAC + "?" + urllib.parse.urlencode(q)))
        out += [s for s in map(_scene, data.get("features", [])) if s]
        link = next((x["href"] for x in data.get("links", []) if x.get("rel") == "next" and x.get("href")), None)
        token = urllib.parse.parse_qs(urllib.parse.urlparse(link).query).get("next", [None])[0] if link else None
        if not token or (out and out[-1]["cloud"] > max_cloud):
            break
    return out


def _bucket(bbox, start, end, get):
    """La misma búsqueda sin el catálogo: se leen las carpetas del servidor de imágenes."""
    jobs = []
    for tile in tiles(bbox):
        z, b, g = tile[:-3], tile[-3], tile[-2:]
        y, m = start.year, start.month
        while (y, m) <= (end.year, end.month):
            jobs.append("sentinel-s2-l2a-cogs/%s/%s/%s/%d/%d/" % (z, b, g, y, m))
            y, m = (y + 1, 1) if m == 12 else (y, m + 1)

    def names(prefix):
        xml = get(BUCKET + "?" + urllib.parse.urlencode({"list-type": 2, "prefix": prefix, "delimiter": "/"}))
        return re.findall(r"<Prefix>(%s[\w-]+/)</Prefix>" % re.escape(prefix), xml)

    def read(folder):
        name = folder.rstrip("/").split("/")[-1]
        day = re.search(r"_(\d{4})(\d\d)(\d\d)_", name)
        if not day or not start <= date(*map(int, day.groups())) <= end:
            return None
        try:
            return _scene(json.loads(get(BUCKET + folder + name + ".json")))
        except (OSError, ValueError):
            return None
    with ThreadPoolExecutor(12) as pool:
        folders = [f for part in pool.map(names, jobs) for f in part]
        return [s for s in pool.map(read, folders) if s]


def scenes(bbox, start, end, max_cloud=40, get=None):
    """Escenas del periodo. Primero el catálogo; si no contesta, las carpetas del servidor de imágenes."""
    get = get or _get
    try:
        found = _stac(bbox, start, end, max_cloud, get)
    except (OSError, ValueError, KeyError):
        found = _bucket(bbox, start, end, get)
    return [s for s in found if s["cloud"] <= max_cloud]


def _inside(x, y, ring):
    ok, j = False, len(ring) - 1
    for i in range(len(ring)):
        (xi, yi), (xj, yj) = ring[i][:2], ring[j][:2]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            ok = not ok
        j = i
    return ok


def passes(found, bbox, need=0.97):
    """Junta las escenas del mismo día (una zona puede caer en varios cuadros) y deja las que cubren la zona."""
    w, s, e, n = bbox
    points = [(w + (e - w) * (i + .5) / 7, s + (n - s) * (j + .5) / 7) for i in range(7) for j in range(7)]
    days = {}
    for sc in found:
        best = days.setdefault(sc["day"], {})
        old = best.get(sc["tile"])
        if old is None or (sc["baseline"], sc["id"]) > (old["baseline"], old["id"]):       # la versión más nueva del proceso
            best[sc["tile"]] = sc
    out = []
    for day, by_tile in days.items():
        useful = [sc for sc in by_tile.values() if any(_inside(x, y, sc["ring"]) for x, y in points)]
        covered = sum(any(_inside(x, y, sc["ring"]) for sc in useful) for x, y in points) / len(points)
        if useful and covered >= need:
            out.append({"day": day, "scenes": sorted(useful, key=lambda s: s["cloud"], reverse=True),
                        "cloud": sum(s["cloud"] for s in useful) / len(useful), "cover": covered})
    return sorted(out, key=lambda p: p["cloud"])


def season_gap(a, b):
    """Días entre dos fechas sin contar el año (15 de diciembre y 5 de enero están a 21 días)."""
    d = abs(date.fromisoformat(a).timetuple().tm_yday - date.fromisoformat(b).timetuple().tm_yday)
    return min(d, 365 - d)


def pairs(before, after, limit=6):
    """Parejas de fechas de mejor a peor: pocas nubes y la misma época del año."""
    ranked = [(p["cloud"] + q["cloud"] + 0.5 * max(0, season_gap(p["day"], q["day"]) - 5), p["day"], q["day"], p, q)
              for p in before for q in after if p["day"] < q["day"]]
    return [(p, q) for _s, _a, _b, p, q in sorted(ranked, key=lambda r: r[:3])[:limit]]


# --------------------------------------------------------------------------- clasificar el cambio

def _ratio(a, b):
    import numpy as np
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(a + b > 0, (a - b) / (a + b), np.nan).astype("float32")


def usable(scl):
    """(se ve el suelo, hay nube o sombra) según la clasificación que trae la propia imagen."""
    import numpy as np
    return np.isin(scl, (2, 4, 5, 6, 7, 11)), np.isin(scl, (1, 3, 8, 9, 10))


def grow(mask, n=1):
    """Agranda una máscara n celdas a cada lado."""
    import numpy as np
    out = mask.copy()
    for _ in range(n):
        big = out.copy()
        big[1:] |= out[:-1]
        big[:-1] |= out[1:]
        wide = big.copy()
        wide[:, 1:] |= big[:, :-1]
        wide[:, :-1] |= big[:, 1:]
        out = wide
    return np.asarray(out)


def thin(mask, n=1):
    """Celdas de `mask` que desaparecen al quitarle un borde de `n` celdas y volver a crecer: tiras y puntos."""
    core = ~grow(~mask, n)
    return mask & ~grow(core, n)


def smooth(a, ok):
    """Promedio de 3 × 3 celdas válidas: quita el ruido y perdona desfases de media celda."""
    import numpy as np
    v = np.pad(np.where(ok, a, 0).astype("float32"), 1)
    n = np.pad(ok.astype("float32"), 1)
    total, count = (sum(m[1 + y:m.shape[0] - 1 + y, 1 + x:m.shape[1] - 1 + x] for y in (-1, 0, 1) for x in (-1, 0, 1)) for m in (v, n))
    return np.where(ok, total / np.maximum(count, 1), 0)


def classify(before, after, threshold=0.15, topic="todo"):
    """Mapa de clases (0 = no se sabe) y mapa de dudas a partir de dos diccionarios de bandas (reflectancia × 10 000, más scl)."""
    import numpy as np
    t = float(threshold)
    if not 0.05 <= t <= 0.6:
        raise ChangeError("El cambio mínimo va de 0.05 a 0.6. Lo normal es 0.15.")
    ix = []
    for d in (before, after):
        ok, cloud = usable(d["scl"])
        ok = ok & np.all([d[k] > 0 for k in ("blue", "green", "red", "nir", "swir")], axis=0)
        s = {k: smooth(d[k], ok) for k in ("blue", "green", "red", "nir", "swir")}
        # El agua es oscura en el infrarrojo medio (la turbia no siempre en el cercano): sin esa condición, los techos blancos
        # y la caliche pasan por agua.
        dark = (s["swir"] < 800) | ((s["nir"] < 1500) & (_ratio(s["green"], s["nir"]) > 0))
        ix.append({"ok": ok, "cloud": cloud, "ndvi": _ratio(s["nir"], s["red"]), "wet": np.where(dark, _ratio(s["green"], s["swir"]), -1),
                   "bare": _ratio(s["swir"], s["nir"]), "light": (s["blue"] + s["green"] + s["red"]) / 3})
    b, a = ix
    valid = b["ok"] & a["ok"]
    dv = np.where(valid, a["ndvi"] - b["ndvi"], 0)
    water_b, water_a = [(x["wet"] > 0.1) & (x["ndvi"] < 0.2) for x in (b, a)]
    cls = np.zeros(dv.shape, "uint8")
    cls[valid] = 7
    dry = valid & ~water_b & ~water_a
    cls[dry & (dv <= -t) & (b["ndvi"] >= 0.3)] = 2
    lost = dry & (dv <= -t) & (b["ndvi"] >= 0.4) & (a["ndvi"] < 0.3)
    cls[lost] = 1
    cls[lost & (a["bare"] > 0.05) & (a["bare"] - b["bare"] > 0.1)] = 6
    # Obra o terreno limpio sobre matorral seco: casi no baja el NDVI, pero el suelo queda mucho más claro que antes.
    # Se descuenta lo que se aclaró toda la imagen (bruma, ángulo del sol).
    light = np.where(valid, a["light"] - b["light"], 0)
    light = light - (float(np.median(light[valid])) if valid.any() else 0)
    cls[dry & (light > 600) & (dv <= -0.05) & (a["ndvi"] < 0.25)] = 6
    cls[dry & (dv >= t) & (a["ndvi"] >= 0.3)] = 3
    cls[valid & water_a & ~water_b] = 4
    cls[valid & water_b & ~water_a] = 5
    if topic != "todo":
        keep = [k for k, v in CLASSES.items() if v[2] == topic] + ([6] if topic == "vegetacion" else [])
        cls[valid & ~np.isin(cls, keep)] = 7
    changed = valid & (cls != 7)
    doubt = np.zeros(dv.shape, "uint8")
    land = np.isin(cls, (1, 2, 3, 6))
    if topic != "agua":
        doubt[changed & land & (cls != 6) & (np.abs(dv) < t + 0.04)] = 2
        doubt[(cls == 6) & (light < 800) & (dv > -t)] = 2
    if topic in ("todo", "agua"):
        doubt[np.isin(cls, (4, 5)) & (np.maximum(a["wet"], b["wet"]) < 0.2)] = 2
    doubt[thin(changed, 2)] = 3                 # el promedio de 3 × 3 ensancha las tiras dos celdas
    cloud = b["cloud"] | a["cloud"]
    doubt[changed & grow(cloud, 5)] = 4
    doubt[~valid] = 1
    stats = {"median": float(np.median(dv[valid])) if valid.any() else 0.0, "valid": float(valid.mean())}
    return cls, doubt, stats


def shift(a, b, limit=512):
    """Desfase entre dos imágenes en celdas (este, sur) por correlación de fase; None si no se puede saber."""
    import numpy as np
    h, w = min(a.shape[0], limit), min(a.shape[1], limit)
    if min(h, w) < 64:
        return None
    y, x = (a.shape[0] - h) // 2, (a.shape[1] - w) // 2
    pa, pb = [np.nan_to_num(v[y:y + h, x:x + w].astype("float64")) for v in (a, b)]
    if min(pa.std(), pb.std()) < 1e-6:
        return None
    win = np.outer(np.hanning(h), np.hanning(w))
    fa, fb = [np.fft.fft2((v - v.mean()) * win) for v in (pa, pb)]
    cross = fb * np.conj(fa)
    corr = np.real(np.fft.ifft2(cross / np.maximum(np.abs(cross), 1e-9)))
    peak = np.unravel_index(np.argmax(corr), corr.shape)
    if corr[peak] < 0.03:                      # las imágenes ya no se parecen: el pico no dice nada
        return None
    out = []
    for axis, size in ((1, w), (0, h)):
        around = []
        for d in (-1, 0, 1):
            p = list(peak)
            p[axis] = (p[axis] + d) % size
            around.append(corr[tuple(p)])
        den = around[0] - 2 * around[1] + around[2]
        value = peak[axis] + (0.5 * (around[0] - around[2]) / den if den else 0)
        out.append(float(value - size if value > size / 2 else value))
    return tuple(out)


# --------------------------------------------------------------------------- mapas de clases

_CONFUSED = [("cultivo agricola", "pastizal"), ("arbust matorral", "arbol bosque selva"), ("arbust matorral", "pastizal"),
             ("arbust matorral", "cultivo agricola"), ("suelo desnudo", "construido urbano"), ("suelo desnudo", "pastizal cultivo agricola"),
             ("humedal manglar inundad", "agua"), ("humedal inundad", "pastizal cultivo")]


def doubtful_transition(before, after):
    """1 = las clases se confunden entre sí; 2 = casi nunca ocurre (lo construido no vuelve a ser otra cosa); 0 = normal."""
    b, a = normalize(before), normalize(after)

    def has(name, words):
        return any(w in name for w in words.split())
    if has(b, "construido urbano asentamiento built") and not has(a, "construido urbano asentamiento built"):
        return 2
    return 1 if any((has(b, x) and has(a, y)) or (has(b, y) and has(a, x)) for x, y in _CONFUSED) else 0


def transitions(before, after, valid, cell_area):
    """{(clase antes, clase después): superficie en m²}; `cell_area` es un número o un arreglo por fila."""
    import numpy as np
    rows = np.broadcast_to(np.asarray(cell_area, "float64").reshape(-1, 1) if np.ndim(cell_area) else float(cell_area), before.shape)
    key = before.astype("int64") * 100000 + after.astype("int64")
    values, inverse = np.unique(key[valid], return_inverse=True)
    sums = np.bincount(inverse.ravel(), weights=rows[valid]) if values.size else []
    return {(int(v // 100000), int(v % 100000)): float(s) for v, s in zip(values, sums)}


def balance(trans):
    """Por clase: superficie antes, después, ganancia y pérdida."""
    out = {}
    for (b, a), m2 in trans.items():
        for k in (b, a):
            out.setdefault(k, {"antes": 0.0, "despues": 0.0, "gana": 0.0, "pierde": 0.0})
        out[b]["antes"] += m2
        out[a]["despues"] += m2
        if a != b:
            out[b]["pierde"] += m2
            out[a]["gana"] += m2
    return out


# --------------------------------------------------------------------------- exactitud

def accuracy(counts, areas):
    """Exactitud con pesos por superficie (Olofsson et al., 2014, doi 10.1016/j.rse.2014.02.015).

    `counts`: {clase del mapa: {clase real: puntos}}; `areas`: {clase del mapa: superficie}. Devuelve la exactitud global y,
    por clase, la del usuario, la del productor y la superficie corregida, con su margen al 95 %."""
    used = {m: {r: n for r, n in row.items() if n} for m, row in counts.items() if sum(row.values()) > 1 and areas.get(m)}
    if not used:
        raise ChangeError("Faltan puntos revisados: se necesitan al menos dos por clase.")
    total = sum(areas[m] for m in used)
    weight = {m: areas[m] / total for m in used}
    n = {m: sum(row.values()) for m, row in used.items()}
    p = {m: {r: weight[m] * c / n[m] for r, c in row.items()} for m, row in used.items()}
    real = sorted({r for row in used.values() for r in row} | set(used), key=str)
    column = {r: sum(p[m].get(r, 0) for m in used) for r in real}
    hit = {m: used[m].get(m, 0) / n[m] for m in used}
    overall = sum(p[m].get(m, 0) for m in used)
    se = math.sqrt(sum(weight[m] ** 2 * hit[m] * (1 - hit[m]) / (n[m] - 1) for m in used))
    out = {"global": (overall, 1.96 * se), "n": sum(n.values()), "total": total, "clases": {}}
    for r in real:
        se_area = math.sqrt(sum(weight[m] ** 2 * (q := used[m].get(r, 0) / n[m]) * (1 - q) / (n[m] - 1) for m in used))
        out["clases"][r] = {"usuario": hit.get(r), "productor": p[r].get(r, 0) / column[r] if r in p and column[r] else None,
                            "mapa": areas.get(r, 0.0), "area": column[r] * total, "margen": 1.96 * se_area * total, "puntos": n.get(r, 0)}
    return out


def allocation(areas, per_class=20, most=60):
    """Puntos por clase: al menos `per_class` en cada una y un poco más en las que ocupan mucho."""
    total = sum(areas.values()) or 1.0
    extra = per_class * len(areas)
    return {k: min(most, per_class + int(round(extra * 0.5 * v / total))) for k, v in areas.items() if v > 0}
