"""Archivos de ArcGIS (2.51.0) leídos sin ArcGIS: .lyrx, .mapx, .aprx, paquetes y geodatabases. Puro, sin QGIS.

Los .lyrx y .mapx son JSON (el «CIM» que publica Esri) y un .aprx es un ZIP con muchos CIM: JSON desde Pro 3, XML antes.
`load()` los deja todos iguales: mapas → capas (en árbol) → definición, y `source_of()` dice de dónde sale cada capa.
Los estilos los pasa a QGIS tools/cim_style.py."""

import json
import os
import re
import zipfile
from xml.etree import ElementTree  # nosec B405 - se rechaza todo XML con DOCTYPE antes de leerlo

from .text import normalize

DOCS = (".lyrx", ".mapx", ".aprx", ".pagx")
PACKAGES = (".lpkx", ".mpkx", ".ppkx", ".aptx", ".lpk", ".mpk", ".ppk")
DATABASES = (".gdb", ".gdb.zip", ".mdb", ".geodatabase")
EXT = DOCS + PACKAGES + DATABASES
EXT_RE = re.compile(r"(?:%s)$" % "|".join(re.escape(e) for e in EXT), re.I)
FOLDER = "ArcGIS"
# Lo que QGIS no puede leer y qué hacer.
UNREADABLE = {
    ".mxd": "Los .mxd son de ArcMap y su formato es cerrado: ábrelo en ArcGIS Pro (Insertar › Importar mapa), guarda el proyecto y "
            "dame el .aprx.",
    ".lyr": "Los .lyr son de ArcMap y su formato es cerrado: agrégalo en ArcGIS Pro, guárdalo como archivo de capa (.lyrx) y dámelo.",
    ".sde": "Un .sde es una conexión con usuario a una base corporativa. Pide a quien la administra los datos en una geodatabase de "
            "archivos (.gdb) o los datos para conectarte por PostGIS u Oracle desde QGIS.",
    ".style": "Los .style son de ArcMap. Ábrelo en ArcGIS Pro, aplica el símbolo a una capa y guárdala como .lyrx.",
    ".stylx": "Un .stylx es una biblioteca de símbolos de ArcGIS Pro. Aplica el estilo a una capa en ArcGIS Pro, guárdala como .lyrx y "
              "lo paso a QGIS.",
    ".vtpk": "Un .vtpk es un paquete de teselas vectoriales para ArcGIS. Dame los datos en .gdb, .gpkg o shapefile.",
    ".mmpk": "Un .mmpk es un mapa para la app móvil de ArcGIS. Dame el proyecto (.aprx) o un paquete .mpkx.",
    ".mmap": "Un .mmap es un mapa para la app móvil de ArcGIS. Dame el proyecto (.aprx) o un paquete .mpkx.",
}
MAX_ENTRY = 200 * 1024 * 1024


class ArcgisError(Exception):
    """No se pudo leer; el mensaje dice por qué y qué hacer."""


def extension(path):
    low = str(path).lower().rstrip("/\\")
    if low.endswith(".gdb.zip"):
        return ".gdb.zip"
    return os.path.splitext(low)[1]


def normalize_path(path):
    """Si eligieron un archivo de adentro de una .gdb, la carpeta .gdb."""
    m = re.match(r"(.*?\.gdb)[\\/].+$", str(path), re.I)
    return m.group(1) if m and os.path.isdir(m.group(1)) else str(path)


# ------------------------------------------------------------------ CIM en XML (ArcGIS Pro 1 y 2) → misma forma que el JSON
_TYPE = "{http://www.w3.org/2001/XMLSchema-instance}type"


def _low(name):
    """Nombre XML → clave JSON: «MinScale» → «minScale», «URI» → «uRI» como lo escribe Esri en su JSON."""
    return name[:1].lower() + name[1:]


def xml_to_cim(data):
    if b"<!DOCTYPE" in data[:4096] or b"<!ENTITY" in data[:4096]:
        raise ArcgisError("El archivo trae XML con definiciones externas; no lo abro.")
    return _node(ElementTree.fromstring(data))  # nosec B314


def _node(el):
    kind = el.get(_TYPE, "").split(":")[-1]
    children = list(el)
    if kind.startswith("ArrayOf"):
        return [_node(c) for c in children]
    if not children:
        text = el.text or ""
        if kind.startswith("CIM"):
            return {"type": kind}
        return _scalar(text)
    out = {}
    for c in children:
        key = _low(c.tag.split("}")[-1])
        value = _node(c)
        if key in out:
            if not isinstance(out[key], list):
                out[key] = [out[key]]
            out[key].append(value)
        else:
            out[key] = value
    if kind or el.tag.split("}")[-1].startswith("CIM"):
        out["type"] = kind or el.tag.split("}")[-1]
    return out


