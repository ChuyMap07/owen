"""Conocimiento de geoprocesamiento en español: sinónimos -> algoritmo de QGIS y papel de cada capa.

Lo usan las reglas (respuesta sin modelo), la búsqueda de algoritmos y el generador de
ejemplos de entrenamiento. Puro: sin QGIS.

Tipos de operación:
  one      una capa vectorial de entrada (INPUT)
  points   una capa de puntos (INPUT)
  two      dos capas vectoriales; `roles` dice qué parámetro recibe la capa «principal» y cuál la «otra»
  merge    varias capas (LAYERS)
  raster   un ráster (INPUT)
  mask     un ráster (INPUT) recortado con una capa de polígonos (MASK)

Las capas del contexto son de tipo point | line | polygon | raster | table (tabla sin geometría).
"""

import re

from .text import normalize

# (id, etiqueta, tipo, regex de sinónimos, parámetro numérico opcional, roles)
ALGORITHMS = [
    # ---- una capa vectorial
    ("native:centroids", "Centroides", "one", r"\bcentroides?\b|\bcentro de cada\b|\bpunto (?:al|en el) centro\b",
     None, None),
    ("native:dissolve", "Disolver", "one",
     r"\b(?:disuelve|disolver|disolucion|une todos los poligonos|fusiona todos los poligonos|un solo poligono)\b",
     None, None),
    ("native:fixgeometries", "Reparar geometrías", "one",
     r"\b(?:repara|reparar|corrige|corregir|arregla)\b.*\bgeometri", None, None),
    ("native:convexhull", "Envolvente convexa", "one", r"\b(?:envolvente convexa|convex hull|casco convexo)\b",
     None, None),
    ("native:simplifygeometries", "Simplificar", "one", r"\b(?:simplifica|simplificar|generaliza|generalizar)\b",
     ("TOLERANCE", "dist"), None),
    ("native:smoothgeometry", "Suavizar", "one", r"\b(?:suaviza|suavizar|alisa)\b", None, None),
    ("native:polygonstolines", "Polígonos a líneas", "one",
     r"\b(?:poligonos? a lineas?|convierte (?:los )?poligonos en lineas|bordes de los poligonos|contornos? de los poligonos)\b",
     None, None),
    ("native:linestopolygons", "Líneas a polígonos", "one", r"\b(?:lineas? a poligonos?|convierte (?:las )?lineas en poligonos)\b",
     None, None),
    ("native:multiparttosingleparts", "Multiparte a partes sencillas", "one",
     r"\b(?:multiparte|separa (?:las )?partes|partes sencillas|explota (?:la capa|los poligonos))\b", None, None),
    ("native:deleteduplicategeometries", "Eliminar geometrías duplicadas", "one",
     r"\b(?:duplicad[oa]s?)\b.*\bgeometri|\bgeometrias? duplicadas?\b|\belimina (?:los )?duplicados\b", None, None),
    ("qgis:exportaddgeometrycolumns", "Agregar atributos de geometría", "one",
     r"\b(?:calcula(?:r)? (?:el )?(?:area|perimetro|longitud)|agrega(?:r)? (?:el )?(?:area|perimetro|longitud)|"
     r"area y perimetro|campos? de (?:area|longitud))\b", None, None),
    ("native:boundingboxes", "Rectángulos envolventes", "one",
     r"\b(?:rectangulos? envolventes?|bounding box(?:es)?|caja envolvente)\b", None, None),
    ("native:pointonsurface", "Punto en la superficie", "one", r"\b(?:punto (?:dentro|en la superficie)|punto interior)\b",
     None, None),
    ("native:randompointsinpolygons", "Puntos aleatorios en polígonos", "one",
     r"\bpuntos aleatorios\b", ("POINTS_NUMBER", "count"), None),
    ("native:reprojectlayer", "Reproyectar capa", "one", r"\b(?:reproyecta|reproyectar|reproyeccion|cambia (?:el )?src de la capa)\b",
     ("TARGET_CRS", "crs"), None),
    # ---- puntos
    ("qgis:voronoipolygons", "Polígonos de Voronoi", "points", r"\b(?:voronoi|thiessen)\b", None, None),
    ("native:delaunaytriangulation", "Triangulación de Delaunay", "points", r"\b(?:delaunay|triangulacion|triangula)\b",
     None, None),
    ("native:concavehull", "Envolvente cóncava", "points", r"\b(?:envolvente concava|concave hull)\b", None, None),
    # ---- ráster recortado por polígonos (antes que el recorte vectorial)
    ("gdal:cliprasterbymasklayer", "Recortar ráster por máscara", "mask",
     r"\b(?:recorta|recortar|corta|corte)\b.*\b(?:raster|dem|mde|imagen|modelo de elevacion)\b|"
     r"\b(?:raster|dem|mde)\b.*\b(?:recorta|recortar|corta)\b", None, {"main": "INPUT", "other": "MASK"}),
    # ---- dos capas (principal = la que «se corta/consulta», otra = la que corta/agrupa)
    ("native:clip", "Recortar", "two",
     r"\b(?:recorta|recortar|recorte|clip|corta (?:la capa|las|los)|"
     r"quedate (?:solo|solamente) con .* (?:dentro|se ve|en (?:la )?pantalla|en la vista))\b",
     None, {"main": "INPUT", "other": "OVERLAY"}),
    ("native:difference", "Diferencia", "two",
     r"\b(?:diferencia|quita (?:lo|las|los) que (?:cae|caen|esta|estan) dentro|borra (?:lo|la parte) que (?:cae|toca)|fuera de)\b",
     None, {"main": "INPUT", "other": "OVERLAY"}),
    ("native:intersection", "Intersección", "two", r"\b(?:intersecta|intersectar|interseccion|intersección)\b",
     None, {"main": "INPUT", "other": "OVERLAY"}),
    ("native:union", "Unión", "two", r"\b(?:union geometrica|haz la union|union de (?:las )?capas)\b",
     None, {"main": "INPUT", "other": "OVERLAY"}),
    ("native:countpointsinpolygon", "Contar puntos en polígono", "two",
     r"\b(?:cuenta|contar|conteo|cuantos|cuantas)\b.*\b(?:en cada|por cada|dentro de cada|por)\b",
     None, {"main": "POINTS", "other": "POLYGONS"}),
    ("native:joinattributesbylocation", "Unir atributos por localización", "two",
     r"\b(?:une los atributos|unir atributos|agrega (?:a cada|los datos)|join espacial|union espacial|asigna a cada)\b",
     None, {"main": "INPUT", "other": "JOIN"}),
    # ---- varias capas
    ("native:mergevectorlayers", "Fusionar capas", "merge",
     r"\b(?:fusiona|fusionar|combina|combinar|junta|juntar|une) (?:las |estas |mis )?(?:capas|dos capas|tres capas)\b",
     None, None),
    # ---- ráster
    ("native:slope", "Pendiente", "raster", r"\b(?:pendiente|pendientes|slope|inclinacion del terreno)\b", None, None),
    ("native:hillshade", "Sombreado", "raster", r"\b(?:sombreado|hillshade|relieve sombreado)\b", None, None),
    ("native:aspect", "Orientación", "raster", r"\b(?:orientacion de (?:las )?laderas|aspecto|aspect)\b", None, None),
    ("gdal:contour", "Curvas de nivel", "raster", r"\b(?:curvas de nivel|isolineas|isohipsas|contornos del dem)\b",
     ("INTERVAL", "dist"), None),
    ("native:ruggednessindex", "Índice de rugosidad", "raster", r"\b(?:rugosidad|ruggedness)\b", None, None),
]

