"""Prospección minera: señales de alteración en Sentinel-2, fallas e intrusivos reunidos en un puntaje de favorabilidad.

Sin QGIS: sólo Python y numpy. Lo que hay que tener presente al tocar este archivo:
- las bandas de Sentinel-2 NO distinguen minerales ni ven oro: el cociente B11/B12 sube con arcillas y micas, y también con carbonatos y
  pasto seco; B4/B2 sube con los óxidos de hierro. Son pistas de alteración en la superficie;
- el puntaje es RELATIVO a la zona: ordena dónde mirar primero, no es una probabilidad. En toda zona hay un «mejor lugar»;
- los yacimientos conocidos no entran en el puntaje: sirven para comprobarlo (`check_known`).
"""

import re
from datetime import date, timedelta

from .text import normalize

WEIGHTS = {"arcillas": 0.35, "oxidos": 0.25, "fallas": 0.25, "intrusivos": 0.15}
REACH = {"fallas": 1000.0, "intrusivos": 2000.0}      # metros a los que la cercanía deja de contar
LEVELS = {3: ("Alta", "#b2182b"), 2: ("Media", "#f4a582")}
DRY = (12, 1, 2, 3, 4, 5)                              # meses secos en casi todo México: menos pasto verde y menos nubes
MAX_NDVI = 0.25                                        # más verde que esto la planta domina el color del suelo
FLAT = 3.0                                             # grados: más plano que esto suele ser relleno de valle, no roca
MIN_BARE = 0.03                                        # con menos suelo a la vista que esto no hay nada que interpretar

_INTRUSIVE = re.compile(r"\b(?:granit\w*|granodiorit\w*|diorit\w*|cuarzodiorit\w*|cuarzomonzo\w*|monzo\w*|tonalit\w*|sienit\w*|gabr\w*|"
                        r"porfid\w*|porfido\w*|intrusiv\w*|aplit\w*|stock|plutonic\w*|granite|porphyry)\b")
_SEDIMENT = re.compile(r"\b(?:conglomerad\w*|arenisc\w*|gravas?|arenas?|limos?|aluvi\w*|coluvi\w*|lutit\w*|clastos?|suelos?|ortogneis\w*|gneis\w*)\b")
_INTRUSIVE_KEY = re.compile(r"[a-z](?:Gr|Gd|Mz|Qm|Tn|PMz|PGd|PGr|PQm)(?:-|$)")
_CARBONATE = re.compile(r"\b(?:caliza\w*|dolomi\w*|marmol\w*|carbonat\w*|margas?|creta|limestone|dolostone|marble)\b")
FAULT = re.compile(r"^(?:falla|fractura|cabalg|lineamiento)")


class ProspectError(Exception):
    pass


# --------------------------------------------------------------------------- geología

def is_intrusive(description, key=""):
    """¿La unidad es un cuerpo intrusivo? Un conglomerado «con clastos de granito» no lo es."""
    n = normalize(str(description or ""))
    if n:
        m = _INTRUSIVE.search(n)
        s = _SEDIMENT.search(n)
        return bool(m and not (s and s.start() < m.start()))
    return bool(_INTRUSIVE_KEY.search(str(key or "")))


def is_carbonate(description, key=""):
    return bool(_CARBONATE.search(normalize(str(description or ""))) or re.search(r"[a-z](?:Cz|Do)(?:-|$)", str(key or "")))


# --------------------------------------------------------------------------- imágenes

def swir2(urls):
    """Dirección de la banda B12 (2.2 µm) a partir de la B11 de la misma escena."""
    if urls.get("swir2"):
        return urls["swir2"]
    if not urls["swir"].endswith("/B11.tif"):
        raise ProspectError("La escena no trae la banda B12.")
    return urls["swir"][:-len("B11.tif")] + "B12.tif"


def windows(today=None, years=2):
    """Temporadas secas (diciembre a mayo) de la más nueva a la más vieja: [(inicio, fin)]."""
    today = today or date.today()
    out, y = [], today.year + 1
    while len(out) < years:
        a, b = date(y - 1, 12, 1), min(date(y, 5, 31), today)
        if (b - a).days >= 45:                          # una temporada que apenas empieza no alcanza
            out.append((a, b))
        y -= 1
    return out


def spaced(days, gap=10, limit=8):
    """Pasadas ordenadas por nubes que distan al menos `gap` días entre sí."""
    out = []
    for p in days:
        d = date.fromisoformat(p["day"])
        if all(abs(d - date.fromisoformat(q["day"])) >= timedelta(days=gap) for q in out):
            out.append(p)
        if len(out) >= limit:
            break
    return out


# --------------------------------------------------------------------------- señales

def bare(bands, scl_ok, max_ndvi=MAX_NDVI):
    """(celdas donde se ve roca o suelo, NDVI). El agua y las sombras profundas también quedan fuera."""
    import numpy as np
    ok = scl_ok & np.all([bands[k] > 0 for k in ("blue", "green", "red", "nir", "swir", "swir2")], axis=0)
    f = {k: bands[k].astype("float32") for k in bands}
    with np.errstate(divide="ignore", invalid="ignore"):
        ndvi = np.where(ok, (f["nir"] - f["red"]) / np.maximum(f["nir"] + f["red"], 1), 0)
        mndwi = np.where(ok, (f["green"] - f["swir"]) / np.maximum(f["green"] + f["swir"], 1), 0)
    return ok & (ndvi < max_ndvi) & (mndwi < 0) & (bands["swir2"] > 500) & (bands["blue"] > 150), ndvi


