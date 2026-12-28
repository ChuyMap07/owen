"""Fuente de datos: cartas geológico-mineras del Servicio Geológico Mexicano (SGM).

El índice (2,400 cartas 1:50 000 y 122 cartas 1:250 000, con su ID del SGM) viene dentro de Owen en
`resources/indices/sgm_cartas.json`, tomado del servicio CartasPDF/CartasDisponibles del SGM. Con la clave se
arma la liga del PDF (`Cartas_Online/geologia/<ID>_<CLAVE>_GM.pdf`) y la de la página con todos los productos de
la carta (geofísica, geoquímica, metadatos, informe).

El SGM bloquea las peticiones que no parecen de un navegador, por eso se mandan encabezados de navegador.
Este módulo no usa QGIS: sólo red y archivos (se puede probar fuera de QGIS).
"""

import io
import json
import os
import re
import time
import unicodedata
import urllib.request
from urllib.parse import quote

SITE = "https://www.sgm.gob.mx"
VIEWER_URL = SITE + "/CartasDisponibles/"
PDF_URL = "https://mapserver.sgm.gob.mx/Cartas_Online/geologia/%d_%s_GM.pdf"
PAGE_50 = SITE + "/CartasDisPDF/Descarga50?CLV50=%d&C250=0&edo=T"
PAGE_250 = SITE + "/CartasDisPDF/Descarga50?C250=%d"
SERVICE = "https://portal.sgm.gob.mx/arcgis/rest/services/CartasPDF/CartasDisponibles/MapServer"
FOLDER = "SGM_Cartas"                       # dentro de la carpeta de descargas
README = "LEEME_Owen.txt"
INDEX_FILE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "indices", "sgm_cartas.json")
MAX_CHARTS = 10                              # por petición (cada carta tarda en vectorizarse)
HEADERS = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                         "Chrome/131.0 Safari/537.36 Owen-QGIS",
           "Referer": VIEWER_URL, "Accept-Language": "es-MX,es;q=0.9",
           "Accept": "text/html,application/pdf,application/json,*/*;q=0.8"}

# 1:50 000 «G14-A61» (también «G14A61», «g14 a61»); 1:250 000 «G14-8», «E13-2-5»
_RX50 = re.compile(r"(?<![A-Za-z0-9])([A-Ha-h])\s?(1[1-6])\s?[-‐–]?\s?([A-Da-d])\s?([0-9]{2})(?![0-9])")
_RX250 = re.compile(r"(?<![A-Za-z0-9])([A-Ha-h])(1[1-6])[-‐–]([0-9]{1,2}(?:-[0-9]{1,2})*)(?![0-9A-Za-z])")


class SgmError(Exception):
    pass


class Cancelled(Exception):
    pass


def plain(text):
    t = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


# ------------------------------------------------------------------------------------------ índice
_INDEX = None


def index():
    """{clave: {clave, nombre, escala, id, bbox}} de las cartas que tiene el SGM en PDF."""
    global _INDEX
    if _INDEX is None:
        with io.open(INDEX_FILE, encoding="utf-8") as fh:
            data = json.load(fh)
        _INDEX = {}
        for clave, nombre, escala, cid, bbox in data["cartas"]:
            _INDEX[clave] = {"clave": clave, "nombre": nombre, "escala": int(escala), "id": int(cid), "bbox": bbox}
    return _INDEX


def index_date():
    try:
        with io.open(INDEX_FILE, encoding="utf-8") as fh:
            return json.load(fh).get("fecha", "")
    except (OSError, ValueError):
        return ""


def norm_code(text):
    """«g14a61» → «G14-A61»; «G12-3» → «G12-3». None si no parece clave del SGM."""
    t = str(text or "").strip()
    m = _RX50.fullmatch(t) if hasattr(_RX50, "fullmatch") else None
    if m:
        return "%s%s-%s%s" % (m.group(1).upper(), m.group(2), m.group(3).upper(), m.group(4))
    m = _RX250.fullmatch(t)
    if m:
        return "%s%s-%s" % (m.group(1).upper(), m.group(2), "-".join(str(int(x)) for x in m.group(3).split("-")))
    return None


def codes_in(text):
    """Claves del SGM que aparecen en un texto (1:50 000 y 1:250 000), sin repetir y en orden."""
    found = []
    t = str(text or "")
    for m in _RX50.finditer(t):
        found.append((m.start(), "%s%s-%s%s" % (m.group(1).upper(), m.group(2), m.group(3).upper(), m.group(4))))
    spans = [(m.start(), m.end()) for m in _RX50.finditer(t)]
    for m in _RX250.finditer(t):
        if any(a <= m.start() < b for a, b in spans):
            continue
        found.append((m.start(), "%s%s-%s" % (m.group(1).upper(), m.group(2),
                                               "-".join(str(int(x)) for x in m.group(3).split("-")))))
    out = []
    for _p, c in sorted(found):
        if c not in out:
            out.append(c)
    return out


