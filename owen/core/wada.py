"""Paletas de Sanzo Wada («A Dictionary of Color Combinations», 1933–34): 348 combinaciones de 2, 3 y 4 colores.

Datos: proyecto dictionary-of-colour-combinations de Matt DesLauriers (MIT), sobre la recopilación de Dain M. Blodorn
Kim (MIT); créditos completos en resources/palettes/CREDITOS_WADA.md. Este módulo es Python puro (sin QGIS) para
poder probarlo sin abrir QGIS: busca combinaciones por número, nombre de color, familia de color (en es/en/pt/fr) o
carácter («suave», «terroso», «contraste»…), y arma la lista de colores para un mapa (categorías o clases).
"""

import json
import math
import os
import re

from .text import normalize

DATA = os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "palettes", "wada_colores.json")
CREDITS_FILE = os.path.join(os.path.dirname(DATA), "CREDITOS_WADA.md")
CREDIT = ("Paletas: «A Dictionary of Color Combinations», Sanzo Wada (1933–34); valores digitales de Matt "
          "DesLauriers y Dain M. Blodorn Kim (MIT).")
TOTAL = 348

_COLORS = None
_PALETTES = None

# familias de color: clave → palabras que la nombran (es, en, pt, fr; ya sin acentos)
FAMILIES = {
    "rojo": ["rojo", "roja", "rojos", "rojas", "red", "reds", "vermelho", "vermelhos", "rouge", "rouges", "vermelha", "vermelhas", "carmin",
             "escarlata", "bermellon", "vino", "granate"],
    "rosa": ["rosa", "rosas", "rosado", "rosados", "pink", "pinks", "rose", "roses", "salmon", "fucsia"],
    "naranja": ["naranja", "naranjas", "anaranjado", "orange", "oranges", "laranja", "laranjas"],
    "amarillo": ["amarillo", "amarillos", "amarilla", "yellow", "yellows", "amarelo", "amarelos", "jaune", "jaunes", "amarela", "amarelas", "amarillas",
                 "limon"],
    "ocre": ["ocre", "ocres", "ochre", "ocher", "mostaza", "dorado", "dorados", "gold", "golden", "arena", "sand",
             "sable"],
    "cafe": ["cafe", "cafes", "marron", "marrones", "brown", "browns", "marrom", "marrons", "brun", "bruns",
             "terracota", "sepia", "chocolate", "castano"],
    "oliva": ["oliva", "olivo", "olive", "olivas", "caqui", "khaki", "kaki"],
    "verde": ["verde", "verdes", "green", "greens", "vert", "verts", "verte", "vertes"],
    "turquesa": ["turquesa", "turquesas", "turquoise", "aqua", "cian", "cyan", "teal", "aguamarina"],
    "azul": ["azul", "azules", "blue", "blues", "bleu", "bleus", "bleue", "bleues", "marino", "navy", "celeste", "celestes", "indigo",
             "azuis"],
    "morado": ["morado", "morados", "morada", "moradas", "violette", "violettes", "roxa", "roxas", "purpura", "violeta", "violetas", "lila", "lilas", "purple", "purples", "violet",
               "violets", "roxo", "roxos", "mauve", "malva"],
    "gris": ["gris", "grises", "gray", "grey", "grays", "greys", "cinza", "cinzas", "plata", "silver"],
    "negro": ["negro", "negros", "negra", "negras", "noire", "noires", "preta", "pretas", "black", "preto", "pretos", "noir", "noirs"],
    "blanco": ["blanco", "blancos", "blanca", "blancas", "blanche", "blanches", "branca", "brancas", "crema", "cremas", "white", "branco", "brancos", "blanc", "blancs", "beige",
               "marfil", "ivory", "hueso", "cream"],
}
# carácter de la paleta
MOODS = {
    "suave": ["suave", "suaves", "pastel", "pasteles", "soft", "doux", "douce", "douces", "delicado", "delicada", "tenue",
              "apagado", "apagados", "muted", "sobrio", "sobria", "sobrios", "elegante", "discreto"],
    "vivo": ["vivo", "vivos", "viva", "vivas", "intenso", "intensos", "fuerte", "fuertes", "vibrante", "vibrantes",
             "vibrant", "bright", "vif", "vive", "vivid", "saturado", "saturados", "llamativo", "llamativos"],
    "oscuro": ["oscuro", "oscuros", "oscura", "dark", "escuro", "escuros", "sombre", "fonce", "profundo"],
    "claro": ["claro", "claros", "clara", "claras", "light", "clair", "claire", "luminoso", "luminosos"],
    "contraste": ["contraste", "contrastes", "contrast", "contrastante", "contrastantes", "contrastado"],
    "terroso": ["terroso", "terrosos", "terrosa", "tierra", "tierras", "earth", "earthy", "terroso", "terre",
                "terreux", "terreuse", "terreuses", "rustico"],
    "calido": ["calido", "calidos", "calida", "warm", "quente", "quentes", "chaud", "chauds", "chaude", "chaudes"],
    "frio": ["frio", "frios", "fria", "cool", "cold", "frio", "froid", "froids", "froide", "froides"],
    "agua": ["agua", "aguas", "mar", "oceano", "hidrografia", "rios", "water", "sea", "ocean", "eau", "mer"],
    "vegetacion": ["vegetacion", "bosque", "bosques", "selva", "forest", "vegetation", "floresta", "foret"],
}
_GROUPS = {"terroso": ("cafe", "ocre", "oliva", "naranja"), "calido": ("rojo", "naranja", "amarillo", "ocre", "rosa"),
           "frio": ("azul", "turquesa", "verde", "morado"), "agua": ("azul", "turquesa"),
           "vegetacion": ("verde", "oliva")}

