"""Revisor cartográfico (A1 del diagnóstico): la parte que no necesita QGIS.

«Revisa mi mapa» revisa lo que un profesor de cartografía revisaría en un mapa de un alumno:

- elementos del layout: título, escala, norte, leyenda y fuente (y textos de relleno como «Lorem ipsum»);
- SRC apto para medir (no grados, no Web Mercator para escala o áreas);
- colores difíciles de distinguir, también para daltonismo (protanopía, deuteranopía, tritanopía);
- rampas graduadas que no van de claro a oscuro (arcoíris);
- etiquetas encimadas o que no caben;
- leyenda con nombres de archivo o de campo («curva_nivel50_l», «CVE_MUN») en vez de texto, o con muchos decimales.

Aquí están las cuentas (color en CIE L*a*b*, ΔE2000, simulación de daltonismo de Machado et al. 2009) y las reglas de
nombres y textos; la parte de QGIS está en tools/review_tools.py. Todo en español: los mensajes se traducen al
mostrarlos (scripts/tr_curso_24.py).
"""

import json
import math
import re

# ------------------------------------------------------------------------------------------------------- color
# Okabe e Ito (2008): 8 colores que se distinguen con cualquier tipo de daltonismo. Para polígonos el negro se
# cambia por gris (un polígono negro tapa todo).
OKABE_ITO = ["#E69F00", "#56B4E9", "#009E73", "#F0E442", "#0072B2", "#D55E00", "#CC79A7", "#000000"]
OKABE_ITO_FILL = OKABE_ITO[:7] + ["#999999"]

CVD_NAMES = {"protan": "protanopía (no ve el rojo)", "deutan": "deuteranopía (no ve el verde)",
             "tritan": "tritanopía (no ve el azul, poco común)"}

# Machado, Oliveira y Fernandes (2009), severidad 1.0, sobre RGB lineal
_CVD = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}

# Dos colores de un mapa con ΔE2000 menor que esto se confunden (a tamaño de mapa, no de muestra grande).
CLOSE = 8.0
RAMP_CLOSE = 4.0     # clases vecinas de una rampa graduada


def hex_to_rgb(color):
    """«#a1b2c3» o (r, g, b) 0–255 → (r, g, b) 0–255."""
    if isinstance(color, (tuple, list)):
        return tuple(int(c) for c in color[:3])
    s = str(color).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def _lin(c):
    c = c / 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _gamma(c):
    c = min(1.0, max(0.0, c))
    return 255.0 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055)


def simulate(color, kind):
    """El color como lo ve una persona con ese tipo de daltonismo (protan, deutan o tritan)."""
    r, g, b = (_lin(c) for c in hex_to_rgb(color))
    m = _CVD[kind]
    return tuple(round(_gamma(row[0] * r + row[1] * g + row[2] * b)) for row in m)


