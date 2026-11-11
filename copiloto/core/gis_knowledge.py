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
     r"\b(?:recorta|recortar|recorte|clip|corta (?:la capa|las|los)|quedate (?:solo|solamente) con .* dentro)\b",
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


def numeric_value(text, kind):
    """Extrae el valor numérico pedido: distancia en metros, conteo o SRC."""
    n = normalize(text)
    if kind == "crs":
        m = _CRS.search(n)
        if not m:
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
            "point" if "point" in geom else "line" if "line" in geom else "polygon"
        out.append({"name": m.group("name"), "id": m.group("id"), "kind": kind})
    return out


def active_layer(context):
    m = _ACTIVE.search(context or "")
    return m.group("id") if m else None


def mentioned_layers(text, layers):
    """Capas nombradas en la petición, en orden de aparición (por nombre o por palabra típica)."""
    from .text import similarity
    n = normalize(text)
    words = n.split()
    found = []
    for layer in layers:
        name = normalize(layer["name"])
        m = re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(name), n)
        pos = m.start() if m else -1
        if pos < 0:
            # palabras significativas del nombre (p. ej. «estados» en «Estados de Mexico»)
            for token in re.findall(r"[a-z]{4,}", name):
                stem = token[:-1] if token.endswith("s") else token
                hits = [i for i, w in enumerate(words) if w.startswith(stem[:5]) and similarity(w, token) >= 0.7]
                if hits:
                    pos = len(" ".join(words[:hits[0]]))
                    break
        if pos >= 0:
            found.append((pos, layer))
    found.sort(key=lambda x: x[0])
    return [layer for _p, layer in found]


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
        return {roles["main"]: named_vec[0]["id"], roles["other"]: named_vec[1]["id"]}
    if len(vectors) == 2 and len(named_vec) == 1:
        other = vectors[0] if vectors[1] is named_vec[0] else vectors[1]
        return {roles["main"]: named_vec[0]["id"], roles["other"]: other["id"]}
    return None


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
