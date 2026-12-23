"""Reglas para el Marco Geoestadístico y el Continuo de Elevaciones Mexicano (INEGI), en es/en/pt/fr:

- «descarga los municipios de Jalisco», «baja los estados y municipios de Nuevo León y Coahuila»,
  «descarga los estados de México (los más recientes)», «download the municipalities of Oaxaca»
  → download_marco_geo(states, levels)
- «descarga las localidades y AGEB de Puebla» → levels localidades, ageb
- «¿qué estados/municipios tengo descargados?» → list_marco_downloads
- «descarga el MDE de la carta F14B24», «baja el continuo de elevaciones de Tamaulipas», «descarga el CEM del área
  de estudio», «download the DEM of chart F14B24» → download_cem(codes | state | area)
- «¿qué recortes del CEM tengo?» → list_cem_downloads

Nunca un año fijo: la herramienta busca la edición más reciente cada vez.
"""

import re

from ..core import inegi, marco

_DOWN = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alos|alas|ala|en)|obten\w*|consigue\w*|traeme|trae|dame|quiero|"
                   r"necesito|download\w*|get|fetch|grab|give me|i want|i need|baix\w*|quero|preciso|telecharg\w*|"
                   r"recupere?|je veux|donne\w*|carga\w*|cargame|agrega\w*|anade\w*|pon|ponme|load|add|"
                   r"carregue|adicione|charge|ajoute)\b")
_ANALYSIS = re.compile(r"\b(?:pendientes?|sombread\w*|hillshade|slope|aspect\w*|orientacion|curvas de nivel|"
                       r"contour\w*|cuencas?|watershed|flujo|acumulacion|reclasific\w*|calcul\w*|recorta\w*|"
                       r"clip|declividade|pente|courbes|mapa de climas?|climas?)\b")
_MX = re.compile(r"\b(?:mexico|republica mexicana|mexicanos?|del pais|de todo el pais|nacional|todo el pais|"
                 r"inegi|marco geoestadistico|geostatistical framework|national|whole country|pais inteiro|"
                 r"tout le pays)\b")
_OTHER = re.compile(r"\b(?:mundo|world|monde|estados unidos|usa|eeuu|united states|etats unis|brasil|brazil|"
                    r"argentina|peru|colombia|chile|guatemala|espana|spain|canada|europa|africa|asia)\b")
_LIST = re.compile(r"^[¿]?(?:que|cuales|which|what|quais|quels?|quelles?)\b.*\b(?:tengo|descargad\w*|downloaded|"
                   r"have|tenho|baixad\w*|telecharge\w*|j ai)\b")
_DEM = re.compile(r"\b(?:continuo de elevaciones|continuo nacional de elevaciones|cem|modelos? digitale?s? de "
                  r"(?:elevacion\w*|terreno)|mde|mdt|dem|dtm|elevation model|elevation data|elevaciones|"
                  r"altimetri\w*|relieve|modelo digital de elevacao|modele numerique de terrain|mnt|mne|"
                  r"donnees d altitude|dados de elevacao|elevation)\b")
_CEM_WORD = re.compile(r"\b(?:continuo de elevaciones|continuo nacional de elevaciones|cem)\b")


def _area(text, n, context):
    from .source_rules import _AREA, _SELECTED, area_layer
    from ..core import gis_knowledge as gk
    layers = gk.context_layers(context or "")
    named = gk.mentioned_layers(text, layers) if layers else []
    if named:
        return area_layer(text, context)
    if _AREA.search(n) or _SELECTED.search(n) or re.search(
            r"\b(?:seleccion\w*|selected|selecionad\w*|area de estudio|zona de estudio|study area|poligonos?|"
            r"polygons?|cuenca|watershed|bacia|bassin|area d etude|zone d etude|zona de estudo|mi area|my area)\b", n):
        return area_layer(text, context)
    return None, None