def by_name(text, scale=50000):
    """Claves de las cartas cuyo nombre (la primera parte, antes de la coma) aparece en el texto: «la carta
    geológica de Pachuca» → ["F14-D81"]. Gana el nombre más largo; [] si no hay o hay varias igual de largas."""
    t = " %s " % re.sub(r"[^a-z0-9]+", " ", plain(text))
    best, size = [], 0
    for k, row in index().items():
        if row["escala"] != scale:
            continue
        name = re.sub(r"[^a-z0-9]+", " ", plain(row["nombre"].split(",")[0])).strip()
        if len(name) < 4 or (" %s " % name) not in t:
            continue
        if len(name) > size:
            best, size = [k], len(name)
        elif len(name) == size:
            best.append(k)
    return best if len(best) == 1 else []


def lookup(code):
    """La carta del índice para una clave (acepta «E13-2» si en el índice está como «E13-2-5»)."""
    idx = index()
    c = norm_code(code) or str(code or "").strip().upper()
    if c in idx:
        return idx[c]
    if re.fullmatch(r"[A-H]1[1-6]-\d{1,2}", c):          # hoja 1:250 000 que el SGM publicó junto con otras
        for k, row in idx.items():
            if row["escala"] == 250000 and c in ["%s-%s" % (k[:3], p) for p in k[4:].split("-")]:
                return row
    return None


def pdf_url(row):
    return PDF_URL % (row["id"], row["clave"])


def page_url(row):
    return (PAGE_50 if row["escala"] == 50000 else PAGE_250) % row["id"]


def scale_label(row):
    return "1:50 000" if row["escala"] == 50000 else "1:250 000"


def in_bbox(xmin, ymin, xmax, ymax, scale=50000):
    """Cartas cuyo marco (lon/lat) se cruza con el rectángulo."""
    return [r for r in index().values() if r["escala"] == scale and r["bbox"] and not (
        r["bbox"][2] <= xmin or r["bbox"][0] >= xmax or r["bbox"][3] <= ymin or r["bbox"][1] >= ymax)]


# -------------------------------------------------------------------------------------------- red
def _request(url, timeout=60):
    # sólo URLs https fijas del SGM
    return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS), timeout=timeout)  # nosec B310


def data_name(code, from_report):
    """Nombre de la capa de datos estructurales: avisa cuando no viene del PDF del informe."""
    return "Datos estructurales %s%s" % (code, "" if from_report else " (símbolos de la carta)")


def has_report_data(gpkg):
    """¿La capa de datos estructurales de ese GeoPackage trae mediciones del PDF del informe?"""
    import sqlite3
    try:
        con = sqlite3.connect("file:%s?mode=ro" % quote(gpkg.replace("\\", "/")), uri=True)
        try:
            return con.execute("SELECT 1 FROM datos_estructurales WHERE fuente = 'informe' LIMIT 1").fetchone() is not None
        finally:
            con.close()
    except sqlite3.Error:
        return False


def fetch(url, progress=None, cancelled=None, opener=None, tries=4):
    if opener is not None:
        return opener(url)
    last = None
    for attempt in range(tries):
        try:
            with _request(url) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                buf, got = io.BytesIO(), 0
                while True:
                    if cancelled and cancelled():
                        raise Cancelled()
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    buf.write(chunk)
                    got += len(chunk)
                    if progress:
                        progress(got, total)
                return buf.getvalue()
        except Cancelled:
            raise
        except OSError as exc:
            code = getattr(exc, "code", None)
            if code == 404:
                raise SgmError("El SGM no tiene ese archivo (404): %s" % url)
            if code == 403:
                last = "el servidor del SGM rechazó la petición (403)"
            else:
                last = exc
            time.sleep(min(2 ** (attempt + 1), 10))   # cortes cortos de Internet o DNS: ~30 s en total
    reason = str(last)
    if isinstance(last, OSError) and re.search(r"refused|reset|10061|10054|Errno 111|50[234]", reason):
        # Hay Internet: el que no contesta es su servidor de archivos (pasó del 22 al 23-dic-2026)
        raise SgmError("El servidor de descargas del SGM (%s) no está respondiendo; no es tu Internet ni la clave. "
                       "Vuelve a pedirla más tarde." % url.split("/")[2])
    raise SgmError("No pude consultar al SGM (¿hay Internet?): %s" % last)


