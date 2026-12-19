"""Consultas acotadas de OpenStreetMap y GBIF. No requieren claves."""
import json
import re
import threading
import time
from urllib.parse import urlencode
from .text import normalize

THEMES = {
    "calles": ("highway", None, r"calles?|vias?|carreteras?|streets?|roads?|ruas?|estradas?|rues?|routes?"),
    "edificios": ("building", None, r"edificios?|construcciones|buildings?|predios|batiments?"),
    "escuelas": ("amenity", "school", r"escuelas?|schools?|escolas?|ecoles?"),
    "hospitales": ("amenity", "hospital", r"hospital(?:es|s)?|hospitais|hopita(?:l|ux)"),
    "rios": ("waterway", "river", r"rios?|rivers?|rivieres?|fleuves?"),
}
OSM = "https://overpass-api.de/api/interpreter"
GBIF = "https://api.gbif.org/v1/occurrence/search"
GROUPS = {"aves": "Aves", "birds": "Aves", "mamiferos": "Mammalia", "mammals": "Mammalia",
          "plantas": "Plantae", "plants": "Plantae", "insectos": "Insecta", "insects": "Insecta"}
LOCK = threading.Lock()
_LAST = 0.


def themes(text):
    n = normalize(text)
    return [name for name, (_, _, rx) in THEMES.items() if re.search(r"\b(?:"+rx+r")\b", n)]


def osm(bbox, topics, get):
    global _LAST
    w, s, e, n = bbox
    if e-w > .2 or n-s > .2 or (e-w)*(n-s) > .01 or w >= e or s >= n:
        raise ValueError("Recorta el área de OpenStreetMap a unos 10 × 10 km o menos.")
    if not topics or not all(t in THEMES for t in topics):
        raise ValueError("Elige calles, edificios, escuelas, hospitales o ríos.")
    query = []
    for topic in topics:
        k, val, _ = THEMES[topic]
        kind = "way" if k != "amenity" else "nw"
        test = '"%s"' % k + ('="%s"' % val if val else "")
        for selector in (("node", "way") if kind == "nw" else ("way",)):
            query.append("%s[%s](%.7f,%.7f,%.7f,%.7f);" % (selector, test, s, w, n, e))
    text = "[out:json][timeout:45];(" + "".join(query) + ");out geom;"
    if not LOCK.acquire(blocking=False):
        raise ValueError("Espera a que termine la consulta anterior de Overpass.")
    try:
        time.sleep(max(0., _LAST + 3 - time.monotonic()))
        raw = json.loads(get(OSM, urlencode({"data": text}), timeout=55))
    finally:
        _LAST = time.monotonic()
        LOCK.release()
    if raw.get("remark"):
        raise ValueError("Overpass devolvió una respuesta incompleta. Reduce el área o inténtalo más tarde.")
    for el in raw["elements"]:
        tags = el.get("tags", {})
        topic = next((t for t in topics if THEMES[t][0] in tags and
                      (not THEMES[t][1] or tags[THEMES[t][0]] == THEMES[t][1])), None)
        if not topic:
            continue
        if el["type"] == "node":
            geom = {"type": "Point", "coordinates": [el["lon"], el["lat"]]}
        else:
            coords = [[p["lon"], p["lat"]] for p in el.get("geometry", []) if p]
            if len(coords) < 2:
                continue
            polygon = topic in ("edificios", "hospitales", "escuelas") and coords[0] == coords[-1] and len(coords) >= 4
            geom = {"type": "Polygon" if polygon else "LineString", "coordinates": [coords] if polygon else coords}
        yield topic, geom, {"osm_id": "%s/%s" % (el["type"], el["id"]), "nombre": tags.get("name", ""),
                            "clase": tags.get(THEMES[topic][0], ""), "oneway": tags.get("oneway", "")}


def gbif(bbox, taxon, get, limit=900):
    if not 1 <= limit <= 3000:
        raise ValueError("El límite local por consulta es de 1 a 3000 registros.")
    params = {"hasCoordinate": "true", "hasGeospatialIssue": "false"}
    if bbox:
        w, s, e, n = bbox
        params.update(decimalLatitude="%f,%f" % (s, n), decimalLongitude="%f,%f" % (w, e))
    if taxon:
        params["scientificName"] = GROUPS.get(normalize(taxon), taxon)
    if not (bbox or taxon):
        raise ValueError("Indica el área, una especie o un grupo.")
    records, total = [], 0
    while len(records) < limit:
        params.update(offset=len(records), limit=min(300, limit-len(records)))
        page = json.loads(get(GBIF+"?"+urlencode(params)))
        total = int(page["count"])
        records.extend(page["results"])
        if page.get("endOfRecords") or not page["results"] or len(records) >= total:
            break
    features = []
    for rec in records:
        pt = [rec.get("decimalLongitude"), rec.get("decimalLatitude")]
        if None in pt:
            continue
        props = {k: rec.get(k) for k in ("key", "speciesKey", "species", "scientificName", "eventDate",
                                         "datasetKey", "license", "coordinateUncertaintyInMeters")}
        features.append(("gbif", {"type": "Point", "coordinates": pt}, props))
    return features, total
