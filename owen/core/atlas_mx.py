"""Fuentes independientes para una ficha municipal. Consulta por clave y extensión."""
from datetime import date
import json
import math
from urllib.parse import urlencode
from . import riesgos_mx as mx, ssn

ANRI = mx.SERVER+"M%C3%A9xico_ANRI/MapServer/"
INEGI = "https://gaia.inegi.org.mx/wscatgeo/v2/localidades/"
SIZE = 768
FLOOD = ("ANRI · índice de inundabilidad con periodo de retorno de 100 años. Imagen de referencia sobre "
         "la extensión del mapa. No expresa profundidades ni permite contar viviendas afectadas.")
CAUTION = ("Exploración histórica. No sustituye el atlas oficial, estudios de sitio, alertas ni dictámenes de "
           "Protección Civil. La ausencia de registros no implica ausencia de peligro.")


def square(bbox):
    x, y, u, v = bbox
    radius = max(u-x, v-y)*.53
    if not 0 < radius < 12 or not all(map(math.isfinite, bbox)):
        raise ValueError("Extensión municipal inválida.")
    cx, cy = (x+u)/2, (y+v)/2
    return [cx-radius, cy-radius, cx+radius, cy+radius]


def flood_image(box):
    params = dict(bbox=",".join(map(str, box)), bboxSR=4326, imageSR=4326,
                  size="%d,%d" % (SIZE, SIZE), format="png32", transparent="true",
                  layers="show:2", f="image")
    content = mx.raw_bytes(ANRI+"export?"+urlencode(params))
    if not content.startswith(b"\x89PNG\r\n\x1a\n") or content[16:24] != SIZE.to_bytes(4, "big")*2:
        raise ValueError("El servidor ANRI no entregó una imagen válida.")
    return content


def localities(code):
    payload = mx.read(INEGI+code[:2]+"/"+code[2:])
    source = payload["metadatos"]["Fuente_informacion_estadistica"]
    if not payload.get("datos") or not source:
        raise ValueError("Consulta sin localidades o sin referencia censal.")
    points = []
    seen = set()
    for row in payload["datos"]:
        key = str(row["cvegeo"])
        if not key.startswith(code) or key in seen:
            raise ValueError("La clave de localidad se repite o no corresponde al municipio.")
        seen.add(key)
        try:
            x, y = float(row["longitud"]), float(row["latitud"])
        except (KeyError, TypeError, ValueError):
            continue
        if not (-120 < x < -85 and 14 < y < 34):
            continue
        n = str(row.get("pob_total", "")).strip()
        points.append(("localidades", dict(type="Point", coordinates=[x, y]),
                       dict(cvegeo=key, localidad=row["nomgeo"], poblacion=int(n) if n.isdecimal() else None)))
    if not points:
        raise ValueError("Sin coordenadas utilizables.")
    return points, source, len(seen)-len(points)


def earthquakes(box):
    year = date.today().year
    start, end = "%d-01-01" % (year-5), "%d-12-31" % (year-1)
    url = ssn.usgs_url(start, end, box, min_mag=4).replace("format=csv", "format=geojson")
    raw = mx.raw_bytes(url+"&eventtype=earthquake")
    rows = json.loads(raw)["features"] if raw else []
    if len(rows) >= 20000:
        raise ValueError("Consulta de sismos truncada.")
    points = []
    for row in rows:
        p = row["properties"]
        x, y = row["geometry"]["coordinates"][:2]
        if not math.isfinite(x+y):
            raise ValueError("Coordenadas inválidas.")
        points.append(("sismos", dict(type="Point", coordinates=[x, y]),
                       dict(evento=row["id"], magnitud=p["mag"], tiempo_ms_utc=p["time"])))
    return points, "USGS ComCat · M ≥ 4 · %s a %s · epicentros dentro del límite histórico" % (start, end)


def sources(code, extent, only=False):
    answer = {"errors": [], "box": square(extent)}
    for key, name, fn in [
            ("image", "Inundabilidad ANRI", lambda: flood_image(answer["box"])),
            ("towns", "Localidades INEGI", lambda: localities(code)),
            ("events", "Sismos USGS", lambda: earthquakes(extent))]:
        try:
            answer[key] = fn()
        except (OSError, ValueError, TypeError, KeyError, IndexError):
            answer["errors"].append(name+" sin datos verificables. Vuelve a intentar la consulta.")
        if only:
            break
    return answer
