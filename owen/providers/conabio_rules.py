"""Reglas para las capas de biodiversidad de CONABIO, en es/en/pt/fr:

- «descarga las áreas naturales protegidas de Colima», «ANP de la carta F14B24», «regiones terrestres prioritarias
  del área de estudio», «ecorregiones de México», «sitios Ramsar y AICAS de Nayarit», «protected areas of Jalisco»,
  «áreas protegidas de la carta F13-12» → download_conabio(themes, codes | state | area)
- «CONABIO» sin tema → pregunta qué capa; sin lugar → pregunta de qué zona
- «¿qué capas de CONABIO tengo descargadas?» → list_conabio_downloads

No atiende: seleccionar/filtrar/colorear una capa del proyecto, ni otros países.
"""

import re

from ..core import conabio, inegi, marco, usv

_CONABIO = re.compile(r"\bconabio\b|\bconanp\b")
_NOT = re.compile(r"\bclasific\w*|\bclassif\w*|\bcalcula\w*|\bcalculate\b|\bsuperficie de cada\b|\barea de cada\b|"
                  r"\bsimbologia\b|\bcolorea\w*|\bpinta\w*|\bestilo\b|\betiqueta\w*|\bfiltra\w*|\bselecciona\w*|"
                  r"\bdisuelve\w*|\bdissolve\b|\bbuffer\b|\bzona de influencia\b|\binterse\w*|\bcuantas?\b|"
                  r"\bhow many\b|\bcombien\b|\bquantas?\b|\bdentro de\b|\binside\b|\bcorta\w*\b.*\bcon\b")
_DOWN = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alo|ala|en)|obten\w*|consigue\w*|traeme|trae|dame|quiero|"
                   r"necesito|download\w*|get|fetch|give me|i want|i need|baix\w*|quero|preciso|telecharg\w*|"
                   r"je veux|donne\w*|carga\w*|cargame|agrega\w*|pon|ponme|load|add|carregue|adicione|charge|ajoute|"
                   r"mapa|map|carte|muestra\w*|show|mostre|montre|recorta\w*|clip)\b")
_FETCH = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alo|ala|en)|download\w*|fetch|baix\w*|telecharg\w*|obten\w*|"
                    r"conabio)\b")
_LIST = re.compile(r"^[¿]?(?:que|cuales|which|what|quais|quels?|quelles?)\b.*\b(?:tengo|descargad\w*|downloaded|"
                   r"have|tenho|baixad\w*|telecharge\w*|j ai)\b")
_NATIONAL = re.compile(r"\b(?:de|del|en|of|in|do|du|da)\s+(?:la\s+)?(?:republica mexicana|todo (?:el )?(?:pais|mexico)|"
                       r"mexico|pais|the country|all of mexico|whole country|tout le pays|todo o pais)\b|"
                       r"\bnacional(?:es)?\b|\bnational\b|\bnacionais\b|\bnationales?\b")
_OTHER = re.compile(r"\b(?:mundo|world|monde|estados unidos|usa|eeuu|united states|etats unis|brasil|brazil|"
                    r"argentina|peru|colombia|chile|guatemala|espana|spain|canada|europa|africa|asia|wdpa|"
                    r"protected planet)\b")


_THEME_LAYER = re.compile(r"\b(?:anps?|protegid\w*|protected|protegees?|region\w*|prioritari\w*|ecorregion\w*|ecoregion\w*|"
                          r"aicas?|ramsar|reservas?|parques?|sitios?|conabio|conanp)\b")


def _theme_layer(text, context):
    """¿Nombra una capa del proyecto que YA es de ese tema? «las ANP de Colima» con una capa «ANP Colima» sí;
    «las regiones prioritarias de Tamaulipas» con «Municipios de Tamaulipas» no (sólo comparte el estado)."""
    from .mexico_rules import _named_layer
    if not _named_layer(text, context):
        return False
    from ..core import gis_knowledge as gk
    layers = gk.context_layers(context or "")
    named = gk.mentioned_layers(text, layers) if layers else []
    cves = [c for c in marco.states_in(text) if c != "00"]
    words = [w for c in cves for k, _n, _s, syn in marco.STATES if k == c for w in syn]

    def same(layer):
        name = marco.plain(layer["name"])
        # Del mismo tema y, si la frase nombra un estado, de ese estado: «Ecorregiones terrestres — F14B13» no es
        # la capa de «las regiones terrestres prioritarias de Tamaulipas».
        return bool(_THEME_LAYER.search(name)) and (not words or any(w in name for w in words))
    return any(same(l) for l in named)


