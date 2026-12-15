"""Marco Geoestadístico de INEGI: estados, municipios, localidades y AGEB (sin dependencias de QGIS).

Cómo encuentra la edición más reciente (nunca un año fijo):

1. Pregunta al buscador de INEGI por «Marco Geoestadístico <año>» para este año, el que viene y los tres anteriores,
   y por «Marco Geoestadístico» a secas.
2. Se queda con los productos cuyo título es un Marco Geoestadístico general (anual, de diciembre, censal o
   intercensal; no el agropecuario, ni las «cartas», ni versiones viejas del DENUE) y los ordena por el año del título
   y luego por la fecha de publicación: el primero es el más reciente.
3. Revisa la ficha de cada uno hasta hallar el que trae archivos por entidad (``multiarchivos``): un ZIP por
   estado (~30-200 MB) y uno «integrado» nacional (estados y municipios de todo el país).
4. Baja el ZIP del estado (o el integrado), lo descomprime en
   «<descargas>/INEGI_Marco_Geoestadistico/<edición>/<CVE>_<Estado>» y deja un ``LEEME_Owen.txt``.

Capas del Marco (por estado; «00» en el integrado): ``ent`` estado, ``mun`` municipios, ``l`` localidades urbanas y
rurales amanzanadas (polígonos), ``lpr`` localidades puntuales rurales, ``a`` AGEB, ``m`` manzanas, ``e`` ejes viales…
"""

import datetime
import json
import os
import re
import shutil
import time
import unicodedata
import zipfile

from . import inegi

FOLDER = "INEGI_Marco_Geoestadistico"
README = inegi.README

# (clave, nombre oficial en el Marco, nombre corto, sinónimos sin acentos y en minúsculas)
STATES = [
    ("01", "Aguascalientes", "Aguascalientes", ["aguascalientes", "ags"]),
    ("02", "Baja California", "Baja California", ["baja california norte", "baja california", "bc"]),
    ("03", "Baja California Sur", "Baja California Sur", ["baja california sur", "bcs"]),
    ("04", "Campeche", "Campeche", ["campeche", "camp"]),
    ("05", "Coahuila de Zaragoza", "Coahuila", ["coahuila de zaragoza", "coahuila", "coah"]),
    ("06", "Colima", "Colima", ["colima", "col"]),
    ("07", "Chiapas", "Chiapas", ["chiapas", "chis"]),
    ("08", "Chihuahua", "Chihuahua", ["chihuahua", "chih"]),
    ("09", "Ciudad de México", "Ciudad de México", ["ciudad de mexico", "cdmx", "distrito federal", "df",
                                                    "mexico city", "cidade do mexico", "ville de mexico"]),
    ("10", "Durango", "Durango", ["durango", "dgo"]),
    ("11", "Guanajuato", "Guanajuato", ["guanajuato", "gto"]),
    ("12", "Guerrero", "Guerrero", ["guerrero", "gro"]),
    ("13", "Hidalgo", "Hidalgo", ["hidalgo", "hgo"]),
    ("14", "Jalisco", "Jalisco", ["jalisco", "jal"]),
    ("15", "México", "Estado de México", ["estado de mexico", "edo de mexico", "edomex", "edo mex",
                                          "state of mexico", "mexico state", "etat de mexico"]),
    ("16", "Michoacán de Ocampo", "Michoacán", ["michoacan de ocampo", "michoacan", "mich"]),
    ("17", "Morelos", "Morelos", ["morelos", "mor"]),
    ("18", "Nayarit", "Nayarit", ["nayarit", "nay"]),
    ("19", "Nuevo León", "Nuevo León", ["nuevo leon", "nl"]),
    ("20", "Oaxaca", "Oaxaca", ["oaxaca", "oax"]),
    ("21", "Puebla", "Puebla", ["puebla", "pue"]),
    ("22", "Querétaro", "Querétaro", ["queretaro de arteaga", "queretaro", "qro"]),
    ("23", "Quintana Roo", "Quintana Roo", ["quintana roo", "qroo"]),
    ("24", "San Luis Potosí", "San Luis Potosí", ["san luis potosi", "slp"]),
    ("25", "Sinaloa", "Sinaloa", ["sinaloa", "sin"]),
    ("26", "Sonora", "Sonora", ["sonora", "son"]),
    ("27", "Tabasco", "Tabasco", ["tabasco", "tab"]),
    ("28", "Tamaulipas", "Tamaulipas", ["tamaulipas", "tamps"]),
    ("29", "Tlaxcala", "Tlaxcala", ["tlaxcala", "tlax"]),
    ("30", "Veracruz de Ignacio de la Llave", "Veracruz", ["veracruz de ignacio de la llave", "veracruz", "ver"]),
    ("31", "Yucatán", "Yucatán", ["yucatan", "yuc"]),
    ("32", "Zacatecas", "Zacatecas", ["zacatecas", "zac"]),
]
# Abreviaturas que también son palabras comunes: sólo cuentan si la frase es exactamente la abreviatura
_SHORT_ONLY = {"ags", "bc", "bcs", "camp", "coah", "col", "chis", "chih", "df", "dgo", "gto", "gro", "hgo", "jal",
               "mich", "mor", "nay", "nl", "oax", "pue", "qro", "qroo", "slp", "sin", "son", "tab", "tamps", "tlax",
               "ver", "yuc", "zac", "edo mex"}

