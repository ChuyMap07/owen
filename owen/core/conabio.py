"""Capas de biodiversidad de CONABIO (geoportal, servicio WFS) por carta, estado, área o todo el país. Puro, sin QGIS.

El geoportal de CONABIO (http://geoportal.conabio.gob.mx/geoservices/wfs, espacio «cnb») publica cada capa con un
nombre fijo («rtp1mgw») y las áreas naturales protegidas federales de la CONANP con una versión por fecha
(«anpsep2026gw», «anpjun2026gw»…). Owen pide sólo lo que cae en la zona (bbox), en EPSG:4326, y lo guarda como GPKG en
EPSG:6372 (tools/conabio_tools.py). Para las ANP federales prueba primero si hay una versión más nueva que la conocida.
"""

import datetime
import json
import os
import re
import urllib.parse

from .text import normalize

FOLDER = "CONABIO"
README = "LEEME_Owen.txt"
WFS = "http://geoportal.conabio.gob.mx/geoservices/wfs"
UA = "Mozilla/5.0 (Owen, complemento de QGIS)"

# La versión más nueva de las ANP federales que se conocía al escribir esto (16-dic-2026: «anpsep2026gw»).
ANP_KNOWN = ("anpsep2026gw", 2026, 9)
MONTHS = {1: ["ene", "enero"], 2: ["feb", "fb", "febrero"], 3: ["mar", "marzo"], 4: ["abr", "abril"],
          5: ["may", "mayo"], 6: ["jun", "junio"], 7: ["jul", "julio"], 8: ["ago", "agos", "agosto"],
          9: ["sep", "sept", "sp"], 10: ["oct", "octubre"], 11: ["nov", "noviembre"], 12: ["dic", "diciembre"]}

# clave → capa, nombre, campo de nombre, campo de categoría (para colorear), color, sinónimos (sin acentos)
THEMES = [
    ("anp", {"layer": None, "name": "Áreas naturales protegidas federales", "label": "nombre", "cat": "cat_manejo",
             "color": "#2e7d32", "source": "CONANP (vía CONABIO)",
             "words": ["areas naturales protegidas federales", "areas naturales protegidas", "area natural protegida",
                       "areas protegidas", "anp", "anps", "reservas de la biosfera", "reserva de la biosfera",
                       "parques nacionales", "parque nacional", "protected areas", "protected area",
                       "areas protegidas federales", "unidades de conservacion", "aires protegees",
                       "aires protegees", "areas naturais protegidas", "areas de protecao"]}),
    ("anp_estatal", {"layer": "anpest25gw", "name": "Áreas naturales protegidas estatales", "label": "nombre",
                     "cat": "cat_dec", "color": "#7cb342", "source": "CONABIO, ANP estatales 2025",
                     "words": ["anp estatales", "areas protegidas estatales", "areas naturales protegidas estatales",
                               "anp del estado", "state protected areas", "areas protegidas del estado"]}),
    ("rtp", {"layer": "rtp1mgw", "name": "Regiones terrestres prioritarias", "label": "nombre", "cat": None,
             "color": "#8d6e63", "source": "CONABIO, Regiones terrestres prioritarias",
             "words": ["regiones terrestres prioritarias", "region terrestre prioritaria", "rtp",
                       "priority terrestrial regions", "regioes terrestres prioritarias",
                       "regions terrestres prioritaires"]}),
    ("rhp", {"layer": "rhpri4mgw", "name": "Regiones hidrológicas prioritarias", "label": "nombre", "cat": None,
             "color": "#1e88e5", "source": "CONABIO, Regiones hidrológicas prioritarias",
             "words": ["regiones hidrologicas prioritarias", "region hidrologica prioritaria", "rhp",
                       "priority hydrological regions", "regioes hidrologicas prioritarias",
                       "regions hydrologiques prioritaires"]}),
    ("rmp", {"layer": "rmpm4mgw", "name": "Regiones marinas prioritarias", "label": "region", "cat": None,
             "color": "#00838f", "source": "CONABIO, Regiones marinas prioritarias",
             "words": ["regiones marinas prioritarias", "region marina prioritaria", "rmp", "priority marine regions",
                       "regioes marinhas prioritarias", "regions marines prioritaires"]}),
    ("ecorregiones", {"layer": "ecort08gw", "name": "Ecorregiones terrestres", "label": "desecon4", "cat": "desecon1",
                      "color": "#6d4c41", "source": "INEGI, CONABIO e INE (2008), Ecorregiones terrestres de México",
                      "words": ["ecorregiones terrestres", "ecorregiones", "ecorregion", "ecoregions", "ecoregion",
                                "ecorregioes", "ecoregiones"]}),
    ("aicas", {"layer": "aicas15gw", "name": "AICAS (áreas de importancia para la conservación de las aves)",
               "label": "nombre", "cat": None, "color": "#f9a825", "source": "CONABIO, AICAS 2015",
               "words": ["aicas", "aica", "areas de importancia para la conservacion de las aves",
                         "important bird areas", "ibas", "areas importantes para las aves"]}),
    ("ramsar", {"layer": "ramsar16gw", "name": "Sitios Ramsar", "label": "ramsar", "cat": None, "color": "#0277bd",
                "source": "CONANP, Sitios Ramsar (vía CONABIO)",
                "words": ["sitios ramsar", "sitio ramsar", "humedales ramsar", "ramsar", "ramsar sites",
                          "humedales de importancia internacional"]}),
]
THEME = dict(THEMES)
ORDER = [k for k, _v in THEMES]

