"""Utilidades de texto puras (sin QGIS): normalización, coincidencia aproximada y colores."""

import difflib
import re
import unicodedata

_SPACES = re.compile(r"\s+")


def normalize(text):
    """Minúsculas, sin diacríticos y con espacios colapsados.

    >>> normalize("  Méjico   D.F. ")
    'mejico d.f.'
    """
    if text is None:
        return ""
    text = unicodedata.normalize("NFKD", str(text))
    text = "".join(c for c in text if not unicodedata.combining(c))
    return _SPACES.sub(" ", text).strip().lower()


def similarity(a, b):
    """Puntuación 0..1 entre dos textos ya normalizados o no."""
    na, nb = normalize(a), normalize(b)
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    # Coincidencia de palabra completa ("mexico" en "estados unidos mexicanos" no, en "mexico city" sí)
    if re.search(r"\b%s\b" % re.escape(na), nb):
        return 0.9
    return difflib.SequenceMatcher(None, na, nb).ratio()


def rank_candidates(query, candidates, threshold=0.75, limit=10):
    """Devuelve [(candidato, puntuación)] ordenado, filtrando por umbral."""
    scored = []
    for cand in candidates:
        score = similarity(query, cand)
        if score >= threshold:
            scored.append((cand, round(score, 3)))
    scored.sort(key=lambda x: (-x[1], str(x[0])))
    return scored[:limit]


# --------------------------------------------------------------- nombres de capa
_LAYER_FILLER = re.compile(r"^(?:(?:a|en|de|del|sobre|para)\s+)?(?:(?:la|las|el|los|mi|mis|esta|estas)\s+)?"
                           r"(?:capas?\s+)?(?:(?:de|del)\s+)?(?:(?:la|las|el|los)\s+)?")
_EXT = re.compile(r"\.(?:shp|gpkg|geojson|json|kml|kmz|tif|tiff|csv|xlsx|gml|dxf)$")
_STOP = {"de", "del", "la", "las", "el", "los", "y", "en", "capa", "capas"}


def _stem(word):
    """Plural español sencillo: ríos→rio, municipios→municipio, hospitales→hospital, países→pais."""
    if len(word) > 4 and word.endswith("es") and word[-3] in "lrndzs":
        return word[:-2]
    if len(word) > 3 and word.endswith("s"):
        return word[:-1]
    return word


def layer_tokens(text):
    n = normalize(text)
    n = _EXT.sub("", n)
    n = re.sub(r"[_\-.]+", " ", n)
    n = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z])", " ", n)  # mun2020 → mun 2020
    n = _LAYER_FILLER.sub("", n.strip())
    return [_stem(w) for w in n.split() if w not in _STOP]


# Cómo se nombran a veces las capas (inglés, siglas INEGI, sinónimos) — clave ya en forma de layer_tokens.
LAYER_SYNONYMS = {
    "pais": ["countrie", "country", "mundo", "world", "admin 0"],
    "estado": ["ent", "entidad", "entidade federativa", "admin 1"],
    "municipio": ["mun", "municipal"],
    "rio": ["hidrografia", "red hidrografica", "river", "corriente", "drenaje"],
    "carretera": ["red vial", "via", "via de comunicacion", "road", "camino"],
    "escuela": ["plantele educativo", "school", "educacion"],
    "hospital": ["unidade medica", "salud", "clinica"],
    "localidad": ["loc", "poblado"],
    "uso suelo": ["usv", "uso suelo y vegetacion", "cobertura suelo", "vegetacion"],
    "dem": ["mde", "cem", "elevacion", "srtm", "modelo digital elevacion"],
    "curva nivel": ["curva", "contorno", "contour", "isolinea"],
    "cuenca": ["subcuenca", "microcuenca", "watershed", "basin"],
    "manzana": ["mza", "manzanas urbana"],
    "ageb": ["agebs", "area geoestadistica basica"],
}


def layer_score(query, name):
    """Como _layer_score_raw, probando también sinónimos de la frase del usuario."""
    best = _layer_score_raw(query, name)
    key = " ".join(layer_tokens(query))
    tokens = layer_tokens(name)
    for alt in LAYER_SYNONYMS.get(key, []):
        best = max(best, round(_layer_score_raw(alt, name) * 0.95, 3))
        alt_t = layer_tokens(alt)
        if alt_t and all(w in tokens for w in alt_t):  # «países» ↔ «ne_10m_admin_0_countries»
            best = max(best, 0.85)
    return best