# Niveles del Marco: clave → (sufijo del archivo, nombre de la capa, sinónimos es/en/pt/fr)
LEVELS = {
    "estados": ("ent", "Estados", ["estados", "estado", "entidades", "entidad", "entidades federativas",
                                   "division estatal", "limite estatal", "limites estatales", "states", "state",
                                   "estados do mexico", "etats", "etat"]),
    "municipios": ("mun", "Municipios", ["municipios", "municipio", "alcaldias", "alcaldia", "delegaciones",
                                         "division municipal", "limites municipales", "municipalities",
                                         "municipality", "counties", "municipes", "communes", "commune",
                                         "municipalites"]),
    "localidades": ("l", "Localidades", ["localidades", "localidad", "poblados", "ciudades", "pueblos",
                                         "localities", "towns", "localites", "villes"]),
    "rurales": ("lpr", "Localidades rurales (puntos)", ["localidades rurales", "localidades puntuales",
                                                        "rural localities", "localidades rurais",
                                                        "localites rurales"]),
    "ageb": ("a", "AGEB", ["ageb", "agebs", "areas geoestadisticas basicas", "area geoestadistica basica"]),
    "manzanas": ("m", "Manzanas", ["manzanas", "manzana", "blocks", "quarteiroes", "ilots"]),
    "ejes": ("e", "Ejes viales", ["ejes viales", "ejes de calles", "calles", "vialidades", "street centerlines",
                                  "streets", "ruas", "rues"]),
}
ORDER = ["ejes", "manzanas", "rurales", "localidades", "ageb", "municipios", "estados"]   # de arriba abajo


class MarcoError(inegi.InegiError):
    pass


def plain(text):
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", text)).strip()


# --------------------------------------------------------------------------------------------- estados
def state(cve):
    """Datos del estado por clave («28» o 28): dict con cve, name, short, slug."""
    c = str(cve).zfill(2)
    for k, name, short, _syn in STATES:
        if k == c:
            return {"cve": k, "name": name, "short": short, "slug": "%s_%s" % (k, plain(short).replace(" ", "_")
                                                                              .title().replace("_", ""))}
    return None


def states_in(text):
    """Claves de los estados que nombra un texto, en orden de aparición («municipios de Nuevo León y Coahuila» →
    ["19", "05"]). «México» solo no cuenta (es el país) salvo «Estado de México»/«Edomex»."""
    n = " %s " % plain(text)
    if n.strip() in _SHORT_ONLY:
        for k, _name, _short, syn in STATES:
            if n.strip() in syn:
                return [k]
    hits = []
    taken = []
    pairs = sorted(((w, k) for k, _n, _s, syn in STATES for w in syn if w not in _SHORT_ONLY),
                   key=lambda p: -len(p[0]))
    for w, k in pairs:
        for m in re.finditer(r"(?<= )%s(?= )" % re.escape(w), n):
            span = (m.start(), m.end())
            if any(a < span[1] and span[0] < b for a, b in taken):
                continue                         # «baja california sur» ya tomó «baja california»
            taken.append(span)
            hits.append((span[0], k))
    out = []
    for _pos, k in sorted(hits):
        if k not in out:
            out.append(k)
    return out


