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
    for attempt in range(4):
        try:
            with _request(url, data) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (OSError, ValueError) as exc:   # incluye URLError y tiempos de espera
            last = exc
            time.sleep(min(2 ** (attempt + 1), 10))   # cortes cortos de Internet o DNS: ~30 s en total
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


# ------------------------------------------------------------------------------- lo ya descargado
# Capas de la información topográfica 1:50 000 (nombre de archivo sin «_l/_a/_p» → nombre y sinónimos en es/en/pt/fr,
# sin acentos y en minúsculas, como los deja normalize). Lo que no esté aquí se encuentra por su nombre de archivo.
THEMES = [
    ("curva_nivel", "Curvas de nivel", ["curvas de nivel", "curva de nivel", "curvas", "isohipsas", "contour",
                                        "contours", "curvas de nivel", "courbes de niveau", "relieve"]),
    ("corriente_ag", "Corrientes de agua", ["corrientes", "corriente", "rios", "rio", "arroyos", "arroyo",
                                            "hidrografia", "drenaje", "rivers", "river", "streams", "riachos",
                                            "rivieres", "cours d'eau", "cours d eau"]),
    ("cuerpo_agua", "Cuerpos de agua", ["cuerpos de agua", "cuerpo de agua", "lagos", "lagunas", "water bodies",
                                        "lakes", "corpos d'agua", "corpos d agua", "lagoas", "plans d'eau",
                                        "plans d eau", "lacs"]),
    ("presa", "Presas", ["presas", "presa", "dams", "barragens", "barrages"]),
    ("canal", "Canales", ["canales", "canal", "canals", "canais", "canaux"]),
    ("bordo", "Bordos", ["bordos", "bordo", "levees", "diques"]),
    ("tanque", "Tanques", ["tanques", "tanque", "tanks", "reservatorios", "reservoirs"]),
    ("camino", "Caminos", ["caminos", "camino", "brechas", "veredas", "terracerias", "tracks", "trails",
                           "dirt roads", "estradas de terra", "chemins", "pistes"]),
    ("vialidad", "Vialidades", ["vialidades", "vialidad", "calles", "carreteras", "roads", "streets", "estradas",
                                "ruas", "routes", "rues", "vias de comunicacion"]),
    ("via_ferrea", "Vías férreas", ["vias ferreas", "via ferrea", "ferrocarril", "tren", "railways", "railroad",
                                    "ferrovias", "voies ferrees", "chemin de fer"]),
    ("localidad", "Localidades", ["localidades", "localidad", "poblados", "pueblos", "ciudades", "localities",
                                  "towns", "settlements", "localites", "villes"]),
    ("manzana", "Manzanas", ["manzanas", "manzana", "blocks", "quarteiroes", "ilots"]),
    ("edificacion", "Edificaciones", ["edificaciones", "edificacion", "construcciones", "edificios", "buildings",
                                      "edificacoes", "batiments"]),
    ("edifica_cult", "Edificaciones culturales", ["edificaciones culturales", "templos", "iglesias",
                                                  "cultural buildings", "churches", "igrejas", "eglises"]),
    ("escuela", "Escuelas", ["escuelas", "escuela", "schools", "escolas", "ecoles"]),
    ("cementerio", "Cementerios", ["cementerios", "cementerio", "panteones", "cemeteries", "cemiterios",
                                   "cimetieres"]),
    ("terreno_suje", "Terreno sujeto a inundación", ["terreno sujeto a inundacion", "zonas inundables",
                                                     "inundacion", "flood", "inundacao", "inondable"]),
    ("limite", "Límites", ["limites", "limite", "fronteras", "boundaries", "borders", "frontieres"]),
    ("mojonera", "Mojoneras", ["mojoneras", "mojonera", "monuments", "marcos", "bornes"]),
    ("est_geo", "Estaciones geodésicas", ["estaciones geodesicas", "vertices geodesicos", "geodesic",
                                          "geodesicas", "geodesiques"]),
    ("referencia_g", "Puntos de referencia", ["puntos de referencia", "referencia", "landmarks",
                                              "pontos de referencia", "points de repere"]),
    ("malpais", "Malpaís", ["malpais", "lava", "badlands"]),
    ("linea_trans", "Líneas de transmisión", ["lineas de transmision", "lineas electricas", "power lines",
                                              "linhas de transmissao", "lignes electriques"]),
    ("aeropuerto", "Aeropuertos", ["aeropuertos", "aeropuerto", "airports", "aeroportos", "aeroports"]),
    ("pista_aviacion", "Pistas de aviación", ["pistas de aviacion", "pistas", "airstrips"]),
    ("puente", "Puentes", ["puentes", "puente", "bridges", "pontes", "ponts"]),
    ("punto_acota", "Puntos acotados", ["puntos acotados", "punto acotado", "cotas", "puntos de cota",
                                        "spot heights", "spot elevations", "pontos cotados", "points cotes"]),
    ("vegeta_dens", "Vegetación densa", ["vegetacion densa", "vegetacion", "bosques", "bosque", "selva",
                                         "vegetation", "forest", "forests", "vegetacao", "floresta", "foret"]),
    ("area_cultiv", "Áreas de cultivo", ["areas de cultivo", "area de cultivo", "cultivos", "agricultura",
                                         "zonas agricolas", "crops", "farmland", "cropland", "cultivo",
                                         "plantacoes", "cultures"]),
    ("pozo", "Pozos", ["pozos", "pozo", "wells", "pocos", "puits"]),
    ("acueducto", "Acueductos", ["acueductos", "acueducto", "aqueducts", "aquedutos", "aqueducs"]),
    ("zona", "Zonas arenosas", ["zonas arenosas", "zona arenosa", "arenales", "arenal", "dunas", "sand", "dunes",
                                "areais", "areias", "sable"]),
]
_GEOM = {"l": "líneas", "a": "áreas", "p": "puntos"}
ALL_WORDS = ("todo", "todas las capas", "todas sus capas", "everything", "all layers", "tudo", "toutes les couches")


