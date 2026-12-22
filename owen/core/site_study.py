"""¿Dónde conviene poner un servicio? Lo que se sabe sin QGIS: servicios, municipios, consultas y elección (v13).

`tools/site_study_tools.py` junta la población, los servicios que ya existen y las vías, y ordena los sitios con
`site_rank`. Aquí están las partes puras:

- `SERVICES`: qué cuenta como el mismo servicio en OpenStreetMap y a qué grupo de edad atiende (columna del Censo).
- `find_municipality`: del nombre que dice la persona a la clave de INEGI, sin adivinar si hay varios.
- `overpass_query`/`parse_places`/`parse_roads`: una consulta por tema, para que si una falla la otra se conserve.
- `spread`: de los mejores, los que no compiten entre sí (si no, los cinco primeros suelen ser vecinos).
"""
import json
import math
import re

from .marco import plain

FOLDER = "Estudios_de_sitios"
# El servidor principal se satura (22-dic: 502 seis veces seguidas con Reynosa); el segundo es otra copia pública mundial.
OVERPASS = ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter")
WEIGHTS = (40, 35, 25)                       # población, lejanía del servicio, cercanía a una vía: punto de partida
TRIES, WAIT = 4, (2, 10, 5)                  # reintentos con límite, alternando servidores; después se dice qué faltó
CACHE_DAYS = 14
MAX_SPAN = 0.9                               # grados: más que eso, la ciudad principal del municipio
MAIN_ROADS = ("motorway", "trunk", "primary", "secondary", "tertiary")
LAST = {}                                    # lo que pidió el último estudio: «ahora con más peso a la población»

