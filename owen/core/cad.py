"""Planos CAD (2.57.0): qué versión es un DWG, DXF o DGN, con qué se puede leer y en qué coordenadas está. Puro, sin QGIS.

Lo que se puede leer depende del formato:

- DXF: todas las versiones (GDAL).
- DWG: GDAL sólo lee el formato 2000. Los demás se convierten a DXF con un lector que ya esté en el equipo (ODA File
  Converter o LibreDWG), con ArcGIS Pro, o con LibreDWG, que Owen baja si el usuario lo pide (`READER`).
- DGN: V7 (GDAL). El V8 es otro formato: sólo ArcGIS Pro o MicroStation.
"""

import glob
import os
import re
import shutil
import struct

from .text import normalize

EXT = (".dwg", ".dxf", ".dgn")
EXT_RE = re.compile(r"\.(?:dwg|dxf|dgn)$", re.I)
FOLDER = "CAD"
DWG_VERSIONS = {"AC1009": "R12", "AC1012": "R13", "AC1014": "R14", "AC1015": "2000", "AC1018": "2004", "AC1021": "2007",
                "AC1024": "2010", "AC1027": "2013", "AC1032": "2018"}
UNITS = {0: "sin unidades", 1: "pulgadas", 2: "pies", 4: "milímetros", 5: "centímetros", 6: "metros", 7: "kilómetros",
         21: "pies US"}
TO_METERS = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0, 7: 1000.0, 21: 1200.0 / 3937.0}
KINDS = ("poligonos", "lineas", "puntos", "bloques", "textos")     # orden de dibujo: lo último queda arriba
KIND_LABELS = {"poligonos": "polígonos", "lineas": "líneas", "puntos": "puntos", "bloques": "bloques", "textos": "textos"}
_ONE = {"poligonos": "polígono", "lineas": "línea", "puntos": "punto", "bloques": "bloque", "textos": "texto"}
_ENTITIES = {"AcDbLine": "línea", "AcDbPolyline": "polilínea", "AcDb2dPolyline": "polilínea", "AcDb3dPolyline": "polilínea 3D",
             "AcDbCircle": "círculo", "AcDbArc": "arco", "AcDbText": "texto", "AcDbMText": "texto", "AcDbHatch": "relleno",
             "AcDbPoint": "punto", "AcDbBlockReference": "bloque", "AcDbSpline": "curva", "AcDbEllipse": "elipse",
             "AcDbFace": "cara 3D", "AcDbTrace": "relleno", "AcDbSolid": "relleno", "AcDbLeader": "guía",
             "AcDbMLeader": "guía", "AcDbDimension": "cota", "AcDbAttribute": "atributo", "AcDbPolyFaceMesh": "malla 3D"}

READER_REPO = "LibreDWG/libredwg"
READER_API = "https://api.github.com/repos/%s/releases?per_page=30" % READER_REPO


class CadError(Exception):
    """No se pudo leer el plano; el mensaje dice por qué y qué hacer."""


def sniff(path):
    """{"kind": dwg|dxf|dgn, "version", "readable": True si GDAL lo abre sin ayuda, "header": {…} en los DXF}."""
    with open(path, "rb") as fh:
        head = fh.read(4096)
    ext = os.path.splitext(path)[1].lower()
    if head[:4] in (b"AC10", b"AC1.") or (head[:2] == b"AC" and head[2:6].isdigit()):
        code = head[:6].decode("ascii", "replace")
        return {"kind": "dwg", "version": DWG_VERSIONS.get(code, code), "readable": code == "AC1015", "header": {}}
    if head[:4] == b"\xd0\xcf\x11\xe0":
        return {"kind": "dgn", "version": "V8", "readable": False, "header": {}}
    if head[:4] in (b"\x08\x09\xfe\x02", b"\xc8\x09\xfe\x02"):
        return {"kind": "dgn", "version": "V7", "readable": True, "header": {}}
    if head.startswith(b"AutoCAD Binary DXF"):
        return {"kind": "dxf", "version": "binario", "readable": True, "header": {}}
    if ext == ".dgn":
        return {"kind": "dgn", "version": "desconocida", "readable": True, "header": {}}
    if ext == ".dxf":
        header = dxf_header(path)
        code = header.get("$ACADVER", "")
        return {"kind": "dxf", "version": DWG_VERSIONS.get(code, code or "desconocida"), "readable": True, "header": header}
    raise CadError("«%s» no es un plano DWG, DXF ni DGN (o está dañado)." % os.path.basename(path))