_COMPILED = [(alg, label, kind, re.compile(rx), num, roles) for alg, label, kind, rx, num, roles in ALGORITHMS]

#: Algoritmos con herramienta propia (tools/geo_tools.py): parámetro de Processing → argumento de la herramienta.
#: Los demás siguen por run_processing.
DEDICATED = {
    "native:buffer": ("buffer_layer", {"INPUT": "layer", "DISTANCE": "distance"}, {}),
    "native:clip": ("clip_layer", {"INPUT": "layer", "OVERLAY": "mask"}, {}),
    "gdal:cliprasterbymasklayer": ("clip_layer", {"INPUT": "layer", "MASK": "mask"}, {}),
    "native:difference": ("difference_layers", {"INPUT": "layer", "OVERLAY": "overlay"}, {}),
    "native:intersection": ("intersect_layers", {"INPUT": "layer", "OVERLAY": "overlay"}, {}),
    "native:dissolve": ("dissolve_layer", {"INPUT": "layer"}, {}),
    "native:centroids": ("centroids", {"INPUT": "layer", "INSIDE": "inside"}, {}),
    "native:pointonsurface": ("centroids", {"INPUT": "layer"}, {"inside": True}),
    "native:reprojectlayer": ("reproject_layer", {"INPUT": "layer", "TARGET_CRS": "crs"}, {}),
    "native:countpointsinpolygon": ("count_points_in_polygons", {"POINTS": "points", "POLYGONS": "polygons",
                                                                 "FIELD": "field"}, {}),
    "native:joinattributesbylocation": ("spatial_join", {"INPUT": "layer", "JOIN": "join"}, {}),
    "native:mergevectorlayers": ("merge_layers", {"LAYERS": "layers"}, {}),
    "native:slope": ("slope", {"INPUT": "dem", "UNIT": "unit"}, {}),
    "native:hillshade": ("hillshade", {"INPUT": "dem", "AZIMUTH": "azimuth", "MULTIDIRECTIONAL": "multidirectional",
                                       "Z_FACTOR": "z_factor"}, {}),
    "native:aspect": ("aspect", {"INPUT": "dem"}, {}),
    "gdal:contour": ("contours", {"INPUT": "dem", "INTERVAL": "interval"}, {}),
}


