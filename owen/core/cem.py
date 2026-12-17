"""Continuo de Elevaciones Mexicano (CEM) de INEGI: el MDE de todo el país, recortado por carta o por área.

INEGI publica el CEM (4.0 en 2025: 15 m, de ALOS PALSAR + LiDAR) como UN solo GeoTIFF nacional dentro de un ZIP de
~9 GB. Para no bajar el país entero cada vez:

1. ``latest()`` busca en INEGI la versión más reciente del CEM (por el número de versión y la edición del título,
   nunca fija) y toma la liga del ZIP con TIF de su ficha.
2. ``zip_members()`` lee sólo el final del ZIP (unos KB, con rangos HTTP) para saber cómo se llama el TIF y si viene
   «guardado» (sin volver a comprimir). Si es así, GDAL puede leer únicamente el rectángulo pedido directo del
   servidor (``/vsisubfile/…,/vsicurl/…``): una carta 1:50 000 son unos MB.
3. Si no se puede leer por partes, se baja el ZIP nacional UNA vez a «INEGI_CEM/<versión>/» y se recorta de ahí.

Los recortes quedan en «<descargas>/INEGI_CEM/<versión>/recortes/<nombre>.tif» con un LEEME.
Sin dependencias de QGIS (el recorte lo hace gdalwarp, en otro proceso, desde tools/cem_tools.py).
"""

import json
import os
import re
import sqlite3
import struct
import time
import urllib.request

from . import inegi

FOLDER = "INEGI_CEM"
README = inegi.README
INDEX_PATH = inegi.INDEX_PATH            # índice 1:50 000 de INEGI dentro del complemento (EPSG:6372)
INDEX_TABLE = "indice_50k_itrf"
MARGIN_M = 300                           # margen alrededor de la carta o del área (m)


class CemError(inegi.InegiError):
    pass


def plain(text):
    return inegi._plain(text)


# ------------------------------------------------------------------------------------------- edición
_TITLE = re.compile(r"^continuo de elevaciones mexicano\b\s*(?:(\d+(?:\.\d+)?))?")


def candidates(rows):
    """Versiones del CEM en los resultados del buscador, de la más nueva a la más vieja."""
    out, seen = [], set()
    for r in rows:
        title = re.sub(r"<[^>]+>", "", str(r.get("TITULO") or "")).strip()
        m = _TITLE.match(plain(title))
        upc = str(r.get("CVE_UNICA") or "").strip()
        if not m or not upc.isdigit() or upc in seen:
            continue
        seen.add(upc)
        try:
            version = float(m.group(1) or 0)
        except ValueError:
            version = 0.0
        try:
            ed = int(str(r.get("EDICION") or "0")[:4])
        except ValueError:
            ed = 0
        out.append({"upc": upc, "title": title, "version": version, "edition": ed,
                    "published": str(r.get("FECHA_PUBLICACION") or "")[:10]})
    out.sort(key=lambda c: (c["version"], c["edition"], c["published"]), reverse=True)
    return out


def _tif_format(gen):
    best = None
    for f in gen.get("formatos") or []:
        ext = str(f.get("extension") or "").upper()
        url = ((f.get("url") or {}).get("valor") or "").strip()
        if ext in ("TIF", "TIFF", "GEOTIFF") and url:
            from .marco import _abs
            size = f.get("peso")
            try:
                size = float(size) * (1024 if str(f.get("siglas") or "").upper() == "GB" else 1)
            except (TypeError, ValueError):
                size = None
            best = {"url": _abs(url), "mb": size}
            break
    return best


