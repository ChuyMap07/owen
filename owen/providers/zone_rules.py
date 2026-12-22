"""Exige una fuente identificable y una zona explícita antes de proponer una consulta."""
import re
from ..core import open_features
from ..core.text import normalize
from .course_layers import _ask, _layers, _plan

EVENTS = {
    "wildfires": r"incendios?|wildfires?|feux|queimadas?",
    "severeStorms": r"tormentas?|huracanes?|storms?|tempestades?|tempetes?",
    "volcanoes": r"volcanes|volcan|volcanoes|vulcoes|volcans",
    "floods": r"inundaciones|inundacion|floods?|inundacoes|inondations",
    "seaLakeIce": r"hielo|ice|gelo|glace", "dustHaze": r"polvo|dust|poeira|poussiere",
}


def zone_intent(text, n, context=None):
    named = re.search(r"\b(?:eonet|metar)\b", n)   # el nombre del servicio basta, sin verbo
    if not named and not re.search(r"\b(?:busca\w*|descarg\w*|trae|muestra\w*|carga\w*|consulta\w*|find|show|"
                                   r"download|mostr\w*|baixe|cherche\w*|affiche\w*|telecharge\w*)\b", n):
        return None
    visible = re.search(r"\b(?:vista actual|vista del mapa|esta vista|mapa visible|area visible|en pantalla|"
                        r"extension actual|lienzo|current (?:view|extent)|map view|vista atual|vista do mapa|"
                        r"vue actuelle|vue de la carte|canvas)\b", n)
    topics = [k for k, rx in EVENTS.items() if re.search(r"\b(?:"+rx+r")\b", n)]
    sources = []
    if "eonet" in n or (topics and ("nasa" in n or visible)):
        sources.append("eonet")
    if "metar" in n or ("noaa" in n and re.search(r"estaciones|meteorolog|weather", n)):
        sources.append("metar")
    if visible:
        if "gbif" in n:
            sources.append("gbif")
        if re.search(r"\b(?:osm|openstreetmap)\b", n):
            sources.append("osm")
    if not sources:
        return None
    if len(sources) != 1:
        return _ask("Elige una fuente por consulta en Buscar por zona.")
    layers = [l for l in _layers(context, "polygon") if re.search(
        r"(?<!\w)" + re.escape(normalize(l["name"])) + r"(?!\w)", n)]
    if len(layers) + bool(visible) != 1:
        return _ask("Indica la vista actual o el nombre de una capa de polígonos.")
    source = sources[0]
    args = {"source": source, "area": "canvas" if visible else layers[0]["id"]}
    days = re.search(r"(-?\d+)\s*(?:dias?|days?|jours?)\b", n)
    if re.search(r"\b(?:19|20)\d{2}\b|semanas?|meses|ayer", n) or (days and source != "eonet"):
        return _ask("Usa los últimos 1 a 90 días para EONET. METAR ofrece observaciones recientes.")
    if source == "eonet":
        if len(topics) > 1 or (days and not 1 <= int(days[1]) <= 90):
            return _ask("Elige un tema de EONET y un plazo de 1 a 90 días.")
        if topics:
            args["topic"] = topics[0]
        args["days"] = int(days[1]) if days else 30
    if source == "osm":
        themes = open_features.themes(n)
        if len(themes) != 1:
            return _ask("Elige un tema de OpenStreetMap para la vista actual.")
        args["topic"] = themes[0]
    if source == "gbif":
        taxon = re.search(r'["«]([^"»]+)["»]', text)
        group = next((k for k in open_features.GROUPS if re.search(r"\b%s\b" % k, n)), None)
        if not (taxon or group):
            return _ask("Indica un grupo de GBIF o escribe el nombre científico entre comillas.")
        args["topic"] = taxon[1] if taxon else group
    return _plan("Enviaré los límites y el filtro a %s. Guardaré el recorte local y lo abriré en el mapa."
                 % source.upper(), [{"tool": "search_zone", "args": args}])