def dedicated_call(alg, params):
    """``(herramienta, argumentos)`` si el algoritmo tiene herramienta propia, si no ``None``."""
    entry = DEDICATED.get(alg)
    if entry is None:
        return None
    tool, mapping, extra = entry
    args = {mapping[k]: v for k, v in (params or {}).items() if k in mapping}
    args.update(extra)
    return tool, args
_NUMBER = re.compile(r"(?P<num>\d+(?:[.,]\d+)?)\s*(?P<unit>kilometros?|kms?|metros?|mts?|m|grados?)?\b")
_CRS = re.compile(r"\bepsg\s*:?\s*(?P<code>\d{4,6})\b|\butm\s*(?:zona\s*)?(?P<zone>\d{1,2})\s*(?:n|norte)?\b")


def match(text):
    """Devuelve el primer algoritmo cuyos sinónimos aparecen: (id, etiqueta, tipo, num, roles) o None."""
    n = normalize(text)
    for alg, label, kind, rx, num, roles in _COMPILED:
        if rx.search(n):
            return alg, label, kind, num, roles
    return None


def synonyms_for(alg_id):
    for alg, _label, _kind, rx, _num, _roles in ALGORITHMS:
        if alg == alg_id:
            return rx
    return None


def synonyms_for_compiled(alg_id):
    for alg, _label, _kind, rx, _num, _roles in _COMPILED:
        if alg == alg_id:
            return rx
    return re.compile(r"$^")


def search_boost(query):
    """Ids de algoritmo que corresponden a palabras en español de la consulta (para search_algorithms)."""
    n = normalize(query)
    return [alg for alg, _l, _k, rx, _n, _r in _COMPILED if rx.search(n)]


_CRS_NAMES = ((r"\bwgs ?84\b|\bgeograficas\b|\blat(?:itud)?[ /-]?lon(?:gitud)?\b", "EPSG:4326"),
              (r"\bweb mercator\b|\bpseudo ?mercator\b", "EPSG:3857"),
              (r"\b(?:lcc|ccl|inegi|conica conforme(?: de lambert)?|itrf ?2008)\b", "EPSG:6372"),
              (r"\butm\b", "utm"))


def numeric_value(text, kind):
    """Extrae el valor numérico pedido: distancia en metros, conteo o SRC."""
    n = normalize(text)
    if kind == "crs":
        m = _CRS.search(n)
        if not m:
            for words, code in _CRS_NAMES:
                if re.search(words, n):
                    return code
            return None
        if m.group("code"):
            return "EPSG:%s" % m.group("code")
        return "EPSG:%d" % (32600 + int(m.group("zone")))
    m = _NUMBER.search(n)
    if not m:
        return None
    value = float(m.group("num").replace(",", "."))
    unit = (m.group("unit") or "")
    if kind == "dist" and unit.startswith("k"):
        value *= 1000
    return int(value) if value.is_integer() else value


