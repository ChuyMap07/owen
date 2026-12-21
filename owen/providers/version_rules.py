"""Una solicitud explícita mantiene el sentido anterior → nueva."""
import re
from ..core.text import normalize
from .course_layers import _ask, _fields, _layers, _plan

START = re.compile(r"^(?:compara(?:r)? (?:las )?versiones(?: de)?|(?:revisa )?altas y bajas (?:entre|de)|"
                   r"compare versions|comparar versoes|comparer les versions)\b")
MAP = re.compile(r"^(?:(?:crea (?:un )?)?mapa de cambios entre|map changes between|"
                 r"mapa de mudancas entre|carte des changements entre)\b")
EXAMPLE = "Indica ambas versiones, la clave y el campo. Ejemplo «compara versiones Enero con Junio por folio, campo estado»."
SHIFT = re.compile(r"^(?:(?P<map>mapa de desplazamientos entre|map point shifts between|"
                   r"mapa de deslocamentos entre|carte des deplacements entre)|"
                   r"(?:mide |calcula )?(?:los )?desplazamientos entre|measure point shifts between|"
                   r"medir deslocamentos entre|mesurer les deplacements entre)\b")
SHIFT_HELP = "Indica dos capas de puntos, una clave y un umbral. Ejemplo «mide desplazamientos entre Enero y Junio por folio, más de 5 m»."


def version_intent(text, n, context=None):
    mapping = MAP.match(n)
    if mapping and not re.search(r"\s(?:por|by|par|pela)\s", n):
        return None  # las comparaciones de imágenes y coberturas tienen otras reglas
    shift = SHIFT.match(n)
    start = shift or mapping or START.match(n)
    if not start:
        return None
    help_text = SHIFT_HELP if shift else EXAMPLE
    rest = n[start.end():].strip(" .?!")
    terms = re.split(r"\s+(?:por|by|par|pela)\s+", rest, maxsplit=1)
    names = re.split(r"\s+(?:con|y|with|and|com|e|avec|et)\s+", terms[0], maxsplit=1)
    if len(terms) != 2 or len(names) != 2:
        return _ask(help_text)
    if shift:
        matched = re.fullmatch(r"(.+?),?\s+(?:mas de|over|mais de|plus de|umbral)\s+"
                               r"(\d{1,9}(?:[.,]\d{1,6})?)\s*(?:m|metros?|metres?|meters?)", terms[1])
        if not matched:
            return _ask(SHIFT_HELP)
        args = [matched[1]]
        layers = _layers(context, "point")
    else:
        args = re.split(r",?\s+(?:campo|atributo|field|champ)\s+", terms[1], maxsplit=1)
        if len(args) != 2:
            return _ask(EXAMPLE)
        layers = [l for l in _layers(context) if l["kind"] != "raster"]
    found = [[l["id"] for l in layers if normalize(l["name"]) == name.strip(' "«»')] for name in names]
    if any(len(ids) != 1 for ids in found) or found[0] == found[1]:
        return _ask("Elige dos capas o tablas locales distintas, sin filtros y sin nombres ambiguos.")
    a, b = found[0][0], found[1][0]
    columns = []
    for arg in args:
        pairs = [[f for f in _fields(context, lid) if normalize(f) == arg.strip(' "«»')] for lid in (a, b)]
        if len(pairs[0]) != 1 or pairs[0] != pairs[1]:
            return _ask(help_text)
        columns.append(pairs[0][0])
    if shift:
        draw = shift["map"] is not None
        tool = "map_point_shifts" if draw else "measure_point_shifts"
        message = ("Propongo líneas temporales de la posición anterior a la nueva." if draw else
                   "Mido las diferencias de posición en el plano.")
        params = dict(before=a, after=b, key=columns[0], threshold_m=float(matched[2].replace(",", ".")))
        return _plan(message, [{"tool": tool, "args": params}])
    if columns[0] == columns[1]:
        return _ask(EXAMPLE)
    tool = "map_version_changes" if mapping else "compare_versions"
    message = ("Propongo una capa temporal con la clave y los valores anterior y nuevo." if mapping else
               "Comparo las versiones sin editar los originales.")
    return _plan(message, [{"tool": tool, "args": dict(before=a, after=b, key=columns[0], field=columns[1])}])