def _scalar(text):
    t = text.strip()
    if t in ("true", "false"):
        return t == "true"
    if re.fullmatch(r"-?(?:0|[1-9]\d*)", t) and len(t) < 16:
        return int(t)
    if re.fullmatch(r"-?\d+\.\d*(?:[eE][-+]?\d+)?|-?\d+[eE][-+]?\d+", t):
        return float(t)
    return text


def items(value):
    """Lista aunque venga None, un solo valor o (XML) {"string": […]}."""
    if value is None or value == "":
        return []
    if isinstance(value, dict) and len(value) == 1 and "type" not in value:
        value = next(iter(value.values()))
    return value if isinstance(value, list) else [value]


def kind_of(obj):
    return obj.get("type", "") if isinstance(obj, dict) else ""


# ------------------------------------------------------------------ documentos
def _key(uri):
    return re.sub(r"^cimpath=", "", str(uri or "").strip().lower()).replace("\\", "/")


def load(path):
    """{"maps": [{"name", "wkid", "wkt", "layers": [nodo], "tables": [nodo]}], "layouts": [nombre], "kind", "base", "version"}.

    nodo = {"name", "visible", "def", "children"}; children sólo en los grupos."""
    ext = extension(path)
    base = os.path.dirname(os.path.abspath(path))
    try:
        if ext == ".aprx":
            defs, version = _aprx(path)
        else:
            with open(path, encoding="utf-8-sig") as fh:
                doc = json.load(fh)
            defs, version = {}, str(doc.get("version") or "")
            for d in items(doc.get("layerDefinitions")) + items(doc.get("tableDefinitions")):
                defs[_key(d.get("uRI"))] = d
    except (ValueError, zipfile.BadZipFile, ElementTree.ParseError, OSError, KeyError):
        raise ArcgisError("No pude leer «%s»: está dañado, protegido o no es un archivo de ArcGIS Pro." % os.path.basename(path))
    if ext == ".lyrx":
        name = os.path.splitext(os.path.basename(path))[0]
        top = items(doc.get("layers")) or [d.get("uRI") for d in items(doc.get("layerDefinitions"))]
        maps = [{"name": name, "wkid": None, "wkt": "", "layers": _tree(top, defs), "tables": _tree(doc.get("tables"), defs)}]
        return {"maps": maps, "layouts": [], "kind": "lyrx", "base": base, "version": version}
    if ext == ".mapx":
        return {"maps": [_map(doc.get("mapDefinition") or {}, defs)], "layouts": [], "kind": "mapx", "base": base, "version": version}
    if ext == ".pagx":
        found = [_map(m, defs) for m in items(doc.get("mapDefinitions"))]
        return {"maps": found, "layouts": [str((doc.get("layoutDefinition") or {}).get("name") or "")], "kind": "pagx", "base": base,
                "version": version}
    maps = [_map(d, defs) for d in defs.values() if kind_of(d) == "CIMMap"]
    layouts = [str(d.get("name") or "") for d in defs.values() if kind_of(d) == "CIMLayout"]
    if not maps and not layouts:
        raise ArcgisError("«%s» no tiene mapas." % os.path.basename(path))
    return {"maps": maps, "layouts": layouts, "kind": "aprx", "base": base, "version": version}


def _aprx(path):
    """Todas las definiciones CIM del proyecto por su ruta interna."""
    defs, version = {}, ""
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist():
            low = info.filename.lower()
            if not low.endswith((".json", ".xml")) or info.file_size > MAX_ENTRY:
                continue
            data = zf.read(info)
            try:
                doc = json.loads(data.decode("utf-8-sig")) if data.lstrip(b"\xef\xbb\xbf \r\n\t")[:1] == b"{" else xml_to_cim(data)
            except (ValueError, ElementTree.ParseError):
                continue
            if not isinstance(doc, dict):
                continue
            version = version or str(doc.get("version") or "")
            defs[_key(low)] = doc
            if doc.get("uRI"):
                defs.setdefault(_key(doc["uRI"]), doc)
    unique, seen = {}, set()
    for key, doc in defs.items():          # la misma definición por ruta y por URI: una sola para contar mapas
        if kind_of(doc) in ("CIMMap", "CIMLayout"):
            if id(doc) in seen:
                continue
            seen.add(id(doc))
        unique[key] = doc
    return unique, version