# ------------------------------------------------------------------ contexto del proyecto
_LAYER_LINE = re.compile(r"^- (?P<name>.+?) \[id=(?P<id>[^\]]+)\] (?P<type>vector/(?P<geom>\w+)|raster)", re.M)
_ACTIVE = re.compile(r"^Capa activa: (?P<name>.+?) \[id=(?P<id>[^\]]+)\]", re.M)
_KIND_WORDS = {
    "Point": ("punto", "puntos", "escuela", "hospital", "pozo", "localidad", "estacion", "sitio"),
    "Polygon": ("poligono", "estado", "municipio", "pais", "region", "zona", "area", "manzana", "colonia", "predio"),
    "Line": ("linea", "rio", "carretera", "camino", "via", "calle", "red"),
}


def context_layers(context):
    """[{name, id, kind: point|line|polygon|raster}] a partir del texto de contexto."""
    out = []
    for m in _LAYER_LINE.finditer(context or ""):
        geom = (m.group("geom") or "").lower()
        kind = "raster" if m.group("type") == "raster" else \
            "point" if "point" in geom else "line" if "line" in geom else \
            "table" if geom in ("nogeometry", "none", "unknown", "null") else "polygon"
        out.append({"name": m.group("name"), "id": m.group("id"), "kind": kind})
    return out


def active_layer(context):
    m = _ACTIVE.search(context or "")
    return m.group("id") if m else None


# Palabras que Owen pone en los nombres de sus resultados («X recortado por Y»): no identifican a la capa.
_RESULT_WORDS = {"recortado", "recortada", "cortado", "cortada", "dividido", "dividida", "reproyectado",
                 "reproyectada", "combinadas", "combinado", "corregida", "corregido", "topologia", "extraido",
                 "extraida", "seleccion", "copia", "temporal", "resultado", "datos", "extension", "capa", "capas",
                 "layer", "layers"}


def mentioned_layers(text, layers):
    """Capas nombradas en la petición, en orden de aparición (por nombre o por palabra típica).

    Si varias capas comparten palabras («Rios», «Rios copia», «Cuenca de los rios») gana la que mejor coincide
    con lo escrito: el nombre completo antes que una palabra suelta, y más palabras del nombre antes que menos.
    """
    from .text import similarity
    n = normalize(text)
    words = n.split()
    starts, pos = [], 0
    for w in words:
        pos = n.index(w, pos)
        starts.append(pos)
        pos += len(w)
    cands = []  # (inicio, fin, calidad, orden, capa)
    for order, layer in enumerate(layers):
        name = normalize(layer["name"])
        m = re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(name), n) if name else None
        if m:
            cands.append((m.start(), m.end(), 2.0 + len(name) / 1000.0, order, layer))
            continue
        # palabras significativas del nombre (p. ej. «estados» en «Estados de Mexico»)
        tokens = [t for t in re.findall(r"[a-z]{4,}", name) if t not in _RESULT_WORDS]
        spans = []
        for token in tokens:
            stem = token[:-1] if token.endswith("s") else token
            hits = [i for i, w in enumerate(words) if w.startswith(stem[:5]) and similarity(w, token) >= 0.7]
            if hits:
                spans.append((starts[hits[0]], starts[hits[0]] + len(words[hits[0]])))
        if spans:
            cands.append((min(s for s, _e in spans), max(e for _s, e in spans),
                          len(spans) / float(len(tokens)) + 0.01 * min(len(spans), 9), order, layer))
    full = [normalize(c[4]["name"]) for c in cands if c[2] >= 2.0]
    if full:   # con un nombre completo escrito, las coincidencias flojas y sus derivados («Pendiente de X») sobran
        cands = [c for c in cands if c[2] >= 2.0 or
                 (c[2] >= 0.5 and not any(f in normalize(c[4]["name"]) for f in full))]
    kept = []
    for cand in sorted(cands, key=lambda c: (-c[2], c[3])):
        # una coincidencia peor que pisa el mismo texto que otra mejor no es una capa distinta
        if any(cand[0] < k[1] and k[0] < cand[1] and k[2] > cand[2] for k in kept):
            continue
        kept.append(cand)
    kept.sort(key=lambda c: (c[0], c[3]))
    return [c[4] for c in kept]