def latest(opener=None, max_checks=4):
    """La versión más reciente del CEM con TIF: dict con upc, title, version, edition, url, mb, page_url, slug."""
    rows = []
    for q in ("Continuo de Elevaciones Mexicano", "Continuo de elevaciones"):
        try:
            rows += inegi.search(q, opener)
        except inegi.InegiError:
            if not rows and q != "Continuo de Elevaciones Mexicano":
                raise
    found = candidates(rows)
    if not found:
        raise CemError("No encontré el Continuo de Elevaciones Mexicano en el buscador de INEGI.")
    for cand in found[:max_checks]:
        gen = inegi.ficha(cand["upc"], opener)
        fmt = _tif_format(gen)
        if fmt:
            title = re.sub(r"<[^>]+>", "", gen.get("titulo") or cand["title"]).strip()
            ver = ("%g" % cand["version"]) if cand["version"] else str(gen.get("edicion") or cand["edition"])
            return {"upc": cand["upc"], "title": title, "version": cand["version"],
                    "edition": str(gen.get("edicion") or cand["edition"]), "published": cand["published"],
                    "url": fmt["url"], "mb": fmt["mb"], "page_url": inegi.FICHA_PAGE % cand["upc"],
                    "slug": "CEM_%s" % ver.replace(".", "_"),
                    "resolution": _resolution(gen.get("descripcion") or "")}
    raise CemError("INEGI no tiene ahora el CEM en GeoTIFF.")


def _resolution(desc):
    m = re.findall(r"(\d+(?:[.,]\d+)?)\s*metros", plain(desc))
    return m[-1].replace(",", ".") + " m" if m else ""


# ------------------------------------------------------------------------------- ZIP por rangos HTTP
def _range(url, start, length, opener=None):
    if opener is not None:
        return opener(url, (start, length))
    if not url.startswith(inegi.SITE + "/"):
        raise CemError("Dirección no permitida: %s" % url)
    req = urllib.request.Request(url, headers={"User-Agent": inegi.UA,
                                               "Range": "bytes=%d-%d" % (start, start + length - 1)})
    with urllib.request.urlopen(req, timeout=60) as resp:  # nosec B310 - sólo inegi
        if resp.status != 206:
            raise CemError("El servidor de INEGI no deja leer el archivo por partes.")
        total = resp.headers.get("Content-Range", "").rsplit("/", 1)[-1]
        return resp.read(), int(total) if total.isdigit() else None


def _tail(url, opener=None, size=262144):
    # primero el tamaño total (un byte), luego el final
    _b, total = _range(url, 0, 1, opener)
    if not total:
        raise CemError("No supe el tamaño del ZIP del CEM.")
    start = max(0, total - size)
    data, _t = _range(url, start, total - start, opener)
    return data, start, total


