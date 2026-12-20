"""Servicio Sismológico Nacional (SSN, UNAM): sismos de México bajo pedido (Python puro, sin QGIS).

De dónde salen los datos (todo se baja cuando se pide; nada viene dentro del complemento):

- recientes: el RSS del SSN (`www.ssn.unam.mx/rss/ultimos-sismos.xml`, los ~15 últimos, con su referencia «X km al
  SUR de PUEBLO, EDO») + los de los últimos días que el SSN publica en EMSC.
- fuertes: la lista de sismos fuertes del SSN (`www2.ssn.unam.mx:8080/sismos-fuertes/`, desde 1900, M≥5.5 aprox.).
- catalogo: el catálogo completo del SSN (`www2.ssn.unam.mx:8080/catalogo/`) pide resolver un captcha, así que Owen
  NO lo descarga solo: si el usuario baja el CSV («SSNMX_catalogo_….csv») y lo deja en la carpeta de descargas, en
  `SSN_Sismos/catalogo_ssn` o en su carpeta Descargas, Owen lo usa. Si no hay CSV, Owen pide el periodo al servicio
  FDSN de EMSC (`seismicportal.eu`), donde el SSN publica sus localizaciones (autor «UNM», M≥3 aprox.); con
  provider=usgs usa el catálogo ComCat del USGS. Antes de 1998 EMSC casi no tiene datos: se agregan los sismos
  fuertes del SSN.

Este módulo sólo arma URLs, lee los formatos (CSV del SSN, RSS, tabla de sismos fuertes, texto FDSN de EMSC, CSV del
USGS), filtra, resume y explica. La red, GDAL y QGIS van en tools/ssn_tools.py.
"""

import csv
import datetime as _dt
import html
import io
import math
import os
import re

FOLDER = "SSN_Sismos"
CSV_FOLDER = "catalogo_ssn"
README = "LEEME_Owen.txt"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Owen-QGIS"

RSS_URL = "http://www.ssn.unam.mx/rss/ultimos-sismos.xml"
STRONG_URL = "http://www2.ssn.unam.mx:8080/sismos-fuertes/"
CATALOG_PAGE = "http://www2.ssn.unam.mx:8080/catalogo/"
EMSC_URL = "https://www.seismicportal.eu/fdsnws/event/1/query"
USGS_URL = "https://earthquake.usgs.gov/fdsnws/event/1/query"
CREDIT = ("Servicio Sismológico Nacional (SSN), Instituto de Geofísica, UNAM, México (www.ssn.unam.mx). "
          "Datos preliminares sujetos a revisión.")
CREDIT_EMSC = "Localizaciones del SSN (autor UNM) y de otras agencias publicadas por EMSC (www.seismicportal.eu)."
CREDIT_USGS = "Catálogo ComCat del USGS (earthquake.usgs.gov)."

# Rectángulo de búsqueda del propio SSN (lat 13–33, lon −118 a −85): México y sus mares.
MEXICO_BBOX = (-118.0, 13.0, -85.0, 33.0)
EMSC_SINCE = 1998          # antes de esto EMSC casi no tiene sismos de México

# Abreviaturas que usa el SSN en «Referencia de localización» → clave INEGI del estado.
ABBR = {"AGS": "01", "BC": "02", "BCS": "03", "CAMP": "04", "COAH": "05", "COL": "06", "CHIS": "07", "CHIH": "08",
        "CDMX": "09", "DF": "09", "DGO": "10", "GTO": "11", "GRO": "12", "HGO": "13", "JAL": "14", "MEX": "15",
        "MICH": "16", "MOR": "17", "NAY": "18", "NL": "19", "OAX": "20", "PUE": "21", "QRO": "22", "QR": "23",
        "SLP": "24", "SIN": "25", "SON": "26", "TAB": "27", "TAMS": "28", "TAMPS": "28", "TLAX": "29", "VER": "30",
        "YUC": "31", "ZAC": "32"}
ABBR_OF = {}
for _a, _c in ABBR.items():
    ABBR_OF.setdefault(_c, _a)

# Rectángulo aproximado de cada estado (lon min, lat min, lon max, lat max): sólo para PEDIR al servidor lo de la zona
# (con margen para los del mar). El estado de cada sismo sale de la referencia del SSN o del contorno del Marco.
STATE_BBOX = {
    "01": (-102.88, 21.62, -101.83, 22.46), "02": (-117.13, 28.0, -112.65, 32.72),
    "03": (-115.2, 22.87, -109.4, 28.0), "04": (-92.47, 17.81, -89.12, 20.85),
    "05": (-103.96, 24.54, -99.84, 29.88), "06": (-104.7, 18.68, -103.48, 19.51),
    "07": (-94.14, 14.53, -90.37, 17.99), "08": (-109.07, 25.56, -103.31, 31.78),
    "09": (-99.37, 19.05, -98.94, 19.59), "10": (-107.21, 22.34, -102.47, 26.84),
    "11": (-102.1, 19.91, -99.67, 21.84), "12": (-102.19, 16.32, -98.0, 18.89),
    "13": (-99.86, 19.6, -97.98, 21.4), "14": (-105.7, 18.92, -101.51, 22.75),
    "15": (-100.61, 18.37, -98.6, 20.29), "16": (-103.74, 17.92, -100.06, 20.39),
    "17": (-99.49, 18.33, -98.63, 19.13), "18": (-105.77, 20.6, -103.72, 23.08),
    "19": (-101.21, 23.16, -98.42, 27.8), "20": (-98.55, 15.65, -93.87, 18.67),
    "21": (-99.07, 17.86, -96.72, 20.84), "22": (-100.6, 20.01, -99.04, 21.67),
    "23": (-89.3, 17.89, -86.71, 21.6), "24": (-102.3, 21.16, -98.33, 24.49),
    "25": (-109.45, 22.47, -105.39, 26.94), "26": (-115.05, 26.3, -108.42, 32.5),
    "27": (-94.13, 17.25, -90.98, 18.65), "28": (-100.14, 22.2, -97.14, 27.68),
    "29": (-98.71, 19.1, -97.62, 19.73), "30": (-98.68, 17.14, -93.6, 22.47),
    "31": (-90.41, 19.55, -87.53, 21.6), "32": (-104.36, 21.04, -100.74, 25.13)}
COASTAL = {"02", "03", "04", "06", "07", "12", "14", "16", "18", "20", "23", "25", "26", "27", "28", "30", "31"}

# Regiones de Flinn-Engdahl (nombres de EMSC/USGS) → estado. Sirven cuando no hay referencia del SSN ni contornos.
_FE = [("BAJA CALIFORNIA SUR", "03"), ("BAJA CALIFORNIA", "02"), ("SONORA", "26"), ("CHIHUAHUA", "08"),
       ("SINALOA", "25"), ("DURANGO", "10"), ("NAYARIT", "18"), ("JALISCO", "14"), ("COLIMA", "06"),
       ("MICHOACAN", "16"), ("GUERRERO", "12"), ("OAXACA", "20"), ("CHIAPAS", "07"), ("VERACRUZ", "30"),
       ("PUEBLA", "21"), ("MORELOS", "17"), ("TABASCO", "27"), ("COAHUILA", "05"), ("NUEVO LEON", "19"),
       ("TAMAULIPAS", "28"), ("ZACATECAS", "32"), ("SAN LUIS POTOSI", "24"), ("GUANAJUATO", "11"),
       ("QUERETARO", "22"), ("HIDALGO", "13"), ("TLAXCALA", "29"), ("CAMPECHE", "04"), ("YUCATAN", "31"),
       ("QUINTANA ROO", "23"), ("AGUASCALIENTES", "01"), ("MEXICO CITY", "09"), ("DISTRITO FEDERAL", "09")]

