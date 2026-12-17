"""Utilidades puras (sin QGIS) de las herramientas del Laboratorio de SIG: grados-minutos-segundos, escalas,
límites de clase y tablas dinámicas. Se prueban en pruebas/laboratorio_ml.py."""

import re

from .text import normalize

# 37°34'00"N · 37 34 00 N · 37°34.5'S · -105.25 · N 37° 34' 00" · 126d58m41sE
_DMS = re.compile(
    r"(?:(?<![A-Za-z])(?P<h1>[NSEWOnsewo])(?![A-Za-z]))?\s*(?P<sign>[-+−])?\s*(?P<d>\d{1,3}(?:[.,]\d+)?)\s*(?:°|º|deg|grados?|d(?=\s*\d))?\s*"
    r"(?:(?P<m>\d{1,2}(?:[.,]\d+)?)\s*(?:'|′|’|m|min|minutos?|\s)\s*)?"
    r"(?:(?P<s>\d{1,2}(?:[.,]\d+)?)\s*(?:\"|″|”|''|s|seg|segundos?)?\s*)?(?(h1)|(?P<h2>[NSEWOnsewo])?)(?![a-z])")


def dms_values(text):
    """Todos los valores angulares de un texto, en grados decimales, con su hemisferio si lo trae:
    [(valor, 'lat'|'lon'|None)]. «37°34'00"N 126°58'41"E» → [(37.5667, 'lat'), (126.9781, 'lon')]."""
    out = []
    s = str(text or "").replace("´", "'").replace("''", '"')
    for m in _DMS.finditer(s):
        if not m.group("d"):
            continue
        d = float(m.group("d").replace(",", "."))
        mi = float((m.group("m") or "0").replace(",", "."))
        se = float((m.group("s") or "0").replace(",", "."))
        if mi >= 60 or se >= 60:
            continue
        val = d + mi / 60.0 + se / 3600.0
        hemi = (m.group("h1") or m.group("h2") or "").upper()
        kind = None
        if hemi in ("S", "W", "O"):
            val = -val
        if hemi in ("N", "S"):
            kind = "lat"
        elif hemi in ("E", "W", "O"):
            kind = "lon"
        if m.group("sign") in ("-", "−"):
            val = -abs(val)
        if not m.group("m") and not m.group("s") and not hemi and "." not in m.group("d") and \
                "," not in m.group("d") and "°" not in m.group(0) and "º" not in m.group(0):
            continue        # un número suelto (p. ej. un id) no es una coordenada
        out.append((round(val, 7), kind))
    return out


def lat_lon(text, west=False, south=False):
    """(lat, lon) de un texto con las dos coordenadas; None si no se entiende. west/south: el texto no trae
    hemisferio pero las longitudes son al oeste (México) o las latitudes al sur."""
    vals = dms_values(text)
    if len(vals) < 2:
        return None
    lat = next((v for v, k in vals if k == "lat"), None)
    lon = next((v for v, k in vals if k == "lon"), None)
    rest = [v for v, k in vals if k is None]
    if lat is None and rest:
        lat = rest.pop(0)
    if lon is None and rest:
        lon = rest.pop(0)
    if lat is None or lon is None:
        return None
    if abs(lat) > 90 and abs(lon) <= 90:
        lat, lon = lon, lat
    if west and lon > 0:
        lon = -lon
    if south and lat > 0:
        lat = -lat
    if abs(lat) > 90 or abs(lon) > 180:
        return None
    return lat, lon


def one_angle(text, negative=False):
    """Un solo ángulo (campo de latitud o de longitud por separado)."""
    vals = dms_values(text)
    if not vals:
        try:
            v = float(str(text).replace(",", "."))
        except (TypeError, ValueError):
            return None
        vals = [(v, None)]
    v = vals[0][0]
    return -abs(v) if negative and v > 0 else v


_SCALE = re.compile(r"1\s*:\s*(\d{1,3}(?:[ .,]\d{3})+|\d+)(?:\s*(mil|k|millones?|m)\b)?")


def scales_in(text):
    """Escalas (denominadores) de un texto: «entre 1:500 000 y 1:50,000» → [500000, 50000]."""
    out = []
    for m in _SCALE.finditer(normalize(text or "")):
        v = int(re.sub(r"[ .,]", "", m.group(1)))
        mult = m.group(2) or ""
        if mult in ("mil", "k"):
            v *= 1000
        elif mult.startswith("millon") or mult == "m":
            v *= 1000000
        if v > 0:
            out.append(v)
    return out


