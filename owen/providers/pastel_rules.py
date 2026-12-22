"""Colores pastel y mapas estadísticos del país (2.49.0): «pinta los municipios con colores pastel», «mapa de escolaridad
en pastel», «usa pastel azul y amarillo en municipios por POBTOT».

Los mapas de población ya salen en pastel: aquí sólo se quita la palabra del color para que esa regla los entienda.
El estilo pastel de un layout lo atienden layout_rules (mapa nuevo) y edit_layout_rules (mapa que ya existe)."""

import re

from ..core import pastel, timeline
from ..core.text import normalize

_PHRASE = re.compile(
    r"\s*,?\s*\b(?:(?:con|en|usando|a|de|with|in|using|com|em|avec|dans|des)\s+)?(?:(?:los|unos|the|soft|as)\s+)?"
    r"(?:colores?\s+|tonos?\s+|paleta\s+|gama\s+|cores\s+|couleurs\s+|colou?rs?\s+)?(?:de\s+)?pastel(?:es|s)?\b"
    r"(?:\s+(?:colou?rs?|tones?|colores))?"
    r"(?:\s*(?:,|:|en|de)?\s*(?:azul(?:es)?|amarill[oa]s?|verdes?|morad[oa]s?|lilas?|violetas?)(?:\s*(?:,|y|e)\s*)?)*", re.I)
_VERB = re.compile(r"\b(?:pinta\w*|colorea\w*|pon\w*|usa\w*|aplica\w*|cambia\w*|dale|quiero|haz\w*|estiliza\w*|paint|colou?r|apply|use|"
                   r"make|give|pinte|aplique|use|colorie\w*|applique\w*|utilise\w*|mets)\b")
_FIELD = re.compile(r"\b(?:por|segun|según|campo|by|using field|selon|par)\s+(?:el\s+campo\s+|la\s+columna\s+|campo\s+)?[«\"']?(\w+)[»\"']?", re.I)


def strip(text):
    return re.sub(r"\s{2,}", " ", _PHRASE.sub(" ", text)).strip(" ,.")


def field_of(text, layer):
    """Campo nombrado en la frase («por POBTOT», «según la población») que existe en la capa del contexto."""
    from .lab_rules import field_in
    fields = layer.get("fields") or []
    for m in _FIELD.finditer(text):
        want = normalize(m.group(1))
        exact = [f for f in fields if normalize(f[0] if isinstance(f, (list, tuple)) else f) == want]
        field = exact[0] if exact else None
        if field is None and fields and isinstance(fields[0], (list, tuple)):
            field = field_in(m.group(1), fields, layer["name"])
        if field:
            return field[0] if isinstance(field, (list, tuple)) else field
    return None


def pastel_intent(text, n, context=None):
    """("plan", …) con make_population_map o apply_pastel_colors; None si la frase no pide pastel."""
    vivid = re.search(r"\bcolores vivos\b", n)
    if not (pastel.mentions(n) or vivid) or timeline.STRONG.search(n) or re.search(r"\?$|^(?:que|como|cual)\b|\bwada\b|\bsanzo\b", n):
        return None
    if re.search(r"\bbivariad\w*|\bbivariate\b", n):
        from .course_maps import carto_intent
        found = carto_intent(strip(text), normalize(strip(text)), context)
        if found and found[0] == "plan":
            for s in found[1]["steps"]:
                if s["tool"] == "bivariate_map":
                    s["args"]["palette"] = "pastel"
        return found
    rest = strip(text) if not vivid else re.sub(r"(?i)\s*\b(?:con|en)\s+colores\s+vivos\b", "", text).strip()
    rn = normalize(rest)
    from ..core import gis_knowledge as gk
    layers = gk.context_layers(context) if context else []
    named = gk.mentioned_layers(rn, layers) if layers else []
    from .poblacion_rules import population_intent
    if not (named and re.search(r"\b(?:capa|layer|camada|couche)\b", n)):
        found = population_intent(rest, rn, context)
        if found and found[0] == "plan":
            if vivid:
                for s in found[1]["steps"]:
                    if s["tool"] == "make_population_map":
                        s["args"]["colors"] = "vivo"
            return found
    if re.search(r"\b(?:layout|diseno|lamina)\b", n) and not named:
        return None
    if named and _VERB.search(n) and not re.search(r"\b(?:etiquetas?|labels?)\b", n):
        cols = pastel.colors_in(n)
        args = {"layers": [l["name"] for l in named][:6]}
        if vivid:
            args["colors"] = "vivo"
        elif cols and len(cols) < 4:
            args["colors"] = " y ".join(cols)
        if len(named) == 1:
            field = field_of(rest, named[0])
            if field:
                args["field"] = field
        if len(args["layers"]) == 1 and re.search(r"\b(?:mapa|map|carte)\b", n):
            return "plan", {"message": "Pongo los colores pastel y armo el mapa.",
                            "steps": [{"tool": "apply_pastel_colors", "args": args},
                                      {"tool": "design_map", "args": {"layer": args["layers"][0], "style": "pastel"}}]}
        return "plan", {"message": "Pongo los colores pastel.", "steps": [{"tool": "apply_pastel_colors", "args": args}]}
    if re.search(r"\b(?:estadistic\w*|mexico|pais|estados|statistical)\b", n) and re.search(r"\b(?:mapa|map|carte)\b", n) and \
            not re.search(r"\bestilo\b|\bstyle\b", n):
        return "ask_info", {"message": "¿Qué dato quieres en el mapa: población, crecimiento, migración, escolaridad, viviendas con "
                                       "internet u otra variable del Censo? También puedo usar un campo de una capa tuya."}
    if re.search(r"\b(?:capas|mapa|todo|layers|map)\b", n) and re.search(r"\b(?:pinta\w*|colorea\w*|aplica\w*|usa\w*|dale)\b", n):
        return "plan", {"message": "Pongo los colores pastel.", "steps": [{"tool": "apply_pastel_colors", "args": {}}]}
    return None


def to_spanish_phrase(text, context=None):
    """en/pt/fr con «pastel» → la forma española, conservando capa y campo."""
    n = normalize(text)
    if not pastel.mentions(n) or timeline.STRONG.search(n) or re.search(r"\b(?:layout|mise en page)\b", n):
        return None
    if re.search(r"\b(?:style|estilo)\b", n):
        return None
    rest = strip(text)
    from .poblacion_rules import to_spanish_phrase as people
    out = people(rest, context)
    if out:
        return out + " con colores pastel"
    from ..core import gis_knowledge as gk
    named = gk.mentioned_layers(normalize(rest), gk.context_layers(context)) if context else []
    if not named:
        return None
    m = _FIELD.search(rest)
    return "pinta %s%s con colores pastel" % (" y ".join(l["name"] for l in named), " por el campo %s" % m.group(1) if m else "")
