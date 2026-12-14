"""Reglas de las paletas de Sanzo Wada: «aplica la combinación 120 a municipios», «estiliza el mapa con colores de
Wada terrosos», «muéstrame paletas de Wada con azules». Sólo se activan con «Wada/Sanzo», con «combinación/paleta» y
un número, o con «paleta/combinación armónica/estilizada…», para no chocar con «pinta la capa de rojo»."""

import re

from ..core import wada
from ..core.text import normalize

_TRIGGER = re.compile(
    r"\bwada\b|\bsanzo\b|"
    r"\b(?:combinaci\w*|paletas?|palette|palettes|combination|combinations|combinaison)\s*(?:de colou?res?\s*)?"
    r"(?:n\.?\s*[o°º]?\s*|#|numero\s*|number\s*|no\.?\s*)?\d{1,3}\b|"
    r"\b(?:paletas?|palettes?|combinaci\w*|combinations?|combinaisons?)\s+(?:de colou?res?\s+)?"
    r"(?:armonic\w*|harmoni\w*|estiliz\w*|elegant\w*|bonit\w*|japones\w*|japanese|japonais\w*)")
_FIND = re.compile(
    r"\b(?:muestr\w*|ensen\w*|busc\w*|sugier\w*|suger\w*|recomiend\w*|recomend\w*|propon\w*|dame|quiero ver|"
    r"cuales|que (?:paletas|combinaciones)|lista\w*|ver)\b|\?|"
    r"\b(?:show|find|suggest|recommend|list|which|mostr\w*|mostre|sugira|montre\w*|cherch\w*|propos\w*|quelles?)\b")
_APPLY = re.compile(
    r"\b(?:aplic\w*|usa|use|usar|utiliz\w*|pon|ponle|ponles|pint\w*|colore\w*|estiliz\w*|dale|dales|cambi\w*|"
    r"apply|paint|colou?r|style|styli[sz]\w*|appliqu\w*|utilis\w*|peins\w*|colori\w*|aplique|use|pinte)\b")
_FIELD = re.compile(r"\b(?:por|by|par|pelo|pela)\s+(?:el\s+|the\s+|le\s+|o\s+)?(?:campo|field|champ)\s+[«\"']?"
                    r"([A-Za-z_][\w]*)", re.I)


def _query(text):
    fams, moods = wada.terms_in(text)
    return " ".join(fams + moods + wada.names_in(text))


def palette_intent(text, n, context=None):
    if not _TRIGGER.search(n):
        return None
    pid = wada.number_in(text)
    layers = []
    if context:
        from ..core import gis_knowledge as gk
        names = [l["name"] if isinstance(l, dict) else str(l) for l in gk.context_layers(context)]
        nn = " %s " % " ".join(re.findall(r"[a-z0-9_]+", n))
        layers = [nm for nm in names if " %s " % " ".join(re.findall(r"[a-z0-9_]+", normalize(nm))) in nn]
        if not layers:
            layers = [l["name"] if isinstance(l, dict) else str(l)
                      for l in (gk.mentioned_layers(text, gk.context_layers(context)) or [])]
    m = _FIELD.search(text)
    field = m.group(1) if m else None
    rest = normalize(text)              # los colores se buscan sin los nombres de capa ni de campo («Corrientes de agua»)
    for nm in layers + ([field] if field else []):
        rest = rest.replace(normalize(nm), " ")
    query = _query(rest)
    wants_find = bool(_FIND.search(n)) and not (layers or field) and not re.search(
        r"\b(?:aplic\w*|apply|appliqu\w*|estiliz\w*|styli[sz]\w*)\b", n)
    if wants_find or not _APPLY.search(n):
        args = {}
        if query:
            args["query"] = query
        if pid:
            args["query"] = "combinacion %d" % pid
        size = re.search(r"\b(?:de\s+)?([234]|dos|tres|cuatro|two|three|four|deux|trois|quatre)\s+"
                         r"(?:colou?res|cores|couleurs)\b", n)
        if size:
            words = {"dos": 2, "tres": 3, "cuatro": 4, "two": 2, "three": 3, "four": 4, "deux": 2, "trois": 3,
                     "quatre": 4}
            args["size"] = int(words.get(size.group(1), size.group(1)))
        return "plan", {"message": "Busco combinaciones de color de Sanzo Wada.",
                        "steps": [{"tool": "find_color_palettes", "args": args}]}
    args = {}
    if pid:
        args["palette"] = pid
    elif query:
        args["query"] = query
    if layers:
        args["layers"] = layers
    if field:
        args["field"] = field
    where = ", ".join("«%s»" % l for l in layers)
    if pid:
        msg = ("Aplico la combinación n.º %d de Wada a %s." % (pid, where)) if layers else \
            ("Aplico la combinación n.º %d de Wada a las capas visibles." % pid)
    elif query:
        msg = ("Aplico una combinación de Wada (%s) a %s." % (query, where)) if layers else \
            ("Aplico una combinación de Wada (%s) a las capas visibles." % query)
    else:
        msg = ("Aplico una combinación de Wada a %s." % where) if layers else \
            "Aplico una combinación de Wada a las capas visibles."
    return "plan", {"message": msg,
                    "steps": [{"tool": "apply_color_palette", "args": args}]}


def to_spanish_phrase(text, context=None):
    """en/pt/fr → frase en español para las reglas («apply Wada combination 120 to rivers» → «aplica la
    combinacion 120 de wada a rivers»)."""
    from ..core.text import normalize
    n = normalize(text)
    found = palette_intent(text, n, context)
    if not found:
        return None
    step = found[1]["steps"][0]
    a = step["args"]
    if step["tool"] == "find_color_palettes":
        out = "muestra paletas de wada"
        if a.get("query"):
            out += " " + a["query"]
        if a.get("size"):
            out += " de %d colores" % a["size"]
        return out
    out = "aplica la combinacion %d de wada" % a["palette"] if a.get("palette") else \
        "aplica una paleta de wada %s" % a.get("query", "")
    if a.get("layers"):
        out += " a " + ", ".join(a["layers"])
    if a.get("field"):
        out += " por el campo " + a["field"]
    return " ".join(out.split())
