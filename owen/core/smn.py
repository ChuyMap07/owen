"""Estaciones climatológicas del Servicio Meteorológico Nacional (SMN-CONAGUA), sin dependencias de QGIS.

- Catálogo: el SMN publica cada semana un KMZ con las ~5,500 estaciones (clave, nombre, estado, municipio, situación,
  fechas y las ligas a sus datos). Owen lo baja, lo lee y (con QGIS) lo convierte en SHP con su estilo.
- Datos por estación (texto separado por tabuladores, UTF-8): diarios, mensuales, medias y extremos y las normales
  1961-1990, 1971-2000, 1981-2010 y 1991-2020 (sólo algunas estaciones las tienen). Los diarios también se dejan en
  CSV (fecha, precipitación, evaporación, temperatura máxima y mínima) para abrirlos en QGIS o en una hoja de cálculo.

Sólo usa direcciones https de smn.conagua.gob.mx.
"""

import csv
import html
import io
import os
import re
import time
import urllib.request
import zipfile

SITE = "https://smn.conagua.gob.mx"
CATALOG_URL = SITE + "/tools/GUI/estaciones-climatologicas/data/EstacionesClimatologicas.kmz"
PAGE_URL = SITE + "/es/climatologia/informacion-climatologica/informacion-estadistica-climatologica"
UA = "Owen-QGIS (complemento de QGIS; https://github.com/ChuyMap07/owen)"
README = "LEEME_Owen.txt"
FOLDER = "SMN_Estaciones"                    # dentro de la carpeta de descargas
CATALOG_SHP = "Estaciones_Climatologicas_SMN.shp"
CATALOG_KMZ = "EstacionesClimatologicas.kmz"
LAYER_NAME = "Estaciones climatológicas SMN"
MAX_STATIONS = 60

# (campo del KMZ, campo del SHP, tipo, largo)
FIELDS = [("CLAVE", "CLAVE", "str", 10), ("NOMBRE", "NOMBRE", "str", 100), ("ESTADO", "ESTADO", "str", 40),
          ("MUNICIPIO", "MUNICIPIO", "str", 80), ("ORG_CUENCA", "ORG_CUENCA", "str", 80),
          ("CUENCA", "CUENCA", "str", 120), ("TIPO_EST", "TIPO_EST", "str", 40), ("INICIO", "INICIO", "str", 10),
          ("MAS_RECIENTE", "ULT_DATO", "str", 10), ("SITUACION", "SITUACION", "str", 12),
          (None, "ACTIVA", "int", 1), ("LONGITUD", "LONGITUD", "float", 0), ("LATITUD", "LATITUD", "float", 0),
          ("ALTITUD", "ALTITUD", "float", 0), ("DIARIOS", "DIARIOS", "str", 150),
          ("MENSUALES", "MENSUALES", "str", 150), ("EXTREMOS", "EXTREMOS", "str", 150),
          ("NORMALES_1961_1990", "NOR_6190", "str", 150), ("NORMALES_1971_2000", "NOR_7100", "str", 150),
          ("NORMALES_1981_2010", "NOR_8110", "str", 150), ("NORMALES_1991_2020", "NOR_9120", "str", 150)]

# tipo de dato → (campo del SHP, nombre)
KINDS = [("diarios", "DIARIOS", "Datos diarios"), ("mensuales", "MENSUALES", "Estadística mensual"),
         ("extremos", "EXTREMOS", "Medias y extremos"), ("normales_9120", "NOR_9120", "Normales 1991-2020"),
         ("normales_8110", "NOR_8110", "Normales 1981-2010"), ("normales_7100", "NOR_7100", "Normales 1971-2000"),
         ("normales_6190", "NOR_6190", "Normales 1961-1990")]
