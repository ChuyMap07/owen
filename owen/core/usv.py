"""Uso del suelo y vegetación de INEGI, escala 1:250 000 (la serie más reciente). Puro, sin QGIS.

INEGI publica cada serie como UNA capa nacional (Serie VIII «Capa unión», 2026: ZIP de 590 MB con un SHP de ~3 GB
en Albers ITRF92; la Serie VII como «Conjunto Nacional»). No hay descargas por carta, así que Owen baja la nacional
una vez a `<descargas>/INEGI_Uso_Suelo/<Serie>/nacional` y después recorta por carta 1:50 000 o 1:250 000, estado o
área (tools/usv_tools.py, con ogr2ogr en otro proceso). A cada polígono le agrega dos campos legibles:
- USV: el tipo de uso o vegetación como en la leyenda de INEGI («Vegetación secundaria arbustiva de bosque de
  encino», «Agricultura de riego anual», «Pastizal cultivado», «Cuerpo de agua»…).
- GRUPO: la clase general para colorear el mapa (bosques, selvas, matorrales, agricultura…), con colores fijos.
"""

import os
import re
import time

from . import inegi

FOLDER = "INEGI_Uso_Suelo"
README = inegi.README
SEARCH = "uso del suelo y vegetación escala 1:250 000 serie"
MARGIN_M = 0

_ROMAN = {"i": 1, "v": 5, "x": 10}


class UsvError(Exception):
    pass


def roman(text):
    """«viii» → 8 (0 si no es número romano)."""
    t = (text or "").lower()
    if not t or any(c not in _ROMAN for c in t):
        return 0
    total = 0
    for i, c in enumerate(t):
        v = _ROMAN[c]
        total += -v if i + 1 < len(t) and _ROMAN[t[i + 1]] > v else v
    return total


def candidates(rows):
    """Series nacionales de uso del suelo y vegetación 1:250 000, de la más nueva a la más vieja."""
    out = []
    for r in rows:
        t = inegi._plain(r.get("TITULO"))
        if "uso del suelo y vegetacion" not in t or not re.search(r"1\s?:\s?250[\s,.]?000", t):
            continue
        if not re.search(r"capa union|conjunto nacional|continuo nacional", t):
            continue
        m = re.search(r"\bserie\s+([ivx]+)\b", t)
        n = roman(m.group(1)) if m else 0
        upc = str(r.get("CVE_UNICA") or "").strip()
        if not n or not upc.isdigit():
            continue
        out.append((n, str(r.get("FECHA_PUBLICACION") or ""), upc, re.sub(r"<[^>]+>", "", r.get("TITULO") or "")))
    out.sort(reverse=True)
    seen, unique = set(), []
    for n, date, upc, title in out:
        if upc not in seen:
            seen.add(upc)
            unique.append({"serie": n, "upc": upc, "fecha": date[:10], "titulo": title.strip()})
    return unique


