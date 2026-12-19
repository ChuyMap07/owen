"""Cartografía oficial de otros países: descargar por hoja (como las cartas de INEGI) desde los servicios públicos de
cada institución (WFS de GeoServer o ArcGIS REST), recortando cada tema al área de la hoja.

Python puro (sin QGIS): la red se hace con urllib y se puede simular con `opener` en las pruebas. Escribir el
GeoPackage lo hace tools/country_tools.py con GDAL.

Países (probados desde México en dic-2026):
- Argentina (IGN): WFS https://wms.ign.gob.ar/geoserver/ows, índices ign:cartas_50000/100000/500000 (campo carac,
  p. ej. 3560-34-3).
- Brasil (IBGE): WFS https://geoservicos.ibge.gov.br/geoserver/ows, Base Cartográfica Contínua 1:250 000 (BC250 2025);
  la hoja sale de la nomenclatura sistemática (SF-23-Y-C-IV) sin consultar nada.
- Perú (IGN): ArcGIS REST https://www.idep.gob.pe/geoportal/rest/services/SERVICIOS_IGN, cuadro de empalme 1:100 000
  (campo CODIGO, p. ej. 24-k) y temas 1:100 000.
- Colombia (IGAC): ArcGIS REST https://mapas.igac.gov.co/server/rest/services, cuadrícula de planchas 1:100 000
  (campo PLANCHA, p. ej. 245) en 6 capas por origen. El servidor del IGAC a veces es muy lento.
"""

import json
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Owen-QGIS"
PAGE = 500             # entidades por petición (ArcGIS; las curvas de nivel pesan mucho)
WFS_PAGE = 10000       # WFS: casi siempre cabe una hoja entera en una sola petición
MAX_FEATURES = 60000   # tope por tema y hoja (una hoja 1:100 000 rara vez pasa de 20 000)
MAX_SHEETS = 10
LEEME = "LEEME_Owen.txt"


class CountryError(Exception):
    pass


class Cancelled(Exception):
    pass


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s or "").lower())
    return "".join(ch for ch in s if not unicodedata.combining(ch))


# ----------------------------------------------------------------------------------------------- temas
# temas comunes: clave → (etiqueta en español, palabras que lo nombran en es/en/pt/fr)
THEMES = {
    "curvas": ("Curvas de nivel", ["curva", "curvas", "nivel", "contorno", "contornos", "contour", "contours",
                                   "isohipsa", "isohipsas", "relieve", "courbe", "courbes"]),
    "cotas": ("Puntos acotados", ["cota", "cotas", "acotado", "acotados", "altimetria", "elevacion", "spot",
                                  "heights", "cotado", "cotados", "picos", "pico"]),
    "rios": ("Ríos", ["rio", "rios", "corriente", "corrientes", "arroyo", "arroyos", "drenaje", "drenajes",
                      "hidrografia", "rivers", "river", "streams", "drenagem", "riviere", "rivieres", "cours",
                      "quebrada", "quebradas"]),
    "agua": ("Cuerpos de agua", ["cuerpo", "cuerpos", "lago", "lagos", "laguna", "lagunas", "presa", "presas",
                                 "embalse", "embalses", "cienaga", "cienagas", "lakes", "lake", "reservoir",
                                 "massa", "massas", "lagoa", "lagoas", "represa", "lac", "lacs"]),
    "vias": ("Vías", ["via", "vias", "carretera", "carreteras", "camino", "caminos", "ruta", "rutas", "calle",
                      "calles", "vialidad", "vialidades", "roads", "road", "rodovia", "rodovias", "estrada",
                      "estradas", "route", "routes", "chemin", "chemins", "autopista", "autopistas"]),
    "ferro": ("Vías férreas", ["ferrea", "ferreas", "ferrocarril", "ferrocarriles", "tren", "trenes", "railway",
                               "railroad", "ferrovia", "ferrovias", "ferroviario", "ferroviaria", "chemin de fer"]),
    "localidades": ("Localidades", ["localidad", "localidades", "poblado", "poblados", "ciudad", "ciudades",
                                    "pueblo", "pueblos", "asentamiento", "asentamientos", "urbano", "urbanos",
                                    "cidade", "cidades", "vila", "vilas", "towns", "town", "cities", "settlements",
                                    "localite", "localites", "villes", "casco"]),
    "vegetacion": ("Vegetación", ["vegetacion", "bosque", "bosques", "selva", "selvas", "vegetation", "forest",
                                  "forests", "vegetacao", "floresta", "foret", "forets", "arborea"]),
    "limites": ("Límites", ["limite", "limites", "municipio", "municipios", "departamento", "departamentos",
                            "provincia", "provincias", "division", "boundaries", "boundary", "municipal",
                            "frontera", "fronteras"]),
    "construcciones": ("Construcciones", ["construccion", "construcciones", "edificacion", "edificaciones",
                                          "edificio", "edificios", "buildings", "edificacoes"]),
}
ORDER = ["limites", "vegetacion", "agua", "localidades", "construcciones", "curvas", "rios", "vias", "ferro",
         "cotas"]