def levels_in(text):
    """Niveles del Marco que nombra un texto («estados y municipios» → ["estados", "municipios"])."""
    n = " %s " % plain(text)
    found = []
    for key, (_suf, _label, words) in sorted(LEVELS.items(), key=lambda kv: -max(len(w) for w in kv[1][2])):
        for w in words:
            if (" %s " % w) in n:
                if key == "localidades" and "rurales" in found and not re.search(
                        r"\blocalidades\b(?! (rurales|puntuales|rurais))", n):
                    break
                if key == "estados" and re.search(r"\b(?:del|de|of|do|du) estado\b|\bestado de mexico\b", n) \
                        and not re.search(r"\bestados\b|\bentidades\b|\bstates\b|\betats\b", n):
                    break                        # «municipios del estado de Puebla»: «estado» no es el nivel
                if key not in found:
                    found.append(key)
                break
    return [k for k in ORDER[::-1] if k in found]


# ------------------------------------------------------------------------------------------- edición
_MG_TITLE = re.compile(r"^marco geoestadistico\b(.*)$")
_SKIP = ("agropecuario", "version", "denue", "carta", "mapa", "historic", "amca")


def _title_year(title):
    years = [int(y) for y in re.findall(r"\b(20\d{2}|19\d{2})\b", title)]
    return max(years) if years else 0


def candidates(rows):
    """Marcos Geoestadísticos generales de los resultados del buscador, del más reciente al más viejo."""
    out, seen = [], set()
    for r in rows:
        title = re.sub(r"<[^>]+>", "", str(r.get("TITULO") or "")).strip()
        t = plain(title)
        m = _MG_TITLE.match(t)
        if not m or any(s in t for s in _SKIP):
            continue
        upc = str(r.get("CVE_UNICA") or "").strip()
        if not upc.isdigit() or upc in seen:
            continue
        seen.add(upc)
        out.append({"upc": upc, "title": title, "year": _title_year(t),
                    "published": str(r.get("FECHA_PUBLICACION") or "")[:10]})
    out.sort(key=lambda c: (c["year"], c["published"]), reverse=True)
    return out


def _related(info):
    """Otros Marcos Geoestadísticos que la ficha lista como relacionados (por si el buscador no los trae)."""
    rows = []
    for r in (info.get("relacionados") or []):
        rows.append({"CVE_UNICA": r.get("upc"), "TITULO": r.get("titulo"), "FECHA_PUBLICACION": "",
                     "EDICION": r.get("edicion")})
    return rows


def _abs(url):
    url = str(url or "").strip()
    if url.startswith("/contenidos/"):
        return inegi.SITE + url
    if url.startswith("/prod_serv/"):
        return inegi.CONTENT + url
    if url.startswith("/"):
        return inegi.SITE + url
    return url


def _ficha_full(upc, opener=None):
    data = inegi._json(inegi.FICHA_API % upc, None, opener)
    if not isinstance(data, dict) or not data.get("success", True):
        raise MarcoError("INEGI no devolvió la ficha del producto %s." % upc)
    return data.get("info") or {}


def files_of(info):
    """Archivos por entidad de la ficha: {"01": {url, mb}, …, "00": {url, mb} (integrado)}."""
    out = {}
    for top in info.get("multiarchivos") or []:
        for h in [top] + list(top.get("hijos") or []):
            url = _abs(h.get("url"))
            if not url.lower().endswith(".zip"):
                continue
            name = os.path.basename(url).lower()
            mb = h.get("peso")
            try:
                mb = float(mb) * (1024 if str(h.get("unidad") or "").upper() == "GB" else 1)
            except (TypeError, ValueError):
                mb = None
            m = re.match(r"^(\d{2})_", name)
            if m and state(m.group(1)):
                out[m.group(1)] = {"url": url, "mb": mb, "label": h.get("descrip") or ""}
            elif "integrado" in name or "integrado" in plain(h.get("descrip")):
                out["00"] = {"url": url, "mb": mb, "label": h.get("descrip") or ""}
    return out


def edition_slug(title):
    """«Marco Geoestadístico, Encuesta Intercensal 2025» → «MG_Encuesta_Intercensal_2025»."""
    t = plain(title)
    t = re.sub(r"^marco geoestadistico\s*", "", t)
    words = [w.capitalize() if not w.isdigit() else w for w in t.split() if w not in ("de", "del", "la")]
    return "MG_" + "_".join(words) if words else "MG"