_HEALTH = {"amenity": ("hospital", "clinic")}
_SCHOOL = {"amenity": ("school",)}
# clave: (nombre, plural, etiquetas de OSM, columna del Censo, quiénes son, palabras en es/en/pt/fr sin acentos)
SERVICES = {
    "clinica": ("clínica", "clínicas y hospitales", _HEALTH, "POBTOT", "habitantes",
                r"clinicas?|centros? de salud|consultorios?|unidad(?:es)? medicas?|(?:health )?clinics?|health cent(?:er|re)s?|"
                r"postos? de saude|cliniques?|cent(?:re|ers?) de sante"),
    "hospital": ("hospital", "hospitales", {"amenity": ("hospital",)}, "POBTOT", "habitantes",
                 r"hospital(?:es|s)?|hospitais|hopita(?:l|ux)"),
    "guarderia": ("guardería", "guarderías y jardines de niños", {"amenity": ("childcare", "kindergarten")}, "P_0A2",
                  "niños de 0 a 2 años", r"guarderias?|estancias? infantil(?:es)?|day ?cares?|nurser(?:y|ies)|creches?"),
    "preescolar": ("preescolar", "jardines de niños", {"amenity": ("kindergarten",)}, "P_3A5", "niños de 3 a 5 años",
                   r"preescolar(?:es)?|jardin(?:es)? de ninos|kinders?|kindergartens?|jardins? de infancia|ecoles? maternelles?"),
    "primaria": ("primaria", "escuelas", _SCHOOL, "P_6A11", "niños de 6 a 11 años",
                 r"(?:escuelas? )?primarias?|(?:primary|elementary) schools?|escolas? primarias?|ecoles? primaires?"),
    "secundaria": ("secundaria", "escuelas", _SCHOOL, "P_12A14", "adolescentes de 12 a 14 años",
                   r"(?:escuelas? )?secundarias?|(?:secondary|middle) schools?|escolas? secundarias?|colleges?"),
    "preparatoria": ("preparatoria", "escuelas", _SCHOOL, "P_15A17", "jóvenes de 15 a 17 años",
                     r"preparatorias?|prepas?|bachilleratos?|high schools?|ensino medio|lycees?"),
    "universidad": ("universidad", "universidades", {"amenity": ("university", "college")}, "P_18A24",
                    "jóvenes de 18 a 24 años", r"universidad(?:es)?|universit(?:y|ies|e|es)|faculdades?|universidades?"),
    "escuela": ("escuela", "escuelas", _SCHOOL, "POB0_14", "niños de 0 a 14 años", r"escuelas?|colegios?|schools?|escolas?|ecoles?"),
    "biblioteca": ("biblioteca", "bibliotecas", {"amenity": ("library",)}, "POBTOT", "habitantes",
                   r"bibliotecas?|librar(?:y|ies)|bibliotheques?"),
    "farmacia": ("farmacia", "farmacias", {"amenity": ("pharmacy",)}, "POBTOT", "habitantes",
                 r"farmacias?|pharmac(?:y|ies|ie)|drugstores?"),
    "mercado": ("mercado", "mercados y supermercados", {"amenity": ("marketplace",), "shop": ("supermarket",)}, "POBTOT",
                "habitantes", r"mercados?|supermercados?|(?:super)?markets?|marches?|supermarches?"),
    "parque": ("parque", "parques", {"leisure": ("park",)}, "POBTOT", "habitantes", r"parques?|parks?|parcs?|areas? verdes?"),
    "deportivo": ("centro deportivo", "centros deportivos y canchas", {"leisure": ("sports_centre", "pitch", "stadium")}, "POB15_64",
                  "habitantes de 15 a 64 años", r"(?:centros? |unidad(?:es)? )?deportiv[oa]s?|canchas?|sports? cent(?:er|re)s?|"
                                                r"quadras?(?: esportivas?)?|centros? esportivos?|(?:centres?|terrains?) (?:sportifs?|de sport)"),
    "bomberos": ("estación de bomberos", "estaciones de bomberos", {"amenity": ("fire_station",)}, "POBTOT", "habitantes",
                 r"(?:estacion(?:es)? de |centrales? de )?bomberos|fire stations?|(?:postos? de |quarteis de )?bombeiros|"
                 r"casernes? de pompiers"),
    "policia": ("estación de policía", "estaciones de policía", {"amenity": ("police",)}, "POBTOT", "habitantes",
                r"(?:estacion(?:es)? de |modulos? de |casetas? de )?policia|police stations?|delegacias?|postes? de police"),
    "adultos_mayores": ("centro para adultos mayores", "asilos y centros sociales",
                        {"amenity": ("nursing_home", "social_facility")}, "P_60YMAS", "personas de 60 años y más",
                        r"(?:casas?|centros?|estancias?) (?:de dia )?(?:para|de) (?:los )?(?:adultos mayores|ancianos|la tercera edad)|asilos?|"
                        r"(?:senior|elderly|day care) cent(?:er|re)s?|nursing homes?|asilos? de idosos|maisons? de retraite"),
    "gasolinera": ("gasolinera", "gasolineras", {"amenity": ("fuel",)}, "POBTOT", "habitantes",
                   r"gasolineras?|(?:gas|petrol|fuel) stations?|postos? de gasolina|stations?[- ]service"),
    "banco": ("banco", "bancos y cajeros", {"amenity": ("bank", "atm")}, "P_18YMAS", "habitantes de 18 años y más",
              r"bancos?|cajeros?(?: automaticos?)?|banks?|atms?|caixas? eletronicos?|banques?|distributeurs?"),
}
_ORDER = ("adultos_mayores", "bomberos", "policia", "gasolinera", "clinica", "hospital", "guarderia", "preescolar", "primaria",
          "secundaria", "preparatoria", "universidad", "deportivo", "biblioteca", "farmacia", "mercado", "banco", "parque",
          "escuela")


class StudyError(Exception):
    """Falta un dato o una decisión de la persona."""


def service_match(text):
    """(clave, inicio, fin) del primer servicio que nombra el texto ya sin acentos; None si no hay."""
    found = []
    for key in _ORDER:
        m = re.search(r"\b(?:%s)\b" % SERVICES[key][5], text)
        if m:
            found.append((m.start(), -(m.end() - m.start()), _ORDER.index(key), key, m.end()))
    if not found:
        return None
    start, _len, _i, key, end = min(found)
    return key, start, end


_CHOOSE = re.compile(r"\b(?:donde|where|onde|ou|mejor(?:es)?|best|melhor(?:es)?|meilleure?s?|lugar(?:es)?|sitios?|zonas?|ubic\w*|emplaz\w*|"
                     r"localiza\w*|conv(?:iene|endria|em|iria)\w*|recom\w*|propon\w*|locais|endroits?|sites?|locations?|places?)\b")