def themes_in(text):
    """Temas nombrados en el texto (claves de THEMES), en el orden de THEMES; «todo» = todos."""
    words = set(re.findall(r"[a-z]+", _norm(text)))
    if words & {"todo", "todas", "todos", "all", "everything", "tudo", "toutes", "tout"} and \
            not words & {"cartas", "hojas", "folhas", "planchas", "sheets", "charts", "cartes"}:
        return list(THEMES)
    t = _norm(text)
    out = []
    for k, (_label, ws) in THEMES.items():
        if any((" %s " % w) in (" %s " % " ".join(re.findall(r"[a-z]+", t))) for w in ws):
            out.append(k)
    if "ferro" in out and "vias" in out and not words & {"carretera", "carreteras", "camino", "caminos", "calle",
                                                        "calles", "rodovia", "rodovias", "roads", "ruta", "rutas"}:
        out.remove("vias")           # «vías férreas» no son carreteras
    return out


# ----------------------------------------------------------------------------------------------- países
IGN_AR = "https://wms.ign.gob.ar/geoserver/ows"
IBGE = "https://geoservicos.ibge.gov.br/geoserver/ows"
IGN_PE = "https://www.idep.gob.pe/geoportal/rest/services/SERVICIOS_IGN/"
IGAC = "https://mapas.igac.gov.co/server/rest/services/"


def _wfs(names):
    return [("wfs", n) for n in names]


def _ags(base, ids):
    return [("arcgis", base + "/%d" % i) for i in ids]


