"""Indicadores municipales históricos de la RMGIR. Descarga sólo a petición."""
import json
import math
import re
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

from . import marco

SERVER = "https://rmgir.proyectomesoamerica.org/server/rest/services/RMGIR/"
BASE = SERVER + quote("México_Fenómenos_Hidrometeorológicos") + "/MapServer/"
ITEM = "https://rmgir.proyectomesoamerica.org/portal/home/item.html?id=490e03043c614b05b2cc5d63b72d46da"
TOPICS = {
    "ciclones": (8, "GPCT", "Ciclones tropicales hasta 2015 · CENAPRED 2017"),
    "frio": (12, "CLA_BAJTEM", "Bajas temperaturas"),
    "nevadas": (16, "CLA_NEV", "Nevadas"),
    "granizo": (20, "CLA_GRA", "Granizo"),
    "sequia": (24, "SEQUIA", "Sequía · Escalante Sandoval y otros, 2005"),
}
NOTICE = ("Indicadores históricos por municipio. Los límites y los años varían. "
          "No describen el peligro actual ni identifican predios afectados.")


def raw_bytes(url):
    req = Request(url, headers={"User-Agent": "Owen-QGIS/2 (https://github.com/ChuyMap07/owen)"})
    with urlopen(req, timeout=35) as response:  # nosec B310 - URLs propias y parámetros codificados
        raw = response.read(32*1024*1024+1)
    if len(raw) > 32*1024*1024:
        raise ValueError("Respuesta demasiado grande. Reduce la zona.")
    return raw


def read(url):
    return json.loads(raw_bytes(url))


def query(topic, params, get):
    url = BASE+str(TOPICS[topic][0])+"/query?"
    seen = set()
    size = 1000 if params.get("returnGeometry") == "false" else 100
    for _ in range(60):
        p = dict(params, resultOffset=len(seen), resultRecordCount=size, orderByFields="OBJECTID")
        response = get(url+urlencode(p))
        if "error" in response or "features" not in response:
            raise ValueError("La RMGIR rechazó la consulta de "+topic+".")
        features = response["features"]
        for feature in features:
            attr = feature.get("properties") or feature.get("attributes")
            key = str(attr["CVE_ENT"]).zfill(2)+str(attr["CVE_MUN"]).zfill(3)
            if not re.fullmatch("[0-9]{5}", key) or key in seen:
                raise ValueError("La RMGIR devolvió claves repetidas o inválidas.")
            seen.add(key)
            yield key, attr, feature.get("geometry")
        more = response.get("exceededTransferLimit") or (response.get("properties") or {}).get("exceededTransferLimit")
        if not more and len(features) < size:
            return
        if not features:
            raise ValueError("La RMGIR interrumpió la descarga.")
    raise ValueError("Consulta demasiado amplia. Reduce la zona.")


def state_code(value):
    if not value:
        return ""
    if re.fullmatch("[0-9]{1,2}", value) and 1 <= int(value) <= 32:
        return value.zfill(2)
    if marco.plain(value) == "mexico":
        return "15"
    states = [k for k, name, short, synonyms in marco.STATES
              if marco.plain(value) in [marco.plain(v) for v in (name, short, *synonyms)]]
    if len(states) != 1:
        raise ValueError("Indica un estado de México o su clave de dos dígitos.")
    return states[0]


def resolve(municipality, state, get):
    """Elegir la clave exacta sin enviar nombres libres en las expresiones del servidor."""
    cve = state_code(state)
    if municipality:
        name = municipality.strip()
        if re.fullmatch("[0-9]{5}", name):
            if cve and not name.startswith(cve):
                raise ValueError("La clave municipal no corresponde al estado.")
            return name
        if not name or len(name) > 100:
            raise ValueError("Usa el nombre del municipio o su clave de cinco dígitos.")
        params = dict(where="CVE_ENT='%s'" % cve if cve else "1=1", f="json",
                      outFields="OBJECTID,CVE_ENT,CVE_MUN,NOM_MUN", returnGeometry="false")
        matches = [key for key, attr, _ in query("ciclones", params, get)
                   if marco.plain(attr["NOM_MUN"]) == marco.plain(name)]
        if len(matches) != 1:
            raise ValueError("Hay varios municipios con ese nombre. Usa la clave de cinco dígitos entre %s."
                             % ", ".join(matches[:15]) if matches else
                             "No encontré ese nombre municipal en el índice histórico. Prueba con su clave.")
        return matches[0]
    return cve


def download(topics, municipality=None, state=None, bbox=None, get=None):
    if not topics or not all(isinstance(t, str) and t in TOPICS for t in topics):
        raise ValueError("Elige ciclones, frío, nevadas, granizo o sequía.")
    if bool(bbox) == bool(municipality or state) or (municipality and not municipality.strip()):
        raise ValueError("Indica municipio, estado o una sola capa de área.")
    get = get or read
    code = resolve(municipality, state, get)
    if not bbox and not code:
        raise ValueError('Falta identificar la zona.')
    params = dict(where="1=1", f="geojson", outSR=4326, returnGeometry="true")
    if bbox:
        if len(bbox) != 4 or not all(map(math.isfinite, bbox)):
            raise ValueError("Revisa la extensión del área.")
        params.update(geometry=",".join(map(str, bbox)), geometryType="esriGeometryEnvelope",
                      spatialRel="esriSpatialRelIntersects", inSR=4326)
    else:
        params.update(where="CVE_ENT='%s'" % code[:2])
        if len(code) == 5:
            params["where"] += " AND CVE_MUN='%s'" % code[2:]
    features = []
    for topic in dict.fromkeys(topics):
        number, field, title = TOPICS[topic]
        params["outFields"] = "OBJECTID,CVE_ENT,CVE_MUN,NOM_MUN,"+field
        count = 0
        for key, attrs, geom in query(topic, params, get):
            if not key.startswith(code) or not geom or geom.get("type") not in ("Polygon", "MultiPolygon"):
                raise ValueError("El servicio devolvió un municipio o una geometría inesperada.")
            props = dict(cvegeo=key, municipio=attrs["NOM_MUN"], indicador=title, grado=attrs[field],
                         fuente=BASE+str(number))
            features.append((topic, geom, props))
            count += 1
        if not count:
            raise ValueError("Sin cobertura de %s para esta zona. No se puede deducir peligro cero." % topic)
    return features