_RANK = re.compile(r"\b(?:sitios|ubicaciones|emplazamientos|sites|locais)\b")
_COMPARE = re.compile(r"\b(?:prior\w*|escenarios?|scenarios?|cenarios?|compar\w*|orden[ae]\w*|pesos|weights|rank\w*|classer)\b")


def siting(n):
    """¿La petición (normalizada) puede ser de elegir un lugar? Para que el modelo vea los parámetros de las herramientas."""
    return bool(_CHOOSE.search(n) and service_match(n) or _RANK.search(n) and _COMPARE.search(n))


def service_key(name):
    """Clave de un servicio por nombre o clave, o StudyError con la lista de los que hay."""
    n = plain(name).replace("_", " ")
    if n.replace(" ", "_") in SERVICES:
        return n.replace(" ", "_")
    m = service_match(n)
    if not m:
        raise StudyError("No sé qué servicio es «%s». Puedo estudiar: %s." % (
            name, ", ".join(v[0] for v in SERVICES.values())))
    return m[0]


# ------------------------------------------------------------------ municipio
def _bare(name):
    return re.sub(r"^(?:h |heroica |ciudad |cd |municipio (?:de )?|alcaldia (?:de )?)+", "", plain(name)).strip()


# Ciudades que la gente nombra distinto que INEGI: (clave, nombre del municipio, para comprobar que es ese).
CITIES = {
    "ciudad juarez": ("08037", "juarez"), "ciudad victoria": ("28041", "victoria"), "cancun": ("23005", "benito juarez"),
    "playa del carmen": ("23008", "solidaridad"), "chetumal": ("23004", "othon p blanco"), "ciudad obregon": ("26018", "cajeme"),
    "obregon": ("26018", "cajeme"), "los mochis": ("25001", "ahome"), "villahermosa": ("27004", "centro"),
    "ciudad del carmen": ("04003", "carmen"), "cabo san lucas": ("03008", "los cabos"), "san jose del cabo": ("03008", "los cabos"),
    "ciudad guzman": ("14023", "zapotlan el grande"), "ciudad hidalgo": ("16034", "hidalgo"),
    "ciudad cuauhtemoc": ("08017", "cuauhtemoc")}


def find_municipality(name, names):
    """Clave de cinco dígitos. names = {clave: nombre}. «Poza Rica» encuentra «Poza Rica de Hidalgo» si es el único."""
    if re.fullmatch(r"\d{5}", str(name).strip()):
        if str(name).strip() in names:
            return str(name).strip()
        raise StudyError("No encontré el municipio con clave %s." % name)
    city = CITIES.get(re.sub(r"^cd ", "ciudad ", re.sub(r"[^a-z0-9 ]", "", plain(name))).strip())
    if city and plain(names.get(city[0], "")).replace(".", "") == city[1]:
        return city[0]
    want = _bare(name)
    if not want:
        raise StudyError("Dime el municipio. Por ejemplo «Reynosa, Tamaulipas».")
    clean = {k: _bare(v) for k, v in names.items()}
    exact = [k for k, v in clean.items() if v == want]
    hits = exact or [k for k, v in clean.items() if v.startswith(want + " ")] or [
        k for k, v in clean.items() if len(want) >= 5 and re.search(r"\b%s\b" % re.escape(want), v)]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        raise StudyError("No encontré el municipio «%s». Escríbelo con su estado, por ejemplo «Reynosa, Tamaulipas»." % name)
    from .marco import state
    places = ["%s, %s" % (names[k], (state(k[:2]) or {"short": k[:2]})["short"]) for k in sorted(hits)[:6]]
    raise StudyError("Hay %d municipios que se llaman así. ¿Cuál es? %s." % (len(hits), "; ".join(places)))


