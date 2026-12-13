"""Reglas para las fuentes de datos (INEGI), en es/en/pt/fr (normalize quita acentos):

- «descarga las cartas H13A11 y G14C15», «descarga las cartas seleccionadas» → download_inegi_charts
- «agrega todas las curvas de nivel de todas las cartas», «carga los ríos y caminos de H13A11 y I12C83»
  → load_inegi_layers (de lo ya descargado)
- «¿qué cartas tengo descargadas?» → list_inegi_downloads
"""

import re

from ..core import inegi

_VERB = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alas|ala|en)|obten\w*|consigue\w*|traeme|download\w*|"
                   r"get|fetch|grab|baix\w*|telecharg\w*|recupere?)\b")
_WHAT = re.compile(r"\b(?:cartas?|claves?|hojas?|charts?|sheets?|maps?|mapas?|folhas?|cartes?|feuilles?|inegi)\b")
_SELECTED = re.compile(r"\b(?:seleccionad\w*|selected|selecionad\w*|selectionne\w*|de la seleccion|"
                       r"de (?:la|esta) capa|del indice|selectionnee?s?)\b")
_LOADV = re.compile(r"\b(?:carga\w*|agrega\w*|anade\w*|pon|ponme|ponlas|muestra\w*|abre|abreme|mete\w*|"
                    r"load|add|show|open|put|carregue|carrega|adicione|mostre|abra|coloque|charge|ajoute|affiche|"
                    r"ouvre|mets)\b")
_SOURCE = re.compile(r"\b(?:cartas?|inegi|descargad\w*|downloaded|baixad\w*|telecharge\w*|charts?|sheets?|"
                     r"cartes?|folhas?|feuilles?)\b")
_LIST = re.compile(r"\b(?:que|cuales|which|what|quais|quelles?)\b.*\b(?:cartas?|charts?|sheets?|cartes?)\b.*"
                   r"\b(?:descargad\w*|tengo|hay|downloaded|have|baixad\w*|tenho|telechargee?s?|j ai)\b|"
                   r"\b(?:lista|muestra\w*|list|show|liste|mostre)\b.*\bcartas? (?:descargadas|de inegi)\b")


_FILE = re.compile(r"[a-zA-Z]:[\\/]|\.(?:shp|gpkg|tif|tiff|csv|geojson|kml|kmz|dxf|xlsx?)\b|(?:^|\s)/\S+|"
                   r"\b(?:shapefile|archivo|file|fichier|arquivo|carpeta|folder|dossier|pasta|url|wms|wfs)\b",
                   re.I)


_INDEX = re.compile(r"\b(?:muestra\w*|ensena\w*|carga\w*|agrega\w*|pon|ponme|abre|abreme|ver|veo|quiero ver|"
                    r"show|load|add|open|display|see|mostre|carregue|adicione|abra|ver|affiche|charge|ajoute|"
                    r"ouvre|montre|voir)\b.*\b(?:indice|index)\b(?:.*\b(?:cartas?|charts?|cartes?|inegi|"
                    r"50 ?000|50k|topografic\w*|topographi\w*))?|\bindice de (?:las )?cartas\b|"
                    r"\b(?:chart|sheet) index\b|\bindex des cartes\b")
_PLUGIN = re.compile(r"\b(?:complemento|plugin|extension|extensao)\b")
_AREA = re.compile(r"\b(?:caen?|caigan|cubren?|cubra|tocan?|toquen|intersect\w*|dentro|adentro|"
                   r"fall\w*|cover\w*|inside|within|touch\w*|overlap\w*|caem|cobrem|cobre|estao|ficam|"
                   r"tombent|tombe|couvrent|couvre|recouvrent|touchent)\b|\b(?:de|en|para|of|in|for|da|do|na|no|"
                   r"de la|du|dans) (?:el |la |mi |ese |este |esa |esta |my |the |this |that |meu |minha |esse |"
                   r"este |ma |mon |ce |cette )?(?:poligono|polygon|poligonos|area de estudio|zona de estudio|"
                   r"study area|area d etude|zone d etude|area|zona|zone)\b")
_WHICH = re.compile(r"^[¿]?(?:que|cuales|which|what|quais|quelles?)\b")