def lab(color):
    r, g, b = (_lin(c) for c in hex_to_rgb(color))
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = (0.2126729 * r + 0.7151522 * g + 0.0721750 * b)
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def delta_e(c1, c2):
    """Diferencia de color CIEDE2000 (≈2 apenas se nota; >10 claramente distintos)."""
    L1, a1, b1 = lab(c1)
    L2, a2, b2 = lab(c2)
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
    Cm = (C1 + C2) / 2
    G = 0.5 * (1 - math.sqrt(Cm ** 7 / (Cm ** 7 + 25 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360
    h2p = math.degrees(math.atan2(b2, a2p)) % 360
    dL, dC = L2 - L1, C2p - C1p
    if C1p * C2p == 0:
        dh = 0.0
    else:
        dh = h2p - h1p
        if dh > 180:
            dh -= 360
        elif dh < -180:
            dh += 360
    dH = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dh / 2))
    Lm, Cmp = (L1 + L2) / 2, (C1p + C2p) / 2
    if C1p * C2p == 0:
        hm = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hm = (h1p + h2p) / 2
    else:
        hm = (h1p + h2p + 360) / 2 if h1p + h2p < 360 else (h1p + h2p - 360) / 2
    T = (1 - 0.17 * math.cos(math.radians(hm - 30)) + 0.24 * math.cos(math.radians(2 * hm)) +
         0.32 * math.cos(math.radians(3 * hm + 6)) - 0.20 * math.cos(math.radians(4 * hm - 63)))
    dtheta = 30 * math.exp(-((hm - 275) / 25) ** 2)
    Rc = 2 * math.sqrt(Cmp ** 7 / (Cmp ** 7 + 25 ** 7))
    Sl = 1 + 0.015 * (Lm - 50) ** 2 / math.sqrt(20 + (Lm - 50) ** 2)
    Sc = 1 + 0.045 * Cmp
    Sh = 1 + 0.015 * Cmp * T
    Rt = -math.sin(math.radians(2 * dtheta)) * Rc
    return math.sqrt((dL / Sl) ** 2 + (dC / Sc) ** 2 + (dH / Sh) ** 2 + Rt * (dC / Sc) * (dH / Sh))


def closest_pair(items, kind=None):
    """(ΔE, etiqueta1, etiqueta2) del par de colores más parecido; items = [(etiqueta, color)]."""
    best = None
    cols = [(lbl, simulate(c, kind) if kind else hex_to_rgb(c)) for lbl, c in items]
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            d = delta_e(cols[i][1], cols[j][1])
            if best is None or d < best[0]:
                best = (d, cols[i][0], cols[j][0])
    return best


def palette_problems(items, limit=CLOSE):
    """Colores de una capa categorizada (o de varias capas del mismo tipo) que se confunden.

    Devuelve {"normal": (ΔE, a, b) o None, "cvd": {tipo: (ΔE, a, b)}}: el par más parecido a simple vista si está
    por debajo del límite, y para cada tipo de daltonismo el par que se confunde (sólo si a simple vista sí se
    distinguían)."""
    out = {"normal": None, "cvd": {}}
    if len(items) < 2:
        return out
    normal = closest_pair(items)
    if normal and normal[0] < limit:
        out["normal"] = normal
        return out
    for kind in ("deutan", "protan", "tritan"):
        p = closest_pair(items, kind)
        if p and p[0] < limit:
            out["cvd"][kind] = p
    return out


def ramp_problems(colors):
    """Rampa de una capa graduada, de la clase menor a la mayor: {"monotonic": ¿va de claro a oscuro (o al revés)
    sin regresar?, "close": (ΔE, i, j) de dos clases vecinas casi iguales, o None}."""
    if len(colors) < 3:
        return {"monotonic": True, "close": None}
    L = [lab(c)[0] for c in colors]
    steps = [b - a for a, b in zip(L, L[1:])]
    ups = sum(1 for s in steps if s > 3)
    downs = sum(1 for s in steps if s < -3)
    close = None
    for i in range(len(colors) - 1):
        d = delta_e(colors[i], colors[i + 1])
        if d < RAMP_CLOSE and (close is None or d < close[0]):
            close = (d, i + 1, i + 2)
    return {"monotonic": not (ups and downs), "close": close}


# ------------------------------------------------------------------------------------------------------ textos
_EXT = re.compile(r"\.(?:shp|gpkg|tif{1,2}|geojson|json|kml|kmz|csv|dbf|sqlite|gml|asc|img|jp2|vrt)\b", re.I)
_DEFAULT_OUT = re.compile(r"^(?:output|salida|resultado|buffered|clipped|reprojected|dissolved|intersection|union|"
                          r"difference|centroids|fixed geometries|recortad[oa]|reproyectad[oa]|disuelt[oa]|"
                          r"layer|capa|nueva capa(?: temporal)?|new scratch layer|temp\w*)(?:[ _]?\d+)?$", re.I)


def looks_like_field(name):
    """¿El nombre parece de archivo o de campo y no un texto para la leyenda? «curva_nivel50_l», «CVE_MUN»,
    «municipios.shp», «Buffered», «output_3» → sí; «Curvas de nivel», «Municipios de Jalisco» → no."""
    s = str(name or "").strip()
    if not s:
        return True
    if _EXT.search(s) or _DEFAULT_OUT.match(s):
        return True
    if " " not in s and "_" in s.strip("_"):
        return True
    if " " not in s and re.search(r"[a-z][A-Z]", s):
        return True                       # «usoSuelo»
    return False


def pretty_name(name):
    """Nombre para la leyenda: «curva_nivel50_l» → «Curvas de nivel»; «uso_suelo_2020.shp» → «Uso suelo 2020»;
    «CVE_MUN» → «Cve mun»."""
    s = _EXT.sub("", str(name or "").strip())
    try:
        from . import inegi
        key, geom = inegi.layer_key(s + ".shp")
        if geom:
            prefix, label, _w = inegi.theme_of(key)
            if prefix != key or label != key.replace("_", " ").strip().capitalize():
                return label
    except Exception:  # noqa: BLE001
        pass
    s = re.sub(r"_(?:l|a|p|pt|ln|pol)$", "", s, flags=re.I)
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s)
    s = re.sub(r"[_\s]+", " ", s).strip()
    if not s:
        return str(name)
    if s.isupper() or s.islower():
        s = s.lower()
    return s[:1].upper() + s[1:]


