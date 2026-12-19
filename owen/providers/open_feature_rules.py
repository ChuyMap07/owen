"""Temas de OpenStreetMap y registros de biodiversidad."""
import re
from ..core import open_features as src
from .course_rules import _layers, _named, _plan, _ask


def open_feature_intent(text, n, context=None):
    countries = {"peru": "PER", "colombia": "COL", "chile": "CHL", "brasil": "BRA", "brazil": "BRA",
                 "mexico": "MEX", "ecuador": "ECU", "argentina": "ARG", "costa rica": "CRI"}
    iso = next((code for k, code in countries.items() if re.search(r"\b%s\b" % k, n)), None)
    # «áreas protegidas de Costa Rica»: fuera de México no hay CONABIO, se usa la WDPA local.
    abroad = iso and iso != "MEX" and re.search(
        r"\b(?:areas? (?:naturales )?protegidas?|anps?|protected areas?|aires? protegees?)\b", n)
    if re.search(r"\b(?:wdpa|wdpca|protected planet)\b", n) or abroad:
        layers = _layers(context, "polygon")
        sources = [l for l in layers if re.search(r"wdpca|wdpa|protected planet", l["name"].lower())]
        areas = _named(n, [l for l in layers if l not in sources])
        if not sources:
            return _ask("Para áreas protegidas fuera de México uso la base mundial WDPA. Bájala del país en "
                        "protectedplanet.net (no pide cuenta), cárgala en QGIS y vuelve a pedírmelo. "
                        "Para México uso CONABIO.")
        code = re.search(r"\b(?:iso3|pais|country|pays)\s+([a-z]{3})\b", n)
        if code:
            iso = code[1].upper()
        if len(sources) != 1 or (not iso and len(areas) != 1):
            return _ask("Carga una capa de polígonos con WDPA en el nombre e indica el área o país ISO3.")
        args = {"source": "areas_protegidas", "layer": sources[0]["id"]}
        if iso:
            args["country"] = iso
        if len(areas) == 1:
            args["area"] = areas[0]["id"]
        return _plan("Filtro la capa WDPA local y la clasifico por categoría UICN.",
                     [{"tool": "download_biodiversity", "args": args}])
    if re.search(r"\b(?:riqueza de especies|species richness|richesse specifique|cuantas especies)\b", n):
        points = _layers(context, "point")
        hits = _named(n, points) or [l for l in points if "gbif" in l["name"].lower()]
        if len(hits) != 1:
            return _ask("Indica una capa de puntos con el campo speciesKey de GBIF.")
        args = {"layer": hits[0]["id"]}
        cell = re.search(r"(\d+)\s*(km|m)\b", n)
        if cell:
            args["cell_m"] = int(cell[1]) * (1000 if cell[2] == "km" else 1)
        return _plan("Cuento especies distintas en cada celda.", [{"tool": "species_richness", "args": args}])
    if not re.search(r"\b(?:descarg\w*|baja\w*|trae|download|get|baixe|telecharge\w*)\b", n) and not (
            "gbif" in n and re.match(r"(?:dame |muestra |quiero )?(?:los )?(?:registros?|observaciones|ocurrencias?|"
                                     r"occurrences?)\b", n)):
        return None
    osm = bool(re.search(r"\b(?:osm|openstreetmap)\b", n))
    hits = _named(n, _layers(context, "polygon"))
    if not osm and "gbif" not in n:
        # «descarga las calles de la colonia»: sin decir OpenStreetMap, si no es una carta de INEGI ni de otro país.
        from ..core import inegi
        if (inegi.codes_in(text) or iso or re.search(r"\b(?:cartas?|inegi|hojas?|folhas?|planchas?|sgm|marco)\b", n)
                or not [t for t in src.themes(n) if t != "rios"]):
            return None
        if len(hits) != 1:
            if not re.search(r"\b(?:calles?|vialidades|edificios?)\b", n):
                return None
            return _ask("Las calles y edificios los bajo de OpenStreetMap para un área de hasta unos 10 × 10 km. "
                        "¿Qué capa de polígonos uso como área? Para una carta de INEGI dime su clave.")
        osm = True
    args = {"area": hits[0]["id"]} if len(hits) == 1 else {}
    if osm:
        topics = src.themes(n)
        if not topics and re.search(r"mapa base|basemap|fondo", n):
            return None
        if not topics or not args:
            return _ask("¿Qué tema de OpenStreetMap y qué capa de área debo usar?")
        args["themes"] = topics
        return _plan("Consulto OpenStreetMap para el área.", [{"tool": "download_osm", "args": args}])
    taxon = re.search(r'["«]([^"»]+)["»]', text)
    group = next((k for k in src.GROUPS if re.search(r"\b%s\b" % k, n)), None)
    if taxon or group:
        args["taxon"] = taxon[1] if taxon else group
    from ..core import marco
    if not args or len(hits) > 1:
        return _ask("Indica un área, un grupo o el nombre científico entre comillas.")
    if "area" not in args and (iso or [c for c in marco.states_in(n) if c != "00"]):
        # «aves de GBIF en Tamaulipas» sin capa: no buscar en todo el mundo sin avisar.
        return _ask("Para GBIF necesito una capa de polígonos del área; un estado o país entero es demasiado grande. "
                    "Carga o elige la capa de la zona y vuelve a pedirlo.")
    args["source"] = "gbif"
    return _plan("Consulto los registros de GBIF.", [{"tool": "download_biodiversity", "args": args}])