ALL_KINDS = [k for k, _f, _n in KINDS]
KIND_WORDS = [  # sinónimos (sin acentos) en es/en/pt/fr → tipos
    (("diario", "diarios", "daily", "diarios", "quotidien", "quotidiennes", "journalier"), ["diarios"]),
    (("mensual", "mensuales", "monthly", "mensais", "mensuel", "mensuelles"), ["mensuales"]),
    (("extremo", "extremos", "extremes", "extreme", "extremes", "medias y extremos"), ["extremos"]),
    (("1991", "9120", "1991-2020", "1991 2020"), ["normales_9120"]),
    (("1981", "8110", "1981-2010", "1981 2010"), ["normales_8110"]),
    (("1971", "7100", "1971-2000"), ["normales_7100"]),
    (("1961", "6190", "1961-1990"), ["normales_6190"]),
    (("normal", "normales", "normals", "normais", "normales climatologicas"),
     ["normales_9120", "normales_8110", "normales_7100", "normales_6190"]),
]
STATES = ["AGUASCALIENTES", "BAJA CALIFORNIA", "BAJA CALIFORNIA SUR", "CAMPECHE", "CHIAPAS", "CHIHUAHUA",
          "CIUDAD DE MÉXICO", "COAHUILA DE ZARAGOZA", "COLIMA", "DURANGO", "GUANAJUATO", "GUERRERO", "HIDALGO",
          "JALISCO", "MICHOACÁN DE OCAMPO", "MORELOS", "MÉXICO", "NAYARIT", "NUEVO LEÓN", "OAXACA", "PUEBLA",
          "QUERÉTARO", "QUINTANA ROO", "SAN LUIS POTOSÍ", "SINALOA", "SONORA", "TABASCO", "TAMAULIPAS", "TLAXCALA",
          "VERACRUZ DE IGNACIO DE LA LLAVE", "YUCATÁN", "ZACATECAS"]
STATE_ALIASES = {"coahuila": "COAHUILA DE ZARAGOZA", "michoacan": "MICHOACÁN DE OCAMPO", "veracruz":
                 "VERACRUZ DE IGNACIO DE LA LLAVE", "cdmx": "CIUDAD DE MÉXICO", "ciudad de mexico":
                 "CIUDAD DE MÉXICO", "df": "CIUDAD DE MÉXICO", "estado de mexico": "MÉXICO", "edomex": "MÉXICO"}


class SmnError(Exception):
    """Algo salió mal (mensaje en español, listo para el usuario)."""


class Cancelled(Exception):
    pass


def plain(text):
    import unicodedata
    text = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def valid_station(code):
    """«28001», «1001», «01001» → clave como la usa el catálogo (sin ceros a la izquierda); None si no lo parece."""
    s = str(code or "").strip()
    if not re.fullmatch(r"\d{4,5}", s):
        return None
    return str(int(s))


def stations_in(text):
    """Claves de estación (4–5 dígitos) que aparecen en un texto (no confunde años como 1991 o 2020 con claves si
    van con «normales», ni números con decimales o unidades)."""
    out = []
    text = re.sub(r"(?<!\d)(\d{4,5}),(?=\d{4,5}(?!\d))", r"\1, ", str(text or ""))
    for m in re.finditer(r"(?<!\d)(?<!\d[.,])(?<!-)(\d{4,5})(?!\d|[.,]\d|\s?(?:m\b|km|mm|°|ha\b))", text):
        num = m.group(1)
        if len(num) == 4 and 1900 <= int(num) <= 2100:
            continue                       # un año (1991, 2020): no es una clave
        c = valid_station(num)
        if c and c not in out:
            out.append(c)
    return out


def kinds_in(text):
    """Tipos de datos que nombra un texto («diarios y normales 1991-2020» → diarios, normales_9120)."""
    n = " %s " % re.sub(r"[^\w-]+", " ", plain(text))
    out = []
    years = [k for words, ks in KIND_WORDS[3:7] for k in ks if any((" %s " % w) in n or w in n for w in words)]
    for words, ks in KIND_WORDS:
        if any((" %s " % w) in n for w in words):
            if ks[0].startswith("normales") and len(ks) > 1 and years:
                continue                  # «normales 1991-2020»: sólo esa
            for k in ks:
                if k not in out:
                    out.append(k)
    for k in years:
        if k not in out:
            out.append(k)
    return [k for k in ALL_KINDS if k in out]