_DECIMALS = re.compile(r"\d[.,](\d{3,})")


def too_many_decimals(labels):
    """¿Las etiquetas de las clases traen 3 o más decimales («12.345678 - 45.12»)?"""
    return any(_DECIMALS.search(str(t)) for t in labels)


def coded_labels(labels):
    """¿Las clases de una capa categorizada son sólo códigos («1», «2», «07»…) en vez de nombres?"""
    labels = [str(t).strip() for t in labels if str(t).strip()]
    return len(labels) >= 2 and all(re.fullmatch(r"[0-9]{1,4}|[A-Z]{1,3}\d{0,3}", t) for t in labels)


_SCALE_TEXT = re.compile(r"\b1\s*:\s*[\d][\d\s.,]*\d|\[%\s*@?map_scale|\bescala\s+(?:1|num)", re.I)
_SOURCE_TEXT = re.compile(r"\b(?:fuentes?|source[s]?|fonte[s]?|datos?\s*:|elabor[oó]|elaboraci[oó]n|cr[eé]ditos?|"
                          r"credits?|cr[ée]dits?|data\s*:|donn[ée]es\s*:|autor[a]?\s*:|author\s*:|inegi|conagua|sgm|"
                          r"openstreetmap|ibge|igac|ign)\b", re.I)
_PLACEHOLDER = re.compile(r"lorem ipsum|^\s*(?:t[ií]tulo|title|texto|text|label|etiqueta)\s*\d*\s*$|"
                          r"^\s*(?:titre|t[íi]tulo do mapa|map title|t[ií]tulo del mapa)\s*$", re.I)


def has_scale_text(text):
    return bool(_SCALE_TEXT.search(str(text or "")))


def is_source_text(text):
    return bool(_SOURCE_TEXT.search(str(text or "")))


def is_placeholder(text):
    return bool(_PLACEHOLDER.search(str(text or "")))


_GENERIC_LAYOUT = re.compile(r"^(?:layout|dise[nñ]o|composici[oó]n|mapa|map|print layout|composition|carte|"
                             r"lamina|l[aá]mina|hoja|sheet)\s*\d*$", re.I)


def title_for(layout_name, layer_names, lang=None):
    """Título para un layout sin título: el nombre del layout si dice algo, o «Mapa de <capa principal>»."""
    if layout_name and not _GENERIC_LAYOUT.match(layout_name.strip()) and not looks_like_field(layout_name):
        return layout_name.strip()
    names = [n for n in layer_names if n]
    if names:
        main = names[0] if not looks_like_field(names[0]) else pretty_name(names[0])
        return {"en": "Map of %s", "fr": "Carte de %s"}.get(lang or "es", "Mapa de %s") % main
    return _tr("Mapa", lang)


# ------------------------------------------------------------------------------------------------------ fuentes
def _quake_source(src):
    """Quién localizó esos sismos: lo que quedó anotado en el .json de la descarga; si falta, el SSN."""
    path = re.sub(r"\.gpkg.*$", ".json", src, flags=re.I | re.S)
    try:
        with open(path, encoding="utf-8") as fh:
            noted = json.load(fh).get("fuente")
    except (OSError, ValueError, AttributeError):
        noted = None
    noted = re.sub(r"\s*\([^()]*(?:\.csv|https?:)[^()]*\)", "", str(noted or ""))      # sin nombres de archivo ni páginas
    return noted or "Servicio Sismológico Nacional (SSN, UNAM)"