def _map(d, defs):
    ref = d.get("spatialReference") or {}
    return {"name": str(d.get("name") or "Mapa"), "wkid": ref.get("latestWkid") or ref.get("wkid"), "wkt": ref.get("wkt") or "",
            "layers": _tree(d.get("layers"), defs), "tables": _tree(d.get("standaloneTables"), defs)}


def _tree(uris, defs, depth=0):
    out = []
    for uri in items(uris):
        d = uri if isinstance(uri, dict) else defs.get(_key(uri))
        if not isinstance(d, dict) or depth > 12:
            continue
        node = {"name": str(d.get("name") or "Capa"), "visible": d.get("visibility", True) is not False, "def": d, "children": None}
        if kind_of(d) in ("CIMGroupLayer", "CIMBasemapLayer") or (d.get("layers") and "Service" not in kind_of(d)):
            node["children"] = _tree(d.get("layers"), defs, depth + 1)
        out.append(node)
    return out


def flatten(nodes):
    for n in nodes:
        if n["children"] is None:
            yield n
        else:
            yield from flatten(n["children"])


# ------------------------------------------------------------------ de dónde sale cada capa
def connection_of(d):
    """Conexión de datos de una capa o tabla (la de adentro si tiene una unión)."""
    con = (d.get("featureTable") or {}).get("dataConnection") or d.get("dataConnection") or d.get("serviceConnection") or \
        d.get("dataSource") or {}
    joined = None
    while kind_of(con) == "CIMRelQueryTableDataConnection":
        joined = joined or con.get("destinationTable")
        con = con.get("sourceTable") or {}
    return con, joined


def source_of(d, base):
    """{"kind": file|featureservice|tiles|mapservice|unsupported, "path", "dataset", "factory", "url", "why", "joined"}."""
    con, joined = connection_of(d)
    t, layer_type = kind_of(con), kind_of(d)
    out = {"kind": "unsupported", "path": None, "dataset": con.get("dataset"), "factory": con.get("workspaceFactory") or "",
           "url": None, "why": "", "joined": bool(joined)}
    text = str(con.get("workspaceConnectionString") or "")
    if out["factory"] == "FeatureService" or "FeatureServer" in text:
        m = re.search(r"https?://[^;\s\"]+", text)
        if m:
            url = m.group(0).rstrip("/")
            if not re.search(r"/\d+$", url) and str(out["dataset"] or "").isdigit():
                url += "/%s" % out["dataset"]
            out.update(kind="featureservice", url=url)
            return out
    if t in ("CIMAGSServiceConnection", "CIMInternetServerConnection") or con.get("url"):
        url = str(con.get("url") or "")
        if url.lower().startswith("http") and re.search(r"/(?:MapServer|ImageServer)\b", url, re.I):
            url = re.sub(r"(/(?:MapServer|ImageServer)).*$", r"\1", url, flags=re.I)
            out.update(kind="tiles" if "Tiled" in layer_type else "mapservice", url=url)
        else:
            out["why"] = "es un servicio web que QGIS no abre directo"
        return out
    m = re.search(r"DATABASE=([^;]+)", text, re.I)
    if out["factory"] in ("SDE", "Sql") and not re.search(r"\.(?:gpkg|sqlite|db)\b", text, re.I):
        out["why"] = "está en una base de datos corporativa"
        return out
    if out["factory"] == "InMemoryDB" or (m and m.group(1).strip().lower() in ("memory", "in_memory")):
        out["why"] = "era una capa temporal en la memoria de ArcGIS"
        return out
    if m and out["dataset"]:
        folder = m.group(1).strip().strip('"').replace("\\", os.sep).replace("/", os.sep)
        out.update(kind="file", path=folder if _absolute(folder) else os.path.normpath(os.path.join(base, folder)))
        return out
    if t == "CIMXYEventDataConnection":
        out["why"] = "son puntos XY de una tabla: dame la tabla y la agrego como puntos"
    elif "VectorTile" in layer_type or "VectorTile" in t:
        out["why"] = "es un mapa base de teselas vectoriales de Esri"
    elif "Annotation" in layer_type:
        out["why"] = "es una capa de anotación"
    else:
        out["why"] = "su origen no se puede leer (%s)" % (t or layer_type or "sin datos")
    return out


def _absolute(path):
    return os.path.isabs(path) or bool(re.match(r"[A-Za-z]:|[\\/]{2}", path))