def state_in(text):
    n = " %s " % re.sub(r"[^\w]+", " ", plain(text))
    for alias, st in sorted(STATE_ALIASES.items(), key=lambda a: -len(a[0])):
        if (" %s " % alias) in n:
            return st
    for st in sorted(STATES, key=len, reverse=True):
        p = plain(st)
        if (" %s " % p) in n and not (st == "MÉXICO" and re.search(r"\b(?:ciudad|estado) de mexico\b", n)):
            if st == "MÉXICO" and not re.search(r"\b(?:estado de|edo(?:\.)? de)? ?mexico\b", n):
                continue
            return st
    return None


# --------------------------------------------------------------------------------------------- red
def _request(url, timeout=60):
    if not url.startswith(SITE + "/"):
        raise SmnError("Dirección no permitida: %s" % url)
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}),  # nosec B310
                                  timeout=timeout)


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
            if getattr(exc, "code", None) == 404:
                raise SmnError("El SMN no tiene ese archivo (404): %s" % url)
            last = exc
            time.sleep(min(2 ** (attempt + 1), 10))   # cortes cortos de Internet o DNS: ~30 s en total
    raise SmnError("No pude consultar al SMN (¿hay Internet?): %s" % last)


# --------------------------------------------------------------------------------------- catálogo
def parse_catalog(kmz_bytes):
    """KMZ del SMN → (título, [dict con los campos del SHP]). Toma la geometría de LONGITUD/LATITUD."""
    try:
        kml = zipfile.ZipFile(io.BytesIO(kmz_bytes)).read("doc.kml").decode("utf-8", "ignore")
    except (zipfile.BadZipFile, KeyError):
        raise SmnError("El SMN no entregó un KMZ válido; intenta de nuevo más tarde.")
    m = re.search(r"<name>(.*?)</name>", kml)
    title = html.unescape(m.group(1)).strip() if m else "Estaciones climatológicas"
    rows = []
    for pm in re.finditer(r"<Placemark.*?</Placemark>", kml, re.S):
        d = {x.group(1): html.unescape(x.group(2).strip())
             for x in re.finditer(r"<SimpleData name=[\"'](\w+)[\"']>(.*?)</SimpleData>", pm.group(0), re.S)}
        row = {}
        for src, name, kind, _n in FIELDS:
            if src is None:
                row[name] = 1 if d.get("SITUACION") == "OPERANDO" else 0
                continue
            v = d.get(src)
            if kind == "float":
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    v = None
            else:
                v = v or None
            row[name] = v
        if row.get("CLAVE") and row.get("LONGITUD") is not None and row.get("LATITUD") is not None:
            rows.append(row)
    if not rows:
        raise SmnError("El KMZ del SMN no trae estaciones; intenta de nuevo más tarde.")
    return title, rows


def week_of(title):
    m = re.search(r"semana:?\s*(\d+)\s*de\s*(\d{4})", title or "", re.I)
    return (int(m.group(1)), int(m.group(2))) if m else None


def catalog_readme(title, rows, folder, last_modified="", when=None):
    when = when or time.strftime("%Y-%m-%d %H:%M")
    ope = sum(1 for r in rows if r.get("SITUACION") == "OPERANDO")
    return "\n".join([
        "Estaciones climatológicas del SMN-CONAGUA — descargadas por Owen (complemento de QGIS)", "",
        "Catálogo: %s" % title, "Estaciones: %d (%d operando, %d suspendidas)" % (len(rows), ope, len(rows) - ope),
        "Publicado por el SMN: %s" % (last_modified or "—"), "Descargado: %s" % when,
        "Página del SMN: %s" % PAGE_URL, "Liga del KMZ: %s" % CATALOG_URL, "",
        "Archivos:", "  - %s (puntos, EPSG:4326, UTF-8, con su estilo .qml)" % CATALOG_SHP,
        "  - %s (el original del SMN)" % CATALOG_KMZ,
        "  - Carpetas por estación (p. ej. 28001) con sus datos, cuando los pides.", "",
        "Fuente: Servicio Meteorológico Nacional (SMN), CONAGUA. El SMN actualiza el catálogo cada semana.",
    ]) + "\n"


