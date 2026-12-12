"""Descarga de cartas topográficas 1:50 000 de INEGI (sin dependencias de QGIS).

Cómo encuentra una carta, p. ej. ``H13A11``:

1. Pregunta al buscador de INEGI (colección «Mapas») por la clave.
2. Se queda con los productos topográficos 1:50 000 cuyo título trae esa clave (también las cartas ampliadas
   como «H13A21-11», que cubren H13A21 y H13A11) y los ordena del más reciente al más viejo.
3. Revisa la ficha de cada uno (``clave_carta`` y formatos) hasta hallar el más reciente que tenga **SHP**.
4. Baja el ZIP, lo descomprime en una carpeta con el nombre de la clave y deja un ``LEEME_Owen.txt`` con las ligas.

Sólo usa direcciones https de www.inegi.org.mx.
"""

import json
import os
import re
import shutil
import time
import urllib.request
import zipfile

SITE = "https://www.inegi.org.mx"
SEARCH_API = SITE + "/app/api/buscadorcore/v1/busquedaMapas/"
FICHA_API = SITE + "/app/api/productos/interna_v2/ficha/datos?upc=%s&lang=false"
FICHA_PAGE = SITE + "/app/biblioteca/ficha.html?upc=%s"
CONTENT = SITE + "/contenidos/productos"
UA = "Owen-QGIS (complemento de QGIS; https://github.com/ChuyMap07/owen)"
README = "LEEME_Owen.txt"
MAX_CHARTS = 30

CODE_RX = re.compile(r"\b([A-Ia-i])\s?(\d{2})\s?([A-Da-d])\s?(\d{2})\b")
_TITLE_CODE = re.compile(r"\b([A-I]\d{2}[A-D]\d{2})((?:-(?:[A-I]\d{2}[A-D]\d{2}|[A-D]\d{2}|\d{2}))*)")


class InegiError(Exception):
    """Algo salió mal con una carta (el mensaje ya viene en español, listo para el usuario)."""


class Cancelled(Exception):
    pass


def valid_code(code):
    """«h13a11», «H13 A11» → «H13A11»; None si no tiene forma de clave 1:50 000 (letra, zona, cuadrante, fila,
    columna: fila 1–8 y columna 1–9)."""
    m = CODE_RX.fullmatch(str(code or "").strip())
    if not m:
        return None
    c = (m.group(1) + m.group(2) + m.group(3) + m.group(4)).upper()
    row, col = int(c[4]), int(c[5])
    return c if 1 <= row <= 8 and 1 <= col <= 9 else None


def codes_in(text):
    """Claves 1:50 000 que aparecen en un texto, sin repetir y en orden."""
    out = []
    for m in CODE_RX.finditer(str(text or "")):
        c = valid_code(m.group(0))
        if c and c not in out:
            out.append(c)
    return out


def title_codes(title):
    """Claves que cubre un título: «H13A21-11» → H13A21 y H13A11; «E13B88-D18» → E13B88 y E13D18;
    «H12A13-I12C83» → las dos."""
    out = []
    for m in _TITLE_CODE.finditer(str(title or "").upper()):
        base = m.group(1)
        out.append(base)
        for part in filter(None, m.group(2).split("-")):
            if len(part) == 6:
                out.append(part)
            elif len(part) == 3:
                out.append(base[:3] + part)
            else:
                out.append(base[:4] + part)
    return out


# --------------------------------------------------------------------------------------------------- red
def _request(url, data=None, timeout=40):
    if not url.startswith(SITE + "/"):
        raise InegiError("Dirección no permitida: %s" % url)
    headers = {"User-Agent": UA, "Accept": "application/json, */*"}
    if data is not None:
        headers["Content-Type"] = "application/json; charset=UTF-8"
        data = json.dumps(data).encode("utf-8")
    return urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers),  # nosec B310 - sólo inegi
                                  timeout=timeout)


def _json(url, data=None, opener=None):
    if opener is not None:
        return opener(url, data)
    last = None
    for attempt in range(3):
        try:
            with _request(url, data) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (OSError, ValueError) as exc:   # incluye URLError y tiempos de espera
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise InegiError("No pude consultar INEGI (¿hay Internet?): %s" % last)


def search(code, opener=None):
    body = {"busqueda": code, "busquedaCiencia": "", "paginaInicio": 0, "paginaFin": 60, "filtroAreaGeo": "",
            "filtrobusqueda": "cbusqueda", "orderby": "ranking", "orderbyAscDesc": "desc", "metodoBusqueda": 1}
    rows = _json(SEARCH_API, body, opener)
    return rows if isinstance(rows, list) else []