def locate(path, base, cache=None):
    """La base o carpeta donde está la capa; si el proyecto se movió de carpeta o de equipo, se busca por su nombre cerca del
    archivo. None si no aparece."""
    if os.path.exists(path):
        return path
    parts = [p for p in re.split(r"[\\/]+", path) if p and not p.endswith(":")]
    for k in range(min(4, len(parts)), 0, -1):          # …/datos/base.gdb junto al proyecto o en la carpeta de arriba
        for root in (base, os.path.dirname(base)):
            p = os.path.join(root, *parts[-k:])
            if os.path.exists(p):
                return p
    name = parts[-1].lower() if parts else ""
    if cache is None or "index" not in cache:
        index, seen = {}, 0
        depth0 = base.rstrip(os.sep).count(os.sep)
        for folder, dirs, files in os.walk(base):
            seen += 1
            for entry in dirs + files:
                index.setdefault(entry.lower(), os.path.join(folder, entry))
            dirs[:] = [] if seen > 2000 or folder.count(os.sep) - depth0 >= 4 else \
                [x for x in dirs if not x.lower().endswith(".gdb") and not x.startswith(".")]
        if cache is None:
            return index.get(name)
        cache["index"] = index
    return cache["index"].get(name)


# ------------------------------------------------------------------ colores, expresiones y nombres
def color(c, default=(130, 130, 130, 255)):
    """Color CIM → (r, g, b, a) de 0 a 255."""
    if not isinstance(c, dict):
        return default
    v, t = c.get("values"), kind_of(c)
    if v is None:          # XML: <R>, <G>, <B>…
        order = {"CIMRGBColor": "rgb", "CIMCMYKColor": "cmyk", "CIMHSVColor": "hsv", "CIMHSLColor": "hsl", "CIMGrayColor": ("level",),
                 "CIMLABColor": ("l", "a", "b")}.get(t)
        if not order:
            return default
        v = [c.get(k, 0) for k in order] + [c.get("alpha", 100)]
    v = [float(x) for x in v]
    n = {"CIMCMYKColor": 4, "CIMGrayColor": 1}.get(t, 3)
    alpha = v[n] if len(v) > n else 100.0
    if t == "CIMCMYKColor":
        cy, m, y, k = [min(100.0, x) / 100 for x in v[:4]]
        rgb = [255 * (1 - x) * (1 - k) for x in (cy, m, y)]
    elif t == "CIMGrayColor":
        rgb = [v[0]] * 3
    elif t in ("CIMHSVColor", "CIMHSLColor"):
        import colorsys
        h, s, x = (v[0] % 360) / 360, v[1] / 100, v[2] / 100
        rgb = [255 * q for q in (colorsys.hsv_to_rgb(h, s, x) if t == "CIMHSVColor" else colorsys.hls_to_rgb(h, x, s))]
    elif t == "CIMLABColor":
        rgb = _lab(*v[:3])
    elif t == "CIMRGBColor" or len(v) >= 3:
        rgb = v[:3]
    else:
        return default
    return tuple(int(round(max(0, min(255, q)))) for q in rgb + [alpha * 2.55])


def _lab(light, a, b):
    fy = (light + 16) / 116
    f = lambda t: t ** 3 if t > 6 / 29 else 3 * (6 / 29) ** 2 * (t - 4 / 29)  # noqa: E731
    x, y, z = 0.9505 * f(fy + a / 500), f(fy), 1.089 * f(fy - b / 200)
    lin = (3.2406 * x - 1.5372 * y - 0.4986 * z, -0.9689 * x + 1.8758 * y + 0.0415 * z, 0.0557 * x - 0.204 * y + 1.057 * z)
    return [255 * (12.92 * c if c <= 0.0031308 else 1.055 * max(c, 0) ** (1 / 2.4) - 0.055) for c in lin]


def ramp(r):
    """Rampa CIM → [(posición 0-1, (r, g, b, a))]."""
    t = kind_of(r)
    if t == "CIMMultipartColorRamp":
        parts = [p for p in (ramp(x) for x in items(r.get("colorRamps"))) if p]
        weights = [float(w) for w in items(r.get("weights"))] or [1.0] * len(parts)
        weights = (weights + [1.0] * len(parts))[:len(parts)]
        total, at, out = sum(weights) or 1.0, 0.0, []
        for p, w in zip(parts, weights):
            out += [(at + pos * w / total, c) for pos, c in p]
            at += w / total
        return out
    if t in ("CIMFixedColorRamp", "CIMDiscreteColorRamp"):
        cols = [color(c) for c in items(r.get("colors"))]
        return [(i / max(1, len(cols) - 1), c) for i, c in enumerate(cols)]
    if isinstance(r, dict) and r.get("fromColor") and r.get("toColor"):
        return [(0.0, color(r["fromColor"])), (1.0, color(r["toColor"]))]
    return []