COUNTRIES = {
    "ar": {
        "name": "Argentina", "institution": "Instituto Geográfico Nacional", "acronym": "IGN",
        "folder": "IGN_Argentina", "unit": "carta", "words": ["argentina", "argentino", "argentinas", "ign argentina",
                                                               "argentine"],
        "web": "https://www.ign.gob.ar/", "license": "Datos abiertos del IGN (Argentina); cita la fuente.",
        "example": "3560-34-3", "server": IGN_AR,
        "index": {"kind": "wfs", "url": IGN_AR, "field": "carac",
                  "layers": [("ign:cartas_50000", "1:50 000"), ("ign:cartas_100000", "1:100 000"),
                             ("ign:cartas_500000", "1:500 000")]},
        "themes": {
            "rios": _wfs(["ign:lineas_de_aguas_continentales_perenne",
                          "ign:lineas_de_aguas_continentales_intermitentes"]),
            "agua": _wfs(["ign:areas_de_aguas_continentales_perenne", "ign:areas_de_aguas_continentales_intermitente"]),
            "vias": _wfs(["ign:vial_nacional", "ign:vial_provincial", "ign:vial_terciaria"]),
            "ferro": _wfs(["ign:lineas_de_transporte_ferroviario_AN010"]),
            "localidades": _wfs(["ign:localidad_bahra"]),
            "vegetacion": _wfs(["ign:vegetacion_arborea_EC015"]),
            "limites": _wfs(["ign:departamento"]),
        },
    },
    "br": {
        "name": "Brasil", "institution": "Instituto Brasileiro de Geografia e Estatística", "acronym": "IBGE",
        "folder": "IBGE_Brasil", "unit": "folha", "words": ["brasil", "brazil", "brasileño", "brasileña", "brasileiro",
                                                            "brasileira", "bresil", "ibge"],
        "web": "https://www.ibge.gov.br/geociencias/cartas-e-mapas/bases-cartograficas-continuas.html",
        "license": "IBGE, Base Cartográfica Contínua do Brasil 1:250 000 (BC250, 2025); cita a fonte.",
        "example": "SF-23-Y-C-IV", "server": IBGE, "scale": "1:250 000 (BC250 2025)",
        "index": {"kind": "grid"},
        "themes": {
            "rios": _wfs(["CCAR:BC250_2025_hid_trecho_drenagem_l"]),
            "agua": _wfs(["CCAR:BC250_2025_hid_massa_dagua_a"]),
            "vias": _wfs(["CCAR:BC250_2025_rod_trecho_rodoviario_l"]),
            "ferro": _wfs(["CCAR:BC250_2025_fer_trecho_ferroviario_l"]),
            "localidades": _wfs(["CCAR:BC250_2025_lml_cidade_p", "CCAR:BC250_2025_lml_vila_p",
                                 "CCAR:BC250_2025_lml_aglomerado_rural_p",
                                 "CCAR:BC250_2025_lml_area_densamente_edificada_a"]),
            "cotas": _wfs(["CCAR:BC250_2025_rel_ponto_cotado_altimetrico_p", "CCAR:BC250_2025_rel_pico_p"]),
            "limites": _wfs(["CCAR:BC250_2025_lml_municipio_a"]),
        },
    },
    "pe": {
        "name": "Perú", "institution": "Instituto Geográfico Nacional", "acronym": "IGN",
        "folder": "IGN_Peru", "unit": "hoja", "words": ["peru", "peruano", "peruana", "ign peru", "idep", "perou"],
        "web": "https://www.idep.gob.pe/", "license": "IGN del Perú, Carta Nacional 1:100 000 (IDEP); cita la fuente.",
        "example": "24-k", "server": IGN_PE, "scale": "1:100 000",
        "index": {"kind": "arcgis", "field": "CODIGO",
                  "layers": [(IGN_PE + "CEMPALME_PER%C3%9A100K/FeatureServer/0", "1:100 000")]},
        "themes": {
            "rios": _ags(IGN_PE + "HIDROGRAFIA_100K/FeatureServer", [0, 2]),
            "agua": _ags(IGN_PE + "HIDROGRAFIA_100K/FeatureServer", [1]),
            "curvas": _ags(IGN_PE + "FISIOGRAFIA_100K/FeatureServer", [1]),
            "cotas": _ags(IGN_PE + "FISIOGRAFIA_100K/FeatureServer", [0]),
            "vias": _ags(IGN_PE + "TRANSPORTES_Y_COMUNICACIONES_100K/FeatureServer", [0, 1, 2, 3]),
            "ferro": _ags(IGN_PE + "TRANSPORTES_Y_COMUNICACIONES_100K/FeatureServer", [6]),
            "localidades": _ags(IGN_PE + "CULTURAL_100K/FeatureServer", [1]),
            "construcciones": _ags(IGN_PE + "CULTURAL_100K/FeatureServer", [0]),
            "vegetacion": _ags(IGN_PE + "VEGETACION_100K/FeatureServer", [0]),
        },
    },
    "co": {
        "name": "Colombia", "institution": "Instituto Geográfico Agustín Codazzi", "acronym": "IGAC",
        "folder": "IGAC_Colombia", "unit": "plancha", "words": ["colombia", "colombiano", "colombiana", "igac",
                                                                 "codazzi", "colombie"],
        "web": "https://www.colombiaenmapas.gov.co/", "license": "IGAC, cartografía básica (datos abiertos); cita la "
                                                                 "fuente.",
        "example": "245", "server": IGAC, "scale": "1:100 000 y 1:25 000", "slow": True,
        "index": {"kind": "arcgis", "field": "PLANCHA", "quote": True,
                  "layers": [(IGAC + "carto/carto100000grillaanterior/MapServer/%d" % i, "1:100 000")
                             for i in (3, 2, 4, 1, 5, 0)],
                  # cada capa es un origen Gauss (0 insular, 1 oeste-oeste, 2 oeste, 3 central/Bogotá, 4 este,
                  # 5 este-este, a 3° uno de otro); las planchas del borde de una zona se enciman con las de la
                  # vecina, así que en el índice se recortan a la franja de su origen
                  "bands": {"0": None, "1": (-180.0, -78.5775), "2": (-78.5775, -75.5775), "3": (-75.5775, -72.5775),
                            "4": (-72.5775, -69.5775), "5": (-69.5775, 180.0)}},
        "themes": {
            "curvas": [("arcgis", IGAC + "carto/carto100000curvasdenivel/MapServer/0")],
            "vias": [("arcgis", IGAC + "Datos_Fundamentales_Transporte_100k/MapServer/6")],
            "ferro": [("arcgis", IGAC + "Datos_Fundamentales_Transporte_100k/MapServer/5")],
            "rios": _ags(IGAC + "carto/carto25000colombia2017/MapServer", [22, 32]),
            "agua": _ags(IGAC + "carto/carto25000colombia2017/MapServer", [34, 37, 39]),
            "construcciones": _ags(IGAC + "carto/carto25000colombia2017/MapServer", [25]),
            "vegetacion": _ags(IGAC + "carto/carto25000colombia2017/MapServer", [43]),
        },
    },
}
ORDER_COUNTRIES = ["co", "br", "pe", "ar"]


def country_in(text):
    """Clave del país nombrado en el texto ('ar', 'br', 'pe', 'co') o None."""
    words = " %s " % " ".join(re.findall(r"[a-z]+", _norm(text)))
    for key in ORDER_COUNTRIES:
        if any((" %s " % w) in words for w in COUNTRIES[key]["words"]):
            return key
    return None


# ----------------------------------------------------------------------------------------------- claves de hoja
_BR = re.compile(r"\b([NS][A-V])[\s-]?(\d{1,2})(?:[\s-]?([VXYZ])(?:[\s-]?([A-D])(?:[\s-]?(VI|V|IV|III|II|I)"
                 r"(?:[\s-]?([1-4])(?:[\s-]?(NO|NE|SO|SE))?)?)?)?)?\b", re.I)
_PE = re.compile(r"\b(\d{1,2})[\s-]?([a-z])\b", re.I)
_AR = re.compile(r"\b(\d{4}(?:-(?:\d{1,2}|[IVX]{1,4})){0,3})\b")
_CO = re.compile(r"\b(?:plancha|planchas|hoja|hojas|sheet|folha)?\s*(\d{1,3}[A-Z]?)\b", re.I)


