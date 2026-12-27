"""Peticiones sobre las capas del proyecto que nombran sus VALORES, no sus campos:

- «¿cuántas primarias tienen más de 300 alumnos?»       → Escuelas, nivel = 'Primaria' y alumnos > 300
- «cuántos kilómetros de carretera federal hay»          → Carreteras, tipo = 'Federal'
- «selecciona los municipios con más de 50 mil habitantes en 2020»
- «que sólo se vean las carreteras estatales»

Los valores salen de las líneas «VALORES [id] campo: a | b» que QGIS agrega al contexto de las reglas
(`QgisTools.values_context`). Regla de oro: cada palabra de la petición tiene que quedar explicada (la acción, la capa, un
valor, una condición o una palabra vacía). Si sobra una sola, no se adivina: decide el modelo."""

import re

from ..core import gis_knowledge as gk
from ..core.text import normalize, similarity

_VALUES = re.compile(r"^VALORES \[(?P<id>[^\]]+)\] (?P<field>[^:]+): (?P<vals>.+)$", re.M)

_COUNT = re.compile(r"^(?:cuant[oa]s|cuenta(?:me)?|(?:cual es )?el numero de|numero de|dime cuant[oa]s)\b")
_LENGTH = re.compile(r"^(?:dime )?cuant[oa]s (?P<u>km|kms|kilometros|metros|hectareas|has?|km2|kilometros cuadrados)\s+(?:de|hay de|"
                     r"tenemos de|tengo de|suman|miden|mide)\b|^(?:dime )?cuanto (?:suman|miden|mide)\b")
_SELECT = re.compile(r"^(?:selecciona|seleccionar|seleccioname|marca|marcame|marcar|resalta|resaltame|senala|senalame|elige)\b")
_FILTER = re.compile(r"^(?:(?:quiero |haz |necesito )?que (?:en el mapa |en la vista )?(?:solo|solamente|unicamente) (?:se vean|se vea|se muestren|"
                     r"aparezcan)|(?:quiero ver|muestra|muestrame|deja|mostrar|ver|deja ver) (?:en el mapa )?(?:solo|solamente|unicamente|nada mas)|"
                     r"(?:solo|solamente) (?:muestra|quiero ver|deja)|filtra|filtrar)\b")
_NEGATION = re.compile(r"\b(?:no sean?|no son|no es|no esten?|no sea de|distint[oa]s? (?:de|a)|diferentes? (?:de|a)|excepto|menos (?:las?|los)|"
                       r"salvo|que no)\s+(?:de |del |la |las |los |el |una? |tipo |clase )*$")
_LIST = re.compile(r"^(?:(?:dime |lista |listame |muestrame |ensename )?(?:que|cuales(?: son)?)|lista|listame|enlista)\b")
_GLUE = set("a al de del el la los las lo un una unos unas y o e en que hay tiene tienen tengo tenemos existen son es sea sean esta estan este "
            "mapa vista capa capas mi mis me por favor se con tipo clase nivel categoria entidad entidades todas todos toda todo total cuyo cuya "
            "cuyos cuyas donde proyecto aqui solo solamente su sus no ahi actualmente ahora".split())
_NUM = r"\d+(?:[.,]\d+)*(?:\s*(?:mil(?:lones)?|millon))?"
_NUMERIC = re.compile(r"\b(?:(?:que )?(?:tengan?|tienen|con|sea|sean|es|son|de|cuy[oa]s?|donde)\s+)*(?:(?:el |la |su )?(?P<f1>[a-z_][a-z_0-9 ]{0,30}?)\s+)?"
                      r"(?:(?:sea|es|esta|este|sean)\s+)?(?P<op>mas de|mayor(?:es)? (?:a|que|de)|por arriba de|arriba de|superior(?:es)? a|menos de|"
                      r"menor(?:es)? (?:a|que|de)|por debajo de|debajo de|inferior(?:es)? a|al menos|como minimo|minimo|como maximo|a lo mas|>=|<=|>|<)"
                      r"\s*(?P<v>%s)(?:\s+(?P<f2>[a-z_][a-z_0-9 ]*))?" % _NUM)