def assign_two_layers(text, layers, roles, alg):
    """Asigna las capas a los papeles del algoritmo. Devuelve {param: id} o None si no está claro."""
    named = mentioned_layers(text, layers)
    vectors = [l for l in layers if l["kind"] != "raster"]
    if alg == "native:countpointsinpolygon":
        pts = [l for l in named if l["kind"] == "point"] or [l for l in vectors if l["kind"] == "point"]
        polys = [l for l in named if l["kind"] == "polygon"] or [l for l in vectors if l["kind"] == "polygon"]
        if len(pts) >= 1 and len(polys) >= 1 and (len(pts) == 1 or pts[0] in named) and \
                (len(polys) == 1 or polys[0] in named):
            return {"POINTS": pts[0]["id"], "POLYGONS": polys[0]["id"]}
        return None
    if alg == "native:joinattributesbylocation":
        pts = [l for l in vectors if l["kind"] == "point"]
        polys = [l for l in vectors if l["kind"] == "polygon"]
        named_pts = [l for l in named if l["kind"] == "point"]
        named_polys = [l for l in named if l["kind"] == "polygon"]
        pt = named_pts[0] if named_pts else (pts[0] if len(pts) == 1 else None)
        poly = named_polys[0] if named_polys else (polys[0] if len(polys) == 1 else None)
        if pt and poly:  # los puntos reciben los atributos del polígono donde caen
            return {"INPUT": pt["id"], "JOIN": poly["id"]}
    if alg == "gdal:cliprasterbymasklayer":
        rasters = [l for l in layers if l["kind"] == "raster"]
        polys = [l for l in named if l["kind"] == "polygon"] or [l for l in vectors if l["kind"] == "polygon"]
        if len(rasters) == 1 and polys and (len(polys) == 1 or polys[0] in named):
            return {"INPUT": rasters[0]["id"], "MASK": polys[0]["id"]}
        return None
    named_vec = [l for l in named if l["kind"] != "raster"]
    if len(named_vec) >= 2:
        pair = named_vec[0], named_vec[1]
    elif len(vectors) == 2 and len(named_vec) == 1:
        pair = named_vec[0], (vectors[0] if vectors[1] is named_vec[0] else vectors[1])
    else:
        return None
    main, other = pair
    # Recortar, intersectar y quitar se hacen CON polígonos: si la capa «principal» es la de polígonos y la otra
    # no, los papeles vienen al revés («quédate con las escuelas dentro de los estados»).
    if alg in ("native:clip", "native:intersection", "native:difference") and main["kind"] == "polygon" \
            and other["kind"] in ("point", "line"):
        main, other = other, main
    return {roles["main"]: main["id"], roles["other"]: other["id"]}


# ------------------------------------------------------------------ papeles en un flujo de trabajo
ROLE_HINTS = {
    "basin": ("polygon", r"cuenca|subcuenca|microcuenca|area de estudio|zona de estudio|limite|poligono de estudio"),
    "dem": ("raster", r"dem|mde|mdt|elevacion|altitud|srtm|cem|lidar|terreno|relieve"),
    "rivers": ("line", r"rio|rios|hidro|drenaje|corriente|cauce|arroyo|red hidrografica|escurrimiento"),
    "landuse": ("polygon", r"uso|usv|suelo|vegetacion|cobertura|serie|landuse|land cover"),
    "localities": ("point", r"localidad|localidades|loc|poblad|asentamiento|comunidad|ciudad|pueblo"),
}


def find_role(layers, role):
    """Devuelve la capa que cumple un papel (por nombre y geometría) o None si no está claro."""
    kind, hint = ROLE_HINTS[role]
    rx = re.compile(hint)
    of_kind = [l for l in layers if l["kind"] == kind]
    by_name = [l for l in of_kind if rx.search(normalize(l["name"]))]
    if len(by_name) == 1:
        return by_name[0]
    if not by_name and len(of_kind) == 1 and role not in ("basin", "landuse"):
        return of_kind[0]
    if role == "basin" and not by_name:
        polys = [l for l in of_kind if not re.search(ROLE_HINTS["landuse"][1], normalize(l["name"]))]
        return polys[0] if len(polys) == 1 else None
    return by_name[0] if by_name else None