def codes_in(country, text):
    """Claves de hoja con la forma de ese país."""
    t = str(text or "")
    if country == "br":
        out = []
        for m in _BR.finditer(t):
            parts = [p for p in m.groups() if p]
            if len(parts) >= 4:                      # al menos 1:250 000 (SF-23-Y-C); 1:1 000 000 es demasiado
                out.append("-".join(p.upper() for p in parts))
        return out
    if country == "pe":
        return ["%d-%s" % (int(a), b.lower()) for a, b in _PE.findall(t) if 1 <= int(a) <= 40]
    if country == "ar":
        return [m for m in _AR.findall(t) if "-" in m]
    if country == "co":
        if not re.search(r"\bplanchas?\b|\bhojas?\b|\bsheets?\b", t, re.I):
            return []
        nums = re.findall(r"\b(\d{1,3}[A-Z]?)\b", t[re.search(r"\bplanchas?\b|\bhojas?\b|\bsheets?\b", t,
                                                                re.I).start():])
        return [n for n in nums if 1 <= int(re.sub(r"\D", "", n) or 0) <= 600]
    return []


def brazil_bbox(code):
    """[minx, miny, maxx, maxy] en grados de una folha de la nomenclatura sistemática (Carta Internacional del Mundo
    al Millonésimo): SF-23 (1:1M, 4°×6°) → V/X/Y/Z (1:500k, 2°×3°) → A-D (1:250k, 1°×1,5°) → I-VI (1:100k,
    30'×30') → 1-4 (1:50k, 15'×15') → NO/NE/SO/SE (1:25k, 7,5'×7,5')."""
    m = _BR.match(code.upper().replace(" ", "-"))
    if not m:
        raise CountryError("«%s» no es una folha de la nomenclatura del IBGE (p. ej. SF-23-Y-C-IV)." % code)
    band, zone, q500, q250, q100, q50, q25 = m.groups()
    row = ord(band[1].upper()) - ord("A")
    if band[0].upper() == "N":
        miny, maxy = row * 4.0, row * 4.0 + 4
    else:
        miny, maxy = -row * 4.0 - 4, -row * 4.0
    zone = int(zone)
    if not 1 <= zone <= 60:
        raise CountryError("El huso %d no existe (van del 1 al 60)." % zone)
    minx = -180.0 + (zone - 1) * 6
    maxx = minx + 6

    def quad(box, key, keys):            # cuadrantes 2×2: NO, NE, SO, SE
        x0, y0, x1, y1 = box
        i = keys.index(key)
        xm, ym = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        return [(x0, ym, xm, y1), (xm, ym, x1, y1), (x0, y0, xm, ym), (xm, y0, x1, ym)][i]
    box = (minx, miny, maxx, maxy)
    if q500:
        box = quad(box, q500.upper(), ["V", "X", "Y", "Z"])
    if q250:
        box = quad(box, q250.upper(), ["A", "B", "C", "D"])
    if q100:                             # 2 filas × 3 columnas: I II III / IV V VI
        x0, y0, x1, y1 = box
        i = ["I", "II", "III", "IV", "V", "VI"].index(q100.upper())
        w, h = (x1 - x0) / 3.0, (y1 - y0) / 2.0
        c, r = i % 3, i // 3
        box = (x0 + c * w, y1 - (r + 1) * h, x0 + (c + 1) * w, y1 - r * h)
    if q50:
        box = quad(box, q50, ["1", "2", "3", "4"])
    if q25:
        box = quad(box, q25.upper(), ["NO", "NE", "SO", "SE"])
    return [round(v, 6) for v in box]


def brazil_scale(code):
    n = len(code.split("-"))
    return {4: "1:250 000", 5: "1:100 000", 6: "1:50 000", 7: "1:25 000"}.get(n, "1:1 000 000")


# ----------------------------------------------------------------------------------------------- red
_CERTS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources", "certs")
_CTX = None


def _ssl_context():
    """Contexto SSL del sistema + los certificados intermedios que algunos servidores no envían (IGAC). La
    verificación sigue completa contra las raíces del sistema."""
    global _CTX
    if _CTX is None:
        import ssl
        ctx = ssl.create_default_context()
        try:
            for name in sorted(os.listdir(_CERTS)):
                if name.endswith(".pem"):
                    ctx.load_verify_locations(cafile=os.path.join(_CERTS, name))
        except (OSError, ssl.SSLError):
            pass
        # En Windows el almacén trae dos «USERTrust RSA» (la raíz y otra firmada por una raíz vieja que ya no está);
        # si OpenSSL toma la segunda, falla aunque la cadena sea válida. Con PARTIAL_CHAIN la cadena puede terminar en
        # cualquier certificado de confianza del almacén (o en el intermedio que trae Owen): se sigue verificando
        # firma, vigencia y nombre del servidor.
        ctx.verify_flags |= getattr(ssl, "VERIFY_X509_PARTIAL_CHAIN", 0)
        _CTX = ctx
    return _CTX


