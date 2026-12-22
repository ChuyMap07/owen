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


# Lo que puede acompañar a la palabra clave dentro de la misma idea: «con una paleta de Wada en verdes suaves»
_GLUE = set("a al an avec colores color cores cor couleurs couleur colors colours colour com con da das de del des dictionary do dos du e el em en "
            "and et y la las le les lo los na no numero number num n o of os para pela por the tons tones tono tonos tonalidades "
            "su sus un una une uma usa usando using use utilisant utilizando with in aux gama paleta paletas palette palettes "
            "combinacion combinaciones combinacao combinaison combination muy mas tipo style estilo japonesa japanese japonaise "
            "armonica armonicos harmonica harmonious bonita bonitos elegante sanzo wada book libro diccionario".split())
_START = {"con", "en", "usando", "with", "using", "in", "com", "em", "avec", "utilizando", "utilisant", "usa", "use", "a"}
_MAP_WORD = re.compile(r"\b(?:mapas?|maps?|cartes?|laminas?|layouts?|composicion|mise en page|diseno)\b")
_NEW_MAP = re.compile(
    r"\b(?:haz\w*|crea\w*|arma\w*|genera\w*|prepara\w*|disena\w*|elabora\w*|quiero|necesito|dame|make|create|build|design|"
    r"prepare|i want|i need|faca|faz|crie|gere|monte|quero|fais|cree|creer|genere|je veux)\b(?:\s+\w+){0,5}?\s+"
    r"(?:mapas?|maps?|cartes?|laminas?|layouts?|composicion|mise en page)\b|"
    r"^(?:(?:un|una|a|um|uma|une)\s+)?(?:mapas?|map|carte|lamina)\b|\b(?:embellec\w*|redisen\w*|beautify|redesign|embelez\w*|redesenh\w*|embelli\w*)\b")
_LAYOUT = re.compile(r"\b(?:layouts?|laminas?|mise en page|composicion|diseno)\b")


def split(text, context=None):
    """(paleta, frase sin la paleta): «haz un mapa bonito de los ríos con una paleta de Wada en verdes» →
    («verde», «haz un mapa bonito de los ríos»). (None, texto) si la frase no nombra una paleta de Wada."""
    words = [(m.start(), m.end(), normalize(m.group(0))) for m in re.finditer(r"[\w#º°.]+", text)]
    flat = normalize(text)
    if not _TRIGGER.search(flat):
        return None, text
    tone = {w for group in (wada.FAMILIES, wada.MOODS) for ws in group.values() for w in ws}
    keys = [i for i, w in enumerate(words) if w[2].strip(".") in ("wada", "sanzo")] or \
        [i for i, w in enumerate(words) if re.match(r"(?:combina|palet)", w[2])]
    if not keys:
        return None, text

    def belongs(i):
        w = words[i][2].strip(".")
        gap = text[words[i - 1][1]:words[i][0]] if i else ""
        return (w in _GLUE or w in tone or re.match(r"#?\d{1,3}$", w)) and "«" not in gap and '"' not in gap
    a = b = keys[0]
    while a > 0 and belongs(a - 1) and not re.search(r"[;:]", text[words[a - 1][1]:words[a][0]]):
        a -= 1
        if words[a][2] in ("con", "with", "com", "avec", "usando", "using", "utilizando", "utilisant"):
            break
    while b + 1 < len(words) and belongs(b + 1) and not re.search(r"[;:.»\"]", text[words[b][1]:words[b + 1][0]]):
        b += 1
    while b > keys[-1] and words[b][2] in _GLUE and words[b][2] not in tone:
        b -= 1                              # «… verdes para Instagram»: el «para» es de lo que sigue
    while a < keys[0] and words[a][2] in ("de", "del", "la", "el", "los", "las", "y", "o") and a and \
            words[a - 1][2] not in _START:
        a += 1
    piece = text[words[a][0]:words[b][1]]
    bare = re.search(r"(?<![\d:])\d{1,3}(?![\d:])", piece)
    pid = wada.number_in(piece) or (int(bare.group(0)) if bare and 1 <= int(bare.group(0)) <= wada.TOTAL else None)
    rest = (text[:words[a][0]].rstrip(" ,") + " " + text[words[b][1]:].lstrip(" ")).strip()
    return ("%d" % pid if pid else _query(normalize(piece)) or "wada"), re.sub(r"\s+([,.;])", r"\1", rest).strip(" ,")


def _map_plan(text, n, context):
    """Un mapa completo con colores de Wada: de población, de una capa por un campo o con diseño."""
    if not (_NEW_MAP.search(n) and _MAP_WORD.search(n)) or re.search(r"\b(?:estiliz\w*|style|stylise\w*) (?:el |the |la |o )?"
                                                                      r"(?:mapa|map|carte)\b", n):
        return None
    spec, rest = split(text, context)
    if spec is None:
        return None
    from .layout_rules import design_intent
    from .poblacion_rules import population_intent
    rn = normalize(rest)
    found = population_intent(rest, rn, context)
    if found and found[0] == "plan" and any(s["tool"] == "make_population_map" for s in found[1]["steps"]):
        for s in found[1]["steps"]:
            if s["tool"] == "make_population_map":
                s["args"]["colors"] = "wada" if spec == "wada" else "wada " + spec
        return found
    found = design_intent(rest, rn, context, palette=spec)
    if not found:
        return None
    steps = found[1]["steps"]
    from ..core import gis_knowledge as gk
    named = gk.mentioned_layers(rn, gk.context_layers(context)) if context else []
    if len(named) == 1 and "layout" not in steps[0]["args"]:
        from .pastel_rules import field_of
        field = field_of(rest, named[0])
        if field:
            pick = {"palette": int(spec)} if spec.isdigit() else {} if spec == "wada" else {"query": spec}
            steps.insert(0, {"tool": "apply_color_palette", "args": dict(pick, layers=[named[0]["name"]], field=field)})
    return found


def _query(text):
    fams, moods = wada.terms_in(text)
    plain = {w for ws in wada.FAMILIES.values() for w in ws}        # «blue» a secas es la familia, no el tono «Blue»
    return " ".join(fams + moods + [c for c in wada.names_in(text) if normalize(c) not in plain])


def palette_intent(text, n, context=None):
    if not _TRIGGER.search(n):
        return None
    if re.search(r"\bwada\b|\bsanzo\b|\d", n) or _NEW_MAP.search(n):
        found = _map_plan(text, n, context)
        if found:
            return found
        if _LAYOUT.search(n) and not _FIND.search(n) and re.search(r"^\s*- layout '", context or "", re.M):
            return None                     # el layout que ya existe: edit_layout_rules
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
    step = found[1]["steps"][-1]
    a = step["args"]
    if step["tool"] in ("design_map", "make_population_map") or _NEW_MAP.search(n):
        spec, rest = split(text, context)
        spec = spec or "wada"
        tail = " con la combinacion %s de wada" % spec if spec.isdigit() else \
            " con una paleta de wada" + ("" if spec == "wada" else " " + spec)
        from .poblacion_rules import to_spanish_phrase as people
        base = people(rest, context)
        if base:
            return base + tail
    if step["tool"] == "design_map":
        from .layout_rules import spanish_design
        field = found[1]["steps"][0]["args"].get("field")
        return spanish_design(a, field) + tail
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
