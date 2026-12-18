"""Reglas para el Censo de Población y Vivienda de INEGI (B3), en es/en/pt/fr:

- «población por municipio de Colima», «mapa de viviendas sin agua por AGEB de Colima», «descarga el censo de
  Jalisco por localidad», «population by municipality of Oaxaca», «população indígena por município de Chiapas»
  → download_census(states, level, variables)
- «descarga el censo» (sin estado) → pregunta de qué estado
- «¿qué datos del censo tengo descargados?» → list_census_downloads

Sin la palabra «censo» hace falta una variable del Censo (población, viviendas sin agua…) Y un estado de México, y
que la frase no hable de una capa del proyecto ni de seleccionar o filtrar (eso es de la capa que ya está cargada).
"""

import re

from ..core import censo, marco

_CENSUS = re.compile(r"\b(?:censos?|census|recenseamento|recensement|datos censales|datos del censo|"
                     r"poblacion y vivienda|population and housing|iter)\b")
_LIST = re.compile(r"^[¿]?(?:que|cuales|which|what|quais|quels?|quelles?)\b.*\b(?:tengo|descargad\w*|downloaded|"
                   r"have|tenho|baixad\w*|telecharge\w*|j ai)\b")
_EDIT = re.compile(r"\b(?:selecciona\w*|select\w*|seleciona\w*|filtra\w*|filter\w*|mayor(?:es)? (?:a|que|de)|"
                   r"menor(?:es)? (?:a|que|de)|greater|less than|more than|mas de|menos de|maior|menor que|"
                   r"superieur|inferieur|calcula\w*|campo|field|columna|column|etiqueta\w*|label\w*|"
                   r"buffer|zona de influencia|cerca de|near|join|une\b|unir)\b")
_OTHER = re.compile(r"\b(?:mundo|world|monde|estados unidos|usa|eeuu|united states|etats unis|brasil|brazil|"
                    r"argentina|peru|colombia|chile|guatemala|espana|spain|canada|europa|africa|asia)\b")
_PER = re.compile(r"\b(?:por|by|per|par|a nivel de|at|nivel)\b")


def _named_layer(text, context):
    from .mexico_rules import _named_layer as named
    return named(text, context)


def _census_layer(text, context):
    """¿La frase nombra una capa del proyecto que ya trae datos del Censo? Una capa del Marco («Municipios de
    Tamaulipas») no tiene población: pedir «población por municipio de Tamaulipas» sigue siendo bajar el Censo."""
    from ..core import gis_knowledge as gk
    layers = gk.context_layers(context or "")
    named = gk.mentioned_layers(text, layers) if layers else []
    cves = [c for c in marco.states_in(text) if c != "00"]
    words = [w for c in cves for k, _n, _s, syn in marco.STATES if k == c for w in syn]
    # «densidad de población de Colima por municipio» con la capa nacional «Población hablante de lengua
    # indígena» cargada: esa capa no es de Colima, así que sigue siendo bajar el Censo de Colima
    return any(re.search(r"censo|census|poblac|pobtot|habitantes", marco.plain(l["name"])) and
               (not words or any(re.search(r"\b%s\b" % re.escape(w), marco.plain(l["name"])) for w in words))
               for l in named)


def censo_intent(text, n, context=None):
    from .source_rules import _FILE
    if _FILE.search(text) or _OTHER.search(n):
        return None
    word = bool(_CENSUS.search(n))
    cols = censo.variables_in(n)
    if not word and not cols:
        return None
    cves = [c for c in marco.states_in(n) if c != "00"]
    if _LIST.search(n) and word and not cves:
        return "plan", {"message": "Reviso los datos del Censo descargados.",
                        "steps": [{"tool": "list_census_downloads", "args": {}}]}
    if not word:
        # sin «censo»: variable + estado + nivel o mapa, y nada que suene a una capa ya cargada
        if not cves or _EDIT.search(n) or _census_layer(text, context):
            return None
        if not (censo.level_of(n) or re.search(r"\b(?:mapa|map|carte|descarg\w*|baj\w*|download\w*|baix\w*|"
                                               r"telecharg\w*|dame|quiero|muestra\w*|show|mostre|montre)\b", n)):
            return None
    elif _EDIT.search(n) and _named_layer(text, context):
        return None
    level = censo.level_of(n) or "municipios"
    if not cves:
        return "ask_info", {"message": "¿De qué estado quieres los datos del Censo? Se bajan por estado, p. ej. "
                                       "«población por municipio de Colima» o «censo por AGEB de Querétaro»."}
    if len(cves) > 4:
        return "ask_info", {"message": "Son %d estados; dime hasta 4 a la vez (el Censo se baja por estado)."
                                       % len(cves)}
    args = {"states": [marco.state(c)["short"] for c in cves], "level": level}
    wanted = [c for c in cols if c != "POBTOT"] or ([] if not cols else ["POBTOT"])
    if wanted:
        args["variables"] = wanted
    what = ", ".join(censo.LABEL[c].lower() if not censo.LABEL[c].startswith(("AGEB",)) else censo.LABEL[c]
                     for c in wanted) if wanted else "las variables principales"
    per = {"municipios": "por municipio", "localidades": "por localidad", "ageb": "por AGEB urbana",
           "manzanas": "por manzana"}[level]
    return "plan", {"message": "Bajo el Censo de INEGI de %s (%s, %s) y lo uno al Marco Geoestadístico para el mapa."
                               % (" y ".join(args["states"]), what, per),
                    "steps": [{"tool": "download_census", "args": args}]}


_ES = {"municipios": "por municipio", "localidades": "por localidad", "ageb": "por ageb", "manzanas": "por manzana"}


def to_spanish_phrase(text, context=None):
    """en/pt/fr → frase en español que censo_intent entiende."""
    from ..core.text import normalize
    n = normalize(text).replace("’", "'")
    found = censo_intent(text, n, context)
    if not found or found[0] != "plan":
        return None
    step = found[1]["steps"][0]
    if step["tool"] == "list_census_downloads":
        return "que datos del censo tengo descargados"
    args = step["args"]
    vars_ = " y ".join(args.get("variables") or [])
    return "descarga el censo %s%s de %s" % (_ES[args["level"]], (" con " + vars_) if vars_ else "",
                                             " y ".join(args["states"]))
