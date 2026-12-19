"""Temas de OpenStreetMap y registros de biodiversidad."""
import re
from ..core import open_features as src
from .course_rules import _layers, _named, _plan, _ask


def open_feature_intent(text, n, context=None):
    if re.search(r"\b(?:riqueza de especies|species richness|riqueza de especies|richesse specifique)\b", n):
        points = _layers(context, "point")
        hits = _named(n, points) or [l for l in points if "gbif" in l["name"].lower()]
        if len(hits) != 1:
            return _ask("Indica una capa de puntos con el campo speciesKey de GBIF.")
        args = {"layer": hits[0]["id"]}
        cell = re.search(r"(\d+)\s*(km|m)\b", n)
        if cell:
            args["cell_m"] = int(cell[1]) * (1000 if cell[2] == "km" else 1)
        return _plan("Cuento especies distintas en cada celda.", [{"tool": "species_richness", "args": args}])
    if not re.search(r"\b(?:descarg\w*|baja\w*|trae|download|get|baixe|telecharge\w*)\b", n):
        return None
    osm = bool(re.search(r"\b(?:osm|openstreetmap)\b", n))
    if not osm and "gbif" not in n:
        return None
    hits = _named(n, _layers(context, "polygon"))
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
    if not args or len(hits) > 1:
        return _ask("Indica un área, un grupo o el nombre científico entre comillas.")
    args["source"] = "gbif"
    return _plan("Consulto los registros de GBIF.", [{"tool": "download_biodiversity", "args": args}])
