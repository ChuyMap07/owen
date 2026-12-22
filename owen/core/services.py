"""Reconoce un servicio de mapas por su dirección y enumera sus capas (puro, sin QGIS).

Tipos: WMS, WMTS, WFS, OGC API (Features), ArcGIS REST, STAC, CKAN, teselas XYZ y archivos que se abren directo. Se pregunta al
servidor con su propio formato de descripción; nada se adivina por el nombre del sitio salvo el orden en que se prueba.
"""
import json
import re
import time
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from xml.etree import ElementTree  # nosec B405 - se rechaza todo XML con DOCTYPE o entidades antes de leerlo

from .text import normalize

URL = re.compile(r"https?://[^\s\"'«»<>]+", re.I)
FILES = re.compile(r"\.(?:geojson|json|gpkg|kml|kmz|fgb|csv|zip|tiff?|pmtiles)$", re.I)
GEO_FORMATS = {"geojson", "gpkg", "geopackage", "shp", "shapefile", "zipped shapefile", "kml", "kmz", "geotiff", "tif", "tiff", "wms", "wfs",
               "esri rest", "arcgis geoservices rest api", "fgb", "csv", "ogc wms", "ogc wfs"}
# Portales CKAN conocidos por su nombre
PORTALS = {
    "hdx": ("HDX, datos humanitarios de la ONU", "https://data.humdata.org/"),
    "mexico": ("datos.gob.mx", "https://www.datos.gob.mx/"),
    "chile": ("datos.gob.cl", "https://datos.gob.cl/"),
    "argentina": ("datos.gob.ar", "https://datos.gob.ar/"),
    "peru": ("datosabiertos.gob.pe", "https://www.datosabiertos.gob.pe/"),
}
KIND_NAMES = {"wms": "WMS", "wmts": "WMTS", "wfs": "WFS", "ogcapi": "OGC API", "arcgis": "ArcGIS REST", "stac": "STAC", "ckan": "CKAN",
              "xyz": "teselas XYZ", "file": "archivo"}
_OGC = {"service", "request", "version", "layers", "layer", "styles", "typename", "typenames", "bbox", "width", "height", "format", "crs",
        "srs", "outputformat", "transparent", "acceptversions"}


LAST = {"url": "", "kind": "", "layers": [], "at": 0}      # última lista enseñada, para «abre la 3»


def remember(kind, url, rows):
    LAST.update(kind=kind, url=url, layers=rows, at=time.monotonic())


class ServiceError(ValueError):
    """La dirección no sirve; el mensaje dice por qué y qué hacer."""


def find_url(text):
    m = URL.search(text or "")
    return m[0].rstrip(".,;)") if m else None


def check(url):
    """Sólo http(s), sin usuario ni contraseña dentro de la dirección."""
    u = urlsplit(url.strip())
    if u.scheme.lower() not in ("http", "https") or not u.hostname:
        raise ServiceError("Escribe la dirección completa, con http:// o https://.")
    if u.username or u.password:
        raise ServiceError("La dirección lleva un usuario o una contraseña. Quítalos: ese servicio se conecta desde Capa › Añadir capa, "
                           "donde QGIS guarda la contraseña de forma segura.")
    return url.strip()