# Clases para mapas y resúmenes.
DEPTH_CLASSES = [(0, 20, "0–20 km (muy someros)", "#d7191c"), (20, 40, "20–40 km (someros)", "#fdae61"),
                 (40, 70, "40–70 km (someros profundos)", "#ffffbf"), (70, 150, "70–150 km (intermedios)", "#abd9e9"),
                 (150, 700, "más de 150 km (intermedios profundos)", "#2c7bb6")]
MAG_CLASSES = [(-1, 4, "menor (M<4)"), (4, 5, "ligero (4–4.9)"), (5, 6, "moderado (5–5.9)"), (6, 7, "fuerte (6–6.9)"),
               (7, 8, "mayor (7–7.9)"), (8, 10, "gran sismo (M≥8)")]

FIELDS = ["fecha", "hora", "fecha_utc", "anio", "mes", "latitud", "longitud", "profundidad", "magnitud", "tipo_mag",
          "referencia", "estado", "cve_ent", "clase_prof", "clase_mag", "fuente", "autor", "estatus", "id"]


class SSNError(Exception):
    """Un archivo o respuesta que no se puede leer."""


# ------------------------------------------------------------------ utilidades
def plain(text):
    import unicodedata
    t = unicodedata.normalize("NFKD", str(text or ""))
    return "".join(c for c in t if not unicodedata.combining(c)).lower()


def state_name(cve):
    from . import marco
    s = marco.state(cve) if cve else None
    return s["short"] if s else ""


def _num(v):
    try:
        v = str(v).strip().replace(",", ".")
        if v in ("", "-", "nan"):
            return None
        return float(v)
    except (TypeError, ValueError):
        return None


def depth_class(depth):
    if depth is None:
        return ""
    for lo, hi, name, _c in DEPTH_CLASSES:
        if lo <= depth < hi:
            return name
    return DEPTH_CLASSES[-1][2]


def mag_class(mag):
    if mag is None:
        return "sin magnitud"
    for lo, hi, name in MAG_CLASSES:
        if lo <= mag < hi:
            return name
    return MAG_CLASSES[-1][2]


def state_from_reference(ref):
    """«15 km al NORESTE de  ARRIAGA , CHIS» → "07"; "" si no se reconoce."""
    if not ref or "," not in ref:
        return ""
    ab = re.sub(r"[^A-Z]", "", ref.rsplit(",", 1)[1].upper())
    return ABBR.get(ab, "")


def state_from_region(name):
    """Región de Flinn-Engdahl («OFFSHORE GUERRERO, MEXICO») → clave del estado o ""."""
    n = plain(name).upper()
    for word, cve in _FE:
        if word in n:
            return cve
    return ""


def region_es(name):
    """«OFFSHORE CHIAPAS, MEXICO» → «Frente a la costa de Chiapas»; «GUERRERO, MEXICO» → «Guerrero»."""
    n = (name or "").upper().replace(", MEXICO", "").strip()
    for pre, es in (("OFFSHORE ", "Frente a la costa de "), ("OFF COAST OF ", "Frente a la costa de "),
                    ("NEAR COAST OF ", "Cerca de la costa de "), ("SOUTHERN ", "Sur de "), ("NORTHERN ", "Norte de "),
                    ("CENTRAL ", "Centro de ")):
        if n.startswith(pre):
            return es + n[len(pre):].title().replace(" De ", " de ")
    n = {"MEXICO": "México", "GULF OF CALIFORNIA": "Golfo de California", "REVILLA GIGEDO ISLANDS REGION":
         "Región de las islas Revillagigedo", "MEXICO-GUATEMALA BORDER REGION": "Frontera México-Guatemala",
         "CENTRAL MEXICO": "Centro de México", "SOUTHERN MEXICO": "Sur de México"}.get(n, n.title())
    return n.replace("Michoacan", "Michoacán").replace("Nuevo Leon", "Nuevo León").replace("Yucatan", "Yucatán")


def in_mexico_region(name):
    """¿La región de EMSC/USGS es de México (incluye sus mares)? Descarta Texas, Guatemala, California…"""
    n = plain(name).upper()
    if not n:
        return True
    if "NEW MEXICO" in n:
        return False
    if "MEXICO" in n or "GULF OF CALIFORNIA" in n or "REVILLA" in n or "BAJA CALIFORNIA" in n:
        return True
    return bool(state_from_region(n))


def mexico_local(utc):
    """datetime UTC → hora del centro de México (UTC−6; con horario de verano antes de nov-2022)."""
    off = -6
    if utc.year < 2022 or (utc.year == 2022 and utc.month < 11):
        y = utc.year
        # 1.er domingo de abril 8:00 UTC — último domingo de octubre 7:00 UTC (reglas de 1996–2022)
        a = _dt.datetime(y, 4, 1, 8)
        a += _dt.timedelta(days=(6 - a.weekday()) % 7)
        o = _dt.datetime(y, 10, 31, 7)
        o -= _dt.timedelta(days=(o.weekday() + 1) % 7)
        if a <= utc < o:
            off = -5
    return utc + _dt.timedelta(hours=off)


def _record(fecha, hora, lat, lon, prof, mag, ref="", utc=None, fuente="SSN", autor="UNM", estatus="", tipo_mag="",
            ev_id="", cve=""):
    lat, lon, prof, mag = _num(lat), _num(lon), _num(prof), _num(mag)
    if lat is None or lon is None:
        return None
    cve = cve or state_from_reference(ref)
    y = m = None
    try:
        y, m = int(fecha[:4]), int(fecha[5:7])
    except (TypeError, ValueError):
        pass
    return {"fecha": fecha or "", "hora": hora or "", "fecha_utc": utc or "", "anio": y, "mes": m, "latitud": lat,
            "longitud": lon, "profundidad": prof, "magnitud": mag, "tipo_mag": tipo_mag or "",
            "referencia": " ".join((ref or "").split()), "estado": state_name(cve), "cve_ent": cve,
            "clase_prof": depth_class(prof), "clase_mag": mag_class(mag), "fuente": fuente, "autor": autor or "",
            "estatus": estatus or "", "id": ev_id or ""}


# ------------------------------------------------------------------ lectores
def parse_ssn_csv(text):
    """CSV del catálogo del SSN (4 líneas de encabezado, la tabla y 7 de aviso al final)."""
    lines = text.splitlines()
    start = None
    for i, ln in enumerate(lines[:40]):
        p = plain(ln)
        if "fecha" in p and "magnitud" in p and "latitud" in p:
            start = i
            break
    if start is None:
        raise SSNError("No parece un catálogo del SSN (no encontré las columnas Fecha, Magnitud, Latitud…).")
    rows = list(csv.reader(io.StringIO("\n".join(lines[start:]))))
    head = [plain(h).strip() for h in rows[0]]

    def col(*names):
        for nm in names:
            for k, h in enumerate(head):
                if h.startswith(nm):
                    return k
        return None
    ix = {"fecha": col("fecha"), "hora": col("hora"), "mag": col("magnitud"), "lat": col("latitud"),
          "lon": col("longitud"), "prof": col("profundidad"), "ref": col("referencia"), "fu": col("fecha utc"),
          "hu": col("hora utc"), "est": col("estatus")}
    if any(ix[k] is None for k in ("fecha", "mag", "lat", "lon")):
        raise SSNError("Faltan columnas de fecha, magnitud o coordenadas del SSN.")
    out = []
    for r in rows[1:]:
        if len(r) < 6 or ix["fecha"] >= len(r) or not re.match(r"\d{4}-\d{2}-\d{2}", (r[ix["fecha"]] or "").strip()):
            continue

        def g(k):
            j = ix.get(k)
            return r[j].strip() if j is not None and j < len(r) else ""
        utc = ("%sT%s" % (g("fu"), g("hu"))) if g("fu") else ""
        rec = _record(g("fecha"), g("hora"), g("lat"), g("lon"), g("prof"), g("mag"), g("ref"), utc,
                      fuente="SSN (catálogo)", estatus=g("est"))
        if rec:
            out.append(rec)
    return out


