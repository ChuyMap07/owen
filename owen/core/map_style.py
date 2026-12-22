"""Estilos de los mapas para imprimir y compartir (2.48.0): colores, letras, medidas y nombres. Puro, sin QGIS.

`tools/map_design_tools.py` usa esto para armar el layout. Tres estilos: «claro» (el de siempre: blanco y con aire),
«oscuro» (pantallas y presentaciones) y «atlas» (papel crema, títulos con serifa y doble marco). Las capas que todavía
tienen el color al azar de QGIS reciben uno que combina según lo que son (`role_of`); las demás conservan el suyo.
"""

import math
import re

from .text import normalize

SANS = ("Barlow", "Segoe UI", "Helvetica Neue", "Arial")
SERIF = ("Spectral", "Georgia", "Times New Roman")

# page/ink/muted/rule: hoja, texto, texto secundario y filetes. water/land/land_line: contexto alrededor de los datos.
# fills: rellenos para polígonos sin tema reconocido. relief: tintas de altura, de abajo a arriba.
STYLES = {
    "claro": {
        "page": "#FFFFFF", "ink": "#1B2A30", "muted": "#66757B", "rule": "#D5DCDE", "accent": "#0E8A66",
        "map": "#F4F6F6", "water": "#DCE8EE", "land": "#F1F1EC", "land_line": "#CBCFCB", "border": "#FFFFFF",
        "halo": "#FFFFFF", "north": ("#1B2A30", "#A9B4B7"), "title": "sans",
        "fills": ("#E3D9C2", "#BFD3C1", "#E7C7B0", "#C5CDE0", "#DDC6D6", "#CFD8A8"),
        "relief": ("#6FA287", "#B5CC9B", "#EBE3B5", "#D9B27C", "#B0825F", "#F3EEE8"),
        "point": "#C8452F", "line": "#7A6A8A",
    },
    "oscuro": {
        "page": "#14191C", "ink": "#F1F5F4", "muted": "#96A4A8", "rule": "#2F3A3F", "accent": "#34D399",
        "map": "#1A2125", "water": "#10161A", "land": "#20292D", "land_line": "#35424A", "border": "#14191C",
        "halo": "#14191C", "north": ("#F1F5F4", "#5D6B70"), "title": "sans",
        "fills": ("#3B4F55", "#3F5B4E", "#66503F", "#46507A", "#5F4660", "#56603A"),
        "relief": ("#1D4B45", "#3E7359", "#8D9A62", "#C19A5B", "#D9B98C", "#F6EEDF"),
        "point": "#FBBF24", "line": "#A78BBA",
    },
    "atlas": {
        "page": "#FBF6E9", "ink": "#3A2F25", "muted": "#736450", "rule": "#CDBFA3", "accent": "#A5432D",
        "map": "#F6EFDC", "water": "#CFDFDD", "land": "#F1E8D0", "land_line": "#C4B697", "border": "#8E7D62",
        "halo": "#FBF6E9", "north": ("#3A2F25", "#C4B697"), "title": "serif",
        "fills": ("#E8D3A2", "#C9D2A5", "#E5BFA0", "#C3CFCB", "#DDBDB4", "#D6C58A"),
        "relief": ("#8FAE8B", "#C6CE9C", "#EEDFAE", "#DDB57F", "#B98962", "#F8F1E4"),
        "point": "#A5432D", "line": "#7A5C46",
    },
}

_STYLE_WORDS = (
    ("oscuro", r"oscur\w*|negr[oa]|noche|nocturn\w*|dark|black|night|escur\w*|pret[oa]|sombre|noir\w*"),
    ("atlas", r"atlas|clasic\w*|antigu\w*|vintage|crema|papel|libro|classic\w*|old|cream|antig\w*|ancien\w*|classique"),
    ("claro", r"clar[oa]|blanc[oa]|modern\w*|limpi[oa]|minimalist\w*|sencill\w*|light|white|clean|brancos?|limp[oa]|"
              r"clair\w*|blanche?|epure\w*"),
)

# Medidas para pantalla (mm): el texto se ve más grande que en papel porque se miran en un teléfono.
SCREENS = {"cuadrado": (180.0, 180.0), "historia": (135.0, 240.0), "presentacion": (270.0, 151.875)}
_SCREEN_WORDS = (
    ("historia", r"historias?|stor(?:y|ies)|reels?|tiktok"),
    ("presentacion", r"presentacion(?:es)?|diapositivas?|laminas? de powerpoint|power ?point|16\s*[:x]\s*9|slides?|"
                     r"presentation|apresentac\w*|diapositives?"),
    ("cuadrado", r"cuadrad[oa]|instagram|facebook|linkedin|redes(?: sociales)?|publicacion|social(?: media)?|square|"
                 r"quadrad[oa]|redes sociais|reseaux(?: sociaux)?|carre"),
)