def ficha(upc, opener=None):
    data = _json(FICHA_API % upc, None, opener)
    if not isinstance(data, dict) or not data.get("success", True):
        raise InegiError("INEGI no devolvió la ficha del producto %s." % upc)
    return ((data.get("info") or {}).get("generales")) or {}


def _plain(text):
    import unicodedata
    text = unicodedata.normalize("NFKD", re.sub(r"<[^>]+>", "", str(text or "")))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def candidates(code, rows):
    """Productos topográficos 1:50 000 que cubren `code`, del más reciente al más viejo."""
    out = []
    for r in rows:
        t = _plain(r.get("TITULO"))
        if "topograf" not in t or not re.search(r"1\s?:\s?50[\s,.]?000", t):
            continue
        if "espaciomapa" in t or "modelo digital" in t or code not in title_codes(r.get("TITULO")):
            continue
        upc = str(r.get("CVE_UNICA") or "").strip()
        if not upc.isdigit():
            continue
        try:
            ed = int(str(r.get("EDICION") or "0")[:4])
        except ValueError:
            ed = 0
        out.append((ed, str(r.get("FECHA_PUBLICACION") or ""), upc, re.sub(r"<[^>]+>", "", r.get("TITULO") or "")))
    out.sort(reverse=True)
    seen, unique = set(), []
    for ed, date, upc, title in out:
        if upc not in seen:
            seen.add(upc)
            unique.append({"upc": upc, "edicion": ed, "fecha": date[:10], "titulo": title.strip()})
    return unique


def _shp_format(gen):
    for f in gen.get("formatos") or []:
        if str(f.get("extension") or "").upper() == "SHP":
            url = ((f.get("url") or {}).get("valor") or "").strip()
            if url:
                if url.startswith("/contenidos/"):
                    url = SITE + url
                elif url.startswith("/prod_serv/"):
                    url = CONTENT + url
                elif url.startswith("/"):
                    url = SITE + url
                return url, f.get("peso")
    return None, None


def find_chart(code, opener=None, max_checks=8):
    """La versión en SHP más reciente de la carta: dict con upc, título, edición, ligas y tamaño (MB)."""
    c = valid_code(code)
    if not c:
        raise InegiError("«%s» no parece una clave de carta 1:50 000 (p. ej. H13A11)." % code)
    found = candidates(c, search(c, opener))
    if not found:
        raise InegiError("INEGI no tiene cartas topográficas 1:50 000 con la clave %s." % c)
    other = []
    for cand in found[:max_checks]:
        gen = ficha(cand["upc"], opener)
        keys = [k.strip().upper() for k in str(gen.get("clave_carta") or "").split(",") if k.strip()]
        if keys and c not in keys:
            continue
        url, size = _shp_format(gen)
        if url:
            return {"code": c, "upc": cand["upc"], "title": re.sub(r"<[^>]+>", "", gen.get("titulo") or "").strip()
                    or cand["titulo"], "edition": str(gen.get("edicion") or cand["edicion"]),
                    "datum": gen.get("datum") or "", "size_mb": size, "download_url": url,
                    "page_url": FICHA_PAGE % cand["upc"]}
        other += [str(f.get("extension")) for f in gen.get("formatos") or []]
    extra = (" Sólo hay estos formatos: %s." % ", ".join(sorted(set(other)))) if other else ""
    raise InegiError("INEGI no tiene la carta %s en SHP.%s" % (c, extra))


# ------------------------------------------------------------------------------------------ descarga
def _target_dir(root, code, upc):
    """Carpeta para la carta: «<raíz>/H13A11». Si ya hay una con la misma descarga, se reusa (None, ruta); si es
    otra cosa, «H13A11 (2)»."""
    base = os.path.join(root, code)
    path, n = base, 1
    while os.path.exists(path):
        info = os.path.join(path, README)
        if os.path.isfile(info):
            try:
                with open(info, encoding="utf-8") as fh:
                    if ("UPC: %s" % upc) in fh.read():
                        return None, path
            except OSError:
                pass
        n += 1
        path = "%s (%d)" % (base, n)
    return path, None


def _safe_extract(zf, dest):
    root = os.path.realpath(dest)
    for member in zf.infolist():
        target = os.path.realpath(os.path.join(dest, member.filename))
        if target != root and not target.startswith(root + os.sep):
            raise InegiError("El ZIP de INEGI trae una ruta rara (%s); no lo descomprimí." % member.filename)
    zf.extractall(dest)