_OPS = {"mas de": ">", "mayor": ">", "por arriba": ">", "arriba": ">", "superior": ">", ">": ">", "menos de": "<", "menor": "<",
        "por debajo": "<", "debajo": "<", "inferior": "<", "<": "<", "al menos": ">=", "como minimo": ">=", "minimo": ">=", ">=": ">=",
        "como maximo": "<=", "a lo mas": "<=", "<=": "<="}
_SPATIAL = re.compile(r"\d\s*(?:km|kilometros|metros|m) (?:de|del|a la redonda)\b|\bcerca\b|\bdentro\b|\bfuera\b|\bpor cada\b|\bpor (?:municipio|estado)\b")


def context_values(context):
    """{id de capa: {campo: [valores]}} de las líneas «VALORES» del contexto."""
    out = {}
    for m in _VALUES.finditer(context or ""):
        out.setdefault(m.group("id"), {})[m.group("field")] = [v.strip() for v in m.group("vals").split(" | ") if v.strip()]
    return out


def root(word):
    """Raíz sencilla para comparar «primarias» con «Primaria» y «estatales» con «Estatal»."""
    w = normalize(word)
    if len(w) > 4 and w.endswith("es"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s"):
        w = w[:-1]
    return w[:-1] if len(w) > 4 and w[-1] in "aoe" else w


def number(text):
    """«50 mil» → 50000, «1,200» → 1200, «6.5» → 6.5, «2 millones» → 2000000."""
    m = re.match(r"\s*(\d+(?:[.,]\d+)*)\s*(mil(?:lones)?|millon)?", text)
    raw, unit = m.group(1), m.group(2)
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", raw) or re.fullmatch(r"\d{1,3}(?:\.\d{3}){2,}", raw):
        raw = raw.replace(",", "") if "," in raw else raw.replace(".", "")
    value = float(raw.replace(",", ".")) * (1000 if unit == "mil" else 1000000 if unit else 1)
    return int(value) if value == int(value) else value


def find_values(words, values):
    """[(campo, valor, inicio, fin)]: valores nombrados en la lista de palabras; gana el que abarca más palabras."""
    roots, hits = [root(w) for w in words], []
    for field, options in values.items():
        for value in options:
            want = [root(w) for w in re.findall(r"[^\W_]+", normalize(value))]
            if not want or (len(want) == 1 and (len(want[0]) < 3 or want[0].isdigit())):
                continue
            for i in range(len(roots) - len(want) + 1):
                if roots[i:i + len(want)] == want:
                    hits.append((field, value, i, i + len(want)))
                    break
    hits.sort(key=lambda h: h[2] - h[3])
    kept = []
    for h in hits:
        if not any(h[2] < k[3] and k[2] < h[3] for k in kept):
            kept.append(h)
        elif any((h[2], h[3]) == (k[2], k[3]) and h[0] != k[0] for k in kept):
            return None                      # la misma palabra es valor de dos campos: no se adivina
    return sorted(kept, key=lambda h: h[2])


def _quote(value):
    return "'%s'" % str(value).replace("'", "''")


def _layer_words(words, layer):
    """Posiciones de las palabras que nombran la capa («posos» también es Pozos)."""
    tokens = [root(t) for t in re.findall(r"[a-z0-9]+", normalize(layer["name"])) if len(t) > 2]
    exact = {i for i, w in enumerate(words) if root(w) in tokens}
    return exact or {i for i, w in enumerate(words) if len(w) >= 5 and w not in _GLUE and any(similarity(root(w), t) >= 0.74 for t in tokens)}


def _numeric_field(phrase, fields, layer):
    from .lab_rules import field_in
    phrase = re.sub(r"\b(?:de|en|el|la|los|las|su|que|tenga|tengan|tienen|con)\b", " ", phrase or "")
    phrase = " ".join(phrase.split())
    if not phrase:
        return None
    exact = next((n for n, t in fields if normalize(n) == phrase and gk.is_numeric_type(t)), None)
    return exact or field_in(phrase, fields, layer["name"], True) or gk.concept_field(fields, re.sub(r"\b(?:19|20)\d\d\b", "", phrase))


def _operator(m):
    op = m["op"]
    # Primero la coincidencia completa para no convertir <= en < ni >= en >.
    return _OPS.get(op) or next((v for k, v in _OPS.items() if op.startswith(k)), None)


def _numeric_condition(text, fields):
    """Una comparación completa de un plan. No inferir el campo a partir de otra condición."""
    slope = re.fullmatch(r"pendientes? (.+?)\s*(?:%|por ciento|porcentaje)", text)
    if slope:
        options = [f for f, t in fields if gk.is_numeric_type(t) and
                   normalize(f) in ("pendiente_pct", "pendiente_porcentaje", "pend_pct")]
        if len(options) != 1:
            return None  # Sin unidad declarada, el campo podría estar en grados.
        text = normalize(options[0]) + " " + slope[1].replace(" al ", " a ")
    m = _NUMERIC.fullmatch(text)
    if not m or bool(m["f1"]) == bool(m["f2"]):
        return None
    name = m["f1"] or m["f2"]
    aliases = {"poblacion", "habitantes", "personas", "pobtot", "pob_total", "pob"} if name in (
        "poblacion", "habitantes", "personas") else {name}
    matches = [f for f, t in fields if gk.is_numeric_type(t) and normalize(f) in aliases]
    op = _operator(m)
    if len(matches) != 1 or not op:
        return None
    try:
        value = number(m["v"])
    except (ValueError, OverflowError):
        return None
    return '"%s" %s %s' % (matches[0].replace('"', '""'), op, value)


def numeric_filters(text, fields):
    """Cada condición se interpreta por separado para no intercambiar campos y límites."""
    clauses = [_numeric_condition(part, fields) for part in text.split(" y ")]
    return clauses if all(clauses) else None


def _numeric(rest, fields, layer):
    """(expresión, resto sin la condición) de «con más de 50 mil habitantes en 2020»; None si no se entiende."""
    m = _NUMERIC.search(rest)
    if not m:
        return None
    op = _operator(m)
    field, end = None, m.end("v")
    if m.group("f2"):
        for tail in (m.group("f2"), re.split(r"\s+(?:y|que|cuy\w+|donde)\s+", m.group("f2"))[0]):
            field = _numeric_field(tail, fields, layer)
            if field:
                end = m.start("f2") + len(tail)
                break
    if field is None and m.group("f1"):
        field = _numeric_field(m.group("f1"), fields, layer)
        start = m.start()
    else:
        start = m.start() if not m.group("f1") else m.end("f1")
    if not field or not op:
        return None
    return '"%s" %s %s' % (field, op, number(m.group("v"))), (rest[:start] + " " + rest[end:]).strip()


def parse(text, n, context):
    """(acción, capa, expresión o None, unidad) o None."""
    q = " ".join(re.sub(r"[¿?¡!.;:]+(?=\s|$)|[¿¡]", " ", n).split())
    q = re.sub(r"^(?:oye |owen |por favor |y |ahora |me puedes decir |sabes |dime )+", "", q)
    q = re.sub(r"\b(de|a|que|menos|minimo|maximo) (?=(?:mil|un millon) )", r"\1 1 ", q).replace(" 1 un millon", " 1 millon")     # «más de mil»
    if _SPATIAL.search(q):
        return None
    unit, kind = "", None
    for name, rx in (("medir", _LENGTH), ("contar", _COUNT), ("seleccionar", _SELECT), ("filtrar", _FILTER), ("listar", _LIST)):
        m = rx.match(q)
        if m:
            kind, rest = name, q[m.end():].strip()
            unit = (m.group("u") or "") if name == "medir" else ""
            break
    if not kind:
        return None
    layers = [l for l in gk.context_layers(context) if l["kind"] != "raster"]
    values = context_values(context)
    fields = gk.context_fields(context)
    plain = re.sub(r"[^\w\s<>=.,]", " ", rest)
    named = gk.mentioned_layers(plain, layers)
    if len(named) > 1:
        return None
    if named:
        layer = named[0]
    else:                                     # «primarias»: la única capa que tiene ese valor
        owners = [l for l in layers if find_values(plain.split(), values.get(l["id"], {}))]
        if not owners:                        # «los posos»: con una falta de ortografía
            owners = [l for l in layers if _layer_words(plain.split()[:3], l)]
        if len(owners) != 1:
            return None
        layer = owners[0]
    own_fields = fields.get(layer["id"], [])
    clauses = []
    # Conservar los valores anteriores a «con» (por ejemplo, «viveros forestales»).
    prefix, sep, tail = plain.partition(" con ")
    if sep and _NUMERIC.search(tail):
        conditions = numeric_filters(tail, own_fields)
        if conditions:
            clauses, plain = conditions, prefix
        elif sum(bool(_NUMERIC.search(part)) for part in tail.split(" y ")) > 1:
            return None
    while _NUMERIC.search(plain):
        got = _numeric(plain, own_fields, layer)
        if got is None:
            return None
        clauses.append(got[0])
        plain = got[1]
    m = re.search(r"\b(?:de |con |del |en )*(?P<f>[a-z_]{3,}) (?P<v>\d+(?:\.\d+)?)$", plain.strip())     # «los ríos de orden 3»
    exact = next((f for f, t in own_fields if m and normalize(f) == m.group("f") and gk.is_numeric_type(t)), None)
    if exact:
        clauses.append('"%s" = %s' % (exact, m.group("v")))
        plain = plain.strip()[:m.start()]
    words = re.findall(r"[^\W_]+(?:_[^\W_]+)*", plain)
    hits = find_values(words, values.get(layer["id"], {}))
    if hits is None:
        return None
    used, by_field = _layer_words(words, layer), {}
    for field, value, a, b in hits:
        if set(range(a, b)) <= used:          # «escuelas» es la capa, aunque algún valor se llame igual
            continue
        denied = bool(_NEGATION.search(" ".join(words[:a]) + " "))
        by_field.setdefault((field, denied), []).append(value)
        used |= set(range(a, b))
        if denied:
            used |= {i for i in range(max(0, a - 5), a) if re.fullmatch(r"distint[oa]s?|diferentes?|excepto|menos|salvo", words[i])}
    if any(i not in used and w not in _GLUE for i, w in enumerate(words)) or (not by_field and "no" in words):
        return None
    for (field, denied), vals in by_field.items():
        if len(vals) == 1:
            clauses.insert(0, '"%s" %s %s' % (field, "<>" if denied else "=", _quote(vals[0])))
        else:
            clauses.insert(0, '"%s" %sIN (%s)' % (field, "NOT " if denied else "", ", ".join(map(_quote, vals))))
    return kind, layer, " AND ".join(clauses) or None, unit


def value_intent(text, n, context=None):
    if not context:
        return None
    found = parse(text, n, context)
    if not found:
        return None
    kind, layer, expr, _unit = found
    if not expr:                              # sin condición: contar todo; lo demás, las reglas de siempre
        return ("plan", {"message": "Cuento «%s»." % layer["name"], "steps": [{"tool": "count_features", "args": {"layer": layer["id"]}}]}
                ) if kind == "contar" else None
    if kind == "medir" and layer["kind"] not in ("line", "polygon"):
        return None
    if kind == "listar":
        return "plan", {"message": "Busco en «%s» donde %s." % (layer["name"], expr), "steps": [
            {"tool": "query_features", "args": {"layer": layer["id"], "expression": expr, "limit": 50}}]}
    tool, message = {
        "contar": ("count_features", "Cuento en «%s» donde %s."),
        "medir": ("measure_features", "Mido en «%s» donde %s."),
        "seleccionar": ("select_features", "Selecciono en «%s» donde %s."),
        "filtrar": ("set_layer_filter", "Filtro «%s»: sólo se verá donde %s. Los datos no se borran."),
    }[kind]
    return "plan", {"message": message % (layer["name"], expr),
                    "steps": [{"tool": tool, "args": {"layer": layer["id"], "expression": expr}}]}