# Colores para las categorías de manejo de las ANP federales (CONANP).
ANP_COLORS = {"RB": "#1b5e20", "PN": "#388e3c", "APFF": "#7cb342", "APRN": "#9ccc65", "SANT": "#26a69a",
              "MN": "#8d6e63"}
ANP_NAMES = {"RB": "Reserva de la biosfera", "PN": "Parque nacional", "APFF": "Área de protección de flora y fauna",
             "APRN": "Área de protección de recursos naturales", "SANT": "Santuario", "MN": "Monumento natural"}


class ConabioError(Exception):
    pass


def themes_in(text):
    """Temas que nombra la frase, en orden de aparición («las ANP y las regiones terrestres prioritarias»)."""
    n = " " + normalize(text or "") + " "
    found = []
    for key, t in THEMES:
        for w in sorted(t["words"], key=len, reverse=True):
            m = re.search(r"\b%s\b" % re.escape(w), n)
            if m:
                found.append((m.start(), key))
                break
    found.sort()
    out = [k for _p, k in found]
    # «ANP estatales» también contiene «anp»: si se pidieron las estatales y no se dijo «federales», sólo esas
    if "anp_estatal" in out and "anp" in out and not re.search(r"\bfederal", n):
        out.remove("anp")
    return out


def resolve_themes(values):
    if not values:
        return [], []
    if isinstance(values, str):
        values = [values]
    out, unknown = [], []
    for v in values:
        s = str(v).strip()
        key = normalize(s).replace(" ", "_")
        got = [key] if key in THEME else themes_in(s)
        if not got:
            unknown.append(s)
        out += [g for g in got if g not in out]
    return out, unknown


# ------------------------------------------------------------------------- ANP: la versión más nueva
def anp_candidates(today=None, known=ANP_KNOWN):
    """Nombres posibles de versiones más nuevas que la conocida, del mes actual hacia atrás."""
    today = today or datetime.date.today()
    _name, ky, km = known
    out = []
    y, m = today.year, today.month
    while (y, m) > (ky, km):
        for tok in MONTHS[m]:
            out.append("anp%s%dgw" % (tok, y))
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


def describe_url(layer):
    return WFS + "?" + urllib.parse.urlencode({"service": "WFS", "version": "1.0.0", "request": "DescribeFeatureType",
                                               "typeName": "cnb:" + layer})


def exists(text):
    """¿La respuesta de DescribeFeatureType describe una capa (y no es una excepción)?"""
    return "complexType" in (text or "") and "ServiceException" not in (text or "")


def latest_anp(fetch_text, cache=None, today=None, max_age_days=7):
    """Capa más nueva de ANP federales. fetch_text(url) → texto. cache = ruta de un JSON para no probar cada vez."""
    today = today or datetime.date.today()
    if cache and os.path.isfile(cache):
        try:
            with open(cache, encoding="utf-8") as fh:
                saved = json.load(fh)
            when = datetime.date.fromisoformat(saved["checked"])
            if (today - when).days <= max_age_days and saved.get("layer"):
                return saved["layer"]
        except (OSError, ValueError, KeyError):
            pass
    found = ANP_KNOWN[0]
    for name in anp_candidates(today):
        try:
            if exists(fetch_text(describe_url(name))):
                found = name
                break
        except Exception:  # noqa: BLE001 - sin red: se queda la conocida
            break
    if cache:
        try:
            os.makedirs(os.path.dirname(cache), exist_ok=True)
            with open(cache, "w", encoding="utf-8") as fh:
                json.dump({"layer": found, "checked": today.isoformat()}, fh)
        except OSError:
            pass
    return found


