"""Conecta un servicio de mapas por su dirección y busca en portales de datos abiertos (CKAN)."""
import os
import re
import urllib.request
from urllib.parse import quote

from ..core import services
from ..core.i18n import tr
from .registry import Param, RISK_EDIT, ToolError

LIMIT = 40 * 1024 * 1024
MAX_FILE = 500 * 1024 * 1024
SHOWN = 20


def _get(url, limit=LIMIT, timeout=45):
    """Bytes de una dirección http(s); se detiene si pasa de `limit`."""
    services.check(url)
    req = urllib.request.Request(url, headers={"User-Agent": "Owen-QGIS/2", "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - check() sólo deja http y https
        raw = resp.read(limit + 1)
    if len(raw) > limit:
        raise services.ServiceError("La respuesta pesa más de %d MB. Pide una capa concreta." % (limit // 1048576))
    return raw


def _quoted(text):
    return str(text).replace("'", "%27")


def _layer(kind, url, row, zone):
    from qgis.core import QgsProject, QgsRasterLayer, QgsVectorLayer
    name = row["title"]
    if kind == "wms":
        want = QgsProject.instance().crs().authid()
        crs = next((c for c in (want, "EPSG:3857", "EPSG:4326") if c in row["crs"]), (row["crs"] or ["EPSG:4326"])[0])
        return QgsRasterLayer("crs=%s&format=%s&layers=%s&styles=&url=%s" % (crs, row["format"], quote(row["id"]), quote(url, safe=":/")),
                              name, "wms")
    if kind == "wmts":
        address = services.with_params(url, SERVICE="WMTS", REQUEST="GetCapabilities") if not url.lower().endswith(".xml") else url
        return QgsRasterLayer("crs=%s&format=%s&layers=%s&styles=%s&tileMatrixSet=%s&url=%s" % (
            row["crs"][0], row["format"], quote(row["id"]), quote(row["style"]), quote(row["matrix"]), quote(address, safe=":/")), name, "wms")
    if kind == "wfs":
        crs = (row["crs"] or ["EPSG:4326"])[0]
        return QgsVectorLayer("pagingEnabled='true' restrictToRequestBBOX='1' srsname='%s' typename='%s' url='%s' version='auto'" % (
            crs, _quoted(row["id"]), _quoted(url)), name, "WFS")
    if kind == "ogcapi":
        return QgsVectorLayer("restrictToRequestBBOX='1' srsname='OGC:CRS84' typename='%s' url='%s'" % (_quoted(row["id"]), _quoted(url)),
                              name, "OAPIF")
    if kind == "arcgis":
        address = row["id"]
        if address.lower().endswith("imageserver"):
            return QgsRasterLayer("crs='EPSG:3857' format='PNG32' url='%s'" % _quoted(address), name, "arcgismapserver")
        if row.get("geometry") == "raster":
            server, number = address.rsplit("/", 1)
            return QgsRasterLayer("crs='EPSG:3857' format='PNG32' layer='%s' url='%s'" % (number, _quoted(server)), name, "arcgismapserver")
        return QgsVectorLayer("crs='EPSG:4326' restrictToRequestBBOX='1' url='%s'" % _quoted(address), name, "arcgisfeatureserver")
    if kind == "xyz":
        return QgsRasterLayer("type=xyz&zmin=0&zmax=19&url=%s" % quote(url, safe=":/{}"), name, "wms")
    raise ToolError("No sé abrir ese tipo de servicio.")


def _file(url, name):
    """Un archivo suelto: los que se leen por partes se abren en línea y los demás se bajan a la carpeta de descargas."""
    from qgis.core import QgsRasterLayer, QgsVectorLayer
    from .source_tools import _in_thread
    path = url.split("?")[0].lower()
    if path.endswith((".tif", ".tiff")):
        return [QgsRasterLayer("/vsicurl/" + url, name)], ""
    from .world_tools import _folder
    folder = _folder("servicios")
    file = re.sub(r"[^\w.\-]+", "_", url.split("?")[0].rsplit("/", 1)[-1])[-80:] or "datos.geojson"
    out = str(folder / file)
    i = 2
    while os.path.exists(out):
        out, i = str(folder / ("%d_%s" % (i, file))), i + 1
    raw = _in_thread(lambda: _get(url, MAX_FILE, 120))
    if raw[:200].lstrip()[:1] == b"<" and not path.endswith((".kml", ".kmz")):
        raise ToolError("Esa dirección abre una página web, no un archivo de datos. Copia la dirección del botón de descarga.")
    with open(out, "wb") as fh:
        fh.write(raw)
    source = "/vsizip/" + out if path.endswith(".zip") else out
    from osgeo import gdal
    try:
        ds = gdal.OpenEx(source, gdal.OF_VECTOR)
        subs = [ds.GetLayer(i).GetName() for i in range(ds.GetLayerCount())] if ds else []
        ds = None
    except RuntimeError:
        subs = []
    if not subs:
        raise ToolError("Bajé el archivo, pero QGIS no encontró capas dentro: %s" % out)
    return [QgsVectorLayer("%s|layername=%s" % (source, s), name if len(subs) == 1 else s, "ogr") for s in subs[:SHOWN]], out


def _listing(kind, rows, title, ask):
    out = [title]
    for i, r in enumerate(rows[:SHOWN], 1):
        extra = " · ".join(x for x in (r.get("format"), r.get("period"), r.get("date"), r.get("license")) if x and kind in ("ckan", "stac"))
        out.append("%d. %s%s" % (i, r["title"], " (%s)" % extra if extra else ""))
    if len(rows) > SHOWN:
        out.append(tr("Hay %d más. Escribe parte del nombre para encontrarlas.") % (len(rows) - SHOWN))
    out.append("")
    out.append(tr(ask))
    return "\n".join(out)


def register(qtools):
    reg = qtools.registry

    def _open(kind, url, row):
        from .world_tools import _publish
        where = ""
        if kind == "file":
            layers, where = _file(row["id"], row["title"])
        else:
            layers = [_layer(kind, url, row, None)]
        for lyr in layers:
            if not lyr.isValid():
                why = lyr.error().summary() if hasattr(lyr, "error") else ""
                raise ToolError("El servicio respondió, pero QGIS no pudo abrir «%s». %s" % (row["title"], str(why)[:200]))
        _publish(qtools, layers)
        text = tr("Abrí «%s» (%s).") % (row["title"], tr(services.KIND_NAMES[kind]))
        if where:
            text += " " + tr("Quedó en %s") % os.path.normpath(where)
        elif kind != "file" or not where:
            text += " " + tr("Se ve desde el servidor: necesita Internet. Para guardarla usa «exporta la capa».")
        return {"message": text, "layers": [x.name() for x in layers]}

    def _stac(info, row, zone, start, end):
        from .source_tools import _in_thread
        from .world_zone import resolve
        place = resolve(qtools, zone or "vista")
        found = _in_thread(lambda: services.stac_assets(_get(services.stac_items(info["url"], row["id"], place.box, start, end))))
        if not found:
            raise ToolError("«%s» no tiene imágenes públicas en %s con esas fechas." % (row["title"], place.name))
        rows = [dict(f, id=f["url"]) for f in found]
        services.remember("file", info["url"], rows)
        return {"message": _listing("stac", rows, tr("Imágenes de «%s» en %s:") % (row["title"], place.name),
                                    "Escribe «abre la 1» para verla en el mapa.")}

    @reg.tool("connect_data_service",
              "Conecta un servicio de mapas o un archivo por su dirección (WMS, WMTS, WFS, OGC API, ArcGIS REST, STAC, CKAN, teselas XYZ, "
              "GeoJSON, GPKG, TIF…). Sin layer enumera sus capas; con layer abre esa. En CKAN layer es el texto a buscar; en STAC, la "
              "colección (con zone y fechas).",
              [Param("url", "string", "dirección http(s) del servicio; vacía = el último revisado", required=False, default=""),
               Param("layer", "string", "número de la lista, nombre o parte del título", required=False),
               Param("zone", "string", "zona (sólo STAC)", required=False),
               Param("start", "string", "desde AAAA-MM-DD (sólo STAC)", required=False),
               Param("end", "string", "hasta AAAA-MM-DD (sólo STAC)", required=False)], risk=RISK_EDIT,
              aliases={"direccion": "url", "capa": "layer", "servicio": "url"})
    def connect_data_service(url="", layer=None, zone=None, start=None, end=None):
        from .source_tools import _in_thread
        if not url:
            if not services.LAST["layers"]:
                raise ToolError("Escribe la dirección del servicio, por ejemplo «conecta https://…/wms».")
            info = dict(services.LAST)
        else:
            try:
                info = _in_thread(lambda: services.identify(url, _get))
            except services.ServiceError as exc:
                raise ToolError(str(exc))
        kind = info["kind"]
        if kind == "ckan":
            if not layer:
                return {"message": tr("Es un portal de datos CKAN. Dime qué buscar, por ejemplo «busca hospitales en %s».") % info["url"]}
            return search_open_portal(layer, info["url"])
        rows = info["layers"]
        if not rows:
            raise ToolError("Ese servicio %s no anuncia ninguna capa." % services.KIND_NAMES[kind])
        hits = services.choose(rows, layer or (services.asked_layer(url) if url else None))
        if not hits and layer:
            raise ToolError("No hay ninguna capa «%s» en ese servicio. Pídelo sin nombre para ver la lista." % layer)
        if len(hits) == 1:
            if hits[0].get("open"):
                return connect_data_service(hits[0]["id"])
            if kind == "ckan-file":
                return connect_data_service(hits[0]["id"])
            return _stac(info, hits[0], zone, start, end) if kind == "stac" else _open(kind, info["url"], hits[0])
        rows = hits or rows
        services.remember(kind, info["url"], rows)
        return {"message": _listing(kind, rows, tr("Es un servicio %s con %d capas:") % (tr(services.KIND_NAMES[kind]), len(rows)),
                                    "Escribe «abre la 1» o el nombre de la capa."), "layers_available": [r["id"] for r in rows[:SHOWN]]}

    @reg.tool("search_open_portal",
              "Busca datos geográficos en un portal de datos abiertos CKAN: hdx (ONU), mexico, chile, argentina, peru o la dirección de "
              "otro. Enumera los archivos; después se abre uno por su número.",
              [Param("text", "string", "qué buscar"), Param("portal", "string", "hdx, mexico, chile, argentina, peru o una dirección",
                                                            required=False, default="hdx")], risk="read",
              aliases={"texto": "text", "query": "text"})
    def search_open_portal(text, portal="hdx"):
        from .source_tools import _in_thread
        name, root = services.PORTALS.get(portal, (portal, portal))
        try:
            services.check(root)
            rows = _in_thread(lambda: services.ckan_rows(_get(services.ckan_search(root, text))))
        except services.ServiceError as exc:
            raise ToolError(str(exc))
        if not rows:
            return {"message": tr("%s no tiene archivos geográficos de «%s». Prueba con menos palabras o en inglés.") % (name, text)}
        rows = [dict(r, id=r["url"]) for r in rows]
        services.remember("ckan-file", root, rows)
        return {"message": _listing("ckan", rows, tr("Archivos geográficos de «%s» en %s:") % (text, name),
                                    "Escribe «abre la 1» para verlo en el mapa.")}