def dxf_header(path, limit=400000):
    """Variables $… del encabezado de un DXF de texto: {"$ACADVER": "AC1015", "$INSUNITS": 6, "$EXTMIN": (x, y), …}."""
    with open(path, "rb") as fh:
        lines = [ln.strip() for ln in fh.read(limit).decode("latin-1").splitlines()]
    out, name, i = {}, None, 0
    while i + 1 < len(lines):
        code, value = lines[i], lines[i + 1]
        i += 2
        if code == "0" and value == "ENDSEC":
            break
        if code == "9":
            name = value
        elif name and code == "10":
            out[name] = (_float(value), None)
        elif name and code == "20" and isinstance(out.get(name), tuple):
            out[name] = (out[name][0], _float(value))
        elif name and name not in out:
            out[name] = int(value) if code == "70" and re.fullmatch(r"-?\d+", value) else value
    return out


def _float(value):
    try:
        return float(value)
    except ValueError:
        return None


def entity_name(subclasses, geometry_kind=""):
    """«AcDbEntity:AcDbPolyline» → «polilínea»."""
    for part in reversed(str(subclasses or "").split(":")):
        if part in _ENTITIES:
            return _ENTITIES[part]
    return {"lineas": "línea", "poligonos": "polígono", "puntos": "punto", "textos": "texto"}.get(geometry_kind, "")


# ------------------------------------------------------------------ estilo de cada entidad
_STYLE = re.compile(r"(PEN|BRUSH|LABEL|SYMBOL)\(((?:\"(?:\\.|[^\"\\])*\"|[^)\"])*)\)")


def parse_style(style):
    """Cadena de estilo de OGR → {"color": "#rrggbb", "hidden": bool, "width", "angle", "size", "text", "dash": bool}."""
    out = {}
    for tool, body in _STYLE.findall(style or ""):
        parts = dict(re.findall(r"(\w+):(\"(?:\\.|[^\"\\])*\"|[^,]*)", body))
        color = parts.get("c") or parts.get("fc")
        if color and "color" not in out and re.match(r"#[0-9a-fA-F]{6}", color):
            out["color"] = color[:7].lower()
            out["hidden"] = color[7:9] == "00"
        if tool == "PEN" and parts.get("p"):
            out["dash"] = True
        if tool == "LABEL":
            out["label"] = True
            out["text"] = parts.get("t", "").strip('"').replace('\\"', '"')
            out["angle"] = _number(parts.get("a"))
            out["size"] = _number(parts.get("s"))
    return out