# ------------------------------------------------------------------------------------ por estación
def station_folder(root, code):
    return os.path.join(root, FOLDER, str(code))


def file_name(url):
    return url.rstrip("/").rsplit("/", 1)[-1]


def daily_csv(text):
    """Texto de datos diarios del SMN → CSV (fecha, precip_mm, evap_mm, tmax_c, tmin_c); «NULO» queda vacío."""
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\n")
    w.writerow(["fecha", "precip_mm", "evap_mm", "tmax_c", "tmin_c"])
    rows = 0
    for line in text.splitlines():
        parts = [p.strip() for p in line.split("\t")]
        if not parts or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", parts[0]):
            continue
        vals = [p for p in parts[1:] if p != ""] if len(parts) > 6 else parts[1:]
        vals = (vals + ["", "", "", ""])[:4]
        vals = ["" if v.upper() in ("NULO", "NULL", "") else v for v in vals]
        w.writerow([parts[0]] + vals)
        rows += 1
    return out.getvalue(), rows


def station_readme(st, saved, missing, when=None):
    when = when or time.strftime("%Y-%m-%d %H:%M")
    lines = ["Estación %s — %s — descargada por Owen (complemento de QGIS)" % (st["CLAVE"], st.get("NOMBRE") or ""),
             "", "Estado: %s" % (st.get("ESTADO") or ""), "Municipio: %s" % (st.get("MUNICIPIO") or ""),
             "Situación: %s" % (st.get("SITUACION") or ""), "Tipo: %s" % (st.get("TIPO_EST") or ""),
             "Datos desde %s hasta %s" % (st.get("INICIO") or "?", st.get("ULT_DATO") or "?"),
             "Coordenadas: %s, %s (altitud %s m)" % (st.get("LATITUD"), st.get("LONGITUD"), st.get("ALTITUD")),
             "Descargado: %s" % when, "", "Archivos:"]
    for name, label, url in saved:
        lines.append("  - %s — %s — %s" % (name, label, url))
    if missing:
        lines += ["", "El SMN no tiene para esta estación: %s" % ", ".join(missing)]
    lines += ["", "Fuente: Servicio Meteorológico Nacional (SMN), CONAGUA. Página: %s" % PAGE_URL]
    return "\n".join(lines) + "\n"


def download_station(st, root, kinds=None, opener=None, cancelled=None):
    """Baja los datos pedidos de una estación (dict con los campos del SHP) a «root/SMN_Estaciones/<clave>».
    Devuelve dict con folder, saved [(archivo, nombre, liga)], missing [nombres], csv (filas de diarios)."""
    kinds = kinds or ALL_KINDS
    folder = station_folder(root, st["CLAVE"])
    os.makedirs(folder, exist_ok=True)
    saved, missing, csv_rows = [], [], None
    for key, field, label in KINDS:
        if key not in kinds:
            continue
        if cancelled and cancelled():
            raise Cancelled()
        url = (st.get(field) or "").strip()
        if not url:
            missing.append(label)
            continue
        try:
            data = fetch(url, opener=opener, cancelled=cancelled)
        except SmnError as exc:
            if "404" in str(exc):
                missing.append(label)
                continue
            raise
        name = file_name(url)
        with open(os.path.join(folder, name), "wb") as fh:
            fh.write(data)
        saved.append((name, label, url))
        if key == "diarios":
            text, csv_rows = daily_csv(data.decode("utf-8", "replace"))
            cname = "diarios_%s.csv" % st["CLAVE"]
            with open(os.path.join(folder, cname), "w", encoding="utf-8", newline="") as fh:
                fh.write(text)
            saved.append((cname, "Datos diarios en CSV (%d días)" % csv_rows, url))
    listed = saved + [x for x in _previous_files(folder) if x[0] not in [n for n, _l, _u in saved]]
    missing = [m for m in missing if m not in [lab for _n, lab, _u in listed]]
    with open(os.path.join(folder, README), "w", encoding="utf-8") as fh:
        fh.write(station_readme(st, listed, missing))
    return {"folder": folder, "saved": saved, "missing": missing, "csv_rows": csv_rows}


