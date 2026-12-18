"""Patrones comunes de las órdenes GIS."""

import re
from ..core.text import COLORS, normalize, parse_color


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
