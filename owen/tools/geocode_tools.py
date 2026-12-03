"""Geocodificación con OpenStreetMap (como Geocoding del asistente de ArcGIS Pro): dirección o lugar -> punto,
coordenadas -> dirección, y lugares cercanos por tipo (hospitales, escuelas, gasolineras…).

Usa Nominatim (búsqueda de direcciones) y Overpass (lugares por tipo) respetando su política de uso: identificador
propio y como máximo una consulta por segundo. Necesita Internet; usa la configuración de proxy de QGIS.
"""

import json
import time
from urllib.parse import urlencode

from .registry import Param, ToolError

RISK_READ, RISK_EDIT = "read", "edit"
UA = "Owen-QGIS/2.6 (complemento de QGIS; https://github.com/ChuyMap07)"
NOMINATIM = "https://nominatim.openstreetmap.org"
OVERPASS = "https://overpass-api.de/api/interpreter"
_LAST = [0.0]

# palabra en español -> filtros de OpenStreetMap
CATEGORIES = {
    "hospital": ['["amenity"="hospital"]'], "hospitales": ['["amenity"="hospital"]'],
    "clinica": ['["amenity"="clinic"]', '["amenity"="doctors"]'], "clinicas": ['["amenity"="clinic"]'],
    "farmacia": ['["amenity"="pharmacy"]'], "farmacias": ['["amenity"="pharmacy"]'],
    "escuela": ['["amenity"="school"]'], "escuelas": ['["amenity"="school"]'],
    "universidad": ['["amenity"="university"]'], "universidades": ['["amenity"="university"]'],
    "gasolinera": ['["amenity"="fuel"]'], "gasolineras": ['["amenity"="fuel"]'],
    "banco": ['["amenity"="bank"]'], "bancos": ['["amenity"="bank"]'], "cajero": ['["amenity"="atm"]'],
    "restaurante": ['["amenity"="restaurant"]'], "restaurantes": ['["amenity"="restaurant"]'],
    "cafe": ['["amenity"="cafe"]'], "cafeteria": ['["amenity"="cafe"]'],
    "policia": ['["amenity"="police"]'], "bomberos": ['["amenity"="fire_station"]'],
    "mercado": ['["amenity"="marketplace"]'], "mercados": ['["amenity"="marketplace"]'],
    "supermercado": ['["shop"="supermarket"]'], "supermercados": ['["shop"="supermarket"]'],
    "tienda": ['["shop"="convenience"]'], "tiendas": ['["shop"="convenience"]'],
    "hotel": ['["tourism"="hotel"]'], "hoteles": ['["tourism"="hotel"]'],
    "parque": ['["leisure"="park"]'], "parques": ['["leisure"="park"]'],
    "iglesia": ['["amenity"="place_of_worship"]'], "iglesias": ['["amenity"="place_of_worship"]'],
    "biblioteca": ['["amenity"="library"]'], "museo": ['["tourism"="museum"]'], "museos": ['["tourism"="museum"]'],
    "estacion": ['["railway"="station"]', '["public_transport"="station"]'],
    "metro": ['["station"="subway"]'], "parada": ['["highway"="bus_stop"]'],
    "paradas": ['["highway"="bus_stop"]'], "estacionamiento": ['["amenity"="parking"]'],
    "gimnasio": ['["leisure"="fitness_centre"]'], "cine": ['["amenity"="cinema"]'],
}


def _norm(t):
    from ..core.text import normalize
    return normalize(t or "").strip()


def _wait():
    dt = time.time() - _LAST[0]
    if dt < 1.05:
        time.sleep(1.05 - dt)
    _LAST[0] = time.time()