def conabio_intent(text, n, context=None):
    from .source_rules import _FILE
    from .mexico_rules import _area, _named_layer
    if _FILE.search(text) or _NOT.search(n) or _OTHER.search(n):
        return None
    themes = conabio.themes_in(n)
    named = bool(_CONABIO.search(n))
    if not themes and not named:
        return None
    if _LIST.search(n):
        return "plan", {"message": "Reviso las capas de CONABIO descargadas.",
                        "steps": [{"tool": "list_conabio_downloads", "args": {}}]}
    bare = bool(re.match(r"^\W*(?:las?|los?|el|the|as?|os?|les?|l)?\s*(?:areas?|anps?|regiones|region|ecorregion\w*|"
                         r"ecoregion\w*|sitios?|aicas?|ramsar|reservas?|parques?|protected|priority|regioes|aires?|"
                         r"regions?|conabio)\b", n))
    if not (_DOWN.search(n) or bare or named):
        return None
    if _theme_layer(text, context) and not _FETCH.search(n):
        return None                      # «muestra las ANP Colima» = una capa que ya está en el proyecto
    codes = inegi.codes_in(text) + [c for c in usv.sheets250_in(text)]
    cves = [] if codes else [c for c in marco.states_in(n) if c != "00"]
    args = {}
    if codes:
        args["codes"] = codes
        where = ("de la carta %s" if len(codes) == 1 else "de las cartas %s") % ", ".join(codes)
    elif cves:
        args["state"] = marco.state(cves[0])["short"]
        where = "de %s" % args["state"]
    elif _NATIONAL.search(re.sub(r"\bparques? nacional(?:es)?\b|\bnational parks?\b", " ", n)):
        args["state"] = "México"
        where = "de todo México"
    else:
        area, name = _area(text, n, context)
        if area:
            args["area"] = area
            where = "de «%s»" % name if name else "del área"
        elif _named_layer(text, context):
            return None                  # «muestra las ANP» = una capa que ya está en el proyecto
        elif not themes:
            return None
        else:
            return "ask_info", {"message": "¿De qué zona quieres %s? Dime una carta (F14B24 o F14-6), un estado "
                                           "(«México» para todo el país) o la capa del área de estudio."
                                           % _names(themes)}
    if not themes:
        return "ask_info", {"message": "¿Qué capa de CONABIO quieres %s? Tengo áreas naturales protegidas (federales y "
                                       "estatales), regiones terrestres, hidrológicas y marinas prioritarias, "
                                       "ecorregiones, AICAS y sitios Ramsar." % where}
    args = dict({"themes": themes}, **args)
    return "plan", {"message": "Descargo de CONABIO %s %s." % (_names(themes), where),
                    "steps": [{"tool": "download_conabio", "args": args}]}


def _names(themes):
    names = [conabio.THEME[k]["name"].split(" (")[0].lower().replace("aicas", "AICAS") for k in themes]
    names = [x.replace("sitios ramsar", "sitios Ramsar") for x in names]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " y " + names[-1]


def to_spanish_phrase(text, context=None):
    """en/pt/fr → frase en español que conabio_intent entiende."""
    from ..core.text import normalize
    n = normalize(text).replace("’", "'")
    found = conabio_intent(text, n, context)
    if not found or found[0] != "plan":
        return None
    step = found[1]["steps"][0]
    if step["tool"] == "list_conabio_downloads":
        return "que capas de conabio tengo descargadas"
    a = step["args"]
    what = " y ".join(conabio.THEME[k]["words"][0] for k in a["themes"])
    if a.get("codes"):
        return "descarga %s de la carta %s" % (what, " ".join(a["codes"]))
    if a.get("state") == "México":
        return "descarga %s de todo mexico" % what
    if a.get("state"):
        return "descarga %s de %s" % (what, a["state"])
    from .source_rules import area_layer
    _id, name = area_layer(text, context)
    return "descarga %s de %s" % (what, ("«%s»" % name) if name else "este poligono")
