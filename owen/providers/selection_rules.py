"""Reglas de lo seleccionado y de las capas temporales (fallos reales de Chuy, 15-dic-2026):

- «la cuadrícula seleccionada de la capa índices conviértela en un polígono independiente», «tengo mi capa índices,
  el atributo seleccionado conviértelo en una capa» → extract_to_new_layer(only_selected) (antes: la cuadrícula
  del layout o add_points_from_table con argumentos inventados).
- «el ráster recórtalo por máscara con índices, el atributo seleccionado» → clip_layer(where="seleccion") (antes:
  un algoritmo inventado «native:recortar_por_mascara»).
- «haz permanentes las capas que tengo temporales» → make_layers_permanent (antes: list_layers con only_temp).

Texto ya sin acentos (`n`). Sólo español: en/pt/fr llegan por la traducción del modelo."""

import re

from ..core import gis_knowledge as gk
from ..core.text import normalize

_SEL = re.compile(r"\b(?:seleccionad[oa]s?|lo seleccionado|la seleccion|seleccion actual|que seleccione|"
                  r"que tengo seleccionad[oa]s?|marcad[oa]s?)\b")
_TO_LAYER = re.compile(
    r"\b(?:conviert\w*|combiert\w*|convertir\w*|pasa\w*|haz\w*|hazme|crea\w*|genera\w*|extrae\w*|saca\w*|separa\w*|"
    r"guarda\w*|exporta\w*|vuelve\w*|copia\w*)\b.{0,40}\b(?:capa|capas|poligonos?|shape|shp|archivo|"
    r"independiente|aparte|nueva|layer)\b|"
    r"\b(?:capa|poligono) (?:nueva|independiente|aparte)\b")
_CLIP = re.compile(r"\b(?:recort\w*|cort\w*|clip\w*|extrae\w*)\b")
_MASK = re.compile(r"\b(?:mascara|mascaras|mask|contorno|limite)\b")
_PERMANENT = re.compile(r"\b(?:permanente?s?|hazl[ao]s? permanentes?|guard\w*|salv\w*|export\w*)\b")
_TEMP = re.compile(r"\b(?:temporal(?:es)?|en memoria|scratch|memory|sin guardar)\b")
_FILE_WORDS = re.compile(r"\b(?:shp|shapefile|geojson|kml|csv|excel|xlsx|gpkg|geopackage)\b")


def _layers(context):
    return gk.context_layers(context) if context else []


def _selected_ids(context):
    return {m.group("id") for m in re.finditer(r"^- .+? \[id=(?P<id>[^\]]+)\] .*\b\d+ seleccionadas\b",
                                               context or "", re.M)}


def _selection_layer(n, context, layers):
    """La capa con la selección: la que nombra la frase; si no, la única con entidades seleccionadas; si no, la
    activa. None si no se sabe."""
    vectors = [l for l in layers if l["kind"] != "raster"]
    named = gk.mentioned_layers(n, vectors)
    if named:
        return named[0]
    sel = [l for l in vectors if l["id"] in _selected_ids(context)]
    if len(sel) == 1:
        return sel[0]
    active = gk.active_layer(context)
    return next((l for l in vectors if l["id"] == active), None)


def _plan(message, steps):
    return "plan", {"message": message, "steps": steps}


def selection_to_layer_intent(text, n, context=None):
    """«lo seleccionado de la capa X conviértelo en una capa (independiente)»."""
    if not (_SEL.search(n) and _TO_LAYER.search(n)) or _CLIP.search(n) and _MASK.search(n):
        return None
    if _FILE_WORDS.search(n):
        return None          # «exporta lo seleccionado a shapefile»: export_layer (otra regla)
    layers = _layers(context)
    lyr = _selection_layer(n, context, layers)
    if lyr is None:
        if layers and not _selected_ids(context):
            return ("ask_info", {"message": "No hay nada seleccionado en ninguna capa. Selecciona las entidades "
                                            "(herramienta Seleccionar, la tabla de atributos o pídemelo, p. ej. "
                                            "«selecciona los ríos perennes») y vuelve a pedírmelo."})
        return None
    if lyr["id"] not in _selected_ids(context) and _selected_ids(context):
        return None          # nombra una capa sin selección y hay selección en otra: mejor que decida el modelo
    if not _selected_ids(context):
        return ("ask_info", {"message": "«%s» no tiene nada seleccionado. Selecciona las entidades (herramienta "
                                        "Seleccionar o clic en la tabla de atributos) y vuelve a pedírmelo." % lyr["name"]})
    return _plan("Copio lo seleccionado de «%s» a una capa nueva (la original no cambia)." % lyr["name"],
                 [{"tool": "extract_to_new_layer",
                   "args": {"layer": lyr["id"], "only_selected": True,
                            "output_name": "Selección de %s" % lyr["name"]}}])


