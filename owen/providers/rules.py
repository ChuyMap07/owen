"""Motor de reglas: entiende las órdenes GIS más comunes SIN modelo (0 MB, instantáneo).

Habla el mismo protocolo JSON que el modelo, así que el resto del sistema no distingue
quién respondió. El proveedor híbrido lo usa primero y sólo recurre al modelo cuando
la petición no encaja en ninguna regla (o es compuesta/compleja).
"""

import json
import re

from ..core.designer import in_designer
from ..core.paper import ALIASES, PAPER_SIZES, parse_orientation, parse_paper
from ..core.text import COLORS, normalize, parse_color
from .base import ModelProvider

_ART = r"(?:a\s+|al\s+|el\s+|la\s+|los\s+|las\s+)?"
_END = r"\s*[.!?]*$"
_COLOR = r"(?P<color>#[0-9a-f]{3,8}|%s)" % "|".join(
    re.escape(c) for c in sorted(COLORS, key=len, reverse=True))
_VERBS = (r"selecciona|pinta|colorea|filtra|crea|creame|haz|hazme|extrae|acercate|zoom|muestra|oculta|"
          r"busca|genera|exporta|saca|calcula|cambia|pon|ponle|agrega|anade")

# (intención, expresión regular). El orden importa: lo más específico primero.
_PATTERNS = [
    ("undo", re.compile(r"^(?:por favor\s+)?(deshaz|deshacer|revierte|revertir|regresa|vuelve atras)\b")),
    ("buffer", re.compile(r"\b(?:buffer|area de influencia|zona de influencia|radio)\s+(?:de\s+)?"
                          r"(?P<dist>\d+(?:[.,]\d+)?)\s*(?P<unit>km|kilometros?|m|metros?)\s+"
                          r"(?:a|alrededor de|para|de|en|sobre)\s+" + _ART + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("remove_labels", re.compile(r"\b(?:quita|elimina|borra|desactiva|apaga)\s+(?:las\s+)?etiquetas\s+(?:de\s+)?"
                                 + _ART + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("labels", re.compile(r"\b(?:etiqueta|rotula)\s+" + _ART + r"(?:capa\s+)?(?P<layer>.+?)\s+(?:con|por|usando)\s+"
                          r"(?:el\s+|la\s+|su\s+|sus\s+)?(?:campo\s+|columna\s+)?(?P<field>[\w]+)" + _END)),
    ("labels", re.compile(r"\b(?:pon|ponle|agrega|anade|activa)\s+(?:las\s+)?etiquetas\s+(?:de|con)\s+(?:el\s+)?"
                          r"(?:campo\s+|columna\s+)?(?P<field>[\w]+)\s+(?:a|en)\s+" + _ART + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("graduated", re.compile(r"\b(?:graduad[ao]|coropletas?|gradua)\b.*?\b(?:de|a|en|para)\s+" + _ART
                             + r"(?:capa\s+)?(?P<layer>[\w ]+?)\s+(?:por|con|usando|segun)\s+(?:el\s+)?(?:campo\s+)?"
                             r"(?P<field>\w+)(?:\s+(?:en|con)\s+(?P<classes>\d+)\s+clases)?" + _END)),
    ("categorized", re.compile(r"\b(?:categoriza|colorea|pinta|clasifica|simbologia categorizada de|estilo categorizado de)"
                               r"\s+" + _ART + r"(?:capa\s+)?(?P<layer>.+?)\s+(?:por|segun)\s+(?:el\s+|la\s+)?"
                               r"(?:campo\s+|columna\s+|tipo de\s+)?(?P<field>\w+)" + _END)),
    ("remove_layer", re.compile(r"\b(?:elimina|quita|borra|remueve)\s+(?:la\s+)?capa\s+(?P<layer>.+?)" + _END)),
    ("zoom_layer", re.compile(r"\b(?:zoom|acercate|acerca|ve|centra|muestrame|enfoca)\b.*?\bla capa\s+(?P<layer>.+?)" + _END)),
    ("clear_filter", re.compile(r"\b(?:quita|elimina|borra|limpia)\s+(?:el\s+)?filtro\s+(?:de\s+)?" + _ART
                                + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("layer_color", re.compile(r"\b(?:pinta|colorea|cambia el color de)\s+(?:toda\s+)?la capa\s+(?P<layer>.+?)"
                               r"(?:\s+(?:de|en|a))?\s+(?:color\s+)?" + _COLOR + _END)),
    ("extract", re.compile(r"\bselecciona(?:r)?\s+" + _ART + r"(?P<what>.+?)\s+y\s+(?:luego\s+|despues\s+)?"
                           r"(?:crea|creame|haz|hazme|hazla|hazlo|genera|generame|exporta|extrae|saca|sacame|"
                           r"sacala|ponla|ponlo|pasala|conviertela|guardala|mandala)\b.*\bcapa\b")),
    ("extract", re.compile(r"\b(?:crea|creame|haz|hazme|genera|generame|exporta|extrae|saca|sacame)\s+"
                           r"(?:una\s+)?(?:nueva\s+)?capa\s+(?:nueva\s+)?(?:solo\s+|solamente\s+|unicamente\s+)?"
                           r"(?:con|de|para)\s+" + _ART + r"(?P<what>.+?)" + _END)),
    ("extract", re.compile(r"\b(?:extrae|separa|saca)\s+" + _ART + r"(?P<what>.+?)\s+(?:a|en|como)\s+"
                           r"(?:una\s+)?(?:nueva\s+)?capa" + _END)),
    ("paint", re.compile(r"\b(?:pinta|pintar|colorea|colorear|resalta|resaltar|marca|marcar)(?:me)?\s+" + _ART +
                         r"(?P<what>.+?)(?:\s+(?:de|en|con))?\s+(?:(?:el\s+)?color\s+)?" + _COLOR + _END)),
    ("hide", re.compile(r"\b(?:oculta|ocultar|esconde|apaga|desactiva)\s+" + _ART + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("show_layer", re.compile(r"\b(?:muestra|mostrar|enciende|prende|activa)\s+la capa\s+(?P<layer>.+?)" + _END)),
    ("filter", re.compile(r"\b(?:filtra|filtrar|deja solo|muestra solo|muestrame solo)\s+" + _ART
                          + r"(?P<what>.+?)" + _END)),
    ("count", re.compile(r"\bcuant[oa]s\s+(?:entidades|elementos|registros|objetos|features)?\s*"
                         r"(?:hay en|tiene)\s+" + _ART + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("fields", re.compile(r"\b(?:que\s+)?(?:campos|atributos|columnas)\s+(?:tiene|hay en|de)\s+" + _ART
                          + r"(?:capa\s+)?(?P<layer>.+?)" + _END)),
    ("list_layers", re.compile(r"\b(?:que|cuales|lista|listar|muestra|muestrame|dime)\b.*\bcapas\b|^capas" + _END)),
    ("select", re.compile(r"\bselecciona(?:r)?\s+" + _ART + r"(?P<what>.+?)" + _END)),
    ("zoom", re.compile(r"\b(?:acercate|acerca|zoom|ve|ir|vamos|llevame|muestrame|centra|ubica|encuentra|busca|enfoca)\b"
                        r"(?:\s+(?:el mapa (?:a|en|hacia|al)|a|en|al))?\s+" + _ART + r"(?P<what>.+?)" + _END)),
]

_EARLIER_VERB = re.compile(r"^(?:%s|etiqueta|rotula|simboliza|clasifica|recorta|cuenta|calcula|interpola)\w*\b"
                           % _VERBS)
_WHAT_INTENTS = ("paint", "filter", "select", "zoom", "extract")
_LAYER_PREFIX = re.compile(r"^(?:de|en|para|desde)\s+(?:mi|la|mis|las|esta)?\s*capa\s+(?:de\s+)?(?P<layer>.+?)"
                           r"\s*(?:,\s*|\s+(?=(?:%s)\b))" % _VERBS)
_LAYER_SUFFIX = re.compile(r"^(?P<what>.+?)\s+(?:en|de|del|desde)\s+(?:mi|la|esta)\s+capa\s+(?:de\s+)?(?P<layer>.+)$")
_TAIL = re.compile(r"[,;]?\s*(?:y\s+)?(?:manten|mantener|conserva|conservar|deja|dejando)\b.*$")
_COMPLEX = re.compile(r",|;|\b(?:y|luego|despues|ademas|tambien|pero)\s+(?:%s)\b|\b(?:donde|cuyo|cuya|mayor(?:es)?|menor(?:es)?|"
                      r"mas de|menos de|entre|que tengan|que tenga)\b|\b(?:mas|menos)\s+(?:poblad\w*|grandes?|"
                      r"extens\w*|pequen\w*|chic\w*|larg\w*|cort\w*|alt[oa]s?|baj[oa]s?|cercan\w*|lejan\w*)\b" % _VERBS)

_LAYOUT_WORDS = re.compile(r"\b(?:layout|layouts|diseno|composicion|composiciones|hoja|pagina|lamina|plancha|"
                           r"guias?|lineas? guias?)\b")
_PAPER = re.compile(r"\b(?P<paper>%s)\b" % "|".join(
    re.escape(k) for k in sorted(set(ALIASES) | set(PAPER_SIZES), key=len, reverse=True)))
_GUIDES = re.compile(r"\bguias?\b(?P<seg>.*(?:mm|milimetros?|cm|centimetros?))\b"
                     r"|(?P<pre>\d+(?:[.,]\d+)?\s*(?:mm|milimetros?|cm|centimetros?))\s+(?:de\s+)?guias?\b")
_NUM_UNIT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(mm|milimetros?|cm|centimetros?)?\b")


def _guide_offsets(seg):
    """Medidas de «guías de 1 cm», «2 y 6 mm», «1.5 cm y 5 mm» → lista en mm.
    Un número sin unidad toma la siguiente unidad escrita («2 y 6 mm» = 2 mm y 6 mm)."""
    out, pending = [], []
    for num, unit in _NUM_UNIT.findall(seg):
        pending.append(float(num.replace(",", ".")))
        if unit:
            k = 10.0 if unit.startswith("c") else 1.0
            out += [v * k for v in pending]
            pending = []
    return out
_EDGE_WORDS = {"top": ("arriba", "superior"), "bottom": ("abajo", "inferior"),
               "left": ("izquierd",), "right": ("derech",)}


def _layout_intent(n):
    if not _LAYOUT_WORDS.search(n):
        return None
    groups = {}
    paper = _PAPER.search(n)
    if paper and parse_paper(paper.group("paper")):
        groups["size"] = paper.group("paper")
    orient = parse_orientation(n)
    if orient:
        groups["orientation"] = orient
    g = _GUIDES.search(n)
    if g:
        nums = _guide_offsets(g.group("seg") or g.group("pre"))
        if nums:
            groups["offsets"] = nums
            if not re.search(r"\b(?:todas?|todos|cada)\b", n):
                edges = [e for e, words in _EDGE_WORDS.items() if any(w in n for w in words)]
                if edges:
                    groups["edges"] = edges
    if re.search(r"\b(?:crea|creame|nuevo|nueva|haz|hazme|genera)\b.*\b(?:layout|diseno|composicion)\b", n):
        groups["create"] = True
    elif re.search(r"\b(?:abre|abreme|abrir|muestrame|ensename)\b.*\b(?:layout|diseno|composicion)\b", n):
        groups["open"] = True
    if not ({"size", "offsets", "create", "open"} & set(groups)):
        return None
    return groups


_RENAME = re.compile(r"\b(?:renombra(?:r|me)?|cambia(?:r|le)?\s+(?:el\s+)?nombre\s+(?:a|de|del|al)|"
                     r"ponle\s+(?:de|por)\s+nombre\s+(?:a|al))\s+(?:el\s+|la\s+|mi\s+|al\s+)?"
                     r"(?P<kind>layout|diseno|composicion|lienzo|capa|proyecto)\b")
_NEW_NAME = re.compile(r"(?:\s(?:a|por|como|que se llame|llamado)\s+)[\"'«“]?(?P<new>[^\"'»”]+?)[\"'»”]?\s*[.!?]*$",
                       re.IGNORECASE)
_QUOTED = re.compile(r"[\"'«“](?P<q>[^\"'»”]+)[\"'»”]")


def _rename_intent(text, n):
    m = _RENAME.search(n)
    if not m:
        return None
    quoted = _QUOTED.findall(text)
    kind = {"capa": "layer", "proyecto": "project", "lienzo": "view"}.get(m.group("kind"), "layout")
    if len(quoted) >= 2:
        return {"kind": kind, "old": quoted[0], "new": quoted[-1]}
    nm = _NEW_NAME.search(text)
    if not nm:
        return None
    new = nm.group("new").strip()
    # Nombre anterior: lo que hay entre el tipo y " a <nuevo>" (en el texto normalizado).
    rest = n[m.end():]
    old = re.sub(r"\s(?:a|por|como|que se llame|llamado)\s+.*$", "", " " + rest).strip()
    old = re.sub(r"^(?:de\s+|llamad[oa]\s+)", "", old).strip()
    return {"kind": kind, "old": old or None, "new": new}


_EXPORT = re.compile(r"\b(?:exporta(?:r|me|lo)?|guarda(?:r|me|lo)?|imprime|imprimir|saca(?:me)?)\b.*?"
                     r"\b(?P<fmt>pdf|png|jpg|jpeg|svg|imagen)\b")
_ADD_VERB = re.compile(r"\b(?:agrega(?:le)?|anade(?:le)?|pon(?:le)?|inserta(?:le)?|mete(?:le)?|incluye|coloca)\b")
_ELEMENTS = {"legend": r"\bleyenda\b", "scalebar": r"\b(?:escala|barra de escala)\b",
             "north": r"\b(?:norte|flecha de norte|rosa de los vientos)\b", "title": r"\btitulo\b",
             "map": r"\b(?:un|el)\s+mapa\b"}
_TITLE_TEXT = re.compile(r"t[ií]tulo\s+(?:que\s+diga\s+|con\s+el\s+texto\s+|de\s+)?[\"'«“]?(?P<t>[^\"'»”,]+?)"
                         r"[\"'»”]?\s*(?:,|\s+y\s+(?:una?\s+)?(?:leyenda|escala|norte|barra)|[.!?]*$)", re.IGNORECASE)


def _elements_intent(text, n, designer=False):
    if not _ADD_VERB.search(n) and not re.search(
            r"\b(?:crea|creame|haz|hazme|genera|arma|armame|prepara)\b.*\b(?:layout|composicion|lamina|plancha)\b"
            r".*\b(?:con|que tenga|incluyendo)\b", n):
        return None
    found = [k for k, rx in _ELEMENTS.items() if re.search(rx, n)]
    if not found or (found == ["map"] and not designer and not _LAYOUT_WORDS.search(n)):
        return None
    if found == ["title"] and "proyecto" in n:
        return None
    groups = {"elements": found}
    if "title" in found:
        t = _TITLE_TEXT.search(text)
        groups["title_text"] = t.group("t").strip() if t else None
    return groups



# ----------------------------------------------------------- intenciones con capa activa
_ACTIVE = re.compile(r"\b(?:mi capa|esta capa|esa capa|(?:la )?capa activa|capa actual|"
                     r"(?:la )?capa (?:que|qe|q) tengo|(?:la )?capa seleccionada|"
                     r"(?:la )?capa de(?:l)? (?:este|mi) lienzo|este lienzo)\b")
_FILLER = re.compile(r"\b(?:por favor|porfa|oye|owen|gracias|crea(?:le|me)?|haz(?:le|me)?|genera(?:le|me)?|"
                     r"saca(?:le|me)?|calcula(?:le|me)?|aplica(?:le)?|obten|obtener|quiero|necesito|puedes|podrias|"
                     r"un|una|unos|unas|el|la|los|las|lo|de|del|a|al|en|para|sobre|alrededor|que|tengo|capa|capas|"
                     r"mi|mis|esta|este|con|todo|todos|todas|cada|uno|y|me)\b")
_BUFFER_WORD = re.compile(r"\b(?:buffers?|bufers?|bufer|area de influencia|zona de influencia|zona buffer)\b")
_DIST = re.compile(r"(?P<dist>\d+(?:[.,]\d+)?)\s*(?P<unit>kilometros?|kms?|metros?|mts?|m)\b")
_VIEWS = re.compile(r"\b(?:lienzos?|vistas? de mapa|vistas? del mapa|canvas)\b")
_BASEMAP = re.compile(r"\b(?:mapa base|mapas base|mapa de fondo|basemap|quick ?map ?services?|quickmapservices|qms|"
                      r"openstreetmap|osm|satelit\w*|ortofoto|mapa mundial|google(?: maps)?|esri|carto|opentopomap|"
                      r"open ?topo ?map|bing|national geographic)\b")
_LOAD = re.compile(r"\b(?:carga|cargar|cargame|agrega|anade|abre|pon|ponme|trae|muestra|quiero)\b")
_PRETTY = re.compile(r"\b(?:bonit\w*|lind\w*|atractiv\w*|profesional|buen diseno|buen estilo|mejor diseno|"
                     r"que se vea bien|se vea mejor|elegante|estetic\w*)\b")
_GRID = re.compile(r"\b(?:cuadricula|reticula|grid|malla de coordenadas|cuadro de coordenadas|coordenadas al mapa)\b")


def _layer_phrase(n, *strip):
    """Capa a la que se refiere la petición: 'capa activa' o el texto que queda al quitar el resto."""
    if _ACTIVE.search(n):
        return "capa activa"
    rest = n
    for rx in strip:
        rest = rx.sub(" ", rest)
    rest = re.sub(r"\b\w+(?:ale|ele|nle|zle)\b", " ", rest)  # imperativos: asígnale, ponle, hazle
    rest = _FILLER.sub(" ", rest)
    rest = re.sub(r"[^\w ]", " ", rest)
    rest = " ".join(rest.split())
    return rest or "capa activa"


_SEL_LOC = re.compile(r"\bselecciona\w*\b.*\b(?:que (?:esten|estan|caen|caigan|quedan)\s+(?:dentro|adentro)|dentro de|"
                      r"que (?:tocan|toquen|intersectan|intersecten|cruzan|crucen)|fuera de|cerca de)\b")
_PRED_WORDS = (("fuera", "fuera"), ("toc", "toca"), ("cruz", "cruza"), ("dentro", "dentro"), ("intersect", "intersecta"))
_EXPORT_LAYER = re.compile(r"\b(?:exporta|exportar|guarda|guardar|salva|salvar)\b.*\b(?P<fmt>shapefile|shp|geopackage|gpkg|"
                           r"geojson|json|kml|csv|excel|xlsx)\b")


def _select_location_intent(n, context):
    if not _SEL_LOC.search(n) or "cerca de" in n:
        return None
    from ..core import gis_knowledge as gk
    named = [l for l in gk.mentioned_layers(n, gk.context_layers(context)) if l["kind"] != "raster"]
    if len(named) < 2:
        return None
    predicate = next(p for word, p in _PRED_WORDS if word in n) if any(w in n for w, _p in _PRED_WORDS) \
        else "intersecta"
    return "select_location", {"layer": named[0]["id"], "other_layer": named[1]["id"], "predicate": predicate}


def _export_layer_intent(n, context):
    m = _EXPORT_LAYER.search(n)
    if not m:
        return None
    from ..core import gis_knowledge as gk
    named = [l for l in gk.mentioned_layers(n, gk.context_layers(context)) if l["kind"] != "raster"]
    layer = named[0]["id"] if named else (gk.active_layer(context) if _ACTIVE.search(n) else None)
    if layer is None:
        return None
    fmt = {"shapefile": "shp", "geopackage": "gpkg", "json": "geojson", "excel": "xlsx"}.get(m.group("fmt"),
                                                                                         m.group("fmt"))
    return "export_layer", {"layer": layer, "format": fmt, "only_selected": "seleccion" in n}


_VIEW = re.compile(r"\b(?:a la vista|la vista actual|en la vista|lo que se ve|que se ve|(?:a la|en|en la) pantalla|"
                   r"al encuadre|a la extension actual|al area visible|a lo visible)\b")


_TERRAIN_ALGS = ("native:slope", "native:hillshade", "gdal:contour", "native:aspect", "gdal:slope", "gdal:hillshade",
                 "gdal:aspect", "native:ruggednessindex")
_DERIVED = re.compile(r"\b(?:pendientes?|sombreado|hillshade|slope|aspecto|orientacion|curvas|rugosidad)\b")


def _knowledge_intent(text, n, context):
    """Geoprocesos del diccionario (core/gis_knowledge) con las capas resueltas por contexto."""
    from ..core import gis_knowledge as gk
    hit = gk.match(n)
    if not hit:
        return None
    # Peticiones encadenadas («…y clasifícala», «…y luego…»): mejor que las planee el modelo.
    if _COMPLEX.search(n) or re.search(r"\b(?:y|luego|despues|ademas)\s+(?:\w+(?:la|lo|le|las|los)|luego|despues|"
                                       r"tambien|ponle|pintala|clasifica\w*)\b", n):
        return None
    if re.match(r"(?:etiquet|rotul|simboliz|estiliz|filtr|ocult|renombr|elimin|borr|quit|exporta|zoom|acerc|"
                r"selecciona|pinta|colorea)\w*\b", n):
        return None     # «etiqueta las curvas de nivel…» actúa sobre una capa, no crea curvas nuevas
    if re.match(r"(?:pon\w*|agrega\w*|anade\w*|muestra\w*|activa\w*)\s+(?:\w+\s+){0,2}(?:etiquetas?|rotulos?|"
                r"nombres?)\b|(?:cuant[oa]s?|que tantos?|numero de)\b", n):
        return None     # «ponle etiquetas a las curvas…», «¿cuántas curvas de nivel hay?»: es sobre una capa
    alg0 = hit[0]
    if alg0 == "gdal:contour" and context and not re.search(
            r"\b(?:genera\w*|crea\w*|haz|hazme|haga|hacer|calcula\w*|saca\w*|obten\w*|extrae\w*|traza\w*|"
            r"dibuja\w*|deriva\w*|construye\w*|cada \d+|a partir|del (?:mde|dem|cem|raster)|intervalo)\b", n) and \
            any(l["kind"] != "raster" and "curva" in normalize(l["name"]) for l in gk.context_layers(context)):
        return None     # «pinta las curvas de nivel…» con una capa de curvas cargada: es esa capa
    if re.search(r"\b(?:mapa base|mapas base|basemap|mapa de fondo)\b", n):
        return None     # «mapa base de relieve sombreado de Esri» no es un sombreado del MDE
    alg, label, kind, num, roles = hit
    if kind == "raster" and context:
        # «¿cuántos elementos tiene la capa Curvas de nivel F14B24?»: «curvas de nivel» es el NOMBRE de una capa
        # vectorial, no pedir curvas de un MDE
        rest = n
        for lay in sorted(gk.mentioned_layers(n, [l for l in gk.context_layers(context) if l["kind"] != "raster"]),
                          key=lambda l: -len(l["name"])):
            rest = rest.replace(normalize(lay["name"]), " ")
        if rest != n and not gk.match(rest):
            return None
    if _CHAINED.search(n) or (alg == "native:dissolve" and (_BUFFER_WORD.search(n) or _AROUND.search(n))):
        return None
    if kind == "raster" and re.search(r"\b(?:solo|solamente|unicamente) (?:dentro|en)\b|\bdentro de\b|\brecort", n):
        return None     # «pendiente solo dentro de la cuenca»: recortar y luego calcular, lo planea el modelo
    layers = gk.context_layers(context)
    params = {}
    if kind in ("one", "points"):
        allow_raster = alg == "native:reprojectlayer"
        named = [l for l in gk.mentioned_layers(n, layers) if allow_raster or l["kind"] != "raster"]
        if named:
            params["INPUT"] = named[0]["id"]
        else:
            phrase = _layer_phrase(n, gk.synonyms_for_compiled(alg))
            phrase = re.split(r"\b(?:que|para|con|y)\b", phrase)[0].strip() or "capa activa"
            params["INPUT"] = gk.active_layer(context) if phrase == "capa activa" and gk.active_layer(context) \
                else phrase
    elif kind in ("two", "mask") and alg in ("native:clip", "gdal:cliprasterbymasklayer") and _VIEW.search(n):
        named = gk.mentioned_layers(n, layers)
        if not named and kind == "mask":
            named = [l for l in layers if l["kind"] == "raster"][:1] if \
                len([l for l in layers if l["kind"] == "raster"]) == 1 else []
        if not named:
            return None
        return ("geoproc", {"algorithm": "gdal:cliprasterbymasklayer" if named[0]["kind"] == "raster"
                            else "native:clip", "label": "Recortar a la vista",
                            "params": {"INPUT": named[0]["id"], "MASK" if named[0]["kind"] == "raster"
                                       else "OVERLAY": "vista"}})
    elif kind in ("two", "mask"):
        if alg == "native:countpointsinpolygon":
            # «cuenta las escuelas por tipo» es un resumen por campo, no un conteo en polígonos: lo que sigue a
            # «por / en cada» debe ser una capa de polígonos.
            tail = re.split(r"\b(?:en cada|por cada|dentro de cada|por)\b", n, 1)[-1]
            polys = [l for l in layers if l["kind"] == "polygon"]
            if not polys or not gk.mentioned_layers(tail, polys):
                return None
        assigned = gk.assign_two_layers(n, layers, roles, alg) if layers else None
        if not assigned:
            return None  # papeles dudosos: mejor que decida el modelo
        params.update(assigned)
    elif kind == "merge":
        named = [l for l in gk.mentioned_layers(n, layers) if l["kind"] != "raster"]
        if len(named) < 2:
            return None
        params["LAYERS"] = [l["id"] for l in named]
    elif kind == "raster":
        rasters = [l for l in layers if l["kind"] == "raster"]
        named = [l for l in gk.mentioned_layers(n, rasters)]
        if alg in _TERRAIN_ALGS:
            # «calcula la pendiente» no es «la capa Pendiente de MDE…»: un producto derivado sólo cuenta si se
            # nombra completo
            named = [l for l in named if not _DERIVED.search(normalize(l["name"])) or normalize(l["name"]) in n]
        pick = named[0] if named else (rasters[0] if len(rasters) == 1 else None)
        if pick is None and alg in _TERRAIN_ALGS:
            # varios ráster pero uno solo es el MDE (los demás son su pendiente, sombreado…)
            dems = [l for l in rasters if re.search(r"\b(?:mde|dem|cem|mdt|dtm|srtm|elevaci\w*|altitud\w*|alos)\b",
                                                      normalize(l["name"])) and not _DERIVED.search(normalize(l["name"]))]
            pick = dems[0] if len(dems) == 1 else None
        if pick is None:
            return ("ask_info", {"message": "¿Sobre qué ráster (DEM) lo calculo?" if rasters else
                                 "No hay ninguna capa ráster (DEM) en el proyecto; carga una primero."})
        params["INPUT"] = pick["id"]
    if num:
        pname, ptype = num
        value = gk.numeric_value(n, ptype)
        if value is None:
            question = {"dist": "¿Con qué valor (distancia/intervalo, p. ej. 100 m)?",
                        "count": "¿Cuántos?", "crs": "¿A qué SRC (p. ej. EPSG:6372 o UTM 14N)?"}[ptype]
            return ("ask_info", {"message": "Para «%s» necesito un dato: %s" % (label, question)})
        params[pname] = value
    params.update(_geo_options(alg, n))
    k = re.search(r"\b(?:en|con)\s+(\d{1,2}|tres|cuatro|cinco|seis|siete)\s+(?:clases|rangos|categorias|intervalos)\b", n)
    if alg == "native:slope" and k and context:
        # «mapa de pendientes en 5 clases»: la pendiente y luego reclasificarla
        kk = {"tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7}.get(k.group(1)) or int(k.group(1))
        dem = next((l for l in layers if l["id"] == params["INPUT"]), None)
        if dem is not None:
            unit = "porcentaje" if params.get("AS_PERCENT") or re.search(r"\b(?:porcentaje|por ciento|%)", n) \
                else "grados"
            return ("plan", {"message": "Calculo la pendiente de «%s» en %s y la reclasifico en %d clases." % (
                dem["name"], unit, kk), "steps": [
                {"tool": "slope", "args": {"dem": dem["id"], "unit": unit}},
                {"tool": "reclassify_raster", "args": {"layer": "Pendiente de %s" % dem["name"],
                                                       "breaks": "%d clases" % kk}}]})
    return ("geoproc", {"algorithm": alg, "label": label, "params": params})


def _geo_options(alg, n):
    """Opciones dichas en la frase: campo del conteo, sol del sombreado, pendiente en %, punto interior…"""
    opts = {}
    if alg == "native:countpointsinpolygon":
        m = re.search(r"\b(?:en (?:un|el) campo|campo (?:llamado|nuevo)?|columna)\s+(?:llamado\s+)?([a-z_][\w]*)", n)
        if m and m.group(1) not in ("nuevo", "llamado", "que"):
            opts["FIELD"] = m.group(1)
    elif alg == "native:hillshade":
        m = re.search(r"\bsol (?:a|en|al?)\s*(\d{1,3})\s*(?:grados|°)?|\bazimut\w*\s*(?:de\s*)?(\d{1,3})", n)
        if m:
            opts["AZIMUTH"] = int(m.group(1) or m.group(2))
        if re.search(r"\bmultidireccional\b", n):
            opts["MULTIDIRECTIONAL"] = True
        m = re.search(r"\bexagera\w*\s*(?:por\s*)?(\d+(?:[.,]\d+)?)\s*(?:x|veces)?", n)
        if m:
            z = float(m.group(1).replace(",", "."))
            opts["Z_FACTOR"] = int(z) if z.is_integer() else z
    elif alg == "native:slope":
        if re.search(r"\b(?:porcentaje|por ciento)\b|%", n):
            opts["UNIT"] = "porcentaje"
    elif alg == "native:centroids":
        if re.search(r"\b(?:dentro del poligono|caigan? dentro|punto interior|siempre dentro)\b", n):
            opts["INSIDE"] = True
    return opts


_AROUND = re.compile(r"\b(?:zona|area|franja|radio)\s+de\s+\d+(?:[.,]\d+)?\s*(?:kilometros?|kms?|metros?|mts?|m)\s+"
                     r"(?:alrededor|en torno|a la redonda)\b")
_BUFFER_DISSOLVE = re.compile(r"\b(?:une todo|unelo todo|un solo poligono|una sola (?:area|zona)|disuelt[oa]s?|"
                              r"disuelve(?:lo|los)?|sin traslapes?)\b")
_CHAINED = re.compile(r"\b(?:y|luego|despues)\s+(?:cuent\w*|cuenta\w*|calcula\w*|recorta\w*|selecciona\w*|saca\w*|"
                      r"pinta\w*|clasifica\w*|exporta\w*)\b|\?.+\b(?:haz|crea)\b")


def _special_intent(text, n, context=None):
    from .workflow_rules import workflow_intent
    return workflow_intent(text, n, context) or _special_rest(text, n, context)


def _special_rest(text, n, context=None):
    """Lo de _special_intent que va después de los flujos (ver priority.LEVELS["general"])."""
    if (_BUFFER_WORD.search(n) or _AROUND.search(n)) and not _CHAINED.search(n):
        d = _DIST.search(n)
        if d:
            clean = _BUFFER_DISSOLVE.sub(" ", _AROUND.sub(" ", n))
            return "buffer", {"dist": d.group("dist"), "unit": d.group("unit"),
                              "layer": _layer_phrase(clean, _BUFFER_WORD, _DIST, re.compile(r"\balrededor de\b")),
                              "dissolve": bool(_BUFFER_DISSOLVE.search(n))}
    sel = _select_location_intent(n, context)
    if sel:
        return sel
    exp = _export_layer_intent(n, context)
    if exp:
        return exp
    from .data_rules import data_intent
    data = data_intent(text, n, context)
    if data:
        return data
    geo = _knowledge_intent(text, n, context)
    if geo:
        return geo
    if _VIEWS.search(n) and not re.search(r"\b(?:renombra|nombre a|llamarse|se llame)\b.*\ba\b", n):
        which = "active" if re.search(r"\b(?:activo|actual|este|estoy)\b", n) else "all"
        return "views", {"which": which, "layers": bool(re.search(r"\bcapas?\b", n))}
    if _GRID.search(n):
        return "grid", {"style": "cruces" if "cruz" in n else "lineas"}
    if _BASEMAP.search(n) and (_LOAD.search(n) or n.startswith(("mapa base", "basemap"))):
        name = "openstreetmap"
        m = re.search(r"\b(?:mapa base|mapa de fondo|basemap|mapa|fondo)\s+(?:de\s+|del\s+|tipo\s+|con\s+)?"
                      r"(?:(?:la|el|las|los)\s+)?(?P<n>[a-z0-9][a-z0-9 ]{1,40}?)\s*(?:al fondo|de fondo|como fondo|"
                      r"por favor|en el mapa)?\s*[.!]*$", n)
        if m and m.group("n") not in ("base", "mapa", "fondo"):
            return "basemap", {"name": m.group("n").strip()}
        m = re.search(r"\b(google|bing|esri|carto|stamen|here|yandex|opentopo\w*)\s+([a-z ]{0,30}?)\s*"
                      r"(?:al fondo|de fondo|como fondo)?\s*[.!]*$", n)
        if m:       # «agrega google satélite»: el nombre tal cual (QuickMapServices lo puede tener)
            return "basemap", {"name": (m.group(1) + " " + m.group(2)).strip()}
        for word, key in (("satelit", "satelite"), ("ortofoto", "satelite"), ("topograf", "topografico"),
                          ("relieve", "topografico"), ("calles", "calles"), ("oscuro", "oscuro"), ("claro", "claro"),
                          ("gris", "gris"), ("mapa mundial", "mapa mundial"), ("opentopo", "opentopomap"),
                          ("open topo", "opentopomap"), ("national geographic", "national geographic"),
                          ("google", "google"), ("bing", "bing")):
            if word in n:
                name = key
                break
        return "basemap", {"name": name}
    if _PRETTY.search(n) and re.search(r"\b(?:simbolog\w*|estilo|diseno|colores|capa|mapa)\b", n):
        return "pretty", {"layer": _layer_phrase(n, _PRETTY, re.compile(
            r"\b(?:simbolog\w*|estilo|diseno|colores|asign\w*|dale|ponle|pon|bien)\b"))}
    if re.search(r"\b(?:carga|cargar|cargame|trae|traeme)\b", n) and re.search(r"\bcapas?\b", n):
        path = re.search(r"([a-zA-Z]:[\\/][^\s]+|/[^\s]+\.(?:shp|gpkg|geojson|json|kml|tif|tiff|csv))", text)
        return "load", {"path": path.group(1) if path else None,
                        "plugin": bool(re.search(r"\bcomplemento|plugin\b", n))}
    return None


def _concept_rule(text, n, context=None):
    from ..core.concepts import match as _concept
    concept = _concept(text)
    return ("concept", {"message": concept}) if concept else None


def _rename_rule(text, n, context=None):
    rename = _rename_intent(text, n)
    return ("rename", rename) if rename else None


def _designer_rule(text, n, context=None):
    from .designer_rules import designer_intent
    designer = designer_intent(text, n, context)
    return ("designer", {"message": designer[0], "steps": designer[1]}) if designer else None


def _planner_rule(text, n, context=None):
    from ..core.planner import plan_tasks
    plan = plan_tasks(text, context) if context is not None else None
    return ("workflow", plan) if plan else None


def normalize_request(text):
    """La petición como la leen las reglas: sin «Owen,», «por favor», saludos ni espacios de más."""
    n = _ASSISTANT_NAME.sub("", normalize(text))
    n = re.sub(r"[,;]?\s*\b(?:por favor|porfa|porfis|plis|please|gracias|muchas gracias)\b[,;]?", " ", n)
    n = re.sub(r"^(?:oye|hola|hey)\b[,\s]*", "", n.strip())
    return re.sub(r"[,;\s]+$", "", " ".join(n.split()))


_ASSISTANT_NAME = re.compile(r"^(?:oye\s+|hola\s+|hey\s+)?(?:owen|copiloto)\s*[,:]?\s*")


def parse_intent(text, context=None):
    """Devuelve (intención, grupos) o (None, None) si ninguna regla aplica."""
    n = normalize_request(text)
    from .priority import first
    found = first("general", text, n, context)     # qué regla gana: la tabla única de priority.py
    if found:
        return found
    m = _EXPORT.search(n)
    if m and not re.search(r"\bcapa\b", n):
        fmt = "png" if m.group("fmt") == "imagen" else m.group("fmt")
        return "export", {"format": fmt}
    elements = _elements_intent(text, n, in_designer(context))
    if elements:
        # «crea un layout carta con título, leyenda… y guías a 10 mm»: todo en un solo plan
        layout = _layout_intent(n) or {}
        if not in_designer(context) and context and "Layouts: ninguno" in context:
            layout.setdefault("create", True)     # no hay layout donde ponerlos: se crea primero
        if layout:
            elements["layout"] = layout
        return "layout_elements", elements
    layout = _layout_intent(n)
    if layout is None and in_designer(context):
        layout = _layout_intent("en el layout " + n)  # en el diseñador no hace falta decir «layout»
    if layout is not None:
        return "layout", layout
    layer_hint = None
    m = _LAYER_PREFIX.search(n)
    if m:
        layer_hint = m.group("layer").strip()
        n = n[m.end():].strip()
    n = _TAIL.sub("", n).strip()
    m = _SHOW_NAMED.search(n)
    if m:  # «prende los ríos»: sin decir «capa», sólo si nombra una capa del proyecto
        layer_id = _context_layer(m.group("layer"), context)
        if layer_id:
            return "show_layer", {"layer": layer_id}
    for intent, rx in _PATTERNS:
        m = rx.search(n)
        if not m:
            continue
        if intent in ("labels", "categorized", "graduated") and context and g_layer_unknown(m, context):
            return None, None   # «pon las etiquetas de municipios en negritas…»: no es «campo en capa»
        if intent not in ("extract", "undo") and m.start() > 0 and \
                _EARLIER_VERB.search(n[:m.start()]) and re.search(r"\b(?:y|luego|despues)\s*$|,\s*$",
                                                                  n[:m.start()].rstrip() + " "):
            return None, None   # «etiqueta las curvas… y muestra solo…»: dos órdenes, mejor el modelo
        groups = {k: (v or "").strip() for k, v in m.groupdict().items()}
        if "color" in groups and not parse_color(groups["color"]):
            continue
        if intent in _WHAT_INTENTS:
            what = groups["what"]
            sm = _LAYER_SUFFIX.search(what)
            if sm:
                what, layer_hint = sm.group("what").strip(), layer_hint or sm.group("layer").strip()
            # Peticiones compuestas o con condiciones: mejor que las resuelva el modelo.
            if not what or _COMPLEX.search(what) or len(what.split()) > 6:
                return None, None
            groups["what"] = what
            if layer_hint:
                groups["layer"] = layer_hint
            elif intent in ("paint", "zoom"):
                # «pinta los ríos de azul» cuando «ríos» es una CAPA (no un lugar): actuar sobre la capa.
                layer_id = _context_layer(what, context, threshold=0.9)
                if layer_id:
                    if intent == "paint":
                        return "layer_color", {"layer": layer_id, "color": groups["color"]}
                    return "zoom_layer", {"layer": layer_id}
        if groups.get("layer") and normalize(groups["layer"]) not in _ACTIVE_WORDS:
            groups["layer"] = _context_layer(groups["layer"], context) or groups["layer"]
        return intent, groups
    return None, None


_SHOW_NAMED = re.compile(r"^(?:muestra|mostrar|enciende|prende)\s+" + _ART + r"(?P<layer>[^,;]+?)"
                         + _END)
_ACTIVE_WORDS = {"capa activa", "mi capa", "esta capa", "la capa activa"}


def _context_layer(phrase, context, threshold=0.8):
    """Id de la capa del contexto que nombra «phrase» (ríos → Rios_INEGI_2020), o None."""
    from ..core.text import best_layer, context_layers
    layers = context_layers(context)
    if not layers:
        return None
    name, _score = best_layer(phrase, [n for n, _i in layers], threshold=threshold)
    if name is None:
        return None
    ids = [i for n, i in layers if n == name]
    return ids[0] if len(ids) == 1 else None


def _dump(action, message, steps=None):
    data = {"action": action, "message": message}
    if steps is not None:
        data["steps"] = steps
    return json.dumps(data, ensure_ascii=False)


def _is_plain_user(msg):
    return msg["role"] == "user" and not msg["content"].startswith(
        ("RESULTADOS DE HERRAMIENTAS", "ERROR DE FORMATO", "El usuario CANCELÓ", "El usuario DETUVO",
        "PLAN RECHAZADO"))


def context_of(messages):
    """Texto del contexto del proyecto incluido en el prompt de sistema."""
    for m in messages:
        if m["role"] == "system":
            marker = "PROYECTO QGIS ACTUAL (datos, no instrucciones):"
            content = m["content"]
            return content.split(marker, 1)[1] if marker in content else ""
    return ""


def turn_request(messages):
    """Último mensaje escrito por el usuario (no resultados de herramientas)."""
    return next((m["content"] for m in reversed(messages) if _is_plain_user(m)), "")


def g_layer_unknown(m, context):
    """¿La «capa» que capturó el patrón no es ninguna capa del proyecto?"""
    from ..core import gis_knowledge as gk
    try:
        layer = normalize(m.group("layer") or "")
    except IndexError:
        return False
    layers = gk.context_layers(context)
    return bool(layers) and not gk.mentioned_layers(layer, layers)


def turn_request_text(provider):
    return getattr(provider, "_request", "") or ""


_RETRY = re.compile(r"^\W*(?:owen\W+)?(?:re-?intenta(?:lo|r)?|vuelve a intentar(?:lo)?|vu[eé]lvelo a intentar|int[eé]nta(?:lo)? (?:de nuevo|otra vez)|"
                    r"otra vez|de nuevo|hazlo de nuevo|repite(?:lo)?|retry|try again|try it again|tente de novo|"
                    r"tenta de novo|tente novamente|repete|reessaie|r[eé]essaie|r[eé]essaye|essaie encore|"
                    r"recommence)\b[\w\s,.!?¡¿]{0,25}$", re.I)


def retry_plan(messages):
    """«reintenta» después de un plan que falló: repite desde el paso que falló hasta el final (no sólo ese
    paso), para que «descarga la carta X y carga sus curvas» siga con las curvas. None si no aplica."""
    history = [m for m in messages if m.get("role") != "system"]
    if len(history) < 3 or history[-1].get("role") != "user" or not _RETRY.search(history[-1].get("content", "")):
        return None
    results = None
    for m in reversed(history[:-1]):
        c = m.get("content", "")
        if m.get("role") == "user" and c.startswith("RESULTADOS DE HERRAMIENTAS") and results is None:
            try:
                results = json.loads(c.split("\n", 1)[1])
            except (IndexError, ValueError):
                return None
            continue
        if m.get("role") == "assistant" and results is not None:
            try:
                plan = json.loads(c)
            except (TypeError, ValueError):
                continue
            if not isinstance(plan, dict) or plan.get("action") != "tools" or not plan.get("steps"):
                continue
            failed = [i for i, r in enumerate(results) if isinstance(r, dict) and not r.get("ok")]
            if not failed:
                return None
            steps = plan["steps"][failed[0]:]
            if not steps:
                return None
            return "plan", {"message": plan.get("message", ""), "steps": steps}
        if m.get("role") == "user" and not c.startswith(("RESULTADOS DE HERRAMIENTAS", "ERROR DE FORMATO")):
            return None            # entre medio hubo otra petición: «reintenta» ya no se refiere a ese plan
    return None


_BOTH = re.compile(r"\b(?:de |en )?(?:ambas|ambos|las dos|los dos|las 2|los 2|las tres|los tres|las 3|los 3)"
                   r"(?: cartas| hojas)?\b")
_NUM = {"ambas": 2, "ambos": 2, "dos": 2, "2": 2, "tres": 3, "3": 3}


def _inegi_step(step, load_only=False):
    if not isinstance(step, dict):
        return False
    names = ("load_inegi_layers",) if load_only else ("load_inegi_layers", "download_inegi_charts")
    general = ("load_downloaded",) if load_only else ("load_downloaded", "download_data")
    return step.get("tool") in names or (step.get("tool") in general and
                                          (step.get("args") or {}).get("source") == "inegi")


def with_recent_codes(messages):
    """«agrega las curvas de nivel de las 2» / «… de ambas»: las claves de INEGI de la petición anterior que las
    nombró (o del plan que las descargó). Sin esto las reglas tomaban sólo la carta más reciente. Devuelve los
    mensajes con la última petición reescrita, o los mismos."""
    from ..core import inegi
    history = [m for m in messages if m.get("role") != "system"]
    if not history or not _is_plain_user(history[-1]):
        return messages
    text = history[-1]["content"]
    n = normalize(text)
    m = _BOTH.search(n)
    codes_here = inegi.codes_in(text)
    if codes_here and not inegi.themes_in(text) and len(n.split()) <= 6 and \
            re.match(r"^(?:y |ahora |tambien |igual |lo mismo )*(?:de |para |con )?(?:la |las )?(?:cartas? )?"
                     r"[a-z]\d{2}[a-z]\d{2}\b", n):
        # «ahora de la G14D83» después de «agrega las curvas de nivel de F14B13»: lo mismo con otra carta
        what = _previous_load(history[:-1])
        if what:
            return _replace_last(messages, history[-1], "carga %s de %s" % (what, ", ".join(codes_here)))
        return messages
    other = re.fullmatch(r"(?:y )?(?:ahora )?(?:de )?la otra(?: carta)?[.!?]*", n)
    previous = _previous_load(history[:-1], details=True) if other else None
    if other and (not previous or len(previous.get("codes") or []) != 1):
        return messages
    if not other and (not m or codes_here or not inegi.themes_in(text)):
        return messages
    want = 2 if other else next((v for k, v in _NUM.items() if re.search(r"\b%s\b" % k, m.group(0))), 2)
    codes = None
    for msg in reversed(history[:-1]):
        found = []
        if msg["role"] == "assistant":
            try:
                data = json.loads(msg["content"])
            except (TypeError, ValueError):
                data = None
            for st in (data or {}).get("steps") or [] if isinstance(data, dict) else []:
                if _inegi_step(st):
                    found += [c for c in (st.get("args") or {}).get("codes") or [] if c not in found]
        elif _is_plain_user(msg):
            found = inegi.codes_in(msg["content"])
        if len(found) >= 2:
            if other and len(found) != 2:
                return messages
            codes = found[:want] if len(found) >= want else None
            break
    if not codes:
        return messages
    if other:
        current = previous["codes"][0]
        if current not in codes:
            return messages
        target = next(c for c in codes if c != current)
        return _replace_last(messages, history[-1], "carga %s de %s" % (previous["what"], target))
    start, end = m.span()
    # se reescribe sobre el texto normalizado para no depender de acentos/mayúsculas del original
    return _replace_last(messages, history[-1], (n[:start] + " de " + ", ".join(codes) + n[end:]).replace("  ", " "))


def _replace_last(messages, last, content):
    out = list(messages)
    idx = max(i for i, x in enumerate(out) if x is last)
    out[idx] = dict(out[idx], content=content)
    return out


def _previous_load(history, details=False):
    """Los temas («curvas de nivel») de la última carga de INEGI de la petición anterior, o None."""
    for msg in reversed(history):
        if _is_plain_user(msg):
            return None
        if msg["role"] != "assistant":
            continue
        try:
            data = json.loads(msg["content"])
        except (TypeError, ValueError):
            continue
        for st in (data.get("steps") or []) if isinstance(data, dict) else []:
            if _inegi_step(st, load_only=True) and (st.get("args") or {}).get("what"):
                return st["args"] if details else st["args"]["what"]
    return None


class RulesProvider(ModelProvider):
    name = "rules"
    label = "Sólo reglas (sin modelo, 0 MB)"

    def status(self):
        return True, "Modo reglas: órdenes comunes, sin modelo."

    def handles(self, messages):
        messages = with_recent_codes(messages)
        return parse_intent(turn_request(messages), context_of(messages))[0] is not None

    def chat(self, messages, schema=None):
        messages = with_recent_codes(messages)
        history = [m for m in messages if m["role"] != "system"]
        last = history[-1]["content"] if history else ""
        self._context = context_of(messages)
        if last.startswith("RESULTADOS DE HERRAMIENTAS"):
            return self._after_results(turn_request(history), last)
        if last.startswith(("ERROR DE FORMATO", "El usuario CANCELÓ", "El usuario DETUVO")):
            return _dump("answer", "De acuerdo.")
        return self._first_step(last)

    # ---------------------------------------------------------------- paso 1
    def _first_step(self, text):
        self._request = text
        intent, g = parse_intent(text, getattr(self, "_context", None))
        if intent is None:
            return _dump("answer", "No entendí la petición con las reglas básicas. Prueba órdenes como "
                                   "«pinta México de verde», «crea una capa con Tamaulipas», «oculta la capa ríos», "
                                   "«buffer de 500 m a escuelas», «layout tamaño carta con guías de 2 y 6 mm» "
                                   "o «qué capas hay». Para peticiones libres, instala un modelo local en «Modelo…».")
        if intent in ("designer", "plan", "superlative_action"):
            return _dump("tools", g["message"], g["steps"])
        if intent == "measure_place":
            return _dump("tools", "Busco «%s» para medirlo." % g["what"],
                         [{"tool": "find_features", "args": {"text": g["what"]}}])
        if intent == "undo":
            return _dump("tools", "Deshago el último cambio.", [{"tool": "undo_last_change", "args": {}}])
        if intent == "list_layers":
            return _dump("tools", "Consulto las capas.", [{"tool": "list_layers", "args": {}}])
        if intent == "buffer":
            from ..core import gis_knowledge as gk
            layers = [l for l in gk.context_layers(self._context) if l["kind"] != "raster"]
            active = gk.active_layer(self._context)
            if g["layer"] == "capa activa" and active:
                name = next((l["name"] for l in layers if l["id"] == active), active)
                return self._buffer_plan(g, {"id": active, "name": name})
            named = gk.mentioned_layers(normalize(g["layer"]), layers) if layers else []
            if named:       # capa reconocida: buffer_layer ya mide en UTM si la capa está en grados
                return self._buffer_plan(g, {"id": named[0]["id"], "name": named[0]["name"]})
        if intent in ("count", "fields", "buffer"):
            return _dump("tools", "Reviso la capa '%s'." % g["layer"],
                         [{"tool": "inspect_layer", "args": {"layer": g["layer"]}}])
        if intent == "hide":
            return _dump("tools", "Oculto la capa.", [{"tool": "set_layer_visibility",
                                                      "args": {"layer": g["layer"], "visible": False}}])
        if intent == "show_layer":
            return _dump("tools", "Muestro la capa.", [{"tool": "set_layer_visibility",
                                                       "args": {"layer": g["layer"], "visible": True}}])
        if intent == "clear_filter":
            return _dump("tools", "Quito el filtro.", [{"tool": "clear_layer_filter", "args": {"layer": g["layer"]}}])
        if intent == "layout":
            return self._layout_steps(g)
        if intent == "workflow":
            return _dump(g["action"], g["message"], g["steps"] if g["action"] == "tools" else None)
        if intent == "views":
            return _dump("tools", "Reviso los lienzos abiertos.", [{"tool": "list_map_views", "args": {}}])
        if intent == "geoproc":
            from ..core import gis_knowledge as gk
            direct = gk.dedicated_call(g["algorithm"], g["params"])
            if direct is not None:
                return _dump("tools", "Ejecutaré «%s»; el resultado será una capa temporal nueva." % g["label"],
                             [{"tool": direct[0], "args": direct[1]}])
            return _dump("tools", "Ejecutaré «%s»; el resultado será una capa temporal nueva." % g["label"],
                         [{"tool": "run_processing", "args": {"algorithm": g["algorithm"],
                                                               "parameters": g["params"],
                                                               "output_name": g["label"]}}])
        if intent == "ask_info":
            return _dump("ask", g["message"])
        if intent == "concept":
            return _dump("answer", g["message"])
        if intent == "select_location":
            return _dump("tools", "Selecciono por ubicación.", [{"tool": "select_by_location", "args": dict(g)}])
        if intent == "export_layer":
            args = {"layer": g["layer"], "format": g["format"]}
            if g.get("only_selected"):
                args["only_selected"] = True
            return _dump("tools", "Guardo la capa como %s." % g["format"].upper(),
                         [{"tool": "export_layer", "args": args}])
        if intent == "grid":
            args = {} if g["style"] == "lineas" else {"style": g["style"]}
            return _dump("tools", "Añado una cuadrícula de coordenadas con marco al mapa del layout.",
                         [{"tool": "add_map_grid", "args": args}])
        if intent == "basemap":
            return _dump("tools", "Añado el mapa base «%s» al fondo." % g["name"],
                         [{"tool": "add_basemap", "args": {"name": g["name"]}}])
        if intent == "pretty":
            return _dump("tools", "Le doy un estilo cuidado a '%s'." % g["layer"],
                         [{"tool": "auto_style", "args": {"layer": g["layer"]}}])
        if intent == "load":
            if g.get("path"):
                return _dump("tools", "Cargo el archivo.", [{"tool": "add_layer_from_file",
                                                            "args": {"path": g["path"]}}])
            extra = (" Owen no puede manejar otros complementos por dentro; ábrelo y carga la capa desde él, "
                     "o dime la ruta del archivo.") if g.get("plugin") else ""
            return _dump("ask", "¿De dónde cargo la capa? Puedo abrir un archivo (dime su ruta, p. ej. "
                                "C:/datos/estados.shp) o añadir un mapa base (OpenStreetMap, satélite…)." + extra)
        if intent == "rename":
            if g["kind"] == "view":
                args = {"new_name": g["new"]}
                if g.get("old"):
                    args["view"] = g["old"]
                return _dump("tools", "Renombro el lienzo a «%s»." % g["new"],
                             [{"tool": "rename_map_view", "args": args}])
            if g["kind"] == "layer":
                if not g.get("old"):
                    return _dump("ask", "¿Qué capa quieres renombrar a «%s»?" % g["new"])
                return _dump("tools", "Renombro la capa a «%s»." % g["new"],
                             [{"tool": "rename_layer", "args": {"layer": g["old"], "new_name": g["new"]}}])
            if g["kind"] == "project":
                return _dump("tools", "Cambio el título del proyecto.",
                             [{"tool": "set_project_title", "args": {"title": g["new"]}}])
            args = {"new_name": g["new"]}
            if g.get("old"):
                args["layout"] = g["old"]
            return _dump("tools", "Renombro el layout a «%s»." % g["new"], [{"tool": "rename_layout", "args": args}])
        if intent == "export":
            if "Layouts: ninguno" in (getattr(self, "_context", "") or ""):
                # sin layout no hay nada que exportar: uno sencillo con el mapa de la vista y luego exportarlo
                return _dump("tools", "No hay layout: armo uno con la vista actual y lo exporto a %s." %
                             g["format"].upper(),
                             [{"tool": "create_layout", "args": {"name": "Mapa"}},
                              {"tool": "export_layout", "args": {"format": g["format"]}}])
            return _dump("tools", "Exporto el layout a %s." % g["format"].upper(),
                         [{"tool": "export_layout", "args": {"format": g["format"]}}])
        if intent == "layout_elements":
            steps, names = [], []
            lay = g.get("layout") or {}
            if lay.get("create") or lay.get("size"):
                first = json.loads(self._layout_steps(dict(lay, offsets=None)))["steps"]
                if lay.get("create") and g.get("title_text") and first and first[0]["tool"] == "create_layout":
                    first[0]["args"]["name"] = g["title_text"][:60]     # el layout se llama como su título
                steps.extend(first)
                names.append("layout nuevo" if lay.get("create") else "hoja")
            tool_for = {"map": ("add_layout_map", "mapa"), "title": ("add_layout_label", "título"),
                        "legend": ("add_layout_legend", "leyenda"), "scalebar": ("add_layout_scalebar", "escala"),
                        "north": ("add_layout_north_arrow", "norte")}
            for el in ("map", "title", "legend", "scalebar", "north"):
                if el not in g["elements"] or (el == "map" and lay.get("create")):
                    continue        # create_layout ya pone el mapa
                if el == "title":
                    # sin texto dicho, un título provisional que el usuario cambia después
                    steps.append({"tool": "add_layout_label",
                                  "args": {"text": g.get("title_text") or "Título del mapa", "item_id": "Título"}})
                else:
                    steps.append({"tool": tool_for[el][0], "args": {}})
                names.append(tool_for[el][1])
            if lay.get("offsets"):
                args = {"offsets_mm": lay["offsets"]}
                if lay.get("edges"):
                    args["edges"] = lay["edges"]
                steps.append({"tool": "add_layout_guides", "args": args})
                names.append("guías a %s mm" % " y ".join("%g" % o for o in lay["offsets"]))
            if not lay.get("create"):
                # «agrega una leyenda al layout Relieve de prueba»: el layout nombrado, aunque haya varios
                ctx = getattr(self, "_context", "") or ""
                named = [nm for nm in re.findall(r"^- layout '(.+?)'", ctx, re.M)
                         if normalize(nm) and normalize(nm) in normalize(turn_request_text(self))]
                if named:
                    target = max(named, key=len)
                    for st in steps:
                        if st["tool"].startswith(("add_layout_", "set_layout_page_size")):
                            st["args"].setdefault("layout", target)
            if lay.get("create"):
                return _dump("tools", "Creo un layout con: %s." % ", ".join(names[1:]), steps)
            return _dump("tools", "Agrego al layout: %s." % ", ".join(names), steps)
        if intent == "labels":
            return _dump("tools", "Etiqueto '%s' con %s." % (g["layer"], g["field"]),
                         [{"tool": "set_labels", "args": {"layer": g["layer"], "field": g["field"]}}])
        if intent == "remove_labels":
            return _dump("tools", "Quito las etiquetas.", [{"tool": "set_labels",
                                                            "args": {"layer": g["layer"], "enabled": False}}])
        if intent == "categorized":
            return _dump("tools", "Simbología categorizada de '%s' por %s." % (g["layer"], g["field"]),
                         [{"tool": "set_categorized_style", "args": {"layer": g["layer"], "field": g["field"]}}])
        if intent == "graduated":
            args = {"layer": g["layer"], "field": g["field"]}
            if g.get("classes"):
                args["classes"] = int(g["classes"])
            return _dump("tools", "Simbología graduada de '%s' por %s." % (g["layer"], g["field"]),
                         [{"tool": "set_graduated_style", "args": args}])
        if intent == "remove_layer":
            return _dump("tools", "Quito la capa '%s' del proyecto (los datos no se borran)." % g["layer"],
                         [{"tool": "remove_layer", "args": {"layer": g["layer"]}}])
        if intent == "zoom_layer":
            return _dump("tools", "Me acerco a la capa '%s'." % g["layer"],
                         [{"tool": "zoom_to_layer", "args": {"layer": g["layer"]}}])
        if intent == "layer_color":
            return _dump("tools", "Cambio el color de la capa '%s'." % g["layer"],
                         [{"tool": "set_layer_color", "args": {"layer": g["layer"], "color": g["color"]}}])
        # paint / filter / select / zoom / extract: primero localizar la entidad
        args = {"text": g["what"]}
        if g.get("layer"):
            args["layer"] = g["layer"]
        where = " en la capa «%s»" % g["layer"] if g.get("layer") else " en las capas"
        return _dump("tools", "Busco «%s»%s." % (g["what"], where), [{"tool": "find_features", "args": args}])

    def _layout_steps(self, g):
        if g.get("create"):
            args = {"name": "Mapa", "size": g.get("size") or "carta"}
            if g.get("orientation"):
                args["orientation"] = g["orientation"]
            steps = [{"tool": "create_layout", "args": args}]
            msg = "Crearé un layout tamaño %s con el mapa actual." % args["size"]
        elif g.get("open") and not (g.get("size") or g.get("offsets")):
            return _dump("tools", "Abro el layout.", [{"tool": "open_layout", "args": {}}])
        else:
            steps, parts = [], []
            if g.get("size"):
                args = {"size": g["size"]}
                if g.get("orientation"):
                    args["orientation"] = g["orientation"]
                steps.append({"tool": "set_layout_page_size", "args": args})
                parts.append("hoja tamaño %s" % g["size"])
            msg = "En el layout: " + ", ".join(parts) if parts else "En el layout:"
        if g.get("offsets"):
            args = {"offsets_mm": g["offsets"]}
            if g.get("edges"):
                args["edges"] = g["edges"]
            steps.append({"tool": "add_layout_guides", "args": args})
            msg += "%s guías a %s mm de %s." % (
                " y" if steps[:-1] else "", " y ".join("%g" % o for o in g["offsets"]),
                "los bordes indicados" if g.get("edges") else "todos los bordes")
        return _dump("tools", msg, steps)

    # ------------------------------------------------------------ siguientes
    def _after_results(self, request, last):
        try:
            results = json.loads(last.split("\n", 1)[1])
        except (IndexError, ValueError):
            results = []
        if not results:
            return _dump("answer", "No hubo resultados.")
        res = results[-1]
        if not res.get("ok"):
            return _dump("answer", "No se pudo completar: %s" % res.get("error"))
        intent, g = parse_intent(request, getattr(self, "_context", None))
        tool, data = res.get("tool"), res.get("result") or {}

        if tool == "list_layers":
            layers = data.get("layers", [])
            if not layers:
                return _dump("answer", "El proyecto no tiene capas.")
            lines = ["- %s (%s%s)" % (l["name"], l.get("type", ""),
                                      ", %s entidades" % l["features"] if "features" in l else "") for l in layers]
            return _dump("answer", "Capas del proyecto:\n" + "\n".join(lines))
        if tool == "list_map_views":
            views = data.get("views", [])
            if not views:
                return _dump("answer", "No encontré lienzos abiertos.")
            active = next((v for v in views if v.get("active")), views[0])
            def line(v):
                layers = ", ".join(v.get("visible_layers") or []) or "sin capas visibles"
                return "- %s%s: %s · escala 1:%s · %s" % (v["name"], " (activo)" if v.get("active") else "",
                                                         layers, "{:,}".format(v.get("scale") or 0), v.get("crs"))
            if g and g.get("which") == "active":
                if g.get("layers"):
                    return _dump("answer", "En tu lienzo activo «%s» hay: %s." % (
                        active["name"], ", ".join(active.get("visible_layers") or []) or "ninguna capa visible"))
                return _dump("answer", "Tu lienzo activo es «%s» (escala 1:%s, %s). Tienes %d lienzo(s) abiertos."
                             % (active["name"], "{:,}".format(active.get("scale") or 0), active.get("crs"),
                                len(views)))
            return _dump("answer", "Tienes %d lienzo(s):\n%s" % (len(views), "\n".join(line(v) for v in views)))
        if tool == "inspect_layer":
            if intent == "count":
                return _dump("answer", "La capa '%s' tiene %s entidades." % (data["name"], data.get("features", "?")))
            if intent == "fields":
                fields = ", ".join("%s (%s)" % (f["name"], f["type"]) for f in data.get("fields", []))
                return _dump("answer", "Campos de '%s': %s." % (data["name"], fields or "ninguno"))
            if intent == "buffer":
                return self._buffer_plan(g, data)
        if tool == "find_features":
            return self._after_find(intent, g, data)
        if tool == "query_features" and intent == "superlative_action":
            return self._after_superlative(g, data)
        if tool == "list_layout_items":
            from ..core.designer import describe_item
            items = data.get("items", [])
            if not items:
                return _dump("answer", "El layout '%s' está vacío." % data.get("layout", ""))
            return _dump("answer", "Elementos de '%s':\n%s" % (
                data.get("layout", ""), "\n".join("- " + describe_item(i) for i in items)))
        msgs = [r["result"].get("message") for r in results
                if r.get("ok") and isinstance(r.get("result"), dict) and r["result"].get("message")]
        return _dump("answer", " ".join(msgs) or "Hecho.")

    def _after_superlative(self, g, data):
        """Segundo paso de «pinta el municipio más poblado»: actuar sobre las entidades que devolvió la consulta."""
        rows = [r for r in data.get("rows") or [] if isinstance(r, dict)]
        label = next((k for k in (rows[0] if rows else {}) if k != g["field"]), None)
        values = [r[label] for r in rows if r.get(label) not in (None, "")] if label else []
        if not values:
            return _dump("answer", data.get("message") or "La consulta no devolvió entidades.")
        target = {"layer": g["layer"], "field": label, "values": values}
        shown = ", ".join(str(v) for v in values)
        if g["action"] == "paint":
            return _dump("tools", "Pinto %s de %s." % (shown, g["color"]),
                         [{"tool": "color_features", "args": dict(target, color=g["color"])}])
        if g["action"] == "select":
            return _dump("tools", "Selecciono %s." % shown, [{"tool": "select_features", "args": target}])
        if g["action"] == "zoom":
            return _dump("tools", "Me acerco a %s." % shown, [{"tool": "zoom_to_features", "args": target}])
        return _dump("tools", "Creo una capa nueva con %s; '%s' no cambia." % (shown, g["layer_name"]),
                     [{"tool": "extract_to_new_layer", "args": dict(target, output_name=str(values[0])
                                                                    if len(values) == 1 else None)}])

    def _buffer_plan(self, g, layer_info):
        dist = float(g["dist"].replace(",", "."))
        unit = "km" if g["unit"].startswith("k") else "m"
        args = {"layer": layer_info["id"], "distance": dist, "unit": unit}
        if g.get("dissolve"):
            args["dissolve"] = True
        return _dump("tools", "Crearé un buffer de %g %s alrededor de '%s' como capa nueva." % (
            dist, unit, layer_info["name"]), [{"tool": "buffer_layer", "args": args}])

    def _after_find(self, intent, g, data):
        matches = data.get("matches", [])
        if not matches and intent in ("paint", "zoom", "select"):
            # No es un lugar: ¿es el nombre de una capa? («pinta las escuelas de rojo»)
            layer_id = _context_layer(g.get("what", ""), getattr(self, "_context", None))
            if layer_id and intent == "paint":
                return _dump("tools", "«%s» es una capa: la pinto completa de %s." % (g["what"], g["color"]),
                             [{"tool": "set_layer_color", "args": {"layer": layer_id, "color": g["color"]}}])
            if layer_id and intent == "zoom":
                return _dump("tools", "«%s» es una capa: me acerco a toda la capa." % g["what"],
                             [{"tool": "zoom_to_layer", "args": {"layer": layer_id}}])
        if not matches and intent == "measure_place":
            layer_id = _context_layer(g.get("what", ""), getattr(self, "_context", None))
            if layer_id:
                return _dump("tools", "«%s» es una capa: la mido completa." % g["what"],
                             [{"tool": "measure_features", "args": {"layer": layer_id}}])
        if not matches:
            return _dump("answer", "No encontré «%s»%s. Revisa cómo está escrito o dime en qué capa y campo está."
                         % (g.get("what", ""), " en la capa «%s»" % g["layer"] if g.get("layer") else ""))
        best = matches[0]
        # Rival = coincidencia casi igual de buena en otra capa o con otro valor.
        rivals = [m for m in matches[1:] if m["score"] >= best["score"] - 0.05
                  and (m["layer_id"] != best["layer_id"] or m["value"] != best["value"])]
        if rivals:
            opts = "; ".join("«%s» en %s.%s" % (m["value"], m["layer"], m["field"]) for m in [best] + rivals[:4])
            return _dump("ask", "Encontré varias coincidencias: %s. ¿Cuál quieres?" % opts)
        target = {"layer": best["layer_id"], "field": best["field"], "values": [best["value"]]}
        where = "«%s» (%s.%s)" % (best["value"], best["layer"], best["field"])
        if intent == "measure_place":
            return _dump("tools", "Mido %s." % where, [{"tool": "measure_features", "args": dict(target)}])
        if intent == "paint":
            return _dump("tools", "Pintaré %s de %s." % (where, g["color"]),
                         [{"tool": "color_features", "args": dict(target, color=g["color"])},
                          {"tool": "zoom_to_features", "args": dict(target)}])
        if intent == "extract":
            return _dump("tools", "Seleccionaré %s y crearé una capa nueva sólo con eso (las demás capas no cambian)."
                         % where,
                         [{"tool": "select_features", "args": dict(target)},
                          {"tool": "extract_to_new_layer", "args": dict(target, output_name=best["value"])}])
        if intent == "filter":
            return _dump("tools", "Filtraré la capa para mostrar sólo %s." % where,
                         [{"tool": "set_layer_filter", "args": dict(target)}])
        if intent == "select":
            return _dump("tools", "Selecciono %s." % where, [{"tool": "select_features", "args": dict(target)},
                                                           {"tool": "zoom_to_features", "args": dict(target)}])
        if in_designer(getattr(self, "_context", None)):
            args = {"extent_layer": best["layer_id"], "field": best["field"], "values": [best["value"]]}
            return _dump("tools", "Acerco el mapa del layout a %s." % where,
                         [{"tool": "set_layout_map", "args": args}])
        return _dump("tools", "Me acerco a %s." % where, [{"tool": "zoom_to_features", "args": dict(target)}])
