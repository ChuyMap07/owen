"""Datos mundiales que se bajan sin cuenta: direcciones, clases y cuentas (puro, sin QGIS ni GDAL).

Todos son archivos públicos que el servidor deja leer por partes, así que sólo viaja la zona pedida:
- Overture Maps (PMTiles, edición mensual): edificios, lugares, calles, agua, uso del suelo y límites.
- Cobertura anual de Impact Observatory/Esri, cambio forestal de Maryland, agua superficial del JRC, luz nocturna VIIRS y
  población en cuadrícula de Meta/CIESIN.
La edición o el año más reciente se pregunta al servidor: no hay fechas fijas.
"""
from datetime import date
import math
import re
import urllib.error
import urllib.parse
import urllib.request

UA = "Owen-QGIS/2"
OVERTURE = "https://overturemaps-extras-us-west-2.s3.amazonaws.com/"
LULC = "https://io-10m-annual-lulc.s3.us-west-2.amazonaws.com/%s_%d.tif"
FOREST = "https://storage.googleapis.com/earthenginepartners-hansen/"
WATER = "https://storage.googleapis.com/global-surface-water/downloads2021/occurrence/occurrence_%s_%sv1_4_2021.tif"
PEOPLE = "https://dataforgood-fb-data.s3.amazonaws.com/hrsl-cogs/hrsl_general/hrsl_general-latest.vrt"
LIGHTS = "https://globalnightlight.s3.amazonaws.com/"

# clave → (nombre de la capa, tema de Overture, capa del archivo)
VECTORS = {
    "edificios": ("Edificios", "buildings", "building"),
    "lugares": ("Lugares", "places", "place"),
    "calles": ("Calles", "transportation", "segment"),
    "agua": ("Ríos y cuerpos de agua", "base", "water"),
    "uso_suelo": ("Uso del suelo (Overture)", "base", "land_use"),
    "limites": ("Límites", "divisions", "division_area"),
}
RASTERS = {
    "cobertura": "Cobertura del suelo", "bosque": "Pérdida de arbolado", "agua_superficial": "Agua superficial",
    "luz_nocturna": "Luz nocturna", "poblacion_malla": "Población estimada",
}
CREDITS = {
    "edificios": "© OpenStreetMap contributors, Overture Maps Foundation · ODbL",
    "lugares": "Overture Maps Foundation · CDLA Permissive 2.0, Apache 2.0 y CC0",
    "cobertura": "Impact Observatory, Microsoft y Esri · CC BY 4.0",
    "bosque": "Hansen/UMD/Google/USGS/NASA · CC BY 4.0",
    "agua_superficial": "Source: EC JRC/Google",
    "luz_nocturna": "VIIRS DNB · Earth Observation Group y Banco Mundial (Light Every Night)",
    "poblacion_malla": "Meta y CIESIN, High Resolution Settlement Layer · CC BY 4.0",
}
for _k in ("calles", "agua", "uso_suelo", "limites"):
    CREDITS[_k] = CREDITS["edificios"]

LAND = {1: ("Agua", "#419bdf"), 2: ("Árboles", "#397d49"), 4: ("Vegetación inundada", "#7a87c6"), 5: ("Cultivos", "#e49635"),
        7: ("Construido", "#c4281b"), 8: ("Suelo desnudo", "#a59b8f"), 9: ("Nieve y hielo", "#a8ebff"),
        10: ("Nubes", "#b9b9b9"), 11: ("Pastizal y matorral", "#e3e2c3")}
CHANGES = {1: ("Se construyó", "#c4281b"), 2: ("Perdió árboles", "#e08a1e"), 3: ("Ganó árboles", "#2f8f4e"),
           4: ("Otro cambio", "#9aa3b5")}

# nivel de límites → subtipos de Overture, acercamiento mínimo donde ya aparecen
LEVELS = {"pais": (("country", "dependency"), 5), "estados": (("region",), 6), "municipios": (("county", "localadmin"), 8),
          "localidades": (("locality", "borough"), 10), "colonias": (("neighborhood", "macrohood", "microhood"), 10)}
LEVEL_NAMES = {"pais": "País", "estados": "Estados", "municipios": "Municipios", "localidades": "Localidades",
               "colonias": "Colonias"}
_LEVEL_WORDS = (
    ("colonias", r"colonias?|barrios?|vecindarios?|neighbou?rhoods?|bairros?|quartiers?"),
    ("localidades", r"localidades|ciudades|pueblos|cities|towns|cidades|villes"),
    ("municipios", r"municipios|cantones|condados|comunas|partidos|municipalities|counties|municipalites|communes|concelhos"),
    ("estados", r"estados|departamentos|provincias|regiones|states|provinces|departments|regions|departements|provincias"),
    ("pais", r"pais|paises|country|countries|pays"),
)

