"""Consultas por rectángulo WGS84. La geometría exacta se aplica localmente en QGIS."""
import json
import math
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

from . import open_features

EONET = "https://eonet.gsfc.nasa.gov/api/v3/events"
METAR = "https://aviationweather.gov/api/data/metar"
SOURCES = {"eonet": "NASA · EONET", "metar": "NOAA · METAR", "gbif": "GBIF", "osm": "OpenStreetMap"}
CATEGORIES = {"wildfires": "Incendios", "severeStorms": "Tormentas severas",
              "volcanoes": "Volcanes", "floods": "Inundaciones", "seaLakeIce": "Hielo marino y lacustre",
              "dustHaze": "Polvo y bruma"}
NOTES = {
    "eonet": "NASA EONET · metadatos de eventos, hasta 300 eventos. Revisa las fuentes originales. "
             "https://eonet.gsfc.nasa.gov/docs/v3",
    "metar": "NOAA Aviation Weather Center · hasta 400 informes recientes, sin interpolación. "
             "https://aviationweather.gov/data/api/",
    "gbif": "GBIF.org · hasta 900 observaciones, sin DOI. Cita cada conjunto y revisa la licencia de cada registro. "
            "https://www.gbif.org/occurrence/search",
    "osm": "© colaboradores de OpenStreetMap · ODbL · nodos y vías, sin relaciones multipolígono. "
           "https://www.openstreetmap.org/copyright",
}


def bounds(box):
    if (not isinstance(box, (tuple, list)) or len(box) != 4 or
            not all(type(x) in (int, float) and math.isfinite(x) for x in box)):
        raise ValueError("Indica cuatro coordenadas WGS84 en grados decimales.")
    w, s, e, n = box
    if not (-180 <= w < e <= 180 and -90 <= s < n <= 90 and e-w <= 180):
        raise ValueError("Revisa oeste, sur, este y norte. Divide las zonas que crucen el antimeridiano.")
    return tuple(box)


def _url(base, coords, **params):
    # METAR rechaza coordenadas con ocho decimales. Redondear hacia fuera evita perder bordes.
    rounded = [(math.floor if i < 2 else math.ceil)(v*1e6)/1e6 for i, v in enumerate(coords)] if base == METAR else coords
    return base + "?" + urlencode(dict(params, bbox=",".join("%.6f" % v for v in rounded)), safe=",")


def _eonet(box, category, days, get):
    w, s, e, n = box
    if category and category not in CATEGORIES:
        raise ValueError("Elige una categoría de EONET.")
    if type(days) is not int or not 1 <= days <= 90:
        raise ValueError("Elige entre 1 y 90 días para EONET.")
    params = {"category": category} if category else {}
    # EONET usa esquina superior izquierda e inferior derecha, no el orden de GeoJSON.
    url = _url(EONET, (w, n, e, s), status="all", days=days, limit=300, **params)
    events = json.loads(get(url))["events"]
    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=days-1)).isoformat()
    rows = []
    for event in events:
        props = {"evento": event["id"], "titulo": event["title"], "cierre": event.get("closed"),
                 "categoria": ", ".join(c["id"] for c in event["categories"]),
                 "fuentes": ", ".join(s["id"] for s in event.get("sources", [])),
                 "referencia": event.get("link")}
        # Una trayectoria puede entrar, salir y tener fechas fuera del intervalo pedido.
        for g in event["geometry"]:
            if start <= g["date"][:10] <= today.isoformat() and g["type"] in ("Point", "Polygon"):
                rows.append(("eventos", {"type": g["type"], "coordinates": g["coordinates"]},
                             dict(props, fecha=g["date"], magnitud=g.get("magnitudeValue"),
                                  unidad=g.get("magnitudeUnit"))))
    return rows, "%d/300 eventos antes del recorte. Una entidad por posición y fecha UTC.\n%s" % (len(events), url)


def _metar(box, get):
    w, s, e, n = box
    url = _url(METAR, (s, w, n, e), format="json")
    data = json.loads(get(url) or "[]")  # HTTP 204 cuando no hay informes.
    if not isinstance(data, list):
        raise ValueError("NOAA no devolvió una lista de informes.")
    rows = []
    for obs in data:
        xy = [obs.get("lon"), obs.get("lat")]
        if None in xy:
            continue
        stamp = obs.get("obsTime")
        utc = datetime.fromtimestamp(stamp, timezone.utc).isoformat() if stamp is not None else obs.get("reportTime")
        rows.append(("estaciones", {"type": "Point", "coordinates": xy},
                     {"estacion": obs["icaoId"], "nombre": obs.get("name"), "fecha_utc": utc,
                      "temp_c": obs.get("temp"), "rocio_c": obs.get("dewp"), "viento_kt": obs.get("wspd"),
                      "direccion": str(obs["wdir"]) if obs.get("wdir") is not None else None,
                      "informe": obs.get("rawOb")}))
    return rows, "%d/400 informes antes del recorte.\n%s" % (len(data), url)


def fetch(source, bbox, get, topic="", days=30):
    box = bounds(bbox)
    if source not in SOURCES or not isinstance(topic, str) or len(topic) > 100:
        raise ValueError("Revisa la fuente y el tema.")
    if source == "eonet":
        rows, detail = _eonet(box, topic, days, get)
    elif source == "metar":
        if topic:
            raise ValueError("METAR sólo admite una zona.")
        rows, detail = _metar(box, get)
    elif source == "gbif":
        rows, count = open_features.gbif(box, topic, get)
        detail = "%d coincidencias antes del límite y del recorte." % count
    else:
        rows = list(open_features.osm(box, [topic], get))
        detail = open_features.OSM
    if len(rows) > 20000:
        raise ValueError("Más de 20 000 geometrías. Reduce la zona o el periodo.")
    return rows, "%s\n%s\nWGS84 · %s · %s" % (NOTES[source], detail, box, topic)