def _number(value):
    m = re.match(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", value or "", re.I)
    return float(m.group(0)) if m else None


def screen_color(color):
    """AutoCAD dibuja en blanco sobre fondo negro: en QGIS el fondo es blanco, así que los tonos casi blancos van en gris
    oscuro y los muy claros (amarillo, cian) se bajan un poco."""
    if not color:
        return "#4a4a4a"
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    light = 0.299 * r + 0.587 * g + 0.114 * b
    if min(r, g, b) > 215:
        return "#333333"
    if light > 170:
        k = 170.0 / light
        r, g, b = (int(v * k) for v in (r, g, b))
    return "#%02x%02x%02x" % (r, g, b)


def pick_layers(names, wanted):
    """Capas del plano que pidió el usuario → (encontradas, no encontradas). «predios» encuentra «03-PREDIOS»."""
    found, missing = [], []
    for want in wanted:
        w = _key(want)
        hits = [n for n in names if _key(n) == w] or [n for n in names if w and w in _key(n)] or \
               [n for n in names if len(w) > 4 and w.rstrip("s") in _key(n)]
        found += [h for h in hits if h not in found]
        if not hits:
            missing.append(want)
    return found, missing


def _key(name):
    return re.sub(r"[^a-z0-9]+", "", normalize(str(name)))


# ------------------------------------------------------------------ coordenadas
def utm_bbox(zone, south=False):
    """Franja de una zona UTM en grados."""
    west = zone * 6 - 186
    return (west, -80.0, west + 6, 0.0) if south else (west, 0.0, west + 6, 84.0)


def guess_crs(bbox, candidates=(), project=None, scale=1.0):
    """SRC probable de un plano sin SRC: {"crs": authid | None, "why", "local": bool, "utm": bool}.

    bbox: extensión del plano. candidates: [(authid, distancia en km entre el plano leído en ese SRC y las capas del
    proyecto)]; con el proyecto vacío, []. project: SRC del proyecto si es proyectado."""
    x0, y0, x1, y1 = [v * scale for v in bbox]
    near = sorted((d, a) for a, d in candidates if d is not None and d <= 60)
    if near:
        return {"crs": near[0][1], "why": "cae sobre las capas de tu proyecto", "local": False, "utm": False}
    if -180 <= x0 <= x1 <= -25 and -60 <= y0 <= y1 <= 75:
        return {"crs": "EPSG:4326", "why": "las coordenadas son grados", "local": False, "utm": False}
    if 900000 < x0 and x1 < 4200000 and 300000 < y0 and y1 < 2400000:
        return {"crs": "EPSG:6372", "why": "las coordenadas son las de la proyección de INEGI para todo México", "local": False,
                "utm": False}
    utm = 100000 <= x0 and x1 <= 900000 and 50000 <= y0 and y1 <= 10000000
    if utm:
        if project and re.fullmatch(r"EPSG:(?:32[67]\d\d|636[6-9]|637[01]|248\d\d|3197\d|3198\d)", project):
            return {"crs": project, "why": "las coordenadas parecen UTM y ese es el SRC de tu proyecto", "local": False,
                    "utm": True}
        return {"crs": None, "why": "parecen UTM, pero el plano no dice la zona", "local": False, "utm": True}
    return {"crs": None, "why": "coordenadas locales", "local": True, "utm": False}


def unit_scale(units, bbox):
    """Factor a metros cuando el plano está en milímetros, centímetros o pies y sus coordenadas, ya en metros, son
    coordenadas de mapa. Si las coordenadas sin tocar ya son de mapa, 1.0 (muchos planos dicen mal su unidad)."""
    k = TO_METERS.get(units)
    if not k or k == 1.0 or not bbox:
        return 1.0
    good = lambda s: guess_crs(bbox, scale=s)["utm"] or guess_crs(bbox, scale=s)["crs"] is not None  # noqa: E731
    return k if good(k) and not good(1.0) else 1.0


# ------------------------------------------------------------------ lectores de DWG
def find_reader(data_dir=None, extra=()):
    """Programa que convierte DWG a DXF: ("oda" | "libredwg", ruta) o None."""
    own = os.path.join(data_dir, "lector_dwg") if data_dir else None
    for root in [own] + list(extra):
        if root and os.path.isdir(root):
            for base, _dirs, files in os.walk(root):
                for name in ("dwg2dxf.exe", "dwg2dxf"):
                    if name in files:
                        return "libredwg", os.path.join(base, name)
    for base in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        root = os.environ.get(base)
        if root:
            hits = sorted(glob.glob(os.path.join(root, "ODA", "ODAFileConverter*", "ODAFileConverter.exe")))
            if hits:
                return "oda", hits[-1]
    for app in ("/Applications/ODAFileConverter.app/Contents/MacOS/ODAFileConverter",):
        if os.path.exists(app):
            return "oda", app
    for name, kind in (("dwg2dxf", "libredwg"), ("ODAFileConverter", "oda")):
        exe = shutil.which(name)
        if exe:
            return kind, exe
    return None


def convert_command(kind, exe, source, out_dir):
    """(comando, DXF que resulta) para pasar un DWG a DXF."""
    stem = os.path.splitext(os.path.basename(source))[0]
    target = os.path.join(out_dir, stem + ".dxf")
    if kind == "oda":
        return [exe, os.path.dirname(source), out_dir, "ACAD2018", "DXF", "0", "1", os.path.basename(source)], target
    return [exe, "--as", "r2000", "-y", "-o", target, source], target


def pick_reader_asset(releases, bits=None):
    """El ZIP de LibreDWG para Windows más nuevo, primero de las versiones estables:
    {"name", "browser_download_url", "digest", "size"} o None. Sólo sirve con el SHA-256 que publica GitHub."""
    bits = bits or (struct.calcsize("P") * 8)
    for pre in (False, True):
        for rel in releases:
            if bool(rel.get("prerelease")) != pre or rel.get("draft"):
                continue
            for a in rel.get("assets", []):
                if re.search(r"win%d\.zip$" % bits, a.get("name", ""), re.I) and \
                        str(a.get("digest") or "").startswith("sha256:"):
                    return a
    return None


# ------------------------------------------------------------------ mensajes
def help_text(info, name):
    """Qué hacer cuando no hay con qué leerlo."""
    if info["kind"] == "dgn":
        return ("«%s» es un DGN V8 de MicroStation y QGIS sólo lee el V7. Ábrelo en MicroStation y guárdalo como DXF "
                "(o DGN V7); con ArcGIS Pro instalado lo convierto yo." % name)
    return ("«%s» es un DWG de AutoCAD %s y QGIS sólo lee directo los DWG 2000. Puedo leerlo con LibreDWG, un lector libre que se "
            "descarga una sola vez: dime «instala el lector de DWG». También sirve guardarlo como DXF en AutoCAD." % (
                name, info["version"]))


def amount(n, one, many):
    """«1 capa», «3 capas»."""
    return "%d %s" % (n, one if n == 1 else many)


def summary(counts):
    """«10 líneas, 1 bloque, 7 textos»."""
    return ", ".join(amount(counts[k], _ONE[k], KIND_LABELS[k]) for k in KINDS if counts.get(k))