def _get(url, opener=None, timeout=60, tries=3, cancelled=None, budget=None):
    last = None
    for attempt in range(tries):
        if cancelled and cancelled():
            raise Cancelled()
        if budget and time.time() > budget:
            raise CountryError("el servidor (%s) no respondió a tiempo" % urllib.parse.urlparse(url).netloc)
        try:
            if opener:
                return opener(url)
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            deadline = time.time() + timeout * 2      # tope TOTAL: hay servidores que responden a cuentagotas
            if budget:
                deadline = min(deadline, budget)
            # req es una URL https de los servicios oficiales de COUNTRIES
            wait = min(timeout, max(0.1, deadline - time.time()))
            with urllib.request.urlopen(req, timeout=wait, context=_ssl_context()) as r:  # nosec B310
                chunks = []
                while True:
                    if cancelled and cancelled():
                        raise Cancelled()
                    if time.time() > deadline:
                        raise IOError("la respuesta tardó demasiado")
                    chunk = r.read(262144)
                    if not chunk:
                        return b"".join(chunks)
                    chunks.append(chunk)
        except Cancelled:
            raise
        except Exception as exc:  # noqa: BLE001 - se reintenta y se informa al final
            last = exc
            if attempt < tries - 1:
                delay = min(2 ** (attempt + 1), 8)
                if budget and time.time() + delay >= budget:
                    break
                time.sleep(delay)
    raise CountryError("No pude conectar con el servidor (%s): %s" % (urllib.parse.urlparse(url).netloc, last))


def _json(url, **kw):
    raw = _get(url, **kw)
    try:
        data = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    except ValueError:
        raise CountryError("El servidor no respondió con datos (%s)." % urllib.parse.urlparse(url).netloc)
    if isinstance(data, dict) and data.get("error"):
        err = data["error"]
        raise CountryError("El servidor respondió con un error: %s" % (err.get("message") if isinstance(err, dict)
                                                                         else err))
    return data


def _bbox_of(geom):
    pts = []

    def walk(c):
        if c and isinstance(c[0], (int, float)):
            pts.append(c)
        else:
            for x in c:
                walk(x)
    walk(geom["coordinates"])
    return [min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)]


def find_sheet(country, code, opener=None, cancelled=None):
    """{"code", "title", "scale", "bbox", "geometry"} de una hoja; CountryError si no existe."""
    c = COUNTRIES[country]
    idx = c["index"]
    if idx["kind"] == "grid":
        box = brazil_bbox(code)
        geom = {"type": "Polygon", "coordinates": [[[box[0], box[1]], [box[2], box[1]], [box[2], box[3]],
                                                    [box[0], box[3]], [box[0], box[1]]]]}
        return {"code": code.upper(), "title": "Folha %s" % code.upper(), "scale": brazil_scale(code), "bbox": box,
                "geometry": geom}
    for layer, scale in idx["layers"]:
        if idx["kind"] == "wfs":
            q = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": layer,
                 "outputFormat": "application/json", "srsName": "EPSG:4326",
                 "CQL_FILTER": "%s='%s'" % (idx["field"], code.replace("'", ""))}
            data = _json(idx["url"] + "?" + urllib.parse.urlencode(q), opener=opener, cancelled=cancelled)
        else:
            q = {"where": "%s='%s'" % (idx["field"], code.replace("'", "")), "outFields": "*",
                 "returnGeometry": "true", "outSR": 4326, "f": "geojson"}
            data = _json(layer + "/query?" + urllib.parse.urlencode(q), opener=opener, cancelled=cancelled,
                         timeout=90)
        feats = data.get("features") or []
        if feats:
            f = feats[0]
            props = f.get("properties") or {}
            name = props.get("nombre") or props.get("NOMBRE") or props.get("nome") or ""
            return {"code": code, "title": ("%s %s" % (c["unit"].capitalize(), code)) + (" %s" % name if name else ""),
                    "name": name, "scale": scale, "bbox": _bbox_of(f["geometry"]), "geometry": f["geometry"]}
    raise CountryError("No encontré la %s %s de %s en el índice del %s." % (c["unit"], code, c["name"],
                                                                         c["acronym"]))


def _peru_mirror(source):
    kind, url = source
    if kind == "arcgis" and url.startswith((IGN_PE + "CULTURAL_100K/FeatureServer/",
                                            IGN_PE + "VEGETACION_100K/FeatureServer/")):
        return ("arcgis", url.replace("/FeatureServer/", "/MapServer/"))
    return None