def base(url):
    """La dirección sin los parámetros OGC (conserva los propios del servicio, como `map=`)."""
    u = urlsplit(url)
    rest = [(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if k.lower() not in _OGC]
    return urlunsplit((u.scheme, u.netloc, u.path, urlencode(rest), ""))


def with_params(url, **params):
    b = base(url)
    return b + ("&" if urlsplit(b).query else "?") + urlencode(params)


def asked_layer(url):
    """La capa que ya venía escrita en la dirección (`layers=…` o `typeName=…`)."""
    q = {k.lower(): v for k, v in parse_qsl(urlsplit(url).query)}
    return q.get("layers") or q.get("layer") or q.get("typename") or q.get("typenames")


def ckan_root(url):
    """Inicio del portal: algunos viven en una carpeta («https://sitio.org/datos/»)."""
    return re.sub(r"/(?:api/3|(?:[a-z]{2}(?:_[A-Z]{2})?/)?dataset)(?:/.*)?$", "", url.split("?")[0].split("#")[0]).rstrip("/") + "/"


def candidates(url):
    """[(tipo, dirección que hay que leer)] en el orden en que conviene probar."""
    low, u = url.lower(), urlsplit(url)
    if re.search(r"\{-?[xyz]\}", low) or "%7bz%7d" in low:
        return [("xyz", "")]
    ogc = [("wms", with_params(url, SERVICE="WMS", REQUEST="GetCapabilities")),
           ("wfs", with_params(url, SERVICE="WFS", REQUEST="GetCapabilities"))]
    m = re.search(r"/rest/services(?:/|$|\?)", low)
    if m or re.search(r"/(?:mapserver|featureserver|imageserver)(?:/\d+)?/?$", u.path.lower()):
        return [("arcgis", with_params(url, f="json"))]
    service = dict((k.lower(), v.lower()) for k, v in parse_qsl(u.query)).get("service")
    if service in ("wms", "wfs", "wmts"):
        return [(service, with_params(url, SERVICE=service.upper(), REQUEST="GetCapabilities"))]
    if "wmts" in low:
        return [("wmts", url if low.endswith(".xml") else with_params(url, SERVICE="WMTS", REQUEST="GetCapabilities"))] + ogc
    if "/api/3" in low or re.search(r"/dataset(?:/|$)", u.path.lower()):
        return [("ckan", ckan_root(url) + "api/3/action/package_search?rows=0")]
    if "stac" in low or u.path.lower().endswith(("catalog.json", "collection.json")):
        return [("stac", url)]
    if FILES.search(u.path):
        return [("file", "")]
    if re.search(r"/(?:collections|ogcapi|features)(?:/|$)", u.path.lower()):
        return [("ogcapi", url)]
    if "wfs" in low:
        ogc.reverse()
    return ogc + [("wmts", with_params(url, SERVICE="WMTS", REQUEST="GetCapabilities")), ("json", url),
                  ("ckan", ckan_root(url) + "api/3/action/package_search?rows=0")]


def _tag(el):
    return el.tag.rsplit("}", 1)[-1]


def _child(el, name):
    return next((c for c in el if _tag(c) == name), None)


def _text(el, name):
    c = _child(el, name)
    return (c.text or "").strip() if c is not None else ""


def _xml(raw):
    head = raw[:4096]
    if b"<!ENTITY" in raw or (b"<!DOCTYPE" in head and b"WMT_MS_Capabilities" not in head):
        raise ServiceError("El servidor respondió con un XML que no es seguro abrir.")
    raw = re.sub(rb"<!DOCTYPE[^>\[]*(?:\[[^\]]*\])?\s*>", b"", raw, count=1)
    try:
        return ElementTree.fromstring(raw)  # nosec B314
    except ElementTree.ParseError:
        return None


def _wms(root):
    version = root.get("version") or "1.3.0"
    formats, out = [], []
    for el in root.iter():
        if _tag(el) == "GetMap":
            formats = [(c.text or "").strip() for c in el if _tag(c) == "Format"]

    def walk(layer, crs, group):
        crs = crs + [c.strip() for x in layer if _tag(x) in ("CRS", "SRS") for c in (x.text or "").split()]
        name, title = _text(layer, "Name"), _text(layer, "Title")
        children = [c for c in layer if _tag(c) == "Layer"]
        if name:
            out.append({"id": name, "title": title or name, "group": group, "crs": list(dict.fromkeys(crs)), "version": version,
                        "format": next((f for f in ("image/png", "image/png8", "image/jpeg") if f in formats), formats[0] if formats else "image/png")})
        for c in children:
            walk(c, crs, title or group)
    for cap in (c for c in root if _tag(c) == "Capability"):
        for lyr in (c for c in cap if _tag(c) == "Layer"):
            walk(lyr, [], "")
    return out


def _wfs(root):
    out = []
    for el in root.iter():
        if _tag(el) == "FeatureType":
            crs = _text(el, "DefaultCRS") or _text(el, "DefaultSRS") or _text(el, "SRS")
            m = re.search(r"(\d{4,6})$", crs)
            out.append({"id": _text(el, "Name"), "title": _text(el, "Title") or _text(el, "Name"), "crs": ["EPSG:" + m[1]] if m else []})
    return out


def _wmts(root):
    crs = {}
    contents = next((c for c in root if _tag(c) == "Contents"), None)
    if contents is None:
        return []
    for tms in (c for c in contents if _tag(c) == "TileMatrixSet"):
        m = re.search(r"(\d{4,6})$", _text(tms, "SupportedCRS"))
        crs[_text(tms, "Identifier")] = "EPSG:%s" % ({"900913": "3857"}.get(m[1], m[1])) if m else "EPSG:3857"
    out = []
    for lyr in (c for c in contents if _tag(c) == "Layer"):
        sets = [_text(c, "TileMatrixSet") for c in lyr if _tag(c) == "TileMatrixSetLink"]
        best = next((s for s in sets if crs.get(s) == "EPSG:3857"), sets[0] if sets else "")
        style = next((_text(s, "Identifier") for s in lyr if _tag(s) == "Style" and s.get("isDefault") == "true"), "")
        style = style or next((_text(s, "Identifier") for s in lyr if _tag(s) == "Style"), "")
        formats = [(c.text or "").strip() for c in lyr if _tag(c) == "Format"]
        out.append({"id": _text(lyr, "Identifier"), "title": _text(lyr, "Title") or _text(lyr, "Identifier"), "matrix": best, "style": style,
                    "crs": [crs.get(best, "EPSG:3857")], "format": "image/png" if "image/png" in formats else (formats or ["image/png"])[0]})
    return out


def _arcgis(obj, url):
    if not isinstance(obj, dict) or obj.get("error"):
        err = obj.get("error") if isinstance(obj, dict) else None
        if err and err.get("code") in (498, 499):
            raise ServiceError("Ese servicio de ArcGIS pide iniciar sesión. Conéctalo desde Capa › Añadir capa, donde QGIS guarda la "
                               "contraseña de forma segura.")
        return None
    root = base(url).split("?")[0].rstrip("/")
    if "services" in obj and "folders" in obj:                  # carpeta del servidor
        top = root[:root.lower().index("/rest/services") + len("/rest/services")]
        rows = [{"id": "%s/%s/%s" % (top, s["name"], s["type"]), "title": "%s (%s)" % (s["name"], s["type"]), "open": True}
                for s in obj["services"] if s.get("type") in ("MapServer", "FeatureServer", "ImageServer")]
        return rows + [{"id": "%s/%s" % (root, f), "title": tr_folder(f), "open": True} for f in obj["folders"]]
    if root.lower().endswith("imageserver"):
        return [{"id": root, "title": obj.get("name") or "Imagen", "geometry": "raster"}]
    if "layers" in obj:
        rows = [{"id": "%s/%s" % (root, x["id"]), "title": x.get("name", str(x["id"])),
                 "geometry": "" if x.get("subLayerIds") else x.get("geometryType") or "raster" if x.get("type") == "Raster Layer"
                 else x.get("geometryType") or "vector"} for x in obj["layers"] if not x.get("subLayerIds")]
        return rows
    if obj.get("type") in ("Feature Layer", "Raster Layer", "Table"):
        return [{"id": root, "title": obj.get("name", root), "geometry": "raster" if obj["type"] == "Raster Layer" else
                 obj.get("geometryType") or "vector"}]
    return None


def tr_folder(name):
    from .i18n import tr
    return tr("Carpeta %s") % name


def _links(obj, rel):
    return next((x.get("href") for x in obj.get("links") or [] if x.get("rel") == rel), None)


def _json_kind(obj, url):
    """(tipo, capas) de una respuesta JSON: STAC u OGC API; None si no es ninguna."""
    if not isinstance(obj, dict):
        return None
    conforms = " ".join(obj.get("conformsTo") or [])
    if obj.get("stac_version") or "stacspec" in conforms:
        if obj.get("type") == "Collection":
            return "stac", [{"id": obj["id"], "title": obj.get("title") or obj["id"], "period": _interval(obj)}]
        return "stac", None                                     # hay que leer /collections o los enlaces «child»
    if "collections" in obj:
        rows = [{"id": c["id"], "title": c.get("title") or c["id"], "period": _interval(c)} for c in obj["collections"]
                if c.get("itemType", "feature") == "feature"]
        return ("stac" if any(c.get("stac_version") for c in obj["collections"]) else "ogcapi"), rows
    if _links(obj, "data") or "ogcapi-features" in conforms:
        return "ogcapi", None
    return None


def _interval(c):
    try:
        a, b = c["extent"]["temporal"]["interval"][0]
        return "%s a %s" % ((a or "")[:4] or "?", (b or "")[:4] or "hoy")
    except (KeyError, IndexError, TypeError, ValueError):
        return ""


def _load(raw):
    try:
        return json.loads(raw.decode("utf-8-sig", "replace"))
    except ValueError:
        return None


def parse(kind, raw, url):
    """(tipo, capas o None si hay que leer otra página) a partir de una respuesta; None si no es de ese tipo."""
    if kind in ("wms", "wfs", "wmts"):
        root = _xml(raw)
        if root is None:
            return None
        name = _tag(root)
        if name in ("WMS_Capabilities", "WMT_MS_Capabilities"):
            return "wms", _wms(root)
        if name == "WFS_Capabilities":
            return "wfs", _wfs(root)
        if name == "Capabilities":
            return "wmts", _wmts(root)
        return None
    obj = _load(raw)
    if obj is None:
        return None
    if kind == "arcgis":
        rows = _arcgis(obj, url)
        return ("arcgis", rows) if rows is not None else None
    if kind == "ckan":
        return ("ckan", None) if isinstance(obj, dict) and obj.get("success") else None
    return _json_kind(obj, url)


def identify(url, read):
    """→ {"kind", "url", "layers"}. `read(url)` da los bytes de una dirección. Prueba cada tipo hasta que uno responde bien."""
    url = check(url)
    problems = []
    for kind, address in candidates(url):
        if kind == "xyz":
            return {"kind": "xyz", "url": url, "layers": [{"id": url, "title": urlsplit(url).hostname}]}
        if kind == "file":
            return {"kind": "file", "url": url, "layers": [{"id": url, "title": url.split("?")[0].rsplit("/", 1)[-1]}]}
        try:
            found = parse(kind, read(address), url)
        except ServiceError:
            raise
        except HTTPError as exc:                # contestó, pero no es de este tipo
            if exc.code in (401, 403):
                raise ServiceError("El servidor no dio permiso (error %d). Si pide cuenta, conéctalo desde Capa › Añadir capa." % exc.code)
            if exc.code >= 500:
                problems.append(str(exc))
            continue
        except OSError as exc:
            problems.append(str(exc))
            continue
        if not found:
            continue
        name, layers = found
        clean = url.split("?")[0].rstrip("/")
        if name in ("ogcapi", "stac"):
            clean = re.sub(r"/(?:collections|search|conformance)$", "", re.sub(r"/collections/[^/]+(?:/items)?$", "", clean))
            if layers is None:
                try:
                    more = _json_kind(_load(read(clean + "/collections")) or {}, clean)
                except OSError:
                    more = None
                layers = (more[1] if more else None) or []
                if not layers and name == "stac":
                    raise ServiceError("Es un catálogo STAC de archivos, sin buscador. Dame la dirección de su API o de un archivo .tif.")
        elif name in ("wms", "wfs", "wmts"):
            clean = base(url)
        elif name == "ckan":
            clean = ckan_root(url)
        return {"kind": name, "url": clean, "layers": layers or []}
    if problems and len(problems) == len(candidates(url)):
        raise ServiceError("El servidor no respondió: %s" % problems[0])
    raise ServiceError("No reconozco esa dirección. Acepto WMS, WMTS, WFS, OGC API, ArcGIS REST, STAC, CKAN, teselas {z}/{x}/{y} y archivos "
                       ".geojson, .gpkg, .kml, .tif o .zip.")


def choose(layers, wanted):
    """La capa que pidió la persona: por número de la lista, nombre técnico o parte del título. → [coincidencias]."""
    text = str(wanted or "").strip()
    if not text:
        return layers[:1] if len(layers) == 1 else []
    m = re.fullmatch(r"(?:la |el |capa |numero )*(\d{1,3})", normalize(text))
    if m and not any(x["id"] == text for x in layers):
        i = int(m[1])
        return layers[i - 1:i] if i else []
    exact = [x for x in layers if text in (x["id"], x["title"]) or normalize(text) in (normalize(x["id"]), normalize(x["title"]))]
    if exact:
        return exact[:1]
    words = re.findall(r"\w+", normalize(text))
    return [x for x in layers if all(w in normalize(x["title"] + " " + x["id"]) for w in words)]


# ------------------------------------------------------------------ CKAN y STAC
def ckan_search(root, text):
    return ckan_root(root) + "api/3/action/package_search?" + urlencode({"q": text, "rows": 20})


def ckan_rows(raw):
    """Recursos geográficos de una búsqueda → [{"title", "format", "url", "license", "date"}]."""
    obj = _load(raw)
    if not isinstance(obj, dict) or not obj.get("success"):
        raise ServiceError("El portal no respondió como un catálogo CKAN. Puede haber cambiado de sistema.")
    out = []
    for p in obj["result"]["results"]:
        for r in p.get("resources") or []:
            fmt, url = str(r.get("format") or "").strip(), str(r.get("url") or "")
            if (fmt.lower() in GEO_FORMATS or FILES.search(url.split("?")[0])) and re.match(r"https?://", url, re.I):
                title, name = p.get("title") or p.get("name"), r.get("name") or ""
                out.append({"title": title if not name or normalize(name) in normalize(title) else "%s · %s" % (title, name),
                            "format": fmt or url.rsplit(".", 1)[-1].upper(), "url": url, "license": p.get("license_title") or "",
                            "date": str(r.get("last_modified") or p.get("metadata_modified") or "")[:10]})
    return out


def stac_items(root, collection, box, start=None, end=None):
    params = {"collections": collection, "bbox": ",".join("%.6f" % v for v in box), "limit": 50}
    if start:
        params["datetime"] = "%sT00:00:00Z/%s" % (start, "%sT23:59:59Z" % end if end else "..")
    return root + "/search?" + urlencode(params)


def stac_assets(raw):
    """Imágenes que QGIS puede leer por partes → [{"title", "url", "date", "cloud"}], de la menos nublada y más reciente."""
    obj = _load(raw)
    out = []
    for item in (obj or {}).get("features") or []:
        prop = item.get("properties") or {}
        for key, asset in (item.get("assets") or {}).items():
            kind, href = str(asset.get("type") or "").lower(), str(asset.get("href") or "")
            roles = asset.get("roles") or []
            if "tiff" in kind and re.match(r"https?://", href) and "thumbnail" not in roles and "metadata" not in roles:
                rank = 0 if key in ("visual", "tci", "image") else 1 if "data" in roles else 2
                out.append((prop.get("eo:cloud_cover") or 0, rank, item["id"], key, href, str(prop.get("datetime") or prop.get("start_datetime")
                                                                                              or "")[:10]))
    out.sort(key=lambda r: r[5], reverse=True)
    out.sort(key=lambda r: (r[0], r[1]))
    return [{"title": "%s · %s" % (i, k), "url": h, "date": d, "cloud": c} for c, _r, i, k, h, d in out]
