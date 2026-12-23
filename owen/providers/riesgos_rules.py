"""Consulta de temas y una zona explícita en México."""
import re

from .course_rules import _ask, _plan, _layers, _named
from ..core import riesgos_mx as data

_PATTERNS = {"ciclones": r"ciclon(?:es)?|huracan(?:es)?", "frio": r"frio|bajas temperaturas|heladas?",
             "nevadas": r"nevadas?", "granizo": r"graniz(?:o|adas?)", "sequia": r"sequias?"}
_ALL = "|".join(_PATTERNS.values())


def _state_only(name):
    """«en Tamaulipas» nombra el estado; «en Reynosa» un municipio."""
    from ..core import marco
    plain = marco.plain(name)
    return any(plain in syn for _k, _n, _s, syn in marco.STATES)


def place(text):
    match = re.search(r"\b(?:del? |en )(?:el )?(estado de |municipio (?:de )?)?(.+)$", text.strip(" ?."))
    if not match:
        return {}
    prefix, name = match.groups()
    parts = [p.strip() for p in name.split(",")]
    if len(parts) == 2 and all(parts):
        return {"municipality": parts[0], "state": parts[1]}
    if prefix == "estado de " or (not prefix and _state_only(name)):
        return {"state": name}
    return {"municipality": name}


def riesgos_intent(text, n, context=None):
    atlas = re.search(r"\batlas (?:municipal )?de riesgos(?: municipal)?\b", n)
    flood = re.search(r"\b(?:descarga|baja|trae)\w* (?:(?:el|las?|los) )?(?:zonas? de inundacion|"
                      r"(?:indice (?:anri )?de )?inundabilidad(?: anri)?|"
                      r"(?:mapas? de |indices? de )?(?:peligros?|riesgos?) (?:de |por )inundaci(?:on|ones))\b", n)
    if atlas or flood:
        parts = n[(atlas or flood).end():].split(" con ", 1)
        target = place(parts[0])
        extras = {}
        if len(parts) > 1:
            zones = _named(parts[1], _layers(context, "polygon"))
            elevation = _named(parts[1], _layers(context, "raster"))
            if flood or not (zones or elevation) or len(zones) > 1 or len(elevation) > 1:
                return _ask("Nombra una capa de zona de peligro o un MDE en metros para la consulta del atlas.")
            if zones:
                extras["zone"] = zones[0]["id"]
            if elevation:
                extras["dem"] = elevation[0]["id"]
        if not target.get("municipality") and flood and not atlas:
            return _ask("La inundación se consulta por municipio. ¿De cuál? Por ejemplo «descarga la inundabilidad de "
                        "Tampico, Tamaulipas».")
        if not target.get("municipality"):
            return _ask("Indica un municipio. Por ejemplo «atlas de riesgos de Reynosa, Tamaulipas».")
        name = ", ".join(target.values())
        if flood and not atlas:
            return _plan("Descargo una imagen del índice de inundabilidad ANRI a 100 años como referencia.",
                         [{"tool": "municipal_atlas", "args": {"municipality": name, "flood_only": True}}])
        if extras:
            return _plan("Haré el atlas con las capas indicadas. Revisa la cobertura y las unidades.",
                         [{"tool": "municipal_atlas", "args": {"municipality": name, **extras}}])
        return _plan("Prepararé un atlas exploratorio con fechas y limitaciones de cada fuente.",
                     [{"tool": "run_recipe", "args": {"name": "atlas_riesgos", "text": name}}])
    trigger = re.search(r"\b(?:cenapred|rmgir|atlas nacional de riesgos)\b", n)
    if not trigger:
        # «peligro por ciclones en Tamaulipas»: sólo con uno de los cinco temas y un lugar.
        trigger = re.search(r"\b(?:(?:mapa|indice|indicador(?:es)?) de )?(?:peligro|riesgo)s? (?:de|por) "
                            r"(?:(?:los|las|el|la) )?(?:" + _ALL + r")\b", n)
        if not trigger or not re.search(r"\b(?:en|de|del) (?!(?:los |las |el |la )?(?:" + _ALL + r")\b)\w", n[trigger.end():]):
            return None
    if re.search(r"\b(?:inundaci\w*|inundable\w*|desliz\w*|sism\w*|tsunami\w*|incendio\w*|volcan\w*)\b", n):
        return _ask("Tengo indicadores municipales de ciclones, frío, nevadas, granizo y sequía. ¿Cuál necesitas?")
    layers = _named(n, _layers(context, "polygon"))
    # Sin los temas, «de granizo del estado de Puebla» deja sólo el lugar.
    rest = re.sub(r"\b(?:(?:de|por|y|e|con) )?(?:(?:los|las|el|la) )?(?:" + _ALL + r")\b", " ", n[trigger.end():])
    args = place(re.sub(r"\s+", " ", rest))
    if len(layers) > 1:
        return _ask("¿Qué capa de polígonos uso como área?")
    if layers and not re.search(r"\b(?:municipio |estado de )", n):
        args = {"area": layers[0]["id"]}
    if not args:
        return _ask("Indica la zona. Por ejemplo «CENAPRED de Reynosa, Tamaulipas» o «RMGIR en mi capa cuenca».")
    args["themes"] = [key for key, rx in _PATTERNS.items() if re.search(r"\b(?:"+rx+r")\b", n)] or list(data.TOPICS)
    return _plan("Consultaré la RMGIR. "+data.NOTICE, [{"tool": "download_mx_hazards", "args": args}])
