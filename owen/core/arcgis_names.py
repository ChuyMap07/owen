"""Buscar en la galería de ArcGIS Pro con palabras en español: sus nombres vienen en el idioma en que se instaló, casi siempre inglés."""

import re

from .text import normalize

# palabra de la persona → cómo puede venir en la galería
WORDS = {
    "hospital": "hospital", "clinica": "clinic medical", "escuela": "school", "universidad": "university college school", "aeropuerto": "airport",
    "puerto": "port harbor marina", "iglesia": "church worship", "templo": "church worship", "gasolinera": "gas fuel", "estacionamiento": "parking",
    "policia": "police", "bombero": "fire", "biblioteca": "library", "museo": "museum", "restaurante": "restaurant food", "hotel": "hotel lodging",
    "banco": "bank", "mercado": "market shopping", "parque": "park", "bosque": "forest wood tree", "selva": "forest jungle", "arbol": "tree",
    "pasto": "grass", "pastizal": "grass", "cultivo": "crop agriculture orchard", "agricultura": "agriculture crop", "desierto": "desert sand", "arena": "sand",
    "agua": "water", "lago": "lake water", "laguna": "lake water", "mar": "ocean water", "rio": "river stream water", "arroyo": "stream river",
    "canal": "canal", "pantano": "swamp marsh wetland", "humedal": "wetland marsh", "manglar": "mangrove", "glaciar": "glacier", "nieve": "snow",
    "carretera": "highway road", "autopista": "freeway highway expressway", "camino": "road trail", "calle": "street road", "vereda": "trail path",
    "ferrocarril": "railroad railway", "tren": "railroad train", "puente": "bridge", "tunel": "tunnel", "frontera": "boundary border",
    "limite": "boundary", "curva": "contour", "falla": "fault", "mina": "mine", "pozo": "well", "volcan": "volcano", "montana": "mountain",
    "edificio": "building", "casa": "house home residential", "ciudad": "city", "capital": "capital", "estrella": "star", "circulo": "circle",
    "cuadrado": "square", "triangulo": "triangle", "rombo": "diamond", "cruz": "cross", "flecha": "arrow", "bandera": "flag", "chinche": "pin pushpin",
    "alfiler": "pin pushpin", "elevacion": "elevation", "altitud": "elevation", "temperatura": "temperature", "precipitacion": "precipitation",
    "lluvia": "precipitation", "pendiente": "slope", "vegetacion": "vegetation", "espectral": "spectral", "rojo": "red", "azul": "blue", "verde": "green",
    "amarillo": "yellow", "naranja": "orange", "morado": "purple", "negro": "black", "gris": "gray grey", "blanco": "white", "cafe": "brown",
    "autobus": "bus", "bicicleta": "bicycle bike", "campamento": "camp", "playa": "beach", "faro": "lighthouse", "torre": "tower", "presa": "dam",
    "cementerio": "cemetery", "gobierno": "government", "oficina": "office", "industria": "industrial industry", "fabrica": "factory industrial",
}
_SKIP = {"de", "del", "la", "el", "los", "las", "un", "una", "con", "y", "a", "en", "the", "of", "with"}


def _options(word):
    """La palabra y sus equivalentes; «escuelas» y «hospitales» también valen."""
    for form in (word, re.sub(r"s$", "", word), re.sub(r"es$", "", word)):
        if form in WORDS:
            return [form] + WORDS[form].split()
    return [re.sub(r"(?<=\w{3})s$", "", word)]


def search(entries, text):
    """`entries` = [(nombre, etiqueta, categoría)]. Los que tienen todas las palabras, primero el que más se parece."""
    whole = normalize(str(text))
    words = [_options(w) for w in re.findall(r"[a-z0-9]+", whole) if w not in _SKIP]
    if not words:
        return []
    found = []
    for i, entry in enumerate(entries):
        label, category = normalize(entry[1] or ""), normalize(entry[2] or "")
        has = lambda option, where: re.search(r"(?<![a-z])%s" % re.escape(option), where)  # noqa: E731
        if not all(any(has(o, label + " | " + category) for o in options) for options in words):
            continue
        inside = sum(any(has(o, label) for o in options) for options in words)
        exact = label == whole or len(words) == 1 and label in words[0]
        found.append((not exact, -inside, len(label), i, entry))
    return [f[-1] for f in sorted(found, key=lambda f: f[:4])]


def categories(names, limit=12):
    return [n for n in names if n][:limit]