# palabra → categorías de Overture (campo basic_category o taxonomy)
PLACES = {
    "farmacias": (r"farmacias?|pharmac(?:y|ies)|drugstores?", ("pharmacy", "drug_store")),
    "hospitales": (r"hospital(?:es|s)?|hospitais|hopita(?:l|ux)", ("hospital",)),
    "clínicas": (r"clinicas?|consultorios?|clinics?|cliniques?", ("clinic", "health_care", "outpatient", "doctor")),
    "escuelas": (r"escuelas?|colegios?|primarias?|secundarias?|schools?|escolas?|ecoles?", ("school", "place_of_learning")),
    "universidades": (r"universidad(?:es)?|universit(?:y|ies|es?)|universidades?", ("college_university", "university")),
    "gasolineras": (r"gasolineras?|gas(?:olina)? stations?|postos? de gasolina|stations? service", ("gas_station",)),
    "bancos": (r"bancos?|banks?|banques?", ("bank",)),
    "hoteles": (r"hotel(?:es|s)?|hoteis", ("hotel", "lodging", "motel")),
    "restaurantes": (r"restaurantes?|restaurants?", ("restaurant", "eatery")),
    "cafeterías": (r"cafeterias?|cafes?|coffee shops?", ("cafe", "coffee")),
    "tiendas": (r"tiendas?|abarrotes|stores?|shops?|lojas?|magasins?", ("store", "shopping")),
    "supermercados": (r"supermercados?|supermarkets?|supermarches?", ("supermarket", "grocery")),
    "iglesias": (r"iglesias?|templos?|church(?:es)?|igrejas?|eglises?", ("place_of_worship", "church")),
    "gimnasios": (r"gimnasios?|gyms?|academias?", ("gym", "fitness")),
    "parques": (r"parques?|parks?|parcs?", ("park",)),
    "museos": (r"museos?|museums?|museus?|musees?", ("museum",)),
}


def fetch(url, timeout=40, limit=4 * 1024 * 1024):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # nosec B310 - direcciones https de este módulo
        return resp.read(limit).decode("utf-8", "replace")


def exists(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA}, method="HEAD")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:  # nosec B310
            return resp.status == 200
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 404):
            return False
        raise


def place_kind(text):
    """«las farmacias» → «farmacias» o None."""
    from .text import normalize
    n = normalize(text or "")
    best = None
    for name, (rx, _cats) in PLACES.items():
        m = re.search(r"\b(?:%s)\b" % rx, n)
        if m and (best is None or len(m[0]) > best[0]):
            best = (len(m[0]), name)
    return best[1] if best else None


def is_place(kind, *categories):
    """¿La categoría del lugar corresponde a `kind`? Compara palabras completas: «park» no es «parking»."""
    words = "_%s_" % "_".join(str(c or "") for c in categories).lower()
    return any("_%s_" % c in words for c in PLACES[kind][1])


def level_in(text):
    from .text import normalize
    n = normalize(text or "")
    return next((k for k, rx in _LEVEL_WORDS if re.search(r"\b(?:%s)\b" % rx, n)), None)


# ------------------------------------------------------------------ cuadrícula de teselas (Overture)
def tile_count(box, zoom):
    w, s, e, n = box

    def y(lat):
        r = math.radians(max(-85.05, min(85.05, lat)))
        return (1 - math.asinh(math.tan(r)) / math.pi) / 2 * 2 ** zoom
    x0, x1 = ((v + 180) / 360 * 2 ** zoom for v in (w, e))
    return (math.floor(x1) - math.floor(x0) + 1) * (math.floor(y(s)) - math.floor(y(n)) + 1)


def best_zoom(box, lowest, most=80, highest=14):
    """El acercamiento más fino que no pasa de `most` teselas, pero nunca menor que `lowest`."""
    z = highest
    while z > lowest and tile_count(box, z) > most:
        z -= 1
    return z


def overture_url(theme, read=fetch):
    """Archivo de la edición más reciente de un tema."""
    text = read(OVERTURE + "?" + urllib.parse.urlencode({"list-type": 2, "prefix": "tiles/", "delimiter": "/"}))
    editions = sorted(re.findall(r"<Prefix>tiles/(\d{4}-\d\d-\d\d\.\d+)/</Prefix>", text))
    if not editions:
        raise ValueError("Overture Maps no respondió con sus ediciones. Inténtalo más tarde.")
    return OVERTURE + "tiles/%s/%s.pmtiles" % (editions[-1], theme), editions[-1].split(".")[0]


# ------------------------------------------------------------------ cuadrantes de los ráster
def _corner(lat, lon):
    return ("%02d%s" % (abs(lat), "N" if lat >= 0 else "S"), "%03d%s" % (abs(lon), "E" if lon >= 0 else "W"))


def quads(box):
    """Cuadrantes de 10° que tocan el rectángulo, por su esquina superior izquierda → [(«30N», «100W»)]."""
    w, s, e, n = box
    out = []
    for top in range(math.floor(s / 10) * 10 + 10, math.ceil(n / 10) * 10 + 1, 10):
        for left in range(math.floor(w / 10) * 10, math.ceil(e / 10) * 10, 10):
            out.append(_corner(top, left))
    return out