def _get(url, data=None, timeout=40):
    """Descarga con el gestor de red de QGIS (respeta el proxy); si no se puede, con urllib."""
    _wait()
    try:
        from qgis.core import QgsBlockingNetworkRequest
        from qgis.PyQt.QtCore import QByteArray, QUrl
        from qgis.PyQt.QtNetwork import QNetworkRequest
        req = QNetworkRequest(QUrl(url))
        req.setRawHeader(b"User-Agent", UA.encode())
        req.setRawHeader(b"Accept-Language", b"es")
        br = QgsBlockingNetworkRequest()
        if data is not None:
            req.setHeader(QNetworkRequest.KnownHeaders.ContentTypeHeader if hasattr(QNetworkRequest, "KnownHeaders")
                          else QNetworkRequest.ContentTypeHeader, "application/x-www-form-urlencoded")
            err = br.post(req, QByteArray(data.encode("utf-8")))
        else:
            err = br.get(req)
        if err == 0 or str(err).endswith("NoError"):
            return bytes(br.reply().content()).decode("utf-8")
        raise OSError(br.errorMessage())
    except ImportError:
        pass
    import urllib.request
    if not str(url).lower().startswith("https://"):
        raise OSError("Dirección no permitida: %s" % url)
    r = urllib.request.Request(url, data=data.encode("utf-8") if data else None,
                               headers={"User-Agent": UA, "Accept-Language": "es"})
    with urllib.request.urlopen(r, timeout=timeout) as resp:  # nosec B310 - solo URLs https fijas o validadas
        return resp.read().decode("utf-8")


def parse_nominatim(text):
    out = []
    for r in json.loads(text or "[]"):
        try:
            out.append({"nombre": r.get("display_name", ""), "lat": float(r["lat"]), "lon": float(r["lon"]),
                        "tipo": "%s/%s" % (r.get("category", r.get("class", "")), r.get("type", "")),
                        "importancia": r.get("importance")})
        except (KeyError, TypeError, ValueError):
            continue
    return out


def overpass_query(filters, lat, lon, radius):
    parts = []
    for f in filters:
        for kind in ("node", "way"):
            parts.append('%s%s(around:%d,%.6f,%.6f);' % (kind, f, int(radius), lat, lon))
    return "[out:json][timeout:30];(%s);out center 200;" % "".join(parts)


def parse_overpass(text):
    out = []
    for e in json.loads(text or "{}").get("elements", []):
        lat = e.get("lat") or (e.get("center") or {}).get("lat")
        lon = e.get("lon") or (e.get("center") or {}).get("lon")
        if lat is None or lon is None:
            continue
        tags = e.get("tags") or {}
        addr = " ".join(x for x in (tags.get("addr:street"), tags.get("addr:housenumber")) if x)
        out.append({"nombre": tags.get("name") or "(sin nombre)", "lat": float(lat), "lon": float(lon),
                    "tipo": tags.get("amenity") or tags.get("shop") or tags.get("tourism") or tags.get("leisure")
                    or "", "direccion": addr, "osm_id": "%s/%s" % (e.get("type"), e.get("id"))})
    return out