def _named_layer(text, context):
    """¿La frase nombra una capa del proyecto? («los municipios de Tamaulipas» puede ser una capa ya cargada)."""
    from ..core import gis_knowledge as gk
    layers = gk.context_layers(context or "")
    named = gk.mentioned_layers(text, layers) if layers else []
    cves = marco.states_in(text)
    if cves:       # «los municipios de la CDMX» con una capa «municipios» (de otro lado): sigue siendo descarga
        words = [w for c in cves for k, _n, _s, syn in marco.STATES if k == c for w in syn]
        return any(any(w in marco.plain(l["name"]) for w in words) for l in named)
    return bool(named)


def marco_intent(text, n, context=None):
    """Estados, municipios, localidades, AGEB… del Marco Geoestadístico."""
    from .source_rules import _FILE
    if _FILE.search(text) or inegi.codes_in(text) or _DEM.search(n):
        return None
    if re.search(r"\b(?:complemento|plugin|extension|extensao)\b", n):
        return None          # «carga los municipios con el complemento Índices INEGI»: opción de ese complemento
    if re.search(r"\bcrecimiento\b", n):
        return None          # «el crecimiento por AGEB de Colima» pide datos del Censo, no los límites
    levels = marco.levels_in(n)
    if not levels and re.search(r"\bmarco geoestadistico\b", n):
        levels = ["estados", "municipios"]      # «descarga el marco geoestadístico de Nuevo León»
    if not levels:
        return None
    if _LIST.search(n) and not marco.states_in(n):
        if re.search(r"\b(?:estados?|municipios?|marco|states?|municipalit\w*|etats?|communes?)\b", n):
            return "plan", {"message": "Reviso el Marco Geoestadístico descargado.",
                            "steps": [{"tool": "list_marco_downloads", "args": {}}]}
        return None
    cves = marco.states_in(n)
    bare = bool(cves) and bool(re.match(r"^\W*(?:los|las|el|la|the|os|as|les)?\s*(?:estados?|municipios?|"
                                        r"localidades|ageb|manzanas|municipalit\w*|communes|municipes)\b", n)) \
        and not _named_layer(text, context)
    if not bare and (cves or _MX.search(n)) and not _named_layer(text, context) and re.match(
            r"^\W*(?:carga\w*|agrega\w*|anade\w*|abre|abreme|pon|ponme|muestra\w*|mete\w*|load|add|show|"
            r"carrega\w*|charge\w*|ajoute\w*)\s+(?:(?:los|las|el|la|the|os|as|les)\s+)?(?:estados?|municipios?|"
            r"localidades|ageb|manzanas|entidades|limites?|division|states|municipalit\w*|communes|municipes)\b", n):
        bare = True                             # «carga los estados de México»: el Marco (no una capa del proyecto)
    if not (_DOWN.search(n) or bare) or _OTHER.search(n):
        return None
    national = bool(re.search(r"\b(?:de|of|do|du) (?:la republica|todo el pais|mexico|el pais|the country|"
                              r"o pais|du pays)\b|\b(?:nacional|national|todo el pais|whole country)\b", n)) \
        and not cves
    if not cves and not national:
        # «descarga los estados más recientes»: sólo «estados» (sin país, sin otra fuente) = los de México
        if levels == ["estados"] and re.search(r"\b(?:descarg\w*|baj\w*|download\w*|baix\w*|telecharg\w*)\b", n) \
                and not re.search(r"\b(?:capas?|layers?|de la capa)\b", n):
            national = True
        elif _MX.search(n):
            national = True
        else:
            return None
    # el verbo genérico «carga/agrega» sin «INEGI», «marco» ni estado sería una capa del proyecto
    if not bare and not re.search(r"\b(?:descarg\w*|baj\w*|download\w*|baix\w*|telecharg\w*|obten\w*|"
                                  r"consigue\w*|dame|quiero|necesito|give me|want|need|quero|preciso|veux|donne\w*)\b",
                                  n) and not re.search(r"\b(?:inegi|marco geoestadistico)\b", n):
        return None
    if national:
        extra = [l for l in levels if l in ("manzanas", "ejes")]
        if extra and not cves:
            return None                 # «localidades de México» sin estado: que lo pregunte la herramienta
    args = {"levels": levels}
    if cves:
        args["states"] = [marco.state(c)["short"] for c in cves]
    else:
        args["states"] = ["México"]
    what = " y ".join(marco.LEVELS[l][1].lower() if l != "ageb" else "AGEB" for l in levels)
    where = ", ".join(args["states"]) if cves else "todo México"
    return "plan", {"message": "Descargo de INEGI %s de %s, del Marco Geoestadístico más reciente." % (what, where),
                    "steps": [{"tool": "download_marco_geo", "args": args}]}