def visibility_range(text):
    """(min_scale, max_scale) de una frase de visibilidad por escala, con la convención de QGIS: min = la escala
    más alejada a la que la capa aún se ve (denominador mayor), max = la más cercana (denominador menor).
    None en el lado que la frase no limita."""
    n = normalize(text or "")
    sc = scales_in(n)
    if not sc:
        return None, None
    if len(sc) >= 2:
        return max(sc), min(sc)
    v = sc[0]
    # «no se vea a escalas menores de 1:1 000 000» / «solo a partir de 1:250 000» / «hasta 1:50 000»
    if re.search(r"\b(?:menor(?:es)?|mas pequen\w*|mas alejad\w*|a partir de|desde|mas cerca de|mas grande que)\b", n) \
            or re.search(r"\bsolo (?:se vea|aparezca|se muestre)\w* (?:al acercar|de cerca)", n):
        return v, None
    if re.search(r"\b(?:mayor(?:es)?|mas grandes?|mas cercan\w*|hasta|de lejos|mas lejos de)\b", n):
        return None, v
    return v, None


def parse_breaks(text):
    """Límites de clase de una frase: «<50, 50-200, 200-1000, 1000-5000, >5000» → [50, 200, 1000, 5000];
    «cada 10 hasta 100» → [10, 20, …, 100]; «10, 20, 30» → [10, 20, 30]."""
    n = normalize(text or "").replace("–", "-")
    m = re.search(r"\bcada\s+(\d+(?:[.,]\d+)?)\s*(?:\w+\s+)?(?:hasta|a)\s+(?:llegar a\s+)?(\d+(?:[.,]\d+)?)", n)
    if m:
        step, top = float(m.group(1).replace(",", ".")), float(m.group(2).replace(",", "."))
        if step > 0 and top / step <= 50:
            vals, v = [], step
            while v <= top + 1e-9:
                vals.append(_num(v))
                v += step
            return vals
    nums = []
    for t in re.findall(r"\d[\d ]*(?:[.,]\d+)?", re.sub(r"(?<=\d)[ ,](?=\d{3}\b)", "", n)):
        t = t.strip().replace(" ", "").replace(",", ".")
        try:
            nums.append(float(t))
        except ValueError:
            continue
    out = sorted(set(_num(v) for v in nums))
    return out


def _num(v):
    v = round(float(v), 6)
    return int(v) if v == int(v) else v


def pivot(rows, row_key, col_key, value_key=None, stat="conteo"):
    """Tabla dinámica pura: rows = [dict]; devuelve (columnas, [(fila, [valores…], total)], totales_por_columna).
    stat: conteo | suma | media | minimo | maximo."""
    stat = normalize(stat or "conteo")
    cells = {}
    for r in rows:
        rk = r.get(row_key)
        ck = r.get(col_key)
        rk = "(sin dato)" if rk in (None, "") else str(rk)
        ck = "(sin dato)" if ck in (None, "") else str(ck)
        v = 1.0 if value_key is None else r.get(value_key)
        if value_key is not None:
            try:
                v = float(v)
            except (TypeError, ValueError):
                continue
        cells.setdefault((rk, ck), []).append(v)
    cols = sorted({c for _r, c in cells})
    rws = sorted({r for r, _c in cells})

    def agg(vals):
        if not vals:
            return 0
        if stat.startswith(("sum", "tot")):
            return _num(sum(vals))
        if stat.startswith(("med", "prom", "mean", "avg")):
            return round(sum(vals) / len(vals), 3)
        if stat.startswith("min"):
            return _num(min(vals))
        if stat.startswith("max"):
            return _num(max(vals))
        return len(vals)

    table = []
    for r in rws:
        vals = [agg(cells.get((r, c), [])) for c in cols]
        table.append((r, vals, _num(sum(vals))))
    totals = [_num(sum(row[1][i] for row in table)) for i in range(len(cols))]
    return cols, table, totals


def round_nice(v):
    """Redondea a dos cifras significativas (1234 → 1200, 0.0456 → 0.046)."""
    import math
    v = float(v)
    if v == 0:
        return 0
    d = 1 - int(math.floor(math.log10(abs(v))))
    return _num(round(v, d))


def auto_breaks(values, classes=5):
    """Límites de clase «bonitos» por cuantiles de los valores (sin ceros: en una densidad kernel casi todo es 0):
    [v1 … v(classes-1)], sin repetidos."""
    vals = sorted(float(v) for v in values if v is not None and v == v and float(v) > 0)
    if len(vals) < 2:
        return []
    out = []
    for i in range(1, max(2, int(classes))):
        q = vals[min(len(vals) - 1, int(round(i * (len(vals) - 1) / float(classes))))]
        r = round_nice(q)
        if r > 0 and (not out or r > out[-1]):
            out.append(r)
    return out
