"""Mosaicos públicos y búsqueda de escenas STAC. Sin dependencias de escritorio."""
from datetime import date
import json
import math
import re
import urllib.parse
import urllib.request

STAC = "https://earth-search.aws.element84.com/v1/search"
SOURCES = {"copernicus_dem": "Copernicus DEM GLO-30", "sentinel2": "Sentinel-2 L2A",
           "worldcover": "ESA WorldCover 2021 v200"}
CLASSES = {
    10: ("Árboles", "#006400"), 20: ("Arbustos", "#ffbb22"), 30: ("Pastizal", "#ffff4c"),
    40: ("Cultivos", "#f096ff"), 50: ("Construido", "#fa0000"), 60: ("Suelo desnudo", "#b4b4b4"),
    70: ("Nieve y hielo", "#f0f0f0"), 80: ("Agua permanente", "#0064c8"), 90: ("Humedal", "#0096a0"),
    95: ("Manglar", "#00cf75"), 100: ("Musgos y líquenes", "#fae6a0"),
}


def tiles(source, bbox):
    w, s, e, n = bbox
    if not -180 <= w < e <= 180 or not -80 <= s < n <= 84 or e-w > 6 or n-s > 6:
        raise ValueError("Elige un área local dentro del ámbito UTM.")
    step = {"copernicus_dem": 1, "worldcover": 3}[source]
    for lat in range(math.floor(s/step)*step, math.ceil(n), step):
        for lon in range(math.floor(w/step)*step, math.ceil(e), step):
            y = ("S" if lat < 0 else "N") + "%02d" % abs(lat)
            x = ("W" if lon < 0 else "E") + "%03d" % abs(lon)
            if step == 1:
                tile = "Copernicus_DSM_COG_10_%s_00_%s_00_DEM" % (y, x)
                yield "https://copernicus-dem-30m.s3.amazonaws.com/%s/%s.tif" % (tile, tile)
            else:
                yield ("https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
                       "ESA_WorldCover_10m_2021_v200_%s%s_Map.tif" % (y, x))


def _read(url):
    with urllib.request.urlopen(url, timeout=30) as response:  # nosec B310 - catálogo fijo, parámetros codificados
        return json.loads(response.read(16*1024*1024))


def scene(bbox, start, end=None, max_cloud=20, fetch=None):
    if not start or not 0 <= max_cloud <= 100:
        raise ValueError("Indica fecha inicial y nubosidad de 0 a 100.")
    a, b = date.fromisoformat(start), date.fromisoformat(end or start)
    if b < a:
        raise ValueError("El periodo está invertido.")
    params = {"collections": "sentinel-2-l2a", "bbox": ",".join(map(str, bbox)),
              "datetime": "%sT00:00:00Z/%sT23:59:59Z" % (a, b), "limit": 100,
              "sortby": "+properties.eo:cloud_cover"}
    result = (fetch or _read)(STAC + "?" + urllib.parse.urlencode(params))
    found, days, clouds = [], {}, {}
    for item in result["features"]:
        cloud = item["properties"].get("eo:cloud_cover")
        if cloud is None:
            continue
        day = str(item["properties"].get("datetime") or "")[:10]
        if day:
            clouds.setdefault(day, []).append(cloud)
        if not 0 <= cloud <= max_cloud:
            continue
        box = item["bbox"]
        assets = item["assets"]
        urls = [assets.get(key, {}).get("href", "") for key in ("blue", "green", "red", "nir")]
        if all(re.fullmatch(r"https://sentinel-cogs\.s3\.us-west-2\.amazonaws\.com/"
                            r"sentinel-s2-l2a-cogs/[\w./-]+\.tif", u) and ".." not in u for u in urls):
            if box[0] <= bbox[0] and box[1] <= bbox[1] and box[-2] >= bbox[2] and box[-1] >= bbox[3]:
                found.append((cloud, item["id"], [urls]))
            elif day:
                days.setdefault(day, []).append((cloud, item["id"], urls, box))
    if found:
        return min(found)
    for parts in days.values():          # la zona cae entre dos cuadros: se juntan los del mismo día
        parts.sort()
        if _covered(bbox, [p[3] for p in parts]):
            found.append((sum(p[0] for p in parts) / len(parts), " + ".join(p[1] for p in parts), [p[2] for p in parts]))
    if found:
        return min(found)
    if clouds:
        cloud, day = min((sum(v) / len(v), d) for d, v in clouds.items())
        if cloud > max_cloud:
            raise ValueError("Todas las imágenes de esas fechas tienen más de %d %% de nubes; la más despejada es la del "
                             "%s (%d %%). Amplía las fechas o acepta más nubes." % (max_cloud, day, round(cloud)))
    raise ValueError("No encontré una escena que cubra el rectángulo. Reduce el área o amplía las fechas.")


def _covered(bbox, boxes, n=15):
    w, s, e, t = bbox
    points = [(w + (e-w)*i/(n-1), s + (t-s)*j/(n-1)) for i in range(n) for j in range(n)]
    return all(any(b[0] <= x <= b[-2] and b[1] <= y <= b[-1] for b in boxes) for x, y in points)
