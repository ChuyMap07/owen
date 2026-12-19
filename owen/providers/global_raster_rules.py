"""Solicitudes explícitas de productos mundiales."""
import re
from ..core import inegi
from .course_rules import _ask, _layers, _named, _plan


def global_raster_intent(text, n, context=None):
    if not re.search(r"\b(?:descarg\w*|baja\w*|trae|download|baixe|telecharge|obten)\b", n):
        return None
    if re.search(r"\bsentinel[ -]?2\b", n):
        source = "sentinel2"
    elif re.search(r"\bworld\s?cover\b", n):
        source = "worldcover"
    elif re.search(r"\b(?:copernicus|glo[- ]?30)\b", n):
        source = "copernicus_dem"
    else:
        return None
    args = {}
    codes = inegi.codes_in(text)
    layers = _named(n, _layers(context, "polygon"))
    country = re.search(r"\b(?:pais|country|pays)\s+([a-z ]+?)(?=\s+(?:del?|desde|entre|en|con)\s|\d|[.,!?]|$)", n)
    if codes:
        args["codes"] = codes
    elif len(layers) == 1:
        args["area"] = layers[0]["id"]
    elif country:
        args["country"] = country[1].strip()
    else:
        return _ask("Indica una carta, una capa de polígonos o un país. Para una zona grande selecciona un polígono.")
    if source == "sentinel2":
        dates = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", n)
        if not dates:
            return _ask("Indica una fecha o dos fechas en formato AAAA-MM-DD.")
        args.update(start=dates[0], end=dates[-1])
        cloud = re.search(r"(\d{1,3})\s*%", n)
        if cloud:
            args["max_cloud"] = int(cloud[1])
    return _plan("Descargo el recorte de la fuente mundial.", [{"tool": "download_"+source, "args": args}])