def fetch_layer(source, bbox, opener=None, cancelled=None, progress=None, depth=0, budget=None):
    """GeoJSON (dict) con las entidades de una capa que tocan el rectángulo `bbox` (grados, lon/lat). Si el
    servidor no aguanta la petición (error 500, tiempo agotado), parte el rectángulo en 4 y junta los resultados
    sin repetir entidades (hasta 2 niveles: 16 pedazos)."""
    mirror = _peru_mirror(source)
    if mirror and not depth:
        # Reservar tiempo para MapServer antes de agotar el presupuesto del tema.
        deadline = budget or (time.time() + 180)
        midway = time.time() + max(0, deadline - time.time()) / 2
        try:
            return _fetch_layer(source, bbox, opener, cancelled, progress, midway)
        except CountryError:
            try:
                return fetch_layer(mirror, bbox, opener, cancelled, progress, budget=deadline)
            except CountryError as exc:
                raise CountryError("IGN Perú no entregó la capa en FeatureServer ni en MapServer. "
                                   "La descarga está incompleta. Puedes reintentar el tema más tarde. %s" % exc) from exc
    try:
        return _fetch_layer(source, bbox, opener, cancelled, progress, budget)
    except Cancelled:
        raise
    except CountryError:
        if depth >= 2 or (budget and time.time() > budget):
            raise
    x0, y0, x1, y1 = bbox
    xm, ym = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    seen, feats = set(), []
    for part in ((x0, y0, xm, ym), (xm, y0, x1, ym), (x0, ym, xm, y1), (xm, ym, x1, y1)):
        got = fetch_layer(source, part, opener, cancelled, progress, depth + 1, budget)
        for f in got["features"]:
            props = f.get("properties") or {}
            key = props.get("OBJECTID") or props.get("objectid") or props.get("gid") or props.get("id") or f.get("id")
            if key is None:
                key = json.dumps(f.get("geometry"), sort_keys=True)[:400]
            if key in seen:
                continue
            seen.add(key)
            feats.append(f)
    return {"type": "FeatureCollection", "features": feats[:MAX_FEATURES]}


def _fetch_layer(source, bbox, opener=None, cancelled=None, progress=None, budget=None):
    kind, url = source
    feats, offset = [], 0
    while True:
        if cancelled and cancelled():
            raise Cancelled()
        if kind == "wfs":
            # sin «startIndex» en la primera página: algunas capas sin llave primaria no se dejan paginar
            q = {"service": "WFS", "version": "2.0.0", "request": "GetFeature", "typeNames": url,
                 "outputFormat": "application/json", "srsName": "EPSG:4326",
                 "bbox": "%.7f,%.7f,%.7f,%.7f,EPSG:4326" % tuple(bbox), "count": WFS_PAGE}
            if offset:
                q["startIndex"] = offset
            server = IGN_AR if url.startswith("ign:") else IBGE
            try:
                data = _json(server + "?" + urllib.parse.urlencode(q), opener=opener, cancelled=cancelled,
                             budget=budget)
            except CountryError:
                if offset:              # no se deja paginar: se queda con lo que ya bajó
                    break
                raise
        else:
            q = {"geometry": "%.7f,%.7f,%.7f,%.7f" % tuple(bbox), "geometryType": "esriGeometryEnvelope",
                 "inSR": 4326, "spatialRel": "esriSpatialRelIntersects", "outFields": "*", "outSR": 4326,
                 "f": "geojson", "resultOffset": offset, "resultRecordCount": PAGE, "geometryPrecision": 6,
                 "maxAllowableOffset": 0.00003}      # ~3 m: invisible a 1:100 000, aligera mucho las curvas
            data = _json(url + "/query?" + urllib.parse.urlencode(q), opener=opener, cancelled=cancelled, timeout=60,
                         tries=2, budget=budget)
        if not isinstance(data, dict) or not isinstance(data.get("features"), list):
            raise CountryError("La respuesta no contiene una colección de entidades.")
        page = data["features"]
        feats.extend(page)
        if progress:
            progress(len(feats))
        more = len(page) >= (WFS_PAGE if kind == "wfs" else PAGE) or \
            (data.get("properties") or {}).get("exceededTransferLimit") or data.get("exceededTransferLimit")
        if not page or not more or len(feats) >= MAX_FEATURES:
            break
        offset += len(page)
    return {"type": "FeatureCollection", "features": feats[:MAX_FEATURES]}


def sheet_folder(root, country, code):
    safe = re.sub(r"[^\w.-]+", "_", code)
    return os.path.join(root, COUNTRIES[country]["folder"], safe)


def downloaded(root, country=None):
    """Hojas ya descargadas: [{"country", "code", "folder", "gpkg", "layers", "time"}]."""
    out = []
    if not root:
        return out
    for key in ([country] if country else ORDER_COUNTRIES):
        base = os.path.join(root, COUNTRIES[key]["folder"])
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base)):
            folder = os.path.join(base, name)
            meta = os.path.join(folder, "owen_hoja.json")
            if not os.path.isfile(meta):
                continue
            try:
                with open(meta, encoding="utf-8") as fh:
                    info = json.load(fh)
            except (OSError, ValueError):
                continue
            gpkg = os.path.join(folder, info.get("gpkg", ""))
            if os.path.isfile(gpkg):
                out.append({"country": key, "code": info.get("code", name), "folder": folder, "gpkg": gpkg,
                            "layers": info.get("layers", {}), "title": info.get("title", ""),
                            "time": os.path.getmtime(meta)})
    return out