def latest(opener=None, today=None, max_checks=6):
    """La edición más reciente del Marco Geoestadístico con archivos por entidad:
    dict con upc, title, edition, published, page_url, files {cve: {url, mb}}."""
    year = (today or datetime.date.today()).year
    rows = []
    for q in ["Marco Geoestadístico %d" % y for y in range(year + 1, year - 4, -1)] + ["Marco Geoestadístico"]:
        try:
            rows += inegi.search(q, opener)
        except inegi.InegiError:
            if not rows and q == "Marco Geoestadístico":
                raise
    found = candidates(rows)
    if not found:
        raise MarcoError("No encontré el Marco Geoestadístico en el buscador de INEGI. Intenta más tarde.")
    checked, merged = [], False
    while len(checked) < max_checks:
        todo = [c for c in found if c["upc"] not in checked]
        if not todo:
            break
        cand = todo[0]
        checked.append(cand["upc"])
        info = _ficha_full(cand["upc"], opener)
        if not merged:                  # los «relacionados» traen todas las ediciones, aunque el buscador no
            merged = True
            known = {c["upc"] for c in found}
            news = [c for c in candidates(_related(info)) if c["upc"] not in known]
            if news:
                found = sorted(found + news, key=lambda c: (c["year"], c["published"]), reverse=True)
                if any(c["year"] > cand["year"] for c in news):
                    checked.remove(cand["upc"])        # hay una edición más nueva: revisarla primero
                    continue
        files = files_of(info)
        if len([k for k in files if k != "00"]) >= 30:
            gen = info.get("generales") or {}
            title = re.sub(r"<[^>]+>", "", gen.get("titulo") or cand["title"]).strip()
            return {"upc": cand["upc"], "title": title, "edition": str(gen.get("edicion") or cand["year"]),
                    "year": cand["year"], "published": cand["published"],
                    "page_url": inegi.FICHA_PAGE % cand["upc"], "files": files, "slug": edition_slug(title)}
    raise MarcoError("INEGI no tiene ahora el Marco Geoestadístico por estado (revisé %d ediciones)." % len(checked))


# ------------------------------------------------------------------------------------------ descarga
def target(root, edition, cve):
    """Carpeta de un estado («00» = integrado nacional) dentro de la edición."""
    if cve == "00":
        name = "00_Nacional"
    else:
        name = state(cve)["slug"]
    return os.path.join(root, FOLDER, edition["slug"], name)


def readme_text(edition, cve, url, folder):
    st = state(cve)
    shp = inegi.shapefiles(folder)
    lines = ["Marco Geoestadístico — %s — descargado por Owen (complemento de QGIS)" % (
                 st["name"] if st else "Nacional (integrado)"), "",
             "Producto: %s" % edition["title"], "Edición: %s" % edition["edition"], "Entidad: %s" % cve,
             "UPC: %s" % edition["upc"], "Ficha en INEGI: %s" % edition["page_url"], "Liga de descarga: %s" % url,
             "Descargado: %s" % time.strftime("%Y-%m-%d %H:%M"), "", "Capas SHP (%d):" % len(shp)]
    lines += ["  - %s" % os.path.relpath(p, folder) for p in shp]
    lines += ["", "Las delimitaciones del Marco Geoestadístico sirven para referenciar la información de censos y",
              "encuestas del INEGI; no son la fuente oficial de la división político-administrativa.",
              "Fuente: INEGI. Consulta los términos de libre uso de la información del INEGI en su sitio."]
    return "\n".join(lines) + "\n"