def products(row, opener=None):
    """Productos de la carta en la página del SGM: [(tema, nombre, url)]. Si la página no responde, [] ."""
    try:
        text = fetch(page_url(row), opener=opener, tries=2)
    except (SgmError, Cancelled):
        return []
    if isinstance(text, bytes):
        text = text.decode("utf-8", "ignore")
    out = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", text, re.S | re.I):
        link = re.search(r"href=[\"']([^\"']+)[\"']", tr)
        if not link:
            continue
        cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S | re.I)]
        cells = [c for c in cells if c]
        tema = cells[0] if cells else ""
        nombre = cells[1] if len(cells) > 1 else (cells[0] if cells else os.path.basename(link.group(1)))
        url = link.group(1).strip()
        if url.startswith("http") and (url, ) not in [(u, ) for _t, _n, u in out]:
            out.append((tema, nombre, url))
    if not out:                                    # otro formato de página: al menos las ligas a archivos
        for url in re.findall(r"href=[\"'](https?://[\w-]+\.sgm\.gob\.mx/[^\"']+)[\"']", text):
            if url not in [u for _t, _n, u in out]:
                out.append(("", os.path.basename(url), url))
    return out


def own_products(row, prods):
    """Sólo los productos de esta carta (la página del SGM a veces agrega los de un estado que no viene al caso)
    y sin el PDF geológico-minero, que ya se bajó."""
    key = "%d_" % row["id"]
    out = []
    for tema, nombre, url in prods:
        name = os.path.basename(url.split("?")[0])
        if url.endswith("_GM.pdf"):
            continue
        if name.startswith(key) or row["clave"].lower() in url.lower() or "Informe_b.jsp" in url:
            out.append((tema.rstrip(": "), nombre, url))
    return out


# ------------------------------------------------------------------------------------- descargas
def chart_folder(root, code):
    return os.path.join(root, FOLDER, code)


def pdf_path(root, row):
    return os.path.join(chart_folder(root, row["clave"]), "%d_%s_GM.pdf" % (row["id"], row["clave"]))


def readme_text(row, pdf, prods, outputs=None, when=None):
    when = when or time.strftime("%Y-%m-%d %H:%M")
    lines = ["Carta geológico-minera %s — %s (escala %s)" % (row["clave"], row["nombre"], scale_label(row)),
             "Fuente: Servicio Geológico Mexicano (SGM)", "Descargada con Owen (QGIS): %s" % when, "",
             "Clave: %s" % row["clave"], "ID del SGM: %d" % row["id"],
             "PDF: %s" % os.path.basename(pdf), "Liga del PDF: %s" % pdf_url(row),
             "Página de la carta (todos sus productos): %s" % page_url(row),
             "Visor de cartas disponibles del SGM: %s" % VIEWER_URL]
    if outputs:
        lines += ["", "Productos de Owen (vectorizados del PDF):"] + ["- %s" % o for o in outputs]
    if prods:
        lines += ["", "Otros productos de esta carta en el SGM (se bajan desde su liga):"]
        for tema, nombre, url in prods:
            lines.append("- %s%s: %s" % (("%s · " % tema) if tema and tema != nombre else "", nombre, url))
    lines += ["", "Uso: respeta los términos del SGM y cítalo como fuente."]
    return "\n".join(lines) + "\n"


def write_readme(root, row, prods, outputs=None):
    folder = chart_folder(root, row["clave"])
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, README)
    with io.open(path, "w", encoding="utf-8") as fh:
        fh.write(readme_text(row, pdf_path(root, row), prods, outputs))
    return path


def download_chart(row, root, progress=None, cancelled=None, opener=None, force=False):
    """Baja el PDF geológico-minero a «<root>/SGM_Cartas/<CLAVE>/». Devuelve dict con pdf, carpeta y productos."""
    folder = chart_folder(root, row["clave"])
    os.makedirs(folder, exist_ok=True)
    pdf = pdf_path(root, row)
    reused = os.path.isfile(pdf) and os.path.getsize(pdf) > 50000 and not force
    if not reused:
        data = fetch(pdf_url(row), progress=progress, cancelled=cancelled, opener=opener)
        if not data[:5].startswith(b"%PDF"):
            raise SgmError("El SGM no devolvió un PDF para %s (¿cambió la liga?): %s" % (row["clave"], pdf_url(row)))
        tmp = pdf + ".part"
        with open(tmp, "wb") as fh:
            fh.write(data)
        os.replace(tmp, pdf)
    prods = own_products(row, products(row, opener=opener))
    write_readme(root, row, prods)
    return {"row": row, "pdf": pdf, "folder": folder, "products": prods, "reused": reused,
            "mb": os.path.getsize(pdf) / 1048576.0}