# ------------------------------------------------------------------ campos y bandas del contexto
_CTX_LINE = re.compile(r"^- (?P<name>.+?) \[id=(?P<id>[^\]]+)\] (?P<rest>.*)$", re.M)
_BANDS = re.compile(r"\b(?P<n>\d+) bandas?\b")
_NUMERIC_TYPE = re.compile(r"int|real|double|float|numeric|decimal|long|number")


def context_fields(context):
    """{id de capa: [(campo, tipo)]} a partir de la lista «campos: A:String, B:Integer» del contexto."""
    out = {}
    for m in _CTX_LINE.finditer(context or ""):
        rest = m.group("rest")
        if "campos: " not in rest:
            continue
        fields = []
        for token in rest.split("campos: ", 1)[1].split(", "):
            token = re.sub(r" \(\+\d+\)$", "", token.strip())
            if ":" not in token or token.startswith("filtro:"):
                break
            name, ftype = token.rsplit(":", 1)
            fields.append((name.strip(), ftype.strip()))
        out[m.group("id")] = fields
    return out


def context_bands(context):
    """{id de capa ráster: número de bandas} (sólo si el contexto lo indica)."""
    out = {}
    for m in _CTX_LINE.finditer(context or ""):
        rest = m.group("rest")
        if rest.startswith("raster"):
            b = _BANDS.search(rest)
            if b:
                out[m.group("id")] = int(b.group("n"))
    return out


def is_numeric_type(type_name):
    return bool(_NUMERIC_TYPE.search(normalize(type_name)))


def field_for(fields, phrase, numeric=None):
    """Campo de [(nombre, tipo)] que nombra `phrase` («pobtot», «el campo TIPO», «tipo de vía»→TIPO_VIA) o None.

    Sólo acepta coincidencias claras: las dudosas se dejan al modelo.
    """
    from .text import similarity
    target = re.sub(r"^(?:el |la |los |las )?(?:campo |columna |atributo )?", "", normalize(phrase)).strip()
    if not target:
        return None
    squash = lambda t: re.sub(r"[^a-z0-9]", "", normalize(t))  # noqa: E731
    best, best_score = None, 0.0
    for name, ftype in fields:
        if numeric is not None and is_numeric_type(ftype) != numeric:
            continue
        score = 1.0 if squash(name) == squash(target) else similarity(target, normalize(name).replace("_", " "))
        if score > best_score:
            best, best_score = name, score
    return best if best_score >= 0.86 else None


# Conceptos que la gente nombra sin decir el campo («los más poblados», «el más grande») -> campos típicos.
# (palabras de la petición, patrón sobre el nombre del campo normalizado, patrón del campo preferido)
FIELD_CONCEPTS = [
    ("poblacion", r"poblacion|poblad|habitantes|gente|personas",
     r"^pob|poblac|^p_?tot|habit|^popul|^pop_?|_pop$|^pop$", r"tot|^pob$|^poblacion$|^pop$|est$"),
    ("area", r"area|superficie|grande|extens|pequen|chic|tamano",
     r"^area|superf|shape_?area|_km2$|^km2$|^has?$|hectar", r"km|^area$"),
    ("longitud", r"larg|longitud|cort|kilometr",
     r"^long(?!itud$|_?x|$)|^longitud_|length|shape_?len|^len_?|_km$|^km$", r"km"),
    ("altitud", r"altitud|elevacion|altura|alt[oa]s?$|baj[oa]s?$",
     r"^alt|elev|msnm|^z$|^cota", r"^alt|elev"),
]
_CONCEPTS = [(name, re.compile(words), re.compile(pattern), re.compile(prefer))
             for name, words, pattern, prefer in FIELD_CONCEPTS]


def concept_field(fields, phrase):
    """Campo numérico de [(nombre, tipo)] que corresponde a la idea de `phrase` («población», «más grandes»).

    Devuelve None si no hay ninguno o si hay varios igual de plausibles (entonces decide el modelo o se pregunta).
    """
    n = normalize(phrase)
    for _name, words, pattern, prefer in _CONCEPTS:
        if not words.search(n):
            continue
        cands = [f for f, t in fields if is_numeric_type(t) and pattern.search(normalize(f))]
        if len(cands) == 1:
            return cands[0]
        best = [f for f in cands if prefer.search(normalize(f))]
        return best[0] if len(best) == 1 else None
    return None