FAMILY_LABEL = {"rojo": "rojos", "rosa": "rosas", "naranja": "naranjas", "amarillo": "amarillos", "ocre": "ocres",
                "cafe": "cafés", "oliva": "olivas", "verde": "verdes", "turquesa": "turquesas", "azul": "azules",
                "morado": "morados", "gris": "grises", "negro": "negros", "blanco": "blancos/cremas"}


# ----------------------------------------------------------------------------------------------- color
def hex_to_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(round(v)))) for v in rgb)


def _lin(c):
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gam(c):
    c = 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
    return c * 255.0


_WHITE = (0.95047, 1.0, 1.08883)          # D65


def hex_to_lab(h):
    r, g, b = (_lin(v) for v in hex_to_rgb(h))
    x = 0.4124 * r + 0.3576 * g + 0.1805 * b
    y = 0.2126 * r + 0.7152 * g + 0.0722 * b
    z = 0.0193 * r + 0.1192 * g + 0.9505 * b

    def f(t):
        return t ** (1 / 3.0) if t > 0.008856 else 7.787 * t + 16 / 116.0
    fx, fy, fz = f(x / _WHITE[0]), f(y / _WHITE[1]), f(z / _WHITE[2])
    return (116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz))


def lab_to_hex(lab):
    L, a, b = lab
    fy = (L + 16) / 116.0
    fx, fz = fy + a / 500.0, fy - b / 200.0

    def fi(t):
        return t ** 3 if t ** 3 > 0.008856 else (t - 16 / 116.0) / 7.787
    x, y, z = fi(fx) * _WHITE[0], fi(fy) * _WHITE[1], fi(fz) * _WHITE[2]
    r = 3.2406 * x - 1.5372 * y - 0.4986 * z
    g = -0.9689 * x + 1.8758 * y + 0.0415 * z
    bb = 0.0557 * x - 0.2040 * y + 1.0570 * z
    return rgb_to_hex(tuple(_gam(max(0.0, min(1.0, v))) for v in (r, g, bb)))


def lch(h):
    L, a, b = hex_to_lab(h)
    return L, math.hypot(a, b), math.degrees(math.atan2(b, a)) % 360


def darker(h, factor=0.62):
    """El mismo tono más oscuro (para bordes)."""
    L, a, b = hex_to_lab(h)
    return lab_to_hex((L * factor, a * 0.9, b * 0.9))


def family(h):
    """Familia de un color por su tono en L*C*h (con nombres en español)."""
    L, C, hue = lch(h)
    if C < 9:
        return "blanco" if L > 86 else "negro" if L < 24 else "gris"
    if L > 88 and C < 22:
        return "blanco"
    if hue < 25 or hue >= 350:
        return "rosa" if L > 62 else "rojo"
    if hue < 55:
        if L < 52 and C < 60 and hue > 35:
            return "cafe"
        return "rosa" if L > 75 and C < 35 else "rojo"
    if hue < 78:
        if L < 58:
            return "cafe"
        return "blanco" if L > 82 and C < 28 else "naranja"
    if hue < 103:
        if L < 50:
            return "cafe"
        if L > 84 and C < 30:
            return "blanco"
        return "amarillo" if L > 72 and C > 30 else "ocre"
    if hue < 140:
        return "oliva" if (L < 68 and C < 50) or C < 35 else "verde"
    if hue < 185:
        return "verde"
    if hue < 240:
        return "turquesa"
    if hue < 312:
        return "azul"
    return "rosa" if L > 72 else "morado"


# ----------------------------------------------------------------------------------------------- datos
def colors():
    global _COLORS
    if _COLORS is None:
        with open(DATA, encoding="utf-8") as fh:
            _COLORS = json.load(fh)
        for c in _COLORS:
            c["family"] = family(c["hex"])
            c["L"], c["C"], _h = lch(c["hex"])
    return _COLORS