def area_layer(text, context):
    """Capa de área que nombra la frase; «este/ese polígono» o «mi área» sin nombre → la capa activa."""
    from ..core import gis_knowledge as gk
    layers = [l for l in gk.context_layers(context or "") if l["kind"] not in ("raster", "table")
              and "indice de cartas" not in normalize_name(l["name"])
              and "estaciones climatologicas smn" not in normalize_name(l["name"])]
    named = gk.mentioned_layers(text, layers) if layers else []
    if named:
        return named[0]["id"], named[0]["name"]
    return "capa activa", None


def normalize_name(name):
    from ..core.text import normalize
    return normalize(name or "")


def area_intent(text, n, context=None):
    """«descarga las cartas que caen en ese polígono» / «¿qué cartas cubren municipios?»."""
    if not re.search(r"\b(?:cartas?|charts?|sheets?|cartes?|folhas?|feuilles?)\b", n) or not _AREA.search(n):
        return None
    if inegi.codes_in(text) or _SELECTED.search(n):
        return None
    area, name = area_layer(text, context)
    if _VERB.search(n):
        msg = ("Descargo de INEGI las cartas que caen en «%s»." % name) if name else \
            "Descargo de INEGI las cartas que caen en la capa activa."
        return "plan", {"message": msg,
                        "steps": [{"tool": "download_inegi_charts", "args": {"area": area}}]}
    if _WHICH.search(n) or re.search(r"\b(?:dime|lista|muestra\w*|tell me|list|show|diga|liste|dis-moi)\b", n):
        return "plan", {"message": "Busco qué cartas caen en esa área.",
                        "steps": [{"tool": "inegi_charts_for_area", "args": {"area": area}}]}
    return None


def index_intent(text, n, context=None):
    if _INDEX.search(n) and not _PLUGIN.search(n) and not _AREA.search(n):
        return "plan", {"message": "Muestro el índice de cartas 1:50 000 de INEGI.",
                        "steps": [{"tool": "show_inegi_index", "args": {}}]}
    return None


def _labels(prefixes):
    names = {p: label for p, label, _w in inegi.THEMES}
    return ", ".join(names.get(p, p).lower() for p in prefixes)


def load_intent(text, n, context=None):
    """«agrega todas las curvas de nivel de todas las cartas» → load_inegi_layers."""
    if not _LOADV.search(n) or _VERB.search(n) or _FILE.search(text):
        return None
    themes = inegi.themes_in(text)
    if not themes:
        return None
    codes = inegi.codes_in(text)
    have = "Cartas de INEGI descargadas" in (context or "")
    if not (codes or _SOURCE.search(n) or have):
        return None
    if not codes and not _SOURCE.search(n) and context:     # «carga las curvas»: si es una capa del proyecto, no
        from ..core import gis_knowledge as gk
        if gk.mentioned_layers(text, gk.context_layers(context)):
            return None
    args = {"what": _labels(themes)}
    if codes:
        args["codes"] = codes
    msg = ("Cargo %s de %s de INEGI." % (args["what"], ", ".join(codes))) if codes else \
        ("Cargo %s de todas las cartas descargadas de INEGI." % args["what"])
    return "plan", {"message": msg,
                    "steps": [{"tool": "load_inegi_layers", "args": args}]}


def download_intent(text, n, context=None):
    from .climate_rules import climate_intent
    from .smn_rules import smn_intent
    from .sgm_rules import sgm_intent
    found = climate_intent(text, n, context) or smn_intent(text, n, context) or sgm_intent(text, n, context) or \
        index_intent(text, n, context) or area_intent(text, n, context)
    if found:
        return found
    if _LIST.search(n):
        return "plan", {"message": "Reviso las cartas de INEGI descargadas.",
                        "steps": [{"tool": "list_inegi_downloads", "args": {}}]}
    loaded = load_intent(text, n, context)
    if loaded:
        return loaded
    if not _VERB.search(n):
        return None
    codes = inegi.codes_in(text)
    if codes:
        if not (_WHAT.search(n) or len(" ".join(n.split())) < 60):
            return None
        msg = ("Descargo de INEGI la carta %s en SHP, la edición más reciente." % codes[0]) if len(codes) == 1 else \
            ("Descargo de INEGI %d cartas (%s) en SHP, la edición más reciente." % (len(codes), ", ".join(codes)))
        return "plan", {"message": msg, "steps": [{"tool": "download_inegi_charts", "args": {"codes": codes}}]}
    if _WHAT.search(n) and _SELECTED.search(n):
        return "plan", {"message": "Descargo de INEGI las cartas seleccionadas de la capa activa.",
                        "steps": [{"tool": "download_inegi_charts", "args": {"layer": "capa activa"}}]}
    return None