def anp_date(layer):
    """«anpsep2026gw» → «septiembre de 2026» (o '')."""
    m = re.match(r"^anp([a-z]+)(\d{4})gw$", layer or "")
    if not m:
        return ""
    names = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
             "noviembre", "diciembre"]
    for k, toks in MONTHS.items():
        if m.group(1) in toks:
            return "%s de %s" % (names[k - 1], m.group(2))
    return m.group(2)


# ------------------------------------------------------------------------- peticiones
def feature_url(layer, bbox_ll=None, max_features=20000):
    q = {"service": "WFS", "version": "1.0.0", "request": "GetFeature", "typeName": "cnb:" + layer,
         "outputFormat": "application/json", "srsName": "EPSG:4326", "maxFeatures": str(max_features)}
    if bbox_ll:
        q["bbox"] = ",".join("%.5f" % v for v in bbox_ll)          # WFS 1.0.0: lon,lat
    return WFS + "?" + urllib.parse.urlencode(q)


def parse_features(raw):
    try:
        data = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)
    except ValueError:
        text = raw[:300].decode("utf-8", "replace") if isinstance(raw, (bytes, bytearray)) else str(raw)[:300]
        raise ConabioError("El geoportal de CONABIO no devolvió datos: %s" % re.sub(r"<[^>]+>", " ", text).strip())
    if not isinstance(data, dict) or data.get("type") != "FeatureCollection":
        raise ConabioError("Respuesta inesperada del geoportal de CONABIO.")
    return data


# ------------------------------------------------------------------------- carpetas
def safe_name(text):
    t = re.sub(r"[^\w\- ]+", "", str(text or ""), flags=re.UNICODE).strip()
    return re.sub(r"\s+", "_", t)[:60] or "zona"


def out_path(root, key, where):
    return os.path.join(root, FOLDER, key, "%s_%s.gpkg" % (key, safe_name(where)))


def layer_name(key, where, layer=None):
    t = THEME[key]["name"]
    if key == "anp" and layer and anp_date(layer):
        t += " (%s)" % anp_date(layer)
    return "%s — %s" % (t, where)


def readme_text(key, layer, where, url, count):
    t = THEME[key]
    return "\n".join([
        "%s — %s — descargado por Owen (complemento de QGIS)" % (t["name"], where), "",
        "Capa del geoportal de CONABIO: cnb:%s" % layer, "Consulta: %s" % url,
        "Entidades: %d" % count, "Descargado: %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        "SRC del GPKG: EPSG:6372 (México ITRF2008 / LCC).", "",
        "Fuente: %s. Geoportal del Sistema Nacional de Información sobre Biodiversidad (CONABIO)." % t["source"],
        "Consulta los metadatos y la forma de citar cada capa en http://geoportal.conabio.gob.mx/", ""])


def downloaded(root):
    """[{key, name, where, path, time}] de lo ya descargado."""
    base = os.path.join(root or "", FOLDER)
    out = []
    if not os.path.isdir(base):
        return out
    for key in sorted(os.listdir(base)):
        if key not in THEME:
            continue
        for f in sorted(os.listdir(os.path.join(base, key))):
            if f.endswith(".gpkg") and f.startswith(key + "_"):
                p = os.path.join(base, key, f)
                out.append({"key": key, "name": THEME[key]["name"], "where": f[len(key) + 1:-5].replace("_", " "),
                            "path": p, "time": os.path.getmtime(p)})
    return out


def context_line(items, limit=12):
    if not items:
        return ""
    items = sorted(items, key=lambda d: d["time"])[-limit:]
    return "Capas de CONABIO descargadas (usa download_conabio): %s; la más reciente: %s" % (
        ", ".join("%s de %s" % (d["name"], d["where"]) for d in items),
        "%s de %s" % (items[-1]["name"], items[-1]["where"]))