def read_readme(folder):
    """{"upc", "cve", "title"} de un LEEME del Marco, o None si no es uno."""
    try:
        with open(os.path.join(folder, README), encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        return None
    if not text.startswith("Marco Geoestadístico"):
        return None
    get = lambda k: (re.search(r"^%s: (.*)$" % k, text, re.M) or [None, ""])[1].strip()
    return {"upc": get("UPC"), "cve": get("Entidad"), "title": get("Producto"), "edition": get("Edición")}


def download(edition, cve, root, progress=None, cancelled=None, opener=None):
    """Baja y descomprime el ZIP del estado `cve` («00» = integrado). Reusa la carpeta si ya está esa edición."""
    info = edition["files"].get(cve)
    if not info:
        raise MarcoError("La edición «%s» no trae archivo para la entidad %s." % (edition["title"], cve))
    folder = target(root, edition, cve)
    old = read_readme(folder)
    if old and old["upc"] == edition["upc"] and inegi.shapefiles(folder):
        return {"folder": folder, "already": True, "shapefiles": inegi.shapefiles(folder)}
    os.makedirs(os.path.dirname(folder), exist_ok=True)
    tmp = folder + ".zip.part"
    try:
        if opener is not None:
            with open(tmp, "wb") as fh:
                fh.write(opener(info["url"], None))
        else:
            _fetch(info["url"], tmp, progress, cancelled)
        try:
            zf = zipfile.ZipFile(tmp)
        except zipfile.BadZipFile:
            raise MarcoError("INEGI no entregó un ZIP válido para la entidad %s; intenta más tarde." % cve)
        if os.path.isdir(folder):
            shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder, exist_ok=True)
        try:
            with zf:
                inegi._safe_extract(zf, folder)
            inegi._flatten(folder)
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        with open(os.path.join(folder, README), "w", encoding="utf-8") as fh:
            fh.write(readme_text(edition, cve, info["url"], folder))
        return {"folder": folder, "already": False, "shapefiles": inegi.shapefiles(folder)}
    except OSError as exc:
        raise MarcoError("No pude bajar el Marco Geoestadístico de la entidad %s: %s" % (cve, exc))
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _fetch(url, path, progress=None, cancelled=None):
    """Descarga con reintentos (4 intentos, 2-4-8 s) y reanudación por rangos si el servidor la acepta."""
    import urllib.request
    last = None
    for attempt in range(4):
        have = os.path.getsize(path) if os.path.exists(path) else 0
        headers = {"User-Agent": inegi.UA}
        if have:
            headers["Range"] = "bytes=%d-" % have
        try:
            if not url.startswith(inegi.SITE + "/"):
                raise MarcoError("Dirección no permitida: %s" % url)
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as resp:  # nosec B310 - sólo inegi
                partial = resp.status == 206
                total = int(resp.headers.get("Content-Length") or 0) + (have if partial else 0)
                got = have if partial else 0
                with open(path, "ab" if partial else "wb") as fh:
                    while True:
                        if cancelled and cancelled():
                            raise inegi.Cancelled()
                        chunk = resp.read(512 * 1024)
                        if not chunk:
                            break
                        fh.write(chunk)
                        got += len(chunk)
                        if progress:
                            progress(got, total)
                if total and got < total:
                    raise OSError("descarga incompleta (%d de %d bytes)" % (got, total))
                return
        except inegi.Cancelled:
            raise
        except OSError as exc:
            if have and getattr(exc, "code", None) == 416:
                return                       # ya estaba completo: no hay más bytes que pedir
            last = exc
            time.sleep(2 ** (attempt + 1))
    raise OSError(str(last))


# ------------------------------------------------------------------------------- lo ya descargado
def downloaded(root):
    """Estados del Marco ya descargados: [{cve, name, folder, upc, title, time}], el más nuevo de cada estado."""
    base = os.path.join(root or "", FOLDER)
    out = {}
    if not os.path.isdir(base):
        return []
    for ed in sorted(os.listdir(base)):
        edp = os.path.join(base, ed)
        if not os.path.isdir(edp):
            continue
        for st in sorted(os.listdir(edp)):
            folder = os.path.join(edp, st)
            info = read_readme(folder)
            if not info:
                continue
            try:
                when = os.path.getmtime(os.path.join(folder, README))
            except OSError:
                when = 0
            cve = (info["cve"] or st[:2]).zfill(2)
            item = {"cve": cve, "name": (state(cve) or {"short": "Nacional"})["short"], "folder": folder,
                    "upc": info["upc"], "title": info["title"], "time": when}
            if cve not in out or when > out[cve]["time"]:
                out[cve] = item
    return sorted(out.values(), key=lambda d: d["cve"])


def layer_file(folder, cve, level):
    """SHP del nivel en la carpeta del estado («28mun.shp», «00ent.shp»…), buscando en subcarpetas."""
    suffix = LEVELS[level][0]
    want = ("%s%s.shp" % (cve, suffix)).lower()
    for shp in inegi.shapefiles(folder):
        if os.path.basename(shp).lower() == want:
            return shp
    return None


def context_line(items):
    """Línea para el contexto del modelo."""
    if not items:
        return ""
    names = [d["name"] for d in items]
    last = max(items, key=lambda d: d["time"])
    return ("Marco Geoestadístico descargado (usa download_marco_geo para cargar estados/municipios): %s; "
            "el más reciente: %s" % (", ".join(names), last["name"]))


def summary_json(edition):
    return json.dumps({k: edition[k] for k in ("upc", "title", "edition", "published")}, ensure_ascii=False)