def clip_selected_intent(text, n, context=None):
    """«el ráster recórtalo por máscara con índices, el atributo seleccionado»."""
    if not (_CLIP.search(n) and _SEL.search(n)):
        return None
    if not (_MASK.search(n) or re.search(r"\b(?:con|por)\b", n)):
        return None
    layers = _layers(context)
    if not layers:
        return None
    masks = [l for l in layers if l["kind"] == "polygon"]
    mask = None
    named = gk.mentioned_layers(n, masks)
    if named:
        mask = named[0]
    else:
        sel = [l for l in masks if l["id"] in _selected_ids(context)]
        mask = sel[0] if len(sel) == 1 else None
    if mask is None:
        return None
    others = [l for l in layers if l["id"] != mask["id"]]
    raster_word = re.search(r"\b(?:raster|imagen|mde|dem|mdt|modelo digital|ortofoto|landsat|sentinel)\b", n)
    named_t = [l for l in gk.mentioned_layers(n, others)]
    if named_t:
        target = named_t[0]
    else:
        pool = [l for l in others if l["kind"] == "raster"] if raster_word else others
        active = gk.active_layer(context)
        act = [l for l in pool if l["id"] == active]
        if act:
            target = act[0]
        elif len(pool) == 1:
            target = pool[0]
        else:
            if not pool:
                return None
            return ("ask_info", {"message": "¿Cuál capa recorto con lo seleccionado de «%s»? Encontré varias: %s."
                                            % (mask["name"], ", ".join("«%s»" % l["name"] for l in pool[:6]))})
    if not _selected_ids(context) or mask["id"] not in _selected_ids(context):
        return ("ask_info", {"message": "«%s» no tiene nada seleccionado. Selecciona la(s) carta(s) o polígonos "
                                        "y vuelve a pedírmelo." % mask["name"]})
    return _plan("Recorto «%s» con lo seleccionado de «%s»." % (target["name"], mask["name"]),
                 [{"tool": "clip_layer", "args": {"layer": target["id"], "mask": mask["id"], "where": "seleccion"}}])


def permanent_intent(text, n, context=None):
    """«haz permanentes las capas temporales», «guarda las capas temporales»."""
    if not (_TEMP.search(n) and _PERMANENT.search(n)):
        return None
    if re.search(r"\b(?:proyecto|project)\b", n) and not re.search(r"\bcapas?\b", n):
        return None          # «guarda el proyecto»
    if _FILE_WORDS.search(n) and not re.search(r"\bgpkg|geopackage\b", n):
        return None          # «exporta la capa temporal a shapefile»: export_layer
    args = {}
    layers = _layers(context)
    named = gk.mentioned_layers(re.sub(r"\b(?:capas?|temporal(?:es)?)\b", " ", n), layers) if layers else []
    if named and not re.search(r"\b(?:todas|las capas|mis capas|las que)\b", n):
        args["layers"] = [l["id"] for l in named]
    what = ", ".join("«%s»" % l["name"] for l in named) if "layers" in args else "las capas temporales"
    return _plan("Hago permanentes %s: las vectoriales a un GeoPackage y los ráster a GeoTIFF, con el mismo "
                 "nombre y estilo." % what, [{"tool": "make_layers_permanent", "args": args}])


def selection_intent(text, n, context=None):
    """Las tres en orden: recortar con lo seleccionado, lo seleccionado a capa nueva, capas temporales."""
    n = normalize(n)
    return clip_selected_intent(text, n, context) or selection_to_layer_intent(text, n, context) or \
        permanent_intent(text, n, context)