def grid_zones(box):
    """Zonas UTM con su banda (14Q, 14R…) que tocan el rectángulo."""
    w, s, e, n = box
    if s < -80 or n > 84:
        raise ValueError("La cobertura por año no llega a los polos.")
    bands = "CDEFGHJKLMNPQRSTUVWX"
    tiny = 1e-9
    rows = range(min(19, math.floor((s + 80) / 8)), min(19, math.floor((n - tiny + 80) / 8)) + 1)
    cols = range(math.floor((w + 180) / 6) + 1, min(60, math.floor((e - tiny + 180) / 6) + 1) + 1)
    return ["%02d%s" % (c, bands[r]) for c in cols for r in rows]


def land_urls(box, year=None, there=exists):
    """(año, [direcciones]) de la cobertura; sin año, el más reciente publicado."""
    zones = grid_zones(box)
    if len(zones) > 6:
        raise ValueError("La zona es demasiado grande para la cobertura de 10 m. Elige un municipio o una cuenca.")
    if year:
        if not 2017 <= year <= date.today().year:
            raise ValueError("La cobertura por año empieza en 2017.")
        years = [year]
    else:
        years = range(date.today().year, 2016, -1)
    for y in years:
        urls = [u for u in (LULC % (z, y) for z in zones) if there(u)]
        if urls:
            return y, urls
    raise ValueError("Todavía no publican la cobertura de %s para esta zona." % (year or "ningún año"))


def forest_urls(box, read=fetch):
    """(último año, [arbolado 2000], [año de pérdida]) de la versión más reciente."""
    text = read(FOREST + "?" + urllib.parse.urlencode({"prefix": "GFC-20", "delimiter": "/"}))
    found = re.findall(r"<Prefix>(GFC-(\d{4})-v([\d.]+))/</Prefix>", text)
    if not found:
        raise ValueError("El servidor del cambio forestal no respondió con sus versiones. Inténtalo más tarde.")
    version, year, _v = max(found, key=lambda f: (int(f[1]), [int(x) for x in f[2].split(".") if x]))
    urls = [[FOREST + "%s/Hansen_%s_%s_%s_%s.tif" % (version, version, band, lat, lon) for lat, lon in quads(box)]
            for band in ("treecover2000", "lossyear")]
    return int(year), urls[0], urls[1]


def water_urls(box):
    return [WATER % (lon, lat) for lat, lon in quads(box)]


def light_url(year=None, month=None, read=fetch):
    """(«2025-06», dirección) del promedio mensual sin nubes; sin mes, el mismo mes que el último publicado."""
    text = read(LIGHTS + "?" + urllib.parse.urlencode({"list-type": 2, "prefix": "composites/", "delimiter": "/"}))
    found = {}
    for sat, ym, run in re.findall(r"<Prefix>composites/(npp|j01)_(\d{6})_(\w+)/</Prefix>", text):
        if ym not in found or sat == "npp":
            found[ym] = (sat, run)
    if not found:
        raise ValueError("El archivo de luz nocturna no respondió con sus fechas. Inténtalo más tarde.")
    last = max(found)
    want = "%04d%02d" % (year or int(last[:4]), month or int(last[4:]))
    if want not in found and not month and year:
        same = [ym for ym in found if ym[:4] == str(year)]
        want = max(same) if same else want
    if want not in found:
        raise ValueError("No hay luz nocturna de %s-%s. El archivo va de %s a %s." % (
            want[:4], want[4:], min(found)[:4], "%s-%s" % (last[:4], last[4:])))
    sat, run = found[want]
    folder = "composites/%s_%s_%s/" % (sat, want, run)
    listing = read(LIGHTS + "?" + urllib.parse.urlencode({"list-type": 2, "prefix": folder}))
    names = re.findall(r"<Key>([\w./-]+avg_rade9\.tif)</Key>", listing)
    names.sort(key=lambda k: "slexcl" not in k)        # sin luz parásita; la corregida es para latitudes altas
    if not names:
        raise ValueError("Falta el archivo de luz nocturna de %s-%s." % (want[:4], want[4:]))
    return "%s-%s" % (want[:4], want[4:]), LIGHTS + names[0]


# ------------------------------------------------------------------ cuentas
def change_code(before, after):
    """Código de CHANGES para un par de clases (0 = igual o sin dato)."""
    if before == after or not before or not after or 10 in (before, after):
        return 0
    return 1 if after == 7 else 2 if before == 2 else 3 if after == 2 else 4


def hectares(counts, pixel):
    return {k: v * pixel * pixel / 10000.0 for k, v in counts.items()}


def number(value):
    """1234567.8 → «1,234,568»; por debajo de 100 conserva un decimal."""
    return "{:,.0f}".format(value) if abs(value) >= 100 else ("%.1f" % value).rstrip("0").rstrip(".")