def _flatten(dest):
    """Si el ZIP trae una sola carpeta con todo dentro (p. ej. «889463855897_s/»), sube su contenido."""
    items = [i for i in os.listdir(dest) if i != README]
    if len(items) == 1 and os.path.isdir(os.path.join(dest, items[0])) and re.fullmatch(r"\d{6,}\w*", items[0]):
        inner = os.path.join(dest, items[0])
        for name in os.listdir(inner):
            shutil.move(os.path.join(inner, name), os.path.join(dest, name))
        os.rmdir(inner)


def shapefiles(folder):
    out = []
    for dp, _dn, fn in os.walk(folder):
        out += [os.path.join(dp, f) for f in fn if f.lower().endswith(".shp")]
    return sorted(out)


def readme_text(info, folder, when=None):
    when = when or time.strftime("%Y-%m-%d %H:%M")
    shp = shapefiles(folder)
    lines = ["Carta %s — descargada por Owen (complemento de QGIS)" % info["code"], "",
             "Producto: %s" % info["title"], "Edición: %s" % info["edition"]]
    if info.get("datum"):
        lines.append("Datum: %s" % info["datum"])
    lines += ["UPC: %s" % info["upc"], "Ficha en INEGI: %s" % info["page_url"],
              "Liga de descarga: %s" % info["download_url"], "Descargado: %s" % when, "",
              "Capas SHP (%d):" % len(shp)] + ["  - %s" % os.path.relpath(p, folder) for p in shp]
    lines += ["", "Fuente: INEGI. Consulta los términos de libre uso de la información del INEGI en su sitio."]
    return "\n".join(lines) + "\n"


def download_chart(info, root, progress=None, cancelled=None, opener=None):
    """Baja y descomprime la carta en «root/<clave>». Devuelve dict con folder, shapefiles y si ya estaba."""
    os.makedirs(root, exist_ok=True)
    folder, existing = _target_dir(root, info["code"], info["upc"])
    if existing:
        return {"folder": existing, "shapefiles": shapefiles(existing), "already": True}
    tmp = os.path.join(root, ".%s_%s.zip.part" % (info["code"], info["upc"]))
    try:
        if opener is not None:
            with open(tmp, "wb") as fh:
                fh.write(opener(info["download_url"], None))
        else:
            with _request(info["download_url"], timeout=60) as resp, open(tmp, "wb") as fh:
                total = int(resp.headers.get("Content-Length") or 0)
                got = 0
                while True:
                    if cancelled and cancelled():
                        raise Cancelled()
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    fh.write(chunk)
                    got += len(chunk)
                    if progress:
                        progress(got, total)
        try:
            zf = zipfile.ZipFile(tmp)
        except zipfile.BadZipFile:
            raise InegiError("INEGI no entregó un ZIP válido para %s; intenta de nuevo más tarde." % info["code"])
        os.makedirs(folder)
        try:
            with zf:
                _safe_extract(zf, folder)
            _flatten(folder)
        except Exception:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        with open(os.path.join(folder, README), "w", encoding="utf-8") as fh:
            fh.write(readme_text(info, folder))
        return {"folder": folder, "shapefiles": shapefiles(folder), "already": False}
    except OSError as exc:
        raise InegiError("No pude bajar la carta %s: %s" % (info["code"], exc))
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def summary(results, errors, root):
    """Resumen para el chat, en Markdown (lista por carta con su carpeta y sus ligas)."""
    lines = []
    ok = [r for r in results if not r.get("already")]
    if ok:
        lines += ["Descargué %d carta(s) de INEGI en «%s», ya descomprimidas:" % (len(ok), root), ""]
    elif results:
        lines += ["Esas cartas ya estaban descargadas (misma edición de INEGI):", ""]
    for r in results:
        head = ("**%s** — %s (edición %s) — ya estaba descargada" if r.get("already") else
                "**%s** — %s (edición %s)") % (r["code"], r["title"], r["edition"])
        lines += ["- " + head, "  - Carpeta: %s" % r["folder"], "  - Ficha: %s" % r["page_url"],
                  "  - Descarga: %s" % r["download_url"]]
    if errors:
        if lines:
            lines.append("")
        for code, msg in errors:
            lines += ["- ✗ **%s**:" % code, "  - " + msg]
    if results:
        lines += ["", "En cada carpeta está %s con estos datos y la lista de capas." % README]
    return "\n".join(lines)