def _norm(text):
    return re.sub(r"\s+", " ", re.sub(r"[^\w']+", " ", _plain(text))).strip()


def layer_key(shp):
    """«…/curva_nivel_l.shp» → («curva_nivel», «l»)."""
    base = os.path.splitext(os.path.basename(shp))[0].lower()
    m = re.match(r"^(.*?)(?:\d{2,3})?_([lap])$", base)       # serie III (2018): «curva_nivel50_l»
    return (m.group(1), m.group(2)) if m else (base, "")


# Capas de la serie III (2018) con otro nombre de archivo: clave → (tema con el que se buscan, nombre de la capa)
KEY_ALIASES = {
    "carretera": ("vialidad", "Carreteras"), "calle": ("vialidad", "Calles"),
    "terreno_suj": ("terreno_suje", "Terreno sujeto a inundación"),
    "pista_aviac": ("pista_aviacion", "Pistas de aviación"), "referencia": ("referencia_g", "Puntos de referencia"),
    "lindero": ("limite", "Linderos"), "tanque_agua": ("tanque", "Tanques de agua"),
    "pozo_explot": ("pozo", "Pozos"), "edifica_cul": ("edifica_cult", "Edificaciones culturales"),
    "corriente_de": ("corriente_de", "Corrientes que desaparecen"),
    "ins_comunica": ("ins_comunica", "Instalaciones de comunicación"),
}
# Si se nombra una de estas capas en particular, se carga sólo esa (no todas las del mismo tema)
ALIAS_WORDS = {"carretera": ["carreteras", "carretera", "highways", "highway", "rodovias", "autoroutes"],
               "calle": ["calles", "calle", "streets", "street", "ruas", "rues"]}


def theme_of(key):
    """Tema de una capa por su nombre de archivo: (prefijo, nombre bonito, sinónimos)."""
    if key in KEY_ALIASES:
        prefix, label = KEY_ALIASES[key]
        words = next((w for p, _l, w in THEMES if p == prefix), [label.lower()])
        return prefix, label, words
    for prefix, label, words in THEMES:
        if key == prefix or key.startswith(prefix + "_") or (prefix in ("limite", "est_geo") and
                                                            key.startswith(prefix)):
            return prefix, label, words
    nice = key.replace("_", " ").strip().capitalize()
    return key, nice, [key.replace("_", " ")]


def themes_in(text):
    """Prefijos de los temas que nombra un texto («curvas de nivel y ríos» → curva_nivel, corriente_ag)."""
    n = " %s " % _norm(text)
    found = []
    for prefix, _label, words in sorted(THEMES, key=lambda t: -max(len(w) for w in t[2])):
        if any((" %s " % w) in n for w in words) and prefix not in found:
            if prefix == "edificacion" and "edifica_cult" in found and not re.search(r"\bedificaciones?\b(?! cult)", n):
                continue
            found.append(prefix)
    return found


_README_CODE = re.compile(r"^Carta ([A-I]\d{2}[A-D]\d{2})\b")


def _code_of(folder):
    """Clave de una carpeta descargada: la del LEEME_Owen.txt (aunque la carpeta se haya renombrado) o, si no se
    puede leer, la del nombre de la carpeta."""
    try:
        with open(os.path.join(folder, README), encoding="utf-8") as fh:
            m = _README_CODE.match(fh.readline().strip())
            if m:
                return m.group(1)
    except OSError:
        pass
    return valid_code(os.path.basename(folder).split(" (")[0])