def to_roman(n):
    vals = [(10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, s in vals:
        while n >= v:
            out += s
            n -= v
    return out


def latest(opener=None, max_checks=4):
    """La serie más reciente con SHP: {serie, slug, title, upc, url, mb, edition, page_url}."""
    found = candidates(inegi.search(SEARCH, opener))
    for cand in found[:max_checks]:
        gen = inegi.ficha(cand["upc"], opener)
        url, size = inegi._shp_format(gen)
        if not url:
            continue
        return {"serie": cand["serie"], "slug": "Serie_%s" % to_roman(cand["serie"]),
                "title": re.sub(r"<[^>]+>", "", gen.get("titulo") or "").strip() or cand["titulo"],
                "upc": cand["upc"], "url": url, "mb": size, "edition": str(gen.get("edicion") or ""),
                "page_url": inegi.FICHA_PAGE % cand["upc"]}
    raise UsvError("INEGI no tiene ahora el uso del suelo y vegetación 1:250 000 en SHP.")


# ------------------------------------------------------------------------------- carpetas
def national_folder(root, edition):
    return os.path.join(root, FOLDER, edition["slug"], "nacional")


def local_source(root, edition):
    """El SHP nacional ya descargado y descomprimido, si existe."""
    folder = national_folder(root, edition)
    if not os.path.isdir(folder):
        return None
    shps = [f for f in os.listdir(folder) if f.lower().endswith(".shp")]
    for f in shps:
        base = os.path.join(folder, f[:-4])
        if all(os.path.isfile(base + ext) for ext in (".shp", ".shx", ".dbf")):
            return base + ".shp"
    return None


def safe_name(text):
    t = re.sub(r"[^\w\- ]+", "", str(text or ""), flags=re.UNICODE).strip()
    return re.sub(r"\s+", "_", t)[:60] or "recorte"


def out_path(root, edition, name):
    return os.path.join(root, FOLDER, edition["slug"], "recortes", "USV_%s.gpkg" % safe_name(name))


# ------------------------------------------------------------------------------- cartas 1:250 000
_BANDS = {"D": 12, "E": 16, "F": 20, "G": 24, "H": 28, "I": 32}      # latitud sur de cada franja de 4°
_RX250 = re.compile(r"(?<![A-Za-z0-9])([D-Id-i])\s?(1[1-6])\s?[-‐–]?\s?(0?[1-9]|1[0-2])(?![0-9A-Za-z])")


def sheet250(code):
    """«F14-6», «F1406», «f14 6» → «F14-6» (o None)."""
    m = _RX250.fullmatch(str(code or "").strip())
    if not m:
        return None
    return "%s%s-%d" % (m.group(1).upper(), m.group(2), int(m.group(3)))


def sheets250_in(text):
    out = []
    for m in _RX250.finditer(str(text or "")):
        # que no sea parte de una clave 1:50 000 («F14B24» no tiene guion ni número suelto; «F14-6» sí)
        c = "%s%s-%d" % (m.group(1).upper(), m.group(2), int(m.group(3)))
        if c not in out:
            out.append(c)
    return out


def sheet250_bbox(code):
    """Rectángulo (lon_min, lat_min, lon_max, lat_max) de una carta 1:250 000 de INEGI: 12 por hoja 1:1 000 000
    (3 columnas de 2° × 4 filas de 1°, numeradas de izquierda a derecha y de arriba abajo)."""
    c = sheet250(code)
    if not c:
        return None
    letter, zone, n = c[0], int(c[1:3]), int(c.split("-")[1])
    west = -180 + 6 * (zone - 1)
    top = _BANDS[letter] + 4
    row, col = (n - 1) // 3, (n - 1) % 3
    return (west + 2 * col, top - row - 1, west + 2 * col + 2, top - row)


# ------------------------------------------------------------------------------- campos legibles
NA = {"", "no aplicable", "n/a", "ninguno", "ninguna", "na", "none"}

COMPLEMENTARY = {"H2O": "Cuerpo de agua", "AH": "Asentamientos humanos", "ZU": "Zona urbana",
                 "ADV": "Área desprovista de vegetación", "DV": "Sin vegetación aparente", "ACUI": "Acuícola",
                 "SV": "Sin vegetación aparente"}

# Clase general → color (#RRGGBB). El orden es el de la leyenda.
GROUPS = [
    ("Bosque de coníferas", "#1b5e20"), ("Bosque de encino", "#4e7d2a"), ("Bosque mesófilo de montaña", "#00796b"),
    ("Bosque cultivado", "#8bc34a"), ("Selva perennifolia", "#00695c"), ("Selva subcaducifolia", "#2e9e8f"),
    ("Selva caducifolia", "#7fc4a8"), ("Selva espinosa", "#a9cf8f"), ("Matorral xerófilo", "#d8b98a"),
    ("Mezquital", "#c9a66b"), ("Pastizal", "#d4e157"), ("Vegetación inducida", "#e6ee9c"),
    ("Vegetación hidrófila", "#4fb3bf"), ("Otros tipos de vegetación", "#bcaaa4"),
    ("Agricultura de riego", "#f0a030"), ("Agricultura de temporal", "#f7dc6f"), ("Agricultura de humedad", "#f5c26b"),
    ("Otra agricultura", "#f3e5ab"), ("Pastizal cultivado", "#c5e1a5"), ("Asentamientos humanos", "#d32f2f"),
    ("Cuerpo de agua", "#1e88e5"), ("Sin vegetación aparente", "#e0e0e0"), ("Acuícola", "#80deea"), ("Otro", "#9e9e9e"),
]
COLOR = dict(GROUPS)

# Claves base (sin «VSA/», «VSa/», «VSh/») → clase, para la Serie VII que no trae Tip_Ecov.
_KEY_GROUP = [(r"^(BA|BP|BPQ|BJ|BS|BC?F|BCO|BB)$", "Bosque de coníferas"), (r"^(BQ|BQP)$", "Bosque de encino"),
              (r"^BM$", "Bosque mesófilo de montaña"), (r"^BC$", "Bosque cultivado"),
              (r"^S(AP|AQ|MQ|BQ?P|BP)$", "Selva perennifolia"), (r"^S(MS|BS|AS)$", "Selva subcaducifolia"),
              (r"^S(BC|MC)$", "Selva caducifolia"), (r"^S(BK|BQ)$", "Selva espinosa"),
              (r"^MK", "Mezquital"), (r"^(M[A-Z]*|VH|VD|VG)$", "Matorral xerófilo"),
              (r"^P(N|H|Y|G)$", "Pastizal"), (r"^PI$", "Vegetación inducida"), (r"^PC$", "Pastizal cultivado"),
              (r"^V(M|T|A|PI)|^PT$|^VS$", "Vegetación hidrófila"), (r"^R", "Agricultura de riego"),
              (r"^T", "Agricultura de temporal"), (r"^H(A|S|P)", "Agricultura de humedad"),
              (r"^A[AP]$", "Otra agricultura"), (r"^(AH|ZU)$", "Asentamientos humanos"), (r"^H2O$", "Cuerpo de agua"),
              (r"^(ADV|DV|SV)$", "Sin vegetación aparente"), (r"^ACUI$", "Acuícola"), (r"^V", "Otros tipos de vegetación")]


def _ok(v):
    v = (v or "").strip()
    return v if v.lower() not in NA else ""


def base_key(key):
    k = (key or "").strip().upper()
    return k.split("/", 1)[1] if "/" in k else k


def group_of(rec):
    """Clase general de un polígono (dict con los campos de INEGI)."""
    key = (rec.get("cve_union") or rec.get("CLAVE") or "").strip()
    eco = _ok(rec.get("Tip_Ecov"))
    if eco:
        if eco.lower().startswith("bosque de con"):
            return "Bosque de coníferas"
        for g, _c in GROUPS:
            if eco.lower() == g.lower():
                return g
        if eco.lower().startswith("matorral"):
            return "Matorral xerófilo"
        return "Otros tipos de vegetación"
    ages = _ok(rec.get("Tipages")).lower()
    if ages.startswith("riego"):
        return "Agricultura de riego"
    if ages.startswith("temporal"):
        return "Agricultura de temporal"
    if ages.startswith("humedad"):
        return "Agricultura de humedad"
    if ages:
        return "Otra agricultura"
    comp = _ok(rec.get("Comp")).lower()
    if comp.startswith("pastizal"):
        return "Pastizal cultivado"
    if comp.startswith("bosque"):
        return "Bosque cultivado"
    b = base_key(key)
    if key.upper() in COMPLEMENTARY:
        name = COMPLEMENTARY[key.upper()]
        return "Asentamientos humanos" if name in ("Zona urbana",) else (
            name if name in COLOR else "Sin vegetación aparente")
    for rx, g in _KEY_GROUP:
        if re.search(rx, b):
            return g
    return "Otro"


def label_of(rec):
    """Tipo de uso o vegetación como en la leyenda de INEGI."""
    if _ok(rec.get("DESCRIPCIO")):                          # Serie VII: ya viene escrito (en mayúsculas)
        t = rec["DESCRIPCIO"].strip()
        return t[:1].upper() + t[1:].lower() if t.isupper() else t
    key = (rec.get("cve_union") or "").strip()
    veg = _ok(rec.get("Tip_veg"))
    if veg:
        if _ok(rec.get("Desveg")).lower().startswith("secundaria"):
            fase = _ok(rec.get("Fase_vs")).lower()
            return "Vegetación secundaria %sde %s" % ((fase + " ") if fase else "", veg[:1].lower() + veg[1:])
        return veg
    ages = _ok(rec.get("Tipages"))
    if ages:
        cul = [c.lower() for c in (_ok(rec.get("TIP_CUL1")), _ok(rec.get("TIP_CUL2")), _ok(rec.get("TIP_CUL3"))) if c]
        if ages.lower() in ("riego", "temporal", "humedad"):
            return "Agricultura de %s%s" % (ages.lower(), (" " + " y ".join(cul)) if cul else "")
        return "Agricultura %s" % ages.lower()
    comp = _ok(rec.get("Comp"))
    if comp:
        return comp
    return COMPLEMENTARY.get(key.upper(), key or "Sin dato")


def readme_text(edition, name, bbox, how, src):
    return "\n".join([
        "Uso del suelo y vegetación de INEGI, escala 1:250 000 — %s — recortado por Owen" % name, "",
        "Producto: %s" % edition["title"], "Serie: %s" % edition["slug"].replace("_", " "),
        "Ficha en INEGI: %s" % edition.get("page_url", ""), "Recorte: %s" % how,
        "Rectángulo (EPSG:6372): %s" % ", ".join("%.0f" % v for v in bbox), "Fuente local: %s" % src,
        "Hecho: %s" % time.strftime("%Y-%m-%d %H:%M"), "",
        "Campos agregados por Owen: USV (tipo de uso o vegetación como en la leyenda) y GRUPO (clase general para "
        "el mapa). Los demás campos son los originales de INEGI.",
        "Fuente: INEGI. %s." % edition["title"], ""])


def downloaded(root):
    """[{serie, name, path, time}] de los recortes ya hechos (y si está la nacional)."""
    base = os.path.join(root or "", FOLDER)
    out = []
    if not os.path.isdir(base):
        return out
    for slug in sorted(os.listdir(base)):
        rec = os.path.join(base, slug, "recortes")
        if not os.path.isdir(rec):
            continue
        for f in sorted(os.listdir(rec)):
            if f.startswith("USV_") and f.endswith(".gpkg"):
                p = os.path.join(rec, f)
                out.append({"serie": slug, "name": f[4:-5].replace("_", " "), "path": p,
                            "time": os.path.getmtime(p)})
    return out


def context_line(items, limit=12):
    if not items:
        return ""
    items = sorted(items, key=lambda d: d["time"])
    names = [d["name"] for d in items][-limit:]
    return ("Uso del suelo y vegetación de INEGI recortado (usa download_land_use): %s; el más reciente: %s"
            % (", ".join(names), items[-1]["name"]))