def _previous_files(folder):
    """Archivos que ya listaba el LEEME de una descarga anterior y que siguen en la carpeta."""
    out = []
    try:
        with open(os.path.join(folder, README), encoding="utf-8") as fh:
            for line in fh:
                parts = line.strip()[2:].split(" — ") if line.startswith("  - ") else []
                if len(parts) == 3 and os.path.isfile(os.path.join(folder, parts[0])):
                    out.append(tuple(parts))
    except OSError:
        pass
    return out


def downloaded_stations(root):
    """Claves de las estaciones con datos ya descargados (carpetas con LEEME en «root/SMN_Estaciones»)."""
    base = os.path.join(root or "", FOLDER)
    out = []
    if not root or not os.path.isdir(base):
        return out
    for name in sorted(os.listdir(base)):
        c = valid_station(name)
        if c and os.path.isfile(os.path.join(base, name, README)):
            out.append(c)
    return sorted(out, key=int)


def summary(results, errors, root):
    lines = []
    if results:
        lines += ["Descargué datos de %d estación(es) del SMN en «%s»:" % (len(results), os.path.join(root, FOLDER)),
                  ""]
    for r in results:
        st = r["station"]
        lines.append("- **%s** — %s (%s, %s)" % (st["CLAVE"], st.get("NOMBRE") or "", st.get("MUNICIPIO") or "",
                                                  st.get("ESTADO") or ""))
        lines.append("  - Carpeta: %s" % r["folder"])
        lines.append("  - Archivos: %s" % ", ".join(n for n, _l, _u in r["saved"]))
        if r["missing"]:
            lines.append("  - Sin: %s" % ", ".join(r["missing"]))
        if r["saved"]:
            lines.append("  - Liga: %s" % r["saved"][0][2])
    if errors:
        if lines:
            lines.append("")
        for code, msg in errors:
            lines += ["- ✗ **%s**:" % code, "  - " + msg]
    if results:
        lines += ["", "En cada carpeta está %s con las ligas del SMN y las fechas de los datos; los diarios "
                      "también vienen en CSV." % README]
    return "\n".join(lines)


def context_line(root, limit=15):
    """Línea para el contexto del modelo, si hay algo del SMN descargado."""
    if not root or not os.path.isdir(os.path.join(root, FOLDER)):
        return ""
    codes = downloaded_stations(root)
    has_catalog = os.path.isfile(os.path.join(root, FOLDER, CATALOG_SHP))
    if not codes and not has_catalog:
        return ""
    line = "Estaciones del SMN: catálogo %s" % ("descargado" if has_catalog else "sin descargar")
    if codes:
        more = " (+%d)" % (len(codes) - limit) if len(codes) > limit else ""
        line += "; con datos: %s%s" % (", ".join(codes[:limit]), more)
        last = latest_station(root)
        if last and len(codes) > 1:
            line += "; la más reciente: %s" % last
            normal = latest_station(root, normals=True)
            if normal and normal != last:
                line += "; la más reciente con normales: %s" % normal
    return line


def has_normals(root, code):
    """¿La carpeta de la estación tiene alguna normal climatológica (nor9120_…, nor8110_…)?"""
    try:
        return any(f.lower().startswith("nor") for f in os.listdir(os.path.join(root or "", FOLDER, code)))
    except OSError:
        return False


def latest_station(root, normals=False):
    """Estación con datos descargados más recientemente (por la fecha de su LEEME), o None. normals=True: sólo
    las que tienen normales (las que sirven para climogramas y clasificar el clima)."""
    base = os.path.join(root or "", FOLDER)
    best = None
    for c in downloaded_stations(root):
        if normals and not has_normals(root, c):
            continue
        try:
            when = os.path.getmtime(os.path.join(base, c, README))
        except OSError:
            continue
        if best is None or when > best[0]:
            best = (when, c)
    return best[1] if best else None
