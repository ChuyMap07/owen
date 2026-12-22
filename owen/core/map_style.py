"""Estilos de los mapas para imprimir y compartir (2.48.0): colores, letras, medidas y nombres. Puro, sin QGIS.

`tools/map_design_tools.py` usa esto para armar el layout. Estilos: «claro» (el de siempre: blanco y con aire), «oscuro»
(pantallas y presentaciones) y «atlas» (papel crema, títulos con serifa, doble marco y líneas de agua). Desde 2.49.0,
con ideas de la cartografía de John Nelson hechas con código propio: «pastel» (mapas estadísticos), «brillo» (líneas y
puntos que resplandecen), «recorte» (papel recortado con sombra), «académico» (contornos finos y coordenadas) y «suizo» (relieve con luz cálida y bruma). Las capas que todavía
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
        "point": "#C8452F", "line": "#7A6A8A", "coast": "suave",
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
        "point": "#A5432D", "line": "#7A5C46", "coast": "lineas",
    },
    "pastel": {
        "page": "#FFFFFF", "ink": "#2F3550", "muted": "#6A7089", "rule": "#DEE1EB", "accent": "#8877C0",
        "map": "#F6F7FB", "water": "#EAF1F9", "land": "#F6F4EE", "land_line": "#D9D6CC", "border": "#FFFFFF",
        "halo": "#FFFFFF", "north": ("#2F3550", "#B9BDD0"), "title": "sans",
        "fills": ("#A9CBE8", "#FBE59A", "#B5DDB0", "#CDB8E4", "#F7C6B0", "#A3DAD4"),
        "relief": ("#A8D5BA", "#D6E8B5", "#FAF0BC", "#E3CDE3", "#B7A6D8", "#F4F1FA"),
        "point": "#7C67BC", "line": "#6E9CCF", "like": "claro", "recolor": True, "coast": "suave", "ranking": True,
    },
    "brillo": {
        "page": "#0B0F1A", "ink": "#EEF3FF", "muted": "#8590AD", "rule": "#232B40", "accent": "#5EEAD4",
        "map": "#0E1322", "water": "#090D17", "land": "#131A2B", "land_line": "#2B3754", "border": "#0E1322",
        "halo": "#0B0F1A", "north": ("#EEF3FF", "#4A5676"), "title": "sans",
        "fills": ("#16233A", "#1A2A3A", "#221F3C", "#142B33", "#2A2036", "#1C2B2A"),
        "relief": ("#0C1B2E", "#143A52", "#1E6470", "#4FA08B", "#C9D98A", "#FFFBE0"),
        "ramp": ("#17213B", "#24457A", "#2A7FA8", "#45C4B0", "#EAF7A1"),
        "point": "#FFD166", "line": "#5EEAD4", "like": "oscuro", "recolor": True, "effect": "glow",
        "edge": "#6C8CFF",
    },
    "recorte": {
        "page": "#F4EFE6", "ink": "#33302B", "muted": "#6A645B", "rule": "#DAD1C2", "accent": "#C65D42",
        "map": "#DCE9EA", "water": "#C6DEE2", "land": "#FBF7EE", "land_line": "#E2D9C8", "border": "#FFFFFF",
        "halo": "#FFFDF8", "north": ("#33302B", "#BEB3A2"), "title": "sans",
        "fills": ("#F2CC8F", "#A7C9A4", "#EBA58C", "#A9BFD6", "#D3B5CF", "#D9CF9B"),
        "relief": ("#8DB99B", "#C3D3A0", "#F2E3B3", "#E5B98A", "#C98D6B", "#FBF7EE"),
        "point": "#D1495B", "line": "#4F8A8B", "like": "claro", "effect": "paper",
    },
    "academico": {
        "page": "#FFFFFF", "ink": "#1D1D22", "muted": "#5C5C66", "rule": "#C9C9D2", "accent": "#4B4B7A",
        "map": "#FFFFFF", "water": "#FFFFFF", "land": "#E8E7EC", "land_line": "#A3A1AE", "border": "#3A3A44",
        "halo": "#FFFFFF", "north": ("#1D1D22", "#B4B2C2"), "title": "serif",
        "fills": ("#96CDE6", "#F6DF7C", "#9AD3AC", "#CFC6E6", "#F6CDB4", "#FBF6CE"),
        "relief": ("#A8D5BA", "#D6E8B5", "#FAF0BC", "#EBCB9A", "#CFA07C", "#F6F1EC"),
        "point": "#B23A48", "line": "#3F6FA3", "like": "claro", "recolor": True, "grid": True,
    },
    "suizo": {
        "page": "#FCFBF7", "ink": "#2B3440", "muted": "#626B78", "rule": "#D9DAD3", "accent": "#C96F4A",
        "map": "#EEF1EE", "water": "#C9DDE8", "land": "#EEF0E6", "land_line": "#C3C8BC", "border": "#FBFAF4",
        "halo": "#FCFBF7", "north": ("#2B3440", "#AEB6BE"), "title": "serif",
        "fills": ("#DDE3C4", "#C6D8CC", "#EBD6BC", "#CBD5E3", "#DCCBDA", "#E6DFB4"),
        "relief": ("#A9C6B8", "#C7D6B0", "#E9E4B8", "#F2D3A4", "#E8B48E", "#FBF3EA"),
        "point": "#B4472E", "line": "#5E7487", "like": "claro", "effect": "swiss", "coast": "suave",
    },
}

_STYLE_WORDS = (
    ("brillo", r"brillo\w*|brillantes?|luminos\w*|luciernagas?|neon|firefly|glow\w*|resplandec\w*|lumineu\w*|vagalumes?"),
    ("recorte", r"recort(?:e|es|ado|ada) de papel|papel recortado|recorte|collage|paper ?cut\w*|cut ?out|papercut|"
                r"papier (?:decoupe|coupe)|recortado"),
    ("suizo", r"suiz[oa]|imhof|swiss|suic[oa]|suisse|alpin[oa]"),
    ("academico", r"academic[oa]s?|tesis|cientific[oa]s?|escolar(?:es)?|academique|thesis|scientific|scholarly|"
                  r"con coordenadas"),
    ("pastel", r"pastel(?:es)?|estadistic[oa]|statistical|statistique|estatistic[oa]"),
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

GLOW_COLOR = {"contour": "#7A6BD8", "river": "#4CC9F0", "water": "#12314A", "road": "#FF9F5A", "green": "#17423A",
              "limit": "#8AA0D8", "quake": "#FF5D8F"}


def role_of(name):
    """Papel de la capa según su nombre: «Ríos de Colima» → river; None si no se reconoce."""
    n = normalize(str(name or "").replace("_", " "))
    for key, rx in _ROLES:
        if re.search(r"\b(?:%s)\b" % rx, n):
            return key
    return None


def role_color(role, style):
    like = STYLES[style].get("like", style)
    if style == "brillo" and role in GLOW_COLOR:
        return GLOW_COLOR[role]
    return ROLE_COLOR[role][("claro", "oscuro", "atlas").index(like)] if role in ROLE_COLOR else None


def layer_color(role, st, style):
    """Color de la capa según lo que es; con paleta de Wada manda la paleta (`with_palette`)."""
    return st["roles"].get(role) if "roles" in st else role_color(role, style)


_NEAR = {"river": ("azul", "turquesa"), "water": ("azul", "turquesa"), "green": ("verde", "oliva"),
         "road": ("rojo", "naranja", "cafe", "ocre"), "contour": ("cafe", "ocre", "naranja"),
         "quake": ("rojo", "naranja", "rosa"), "building": ("gris", "ocre", "blanco"), "limit": ("gris", "negro")}


def with_palette(style, spec):
    """Estilo con los colores de una combinación de Sanzo Wada. `spec`: número («120») o cómo son («azules suaves»).
    Devuelve (estilo nuevo, texto para el mensaje); ValueError si el número no existe.

    Rellenos, clases, líneas, puntos y detalles salen de la combinación (y de colores que Wada junta con ella). El agua
    sólo cambia si la combinación trae un azul: un río café se lee como camino."""
    from . import wada
    spec = str(spec or "").strip()
    pid = int(spec) if spec.isdigit() else wada.number_in(spec)
    if pid is not None and wada.palette(pid) is None:
        raise ValueError("Las combinaciones de Wada van del 1 al %d." % wada.TOTAL)
    st = dict(STYLES[style])
    dark = st.get("like", style) == "oscuro"
    used, hexes, _names = wada.pick(6, "" if pid else spec, pid)
    base = wada.palette(used[0])
    own = [c["hex"] for c in base["colors"]]

    def light(h, low, high):
        L, a, b = wada.hex_to_lab(h)
        return h if low <= L <= high else wada.lab_to_hex((min(max(L, low), high), a, b))

    def chroma(h):
        return wada.lch(h)[1]
    soft = sorted(own, key=lambda h: -wada.lch(h)[0]) + [h for h in hexes if h not in own]
    strong = sorted(own, key=lambda h: (wada.lch(h)[0] if dark else -wada.lch(h)[0]) * 0.6 + chroma(h) * 0.5, reverse=True)
    ends = (62, 92) if dark else (22, 55)           # lo que va encima se distingue del fondo
    if style != "brillo":                           # ahí los rellenos se quedan oscuros: lo que luce son los bordes
        st["fills"] = tuple(light(h, 24, 72) if dark else light(h, 45, 95) for h in soft)
    st["coast_line"] = STYLES[style]["line"]
    st["line"], st["point"] = light(strong[0], *ends), light(strong[min(1, len(strong) - 1)], *ends)
    st["accent"] = light(max(own, key=chroma), *ends)
    if "edge" in st:
        st["edge"] = st["accent"]
    steps = wada.spread(own, 5)
    if dark:                                        # todas las clases se aclaran por igual: cortarlas empataría las más oscuras
        labs = [wada.hex_to_lab(h) for h in reversed(steps)]
        low, high = labs[0][0], labs[-1][0]
        up = max(0.0, 24 - low)
        labs = [(v[0] + up * (high - v[0]) / max(high - low, 1), v[1], v[2]) for v in labs]
        st["ramp"] = tuple(wada.lab_to_hex(v) for v in labs)
    else:
        st["ramp"] = tuple(steps)
    st["relief"] = tuple(light(h, 28 if dark else 48, 96) for h in reversed(steps)) + ("#FBF8F1",)
    st["diverging"] = wada.diverging(own, st["map"] if dark else "#F7F3E8")
    st["wada"], st["recolor"] = {"id": base["id"], "spec": "" if pid else spec, "dark": dark}, True
    st["roles"] = {}
    for role, families in _NEAR.items():
        hit = [h for h in hexes if wada.family(h) in families]
        if hit:
            area = role in ("water", "green", "building")
            st["roles"][role] = light(hit[0], *((20, 45) if dark else (60, 90))) if area else light(hit[0], *ends)
        elif role in ("river", "water"):
            st["roles"][role] = role_color(role, style)
    return st, wada.describe(base)


def palette_categories(st, count):
    """Colores para grupos con la combinación de `with_palette`."""
    from . import wada
    info = st["wada"]
    colors = wada.pick(count, info["spec"], info["id"])[1]
    if not info["dark"]:
        return colors
    out = []
    for h in colors:                                # sobre fondo oscuro, un color muy oscuro no se ve
        L, a, b = wada.hex_to_lab(h)
        out.append(h if L >= 45 else wada.lab_to_hex((45 + L * 0.3, a, b)))
    return out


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


def number(value, lang=None, decimals=0):
    """Número con miles separados según el idioma."""
    return _num(value, lang, decimals)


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
