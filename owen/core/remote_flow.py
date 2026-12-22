"""Secuencias explícitas en español. No ejecutar sólo un prefijo de una orden compuesta."""
import re

from .planner import split_tasks
from .schema import Step
from .text import COLORS, normalize

RESULT = "el resultado"
LIMIT = 6
_AND = re.compile(r",?\s+y\s+(?=lista|inspecciona|cuenta|calcula|crea|pinta|oculta|muestra|exporta|envía)", re.I)
_LAYER = r"(?:(?:la )?capa )?(.+?)"
_READ = {"cuenta": "count_features", "inspecciona": "inspect_layer"}


def parts(text):
    return [p for sentence in split_tasks(text) for p in _AND.split(sentence)]


def parse(task):
    """Sólo órdenes completas. La resolución contra el proyecto se hace en Proposal."""
    if re.fullmatch(r"lista (?:las )?capas", task, re.I):
        return Step("list_layers", {})
    m = re.fullmatch(r"(inspecciona|cuenta)(?: (?:las )?entidades de)? "+_LAYER, task, re.I)
    if m:
        return Step(_READ[m[1].lower()], {"layer": m[2]})
    m = re.fullmatch(r"(?:calcula )?(?:las )?estad[ií]sticas del campo (.+?) de "+_LAYER, task, re.I)
    if m:
        return Step("field_statistics", {"field": m[1], "layer": m[2]})
    m = re.fullmatch(r"(oculta|muestra) (?:la )?capa (.+)", task, re.I)
    if m:
        return Step("set_layer_visibility", {"layer": m[2], "visible": m[1].lower() == "muestra"})
    m = re.fullmatch(r"crea (?:un )?b[uú]f{1,2}er de (\d+(?:[.,]\d{1,2})?)\s*"
                     r"(km|kil[oó]metros?|m|metros?) (?:alrededor de|de|en) "+_LAYER, task, re.I)
    if m:
        return Step("buffer_layer", {"layer": m[3], "distance": float(m[1].replace(",", ".")),
                                     "unit": "km" if m[2].lower().startswith("k") else "m"})
    m = re.fullmatch(r"pinta ((?:(?:la )?capa .+?|el resultado)) de (.+)", task, re.I)
    if m and (normalize(m[2]) in COLORS or re.fullmatch(r"#[0-9a-f]{6}", m[2], re.I)):
        return Step("set_layer_color", {"layer": re.sub(r"^(?:la )?capa ", "", m[1], flags=re.I),
                                        "color": m[2]})
    m = re.fullmatch(r"exporta "+_LAYER+r" (?:a|en) (geopackage|gpkg|geojson)", task, re.I)
    if m:
        return Step("export_layer", {"layer": m[1], "format": "geojson" if m[2].lower() == "geojson" else "gpkg"})
    raise ValueError