def verify_download(path, query):
    """Confirma que hay sismos utilizables en el periodo antes de poner el CSV en el catálogo local."""
    # Basta una muestra inicial. No se duplica en memoria todo el archivo en el hilo gráfico.
    with open(path, "rb") as stream:
        raw = stream.read(512*1024)
    try:
        content = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        content = raw.decode("latin-1")
    if content.lstrip().startswith("<"):
        raise SSNError("La respuesta es una página y no un catálogo.")
    rows = parse_ssn_csv(content)
    if not any(query["start"] <= r["fecha"][:10] <= query["end"]
               and -90 <= r["latitud"] <= 90 and -180 <= r["longitud"] <= 180 for r in rows):
        raise SSNError("Sin registros válidos en el periodo indicado.")


def csv_period(name):
    """«SSNMX_catalogo_19000801_20190801…csv» → ("1900-08-01", "2019-08-01") o None."""
    m = re.search(r"(\d{8})_(\d{8})", os.path.basename(name or ""))
    if not m:
        return None
    a, b = m.group(1), m.group(2)
    return "%s-%s-%s" % (a[:4], a[4:6], a[6:]), "%s-%s-%s" % (b[:4], b[4:6], b[6:])


def parse_rss(text):
    out = []
    for item in re.findall(r"<item>(.*?)</item>", text, re.S):
        title = html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", (re.search(r"<title>(.*?)</title>", item, re.S)
                                                                    or [None, ""])[1])).strip()
        desc = html.unescape(item)
        m = re.match(r"\s*([\d.]+|[^,]*?)\s*,\s*(.*)", title)
        mag, ref = (m.group(1), m.group(2)) if m else ("", title)
        f = re.search(r"Fecha:\s*(\d{4}-\d{2}-\d{2})\s+(\d{2}:\d{2}:\d{2})", desc)
        ll = re.search(r"Lat/Lon:\s*(-?[\d.]+)\s*/\s*(-?[\d.]+)", desc)
        p = re.search(r"Profundidad:\s*([\d.]+)", desc)
        if not (f and ll):
            continue
        rec = _record(f.group(1), f.group(2), ll.group(1), ll.group(2), p.group(1) if p else None, mag, ref,
                      fuente="SSN (últimos sismos)")
        if rec:
            out.append(rec)
    return out


def parse_strong(text):
    """Tabla de sismos fuertes del SSN (cada renglón trae un formulario con los datos en campos ocultos)."""
    out = []
    pat = re.compile(r"name='fecha' value='([^']*)'.*?name='hora' value='([^']*)'.*?name='latitud' value='([^']*)'"
                     r".*?name='longitud' value='([^']*)'.*?name='profundidad' value='([^']*)'.*?name='magnitud' "
                     r"value='([^']*)'.*?name='epicentro' value='([^']*)'", re.S)
    for f, h, la, lo, pr, mg, ep in pat.findall(text):
        rec = _record(f, h, la, lo, pr, mg, html.unescape(ep), fuente="SSN (sismos fuertes)")
        if rec:
            out.append(rec)
    if not out:
        raise SSNError("La página de sismos fuertes del SSN cambió o llegó vacía.")
    return out