def signal(top, bottom, ndvi, ok):
    """Logaritmo del cociente sin la parte que explica la vegetación (el pasto seco imita a las arcillas en B11/B12)."""
    import numpy as np
    out = np.zeros(top.shape, "float32")
    if not ok.any():
        return out
    v = np.log(top[ok].astype("float32") / bottom[ok].astype("float32"))
    x = ndvi[ok]
    spread = float(x.var())
    slope = float(((x - x.mean()) * (v - v.mean())).mean()) / spread if spread > 1e-6 else 0.0
    out[ok] = v - slope * (x - x.mean())
    return out


def rank(a, ok):
    """Lugar de cada celda entre las válidas, de 0 a 1."""
    import numpy as np
    out = np.zeros(a.shape, "float32")
    if ok.any():
        q = np.quantile(a[ok], np.linspace(0, 1, 1001))
        q = np.maximum.accumulate(q + np.arange(1001) * 1e-9)
        out[ok] = np.interp(a[ok], q, np.linspace(0, 1, 1001))
    return out


def near(distance, reach):
    """1 sobre la falla o el contacto y 0 a partir de `reach` metros."""
    import numpy as np
    return np.clip(1 - np.asarray(distance, "float32") / float(reach), 0, 1)


def score(layers, ok):
    """Promedio con pesos de lo que haya. Lo que falta no cuenta como cero: su peso se reparte."""
    import numpy as np
    used = {k: w for k, w in WEIGHTS.items() if layers.get(k) is not None}
    total = sum(used.values())
    out = np.zeros(ok.shape, "float32")
    for k, w in used.items():
        out += layers[k] * (w / total)
    return np.where(ok, out, 0), {k: w / total for k, w in used.items()}


def levels(points, alteration, seen, ok):
    """0 = nada, 2 = media, 3 = alta. Sin alteración a la vista en al menos dos fechas (o en todas, si hay menos) no hay zona: estar junto a una
    falla no basta."""
    import numpy as np
    out = np.zeros(ok.shape, "uint8")
    if not ok.any():
        return out
    p95, p98 = np.quantile(points[ok], (0.95, 0.98))
    out[ok & seen & (points >= p95) & (alteration >= 0.80)] = 2
    out[ok & seen & (points >= p98) & (alteration >= 0.90)] = 3
    return out


# --------------------------------------------------------------------------- qué sale

def choose(cells, count, gap):
    """Reparte `count` puntos entre las zonas: primero el mejor lugar de cada una, en orden de prioridad; luego los siguientes mejores, siempre a
    `gap` metros o más. cells = [(zona, puntaje, x, y)]."""
    cells = sorted(cells, key=lambda c: (c[0], -c[1]))
    by_zone = {}
    for c in cells:
        by_zone.setdefault(c[0], []).append(c)
    out, turn = [], {k: 0 for k in by_zone}
    while len(out) < count:
        added = False
        for z in sorted(by_zone):
            while turn[z] < len(by_zone[z]) and len(out) < count:
                c = by_zone[z][turn[z]]
                turn[z] += 1
                if all((c[2] - o[2]) ** 2 + (c[3] - o[3]) ** 2 >= gap * gap for o in out):
                    out.append(c)
                    added = True
                    break
        if not added:
            break
    return out


def check_known(points, ok, places):
    """¿Los yacimientos conocidos caen donde el puntaje es alto? places = [(fila, columna)]. None si hay menos de cinco a la vista.

    Se toma el mejor puntaje en 3 × 3 celdas (la posición de una mina vieja no es exacta) y se compara con el mismo cálculo para TODA la zona: así
    el margen que da buscar alrededor no cuenta como acierto."""
    import numpy as np
    h, w = points.shape
    pad = np.pad(np.where(ok, points, 0), 1)
    best = np.max([pad[1 + i:h + 1 + i, 1 + j:w + 1 + j] for i in (-1, 0, 1) for j in (-1, 0, 1)], axis=0)
    values = [float(best[r, c]) for r, c in places if 0 <= r < h and 0 <= c < w and ok[r, c]]
    if len(values) < 5 or not ok.any():
        return None
    limit = float(np.quantile(best[ok], 0.80))
    hits = sum(v >= limit for v in values)
    return {"total": len(values), "hits": hits, "percent": round(100.0 * hits / len(values)), "chance": 20}


def reasons(zone):
    """Por qué se marcó una zona, con palabras. zone: arcillas y oxidos (0–1), falla_m, intrusivo_m, caliza."""
    out = []
    if zone.get("alteracion_m") is not None and zone["alteracion_m"] <= 500:
        out.append("toca una zona de alteración de la carta" if zone["alteracion_m"] < 5 else "zona de alteración de la carta a %d m" % (round(zone["alteracion_m"] / 10.0) * 10))
    for key, name in (("arcillas", "señal de arcillas o micas"), ("oxidos", "señal de óxidos de hierro")):
        v = zone.get(key)
        if v is not None and v >= 0.8:
            out.append("%s más fuerte que en el %d %% del área" % (name, min(99, int(v * 100))))
    if zone.get("falla_m") is not None and zone["falla_m"] <= REACH["fallas"]:
        out.append("la cruza una falla o fractura" if zone["falla_m"] < 5 else "falla o fractura a %d m" % (round(zone["falla_m"] / 10.0) * 10))
    if zone.get("intrusivo_m") is not None and zone["intrusivo_m"] <= REACH["intrusivos"]:
        out.append("toca el borde de un intrusivo" if zone["intrusivo_m"] < 5 else "borde de un intrusivo a %d m" % (round(zone["intrusivo_m"] / 10.0) * 10))
    if (zone.get("contactos") or 0) >= 0.8:
        out.append("se juntan más contactos entre rocas distintas que en el %d %% del área" % min(99, int(zone["contactos"] * 100)))
    if zone.get("caliza"):
        out.append("ojo: está sobre caliza, que imita la señal de arcillas")
    return out
