"""Reglas para las fuentes de datos: «descarga las cartas H13A11 y G14C15», «baja de INEGI la carta h13a11 y
cárgala», «descarga las cartas seleccionadas» (de una capa índice). En/pt/fr también (normalize quita acentos)."""

import re

from ..core import inegi

_VERB = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alas|ala|en)|obten\w*|consigue\w*|traeme|trae|download\w*|"
                   r"fetch|get|grab|baix\w*|telecharg\w*|recupere?)\b")
_WHAT = re.compile(r"\b(?:cartas?|claves?|hojas?|charts?|sheets?|maps?|mapas?|folhas?|cartes?|feuilles?|inegi)\b")
_SELECTED = re.compile(r"\b(?:seleccionad\w*|selected|selecionad\w*|selectionne\w*|de la seleccion|"
                       r"de (?:la|esta) capa|del indice|selectionnee?s?)\b")
_LOAD = re.compile(r"\b(?:cargal\w*|carga(?:las|la)?\s+(?:al|en el) mapa|agregal\w*|agrega(?:las|la)?\s+al mapa|"
                   r"anadel\w*|ponl\w*\s+en el mapa|y (?:las |la )?(?:carga|agrega|anade|pon)\w*|"
                   r"add (?:them|it) to the map|load (?:them|it)|"
                   r"(?:carregue|adicione)-?(?:as|a)?(?: no mapa)?|ajoute-?(?:les|la)? (?:a|sur) la carte|"
                   r"charge-?(?:les|la))\b")


def download_intent(text, n, context=None):
    if not _VERB.search(n):
        return None
    codes = inegi.codes_in(text)
    load = bool(_LOAD.search(n))
    if codes:
        if not (_WHAT.search(n) or len(" ".join(n.split())) < 60):
            return None
        args = {"codes": codes}
        if load:
            args["add_to_map"] = True
        msg = ("Descargo de INEGI la carta %s en SHP, la edición más reciente." % codes[0]) if len(codes) == 1 else \
            ("Descargo de INEGI %d cartas (%s) en SHP, la edición más reciente." % (len(codes), ", ".join(codes)))
        return "plan", {"message": msg,
                        "steps": [{"tool": "download_inegi_charts", "args": args}]}
    if _WHAT.search(n) and _SELECTED.search(n):
        args = {"layer": "capa activa"}
        if load:
            args["add_to_map"] = True
        return "plan", {"message": "Descargo de INEGI las cartas seleccionadas de la capa activa.",
                        "steps": [{"tool": "download_inegi_charts", "args": args}]}
    return None