def _world_source(src):
    """La fuente que anotó `world_tools` junto al archivo; si falta la nota, la de su carpeta."""
    path = re.split(r"\|", src)[0]
    try:
        with open(re.sub(r"\.\w+$", ".json", path), encoding="utf-8") as fh:
            note = json.load(fh)
        if note.get("fuente"):
            return "%s (%s)" % (note["fuente"], note["datos"]) if note.get("datos") else str(note["fuente"])
    except (OSError, ValueError):
        pass
    from .world_data import CREDITS
    m = re.search(r"/mundo_datos/(\w+)/", path.lower())
    return CREDITS.get(m[1] if m else "", "Datos abiertos (ver la carpeta Mundo_Datos)")


def guess_sources(layers, download_dir=None):
    """Créditos para el bloque de fuente según de dónde vienen las capas del mapa.

    layers = [{"name", "source", "provider"}]. Reconoce lo que baja Owen (INEGI, SGM, SMN, otros países) y los mapas
    base (OpenStreetMap, Esri, Google). Devuelve [texto] sin repetir; vacío si no reconoce ninguna."""
    from . import inegi
    out = []

    def add(t):
        if t not in out:
            out.append(t)
    inegi_codes = []
    sgm_codes = []
    for lay in layers:
        src = str(lay.get("source") or "").replace("\\", "/")
        name = str(lay.get("name") or "")
        low = src.lower()
        prov = str(lay.get("provider") or "")
        if "wdpa" in name.lower() or "wdpca" in name.lower():
            add("Protected Planet · UNEP-WCMC e IUCN (versión local)")
            continue
        if "/mundo_datos/" in low:
            add(_world_source(src))
            continue
        if "/osm_owen/" in low:
            add("© colaboradores de OpenStreetMap · ODbL")
            continue
        if "/gbif_owen/" in low:
            add("GBIF.org · consultar conjuntos y licencias en LEEME")
            continue
        if "/sgm_cartas/" in low:
            m = re.search(r"/SGM_Cartas/([A-Z]\d{2}-[A-Z0-9-]+)", src, re.I)
            if m and m.group(1).upper() not in sgm_codes:
                sgm_codes.append(m.group(1).upper())
            continue           # índice u otros archivos del SGM: la fuente la dan las cartas
        if "/ssn_sismos/" in low:
            add(_quake_source(src))
            continue
        if "/smn_estaciones/" in low:
            add("Servicio Meteorológico Nacional (SMN-CONAGUA)")
            continue
        found_country = False
        try:
            from .countries import COUNTRIES
            for c in COUNTRIES.values():
                if "/%s/" % c["folder"].lower() in low:
                    add("%s (%s), %s" % (c["institution"], c["acronym"], c["name"]))
                    found_country = True
                    break
        except Exception:  # noqa: BLE001
            pass
        if found_country:
            continue
        if prov in ("wms", "xyz", "wmts", "arcgismapserver") or low.startswith(("type=xyz", "url=", "http")):
            if "openstreetmap" in low or "osm" in name.lower():
                add("© colaboradores de OpenStreetMap")
            elif "arcgisonline" in low or "esri" in low:
                add("Esri y sus proveedores")
            elif "google" in low:
                add("Google")
            continue
        codes = inegi.codes_in(src) or inegi.codes_in(name)
        if codes and ("inegi" in low or (download_dir and low.startswith(str(download_dir).replace("\\", "/").lower()))
                      or re.search(r"/[A-I]\d{2}[A-D]\d{2}/", src, re.I) or "inegi" in name.lower()):
            for c in codes:
                if c not in inegi_codes:
                    inegi_codes.append(c)
        elif "inegi" in low or "inegi" in name.lower():
            add("INEGI")
    if inegi_codes:
        out.insert(0, "INEGI, carta topográfica 1:50 000 %s" % ", ".join(inegi_codes[:6]))
    if sgm_codes:
        out.insert(0, "Servicio Geológico Mexicano (SGM), carta geológico-minera %s" % ", ".join(sgm_codes[:6]))
    return out