def match_field(name, fields):
    """Campo de la capa que corresponde a un nombre de ArcGIS («main.rios.NOMBRE», otras mayúsculas, recortado a 10)."""
    raw = str(name or "").strip().strip('[]"')
    options = [raw, raw.split(".")[-1]]
    low = {f.lower(): f for f in fields}
    for o in options:
        if o.lower() in low:
            return low[o.lower()]
    short = low.get(options[-1][:10].lower())
    return short


def expression(text, engine, fields):
    """Expresión de etiqueta de ArcGIS → expresión de QGIS, o None si no es una suma de campos y textos.

    Arcade: $feature.NOMBRE + " (" + $feature["CLAVE"] + ")"; Python y VBScript: [NOMBRE] & vbNewLine & [CLAVE]."""
    s = str(text or "").strip()
    s = re.sub(r"^\s*(?://[^\n]*\n|return\s+)+", "", s).strip().rstrip(";").strip()
    s = re.sub(r"</?(?:BOL|ITA|UND|CLR|FNT|SCP|SUB|SUP|ACP|CHR|LIN)\b[^>]*>", "", s)
    token = re.compile(r"""\s*(?:
        \$feature\.(?P<dot>[\w.]+) | \$feature\[\s*["'](?P<idx>[^"']+)["']\s*\] | \[(?P<br>[^\]]+)\] |
        (?P<nl>TextFormatting\.NewLine|vbNewLine|vbCrLf|vbCr|vbLf) | "(?P<dq>(?:\\.|[^"\\])*)" | '(?P<sq>(?:\\.|[^'\\])*)' |
        (?P<wrap>(?:Text|str|cstr|Trim|DefaultValue)\s*\() | (?P<op>[+&]) | (?P<close>(?:\s*,\s*(?:""|''|"[^"]*"))?\s*\)) )""", re.X)
    out, at, want, depth = [], 0, True, 0
    while at < len(s):
        m = token.match(s, at)
        if not m or m.end() == at:
            return None
        at = m.end()
        kind = m.lastgroup
        if kind == "op":
            if want:
                return None
            want = True
            continue
        if kind == "wrap":
            depth += 1
            continue
        if kind == "close":
            depth -= 1
            if depth < 0:
                return None
            continue
        if not want:
            return None
        want = False
        if kind in ("dot", "idx", "br"):
            field = match_field(m.group(kind), fields)
            if not field:
                return None
            out.append('"%s"' % field)
        elif kind == "nl":
            out.append("'\\n'")
        else:
            out.append("'%s'" % m.group(kind).replace('\\"', '"').replace("\\'", "'").replace("'", "''"))
    if want or not out or depth:
        return None
    return out[0] if len(out) == 1 else "concat(%s)" % ", ".join(out)


def one_field(text, fields):
    """Campo que usa una expresión que no se pudo traducir (para no perder la etiqueta)."""
    for m in re.finditer(r"\$feature\.([\w.]+)|\$feature\[\s*[\"']([^\"']+)|\[([^\]]+)\]", str(text or "")):
        f = match_field(next(g for g in m.groups() if g), fields)
        if f:
            return f
    return None


def pick(nodes, wanted):
    """Capas (hojas del árbol) que pidió el usuario → (nodos, nombres que no están)."""
    squash = lambda t: re.sub(r"[^a-z0-9]+", "", normalize(str(t)))  # noqa: E731
    found, missing = [], []
    for want in wanted:
        w = squash(want)
        hits = [n for n in nodes if squash(n["name"]) == w] or [n for n in nodes if w and w in squash(n["name"])] or \
            [n for n in nodes if len(w) > 4 and w.rstrip("s") in squash(n["name"])]
        found += [h for h in hits if not any(h is f for f in found)]
        if not hits:
            missing.append(want)
    return found, missing


# ------------------------------------------------------------------ paquetes (.lpkx, .mpkx…: 7-Zip o ZIP)
def package_kind(path):
    with open(path, "rb") as fh:
        head = fh.read(8)
    return "zip" if head[:2] == b"PK" else "7z" if head[:6] == b"7z\xbc\xaf\x27\x1c" else None


def main_document(folder):
    """El documento de un paquete abierto: el proyecto, si no el mapa, si no la capa; de la versión más nueva (p30 > p20)."""
    best = None
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.lower().endswith(".gdb")]
        for name in files:
            ext = os.path.splitext(name)[1].lower()
            if ext in (".aprx", ".mapx", ".lyrx"):
                m = re.search(r"[\\/][pv](\d+)(?=[\\/]|$)", base)
                rank = ({".aprx": 2, ".mapx": 1, ".lyrx": 0}[ext], int(m.group(1)) if m else 0)
                if best is None or rank > best[0]:
                    best = (rank, os.path.join(base, name))
    return best[1] if best else None