def chart_folders(root, depth=2):
    """Carpetas con LEEME_Owen.txt dentro de `root`, hasta `depth` niveles (p. ej. Descargas/Proyecto/H13A11)."""
    out = []

    def walk(path, level):
        try:
            entries = sorted(os.scandir(path), key=lambda e: e.name.lower())
        except OSError:
            return
        for e in entries:
            if not e.is_dir(follow_symlinks=False) or e.name.startswith((".", "$")):
                continue
            if os.path.isfile(os.path.join(e.path, README)):
                out.append(e.path)
            elif level < depth:
                walk(e.path, level + 1)
    if root and os.path.isdir(root):
        walk(root, 1)
    return out


def downloaded(root):
    """Cartas ya descargadas en `root` o en sus subcarpetas: [{code, folder, shapefiles}], una por clave (si hay
    dos copias, la que esté más arriba)."""
    out, seen = [], set()
    for folder in sorted(chart_folders(root), key=lambda f: (f.count(os.sep), f.lower())):
        code = _code_of(folder)
        if code and code not in seen:
            seen.add(code)
            try:
                when = os.path.getmtime(os.path.join(folder, README))
            except OSError:
                when = 0
            out.append({"code": code, "folder": folder, "shapefiles": shapefiles(folder), "time": when})
    return sorted(out, key=lambda c: c["code"])


def latest(charts):
    """Clave de la carta descargada más recientemente (por la fecha de su LEEME), o None."""
    dated = [c for c in charts if c.get("time")]
    return max(dated, key=lambda c: c["time"])["code"] if dated else None


def layers_for(charts, what, codes=None):
    """Capas que coinciden con `what` (texto o lista de temas) en las cartas descargadas.

    Devuelve (encontradas, cartas_sin_ese_tema, temas_pedidos): encontradas = [{code, shp, theme, label}]."""
    words = what if isinstance(what, (list, tuple)) else [what]
    text = " ".join(str(w) for w in words)
    wanted = themes_in(text)
    whole = not wanted and _norm(text) in [_norm(w) for w in ALL_WORDS]
    loose = [t for t in re.findall(r"[a-z]{4,}", _norm(text))] if not wanted and not whole else []
    pick = [c for c in charts if not codes or c["code"] in codes]
    found, missing = [], []
    for c in pick:
        mine = []
        for shp in c["shapefiles"]:
            key, geom = layer_key(shp)
            prefix, label, syn = theme_of(key)
            ok = whole or prefix in wanted or (loose and any(w.rstrip("s") in key or w.rstrip("s") in " ".join(syn)
                                                           for w in loose))
            if ok and not whole:
                named = [k for k, ws in ALIAS_WORDS.items() if KEY_ALIASES[k][0] == prefix and
                         any((" %s " % w) in " %s " % _norm(text) for w in ws)]
                if named and key in ALIAS_WORDS and key not in named:
                    ok = False             # pidió «carreteras»: no cargar también las calles
            if ok:
                mine.append({"code": c["code"], "shp": shp, "theme": prefix, "label": label, "geom": geom})
        if mine:
            found += mine
        else:
            missing.append(c["code"])
    return found, missing, wanted


def layer_name(item, all_items):
    """«Curvas de nivel H13A11»; si la carta tiene el tema en puntos y en áreas: «Localidades (puntos) H13A11»."""
    twins = [i for i in all_items if i["code"] == item["code"] and i["label"] == item["label"]]
    geom = (" (%s)" % _GEOM.get(item["geom"], item["geom"])) if len(twins) > 1 and item["geom"] else ""
    return "%s%s %s" % (item["label"], geom, item["code"])


def context_line(charts, limit=20):
    """Línea para el contexto del modelo: «Cartas de INEGI descargadas (usa load_inegi_layers): H13A11, I12C83»."""
    if not charts:
        return ""
    codes = [c["code"] for c in charts]
    more = " (+%d)" % (len(codes) - limit) if len(codes) > limit else ""
    last = latest(charts)
    return "Cartas de INEGI descargadas (usa load_inegi_layers para cargar sus capas): %s%s%s" % (
        ", ".join(codes[:limit]), more, ("; la más reciente: %s" % last) if last and len(codes) > 1 else "")


# ------------------------------------------------------------------------------- índice de cartas
INDEX_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources", "indices",
                          "indice_50k_inegi.gpkg")
INDEX_LAYER = "indice_50k_itrf"
INDEX_NAME = "Índice de cartas 1:50 000 (INEGI)"
