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