def cem_intent(text, n, context=None):
    """MDE del Continuo de Elevaciones Mexicano por carta, estado o área."""
    from .source_rules import _FILE
    if _FILE.search(text) or not _DEM.search(n):
        return None
    if _LIST.search(n) and re.search(r"\b(?:recortes?|cem|mde|dem|mdt|continuo)\b", n):
        return "plan", {"message": "Reviso los recortes del CEM descargados.",
                        "steps": [{"tool": "list_cem_downloads", "args": {}}]}
    bare = bool(re.match(r"^\W*(?:el|la|los|the|o|le)?\s*(?:continuo de elevaciones|cem|mde|mdt|dem|relieve|"
                         r"modelo digital)\b", n)) and not _named_layer(text, context)
    if not (_DOWN.search(n) or bare) or _ANALYSIS.search(n) or _OTHER.search(n):
        return None
    strong = bare or bool(re.search(r"\b(?:descarg\w*|baj\w*|download\w*|baix\w*|telecharg\w*|obten\w*|consigue\w*|"
                            r"dame|quiero|necesito|give me|want|need|quero|preciso|veux)\b", n))
    codes = inegi.codes_in(text)
    cves = [] if codes else marco.states_in(n)
    args = {}
    if codes:
        args["codes"] = codes
        where = "de la carta %s" % ", ".join(codes) if len(codes) == 1 else "de las cartas %s" % ", ".join(codes)
    elif cves:
        args["state"] = marco.state(cves[0])["short"]
        where = "de %s" % args["state"]
    else:
        area, name = _area(text, n, context)
        if not area:
            return None
        args["area"] = area
        where = "de «%s»" % name if name else "de la capa activa"
    if not strong and not _CEM_WORD.search(n) and not re.search(r"\binegi\b", n):
        return None                      # «carga el MDE de la cuenca» = un ráster del proyecto
    return "plan", {"message": "Descargo el Continuo de Elevaciones Mexicano (MDE de INEGI, versión más reciente) "
                               "%s." % where,
                    "steps": [{"tool": "download_cem", "args": args}]}


def to_spanish_phrase(text, context=None):
    """en/pt/fr → frase en español que estas reglas entienden."""
    from ..core.text import normalize
    n = normalize(text).replace("’", "'")
    found = cem_intent(text, n, context) or marco_intent(text, n, context)
    if not found:
        return None
    step = found[1]["steps"][0]
    tool, args = step["tool"], step["args"]
    if tool == "list_marco_downloads":
        return "que estados y municipios tengo descargados"
    if tool == "list_cem_downloads":
        return "que recortes del cem tengo descargados"
    if tool == "download_marco_geo":
        what = " y ".join({"rurales": "localidades rurales", "ejes": "ejes viales"}.get(l, l) for l in args["levels"])
        st = args.get("states") or ["México"]
        return "descarga %s de %s" % (what, " y ".join(st))
    if args.get("codes"):
        return "descarga el mde de la carta %s" % " ".join(args["codes"])
    if args.get("state"):
        return "descarga el continuo de elevaciones de %s" % args["state"]
    from .source_rules import area_layer
    _id, name = area_layer(text, context)
    return "descarga el continuo de elevaciones de %s" % (("«%s»" % name) if name else "este poligono")
