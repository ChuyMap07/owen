"""Tamaños de hoja (mm, vertical) y cálculo de guías. Puro, sin QGIS."""

from .text import normalize

PAPER_SIZES = {
    "carta": (215.9, 279.4),
    "oficio": (215.9, 340.0),      # oficio México
    "legal": (215.9, 355.6),
    "doble carta": (279.4, 431.8),
    "a5": (148.0, 210.0), "a4": (210.0, 297.0), "a3": (297.0, 420.0),
    "a2": (420.0, 594.0), "a1": (594.0, 841.0), "a0": (841.0, 1189.0),
}
ALIASES = {
    "letter": "carta", "carta": "carta",
    "oficio": "oficio", "folio": "oficio",
    "legal": "legal", "tabloide": "doble carta", "tabloid": "doble carta", "doble carta": "doble carta",
    "ledger": "doble carta", "11x17": "doble carta",
}

LANDSCAPE = ("horizontal", "orizontal", "horisontal", "apaisada", "apaisado", "landscape", "paisaje", "acostada", "acostado")
PORTRAIT = ("vertical", "portrait", "retrato", "parada", "parado")


def parse_paper(name):
    """'Carta' -> ('carta', (215.9, 279.4)); None si no se reconoce."""
    key = normalize(name).replace("tamano", "").strip()
    key = ALIASES.get(key, key)
    if key in PAPER_SIZES:
        return key, PAPER_SIZES[key]
    return None


def parse_orientation(text):
    n = normalize(text or "")
    if any(w in n for w in LANDSCAPE):
        return "horizontal"
    if any(w in n for w in PORTRAIT):
        return "vertical"
    return None


def oriented(size, orientation):
    w, h = size
    short, long_ = min(w, h), max(w, h)
    return (long_, short) if orientation == "horizontal" else (short, long_)


EDGES = ("top", "bottom", "left", "right")


def guide_positions(width, height, offsets, edges=EDGES):
    """Devuelve [('horizontal'|'vertical', posición_mm)] para las guías pedidas.

    Las guías horizontales (líneas a lo ancho) se miden en Y desde arriba;
    las verticales en X desde la izquierda.
    """
    out = []
    for off in offsets:
        off = float(off)
        if "top" in edges:
            out.append(("horizontal", off))
        if "bottom" in edges:
            out.append(("horizontal", round(height - off, 4)))
        if "left" in edges:
            out.append(("vertical", off))
        if "right" in edges:
            out.append(("vertical", round(width - off, 4)))
    seen, unique = set(), []
    for item in out:
        if item not in seen and 0 <= item[1] <= (height if item[0] == "horizontal" else width):
            seen.add(item)
            unique.append(item)
    return unique


ANCHORS = {
    "arriba-izquierda": (0, 0), "arriba-centro": (0.5, 0), "arriba-derecha": (1, 0),
    "centro-izquierda": (0, 0.5), "centro": (0.5, 0.5), "centro-derecha": (1, 0.5),
    "abajo-izquierda": (0, 1), "abajo-centro": (0.5, 1), "abajo-derecha": (1, 1),
}
_ANCHOR_WORDS = {
    "arriba": ("arriba", "superior", "top"), "abajo": ("abajo", "inferior", "bottom"),
    "izquierda": ("izquierd", "left"), "derecha": ("derech", "right"),
}


def parse_anchor(text):
    """'esquina inferior derecha' -> 'abajo-derecha'; None si no se reconoce."""
    n = normalize(text or "").replace("_", " ").replace("-", " ")
    if not n:
        return None
    vert = next((k for k in ("arriba", "abajo") if any(w in n for w in _ANCHOR_WORDS[k])), "centro")
    horiz = next((k for k in ("izquierda", "derecha") if any(w in n for w in _ANCHOR_WORDS[k])), "centro")
    if vert == "centro" and horiz == "centro":
        return "centro" if "centr" in n or "medio" in n else None
    if horiz == "centro":
        return "%s-centro" % vert
    return "%s-%s" % (vert, horiz)


def anchor_position(page_w, page_h, item_w, item_h, anchor, margin=10.0):
    """Esquina superior izquierda (x, y) en mm para colocar un elemento según el ancla."""
    fx, fy = ANCHORS.get(anchor or "centro", (0.5, 0.5))
    x = margin + fx * (page_w - 2 * margin - item_w)
    y = margin + fy * (page_h - 2 * margin - item_h)
    return round(max(0.0, x), 2), round(max(0.0, y), 2)


def nice_interval(span, lines=4):
    """Intervalo «redondo» (1, 2, 2.5, 5 x 10^n) para unas `lines` divisiones de `span`."""
    import math
    if not span or not math.isfinite(span) or span <= 0:
        return 1.0
    raw = span / float(lines)
    mag = 10 ** math.floor(math.log10(raw))
    for factor in (1, 2, 2.5, 5, 10):
        if raw <= factor * mag:
            return float(factor * mag)
    return float(10 * mag)