def context_line(items):
    if not items:
        return ""
    parts = ["%s %s" % (COUNTRIES[i["country"]]["name"], i["code"]) for i in items]
    last = max(items, key=lambda i: i.get("time") or 0)
    line = "Hojas descargadas de otros países (usa load_country_layers): %s" % ", ".join(parts[:20])
    if len(items) > 20:
        line += " (+%d)" % (len(items) - 20)
    if len(items) > 1:
        line += "; la más reciente: %s %s" % (COUNTRIES[last["country"]]["name"], last["code"])
    return line


def write_readme(folder, country, sheet, layers):
    c = COUNTRIES[country]
    lines = ["%s — %s (%s)" % (sheet.get("title") or sheet["code"], c["institution"], c["acronym"]),
             "", "Descargado por Owen (complemento de QGIS) el %s." % time.strftime("%Y-%m-%d %H:%M"),
             "Escala: %s" % sheet.get("scale", ""), "Fuente: %s" % c["server"], "Sitio: %s" % c["web"],
             "Uso: %s" % c["license"], "", "Capas (recortadas al área de la hoja):"]
    for key, n in layers.items():
        lines.append("- %s: %d entidades" % (THEMES[key][0], n))
    with open(os.path.join(folder, LEEME), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


# ----------------------------------------------------------------------------------------------- índice de hojas
INDEX_FOLDER = "Indices_paises"
INDEX_BUDGET = 150          # segundos por capa del índice (el IGAC a veces no contesta)
# rectángulo del país (grados) para pedir el índice completo
COUNTRY_BBOX = {"ar": [-74.0, -56.0, -52.5, -21.5], "pe": [-81.5, -18.6, -68.5, 0.1], "co": [-82.5, -4.3, -66.5, 16.5]}   # con San Andrés y Providencia
BR_INDEX = "brasil_folhas_250k.json"      # folhas 1:250 000 que tocan Brasil (Natural Earth 1:10m, dominio público)


def units(country):
    """Plural de la unidad: hojas, cartas, planchas, folhas."""
    return {"hoja": "hojas", "carta": "cartas", "plancha": "planchas", "folha": "folhas"}[COUNTRIES[country]["unit"]]


def index_scales(country):
    """Escalas del índice de ese país, la primera es la que se muestra por omisión."""
    idx = COUNTRIES[country]["index"]
    if idx["kind"] == "grid":
        return ["1:250 000"]
    if country == "ar":
        return ["1:100 000", "1:50 000", "1:500 000"]
    return [idx["layers"][0][1]]


def scale_in(country, text):
    """Escala del índice pedida en el texto («1:50 000», «50k», «50 mil»…) o None."""
    t = re.sub(r"(?<=\d)[\s.,](?=000\b)", "", str(text or "").lower())
    for label in index_scales(country):
        n = re.sub(r"\D", "", label.split(":")[1])
        k = str(int(n) // 1000)
        if re.search(r"\b1\s*:\s*%s\b|\b%s\b|\b%s\s*(?:k|mil)\b" % (n, n, k), t):
            return label
    return None


def _resources():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources")


def brazil_index_codes():
    with open(os.path.join(_resources(), "indices", BR_INDEX), encoding="utf-8") as fh:
        return json.load(fh)["codes"]


def _rect(b):
    return {"type": "Polygon", "coordinates": [[[b[0], b[1]], [b[2], b[1]], [b[2], b[3]], [b[0], b[3]],
                                                [b[0], b[1]]]]}


def _prop(props, *names):
    low = {str(k).lower(): v for k, v in (props or {}).items()}
    for n in names:
        v = low.get(n.lower())
        if v not in (None, ""):
            return v
    return None


def fetch_index(country, scale=None, opener=None, cancelled=None, progress=None):
    """Hojas del índice de un país: [{"code", "name", "scale", "geometry"}] (GeoJSON en grados). Brasil sale de la
    nomenclatura (sin red); los demás se piden al servidor una sola vez y se guardan (ver index_cache)."""
    c = COUNTRIES[country]
    idx = c["index"]
    scale = scale or index_scales(country)[0]
    if idx["kind"] == "grid":
        return [{"code": code, "name": "", "scale": "1:250 000", "geometry": _rect(brazil_bbox(code))}
                for code in brazil_index_codes()]
    layers = [(l, s) for l, s in idx["layers"] if s == scale]
    # Colombia: una capa por origen de coordenadas (central, oeste, este…); juntas cubren el país
    out, seen, missing = [], set(), []
    for layer, sc in layers:
        try:
            coll = fetch_layer((idx["kind"], layer), COUNTRY_BBOX[country], opener=opener, cancelled=cancelled,
                               progress=progress, budget=time.time() + INDEX_BUDGET)
        except CountryError:
            if len(layers) == 1:
                raise
            missing.append(layer)
            continue
        for f in coll.get("features") or []:
            props = f.get("properties") or {}
            code = _prop(props, idx["field"])
            if code in (None, "") or not f.get("geometry"):
                continue
            code = str(code).strip()
            geom = clip_to_band(f["geometry"], (idx.get("bands") or {}).get(layer.rsplit("/", 1)[-1]))
            if not geom:
                continue
            if isinstance(_prop(props, idx["field"]), float) and code.endswith(".0"):
                code = code[:-2]
            if code in seen:
                continue
            seen.add(code)
            out.append({"code": code, "name": str(_prop(props, "nombre", "nome", "name", "NOMBRE_HOJA",
                                                        "NOM_HOJA") or ""),
                        "scale": sc, "geometry": geom})
    if not out:
        raise CountryError("El %s no devolvió su índice de %ss (%s)." % (c["acronym"], c["unit"], scale))
    if missing:
        raise PartialIndex(out, len(missing), len(layers))
    return out


INDEX_VERSION = 2            # súbelo si cambia cómo se arma el índice: los guardados de antes se vuelven a pedir


def _clip_ring_x(ring, xmin, xmax):
    """Recorta un anillo [(x, y)…] a xmin ≤ x ≤ xmax (Sutherland–Hodgman con dos rectas verticales)."""
    def cut(pts, inside, xedge):
        out = []
        n = len(pts)
        for i in range(n):
            p, q = pts[i], pts[(i + 1) % n]
            pin, qin = inside(p[0]), inside(q[0])
            if pin:
                out.append(p)
            if pin != qin and q[0] != p[0]:
                t = (xedge - p[0]) / (q[0] - p[0])
                out.append((xedge, p[1] + t * (q[1] - p[1])))
        return out
    pts = [tuple(c[:2]) for c in ring]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    pts = cut(pts, lambda x: x >= xmin, xmin)
    pts = cut(pts, lambda x: x <= xmax, xmax) if pts else pts
    if len(pts) < 3:
        return None
    return [list(p) for p in pts] + [list(pts[0])]


def clip_to_band(geom, band):
    """Polígono GeoJSON recortado a la franja de longitudes `band` (None = sin recorte)."""
    if not band or not geom:
        return geom
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    out = []
    for poly in polys:
        rings = [_clip_ring_x(r, band[0], band[1]) for r in poly]
        if rings and rings[0]:
            out.append([r for r in rings if r])
    if not out:
        return None
    return {"type": "Polygon", "coordinates": out[0]} if len(out) == 1 else {"type": "MultiPolygon",
                                                                               "coordinates": out}


class PartialIndex(Exception):
    """El servidor dio sólo parte del índice (algunas capas no respondieron): se muestra, pero no se guarda."""

    def __init__(self, items, missing, total):
        Exception.__init__(self, "%d de %d partes del índice no llegaron" % (missing, total))
        self.items, self.missing, self.total = items, missing, total


def index_cache(root, country, scale):
    """Ruta del GeoJSON guardado del índice (en <descargas>/Indices_paises)."""
    tag = re.sub(r"\D", "", scale.split(":")[1])
    return os.path.join(root, INDEX_FOLDER, "%s_%s.geojson" % (COUNTRIES[country]["folder"], tag))


def bundled_index(country, scale):
    """Ruta del índice que viene dentro del complemento (resources/indices/paises), o None."""
    tag = re.sub(r"\D", "", scale.split(":")[1])
    p = os.path.join(_resources(), "indices", "paises", "%s_%s.geojson" % (COUNTRIES[country]["folder"], tag))
    return p if os.path.isfile(p) else None


def _read_items(path, scale):
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
    return data, [{"code": f["properties"]["clave"], "name": f["properties"].get("nombre", ""),
                   "scale": f["properties"].get("escala", scale), "geometry": f["geometry"]}
                  for f in data["features"]]


def load_index(root, country, scale=None, refresh=False, opener=None, cancelled=None, progress=None):
    """Índice: el que viene en el complemento (al instante); si no hay, el guardado en la carpeta de descargas; si
    tampoco (o refresh), el del servidor, que se guarda."""
    scale = scale or index_scales(country)[0]
    path = index_cache(root, country, scale)
    packed = bundled_index(country, scale)
    if not refresh and packed:
        try:
            return _read_items(packed, scale)[1]
        except (OSError, ValueError, KeyError):
            pass
    if not refresh and os.path.isfile(path):
        try:
            data, items = _read_items(path, scale)
            # el de Colombia de antes de 2.27.0 final no recortaba los bordes de zona: se vuelve a pedir
            need = INDEX_VERSION if COUNTRIES[country]["index"].get("bands") else 1
            if data.get("owen_version", 1) < need:
                raise ValueError("índice de una versión anterior")
            return items
        except (OSError, ValueError, KeyError):
            pass
    items = fetch_index(country, scale, opener=opener, cancelled=cancelled, progress=progress)   # PartialIndex sube
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump({"type": "FeatureCollection", "owen_version": INDEX_VERSION, "features": [
            {"type": "Feature", "geometry": i["geometry"],
             "properties": {"clave": i["code"], "nombre": i["name"], "escala": i["scale"]}} for i in items]}, fh)
    return items