def palettes():
    """Lista de las 348 combinaciones: {"id": n, "colors": [color…]} en el orden del libro."""
    global _PALETTES
    if _PALETTES is None:
        by = {}
        for c in colors():
            for k in c["combinations"]:
                by.setdefault(k, []).append(c)
        _PALETTES = [{"id": k, "colors": by[k]} for k in sorted(by)]
    return _PALETTES


def palette(pid):
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    for p in palettes():
        if p["id"] == pid:
            return p
    return None


def describe(p):
    return "n.º %d: %s" % (p["id"], " + ".join("%s %s" % (c["name"], c["hex"]) for c in p["colors"]))


# ----------------------------------------------------------------------------------------------- búsqueda
_NUM = re.compile(r"(?:\bwada\s*(?:n\.?\s*[ºo°]?\s*|#|numero\s*)?|#|\bn\.?\s*[ºo°]?\s*|\bnum(?:ero)?\s*|\bnumber\s*|\bno\.?\s*|\bcombina(?:ci|ti|is|ca)\w*\s*(?:de colou?res\s*)?(?:n\.?\s*[ºo°]?\s*)?"
                  r"|\bpaleta\s*(?:n\.?\s*[ºo°]?\s*)?|\bpalette\s*|\bpalet\w*\s*)(\d{1,3})\b")


def number_in(text):
    """Número de combinación pedido («combinación 120», «paleta #45», «n.º 7»)."""
    m = _NUM.search(normalize(text or "").replace("nº", "n.º "))
    if m and 1 <= int(m.group(1)) <= TOTAL:
        return int(m.group(1))
    return None


def terms_in(text):
    """Familias y caracteres nombrados en el texto (claves de FAMILIES y MOODS)."""
    words = set(re.findall(r"[a-z]+", normalize(text or "")))
    fams = [k for k, ws in FAMILIES.items() if words & set(ws)]
    moods = [k for k, ws in MOODS.items() if words & set(ws)]
    return fams, moods


def names_in(text):
    """Nombres de color de Wada citados («Burnt Sienna», «Cerulian Blue»)."""
    n = normalize(text or "")
    return [c["name"] for c in colors() if normalize(c["name"]) in n]


def _score(p, fams, moods, names):
    cs = p["colors"]
    fam_of = [c["family"] for c in cs]
    s = 0.0
    for f in fams:
        hit = fam_of.count(f)
        s += 2.0 * hit / len(cs) if hit else -3.0
    for nm in names:
        s += 3.0 if nm in [c["name"] for c in cs] else -3.0
    Ls = [c["L"] for c in cs]
    Cs = [c["C"] for c in cs]
    meanL, meanC = sum(Ls) / len(Ls), sum(Cs) / len(Cs)
    for m in moods:
        if m == "suave":
            s += (40 - meanC) / 20.0 + (meanL - 60) / 40.0
        elif m == "vivo":
            s += (meanC - 40) / 15.0
        elif m == "oscuro":
            s += (50 - meanL) / 15.0
        elif m == "claro":
            s += (meanL - 65) / 12.0
        elif m == "contraste":
            s += (max(Ls) - min(Ls) - 40) / 15.0
        else:
            group = _GROUPS.get(m, ())
            s += 2.0 * sum(1 for f in fam_of if f in group) / len(cs) - (0.8 if not set(fam_of) & set(group) else 0)
    return s