def parse_central_directory(data, base, total):
    """Lista de miembros [{name, method, csize, size, offset}] a partir del final del ZIP (admite ZIP64)."""
    eocd = data.rfind(b"PK\x05\x06")
    if eocd < 0:
        raise CemError("No encontré el índice del ZIP del CEM.")
    (_sig, _d, _dcd, _n1, n_total, cd_size, cd_off, _clen) = struct.unpack("<IHHHHIIH", data[eocd:eocd + 22])
    if cd_off == 0xFFFFFFFF or n_total == 0xFFFF or cd_size == 0xFFFFFFFF:
        loc = data.rfind(b"PK\x06\x07", 0, eocd)
        if loc < 0:
            raise CemError("ZIP64 sin localizador.")
        z64_off = struct.unpack("<Q", data[loc + 8:loc + 16])[0]
        rel = z64_off - base
        if rel < 0:
            raise CemError("El índice ZIP64 del CEM está antes de lo que leí.")
        rec = data[rel:rel + 56]
        n_total, cd_size, cd_off = struct.unpack("<QQQ", rec[32:56])
    rel = cd_off - base
    if rel < 0:
        raise CemError("El índice del ZIP del CEM es más grande de lo que leí.")
    out, p = [], rel
    for _i in range(n_total):
        if data[p:p + 4] != b"PK\x01\x02":
            break
        (method,) = struct.unpack("<H", data[p + 10:p + 12])
        csize, size = struct.unpack("<II", data[p + 20:p + 28])
        nlen, elen, clen = struct.unpack("<HHH", data[p + 28:p + 34])
        (offset,) = struct.unpack("<I", data[p + 42:p + 46])
        name = data[p + 46:p + 46 + nlen].decode("utf-8", "replace")
        extra = data[p + 46 + nlen:p + 46 + nlen + elen]
        q = 0
        while q + 4 <= len(extra):
            hid, hlen = struct.unpack("<HH", extra[q:q + 4])
            if hid == 0x0001:              # ZIP64: los campos que valen 0xFFFFFFFF vienen aquí, en orden
                vals = list(struct.unpack("<%dQ" % (hlen // 8), extra[q + 4:q + 4 + (hlen // 8) * 8]))
                if size == 0xFFFFFFFF and vals:
                    size = vals.pop(0)
                if csize == 0xFFFFFFFF and vals:
                    csize = vals.pop(0)
                if offset == 0xFFFFFFFF and vals:
                    offset = vals.pop(0)
            q += 4 + hlen
        out.append({"name": name, "method": method, "csize": csize, "size": size, "offset": offset})
        p += 46 + nlen + elen + clen
    return out


def zip_members(url, opener=None):
    data, base, total = _tail(url, opener)
    return parse_central_directory(data, base, total), total


def data_offset(url, member, opener=None):
    """Dónde empiezan los bytes del miembro (después de su encabezado local)."""
    head, _t = _range(url, member["offset"], 30, opener)
    if head[:4] != b"PK\x03\x04":
        raise CemError("Encabezado local inesperado en el ZIP del CEM.")
    nlen, elen = struct.unpack("<HH", head[26:30])
    return member["offset"] + 30 + nlen + elen


def remote_source(edition, root=None, opener=None):
    """Ruta GDAL para leer el TIF del CEM por partes, o None si no se puede (viene comprimido dentro del ZIP).
    Se guarda en «INEGI_CEM/<versión>/remoto.json» para no volver a leer el índice del ZIP."""
    cache = os.path.join(root, FOLDER, edition["slug"], "remoto.json") if root else None
    if cache and os.path.isfile(cache):
        try:
            with open(cache, encoding="utf-8") as fh:
                saved = json.load(fh)
            if saved.get("url") == edition["url"]:
                return saved.get("gdal") or None
        except (OSError, ValueError):
            pass
    members, _total = zip_members(edition["url"], opener)
    tifs = sorted([m for m in members if m["name"].lower().endswith((".tif", ".tiff"))], key=lambda m: -m["size"])
    if not tifs:
        raise CemError("El ZIP del CEM no trae un GeoTIFF.")
    tif = tifs[0]
    path = None
    if tif["method"] == 0:
        start = data_offset(edition["url"], tif, opener)
        path = "/vsisubfile/%d_%d,/vsicurl/%s" % (start, tif["size"], edition["url"])
    if cache:
        os.makedirs(os.path.dirname(cache), exist_ok=True)
        with open(cache, "w", encoding="utf-8") as fh:
            json.dump({"url": edition["url"], "member": tif["name"], "method": tif["method"], "gdal": path,
                       "size": tif["size"], "checked": time.strftime("%Y-%m-%d %H:%M")}, fh, ensure_ascii=False,
                      indent=1)
    return path


def local_source(root, edition):
    """El TIF nacional ya descargado y descomprimido, si existe."""
    folder = os.path.join(root, FOLDER, edition["slug"], "nacional")
    if os.path.isdir(folder):
        for dp, _dn, fn in os.walk(folder):
            for f in sorted(fn):
                if f.lower().endswith((".tif", ".tiff")):
                    return os.path.join(dp, f)
    return None


def national_folder(root, edition):
    return os.path.join(root, FOLDER, edition["slug"], "nacional")


# --------------------------------------------------------------------------------------- dónde cortar
def chart_bbox(code):
    """Rectángulo (EPSG:6372) de una carta 1:50 000 según el índice de INEGI del complemento."""
    c = inegi.valid_code(code)
    if not c:
        return None
    con = sqlite3.connect("file:%s?mode=ro" % INDEX_PATH.replace("\\", "/"), uri=True)
    try:
        # INDEX_TABLE es una constante del complemento; la clave va como parámetro
        row = con.execute("SELECT geom FROM %s WHERE CLAVE = ?" % INDEX_TABLE, (c,)).fetchone()  # nosec B608
    finally:
        con.close()
    if not row:
        return None
    return gpkg_envelope(row[0])


def gpkg_envelope(blob):
    """(xmin, ymin, xmax, ymax) del encabezado de una geometría GeoPackage."""
    flags = blob[3]
    env = (flags >> 1) & 7
    little = flags & 1
    if env == 0:
        raise CemError("La geometría no trae rectángulo.")
    fmt = ("<" if little else ">") + "dddd"
    xmin, xmax, ymin, ymax = struct.unpack(fmt, blob[8:40])
    return xmin, ymin, xmax, ymax


def grow(bbox, margin=MARGIN_M):
    return bbox[0] - margin, bbox[1] - margin, bbox[2] + margin, bbox[3] + margin


def safe_name(text):
    t = re.sub(r"[^\w\-]+", "_", plain(text)).strip("_")
    return t[:60] or "recorte"


def out_path(root, edition, name):
    return os.path.join(root, FOLDER, edition["slug"], "recortes", "CEM_%s.tif" % safe_name(name))


def warp_args(src, dst, bbox, srs="EPSG:6372", resampling="bilinear"):
    """Argumentos de gdalwarp para recortar `src` al rectángulo (en `srs`) y dejarlo en EPSG:6372."""
    return ["-te", "%.3f" % bbox[0], "%.3f" % bbox[1], "%.3f" % bbox[2], "%.3f" % bbox[3], "-te_srs", srs,
            "-t_srs", "EPSG:6372", "-r", resampling, "-of", "GTiff", "-co", "COMPRESS=DEFLATE", "-co", "TILED=YES",
            "-co", "PREDICTOR=2", "-co", "BIGTIFF=IF_SAFER", "-overwrite", "-multi", "-wo", "NUM_THREADS=ALL_CPUS",
            "--config", "GDAL_HTTP_USERAGENT", inegi.UA, "--config", "GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR",
            "--config", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS", ".zip,.tif", "--config", "GDAL_HTTP_MAX_RETRY", "4",
            "--config", "GDAL_HTTP_RETRY_DELAY", "2", "--config", "VSI_CACHE", "TRUE",
            src, dst]


def readme_text(edition, name, bbox, how, src):
    return "\n".join([
        "Continuo de Elevaciones Mexicano — recorte «%s» — hecho por Owen (complemento de QGIS)" % name, "",
        "Producto: %s" % edition["title"], "Edición: %s" % edition["edition"],
        "Resolución original: %s" % (edition.get("resolution") or "ver ficha"),
        "UPC: %s" % edition["upc"], "Ficha en INEGI: %s" % edition["page_url"],
        "Liga del ZIP nacional: %s" % edition["url"],
        "Rectángulo (EPSG:6372, con %d m de margen): %.0f, %.0f, %.0f, %.0f" % ((MARGIN_M,) + tuple(bbox)),
        "Cómo se obtuvo: %s" % how, "SRC del recorte: EPSG:6372 (México ITRF2008 / LCC), elevaciones en metros.",
        "Hecho: %s" % time.strftime("%Y-%m-%d %H:%M"), "",
        "Fuente: INEGI. Consulta los términos de libre uso de la información del INEGI en su sitio."]) + "\n"


def downloaded(root):
    """Recortes del CEM ya hechos: [{name, path, version, time}], el más nuevo primero."""
    base = os.path.join(root or "", FOLDER)
    out = []
    if not os.path.isdir(base):
        return out
    for ver in sorted(os.listdir(base)):
        folder = os.path.join(base, ver, "recortes")
        if not os.path.isdir(folder):
            continue
        for f in sorted(os.listdir(folder)):
            if f.lower().endswith(".tif") and f.startswith("CEM_"):
                p = os.path.join(folder, f)
                out.append({"name": f[4:-4], "path": p, "version": ver, "time": os.path.getmtime(p)})
    return sorted(out, key=lambda d: -d["time"])


def context_line(items, limit=12):
    if not items:
        return ""
    names = [d["name"] for d in items]
    more = " (+%d)" % (len(names) - limit) if len(names) > limit else ""
    return "Recortes del CEM (MDE de INEGI) descargados: %s%s; el más reciente: %s" % (
        ", ".join(names[:limit]), more, names[0])