def parse_style(text, default="claro"):
    """«modo oscuro», «dark», «tipo atlas antiguo» → clave de STYLES."""
    n = normalize(str(text or ""))
    for key, rx in _STYLE_WORDS:
        if re.search(r"\b(?:%s)\b" % rx, n):
            return key
    return default


def parse_screen(text):
    """«instagram», «cuadrado», «16:9» → (nombre, (ancho, alto)) o None si es una hoja de papel."""
    n = normalize(str(text or ""))
    for key, rx in _SCREEN_WORDS:
        if re.search(r"\b(?:%s)\b" % rx, n):
            return key, SCREENS[key]
    return None


# ------------------------------------------------------------------------------------------------ qué es cada capa
_ROLES = (
    ("contour", r"curvas?(?: de nivel)?|contours?|isolines?|courbes?|isohipsas?"),
    ("river", r"rios?|rivers?|corrientes?|arroyos?|hidro\w*|streams?|canal(?:es)?|cauces?|rivieres?|cours d eau|"
              r"drenaj\w*|escurrimientos?"),
    ("water", r"lagos?|lagunas?|presas?|embalses?|cuerpos? de agua|lakes?|water|agua|mar|oceano|sea|lacs?|represas?"),
    ("road", r"carreteras?|caminos?|calles?|vialidad\w*|vias?|roads?|streets?|highways?|autopistas?|rutas?|routes?|"
             r"rues?|estradas?|ruas?|ferrocarril\w*|railways?"),
    ("green", r"areas? (?:naturales )?protegidas?|anp|parques?|bosques?|vegetacion|protected|parks?|forests?|reservas?"),
    ("building", r"edific\w*|construccion\w*|manzanas?|buildings?|batiments?|predios?"),
    ("limit", r"limites?|fronteras?|perimetro|boundar(?:y|ies)|borders?|frontieres?|contorno"),
    ("quake", r"sismos?|epicentros?|earthquakes?|seismes?"),
)
ROLE_COLOR = {      # papel de la capa → (claro, oscuro, atlas)
    "contour": ("#B08D63", "#7D6B50", "#A67B4F"), "river": ("#4C95BD", "#4FA3C7", "#5B8C98"),
    "water": ("#A9CFE2", "#24485A", "#A9CBCB"), "road": ("#C77B4A", "#D08B5B", "#A5432D"),
    "green": ("#A9CBA0", "#35604A", "#B4C48E"), "building": ("#C9BFB2", "#4A5358", "#CDB99A"),
    "limit": ("#6B7A80", "#8A999E", "#6B5B47"), "quake": ("#C8452F", "#FB7185", "#A5432D"),
}


def role_of(name):
    """Papel de la capa según su nombre: «Ríos de Colima» → river; None si no se reconoce."""
    n = normalize(str(name or "").replace("_", " "))
    for key, rx in _ROLES:
        if re.search(r"\b(?:%s)\b" % rx, n):
            return key
    return None


def role_color(role, style):
    return ROLE_COLOR[role][("claro", "oscuro", "atlas").index(style)] if role in ROLE_COLOR else None


def is_elevation(name):
    """¿El ráster es un modelo de elevación (y no su pendiente o su sombreado)?"""
    n = normalize(str(name or "").replace("_", " ").replace("-", " "))
    if re.search(r"\b(?:pendientes?|slope|sombra\w*|hillshade|orientacion|aspect|curvatura|rugosidad|tpi|tri|twi)\b", n):
        return False
    return bool(re.search(r"\b(?:mde|mdt|mds|dem|dtm|dsm|cem\w*|srtm|copernicus|elevacion\w*|elevation|altitud\w*|"
                          r"altimetria|relieve|relief|relevo)\b", n))


# ------------------------------------------------------------------------------------------------------------ textos
def _num(value, lang, decimals):
    s = "{:,.{d}f}".format(value, d=decimals)
    if lang == "en":
        return s
    return s.replace(",", "\u202f") if lang in (None, "es") else s.replace(",", "\u202f").replace(".", ",")


def range_label(low, high, lang=None, unit=""):
    """Etiqueta de una clase: (731391, 1664240.4) → «731 391 – 1 664 240»; los decimales sólo si hacen falta."""
    span = abs(high - low)
    if not (math.isfinite(low) and math.isfinite(high)):
        return ""
    whole = float(low).is_integer() and float(high).is_integer()
    decimals = 0 if whole or span >= 20 else 1 if span >= 2 else 2 if span >= 0.05 else 4
    text = "%s – %s" % (_num(low, lang, decimals), _num(high, lang, decimals))
    return text + (" " + unit if unit else "")