def _layer_score_raw(query, name):
    """0..1: qué tan bien «query» (como lo dice el usuario) nombra la capa «name».

    Entiende plurales, guiones bajos, extensiones, «la capa de…» y abreviaturas (LOC_RUR_2020 ↔ localidades
    rurales). La primera palabra pesa más: «escuelas» → «Escuelas primarias» (0.95), pero «México» no es la capa
    «Estados de México» (0.7, probablemente es una entidad).
    """
    q, t = layer_tokens(query), layer_tokens(name)
    if not q or not t:
        return 0.0
    if q == t:
        return 1.0
    words_q = [w for w in q if not w.isdigit()]
    words_t = [w for w in t if not w.isdigit()]
    if words_q and words_q == words_t:
        return 0.97  # sólo cambia el año o un número
    if t[:len(q)] == q or (words_q and words_t[:len(words_q)] == words_q):
        return 0.95  # «rios» → «rios inegi 2020»
    if words_t and words_q[:len(words_t)] == words_t:
        return 0.93  # «escuelas primarias de jalisco» → «escuelas primarias»

    def same(a, b):
        return a == b or (min(len(a), len(b)) >= 3 and (a.startswith(b) or b.startswith(a)))
    if words_q and words_t and len(words_q) == len(words_t) and all(same(a, b) for a, b in zip(words_q, words_t)):
        return 0.9  # abreviaturas: «loc rur» ↔ «localidades rurales»
    if words_q and all(any(same(a, b) for b in t) for a in words_q):
        return 0.8 if same(words_q[0], t[0]) else 0.7
    return round(difflib.SequenceMatcher(None, " ".join(q), " ".join(t)).ratio() * 0.9, 3)


def best_layer(query, names, threshold=0.8, margin=0.05):
    """(nombre, puntuación) de la capa que mejor coincide, o (None, candidatos) si no hay una clara."""
    ranked = sorted(((n, layer_score(query, n)) for n in names), key=lambda x: -x[1])
    ranked = [r for r in ranked if r[1] >= min(threshold, 0.6)]
    good = [r for r in ranked if r[1] >= threshold]
    if good and (len(good) == 1 or good[0][1] - good[1][1] >= margin):
        return good[0][0], good[0][1]
    return None, ranked[:5]


_CONTEXT_LAYER = re.compile(r"^- (?P<name>.+?) \[id=(?P<id>[^\]]+)\]", re.M)


def context_layers(context):
    """[(nombre, id)] de las capas listadas en el contexto del proyecto."""
    return [(m.group("name"), m.group("id")) for m in _CONTEXT_LAYER.finditer(context or "")]


# Colores en español (y algunos en inglés) -> hex.
COLORS = {
    "rojo": "#e31a1c", "red": "#e31a1c",
    "verde": "#33a02c", "green": "#33a02c",
    "verde claro": "#b2df8a", "verde oscuro": "#1b5e20",
    "azul": "#1f78b4", "blue": "#1f78b4",
    "azul claro": "#a6cee3", "celeste": "#a6cee3", "azul marino": "#0b2559",
    "amarillo": "#ffd92f", "yellow": "#ffd92f",
    "naranja": "#ff7f00", "anaranjado": "#ff7f00", "orange": "#ff7f00",
    "morado": "#6a3d9a", "purpura": "#6a3d9a", "violeta": "#8e44ad", "purple": "#6a3d9a",
    "rosa": "#f781bf", "rosado": "#f781bf", "pink": "#f781bf",
    "cafe": "#8c510a", "marron": "#8c510a", "brown": "#8c510a",
    "gris": "#969696", "gray": "#969696", "grey": "#969696",
    "negro": "#000000", "black": "#000000",
    "blanco": "#ffffff", "white": "#ffffff",
    "turquesa": "#1abc9c", "cian": "#00bcd4", "cyan": "#00bcd4",
    "dorado": "#d4af37", "beige": "#f5f5dc", "crema": "#fbf6e9", "marfil": "#fffff0", "hueso": "#f4efe6",
    "lila": "#c8b8e0", "lavanda": "#d9d2ea", "gris claro": "#e3e6e8", "gris oscuro": "#4a4f54", "guinda": "#7b1e3a",
    "vino": "#7b1e3a", "verde agua": "#a3dad4", "azul cielo": "#bfe0f2", "salmon": "#f4a58a", "terracota": "#c8694a",
}

_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


_OUT_PATH = re.compile(r"(?:(?<!\w)[A-Za-z]:[\\/](?!/)|\\\\|(?<![\w:/.])(?:~/|/))[^\n\"'«»<>|?*]*?\.(?P<ext>[A-Za-z0-9]{2,7})(?![\w.])")


def path_in(text, extensions=None):
    """La ruta de archivo que escribió la persona («guárdalo en D:/Mapas/ríos.gpkg») o None."""
    for m in _OUT_PATH.finditer(text or ""):
        if extensions is None or m.group("ext").lower() in extensions:
            return m.group().strip()
    return None


def parse_color(value):
    """Convierte nombre de color o hex a '#rrggbb'. Devuelve None si no se reconoce."""
    if value is None:
        return None
    raw = str(value).strip()
    if _HEX.match(raw):
        return raw.lower()
    key = normalize(raw)
    if key in COLORS:
        return COLORS[key]
    m = re.match(r"^(.+?) (?:muy )?(fuerte|intenso|vivo|encendido|oscuro|bajito|claro|clarito|palido|suave)$", key)
    if m and m.group(1) in COLORS:            # «azul fuerte», «verde clarito»
        rgb = [int(COLORS[m.group(1)][i:i + 2], 16) for i in (1, 3, 5)]
        if m.group(2) == "oscuro":
            rgb = [int(c * 0.6) for c in rgb]
        elif m.group(2) in ("bajito", "claro", "clarito", "palido", "suave"):
            rgb = [int(c + (255 - c) * 0.5) for c in rgb]
        return "#%02x%02x%02x" % tuple(rgb)
    match = difflib.get_close_matches(key, COLORS.keys(), n=1, cutoff=0.8)
    return COLORS[match[0]] if match else None