def downloaded(root):
    """Cartas del SGM descargadas: [{clave, pdf, folder, vector}] (busca hasta 2 niveles en SGM_Cartas)."""
    base = os.path.join(root or "", FOLDER)
    out, seen = [], set()
    if not os.path.isdir(base):
        return out
    for dirpath, _dirs, files in os.walk(base):
        if dirpath[len(base):].count(os.sep) > 2:
            continue
        for f in files:
            m = re.match(r"^(\d+)_([A-H]1[1-6]-[A-D0-9][0-9\-]*)_GM\.pdf$", f, re.I)
            if m and m.group(2).upper() not in seen:
                seen.add(m.group(2).upper())
                # si se vectorizó más de una vez, la última
                gpkg = sorted((g for g in files if g.lower().endswith(".gpkg")),
                              key=lambda g: os.path.getmtime(os.path.join(dirpath, g)), reverse=True)
                out.append({"clave": m.group(2).upper(), "pdf": os.path.join(dirpath, f), "folder": dirpath,
                            "vector": os.path.join(dirpath, gpkg[0]) if gpkg else None,
                            "time": os.path.getmtime(os.path.join(dirpath, f))})
    out.sort(key=lambda d: d["clave"])
    return out


def context_line(root, limit=12):
    """Línea para el contexto del modelo: qué cartas del SGM ya están descargadas."""
    got = downloaded(root)
    if not got:
        return ""
    names = ", ".join("%s%s" % (d["clave"], "" if d["vector"] else " (sin vectorizar)") for d in got[:limit])
    more = " y %d más" % (len(got) - limit) if len(got) > limit else ""
    last = max(got, key=lambda d: d.get("time") or 0)["clave"] if len(got) > 1 else None
    return "Cartas geológicas del SGM descargadas: %s%s%s" % (names, more,
                                                             ("; la más reciente: %s" % last) if last else "")


# --------------------------------------------------------------------------- capas ya vectorizadas
PARTS = {
    "contactos": ["contacto", "contactos", "unidad", "unidades", "litologia", "litologias", "geologia", "poligonos",
                  "contacts", "units", "lithology", "contatos", "unidades", "litologia", "unites", "lithologie"],
    "estructuras": ["estructura", "estructuras", "falla", "fallas", "pliegue", "pliegues", "fractura", "fracturas",
                    "anticlinal", "anticlinales", "sinclinal", "sinclinales", "structures", "faults", "folds",
                    "estruturas", "falhas", "dobras", "failles", "plis"],
    "datos": ["rumbo", "rumbos", "echado", "echados", "buzamiento", "buzamientos", "strike", "strikes", "dip", "dips",
              "mergulho", "mergulhos", "pendage", "pendages", "medicion", "mediciones"],
    "alteracion": ["alteracion", "alteraciones", "alteration", "alterations", "alteracao", "alteracoes"],
    "fondo": ["fondo", "raster", "imagen", "georreferenciada", "georeferenciada", "background", "image", "fundo",
              "imagem", "fond"],
}


ALL_PARTS = ["contactos", "estructuras", "datos", "alteracion", "fondo"]
SAID = {"datos": "datos estructurales", "alteracion": "alteración"}      # cómo se dice cada parte; las demás, igual
_DATA = re.compile(r"\b(?:datos|medidas|mediciones) estructurales\b|\bstructural (?:data|measurements?)\b|"
                   r"\b(?:dados|medidas) estruturais\b|\b(?:donnees|mesures) structurales\b")


def parts_in(text):
    """Partes de la carta pedidas («contactos», «estructuras», «datos» = rumbos y echados, «alteracion», «fondo»), en ese orden."""
    import unicodedata
    t = unicodedata.normalize("NFKD", str(text or "").lower())
    t = "".join(ch for ch in t if not unicodedata.combining(ch))
    data = bool(_DATA.search(t))
    words = set(re.findall(r"[a-z]+", _DATA.sub(" ", t)))
    if words & {"todo", "todas", "todos", "all", "everything", "tudo", "tout", "toutes", "completa", "completo"} and \
            words & {"capas", "layers", "camadas", "couches", "partes", "resultados"}:
        return list(ALL_PARTS)
    return [k for k in ALL_PARTS if words & set(PARTS[k]) or k == "datos" and data]


def outputs(entry):
    """Archivos de una carta ya vectorizada: {"gpkg": ruta o None, "fondo": tif o None}."""
    folder = entry["folder"]
    tifs = [f for f in sorted(os.listdir(folder)) if f.lower().endswith("_carta.tif")]
    if entry.get("vector"):                         # el fondo que salió junto con ese GeoPackage
        own = os.path.splitext(os.path.basename(entry["vector"]))[0].lower() + "_carta.tif"
        tifs.sort(key=lambda f: f.lower() != own)
    return {"gpkg": entry.get("vector"), "fondo": os.path.join(folder, tifs[0]) if tifs else None}


def latest(root):
    got = downloaded(root)
    return max(got, key=lambda d: d.get("time") or 0) if got else None