def find(text="", size=None, limit=8):
    """Combinaciones que mejor responden al texto, la mejor primero. `size`: 2, 3 o 4 colores (estricto)."""
    pid = number_in(text)
    if pid:
        p = palette(pid)
        return [p] if p else []
    fams, moods = terms_in(text)
    names = names_in(text)
    pool = [p for p in palettes() if not size or len(p["colors"]) == int(size)]
    if not (fams or moods or names):
        # sin pistas: las de buen contraste (se ven bien en un mapa), variadas a lo largo del libro
        ranked = sorted(pool, key=lambda p: -(max(c["L"] for c in p["colors"]) - min(c["L"] for c in p["colors"])))
        top = ranked[:max(limit * 6, 30)]
        top.sort(key=lambda p: p["id"])
        step = max(1, len(top) // max(limit, 1))
        return top[::step][:limit]
    scored = sorted(pool, key=lambda p: (-_score(p, fams, moods, names), p["id"]))
    return scored[:limit]


def pick(count, text="", pid=None):
    """Colores (hex) para `count` categorías o capas con la combinación pedida o la mejor para el texto.
    Si la combinación tiene menos colores, se completa con colores que Wada combina con ellos (de otras
    combinaciones que comparten algún color), así el conjunto sigue siendo armónico.
    Devuelve (combinaciones usadas [id…], [hex…], [nombre…])."""
    count = max(1, int(count))
    base = palette(pid) if pid else None
    if base is None:
        size = min(4, max(2, count)) if count <= 4 else None
        found = find(text, size=size, limit=1) or find(text, limit=1) or palettes()[:1]
        base = found[0]
    used, hexes, names = [base["id"]], [], []
    for c in base["colors"]:
        hexes.append(c["hex"])
        names.append(c["name"])
    if len(hexes) >= count:
        return used, hexes[:count], names[:count]
    fams, moods = terms_in(text)
    wanted = set(fams)
    for m in moods:
        wanted |= set(_GROUPS.get(m, ()))
    seen = set(hexes)
    cands, frontier, level = {}, list(base["colors"]), 0
    while frontier and level < 3:               # vecinos: colores que Wada combina con los que ya hay (3 saltos)
        nxt = []
        for c in frontier:
            for k in c["combinations"]:
                p = palette(k)
                if not p or k in used:
                    continue
                used.append(k)
                sc = _score(p, fams, moods, [])
                for d in p["colors"]:
                    if d["hex"] in seen or d["hex"] in cands:
                        continue
                    match = (d["family"] in wanted) if wanted else True
                    cands[d["hex"]] = (0 if match else 1, level, -sc, k, d)
                    nxt.append(d)
        frontier, level = nxt, level + 1
        if wanted and sum(1 for v in cands.values() if v[0] == 0) >= count - len(hexes):
            break
        if not wanted and len(cands) >= count - len(hexes):
            break
    for _m, _l, _s, k, d in sorted(cands.values(), key=lambda v: v[:4]):
        if len(hexes) >= count:
            break
        hexes.append(d["hex"])
        names.append(d["name"])
    used = used[:1] + sorted(set(v[3] for v in cands.values() if v[4]["hex"] in hexes))
    while len(hexes) < count:                  # casi imposible: se repiten aclarados
        h = hexes[len(hexes) % len(base["colors"])]
        L, a, b = hex_to_lab(h)
        hexes.append(lab_to_hex((min(95, L + 12), a * 0.8, b * 0.8)))
        names.append(names[len(names) % len(base["colors"])] + " (claro)")
    return used, hexes, names


def ramp(hexes, count):
    """`count` colores en degradado (de claro a oscuro) entre los colores de una combinación, interpolando en
    L*a*b* para que los pasos se vean parejos: para mapas graduados (coropletas)."""
    labs = sorted((hex_to_lab(h) for h in hexes), key=lambda v: -v[0])
    if count <= 1:
        return [lab_to_hex(labs[0])]
    if len(labs) == 1:
        L, a, b = labs[0]
        labs = [(min(96, L + 30), a * 0.4, b * 0.4), labs[0]]
    out = []
    for i in range(count):
        t = i * (len(labs) - 1) / float(count - 1)
        k = min(int(t), len(labs) - 2)
        u = t - k
        p, q = labs[k], labs[k + 1]
        out.append(lab_to_hex(tuple(p[j] + (q[j] - p[j]) * u for j in range(3))))
    return out


def spread(hexes, count):
    """Como `ramp`, pero siempre con buen contraste entre la primera clase y la última: si los colores de la combinación
    son casi igual de claros, se aclara un extremo y se oscurece el otro sin cambiarles el tono."""
    labs = sorted((hex_to_lab(h) for h in hexes), key=lambda v: -v[0])
    top, low = labs[0][0], labs[-1][0]
    if top < 86:
        labs[0] = (min(93.0, max(top + 12, 86.0)),) + tuple(v * 0.6 for v in labs[0][1:])
        if len(labs) > 1 and top - low < 30:
            labs.insert(1, (top,) + hex_to_lab(max(hexes, key=lambda h: hex_to_lab(h)[0]))[1:])
    if labs[0][0] - low < 45:
        labs[-1] = (max(22.0, labs[0][0] - 48),) + labs[-1][1:]
    return ramp([lab_to_hex(v) for v in labs], count)


def diverging(hexes, middle="#F7F3E8"):
    """Dos colores de la combinación (los de tono más distinto) a los lados de un tono neutro: lo que baja y lo que sube."""
    best, pair = -1.0, (hexes[0], hexes[-1])
    for i, p in enumerate(hexes):
        for q in hexes[i + 1:]:
            a, b = hex_to_lab(p), hex_to_lab(q)
            d = math.hypot(a[1] - b[1], a[2] - b[2])
            if d > best:
                best, pair = d, (p, q)
    ends = []
    for h in pair:
        L, a, b = hex_to_lab(h)
        ends.append(lab_to_hex((min(max(L, 38.0), 60.0), a, b)))
    m = hex_to_lab(middle)
    halves = [lab_to_hex(tuple((x + y) / 2 for x, y in zip(hex_to_lab(h), m))) for h in ends]
    return (ends[0], halves[0], middle, halves[1], ends[1])