def source_text(layers, download_dir=None, lang=None):
    found = guess_sources(layers, download_dir)
    if found:
        return _tr("Fuente: %s.", lang) % "; ".join(found)
    return _tr("Fuente: elaboración propia (escribe aquí de dónde salen los datos).", lang)


# ---------------------------------------------------------------------------------------------- etiquetas
def overlapping_pairs(rects, limit=5000):
    """Cuántos pares de rectángulos (xmin, ymin, xmax, ymax) se enciman. Barrido por x: rápido aun con miles."""
    items = sorted(rects[:limit], key=lambda r: r[0])
    count = 0
    active = []
    for r in items:
        active = [a for a in active if a[2] > r[0]]
        for a in active:
            if a[1] < r[3] and r[1] < a[3]:
                count += 1
        active.append(r)
    return count


# --------------------------------------------------------------------------------------------- informe
# Temas del informe, en el orden en que se muestran.
TOPICS = ["mapa", "titulo", "escala", "norte", "leyenda", "fuente", "texto", "pagina", "src", "colores",
          "etiquetas", "nombres"]


def issue(topic, text, how=None, fixed=False, level="aviso", auto=False):
    """Un hallazgo: tema, qué está mal, cómo arreglarlo a mano, si Owen lo puede corregir solo (auto) y si ya lo
    corrigió."""
    return {"tema": topic, "texto": text, "como": how, "corregido": bool(fixed), "nivel": level, "auto": bool(auto)}


def _tr(text, lang):
    from .i18n import tr
    return tr(text, lang)


def _tx(text, lang):
    """Un hallazgo ya armado (con nombres) en el idioma del usuario: plantilla por plantilla, oración por oración."""
    if not text or (lang or "es") == "es":
        return text
    from .i18n import translate_text
    return translate_text(text, lang)


_CHECKED = {"título": "título", "escala": "escala", "norte": "norte", "leyenda": "leyenda", "fuente": "fuente",
            "SRC": "SRC"}


def report(issues, layout_name=None, fixing=False, checked=None, lang=None):
    """Mensaje para el chat, ya en el idioma del usuario: lo corregido y lo que falta, en una lista numerada."""
    issues = sorted(issues, key=lambda i: TOPICS.index(i["tema"]) if i["tema"] in TOPICS else 99)
    fixed = [i for i in issues if i["corregido"]]
    left = [i for i in issues if not i["corregido"]]
    where = (_tr("el layout «%s»", lang) % layout_name) if layout_name else _tr("el mapa (no hay layout)", lang)
    if not issues:
        return (_tr("Revisé %s y no encontré problemas: tiene título, escala, norte, leyenda y fuente, y los colores, "
                    "las etiquetas y el SRC están bien.", lang) if layout_name else
                _tr("Revisé %s y no encontré problemas en colores, etiquetas ni SRC.", lang)) % where
    lines = []
    if fixing:
        lines.append(_tr("Revisé %s: corregí %d cosa(s) y quedan %d por revisar.", lang) % (where, len(fixed), len(left)))
    else:
        lines.append(_tr("Revisé %s y encontré %d cosa(s) por mejorar:", lang) % (where, len(issues)))
    n = 0
    for i in fixed:
        n += 1
        lines.append("%d. %s %s" % (n, _tr("Corregido:", lang), _tx(i["texto"], lang)))
    for i in left:
        n += 1
        line = "%d. %s" % (n, _tx(i["texto"], lang))
        if i.get("como"):
            line += " %s %s" % (_tr("Cómo:", lang), _tx(i["como"], lang))
        lines.append(line)
    if not fixing and any(i.get("auto") for i in left):
        lines.append(_tr("Dime «corrige mi mapa» y arreglo lo que se puede hacer solo.", lang))
    if checked:
        lines.append("%s %s." % (_tr("Bien:", lang), ", ".join(_tr(_CHECKED.get(c, c), lang) for c in checked)))
    return "\n".join(lines)
