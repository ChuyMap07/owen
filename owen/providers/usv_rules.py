"""Reglas para el uso del suelo y vegetación de INEGI 1:250 000 (serie más reciente), en es/en/pt/fr:

- «descarga el uso de suelo de la carta F14B24», «uso de suelo y vegetación de Colima», «mapa de uso del suelo de la
  F14-6», «baja la vegetación y uso de suelo del área de estudio», «land use of chart F14B24», «uso do solo de
  Jalisco», «occupation du sol de la carte F14-6» → download_land_use(codes | state | area)
- sin lugar → pregunta de qué carta, estado o área
- «¿qué uso de suelo tengo descargado?» → list_land_use_downloads

No atiende: cambios de uso de suelo entre dos capas, clasificar imágenes, cálculos sobre una capa del proyecto
(eso es del curso, de GeoAI o de las herramientas generales).
"""

import re

from ..core import inegi, marco, usv

_USV = re.compile(r"\busos? (?:del|de) suelo\b|\busv\b|\bland ?use\b|\bland cover\b|\busos? do solo\b|"
                  r"\bcobertura (?:do solo|vegetal|del suelo|de suelo)\b|\boccupation du sol\b|\bcouverture du sol\b|"
                  r"\butilisation du sol\b|\btipos de vegetacion\b|\bvegetacion y uso\b|\bserie (?:vii|viii)\b")
_NOT = re.compile(r"\bcambios? (?:de|del|en el) uso\b|\bchanges?\b|\bmudancas?\b|\bchangements?\b|\bclasific\w*|"
                  r"\bclassif\w*|\bimagen\w*|\bimage\w*|\bsentinel\b|\blandsat\b|\bndvi\b|\bentre\b|\bbetween\b|"
                  r"\bcalcula\w*|\bcalculate\b|\bsuperficie de cada\b|\barea de cada\b|\bsimbologia\b|\bcolorea\w*|"
                  r"\bpinta\w*|\bestilo\b|\betiqueta\w*|\bfiltra\w*|\bselecciona\w*|\bdisuelve\w*|\bdissolve\b")
_DOWN = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alo|ala|en)|obten\w*|consigue\w*|traeme|trae|dame|quiero|"
                   r"necesito|download\w*|get|fetch|give me|i want|i need|baix\w*|quero|preciso|telecharg\w*|"
                   r"je veux|donne\w*|carga\w*|cargame|agrega\w*|pon|ponme|load|add|carregue|adicione|charge|ajoute|"
                   r"mapa|map|carte|muestra\w*|show|mostre|montre|recorta\w*|clip)\b")
_LIST = re.compile(r"^[¿]?(?:que|cuales|which|what|quais|quels?|quelles?)\b.*\b(?:tengo|descargad\w*|downloaded|"
                   r"have|tenho|baixad\w*|telecharge\w*|j ai|recortes?)\b")
_OTHER = re.compile(r"\b(?:mundo|world|monde|estados unidos|usa|eeuu|united states|etats unis|brasil|brazil|"
                    r"argentina|peru|colombia|chile|guatemala|espana|spain|canada|europa|africa|asia|"
                    r"corine|esa worldcover|worldcover|copernicus|mapbiomas)\b")


def usv_intent(text, n, context=None):
    from .source_rules import _FILE
    from .mexico_rules import _area, _named_layer
    if _FILE.search(text) or not _USV.search(n) or _NOT.search(n) or _OTHER.search(n):
        return None
    if _LIST.search(n):
        return "plan", {"message": "Reviso el uso del suelo descargado.",
                        "steps": [{"tool": "list_land_use_downloads", "args": {}}]}
    bare = bool(re.match(r"^\W*(?:el|la|los|the|o|a|l|le)?\s*(?:uso|usos|land|cobertura|occupation|vegetacion)\b", n))
    if not (_DOWN.search(n) or bare):
        return None
    codes = inegi.codes_in(text) + [c for c in usv.sheets250_in(text)]
    cves = [] if codes else [c for c in marco.states_in(n) if c != "00"]
    args = {}
    if codes:
        args["codes"] = codes
        where = ("de la carta %s" if len(codes) == 1 else "de las cartas %s") % ", ".join(codes)
    elif cves:
        args["state"] = marco.state(cves[0])["short"]
        where = "de %s" % args["state"]
    else:
        area, name = _area(text, n, context)
        if area:
            args["area"] = area
            where = "de «%s»" % name if name else "del área"
        elif _named_layer(text, context):
            return None                  # «muestra el uso de suelo» = una capa que ya está en el proyecto
        else:
            return "ask_info", {"message": "¿De qué zona quieres el uso del suelo y vegetación? Dime una carta "
                                           "(F14B24 o F14-6), un estado o la capa del área de estudio."}
    return "plan", {"message": "Descargo el uso del suelo y vegetación de INEGI 1:250 000 (la serie más reciente) "
                               "%s." % where,
                    "steps": [{"tool": "download_land_use", "args": args}]}


def to_spanish_phrase(text, context=None):
    """en/pt/fr → frase en español que usv_intent entiende."""
    from ..core.text import normalize
    n = normalize(text).replace("’", "'")
    found = usv_intent(text, n, context)
    if not found or found[0] != "plan":
        return None
    step = found[1]["steps"][0]
    if step["tool"] == "list_land_use_downloads":
        return "que uso de suelo tengo descargado"
    a = step["args"]
    if a.get("codes"):
        return "descarga el uso de suelo de la carta %s" % " ".join(a["codes"])
    if a.get("state"):
        return "descarga el uso de suelo de %s" % a["state"]
    from .source_rules import area_layer
    _id, name = area_layer(text, context)
    return "descarga el uso de suelo de %s" % (("«%s»" % name) if name else "este poligono")