_AUTO_LABEL = re.compile(r"^\s*-?[\d., \u00a0\u202f]+(?:e[+-]?\d+)?\s*(?:-|–|a|to)\s*-?[\d., \u00a0\u202f]+"
                         r"(?:e[+-]?\d+)?\s*$", re.I)


def is_auto_label(label):
    """¿La etiqueta de la clase sólo tiene los dos números que pone QGIS? (si alguien escribió algo, se respeta)."""
    return bool(_AUTO_LABEL.match(str(label or "")))


def wrap(text, chars):
    """Parte un nombre largo en renglones de `chars` letras como máximo (la leyenda de QGIS no lo hace sola)."""
    import textwrap
    return "\n".join(textwrap.wrap(str(text), max(8, int(chars)), break_long_words=False)) or str(text)


_FINE = (1, 1.1, 1.2, 1.25, 1.3, 1.4, 1.5, 1.6, 1.75, 1.8, 2, 2.2, 2.5, 2.75, 3, 3.3, 3.5, 4, 4.5, 5, 5.5, 6, 6.5, 7,
         7.5, 8, 9, 10)


def fine_scale(denominator):
    """Escala redonda pero cercana (para que el mapa llene su lugar): 13 420 000 → 14 000 000."""
    d = float(denominator)
    if not math.isfinite(d) or d <= 0:
        return None
    mag = 10 ** math.floor(math.log10(d))
    return next(int(round(s * mag)) for s in _FINE if s * mag >= d * 0.999)


# ------------------------------------------------------------------------------------------------------------ medidas
def unit(pw, ph, screen=False):
    """Factor de tamaño de letras y espacios: 1 en carta; crece con la hoja, y en pantalla el texto va más grande."""
    k = min(max(min(pw, ph) / 215.9, 0.62), 4.0)
    return min(max(min(pw, ph) / 215.9, 0.55), 1.0) * 1.45 if screen else k


def frames(pw, ph, k=1.0, subtitle=False, inset=True, title_lines=1, rows=6):
    """Rectángulos (x, y, ancho, alto en mm) de cada bloque. Horizontal: columna a la derecha;
    vertical: abajo, con el alto que piden los `rows` renglones de la simbología."""
    m = 12.0 * k
    gap = 6.0 * k
    head = (9.0 + 9.5 * title_lines + (6.5 if subtitle else 0.0)) * k
    foot = 7.5 * k
    w = pw - 2 * m
    out = {"accent": (m, m, 14.0 * k, 1.3 * k), "title": (m, m + 3.6 * k, w, 9.8 * title_lines * k)}
    if subtitle:
        out["subtitle"] = (m, m + (4.0 + 9.6 * title_lines) * k, w, 6.0 * k)
    top = m + head
    bottom = ph - m - foot
    out["rule"] = (m, bottom + 3.4 * k, w, 0.0)
    out["source"] = (m, bottom + 4.6 * k, w * 0.62, foot - 4.0 * k)
    out["made"] = (m + w * 0.64, bottom + 4.6 * k, w * 0.36, foot - 4.0 * k)
    if pw > ph * 1.05:
        side = min(max(56.0 * k, w * 0.22), w * 0.34)
        out["map"] = (m, top, w - side - gap, bottom - top)
        x = m + w - side
        scale_h = 15.0 * k
        inset_h = min(side * 0.72, (bottom - top) * 0.34) if inset else 0.0
        out["scale"] = (x, bottom - scale_h, side, scale_h)
        if inset:
            out["inset"] = (x, bottom - scale_h - 5.0 * k - inset_h, side, inset_h)
        end = bottom - scale_h - 5.0 * k - (inset_h + 5.0 * k if inset else 0.0)
        out["legend"] = (x, top, side, end - top)
        out["side"] = "right"
    else:
        band = min(max((50.0 if inset else 24.0) * k, (rows * 5.7 + 3.0) * k), (bottom - top) * 0.36)
        out["map"] = (m, top, w, bottom - top - band - gap)
        y = bottom - band
        right = w * 0.36
        x = m + w - right
        out["legend"] = (m, y, w - right - gap, band)
        out["scale"] = (x, bottom - 15.0 * k, right, 15.0 * k)
        if inset:
            out["inset"] = (x, y, right, band - 19.0 * k)
        out["side"] = "bottom"
    mx, my, mw, _mh = out["map"]
    s = 11.0 * k
    out["north"] = (mx + mw - s - 2.5 * k, my + 3.0 * k, s, s * 1.4)
    return out