# ------------------------------------------------------------------ OpenStreetMap
def overpass_query(bbox, tags=None):
    """Servicios (tags) o, sin tags, las vías principales, dentro de (oeste, sur, este, norte)."""
    w, s, e, n = bbox
    if not all(map(math.isfinite, bbox)) or w >= e or s >= n:
        raise ValueError("La zona de estudio no tiene extensión.")
    box = "(%.5f,%.5f,%.5f,%.5f)" % (s, w, n, e)
    if tags:
        parts = "".join('nwr["%s"~"^(%s)$"]%s;' % (k, "|".join(v), box) for k, v in sorted(tags.items()))
        return "[out:json][timeout:60];(%s);out center tags;" % parts
    return '[out:json][timeout:90];way["highway"~"^(%s)$"]%s;out geom;' % ("|".join(MAIN_ROADS), box)


def _elements(raw):
    data = json.loads(raw)
    if data.get("remark"):
        raise ValueError("OpenStreetMap devolvió una respuesta incompleta.")
    return data["elements"]


def parse_places(raw):
    """[(lon, lat, nombre)] sin repetir el mismo lugar dibujado como punto y como edificio (a menos de 40 m)."""
    out = []
    for el in _elements(raw):
        spot = el if el.get("type") == "node" else el.get("center") or {}
        if spot.get("lon") is None or spot.get("lat") is None:
            continue
        out.append((float(spot["lon"]), float(spot["lat"]), (el.get("tags") or {}).get("name", "")))
    kept = []
    grid = {}
    for lon, lat, name in sorted(out, key=lambda p: (not p[2], p)):
        cell = (int(lon * 1000), int(lat * 1000))
        near = [q for i in (-1, 0, 1) for j in (-1, 0, 1) for q in grid.get((cell[0] + i, cell[1] + j), ())]
        if any(meters((lon, lat), q) < 40 and (not name or not q[2] or plain(name) == plain(q[2])) for q in near):
            continue
        grid.setdefault(cell, []).append((lon, lat, name))
        kept.append((lon, lat, name))
    return kept


def parse_roads(raw):
    out = []
    for el in _elements(raw):
        pts = [(p["lon"], p["lat"]) for p in el.get("geometry") or [] if p]
        if len(pts) >= 2:
            tags = el.get("tags") or {}
            out.append((pts, tags.get("name", ""), tags.get("highway", "")))
    return out


def meters(a, b):
    """Distancia aproximada entre dos puntos en grados (para comparar vecinos, no para medir)."""
    k = math.cos(math.radians((a[1] + b[1]) / 2))
    return math.hypot((a[0] - b[0]) * k, a[1] - b[1]) * 111320


# ------------------------------------------------------------------ elección
def spread(sites, count, gap):
    """Los mejores por puntuación que quedan a `gap` metros o más entre sí. sites ya ordenados (Site con xy en metros)."""
    chosen = []
    for s in sites:
        if s.excluded or s.score is None:
            continue
        if all(math.hypot(s.xy[0] - o.xy[0], s.xy[1] - o.xy[1]) >= gap for o in chosen):
            chosen.append(s)
            if len(chosen) == count:
                break
    return chosen


def weights_from(values):
    """Tres enteros que suman 100 a partir de tres números cualesquiera (40/35/25, 2/1/1…)."""
    try:
        vals = [float(v) for v in values]
    except (TypeError, ValueError):
        raise StudyError("Los pesos son tres números: población, distancia al servicio y cercanía a la vía.")
    if len(vals) != 3 or min(vals) < 0 or not all(map(math.isfinite, vals)) or sum(vals) <= 0:
        raise StudyError("Los pesos son tres números: población, distancia al servicio y cercanía a la vía.")
    total = sum(vals)
    out = [int(100 * v / total) for v in vals]
    for i in sorted(range(3), key=lambda i: out[i] - 100 * vals[i] / total)[:100 - sum(out)]:
        out[i] += 1
    return out


def stress(weights, index, points=20):
    """«Más peso a la población»: sube un criterio y baja los otros en proporción."""
    up = min(90, weights[index] + points)
    rest = sum(w for i, w in enumerate(weights) if i != index) or 1
    return weights_from([up if i == index else (100 - up) * w / rest for i, w in enumerate(weights)])


def slug(text):
    return re.sub(r"[^a-z0-9]+", "_", plain(text)).strip("_")[:60] or "estudio"


def number(value):
    return "{:,.0f}".format(value)


def distance(m):
    return "%d m" % (round(m / 10.0) * 10) if m < 1000 else "%g km" % round(m / 1000.0, 1)
