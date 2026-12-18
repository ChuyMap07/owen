"""Selección de capas y parámetros comunes del curso."""

import re
from ..core import gis_knowledge as gk
from ..core.text import normalize


def _plan(message, steps):
    return "plan", {"message": message, "steps": steps}


def _ask(message):
    return "ask_info", {"message": message}


def _layers(context, *kinds):
    return [l for l in gk.context_layers(context or "") if not kinds or l["kind"] in kinds]


def _named(n, layers):
    """Capas nombradas en la frase: primero las de nombre completo (la más larga), luego las parecidas."""
    full = [l for l in layers if normalize(l["name"]) in n]
    if full:
        full.sort(key=lambda l: -len(l["name"]))
        out = []
        for l in full:     # «TIN de mde» contiene «mde»: queda sólo el más largo si se traslapan
            if not any(normalize(l["name"]) in normalize(o["name"]) for o in out):
                out.append(l)
        return out
    return gk.mentioned_layers(n, layers)


_DEM_RX = r"mde|mdt|dem|dtm|elev|srtm|alos|lidar|tin|idw|cem|altim|relieve"
_DERIVED = r"^(?:pendiente|sombreado|orientacion|aspect|slope|hillshade|curvatura|rugosidad|ndvi|ndwi|ndbi|clasif|" \
           r"acumulacion|direccion|depresiones|subcuencas)"


def _dem(n, context):
    rasters = _layers(context, "raster")
    named = [l for l in _named(n, rasters)
             if not re.search(r"landsat|sentinel|imagen|uso|clasif|ndvi", normalize(l["name"]))]
    if named:
        return named[0]
    pool = [l for l in rasters if re.search(_DEM_RX, normalize(l["name"]))
            and not re.search(_DERIVED, normalize(l["name"]))]
    if len(pool) > 1:
        plain = [l for l in pool if not re.search(r"recortad|cortad|\(epsg|reproyect|copia", normalize(l["name"]))]
        pool = plain if len(plain) == 1 else sorted(pool, key=lambda l: len(l["name"]))[:1]
    if not pool and len(rasters) == 1:
        pool = rasters
    return pool[0] if pool else None


def _basin(n, context):
    polys = _layers(context, "polygon")
    named = _named(n, polys)
    named = [l for l in named if re.search(r"cuenca|basin|watershed|bacia|bassin", normalize(l["name"]))] or named
    if named:
        return named[0]
    pool = [l for l in polys if re.search(r"cuenca|basin|watershed|bacia|bassin", normalize(l["name"]))
            and not re.search(r"subcuenca", normalize(l["name"]))]
    return pool[-1] if pool else None


def _streams(n, context):
    lines = _layers(context, "line")
    named = [l for l in _named(n, lines) if re.search(r"rio|cauce|drenaj|stream|corriente|arroyo|hidro|river",
                                                       normalize(l["name"]))
             and (normalize(l["name"]) in n or not re.search(r"cauce principal|strahler", normalize(l["name"])))] or \
        [l for l in _named(n, lines) if "rio" in n or "red" in n]
    if named:
        return named[0]
    pool = [l for l in lines if re.search(r"rio|cauce|drenaj|stream|corriente|arroyo|hidro|river",
                                          normalize(l["name"]))
            and not re.search(r"cauce principal|strahler", normalize(l["name"]))]
    return pool[0] if pool else None


def _num(rx, n, cast=float):
    m = re.search(rx, n)
    return cast(m.group(1).replace(",", ".")) if m else None


# ============================================================================== utilidades de capas
_LINE_RX = re.compile(r"^-\s*(?P<name>.+?) \[id=(?P<id>[^\]]+)\](?P<rest>.*)$", re.M)
_QUESTION = re.compile(r"^[¿?]?\s*(?:que es|que son|que significa|que diferencia|que diferencias|que relacion|"
                       r"que consecuencias|que limitaciones|que informacion|que errores|por que|para que|como se|"
                       r"cual es la diferencia|cuales son)\b")


def _fields(context, layer_id):
    for m in _LINE_RX.finditer(context or ""):
        if m.group("id") == layer_id:
            f = re.search(r"campos: (.*)$", m.group("rest"))
            if f:
                return [x.split(":")[0].strip() for x in f.group(1).split(",") if x.strip()]
    return []


def _bands(context, layer_id):
    for m in _LINE_RX.finditer(context or ""):
        if m.group("id") == layer_id:
            b = re.search(r"(\d+) bandas?", m.group("rest"))
            return int(b.group(1)) if b else 1
    return 1


def _field_in(n, fields, prefer=None):
    """Campo nombrado en la frase (por nombre exacto) o el preferido por patrón."""
    for f in sorted(fields, key=len, reverse=True):
        if re.search(r"(?<![\w])%s(?![\w])" % re.escape(normalize(f)), n):
            return f
    if prefer:
        for f in fields:
            if re.search(prefer, normalize(f)):
                return f
    return None


_POB = r"^(pob|poblacion|pobtot|habitantes|hab)"


def _images(context):
    return [l for l in _layers(context, "raster") if _bands(context, l["id"]) >= 3]


def _image(n, context, latest=True):
    imgs = _images(context)
    named = _named(n, imgs)
    if named:
        return named[0]
    if not imgs:
        return None
    yrs = sorted(imgs, key=lambda l: (re.findall(r"(?:19|20)\d\d", l["name"]) or ["0"])[-1])
    return yrs[-1] if latest else yrs[0]


def _two_by_year(n, items):
    """Dos capas de fechas distintas: la anterior y la posterior (por el año del nombre o el orden)."""
    named = [l for l in items if normalize(l["name"]) in n] or gk.mentioned_layers(n, items)
    pool = named if len(named) >= 2 else items
    years = [l for l in pool if re.search(r"(?:19|20)\d\d", l["name"])]
    asked = re.findall(r"\b((?:19|20)\d\d)\b", n)
    if len(asked) >= 2:
        pick = [next((l for l in years if a in l["name"]), None) for a in asked[:2]]
        if all(pick) and pick[0] is not pick[1]:
            return sorted(pick, key=lambda l: re.findall(r"(?:19|20)\d\d", l["name"])[-1])
    if len(years) >= 2:
        ys = sorted(years, key=lambda l: re.findall(r"(?:19|20)\d\d", l["name"])[-1])
        return [ys[0], ys[-1]]
    return pool[:2] if len(pool) >= 2 else None


def _path(text):
    m = re.search(r"(?:\"|«|')([A-Za-z]:[\\/][^\"»']+|/[^\"»']+)(?:\"|»|')", text) or \
        re.search(r"([A-Za-z]:[\\/][^\s,;\"»']+(?: [^\s,;\"»'/\\]+(?=[\\/]))*[^\s,;\"»']*|/(?:[\w.\-]+/)*[\w.\-]+)", text)
    return m.group(1).rstrip(".") if m else None


def _num_es(s):
    """'5,000' -> 5000; '2.5' -> 2.5; '1 000' -> 1000."""
    s = s.strip().replace(" ", "")
    if re.match(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$", s):
        s = s.replace(",", "")
    elif re.match(r"^\d{1,3}(?:\.\d{3})+$", s):
        s = s.replace(".", "")
    else:
        s = s.replace(",", ".")
    v = float(s)
    return int(v) if v == int(v) else v