def parse_emsc(text):
    """Formato «text» de FDSN (EMSC): #EventID|Time|Latitude|Longitude|Depth/km|Author|…|MagType|Magnitude|…|Name."""
    out = []
    for ln in text.splitlines():
        if not ln or ln.startswith("#"):
            continue
        p = ln.split("|")
        if len(p) < 13:
            continue
        try:
            utc = _dt.datetime.strptime(p[1][:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            continue
        if not in_mexico_region(p[12]):
            continue
        loc = mexico_local(utc)
        author = p[5].strip()
        rec = _record(loc.strftime("%Y-%m-%d"), loc.strftime("%H:%M:%S"), p[2], p[3], p[4], p[10], region_es(p[12]),
                      utc.strftime("%Y-%m-%dT%H:%M:%S"), fuente="SSN vía EMSC" if author == "UNM" else
                      "EMSC (%s)" % author, autor=author, tipo_mag=p[9], ev_id=p[0],
                      cve=state_from_region(p[12]))
        if rec:
            out.append(rec)
    return out


def parse_usgs(text, international=False):
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        try:
            utc = _dt.datetime.strptime(r["time"][:19], "%Y-%m-%dT%H:%M:%S")
        except (KeyError, ValueError):
            continue
        if r.get("type", "earthquake") != "earthquake" or (not international and not in_mexico_region(r.get("place", ""))):
            continue
        loc = utc if international else mexico_local(utc)
        rec = _record(loc.strftime("%Y-%m-%d"), loc.strftime("%H:%M:%S"), r.get("latitude"), r.get("longitude"),
                      r.get("depth"), r.get("mag"), r.get("place", ""), utc.strftime("%Y-%m-%dT%H:%M:%S"),
                      fuente="USGS", autor=r.get("net", ""), estatus=r.get("status", ""), tipo_mag=r.get("magType"),
                      ev_id=r.get("id", ""), cve=state_from_region(r.get("place", "")))
        if rec:
            if international:
                rec.update(cve_ent="", estado="")
            out.append(rec)
    return out


# ------------------------------------------------------------------ consultas
def bbox_for(states=None, pad=None):
    """Rectángulo para pedir al servidor: el de los estados (con margen; más en los costeros) o todo México."""
    if not states:
        return MEXICO_BBOX
    xs, ys = [], []
    for c in states:
        b = STATE_BBOX.get(c)
        if not b:
            continue
        p = pad if pad is not None else (1.5 if c in COASTAL else 0.3)
        xs += [b[0] - p, b[2] + p]
        ys += [b[1] - p, b[3] + p]
    if not xs:
        return MEXICO_BBOX
    return (max(min(xs), -118.0), max(min(ys), 12.0), min(max(xs), -84.0), min(max(ys), 33.5))


def chunks(start, end, days):
    """Parte [start, end] (fechas ISO) en tramos de `days` días: EMSC y USGS limitan los renglones por pedido."""
    a = _dt.date.fromisoformat(start)
    b = _dt.date.fromisoformat(end)
    out = []
    while a <= b:
        c = min(b, a + _dt.timedelta(days=days - 1))
        out.append((a.isoformat(), c.isoformat()))
        a = c + _dt.timedelta(days=1)
    return out


def chunk_days(start, end, min_mag):
    """Días por pedido según cuántos sismos se esperan (México: ~1,000 al mes con M≥3 en EMSC)."""
    m = 3.0 if min_mag is None else float(min_mag)
    if m >= 5:
        return 3660
    if m >= 4.5:
        return 1830
    if m >= 4:
        return 730
    if m >= 3.5:
        return 180
    return 90


def emsc_url(start, end, bbox, min_mag=None, max_mag=None, min_depth=None, max_depth=None):
    from urllib.parse import urlencode
    q = {"format": "text", "start": start, "end": end + "T23:59:59", "minlat": bbox[1], "maxlat": bbox[3],
         "minlon": bbox[0], "maxlon": bbox[2], "limit": 20000, "orderby": "time-asc"}
    for k, v in (("minmag", min_mag), ("maxmag", max_mag), ("mindepth", min_depth), ("maxdepth", max_depth)):
        if v is not None:
            q[k] = v
    return EMSC_URL + "?" + urlencode(q)


def usgs_url(start, end, bbox, min_mag=None, max_mag=None, min_depth=None, max_depth=None):
    from urllib.parse import urlencode
    q = {"format": "csv", "starttime": start, "endtime": end + "T23:59:59", "minlatitude": bbox[1],
         "maxlatitude": bbox[3], "minlongitude": bbox[0], "maxlongitude": bbox[2], "orderby": "time-asc",
         "limit": 20000}
    for k, v in (("minmagnitude", min_mag), ("maxmagnitude", max_mag), ("mindepth", min_depth),
                 ("maxdepth", max_depth)):
        if v is not None:
            q[k] = v
    return USGS_URL + "?" + urlencode(q)


def filter_records(recs, start=None, end=None, min_mag=None, max_mag=None, min_depth=None, max_depth=None,
                   states=None, bbox=None):
    out = []
    for r in recs:
        if start and r["fecha"] < start:
            continue
        if end and r["fecha"] > end:
            continue
        m, d = r["magnitud"], r["profundidad"]
        if min_mag is not None and (m is None or m < float(min_mag) - 1e-9):
            continue
        if max_mag is not None and (m is None or m > float(max_mag) + 1e-9):
            continue
        if min_depth is not None and (d is None or d < float(min_depth)):
            continue
        if max_depth is not None and (d is None or d > float(max_depth)):
            continue
        if states and r["cve_ent"] and r["cve_ent"] not in states:
            continue
        if states and not r["cve_ent"]:
            b = bbox_for(states)
            if not (b[0] <= r["longitud"] <= b[2] and b[1] <= r["latitud"] <= b[3]):
                continue
        if bbox and not (bbox[0] <= r["longitud"] <= bbox[2] and bbox[1] <= r["latitud"] <= bbox[3]):
            continue
        out.append(r)
    return out


def dedupe(recs, seconds=60, km=60):
    """Junta listas de varias fuentes sin repetir el mismo sismo (misma hora ±1 min y cerca); gana la primera."""
    out, seen = [], []
    for r in recs:
        key = r["fecha"] + " " + r["hora"]
        try:
            t = _dt.datetime.strptime(key, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            out.append(r)
            continue
        dup = False
        for t2, la, lo in seen:
            if abs((t - t2).total_seconds()) <= seconds and distance_km(la, lo, r["latitud"], r["longitud"]) <= km:
                dup = True
                break
        if not dup:
            seen.append((t, r["latitud"], r["longitud"]))
            out.append(r)
    return out


def distance_km(lat1, lon1, lat2, lon2):
    p = math.pi / 180
    a = (math.sin((lat2 - lat1) * p / 2) ** 2
         + math.cos(lat1 * p) * math.cos(lat2 * p) * math.sin((lon2 - lon1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(min(1.0, a)))


def find_local_csvs(folders):
    """CSV del catálogo del SSN que el usuario ya bajó: [(ruta, (inicio, fin) o None)], el más nuevo primero."""
    out = []
    for d in folders:
        if not d or not os.path.isdir(d):
            continue
        for f in os.listdir(d):
            if f.lower().startswith("ssnmx_catalogo") and f.lower().endswith(".csv"):
                p = os.path.join(d, f)
                out.append((p, csv_period(f), os.path.getmtime(p)))
    out.sort(key=lambda x: -x[2])
    return [(p, per) for p, per, _t in out]


def covering_csv(found, start, end, query=None):
    """El primer CSV cuyo periodo cubre [start, end]. Si Owen lo bajó (trae «<csv>.owen.json» con sus filtros) también
    debe cubrir la magnitud, la profundidad y los estados de `query` (dict de `catalog_query`)."""
    for p, per in found:
        if per and start and end and per[0] <= start and per[1] >= end:
            meta = read_csv_meta(p)
            if meta is None or query is None or meta_covers(meta, query):
                return p
    return None


# ------------------------------------------------------------------ catálogo oficial con captcha (ventana de Owen)
SSN_EARLY_FULL = 2017     # antes de esto EMSC trae pocos sismos chicos del SSN: conviene el catálogo oficial


def catalog_query(start, end, mn=None, mx=None, dmin=None, dmax=None, cves=None):
    """Lo que Owen escribe en el formulario del catálogo del SSN (estados con las abreviaturas del SSN)."""
    return {"start": start, "end": end, "min_mag": mn, "max_mag": mx, "min_depth": dmin, "max_depth": dmax,
            "states": [ABBR_OF[c] for c in (cves or []) if c in ABBR_OF]}


def needs_official(provider, start, mn):
    """¿Conviene el catálogo oficial (captcha) en vez de EMSC? Sí si se pide el SSN, sismos chicos o años viejos."""
    if provider == "ssn":
        return True
    if provider != "auto":
        return False
    return mn is None or mn < 3 or int((start or "1900")[:4]) < SSN_EARLY_FULL


def catalog_name(q):
    """«SSNMX_catalogo_20150101_20251231_owen_GRO_OAX_m4.csv» (las fechas en el nombre las lee csv_period)."""
    bits = [q["start"].replace("-", ""), q["end"].replace("-", ""), "owen"]
    bits += q.get("states") or ["MX"]
    if q.get("min_mag") is not None:
        bits.append("m%g" % q["min_mag"])
    return "SSNMX_catalogo_%s.csv" % "_".join(bits)


def read_csv_meta(path):
    import json
    try:
        with open(path + ".owen.json", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def write_csv_meta(path, q):
    import json
    with open(path + ".owen.json", "w", encoding="utf-8") as fh:
        json.dump(q, fh, ensure_ascii=False, indent=1)


def meta_covers(meta, q):
    """¿El CSV bajado con los filtros `meta` contiene todo lo que pide `q`?"""
    def low_ok(have, want):
        return have is None or (want is not None and want >= have)

    def high_ok(have, want):
        return have is None or (want is not None and want <= have)
    if not (low_ok(meta.get("min_mag"), q.get("min_mag")) and high_ok(meta.get("max_mag"), q.get("max_mag"))):
        return False
    if not (low_ok(meta.get("min_depth"), q.get("min_depth")) and high_ok(meta.get("max_depth"), q.get("max_depth"))):
        return False
    have = set(meta.get("states") or [])
    want = set(q.get("states") or [])
    return not have or (bool(want) and want <= have)


def form_script(q):
    """JavaScript que llena el formulario del catálogo del SSN, pide el CSV y, cuando el usuario resuelve el captcha,
    pulsa «Buscar» solo. Devuelve 'ok' o el motivo por el que no pudo."""
    import json
    return """(function(q){
  if (typeof jQuery === 'undefined' || !document.getElementById('initialDate')) return 'sin formulario';
  var $ = jQuery;
  $('#initialDate').val(q.start); $('#finalDate').val(q.end);
  $('#localTimezone').prop('checked', true);
  if (q.min_mag !== null || q.max_mag !== null) {
    $('#customMagnitudeRange').prop('checked', true).trigger('change');
    $('#initialMagnitude').val(q.min_mag === null ? 0 : q.min_mag);
    $('#finalMagnitude').val(q.max_mag === null ? 9.9 : q.max_mag);
  } else { $('#defaultMagnitudeRange').prop('checked', true).trigger('change'); }
  if (q.min_depth !== null || q.max_depth !== null) {
    $('#customDepthRange').prop('checked', true).trigger('change');
    $('#depthIniInput').val(q.min_depth === null ? 0 : q.min_depth);
    $('#depthFinInput').val(q.max_depth === null ? 400 : q.max_depth);
  } else { $('#defaultDepthRange').prop('checked', true).trigger('change'); }
  $('#statesFilter').prop('checked', true).trigger('change');
  var s = document.getElementById('states');
  for (var i = 0; i < s.options.length; i++) {
    var o = s.options[i];
    o.selected = q.states.length ? q.states.indexOf(o.value) >= 0 : o.value === 'TODOS';
  }
  if (s.sumo) { try { s.sumo.reload(); } catch (e) {} }
  $('#listOutput').prop('checked', false); $('#mapOutput').prop('checked', false);
  $('#csvOutput').prop('checked', true);
  $('.output-label-csv').css('color', '#000'); $('.output-icon-csv').css('opacity', '1');
  setTimeout(function () { try { $('.modal').modal('hide'); } catch (e) {} }, 400);
  if (!window.__owenHooked) {
    window.__owenHooked = true;
    var orig = window.checkCaptcha;
    window.checkCaptcha = function () {
      if (orig) { try { orig(); } catch (e) {} }
      setTimeout(function () {
        var b = document.getElementById('inputType'); b.disabled = false; b.click();
      }, 500);
    };
  }
  var c = document.querySelector('.g-recaptcha');
  if (c) c.scrollIntoView({block: 'center'});
  return 'ok';
})(%s)""" % json.dumps(q)


# ------------------------------------------------------------------ fechas, magnitudes y profundidad en el texto
_MONTHS = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
           "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12, "january": 1,
           "february": 2, "march": 3, "april": 4, "may": 5, "june": 6, "july": 7, "august": 8, "september": 9,
           "october": 10, "november": 11, "december": 12, "janeiro": 1, "fevereiro": 2, "marco": 3, "maio": 5,
           "junho": 6, "julho": 7, "setembro": 9, "outubro": 10, "novembro": 11, "dezembro": 12, "janvier": 1,
           "fevrier": 2, "mars": 3, "avril": 4, "mai": 5, "juin": 6, "juillet": 7, "aout": 8, "septembre": 9,
           "octobre": 10, "decembre": 12, "ene": 1, "feb": 2, "mar": 3, "abr": 4, "jun": 6, "jul": 7, "ago": 8,
           "sep": 9, "sept": 9, "oct": 10, "nov": 11, "dic": 12}
_MONTH_RE = "|".join(sorted(_MONTHS, key=len, reverse=True))
_NUMW = {"un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
         "nueve": 9, "diez": 10, "quince": 15, "veinte": 20, "treinta": 30, "cincuenta": 50, "cien": 100}


def _last_day(y, m):
    return (_dt.date(y + (m == 12), m % 12 + 1, 1) - _dt.timedelta(days=1)).day


def _date_of(tok, end=False):
    """«2017», «septiembre de 2017», «19 de septiembre de 2017», «2017-09-19», «19/09/2017» → fecha ISO."""
    tok = tok.strip()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", tok)
    if m:
        return "%04d-%02d-%02d" % tuple(int(x) for x in m.groups())
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", tok)
    if m:
        return "%04d-%02d-%02d" % (int(m.group(3)), int(m.group(2)), int(m.group(1)))
    m = re.fullmatch(r"(\d{1,2})\s+(?:de\s+)?(%s)\.?\s+(?:de\s+|del\s+)?(\d{4})" % _MONTH_RE, tok)
    if m:
        return "%04d-%02d-%02d" % (int(m.group(3)), _MONTHS[m.group(2)], int(m.group(1)))
    m = re.fullmatch(r"(%s)\.?\s+(?:de\s+|del\s+)?(\d{4})" % _MONTH_RE, tok)
    if m:
        y, mo = int(m.group(2)), _MONTHS[m.group(1)]
        return "%04d-%02d-%02d" % (y, mo, _last_day(y, mo) if end else 1)
    m = re.fullmatch(r"(\d{4})", tok)
    if m and 1900 <= int(tok) <= 2100:
        return "%s-12-31" % tok if end else "%s-01-01" % tok
    return None


_DATE_TOK = (r"\d{4}-\d{1,2}-\d{1,2}|\d{1,2}/\d{1,2}/\d{4}|\d{1,2}\s+(?:de\s+)?(?:%s)\.?\s+(?:de\s+|del\s+)?\d{4}|"
             r"(?:%s)\.?\s+(?:de\s+|del\s+)?\d{4}|(?:19|20)\d{2}" % (_MONTH_RE, _MONTH_RE))


def period_in(text, today=None):
    """Periodo que pide un texto ya normalizado (sin acentos, minúsculas) → (inicio, fin, etiqueta) o None.

    «de 2010 a 2020», «entre enero de 2020 y marzo de 2021», «del 1 de enero de 2020 al 31 de diciembre de 2022»,
    «en 2017», «septiembre de 2017», «desde 2000», «los últimos 10 años», «el último mes», «esta semana», «hoy»,
    «ayer», «este año», «el año pasado», «últimos 30 días»."""
    today = today or _dt.date.today()
    n = text
    m = re.search(r"\b(?:de|del|desde|entre|from|between|entre|du)\s+(?:el\s+)?(%s)\s+(?:a|al|hasta|y|to|and|e|ate|"
                  r"au|et|-)\s+(?:el\s+)?(%s)\b" % (_DATE_TOK, _DATE_TOK), n)
    if not m:
        m = re.search(r"\b(%s)\s*(?:-|–|a|al)\s*(%s)\b" % (_DATE_TOK, _DATE_TOK), n)
    if m:
        a, b = _date_of(m.group(1)), _date_of(m.group(2), end=True)
        if a and b:
            if a > b:
                a, b = _date_of(m.group(2)), _date_of(m.group(1), end=True)
            return a, b, "%s a %s" % (a, b)
    m = re.search(r"\b(?:desde|since|depuis|a partir de|despues de)\s+(?:el\s+)?(%s)\b" % _DATE_TOK, n)
    if m and _date_of(m.group(1)):
        return _date_of(m.group(1)), today.isoformat(), "desde %s" % m.group(1)
    m = re.search(r"\b(?:ultim[oa]s?|last|past|pasad[oa]s|derniers?|dernieres?)\s+(\d+|%s)\s+"
                  r"(anos?|years?|anos|ans|annees|mes(?:es)?|months?|meses|mois|semanas?|weeks?|semaines?|dias?|days?|"
                  r"jours?)\b" % "|".join(_NUMW), n)
    if m:
        k = int(m.group(1)) if m.group(1).isdigit() else _NUMW[m.group(1)]
        u = m.group(2)
        days = (365.25 * k if u.startswith(("an", "ye")) else 30.44 * k if u.startswith(("mes", "mo", "moi"))
                else 7 * k if u.startswith(("sem", "we")) else k)
        a = today - _dt.timedelta(days=int(round(days)))
        return a.isoformat(), today.isoformat(), "últimos %d %s" % (k, u)
    if re.search(r"\b(?:hoy|today|aujourd'?hui|hoje)\b", n):
        return today.isoformat(), today.isoformat(), "hoy"
    if re.search(r"\b(?:ayer|yesterday|hier|ontem)\b", n):
        y = (today - _dt.timedelta(days=1)).isoformat()
        return y, today.isoformat(), "desde ayer"
    if re.search(r"\b(?:esta semana|this week|cette semaine|ultima semana|la semana|last week|semana pasada)\b", n):
        return (today - _dt.timedelta(days=7)).isoformat(), today.isoformat(), "última semana"
    if re.search(r"\b(?:este mes|this month|ce mois|ultimo mes|last month|mes pasado|el mes)\b", n):
        return (today - _dt.timedelta(days=31)).isoformat(), today.isoformat(), "último mes"
    if re.search(r"\b(?:este ano|this year|cette annee|este ano)\b", n):
        return "%d-01-01" % today.year, today.isoformat(), "este año"
    if re.search(r"\b(?:ano pasado|last year|l'annee derniere|ultimo ano)\b", n):
        return "%d-01-01" % (today.year - 1), "%d-12-31" % (today.year - 1), "año %d" % (today.year - 1)
    m = re.search(r"\b(%s)\b" % _DATE_TOK, n)
    if m:
        a, b = _date_of(m.group(1)), _date_of(m.group(1), end=True)
        if a and b:
            if b > today.isoformat():
                b = today.isoformat()
            return a, b, m.group(1)
    return None


def magnitudes_in(text):
    """(min, max) de magnitud pedidos: «mayores de 5», «M≥6», «magnitud 4 a 6», «de más de 7», «M5+»."""
    n = text.replace(",", ".")
    num = r"(\d(?:\.\d)?)"
    m = re.search(r"\b(?:magnitud(?:es)?|magnitude|mag|m)\s*(?:de|entre|from|between)?\s*" + num + r"\s*(?:a|y|-|to|"
                  r"and|et|e|hasta)\s*" + num + r"\b", n)
    if m and float(m.group(1)) <= float(m.group(2)) <= 10:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"(?:mayor(?:es)?\s+(?:o\s+igual(?:es)?\s+)?(?:a|de|que)|mas\s+de|superior(?:es)?\s+a|arriba\s+de|"
                  r"por\s+encima\s+de|greater\s+than|above|over|at\s+least|al\s+menos|minim[oa]\s+de|"
                  r"maior(?:es)?\s+(?:que|de)|acima\s+de|superieurs?\s+a|plus\s+de|>=?|≥)\s*(?:magnitud\s*|m\s*)?"
                  + num + r"(?!\s*(?:km|kilo|anos|años|years|dias|mil|\d))", n)
    if m:
        v = float(m.group(1))
        if 0 < v <= 9.5:
            return v, None
    m = re.search(r"\bm\s*" + num + r"\s*\+", n) or re.search(r"\b(?:magnitud|magnitude|mag|m)\s*(?:>=?|≥|de)?\s*"
                                                              + num + r"\s*(?:o mas|y mas|o superior|\+|or more|"
                                                                      r"or greater|ou mais|ou plus)", n)
    if m:
        return float(m.group(1)), None
    m = re.search(r"(?:menor(?:es)?\s+(?:a|de|que)|menos\s+de|less\s+than|below|under|inferiores?\s+a|moins\s+de|"
                  r"<=?|≤)\s*(?:magnitud\s*|m\s*)?" + num + r"(?!\s*(?:km|kilo|anos|años|years|\d))", n)
    if m and 0 < float(m.group(1)) <= 9.5:
        return None, float(m.group(1))
    m = re.search(r"\b(?:magnitud|magnitude)\s+" + num + r"\b", n)
    if m:
        v = float(m.group(1))
        return v, round(v + 0.9, 1) if v == int(v) else v
    if re.search(r"\b(?:sismos? fuertes|terremotos|grandes sismos|strong earthquakes|major earthquakes|"
                 r"sismos grandes|seismes forts|sismos de gran magnitud)\b", n):
        return 6.0, None
    return None, None


def depths_in(text):
    """(min, max) de profundidad en km: «someros», «intermedios», «profundidad mayor a 70 km», «menos de 40 km»."""
    n = text
    m = re.search(r"profund\w*\s+(?:de|entre)?\s*(\d+)\s*(?:a|y|-)\s*(\d+)\s*(?:km|kilometros)?", n)
    if m:
        return float(m.group(1)), float(m.group(2))
    m = re.search(r"(?:profund\w*|depth|profondeur)\D{0,25}?(?:mayor(?:es)?\s+(?:a|de|que)|mas\s+de|mas\s+profundos?"
                  r"\s+(?:de|que)|greater than|more than|over|plus de|>=?)\s*(\d+)\s*(?:km|kilometros)", n) or \
        re.search(r"(?:mas\s+de|mayor(?:es)?\s+a|>)\s*(\d+)\s*(?:km|kilometros)\s+de\s+profundidad", n)
    if m:
        return float(m.group(1)), None
    m = re.search(r"(?:profund\w*|depth|profondeur)\D{0,25}?(?:menor(?:es)?\s+(?:a|de|que)|menos\s+de|less than|"
                  r"under|moins de|<=?)\s*(\d+)\s*(?:km|kilometros)", n) or \
        re.search(r"(?:menos\s+de|menor(?:es)?\s+a|<)\s*(\d+)\s*(?:km|kilometros)\s+de\s+profundidad", n)
    if m:
        return None, float(m.group(1))
    if re.search(r"\b(?:someros|superficiales|shallow|superficiels|rasos)\b", n):
        return None, 70.0
    if re.search(r"\b(?:intermedios|intermediate|intermediaires)\b", n):
        return 70.0, 300.0
    if re.search(r"\b(?:sismos profundos|deep earthquakes|seismes profonds|sismos mas profundos)\b", n):
        return 70.0, None
    return None, None


# ------------------------------------------------------------------ resumen y recomendaciones
def b_value(mags, dm=0.1):
    """Completitud (Mc, máxima curvatura + 0.2) y valor b de Gutenberg-Richter (Aki 1965, con corrección de Utsu).

    Devuelve (mc, b, error, n) o None si hay menos de 50 sismos sobre Mc."""
    ms = [round(m / dm) * dm for m in mags if m is not None and m > -1]
    if len(ms) < 50:
        return None
    hist = {}
    for m in ms:
        k = round(m, 1)
        hist[k] = hist.get(k, 0) + 1
    mc = max(hist, key=lambda k: (hist[k], -k)) + 0.2
    above = [m for m in ms if m >= mc - 1e-9]
    if len(above) < 50:
        return None
    mean = sum(above) / len(above)
    if mean - (mc - dm / 2) <= 0:
        return None
    b = math.log10(math.e) / (mean - (mc - dm / 2))
    return round(mc, 1), round(b, 2), round(b / math.sqrt(len(above)), 2), len(above)


def summarize(recs, today=None):
    """Números para el resumen: total, periodo, mayores, por estado, año, profundidad, magnitud y Gutenberg-Richter."""
    if not recs:
        return {"n": 0}
    mags = [r["magnitud"] for r in recs if r["magnitud"] is not None]
    deps = [r["profundidad"] for r in recs if r["profundidad"] is not None]
    dates = sorted(r["fecha"] for r in recs if r["fecha"])
    by_state, by_year, by_depth, by_mag = {}, {}, {}, {}
    for r in recs:
        st = r["estado"] or "sin estado"
        by_state[st] = by_state.get(st, 0) + 1
        if r["anio"]:
            by_year[r["anio"]] = by_year.get(r["anio"], 0) + 1
        by_depth[r["clase_prof"] or "sin dato"] = by_depth.get(r["clase_prof"] or "sin dato", 0) + 1
        by_mag[r["clase_mag"]] = by_mag.get(r["clase_mag"], 0) + 1
    top = sorted((r for r in recs if r["magnitud"] is not None), key=lambda r: -r["magnitud"])[:5]
    try:
        years = max(1.0 / 12, (_dt.date.fromisoformat(dates[-1]) - _dt.date.fromisoformat(dates[0])).days / 365.25)
    except (ValueError, IndexError):
        years = None
    return {"n": len(recs), "start": dates[0] if dates else "", "end": dates[-1] if dates else "", "years": years,
            "mag_min": min(mags) if mags else None, "mag_max": max(mags) if mags else None,
            "mag_mean": sum(mags) / len(mags) if mags else None,
            "depth_mean": sum(deps) / len(deps) if deps else None, "depth_max": max(deps) if deps else None,
            "by_state": sorted(by_state.items(), key=lambda kv: -kv[1]), "by_year": sorted(by_year.items()),
            "by_depth": [(c[2], by_depth.get(c[2], 0)) for c in DEPTH_CLASSES if by_depth.get(c[2])],
            "by_mag": [(c[2], by_mag.get(c[2], 0)) for c in MAG_CLASSES if by_mag.get(c[2])],
            "top": top, "gr": b_value(mags),
            "rate5": (sum(1 for m in mags if m >= 5) / years) if years and years >= 1 else None,
            "sources": sorted({r["fuente"] for r in recs})}


def _fmt(v, d=1):
    return ("{:,.%df}" % d).format(v) if v is not None else "—"


def describe(s, where="México", lang="es"):
    """Resumen en español claro para el chat (con lo que un profesor de geografía querría contar en clase)."""
    if not s or not s.get("n"):
        return "No hay sismos con esas condiciones."
    lines = ["**%s sismos** en %s, del %s al %s." % ("{:,}".format(s["n"]), where, s["start"], s["end"])]
    if s["mag_max"] is not None:
        lines.append("- Magnitudes de %s a %s (promedio %s)." % (_fmt(s["mag_min"]), _fmt(s["mag_max"]),
                                                                  _fmt(s["mag_mean"])))
    if s["depth_mean"] is not None:
        lines.append("- Profundidad promedio %s km (la mayor, %s km)." % (_fmt(s["depth_mean"], 0),
                                                                         _fmt(s["depth_max"], 0)))
    if s["top"]:
        t = s["top"][0]
        lines.append("- El mayor: M%s el %s a las %s, %s (%s km de profundidad)." % (
            _fmt(t["magnitud"]), t["fecha"], t["hora"][:5], t["referencia"] or t["estado"], _fmt(t["profundidad"], 0)))
    if len(s["by_state"]) > 1:
        lines.append("- Por estado: " + ", ".join("%s %s" % (k, "{:,}".format(v)) for k, v in s["by_state"][:6])
                     + ("…" if len(s["by_state"]) > 6 else "") + ".")
    if s["by_depth"]:
        lines.append("- Por profundidad: " + ", ".join("%s: %s" % (k, "{:,}".format(v)) for k, v in s["by_depth"])
                     + ".")
    if s["by_mag"]:
        lines.append("- Por magnitud: " + ", ".join("%s: %s" % (k, "{:,}".format(v)) for k, v in s["by_mag"]) + ".")
    if s["gr"]:
        mc, b, err, n = s["gr"]
        lines.append("- Gutenberg-Richter: el catálogo está completo desde M%s aprox.; valor b = %s ± %s (%d sismos). %s" % (
            _fmt(mc), _fmt(b, 2), _fmt(err, 2), n,
            "Un b cerca de 1 es lo normal en zonas de subducción." if 0.6 <= b <= 1.4 else
            "Es un b poco común (lo normal es cerca de 1): suele pasar cuando el catálogo junta magnitudes de distintas "
            "escalas o viene recortado. Revisa la cobertura del catálogo antes de interpretarlo."))
    gaps = thin_years(s)
    if gaps:
        lines.append("- Ojo: %s tiene(n) muchos menos sismos que los demás años; casi seguro es falta de datos en la "
                     "fuente, no menos actividad." % ", ".join(str(y) for y in gaps))
    if s["rate5"]:
        lines.append("- En promedio, %s sismos de M5 o más por año en esta zona." % _fmt(s["rate5"]))
    return "\n".join(lines)


def thin_years(s):
    """Años con menos de una cuarta parte de la mediana de sismos (huecos de la fuente), sin contar el año en curso."""
    years = [(y, c) for y, c in s.get("by_year", []) if y != _dt.date.today().year]
    if len(years) < 4:
        return []
    counts = sorted(c for _y, c in years)
    med = counts[len(counts) // 2]
    first, last = s.get("start", ""), s.get("end", "")
    out = []
    for y, c in years:
        partial = (first.startswith(str(y)) and first[5:] > "02-01") or (last.startswith(str(y)) and last[5:] < "11-30")
        if c < med / 4.0 and not partial:
            out.append(y)
    return out


def recommendations(s, kind=None, has_states_layer=False, where=""):
    """Sugerencias de qué hacer después, según lo que hay en los datos."""
    if not s or not s.get("n"):
        return ["Amplía el periodo, baja la magnitud mínima o revisa la zona."]
    rec = []
    n = s["n"]
    if s.get("sources") == ["CSN"]:
        return ["Compara periodos con cobertura equivalente del catálogo histórico MWconv de Chile."]
    if s.get("sources") == ["USGS"]:
        return ["Revisa el periodo cubierto y la magnitud mínima del catálogo USGS antes de comparar zonas."]
    if n > 300 and kind != "densidad":
        rec.append("Son muchos puntos: el **mapa de densidad** («mapa de densidad de los sismos») muestra mejor dónde "
                   "se concentran.")
    if kind != "magnitud":
        rec.append("El **mapa por magnitud** (círculos proporcionales coloreados por profundidad) es el clásico para "
                   "explicar la sismicidad.")
    deep = sum(v for k, v in s.get("by_depth", []) if "intermedios" in k)
    if deep and deep >= 0.1 * n and kind != "perfil":
        rec.append("Hay %d sismos intermedios (más de 70 km): marcan la placa de Cocos hundiéndose bajo México. "
                   "Un **perfil de profundidad** perpendicular a la costa lo deja ver muy bien en clase." % deep)
    if s.get("gr") and s.get("mag_min") is not None and s["gr"][0] > s["mag_min"] + 0.3:
        rec.append("Abajo de M%s el catálogo está incompleto: para comparar años o zonas filtra M≥%s." % (
            _fmt(s["gr"][0]), _fmt(s["gr"][0])))
    if len(s.get("by_state", [])) > 2 and kind != "estado":
        rec.append("El **mapa por estado** cuenta los sismos de cada entidad%s." % (
            "" if has_states_layer else " (necesita los contornos estatales; los bajo del Marco Geoestadístico si "
                                        "no los tienes)"))
    if len(s.get("by_year", [])) > 3 and kind not in ("tiempo", "grafica"):
        rec.append("La **gráfica por año** y la de Gutenberg-Richter ayudan a ver cambios en el tiempo y a explicar "
                   "por qué hay muchos sismos chicos y pocos grandes.")
    if s.get("years") and s["years"] > 25 and any("EMSC" in x for x in s.get("sources", [])):
        rec.append("Para un periodo tan largo los datos antiguos sólo tienen sismos grandes: compara periodos con la "
                   "misma magnitud mínima.")
    if any("EMSC" in x or "USGS" in x for x in s.get("sources", [])):
        rec.append("Para sismos menores de M3 usa el catálogo completo del SSN: descárgalo en %s (pide un captcha) "
                   "y deja el CSV en tu carpeta de descargas; lo leo solo." % CATALOG_PAGE)
    rec.append("Para presentarlo, agrega los estados o municipios del Marco Geoestadístico y haz el layout con "
               "«mapa con norma».")
    return rec[:5]


# ------------------------------------------------------------------ archivos
def slug(text):
    t = plain(text)
    t = re.sub(r"[^a-z0-9.+-]+", "_", t).strip("_")
    return t[:80] or "sismos"


def out_name(kind, start, end, min_mag, where):
    parts = ["sismos", kind]
    if start and end:
        parts.append("%s_%s" % (start.replace("-", ""), end.replace("-", "")))
    if min_mag is not None:
        parts.append("M%s" % ("%g" % float(min_mag)))
    if where and where != "México":
        parts.append(where)
    return slug("_".join(parts))


def layer_name(kind, start, end, min_mag, where):
    k = {"recientes": "Sismos recientes", "fuertes": "Sismos fuertes", "catalogo": "Sismos"}.get(kind, "Sismos")
    per = ""
    if start and end:
        per = start[:4] if start[:4] == end[:4] else "%s–%s" % (start[:4], end[:4])
        if start[5:] != "01-01" or end[5:] != "12-31":
            per = "%s a %s" % (start, end) if kind != "recientes" else ""
    bits = [k]
    if per:
        bits.append(per)
    if min_mag is not None:
        bits.append("M≥%g" % float(min_mag))
    return "%s (%s)" % (" ".join(bits), where or "México")


def readme_text(info):
    lines = ["Sismos descargados por Owen", "=" * 27, ""]
    for k in ("que", "zona", "periodo", "magnitud", "profundidad", "sismos", "fuente", "consulta"):
        if info.get(k):
            lines.append("%s: %s" % (k.capitalize(), info[k]))
    if info.get("utc"):
        lines += ["", "Fecha y hora en UTC. Profundidad en km. Coordenadas geográficas WGS84.",
                  "Se conservan los epicentros del país (o del área) y, al pedir un país, hasta 200 km mar adentro.", ""]
        return "\n".join(lines)
    lines += ["", "Campos: fecha y hora del centro de México, fecha_utc, latitud, longitud, profundidad (km), magnitud,",
              "referencia (la del SSN, p. ej. «15 km al NORESTE de ARRIAGA, CHIS»), estado, clase_prof, clase_mag,",
              "fuente (SSN, SSN vía EMSC, USGS…) y autor de la localización (UNM = SSN).", "",
              "Crédito: " + CREDIT, ""]
    return "\n".join(lines)


def downloaded(root):
    """[{name, path, n, time, where}] de lo descargado en <descargas>/SSN_Sismos."""
    base = os.path.join(root or "", FOLDER)
    out = []
    if not os.path.isdir(base):
        return out
    for f in sorted(os.listdir(base)):
        if f.endswith(".gpkg") and f.startswith("sismos_"):
            p = os.path.join(base, f)
            info = read_info(p)
            out.append({"name": info.get("capa") or f[:-5], "path": p, "n": info.get("sismos", ""),
                        "time": os.path.getmtime(p), "where": info.get("zona", "")})
    return out


def read_info(gpkg):
    import json
    p = gpkg[:-5] + ".json"
    try:
        with open(p, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def context_line(items, limit=6):
    if not items:
        return ""
    items = sorted(items, key=lambda d: d["time"])[-limit:]
    return "Sismos descargados (capas de puntos; usa make_quake_map/quake_summary): %s; la más reciente: %s" % (
        ", ".join(d["name"] for d in items), items[-1]["name"])


def write_csv(path, recs):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, FIELDS)
        w.writeheader()
        for r in recs:
            w.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in FIELDS})


# ------------------------------------------------------------------ perfil de profundidad
def profile_points(recs, a, b, width_km=100):
    """Proyecta los sismos sobre la línea a→b (lon, lat): [(distancia_km, profundidad, magnitud)] de los que caen a
    menos de width_km de la línea. Proyección equirectangular local (suficiente para perfiles de cientos de km)."""
    lat0 = (a[1] + b[1]) / 2.0
    kx = 111.32 * math.cos(math.radians(lat0))
    ky = 110.57
    ax, ay = a[0] * kx, a[1] * ky
    bx, by = b[0] * kx, b[1] * ky
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    if L == 0:
        return [], 0
    ux, uy = dx / L, dy / L
    out = []
    for r in recs:
        if r["profundidad"] is None:
            continue
        px, py = r["longitud"] * kx - ax, r["latitud"] * ky - ay
        along = px * ux + py * uy
        across = abs(-px * uy + py * ux)
        if 0 <= along <= L and across <= width_km:
            out.append((along, r["profundidad"], r["magnitud"]))
    return out, L


def auto_profile_line(recs, half_deg=3.0, radius_km=350):
    """Línea para el perfil cuando no se da: por donde más sismos hay (celda de 0.5° más llena) y perpendicular a la
    tendencia de los epicentros cercanos (en México, casi perpendicular a la trinchera), del mar hacia tierra."""
    pts = [(r["longitud"], r["latitud"]) for r in recs]
    if len(pts) < 3:
        return None
    cells = {}
    for x, y in pts:
        k = (math.floor(x * 2), math.floor(y * 2))
        cells[k] = cells.get(k, 0) + 1
    cx, cy = max(cells, key=lambda k: cells[k])
    cx, cy = (cx + 0.5) / 2.0, (cy + 0.5) / 2.0
    near = [p for p in pts if distance_km(cy, cx, p[1], p[0]) <= radius_km] or pts
    mx = sum(p[0] for p in near) / len(near)
    my = sum(p[1] for p in near) / len(near)
    k = math.cos(math.radians(my))
    sxx = sum(((p[0] - mx) * k) ** 2 for p in near)
    syy = sum((p[1] - my) ** 2 for p in near)
    sxy = sum((p[0] - mx) * k * (p[1] - my) for p in near)
    ang = 0.5 * math.atan2(2 * sxy, sxx - syy)          # eje mayor de la nube de epicentros
    perp = ang + math.pi / 2
    dx, dy = math.cos(perp) * half_deg / k, math.sin(perp) * half_deg
    a, b = (mx - dx, my - dy), (mx + dx, my + dy)
    if a[1] > b[1]:                                      # del mar (sur) hacia tierra (norte)
        a, b = b, a
    return a, b