def register(qtools):
    reg = qtools.registry

    def _canvas_center():
        from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsProject
        canvas = qtools.active_canvas()
        c = canvas.extent().center()
        ct = QgsCoordinateTransform(canvas.mapSettings().destinationCrs(),
                                    QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
        p = ct.transform(c)
        return p.y(), p.x()

    def _points_layer(name, rows, fields):
        from qgis.core import QgsFeature, QgsField, QgsGeometry, QgsPointXY, QgsProject, QgsVectorLayer
        from .workflow_tools import _ftype
        lyr = QgsVectorLayer("Point?crs=EPSG:4326", name, "memory")
        lyr.dataProvider().addAttributes([QgsField(f, _ftype("double" if f in ("lat", "lon", "distancia_m")
                                                             else "string")) for f in fields])
        lyr.updateFields()
        feats = []
        for r in rows:
            f = QgsFeature(lyr.fields())
            f.setAttributes([r.get(k) for k in fields])
            f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(r["lon"], r["lat"])))
            feats.append(f)
        lyr.dataProvider().addFeatures(feats)
        lyr.updateExtents()
        try:                     # atribución que piden OpenStreetMap y Nominatim (ODbL)
            md = lyr.metadata()
            md.setRights(["Datos © colaboradores de OpenStreetMap, licencia ODbL "
                          "(https://www.openstreetmap.org/copyright)"])
            lyr.setMetadata(md)
            lyr.setAttribution("© OpenStreetMap contributors (ODbL)")
            lyr.setAttributionUrl("https://www.openstreetmap.org/copyright")
        except Exception:  # noqa: BLE001 - versiones antiguas de QGIS
            pass
        QgsProject.instance().addMapLayer(lyr)
        qtools.mark_result(lyr)
        lid = lyr.id()
        qtools._push_undo("capa '%s'" % name, lambda: QgsProject.instance().removeMapLayer(lid))
        return lyr

    def _zoom_to(lyr, single=False):
        from qgis.core import QgsCoordinateTransform, QgsProject
        canvas = qtools.active_canvas()
        ct = QgsCoordinateTransform(lyr.crs(), canvas.mapSettings().destinationCrs(), QgsProject.instance())
        ext = ct.transformBoundingBox(lyr.extent())
        if single or ext.width() == 0:
            ext.grow(max(ext.width(), 0) or (300 if not canvas.mapSettings().destinationCrs().isGeographic()
                                             else 0.003))
        else:
            ext.scale(1.15)
        from ..core.glide import gliding
        with gliding(canvas):
            canvas.setExtent(ext)
            canvas.refresh()

    @reg.tool("geocode",
              "Busca una dirección, lugar o código postal en OpenStreetMap (Nominatim) y pone el resultado como "
              "punto en una capa nueva, con zoom. Necesita Internet.",
              [Param("query", "string", "dirección o lugar, p. ej. «Av. Insurgentes Sur 1000, CDMX»"),
               Param("limit", "integer", "cuántos resultados (1-10)", required=False, default=1),
               Param("country", "string", "código de país para acotar (mx)", required=False, default="mx")],
              risk=RISK_EDIT, aliases={"address": "query", "direccion": "query", "lugar": "query", "text": "query",
                                       "pais": "country"})
    def geocode(query, limit=1, country="mx"):
        params = {"q": query, "format": "jsonv2", "limit": max(1, min(int(limit or 1), 10)), "addressdetails": 0}
        if country:
            params["countrycodes"] = country
        try:
            rows = parse_nominatim(_get("%s/search?%s" % (NOMINATIM, urlencode(params))))
        except Exception as exc:  # noqa: BLE001
            raise ToolError("No pude consultar OpenStreetMap (¿hay Internet?): %s" % exc)
        if not rows and country:
            return geocode(query, limit, None)
        if not rows:
            raise ToolError("No encontré «%s». Prueba con calle, número, colonia y municipio." % query)
        lyr = _points_layer("Geocodificación: %s" % query[:40], rows, ["nombre", "tipo", "lat", "lon"])
        _zoom_to(lyr, single=len(rows) == 1)
        best = rows[0]
        return {"message": "Encontré %d resultado(s). El primero: %s (%.6f, %.6f). Los puse en '%s'." % (
            len(rows), best["nombre"], best["lat"], best["lon"], lyr.name()), "results": rows[:10]}

    @reg.tool("reverse_geocode",
              "Dirección o lugar de unas coordenadas (o del centro del mapa si no se dan), con OpenStreetMap. "
              "Necesita Internet.",
              [Param("lat", "number", "latitud", required=False), Param("lon", "number", "longitud", required=False)],
              risk=RISK_READ, aliases={"latitud": "lat", "longitud": "lon", "lng": "lon", "y": "lat", "x": "lon"})
    def reverse_geocode(lat=None, lon=None):
        if lat is None or lon is None:
            lat, lon = _canvas_center()
        try:
            data = json.loads(_get("%s/reverse?%s" % (NOMINATIM, urlencode(
                {"lat": lat, "lon": lon, "format": "jsonv2", "zoom": 18}))))
        except Exception as exc:  # noqa: BLE001
            raise ToolError("No pude consultar OpenStreetMap (¿hay Internet?): %s" % exc)
        if not data or "display_name" not in data:
            raise ToolError("No hay dirección registrada cerca de (%.6f, %.6f)." % (lat, lon))
        return {"message": "En (%.6f, %.6f) está: %s." % (lat, lon, data["display_name"]),
                "address": data["display_name"]}

    @reg.tool("find_nearby",
              "Lugares cercanos de un tipo (hospitales, escuelas, farmacias, gasolineras, bancos, parques…) desde "
              "OpenStreetMap, alrededor de unas coordenadas, una dirección o el centro del mapa. Los pone en una "
              "capa nueva con su distancia. Necesita Internet.",
              [Param("category", "string", "tipo de lugar, p. ej. hospitales"),
               Param("radius_m", "number", "radio de búsqueda en metros", required=False, default=1000),
               Param("near", "string", "dirección o lugar de referencia (si no, el centro del mapa)", required=False),
               Param("lat", "number", "latitud", required=False), Param("lon", "number", "longitud", required=False)],
              risk=RISK_EDIT, aliases={"tipo": "category", "que": "category", "radius": "radius_m", "radio": "radius_m",
                                       "distance": "radius_m", "cerca_de": "near", "address": "near"})
    def find_nearby(category, radius_m=1000, near=None, lat=None, lon=None):
        import math
        key = _norm(category)
        filters = CATEGORIES.get(key) or CATEGORIES.get(key.rstrip("s")) or CATEGORIES.get(key + "s")
        if not filters:
            raise ToolError("No conozco el tipo «%s». Prueba: %s." % (category, ", ".join(sorted(
                k for k in CATEGORIES if k.endswith("s"))[:14])))
        where = "el centro del mapa"
        if near:
            try:
                found = parse_nominatim(_get("%s/search?%s" % (NOMINATIM, urlencode(
                    {"q": near, "format": "jsonv2", "limit": 1}))))
            except Exception as exc:  # noqa: BLE001
                raise ToolError("No pude ubicar «%s»: %s" % (near, exc))
            if not found:
                raise ToolError("No encontré «%s»." % near)
            lat, lon, where = found[0]["lat"], found[0]["lon"], found[0]["nombre"]
        elif lat is None or lon is None:
            lat, lon = _canvas_center()
        else:
            where = "(%.5f, %.5f)" % (lat, lon)
        radius = max(50, min(float(radius_m or 1000), 30000))
        try:
            rows = parse_overpass(_get(OVERPASS, "data=" + _quote(overpass_query(filters, lat, lon, radius))))
        except Exception as exc:  # noqa: BLE001
            raise ToolError("No pude consultar OpenStreetMap (Overpass): %s" % exc)
        if not rows:
            raise ToolError("No hay %s registrados en OpenStreetMap a %g m de %s." % (category, radius, where))
        for r in rows:
            dy = (r["lat"] - lat) * 111320.0
            dx = (r["lon"] - lon) * 111320.0 * math.cos(math.radians(lat))
            r["distancia_m"] = round(math.hypot(dx, dy), 1)
        rows.sort(key=lambda r: r["distancia_m"])
        lyr = _points_layer("%s a %g m" % (category.capitalize(), radius), rows,
                            ["nombre", "tipo", "direccion", "distancia_m", "lat", "lon", "osm_id"])
        _zoom_to(lyr)
        top = "; ".join("%s (%d m)" % (r["nombre"], r["distancia_m"]) for r in rows[:5])
        return {"message": "Encontré %d %s a menos de %g m de %s. Más cercanos: %s. Los puse en '%s'." % (
            len(rows), category, radius, where, top, lyr.name()), "count": len(rows), "nearest": rows[:10]}

    return reg


def _quote(text):
    from urllib.parse import quote
    return quote(text, safe="")
