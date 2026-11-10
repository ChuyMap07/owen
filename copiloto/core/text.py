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
    "dorado": "#d4af37", "beige": "#f5f5dc",
}

_HEX = re.compile(r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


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
    match = difflib.get_close_matches(key, COLORS.keys(), n=1, cutoff=0.8)
    return COLORS[match[0]] if match else None
