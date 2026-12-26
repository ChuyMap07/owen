"""Reglas de los ejercicios de «Laboratorio de SIG 1» (clases de Chuy, 17-dic-2026), escritas para peticiones
PARECIDAS con cualquier capa, campo y lugar, no para los ejercicios exactos:

- vista: marcadores espaciales, visibilidad por escala, escalas del proyecto, resolución nativa, acercarse a un
  municipio/estado por su nombre;
- tablas: relaciones, formato condicional, alias y columnas ocultas, calculadora de campos (concatenar, llenar donde,
  área, densidad, división, si… si no…, campo vacío con tipo), seleccionar/filtrar con condiciones (contiene, empieza
  con, entre, mayor que otro campo, «X por cada 100 Y», «de Jalisco»);
- mapas: diagramas de pastel/barras, graduado de densidad de una capa propia, layout a una escala con sus elementos;
- edición: capa nueva vacía (puntos/líneas/polígonos), puntos al centro de cada polígono, SRC del proyecto/capa;
- geoprocesos: cruces de líneas, disolver sumando, mar territorial (buffer menos la capa), selección por distancia,
  dentro/fuera y con un filtro en la capa de referencia;
- ráster: interpolar una tabla de estaciones (IDW), recortar el ráster interpolado, clases discretas cada N,
  GMS → decimal, densidad kernel, reclasificar por límites, ráster → polígonos;
- estadísticas: barras apiladas, tabla dinámica, tabla en el layout.

Texto ya sin acentos (`n`); los valores (nombres, textos) se recuperan con sus mayúsculas y acentos de `text`.
Sólo español: en/pt/fr llegan por la traducción del modelo. Cada regla exige su palabra clave y capas reales del
contexto; si algo no está claro pregunta (ask_info) en vez de adivinar."""

import re

from ..core import gis_knowledge as gk
from ..core import lab
from ..core.text import normalize


# ------------------------------------------------------------------ utilidades
def _plan(message, steps):
    return "plan", {"message": message, "steps": steps}


def _ask(message):
    return "ask_info", {"message": message}


def _layers(context):
    return gk.context_layers(context) if context else []


def _fields(context, lid):
    return gk.context_fields(context).get(lid, []) if context else []


def _original(text, value):
    """`value` (sin acentos, minúsculas) tal como aparece en `text` (con mayúsculas y acentos)."""
    value = value.strip()
    if not value:
        return value
    size = len(value)
    for i in range(0, max(0, len(text) - size) + 1):
        if normalize(text[i:i + size]) == value:
            return text[i:i + size].strip()
    return value


_NUM = r"-?\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?|-?\d+(?:[.,]\d+)?"


def _number(s):
    s = s.strip()
    if re.fullmatch(r"-?\d{1,3}(?:[ ,]\d{3})+(?:\.\d+)?", s):
        s = re.sub(r"[ ,]", "", s)
    s = s.replace(",", ".")
    v = float(s)
    return int(v) if v == int(v) else v


def _q(name):
    return '"%s"' % name


def _qs(value):
    return "'%s'" % str(value).replace("'", "''")


# abreviaturas típicas de los campos de INEGI/CONABIO: palabra → prefijos que la representan en un nombre de campo
_ABBR = {
    "clave": ["cve", "cv", "clave", "id"], "nombre": ["nom", "nombre", "name"], "poblacion": ["pob", "pop"],
    "habitantes": ["pob", "pop", "hab"], "superficie": ["sup", "area"], "municipio": ["mun"], "municipal": ["mun"],
    "entidad": ["ent", "edo"], "estado": ["ent", "edo", "estado"], "estatal": ["ent", "edo"],
    "localidad": ["loc"], "hombres": ["mas", "masc", "hom"], "masculina": ["mas", "masc"],
    "mujeres": ["fem", "muj"], "femenina": ["fem"], "total": ["tot"], "viviendas": ["viv"], "hogares": ["hog"],
    "categoria": ["cat"], "tipo": ["tipo", "tip"], "region": ["reg", "region"], "descripcion": ["desc", "descrip"],
    "terrestre": ["terr", "ter"], "marina": ["mar"], "carriles": ["carr"], "precipitacion": ["prec", "pp"],
    "lluvia": ["prec", "pp", "lluv"], "temperatura": ["temp"], "altitud": ["alt", "elev"],
    "actividad": ["act"], "urbana": ["urb"], "rural": ["rur"],
}


def _words(phrase):
    return re.findall(r"[a-z0-9]+", normalize(phrase))


def _covers(token, words, depth=0):
    """Qué tanto cubren las palabras a un pedazo del nombre del campo (0, 0.5 o 1): «pobtot» con «población total»
    = 1, con «población» sola = 0.5 (sólo el «pob»)."""
    if token in words:
        return 1.0
    if len(token) < 3:
        return 0.0
    joined = ["".join(words[i:i + 2]) for i in range(len(words) - 1)]
    for w in list(words) + joined:
        if w.startswith(token) or token.startswith(w) and len(w) >= 4:
            return 1.0
    best = 0.0
    for w in words:
        for a in _ABBR.get(w, ()):
            if a == token:
                return 1.0
            if len(a) >= 3 and token.startswith(a):
                rest = token[len(a):]
            elif len(a) >= 3 and token.endswith(a):
                rest = token[:-len(a)]
            else:
                continue
            others = [x for x in words if x != w]
            whole = depth < 1 and len(rest) >= 2 and _covers(rest, others, depth + 1) >= 1.0
            best = max(best, 1.0 if whole else 0.5)
    return best


def field_in(phrase, fields, layer_name="", numeric=None):
    """Campo de [(nombre, tipo)] que nombra `phrase` («nombre» → NOM_LOC en localidades, «superficie terrestre» →
    SUP_TERR, «categoría» → CAT_MANEJO). None si no hay uno claro."""
    p = normalize(phrase)
    words = _words(p)
    lwords = _words(layer_name)
    scored = []
    for name, ftype in fields:
        if numeric is not None and gk.is_numeric_type(ftype) != numeric:
            continue
        nn = normalize(name)
        if re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(nn), p) or \
                re.sub(r"[^a-z0-9]", "", nn) in [re.sub(r"[^a-z0-9]", "", w) for w in [p]]:
            scored.append((3.0, len(nn), name))
            continue
        toks = [t for t in re.split(r"[^a-z0-9]+", nn) if t]
        toks = [t for t in toks if not re.fullmatch(r"\d+", t)] or toks
        toks = [t for t in toks if len(t) > 1] or toks
        if not toks:
            continue
        cover = {t: _covers(t, words) for t in toks}
        hit = [t for t in toks if cover[t] > 0]
        if not any(len(t) >= 3 or t in words for t in hit):
            continue
        extra = [t for t in toks if not cover[t] and _covers(t, lwords)]
        scored.append(((sum(cover.values()) + 0.5 * len(extra)) / float(len(toks)),
                       sum(len(t) for t in hit if cover[t] >= 1.0), name))
    if not scored:
        return None
    scored.sort(key=lambda s: (-s[0], -s[1]))
    best = scored[0]
    # «pob_2010» y «pob_2020»: el año que dice la petición o, si no dice, el más reciente
    ties = [s[2] for s in scored if s[:2] == best[:2]]
    if best[0] >= 0.5 and len(ties) > 1 and len({re.sub(r"(?:19|20)\d\d", "#", normalize(t)) for t in ties}) == 1:
        years = {re.search(r"(?:19|20)\d\d", t).group(): t for t in ties if re.search(r"(?:19|20)\d\d", t)}
        said = [y for y in years if y in words]
        if len(years) == len(ties) and len(said) <= 1:
            return years[said[0] if said else max(years)]
    if best[0] < 0.5 or (len(scored) > 1 and scored[1][:2] == best[:2]):
        return None
    return best[2]


_SPLIT = re.compile(r"hom|muj|mas|fem|men|wom|masc|_m$|_f$|\d{1,2}_\d{1,2}|mas$|ymas|_rur|_urb|indig")


def _pop_field(fields):
    """El campo de población total: el concepto de gis_knowledge o, si hay varios, el que no es de hombres/mujeres/
    edades (POB2020 frente a POB_HOM y POB_MUJ)."""
    f = gk.concept_field(fields, "poblacion")
    if f:
        return f
    cands = [n for n, t in fields if gk.is_numeric_type(t) and re.search(r"^pob|poblac|^pop|habit", normalize(n))
             and not _SPLIT.search(normalize(n).replace("pob", "", 1))]
    return cands[0] if len(cands) == 1 else None


def _named_layer(n, layers, kinds=None, exclude=()):
    pool = [l for l in layers if (kinds is None or l["kind"] in kinds) and l["id"] not in exclude]
    named = gk.mentioned_layers(n, pool)
    return named[0] if named else None


def _one(layers, kinds, context=None):
    pool = [l for l in layers if l["kind"] in kinds]
    if len(pool) == 1:
        return pool[0]
    active = gk.active_layer(context) if context else None
    return next((l for l in pool if l["id"] == active), None)


def _names(layers):
    return ", ".join("«%s»" % l["name"] for l in layers[:8])


def _distance(n):
    m = re.search(r"(%s)\s*(km|kilometros?|kms?|m|metros?)\b" % _NUM, n)
    if not m:
        return None, None
    return _number(m.group(1)), ("km" if m.group(2).startswith("k") else "m")


def _meters(n, word):
    m = re.search(r"\b%s\w*\s+(?:de\s+)?(%s)\s*(km|kilometros?|m|metros?)?\b" % (word, _NUM), n)
    if not m:
        return None
    v = float(_number(m.group(1)))
    return v * 1000 if (m.group(2) or "").startswith("k") else v


_STATE_FIELD = re.compile(r"^(?:nom_?ent|nom_?edo|nomedo|entidad|estado|nom_?estado|ent_nom|nombre_ent)$")


def _state_condition(n, text, layer, fields):
    """«las localidades de Jalisco» → "NOM_ENT" = 'Jalisco' (o la clave CVE_ENT)."""
    try:
        from ..core import marco
    except Exception:  # noqa: BLE001
        return None
    m = re.search(r"\b(?:de|del|en)\s+(?:el\s+)?(?:estado\s+de\s+)?(?P<v>[a-z][a-z ]{2,40})$", n)
    if not m:
        return None
    keys = marco.states_in(m.group("v"))
    if len(keys) != 1:
        return None
    key = keys[0]
    name = next(s[1] for s in marco.STATES if s[0] == key)
    short = next(s[2] for s in marco.STATES if s[0] == key)
    txt = [f for f, t in fields if not gk.is_numeric_type(t) and _STATE_FIELD.match(normalize(f))]
    if not txt and re.search(r"estado|entidad|edo", normalize(layer["name"])):
        txt = [f for f, t in fields if not gk.is_numeric_type(t) and _NAME_FIELD.match(normalize(f))][:1]
    if len(txt) == 1:
        return "%s ILIKE %s OR %s ILIKE %s" % (_q(txt[0]), _qs(short), _q(txt[0]), _qs(name)) \
            if short != name else "%s ILIKE %s" % (_q(txt[0]), _qs(name))
    cve = [f for f, _t in fields if re.match(r"^(?:cve_?ent|cve_?edo|cveent)$", normalize(f))]
    if len(cve) == 1:
        return "%s = %s" % (_q(cve[0]), _qs(key))
    return None


# ------------------------------------------------------------------ condiciones («cuyo nombre contenga San»)
_OPS = [
    (r"mayor o igual (?:que|a)|>=", ">="), (r"menor o igual (?:que|a)|<=", "<="),
    (r"mayor(?:es)? (?:que|a|de)|mas grande (?:que|de)|superior a|arriba de|>", ">"),
    (r"menor(?:es)? (?:que|a|de)|mas pequen[oa] (?:que|de)|inferior a|debajo de|<", "<"),
    (r"distint[oa] (?:de|a)|diferente (?:de|a)|!=|<>", "!="),
    (r"igual (?:que|a)|==|=", "="),
]
_VERB = r"(?:(?:sea|sean|es|son|este|esten|tenga|tengan|tiene|tienen|valga|valgan)\s+)?"
_LIKE = [(r"contenga|contengan|contiene|contienen|incluya|incluyan|lleve|lleven", "%{}%"),
         (r"empiece con|empiecen con|empieza con|comience con|comiencen con|inicie con|inicien con", "{}%"),
         (r"termine (?:en|con)|terminen (?:en|con)|termina (?:en|con)", "%{}")]
_LEAD = re.compile(r"\b(?:cuy[oa]s?|donde|en (?:las|los) que|en que|que (?:tengan|tenga)|con)\s+")


class _Cond:
    def __init__(self, text, fields, layer_name):
        self.text, self.fields, self.layer_name = text, fields, layer_name
        self.last = None

    def operand(self, phrase):
        phrase = re.sub(r"^(?:el|la|los|las|su|sus|del|de)\s+", "", phrase.strip())
        phrase = re.sub(r"^(?:campo|columna|atributo|valor)\s+", "", phrase)
        if not phrase:
            return None
        parts = re.split(r"\s*(/|\*|\+|(?<=\w) - (?=\w)|\bentre\b|\bpor\b)\s*", phrase)
        if len(parts) >= 3:
            out = []
            for i, part in enumerate(parts):
                if i % 2:
                    out.append({"entre": "/", "por": "*"}.get(part.strip(), part.strip()))
                    continue
                if re.fullmatch(_NUM, part.strip()):
                    out.append(str(_number(part)))
                    continue
                f = field_in(part, self.fields, self.layer_name)
                if f is None:
                    return None
                out.append(_q(f))
            return " ".join(out)
        f = field_in(phrase, self.fields, self.layer_name)
        if f is None:
            f = gk.concept_field(self.fields, phrase)
        return _q(f) if f else None

    def value(self, raw):
        raw = raw.strip().strip("'\"«»").strip()
        if re.fullmatch(_NUM, raw):
            return str(_number(raw))
        m = re.fullmatch(r"(\d{1,3}(?:\.\d{3})+)\s*(?:habitantes|personas|viviendas|hogares|ha|hectareas|metros|m)", raw)
        if m:
            return str(int(m.group(1).replace(".", "")))
        m = re.fullmatch(r"(%s)\s*(?:ha|hectareas|km2|km|m|habitantes|personas|metros|%%|por ciento)?" % _NUM, raw)
        if m:
            return str(_number(m.group(1)))
        f = next((x for x, _ in self.fields if normalize(x) == raw.replace(" ", "_") or normalize(x) == raw), None)
        if f:
            return _q(f)
        return _qs(_original(self.text, raw))

    def atom(self, s):
        s = s.strip(" ,.")
        if not s:
            return None
        # «menos de 85 hombres por cada 100 mujeres»
        m = re.fullmatch(r"(?:con\s+)?(?P<op>menos de|mas de|menor a|mayor a)\s+(?P<v>%s)\s+(?P<a>\w+)\s+por cada\s+"
                         r"(?P<k>%s)\s+(?P<b>\w+)" % (_NUM, _NUM), s)
        if m:
            a, b = field_in(m.group("a"), self.fields, self.layer_name, True), \
                field_in(m.group("b"), self.fields, self.layer_name, True)
            if not (a and b):
                return None
            op = "<" if m.group("op").startswith("men") else ">"
            return "(%s / %s * %s) %s %s" % (_q(a), _q(b), _number(m.group("k")), op, _number(m.group("v")))
        # «entre 50 y 15000 habitantes»
        m = re.fullmatch(r"(?P<lhs>.*?)\s*\bentre\s+(?P<a>%s)\s+y\s+(?P<b>%s)\s*(?P<unit>[a-z ]*)" % (_NUM, _NUM), s)
        if m:
            lhs = self.operand(m.group("lhs")) if m.group("lhs").strip() else None
            if lhs is None and m.group("unit").strip():
                lhs = self.operand(m.group("unit"))
            lhs = lhs or self.last
            if lhs is None:
                return None
            self.last = lhs
            return "%s BETWEEN %s AND %s" % (lhs, _number(m.group("a")), _number(m.group("b")))
        # «4 carriles o más», «100 habitantes o menos»
        m = re.fullmatch(r"(?:con\s+)?(?P<v>%s)\s+(?P<u>[a-z_0-9 ]+?)\s+o[_ ](?P<op>mas|menos)" % _NUM, s)
        if m:
            lhs = self.operand(m.group("u"))
            if lhs:
                self.last = lhs
                return "%s %s %s" % (lhs, ">=" if m.group("op") == "mas" else "<=", _number(m.group("v")))
        # «con más de 5000 habitantes», «menos de 85 hombres»
        m = re.fullmatch(r"(?P<op>mas de|menos de|al menos|como minimo|como maximo|hasta)\s+(?P<v>%s)\s+(?P<u>.+)"
                         % _NUM, s)
        if m:
            lhs = self.operand(m.group("u"))
            if lhs:
                op = {"mas de": ">", "menos de": "<", "al menos": ">=", "como minimo": ">=", "como maximo": "<=",
                      "hasta": "<="}[m.group("op")]
                self.last = lhs
                return "%s %s %s" % (lhs, op, _number(m.group("v")))
        for words, pattern in _LIKE:
            m = re.fullmatch(r"(?P<lhs>.*?)\s*\b(?:%s)\s+(?:la palabra\s+|el texto\s+)?(?P<v>.+)" % words, s)
            if m:
                lhs = self.operand(m.group("lhs")) if m.group("lhs").strip() else self.last
                if lhs is None:
                    return None
                self.last = lhs
                v = _original(self.text, m.group("v").strip("'\"«» "))
                return "%s ILIKE %s" % (lhs, _qs(pattern.format(v)))
        for words, op in _OPS:
            m = re.fullmatch(r"(?P<lhs>.*?)\s*%s(?:%s)\s*(?P<v>.+)" % (_VERB, words), s)
            if m and m.group("v").strip():
                lhs = self.operand(m.group("lhs")) if m.group("lhs").strip() else self.last
                if lhs is None:
                    return None
                self.last = lhs
                return "%s %s %s" % (lhs, op, self.value(m.group("v")))
        m = re.fullmatch(r"(?P<lhs>.+?)\s+(?:sea|sean|es|son|igual a|valga|valgan|diga|digan)\s+(?P<v>.+)", s)
        if m:
            lhs = self.operand(m.group("lhs"))
            if lhs is None:
                return None
            self.last = lhs
            v = self.value(m.group("v"))
            return "%s = %s" % (lhs, v)
        return None

    def parse(self, clause):
        """Expresión QGIS de una cláusula («nombre contenga San y POBTOT mayor a 500»); None si no se entiende."""
        c = clause.strip(" ,.")
        c = re.sub(r"\bentre\s+(%s)\s+y\s+(%s)" % (_NUM, _NUM), r"entre \1 Y_ENTRE \2", c)
        c = re.sub(r"\s+con\s+(?=(?:mas de|menos de|al menos|como minimo|como maximo)\b)", " y ", c)
        c = re.sub(r"\s+o\s+(mas|menos)\b(?!\s+de)", r" o_\1", c)
        parts = re.split(r"\s+(y|o)\s+(?=(?:que\s+|cuy[oa]s?\s+|donde\s+|su\s+|el\s+|la\s+|los\s+|las\s+|con\s+|"
                         r"mayor|menor|mas|menos|igual|distint|diferente|entre|contenga|empiece|termine)?)", c)
        out = []
        for i, part in enumerate(parts):
            if i % 2:
                out.append("AND" if part == "y" else "OR")
                continue
            part = re.sub(r"^(?:que|cuy[oa]s?|donde)\s+", "", part.replace("Y_ENTRE", "y"))
            expr = self.atom(part)
            if expr is None:
                return None
            out.append("(%s)" % expr if " OR " in expr else expr)
        return " ".join(out) if out else None


def condition(text, clause, fields, layer_name=""):
    return _Cond(text, fields, layer_name).parse(normalize(clause))


def _clause_after(n, layer):
    """Lo que sigue al nombre de la capa en «selecciona las anp cuya categoría sea…»."""
    name = normalize(layer["name"])
    i = n.find(name)
    if i < 0:
        toks = [t for t in re.findall(r"[a-z]{4,}", name)]
        for t in toks:
            j = n.find(t[:5])
            if j >= 0:
                i, name = j, re.match(r"\w+", n[j:]).group(0)
                break
    rest = n[i + len(name):] if i >= 0 else n
    return rest.strip()


# ------------------------------------------------------------------ 1. vista y escalas
_BOOKMARK = re.compile(r"\b(?:marcador(?:es)? espacial(?:es)?|marcadores? (?:de|del) (?:mapa|vista)|bookmarks?|"
                       r"marcador(?:es)?)\b")


def bookmark_intent(text, n, context):
    if not _BOOKMARK.search(n) or re.search(r"\b(?:inegi|carta|sgm|smn|layout|leyenda)\b", n):
        return None
    if re.search(r"\bmarcador(?:es)?\b", n) and not re.search(r"\bespacial|\bbookmark|\bvista|\bmapa\b|\bzona\b|"
                                                              r"\bguarda|\bve al|\bir al|\bllevame|\blista|\bborra", n):
        return None
    action = "listar" if re.search(r"\b(?:que marcadores|lista|muestra(?:me)? los marcadores|cuales)\b", n) else \
        "borrar" if re.search(r"\b(?:borra|elimina|quita)\w*\b", n) else \
        "ir" if re.search(r"\b(?:ve al|ve a|ir al|vamos al|llevame|abre el|regresa al|vuelve al|acercate al)\b", n) \
        else "crear"
    args = {"action": action}
    m = re.search(r"\b(?:llamad[oa]|que se llame|con (?:el )?nombre(?: de)?|nombre)\s+[«\"']?(?P<v>[^«»\"',]+)", n) or \
        re.search(r"\bmarcador(?:es)?(?: espacial(?:es)?)?\s+[«\"'](?P<v>[^«»\"']+)", n) or \
        (re.search(r"\bmarcador(?: espacial)?\s+(?:de |del )?(?P<v>(?!de la vista|de esta vista|de la vista actual)"
                   r"[a-z0-9][a-z0-9 ]+)$", n) if action != "crear" else None)
    if m:
        args["name"] = _original(text, m.group("v").strip())
    layers = _layers(context)
    if action == "crear":
        lyr = _named_layer(re.sub(r"\b(?:llamad[oa]|nombre)\b.*", "", n), layers)
        if lyr and re.search(r"\b(?:extension|capa|de (?:la|las|los))\b", n):
            args["layer"] = lyr["id"]
        sc = lab.scales_in(n)
        if sc:
            args["scale"] = str(sc[0])
    msg = {"crear": "Guardo un marcador espacial%s." % (" «%s»" % args["name"] if "name" in args else ""),
           "ir": "Voy al marcador%s." % (" «%s»" % args.get("name") if args.get("name") else ""),
           "listar": "Te muestro los marcadores espaciales.", "borrar": "Borro el marcador."}[action]
    return _plan(msg, [{"tool": "spatial_bookmark", "args": args}])


_VIS = re.compile(r"\b(?:se vea|se vean|se ve|se ven|visible|visibles|aparezca|aparezcan|mostrar|se muestre|"
                  r"se muestren|desaparezca|desaparezcan|oculta|ocultar|visibilidad)\b")


def scale_visibility_intent(text, n, context):
    if not (_VIS.search(n) and re.search(r"\bescalas?\b|1\s*:", n)):
        return None
    if re.search(r"\b(?:predefinid|layout|composicion|barra de escala)\w*", n):
        return None
    layers = _layers(context)
    lyr = _named_layer(n, layers)
    if lyr is None:
        lyr = _one(layers, ("point", "line", "polygon", "raster"), context) if layers else None
    if lyr is None:
        return _ask("¿A qué capa le pongo la visibilidad por escala? Tienes: %s." % _names(layers)) if layers else None
    if re.search(r"\b(?:quita|siempre|cualquier escala|todas las escalas)\b", n) and not lab.scales_in(n):
        return _plan("Quito el límite de escalas de «%s»." % lyr["name"],
                     [{"tool": "set_scale_visibility", "args": {"layer": lyr["id"]}}])
    lo, hi = lab.visibility_range(n)
    if lo is None and hi is None:
        return None
    args = {"layer": lyr["id"]}
    if lo:
        args["min_scale"] = "1:%d" % lo
    if hi:
        args["max_scale"] = "1:%d" % hi
    if re.search(r"\betiquetas?\b|\brotulos?\b|\bnombres\b", n):
        args["labels"] = True
    what = "las etiquetas de «%s»" % lyr["name"] if args.get("labels") else "«%s»" % lyr["name"]
    rng = "entre 1:%s y 1:%s" % (format(lo, ",").replace(",", " "), format(hi, ",").replace(",", " ")) if lo and hi \
        else ("hasta 1:%s (más alejado ya no)" % format(lo, ",").replace(",", " ") if lo else
              "desde 1:%s hacia más cerca" % format(hi, ",").replace(",", " "))
    return _plan("Hago que %s sólo se vea %s." % (what, rng), [{"tool": "set_scale_visibility", "args": args}])


def project_scales_intent(text, n, context):
    if not re.search(r"\bescalas? (?:predefinidas?|del proyecto|de la lista|personalizadas?)\b|\blista de escalas\b", n):
        return None
    sc = lab.scales_in(n)
    if not sc:
        return _ask("¿Qué escalas agrego a la lista del proyecto? Por ejemplo: 1:50 000, 1:250 000 y 1:1 000 000.")
    replace = bool(re.search(r"\b(?:solo|solamente|reemplaza|cambia la lista|unicamente)\b", n))
    return _plan("Agrego %s a las escalas predefinidas del proyecto." % ", ".join(
        "1:%s" % format(s, ",").replace(",", " ") for s in sc),
        [{"tool": "set_project_scales", "args": {"scales": ["1:%d" % s for s in sc], "replace": replace}}])


def native_intent(text, n, context):
    if not re.search(r"\bresolucion nativa\b|\b100 ?%|\bpixel (?:a|por) pixel\b|\bescala nativa\b", n):
        return None
    layers = _layers(context)
    lyr = _named_layer(n, layers, ("raster",)) or _one(layers, ("raster",), context)
    if lyr is None:
        rasters = [l for l in layers if l["kind"] == "raster"]
        return _ask("¿Con cuál ráster? Tienes: %s." % _names(rasters)) if rasters else None
    return _plan("Pongo el mapa a la resolución nativa de «%s» (un píxel de la imagen = un píxel de la pantalla)."
                 % lyr["name"], [{"tool": "zoom_native_resolution", "args": {"layer": lyr["id"]}}])


_NAME_FIELD = re.compile(r"^(?:nomgeo|nombre|nom_?mun|nom_?loc|nom_?ent|name|nom)$")


def zoom_place_intent(text, n, context):
    """«acércate al municipio de Zapopan», «haz zoom a la localidad Tequila»."""
    m = re.search(r"\b(?:acercate|acerca(?:me)?|haz zoom|zoom|ve|llevame|centra(?: el mapa)?|muestrame)\s+(?:a|al|en|"
                  r"hacia)\s+(?:la |el |los |las )?(?P<kind>municipio|estado|entidad|localidad|ciudad|anp|area "
                  r"natural protegida|cuenca|isla)s?\s+(?:de\s+)?(?P<v>[a-z][a-z .]+)$", n)
    if not m:
        return None
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    kind = {"ciudad": "localidad", "entidad": "estado"}.get(m.group("kind"), m.group("kind"))
    pool = [l for l in layers if normalize(l["name"]).startswith(kind[:5]) or kind[:5] in normalize(l["name"])]
    if len(pool) != 1:
        return None
    lyr = pool[0]
    names = [f for f, t in _fields(context, lyr["id"]) if not gk.is_numeric_type(t) and _NAME_FIELD.match(normalize(f))]
    if not names:
        return None
    value = _original(text, m.group("v").strip())
    return _plan("Acerco el mapa a «%s» (%s)." % (value, lyr["name"]),
                 [{"tool": "zoom_to_features",
                   "args": {"layer": lyr["id"], "expression": "%s ILIKE %s" % (_q(names[0]), _qs(value))}}])


# ------------------------------------------------------------------ 2. tablas
def relation_intent(text, n, context):
    if not re.search(r"\b(?:relacion|relaciones|relacionar|relaciona)\b", n) or \
            re.search(r"\b(?:espacial|por ubicacion|une|union|join)\b", n):
        return None
    if not re.search(r"\b(?:crea|haz|agrega|define|establece|relaciona|relacionar|genera|pon)\w*\b", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    named = gk.mentioned_layers(n, layers)
    if len(named) < 2:
        return _ask("¿Qué dos capas o tablas relaciono? Dime la madre (el lado «uno», p. ej. estados) y la hija "
                    "(el lado «muchos», p. ej. localidades), y el campo clave.") if layers else None
    parent, child = named[0], named[1]
    pf, cf = _fields(context, parent["id"]), _fields(context, child["id"])
    m = re.search(r"\b(?:por|con|usando|mediante|a traves de)\s+(?:el campo |la columna |el atributo )?(?P<f>.+)$", n)
    common = [f for f, _t in pf if f.lower() in {c.lower() for c, _ in cf} and not re.match(r"^(?:fid|id|ogc_fid)$",
                                                                                            f.lower())]
    field = None
    if m:
        field = field_in(m.group("f"), [f for f in pf if f[0] in common] or pf, parent["name"])
    if field is None and len(common) == 1:
        field = common[0]
    if field is None:
        return _ask("¿Por cuál campo relaciono «%s» con «%s»? Campos de «%s»: %s." % (
            parent["name"], child["name"], parent["name"], ", ".join(f for f, _ in pf[:12])))
    child_field = next((c for c, _ in cf if c.lower() == field.lower()), None)
    if child_field is None:
        child_field = field_in(m.group("f") if m else field, cf, child["name"])
    if child_field is None:
        return _ask("«%s» no tiene el campo «%s». ¿Cómo se llama la clave en «%s»? Campos: %s." % (
            child["name"], field, child["name"], ", ".join(f for f, _ in cf[:12])))
    return _plan("Creo la relación «%s» (uno) → «%s» (muchos) por %s." % (parent["name"], child["name"], field),
                 [{"tool": "add_table_relation", "args": {"parent": parent["id"], "child": child["id"],
                                                          "parent_field": field, "child_field": child_field}}])


_COLOR_WORDS = r"amarillo|rojo|verde|azul|naranja|anaranjado|morado|rosa|gris|cafe|negro|blanco|violeta|cian|turquesa"


def conditional_intent(text, n, context):
    if not re.search(r"\bformato condicional\b|\b(?:resalta|resaltar|destaca|destacar|colorea|pinta|marca)\w*\b.*"
                     r"\b(?:filas|renglones|registros|celdas)\b", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    lyr = _named_layer(n, layers) or _one(layers, ("point", "line", "polygon", "table"), context)
    if lyr is None:
        return _ask("¿En la tabla de cuál capa pongo el formato condicional? Tienes: %s." % _names(layers)) \
            if layers else None
    fields = _fields(context, lyr["id"])
    args = {"layer": lyr["id"]}
    if re.search(r"\b(?:quita|borra|elimina)\w*\b", n):
        args["clear"] = True
        return _plan("Quito el formato condicional de «%s»." % lyr["name"],
                     [{"tool": "set_conditional_format", "args": args}])
    color = re.search(r"\b(?:de|en|con)\s+(?:color\s+)?(%s)\b" % _COLOR_WORDS, n)
    if color:
        args["background"] = color.group(1)
    if re.search(r"\bnegritas?\b|\bnegrita\b", n):
        args["bold"] = True
    if re.search(r"\bceldas?\b", n) and not re.search(r"\bfilas?\b", n):
        args["scope"] = "celda"
    m = _LEAD.search(n)
    clause = n[m.end():] if m else ""
    clause = re.sub(r"\s+(?:de|en|con)\s+(?:color\s+)?(?:%s)\b.*$" % _COLOR_WORDS, "", clause)
    clause = re.sub(r"\s+(?:en|con)\s+negritas?.*$", "", clause)
    expr = condition(text, clause, fields, lyr["name"]) if clause else None
    if expr is None:
        return _ask("¿Qué filas resalto en «%s»? Dime la condición, por ejemplo: «cuyo %s sea …»." % (
            lyr["name"], fields[1][0] if len(fields) > 1 else "campo"))
    args["expression"] = expr
    return _plan("Resalto en la tabla de «%s» las filas donde %s." % (lyr["name"], expr),
                 [{"tool": "set_conditional_format", "args": args}])


def alias_intent(text, n, context):
    alias = re.search(r"\balias\b", n)
    hide = re.search(r"\b(?:oculta|ocultar|esconde|esconder)\w*\b.*\b(?:columnas?|campos?)\b", n)
    if not (alias or hide):
        return None
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    lyr = _named_layer(re.sub(r"\bcomo\b.*", "", n), layers) or _one(layers, ("point", "line", "polygon", "table"),
                                                                    context)
    if lyr is None:
        return _ask("¿A qué capa le cambio los alias? Tienes: %s." % _names(layers)) if layers else None
    fields = _fields(context, lyr["id"])
    args = {"layer": lyr["id"]}
    if alias:
        pairs = {}
        t = text
        for sep in (r"como|=|->|→|sea|que diga", r":"):
            for m in re.finditer(r"(?P<f>[A-Za-z_][A-Za-z0-9_]*)\s*(?:%s)\s*[«\"']?(?P<a>[^,;«»\"'\n]+?)[»\"']?\s*"
                                 r"(?=,|;|\by\b(?=\s+[A-Za-z_]+\s*(?:como|=|:))|$)" % sep, t):
                f = next((x for x, _ in fields if x.lower() == m.group("f").lower()), None)
                if f and f not in pairs:
                    pairs[f] = m.group("a").strip()
            if pairs:
                break
        if not pairs:
            return _ask("¿Qué alias les pongo a los campos de «%s»? Escríbelos así: NOMBRE como Nombre del área, "
                        "SUP_TERR como Superficie terrestre (ha). Campos: %s." % (
                            lyr["name"], ", ".join(f for f, _ in fields[:12])))
        args["aliases"] = pairs
    if hide:
        seg = n[hide.end():]
        names = [f for f, _ in fields if re.search(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(normalize(f)), seg)]
        if not names:
            return _ask("¿Qué columnas oculto en «%s»? Campos: %s." % (lyr["name"], ", ".join(f for f, _ in fields)))
        args["hide"] = names
    return _plan("Cambio cómo se ven los campos de «%s» en la tabla (sin tocar los datos)." % lyr["name"],
                 [{"tool": "set_field_aliases", "args": args}])


# ------------------------------------------------------------------ 3. calculadora de campos
_CALC = re.compile(r"\b(?:calcula|calcular|calculale|crea|crear|agrega|agregar|anade|haz|genera|llena|rellena|"
                   r"actualiza|pon|escribe|asigna)\w*\b")
_FIELD_WORD = re.compile(r"\b(?:campo|campos|columna|atributo|calculadora de campos)\b")
_TYPE = [(r"\benter[oa]s?\b|\binteger\b", "entero"), (r"\bdecimal(?:es)?\b|\breal\b|\bdouble\b", "decimal"),
         (r"\btexto\b|\bcadena\b|\bstring\b", "texto"), (r"\bfecha\b", "fecha")]


def _new_field_name(text, n):
    m = re.search(r"\b(?:llamad[oa]|que se llame|de nombre|con (?:el )?nombre)\s+[«\"']?([A-Za-z_][A-Za-z0-9_]*)",
                  text) or re.search(r"\b(?:llamad[oa]|que se llame|de nombre|con (?:el )?nombre)\s+[«\"']?"
                                     r"([a-z_][a-z0-9_]*)", n)
    if m:
        return m.group(1)
    m = re.search(r"\b(?:campo|columna)\s+(?:nuevo\s+|nueva\s+)?(?:llamad[oa]\s+)?[«\"']?([A-Za-z_][A-Za-z0-9_]*)",
                  text)
    if m and normalize(m.group(1)) not in ("que", "con", "de", "en", "nuevo", "nueva", "entero", "decimal", "texto",
                                           "llamado", "para", "donde", "y", "a", "el", "la", "del"):
        return m.group(1)
    return None


def _layer_by_fields(n, context, layers):
    """La única capa que tiene los campos escritos en la frase («une NOM_SUE1 y NOM_SUB1» → suelos)."""
    hits = []
    for l in layers:
        names = [f for f, _ in _fields(context, l["id"]) if len(f) >= 3 and normalize(f) not in ("fid", "nombre", "tipo")
                 and re.search(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(normalize(f)), n)]
        if names:
            hits.append((len(names), l))
    hits.sort(key=lambda h: -h[0])
    if hits and (len(hits) == 1 or hits[0][0] > hits[1][0]):
        return hits[0][1]
    return None


def _calc_layer(n, context, layers):
    vec = [l for l in layers if l["kind"] != "raster"]
    lyr = _named_layer(n, vec)
    return lyr or _layer_by_fields(n, context, vec) or _one(vec, ("point", "line", "polygon", "table"), context)


def calculator_intent(text, n, context):
    if not (_CALC.search(n) and (_FIELD_WORD.search(n) or re.search(r"\bdensidad de poblacion\b.*\b(?:habitantes|"
                                                                     r"por km|km2)\b", n) or
                                 re.search(r"\b(?:dividiendo|divide|dividir|multiplicando|multiplica)\b", n))):
        return None
    bare = n
    nf = _new_field_name(text, n)
    if nf:
        bare = re.sub(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(normalize(nf)), " ", bare)
    for fl in gk.context_fields(context).values():
        for f, _t in fl:
            if len(f) >= 3:
                bare = re.sub(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(normalize(f)), " ", bare)
    if re.search(r"\b(?:selecciona|filtra|resalta|alias|oculta|relacion|diagrama|grafica|mapa|estilo|simbolog|"
                 r"etiqueta|leyenda|layout|ordena|une la tabla|join|une por)\w*\b", bare):
        return None
    layers = _layers(context)
    vec = [l for l in layers if l["kind"] != "raster"]
    if not vec:
        return None
    lyr = _calc_layer(n, context, layers)
    fields = _fields(context, lyr["id"]) if lyr else []
    fname = _new_field_name(text, n)
    where = None
    # condición «donde CLAVE sea H2O»
    m = re.search(r"\b(?:donde|cuando|en (?:las|los) que|para (?:las|los) que|si el|si la)\b\s+(?P<c>.+?)"
                  r"(?=\s+(?:y si no|si no|de lo contrario)\b|$)", n)
    if m and lyr and not re.search(r"\bsi no\b|\bde lo contrario\b", n):
        if not re.search(r"\b(?:donde|cuando|en (?:las|los) que|para (?:las|los) que)\b", n):
            m = None
    if m and lyr and not re.search(r"\bsi no\b|\bde lo contrario\b", n):
        where = condition(text, m.group("c"), fields, lyr["name"])
        if where is None and re.search(r"\bseleccionad", m.group("c")):
            where = "seleccion"
        if where is None:
            return _ask("No entendí la condición «%s». Dímela con el campo, p. ej.: donde CLAVE sea H2O." %
                        m.group("c"))
    elif re.search(r"\b(?:a lo seleccionado|seleccionad[oa]s)\b", n):
        where = "seleccion"
    if lyr is None:
        return _ask("¿En qué capa calculo el campo? Tienes: %s." % _names(vec))
    head = n[:m.start()] if m else n
    expr, ftype, msg = None, None, ""
    # a) «crea un campo que diga X si COND y si no Y»
    ifm = re.search(r"\b(?:que diga|con|ponga|igual a|=)?\s*[«\"']?(?P<a>[^«»\"']+?)[»\"']?\s+si\s+(?P<c>.+?),?\s+"
                    r"(?:y\s+)?(?:si no|de lo contrario|en otro caso|si no es asi)\s*,?\s*(?:que diga\s+|ponga\s+)?"
                    r"[«\"']?(?P<b>[^«»\"']+?)[»\"']?$", n)
    if ifm:
        cond = condition(text, ifm.group("c"), fields, lyr["name"])
        if cond is None:
            return _ask("No entendí la condición «%s». Usa nombres de campos, p. ej.: si POB_TOT / HOGARES es menor "
                        "a 3.5." % ifm.group("c"))
        a = re.sub(r"^.*\b(?:que diga|diga|ponga)\s+", "", ifm.group("a")).strip()
        va, vb = _value_expr(text, a, fields, lyr["name"]), _value_expr(text, ifm.group("b"), fields, lyr["name"])
        expr = "CASE WHEN %s THEN %s ELSE %s END" % (cond, va, vb)
        msg = "si %s → %s, si no → %s" % (cond, va, vb)
        fname = fname if fname and normalize(fname) not in ("que",) else "CLASE"
    # b) concatenar
    elif re.search(r"\b(?:une|una|unir|junta|junte|juntar|concatena|concatene|concatenar|combine|combina)\b", head) \
            and not re.search(r"\b(?:tabla|capas)\b", head):
        seg = re.sub(r"^.*\b(?:une|una|unir|junta|junte|juntar|concatena|concatene|concatenar|combine|combina)\b", "",
                     head)
        sep = " " if re.search(r"\bespacio\b", seg) else " - " if re.search(r"\bguion\b", seg) else \
            ", " if re.search(r"\bcoma\b", seg) else " " if not re.search(r"\bsin espacio|\bpegad", seg) else ""
        names = [f for f, _ in fields if re.search(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(normalize(f)), seg)]
        names.sort(key=lambda f: seg.find(normalize(f)))
        if len(names) < 2:
            return _ask("¿Qué campos de «%s» uno? Campos: %s." % (lyr["name"], ", ".join(f for f, _ in fields[:14])))
        expr = (" || %s || " % _qs(sep)).join(_q(f) for f in names) if sep else " || ".join(_q(f) for f in names)
        ftype = "texto"
        fname = fname or "_".join(names)[:10]
        msg = "uniendo %s" % " + ".join(names)
    # c) área
    elif re.search(r"\b(?:area|superficie)\b", head) and lyr["kind"] == "polygon" and \
            not re.search(r"\bdensidad\b", head) and (where or _new_field_name(text, n) and
                                                      re.search(r"\b(?:llamad[oa]|que se llame|de nombre|nombre)\b", n)):
        unit = "ha" if re.search(r"\bhectareas?\b|\bha\b", head) else "m2" if re.search(r"\bm2\b|metros cuadrados",
                                                                                     head) else "km2"
        expr = {"km2": "$area / 1000000", "ha": "$area / 10000", "m2": "$area"}[unit]
        fname = fname or {"km2": "AREA_KM2", "ha": "AREA_HA", "m2": "AREA_M2"}[unit]
        ftype, msg = "decimal", "área en %s (elipsoidal)" % unit
    # d) longitud
    elif re.search(r"\b(?:longitud|largo|perimetro)\b", head) and lyr["kind"] in ("line", "polygon"):
        km = bool(re.search(r"\bkm\b|kilometros", head))
        expr = ("$perimeter" if re.search(r"\bperimetro\b", head) else "$length") + (" / 1000" if km else "")
        fname = fname or ("PERIM" if "perimetro" in head else "LONG") + ("_KM" if km else "_M")
        ftype, msg = "decimal", "longitud"
    # e) densidad de población
    elif re.search(r"\bdensidad\b", head) and lyr["kind"] == "polygon":
        pop = _pop_field(fields) or field_in(head, fields, lyr["name"], True)
        if pop is None:
            return _ask("¿Qué campo de «%s» tiene la población? Campos numéricos: %s." % (
                lyr["name"], ", ".join(f for f, t in fields if gk.is_numeric_type(t))))
        area = next((f for f, t in fields if re.match(r"^area_?km2?$|^km2$", normalize(f))), None)
        expr = "%s / %s" % (_q(pop), _q(area) if area else "($area / 1000000)")
        fname = fname or "DENS_POB"
        ftype, msg = "decimal", "habitantes por km² (%s / área)" % pop
    else:
        # f) «dividiendo A entre B», «A / B», «A por 100»
        dv = re.search(r"\b(?:dividiendo|divide|dividir|divida)\s+(?P<a>.+?)\s+(?:entre|sobre|por|/)\s+(?P<b>.+?)$",
                       head) or re.search(r"\b(?:de|como|con)\s+(?P<a>[a-z_0-9]+)\s*/\s*(?P<b>[a-z_0-9]+)", head)
        if dv:
            a = field_in(dv.group("a"), fields, lyr["name"], True)
            b = field_in(dv.group("b"), fields, lyr["name"], True)
            if a and b:
                expr, ftype = "%s / %s" % (_q(a), _q(b)), "decimal"
                fname = fname or ("%s_%s" % (a[:4], b[:4]))
                msg = "%s ÷ %s" % (a, b)
        if expr is None:
            # g) «llena el campo Descrip con 'Cuerpo de agua'»
            fl = re.search(r"\b(?:llena|rellena|pon|escribe|asigna|actualiza)\w*\s+(?:el|en el|al)?\s*(?:campo|columna)"
                           r"\s+(?P<f>[a-z_0-9]+)\s+(?:con|a|el valor|=)\s+(?P<v>.+)$", head) or \
                re.search(r"\b(?:pon|escribe|asigna)\w*\s+(?P<v>.+?)\s+en el (?:campo|columna)\s+(?P<f>[a-z_0-9]+)",
                          head)
            if fl:
                f = next((x for x, _ in fields if normalize(x) == fl.group("f")), None) or \
                    _original(text, fl.group("f"))
                fname = f
                expr = _value_expr(text, fl.group("v"), fields, lyr["name"])
                msg = "%s = %s" % (f, expr)
            else:
                # h) campo vacío con tipo: «agrega un campo entero llamado Pobl_urb»
                t = next((v for rx, v in _TYPE if re.search(rx, head)), None)
                if t and fname and re.search(r"\b(?:agrega|anade|crea|haz)\w*\b", head):
                    args = {"layer": lyr["id"], "field": fname, "expression": "NULL", "type": t}
                    ln = re.search(r"\blongitud (?:de )?(\d+)", head)
                    pr = re.search(r"\b(\d+) decimales\b|\bprecision (?:de )?(\d+)", head)
                    if ln:
                        args["length"] = int(ln.group(1))
                    if pr:
                        args["precision"] = int(pr.group(1) or pr.group(2))
                    return _plan("Agrego a «%s» el campo %s (%s), vacío." % (lyr["name"], fname, t),
                                 [{"tool": "field_calculator", "args": args}])
                ex = re.search(r"\b(?:expresion|formula)\s+(?P<e>.+)$", text, re.I)
                if ex and fname:
                    expr = ex.group("e").strip()
                    msg = expr
    if expr is None:
        return None
    args = {"layer": lyr["id"], "field": fname or "NUEVO", "expression": expr}
    if where:
        args["where"] = where
    t = ftype or next((v for rx, v in _TYPE if re.search(rx, n)), None)
    if t:
        args["type"] = t
    return _plan("Calculo %s en el campo %s de «%s»%s." % (msg or expr, args["field"], lyr["name"],
                                                           " donde %s" % where if where else ""),
                 [{"tool": "field_calculator", "args": args}])


def _value_expr(text, raw, fields, layer_name):
    raw = raw.strip().strip(",. ")
    q = re.fullmatch(r"[«\"'](.+)[»\"']", raw)
    if q:
        return _qs(_original(text, q.group(1)))
    if re.fullmatch(_NUM, raw):
        return str(_number(raw))
    f = next((x for x, _ in fields if normalize(x) == raw), None)
    if f:
        return _q(f)
    return _qs(_original(text, raw))


# ------------------------------------------------------------------ 4. selección y filtros por atributos
_SELECT = re.compile(r"^(?:por favor\s+)?(?P<verb>selecciona|seleccionar|seleccioname|filtra|filtrar|muestra(?:me)? "
                     r"solo|deja solo|resalta en el mapa)\s+(?:a\s+)?(?:todas\s+)?(?:las|los|el|la)?\s*(?P<rest>.+)$")
_LOC_WORDS = re.compile(r"\b(?:a menos de|a mas de|dentro de|dentro del|fuera de|fuera del|que intersect\w*|"
                        r"intersect\w*|que atravies\w*|atravies\w*|que cruz\w*|cruzan|cruza|que toqu\w*|tocan|"
                        r"que tienen|que tengan|que contienen|que contengan|con (?:al menos una?|alguna?)|"
                        r"cerca de|alrededor de|que esten en|que caen en|que caigan en|a \d[\d ,.]* ?(?:km|m)\b)")


def select_attr_intent(text, n, context):
    m = _SELECT.match(n)
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    if m:
        verb, rest = m.group("verb"), m.group("rest")
    else:
        # «localidades de Jalisco entre 50 y 15000 habitantes…»: empieza con la capa y trae una condición
        named = gk.mentioned_layers(n, layers)
        if not named or not re.match(r"^(?:las |los )?%s" % re.escape(normalize(named[0]["name"])[:5]), n) or \
                not re.search(r"\b(?:entre \d|cuy[oa]s?|donde|mayor(?:es)? (?:que|a|de)|menor(?:es)? (?:que|a|de)|"
                              r"mas de \d|menos de \d|que contengan|que empiecen)", n) or \
                re.search(r"\b(?:descarga|baja|bajar|censo|inegi|mapa|marco)\w*\b", n):
            return None
        verb, rest = "selecciona", re.sub(r"^(?:las|los)\s+", "", n)
    if _LOC_WORDS.search(rest) or re.search(r"\bseleccionad|\bseleccion\b", rest):
        return None
    lyr = gk.mentioned_layers(rest, layers)
    if not lyr:
        return None
    lyr = lyr[0]
    fields = _fields(context, lyr["id"])
    clause = _clause_after(rest, lyr)
    expr = None
    lead = re.match(r"^(?:que|cuy[oa]s?|donde|con|en (?:las|los) que)\b\s*", clause)
    place = re.match(r"^(?:de|del|en)\s+(?:el estado de\s+)?(?P<v>[a-z]+(?: [a-z]+){0,3}?)(?=\s+(?:entre|con|cuy\w*|"
                     r"que|donde|y|mayor\w*|menor\w*|mas|menos)\b|$)", clause)
    if place and not re.match(r"^\d", place.group("v")):
        expr = _state_condition("de " + place.group("v"), text, lyr, fields)
        if expr is None:
            names = [f for f, t in fields if not gk.is_numeric_type(t) and re.search(r"ent|edo|estado|mun|region",
                                                                                     normalize(f))]
            if len(names) == 1:
                expr = "%s ILIKE %s" % (_q(names[0]), _qs(_original(text, place.group("v"))))
        rest2 = clause[place.end():].strip()
        if expr and rest2:
            more = condition(text, re.sub(r"^(?:y|con|que|cuy[oa]s?|donde)\s+", "", rest2), fields, lyr["name"])
            expr = "(%s) AND %s" % (expr, more) if more else None
    elif lead:
        expr = condition(text, clause[lead.end():], fields, lyr["name"])
        if expr is None:
            return _ask("No entendí bien la condición para «%s» (¿qué campo?). Campos: %s. Dímela así: «cuyo "
                        "%s esté entre 100 y 500»." % (lyr["name"], ", ".join(f for f, _ in fields[:14]), next(
                            (f for f, t in fields if gk.is_numeric_type(t) and normalize(f) != "fid"), "CAMPO")))
    elif re.match(r"^(?:entre|mayor|menor|mas de|menos de)\b", clause):
        expr = condition(text, clause, fields, lyr["name"])
    else:
        return None
    if expr is None:
        return None
    if verb.startswith("filtr") or verb.startswith("deja") or verb.startswith("muestra"):
        return _plan("Filtro «%s»: sólo se verán las entidades donde %s." % (lyr["name"], expr),
                     [{"tool": "set_layer_filter", "args": {"layer": lyr["id"], "expression": expr}}])
    return _plan("Selecciono en «%s» las entidades donde %s." % (lyr["name"], expr),
                 [{"tool": "select_features", "args": {"layer": lyr["id"], "expression": expr}}])


def categorized_intent(text, n, context):
    """«clasifica suelos por categorías con el campo Descrip», «pinta los municipios por valores únicos de REGION»."""
    if not re.search(r"\b(?:por categorias|categorizad[oa]|categorias|valores unicos|por tipo|cada valor)\b", n) or \
            not re.search(r"\b(?:clasifica|categoriza|simboliza|pinta|colorea|estilo|mapa)\w*\b", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] in ("point", "line", "polygon")]
    lyr = _named_layer(n, layers)
    if lyr is None:
        return None
    fields = _fields(context, lyr["id"])
    fm = re.search(r"\b(?:campo|columna|atributo)\s+(?P<f>[a-z_0-9]+)", n) or \
        re.search(r"\b(?:segun|por|de)\s+(?:el |la )?(?P<f>[a-z_0-9]+)$", n)
    f = None
    if fm:
        f = next((x for x, _ in fields if normalize(x) == fm.group("f")), None) or field_in(fm.group("f"), fields,
                                                                                            lyr["name"])
    if f is None:
        return None
    return _plan("Pinto «%s» con un color por cada valor de %s." % (lyr["name"], f),
                 [{"tool": "set_categorized_style", "args": {"layer": lyr["id"], "field": f}}])


# ------------------------------------------------------------------ 5. selección por ubicación
_PRED = [(r"\bfuera de\b|\bfuera del\b|\bque no (?:esten|caen|caigan) en\b", "fuera"),
         (r"\bdentro de\b|\bdentro del\b|\bque esten en\b|\bque caen en\b|\bque caigan en\b|\ben el interior de\b",
          "dentro"),
         (r"\batravies\w*|\bcruz\w*", "cruza"), (r"\btoqu\w*|\btocan\b|\bcolind\w*|\bvecin\w*", "toca"),
         (r"\bque tienen\b|\bque tengan\b|\bque contienen\b|\bque contengan\b|\bcon (?:al menos una?|alguna?)\b",
          "contiene"),
         (r"\bintersect\w*", "intersecta")]


def select_location_intent(text, n, context):
    m = re.match(r"^(?:por favor\s+)?(?:selecciona|seleccionar|seleccioname|cuales son|cuantas|cuantos|encuentra|"
                 r"busca|marca)?\s*(?:a\s+)?(?:todas\s+)?(?:las|los)?\s*(?P<rest>.+)$", n, re.S)
    if not m:                 # frase vacía o que sólo es «selecciona las»: no es de aquí
        return None
    rest = m.group("rest")
    if not _LOC_WORDS.search(rest) or re.search(r"\bseleccionad|\bbuffer|\bcrea\b|\bcapa nueva|\bextrae|\bguarda", n):
        return None
    if not re.match(r"^(?:por favor\s+)?(?:selecciona|seleccionar|seleccioname)\b", n) and not \
            re.match(r"^[a-z]+ (?:que|a menos|a mas|dentro|fuera|cerca)", rest):
        return None
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    named = gk.mentioned_layers(rest, layers)
    if not named:
        return None
    target = named[0]
    if not normalize(rest).startswith(normalize(target["name"])[:4]) and \
            not re.match(r"^(?:%s)" % "|".join(re.escape(w[:5]) for w in re.findall(r"[a-z]{4,}",
                                                                                    normalize(target["name"]))), rest):
        return None
    tail = rest[len(re.match(r"\S+", rest).group(0)):]
    ref = [l for l in gk.mentioned_layers(tail, layers) if l["id"] != target["id"]]
    pred = next((p for rx, p in _PRED if re.search(rx, tail)), "intersecta")
    dist, unit = _distance(tail)
    if not ref:
        words = re.search(r"\b(?:de|del|las|los|a|con|una?|el|la)\s+([a-z]{4,})", tail)
        return _ask("No encuentro en el proyecto la capa «%s». Cárgala o dime cuál de estas es: %s." % (
            words.group(1) if words else "de referencia", _names([l for l in layers if l["id"] != target["id"]])))
    reference = ref[0]
    steps = []
    # filtro sobre la referencia: «carreteras de 4 o más carriles», «el estado de Sinaloa», «reservas … que»
    rfields = _fields(context, reference["id"])
    after = _clause_after(tail, reference)
    rcond = None
    am = re.match(r"^(?:de|con)\s+(?P<v>%s)\s+o\s+mas\s+(?P<u>[a-z]+)" % _NUM, after)
    if am:
        f = field_in(am.group("u"), rfields, reference["name"], True)
        if f:
            rcond = "%s >= %s" % (_q(f), _number(am.group("v")))
    elif re.match(r"^(?:de|del)\s+[a-z]", after) or re.search(r"\b(?:el )?estado de\s+[a-z]", tail):
        sc = _state_condition(re.sub(r"\bestado de\b", "de", tail.strip()), text, reference, rfields)
        if sc is None:
            mm = re.search(r"\b(?:de|del)\s+(?:la |el )?(?P<v>[a-z][a-z ]+)$", tail)
            names = [f for f, t in rfields if not gk.is_numeric_type(t) and _NAME_FIELD.match(normalize(f))]
            if mm and names and re.search(r"\b(?:estado|municipio|localidad|anp|area)\s+de\b", tail):
                sc = "%s ILIKE %s" % (_q(names[0]), _qs(_original(text, mm.group("v"))))
        rcond = sc
    elif re.match(r"^(?:cuy[oa]s?|donde|con)\s+", after):
        rcond = condition(text, re.sub(r"^(?:cuy[oa]s?|donde|con)\s+", "", after), rfields, reference["name"])
    if rcond:
        steps.append({"tool": "select_features", "args": {"layer": reference["id"], "expression": rcond}})
    args = {"layer": target["id"], "other_layer": reference["id"], "predicate": pred if pred != "contiene" else
            "contiene"}
    if dist is not None and pred in ("intersecta", "fuera", "dentro"):
        args["distance"], args["unit"] = dist, unit
        if pred == "dentro":
            args["predicate"] = "intersecta"
    if rcond:
        args["only_selected_reference"] = True
    steps.append({"tool": "select_by_location", "args": args})
    what = {"fuera": "fuera de", "dentro": "dentro de", "cruza": "que cruzan", "toca": "que tocan",
            "contiene": "que contienen", "intersecta": "que tocan o se enciman con"}[pred]
    if dist is not None:
        what = ("a más de %g %s de" if pred == "fuera" else "a menos de %g %s de") % (dist, unit)
    return _plan("Selecciono las entidades de «%s» %s «%s»%s." % (
        target["name"], what, reference["name"], " (sólo las que cumplen %s)" % rcond if rcond else ""), steps)


# ------------------------------------------------------------------ 6. diagramas, graduado, layout a escala
def diagram_intent(text, n, context):
    if not (re.search(r"\bdiagramas?\b", n) or re.search(r"\b(?:graficas?|graficos?)\s+(?:de\s+)?(?:pastel|pay|pie|"
                                                         r"barras|pastelitos?)\b.*\b(?:a cada|en cada|sobre (?:cada|"
                                                         r"el mapa|los|las)|en el mapa|por cada|de cada)\b", n) or
            re.search(r"\b(?:pastel(?:es|itos)?|pays?)\b.*\b(?:a cada|en cada|sobre cada|en el mapa)\b", n)):
        return None
    if re.search(r"\bdiagrama (?:de )?(?:flujo|voronoi|dispersion|caja|ombrotermico|gaussen|termopluviometrico|"
                 r"climatico|walter)|\bombrotermic|\bclimograma|\bestacion\b|\bmodelo\b|\bhipsometric", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] in ("point", "polygon", "line")]
    lyr = _named_layer(n, layers) or _layer_by_fields(n, context, [l for l in layers if l["kind"] == "polygon"]) or \
        _one(layers, ("polygon", "point"), context)
    if lyr is None:
        lyr = next((l for l in layers if re.search(r"\b(?:cada|los|las) %s" % re.escape(normalize(l["name"])[:5]), n)),
                   None)
    if lyr is None:
        return _ask("¿En qué capa pongo los diagramas? Tienes: %s." % _names(layers)) if layers else None
    fields = _fields(context, lyr["id"])
    args = {"layer": lyr["id"]}
    if re.search(r"\b(?:quita|borra|elimina)\w*\b", n):
        args["remove"] = True
        return _plan("Quito los diagramas de «%s»." % lyr["name"], [{"tool": "set_diagrams", "args": args}])
    args["kind"] = "barras" if re.search(r"\bbarras?\b", n) and not re.search(r"\bpastel|\bpay\b", n) else \
        "apiladas" if re.search(r"\bapilad", n) else "pastel"
    seg = n
    sm = re.search(r"\b(?:tamano|tamanos)\s+(?:segun|por|de acuerdo (?:a|con)|en funcion de|proporcional a|"
                   r"proporcionales? a|con)\s+(?:el |la |los |las )?(?:campo\s+)?(?P<f>[a-z_0-9 ]+?)(?=,|\s+y\s+|"
                   r"\s+con\s+|\s+maximo|\s+de \d|$)", n) or \
        re.search(r"\bproporcional(?:es)? a\s+(?:la |el )?(?P<f>[a-z_0-9 ]+?)(?=,|\s+y\s+|\s+con\s+|$)", n)
    if sm:
        sf = field_in(sm.group("f"), fields, lyr["name"], True) or gk.concept_field(fields, sm.group("f"))
        if sf:
            args["size_field"] = sf
        seg = n[:sm.start()] + " " + n[sm.end():]
    mx = re.search(r"\b(?:maximo|max|hasta)\s+(?:de\s+)?(%s)\s*mm\b" % _NUM, n)
    if mx:
        args["max_size"] = _number(mx.group(1))
    elif not sm:
        fx = re.search(r"\b(?:de|tamano|fijo de)\s+(%s)\s*mm\b" % _NUM, n)
        if fx:
            args["size"] = _number(fx.group(1))
    seg = re.sub(r"\b(?:maximo|max|hasta|de|fijo de)\s+%s\s*mm\b" % _NUM, " ", seg)
    explicit = [f for f, t in fields if gk.is_numeric_type(t) and
                re.search(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(normalize(f)), seg)]
    if len(explicit) < 2:
        # «población rural y urbana», «hombres y mujeres»
        parts = re.search(r"\b(?:de|con)\s+(?:la |el |los |las )?(?P<a>[a-z ]+?)\s+y\s+(?P<b>(?:no )?[a-z]+)\b", seg)
        if parts:
            a_txt = parts.group("a")
            b_txt = parts.group("b")
            head = " ".join(a_txt.split()[:-1])
            fa = field_in(a_txt, fields, lyr["name"], True)
            fb = field_in((head + " " + b_txt).strip(), fields, lyr["name"], True) or \
                field_in(b_txt, fields, lyr["name"], True)
            if fa and fb and fa != fb:
                explicit = [fa, fb]
    explicit = [f for f in explicit if f != args.get("size_field")]
    if len(explicit) < 2:
        nums = [f for f, t in fields if gk.is_numeric_type(t) and normalize(f) not in ("fid", "id", "ogc_fid")]
        return _ask("¿Qué campos van en cada %s de «%s»? Necesito al menos dos campos numéricos (una rebanada por "
                    "campo). Tiene: %s." % ("barra" if args["kind"] != "pastel" else "pastel", lyr["name"],
                                            ", ".join(nums[:14])))
    args["fields"] = explicit
    return _plan("Pongo diagramas de %s con %s en «%s»%s." % (
        args["kind"], " y ".join(explicit), lyr["name"],
        ", tamaño según %s" % args["size_field"] if "size_field" in args else ""),
        [{"tool": "set_diagrams", "args": args}])


def graduated_density_intent(text, n, context):
    """«haz un mapa graduado de densidad de población en 5 clases» con una capa propia de polígonos con población:
    calcula la densidad y la gradúa (antes se iba al mapa nacional del Censo)."""
    if not (re.search(r"\bdensidad de (?:poblacion|habitantes)\b", n) and
            re.search(r"\b(?:graduad\w*|clases|coropletas?|rangos|intervalos|jenks|cuantiles)\b", n)):
        return None
    if re.search(r"\b(?:mexico|nacional|pais|republica|todo el|censo|inegi)\b", n):
        return None
    layers = _layers(context)
    try:
        from ..core import marco
        bare = n
        for l in layers:
            bare = bare.replace(normalize(l["name"]), " ")
        if marco.states_in(bare):
            return None
    except Exception:  # noqa: BLE001
        pass
    polys = [l for l in layers if l["kind"] == "polygon" and _pop_field(_fields(context, l["id"]))]
    lyr = _named_layer(n, polys) or (polys[0] if len(polys) == 1 else None)
    if lyr is None:
        return None
    fields = _fields(context, lyr["id"])
    pop = _pop_field(fields)
    dens = next((f for f, t in fields if re.match(r"^dens", normalize(f))), None)
    steps = []
    if dens is None:
        dens = "DENS_POB"
        area = next((f for f, t in fields if re.match(r"^area_?km2?$|^km2$", normalize(f))), None)
        steps.append({"tool": "field_calculator", "args": {
            "layer": lyr["id"], "field": dens, "type": "decimal",
            "expression": "%s / %s" % (_q(pop), _q(area) if area else "($area / 1000000)")}})
    cl = re.search(r"\b(\d+)\s+(?:clases|rangos|intervalos|categorias)\b", n)
    method = "jenks" if re.search(r"\bjenks|naturales\b", n) else "cuantiles" if re.search(r"\bcuantil", n) else \
        "intervalos iguales" if re.search(r"\biguales\b|\bintervalo igual\b", n) else "jenks"
    steps.append({"tool": "set_graduated_style", "args": {"layer": lyr["id"], "field": dens,
                                                          "classes": int(cl.group(1)) if cl else 5, "method": method,
                                                          "ramp": "YlOrRd"}})
    return _plan("Calculo la densidad de población (hab/km²) de «%s» y hago el mapa graduado." % lyr["name"]
                 if len(steps) == 2 else "Hago el mapa graduado de densidad de «%s»." % lyr["name"], steps)


def scaled_layout_intent(text, n, context):
    """«haz un mapa de suelos a escala 1:1 000 000 horizontal con leyenda, escala, norte y fuente»."""
    if not (re.search(r"\b(?:mapa|layout|composicion|lamina|plano)\b", n) and lab.scales_in(n) and
            (re.search(r"\b(?:leyenda|norte|barra de escala|fuente|titulo|horizontal|vertical|layout|imprimir)\b", n) or
             re.match(r"^(?:por favor )?(?:haz|hazme|crea|creame|arma|elabora|genera|prepara|disena)\w* un (?:mapa|plano)\b", n))):
        return None
    if re.search(r"\bnorma\b|\btipo inegi\b|\bvisib|\bse vea|\bpredefinid", n):
        return None
    if not re.search(r"\b(?:haz|hazme|crea|arma|elabora|genera|prepara|disena)\w*\b", n):
        return None
    sc = lab.scales_in(n)[0]
    layers = _layers(context)
    lyr = _named_layer(n, layers)
    orient = "vertical" if re.search(r"\bvertical\b", n) else "horizontal"
    size = "tabloide" if re.search(r"\btabloide|doble carta\b", n) else "a4" if re.search(r"\ba4\b", n) else \
        "oficio" if re.search(r"\boficio\b", n) else "carta"
    tm = re.search(r"\b(?:mapa|layout|lamina|plano)\s+(?P<t>de [^,]+?)\s+(?:a|en)\s+(?:escala|1\s*:)", n)
    title = "Mapa " + _original(text, tm.group("t")) if tm else ("Mapa de %s" % lyr["name"] if lyr else "Mapa")
    if re.search(r"\bleyenda|simbologia\b", n) and re.search(r"\bnorte\b|\bflecha\b|\brosa de los vientos\b", n):
        args = {"title": title, "scale": sc, "size": size, "orientation": orient}
        if lyr:
            args["layer"] = lyr["id"]
        fm = re.search(r"\bfuente:?\s+(?P<s>(?!y\b|,)[^,]+)$", text, re.I)
        if fm and not re.match(r"^(y|e)\b", fm.group("s").strip()):
            args["source"] = fm.group("s").strip()
        return _plan("Hago el mapa «%s» a escala 1:%s (%s, %s) con sus elementos." % (
            title, format(sc, ",").replace(",", " "), size, orient), [{"tool": "design_map", "args": args}])
    steps = [{"tool": "create_layout", "args": {"name": title, "size": size, "orientation": orient}}]
    if tm and not lyr:                       # «un mapa de Valle Verde»: un lugar que está en una de las capas
        from .value_rules import context_values, find_values
        words, places = re.findall(r"[^\W_]+", tm.group("t")[3:]), []
        for l in (x for x in layers if x["kind"] == "polygon"):
            hits = find_values(words, context_values(context).get(l["id"], {}))
            if hits and len(hits) == 1 and hits[0][3] - hits[0][2] >= len(words) - 2:
                places.append((l, hits[0]))
        if len(places) == 1:
            steps.insert(0, {"tool": "zoom_to_features", "args": {"layer": places[0][0]["id"], "field": places[0][1][0], "values": [places[0][1][1]]}})
    ma = {"layout": title, "scale": sc}
    if lyr:
        ma["extent_layer"] = lyr["id"]
    steps.append({"tool": "set_layout_map", "args": ma})
    steps.append({"tool": "add_layout_label", "args": {"text": title, "layout": title, "item_id": "Título"}})
    if re.search(r"\bleyenda|simbologia\b", n):
        steps.append({"tool": "add_layout_legend", "args": {"layout": title}})
    if re.search(r"\bescala\b.*\bescala\b|\bbarra de escala\b|,\s*escala\b|\bescala grafica\b|\by escala\b", n):
        steps.append({"tool": "add_layout_scalebar", "args": {"layout": title}})
    if re.search(r"\bnorte\b|\bflecha\b|\brosa de los vientos\b", n):
        steps.append({"tool": "add_layout_north_arrow", "args": {"layout": title}})
    if re.search(r"\bfuente\b", n):
        fm = re.search(r"\bfuente:?\s+(?P<s>(?!y\b|,)[^,]+)$", text, re.I)
        src = fm.group("s").strip() if fm and not re.match(r"^(y|e)\b", fm.group("s").strip()) else "Fuente: "
        steps.append({"tool": "add_layout_label", "args": {"text": src if src.lower().startswith("fuente") else
                                                           "Fuente: " + src, "layout": title, "font_size": 8,
                                                           "bold": False, "item_id": "Fuente"}})
    return _plan("Armo el layout «%s» a escala 1:%s (%s, %s) con sus elementos. Revisa el texto de la fuente." % (
        title, format(sc, ",").replace(",", " "), size, orient), steps)


# ------------------------------------------------------------------ 7. edición
_GEOM = [(r"\bpuntos?\b|\bpuntual\b", "puntos"), (r"\blineas?\b|\blineal\b", "lineas"),
         (r"\bpoligonos?\b|\bpoligonal\b|\bareas?\b", "poligonos")]


def empty_layer_intent(text, n, context):
    if not re.search(r"\b(?:crea|crear|haz|hazme|genera|nueva|nuevo|agrega)\w*\b", n):
        return None
    if not re.search(r"\b(?:capa|shape|shapefile|archivo|geopackage|gpkg)\s+(?:nueva|nuevo|vacia|vacio|en blanco)|"
                     r"\b(?:nueva|nuevo)\s+(?:capa|shape|shapefile)|\bcapa (?:de (?:puntos|lineas|poligonos) )?"
                     r"(?:vacia|nueva|en blanco)\b|\bshape(?:file)? (?:de|tipo) (?:puntos|lineas|poligonos)\b", n):
        return None
    if re.search(r"\b(?:seleccion|a partir de|desde|de la tabla|csv|excel|centro|centroide|convierte|copia|"
                 r"extrae|temporal|virtual|entrenamiento|resultado)\w*\b", n):
        return None
    geom = next((g for rx, g in _GEOM if re.search(rx, n)), None)
    if geom is None:
        return _ask("¿De qué tipo hago la capa nueva: puntos, líneas o polígonos?")
    args = {"geometry": geom}
    m = re.search(r"\b(?:llamad[oa]|que se llame|de nombre|con (?:el )?nombre)\s+[«\"']?(?P<v>[^«»\"',]+?)[»\"']?"
                  r"(?=\s+(?:en|con|y|de tipo|epsg|src)\b|,|$)", n)
    name = _original(text, m.group("v")) if m else None
    if not name:
        m = re.search(r"\bpara (?:digitalizar|dibujar|trazar|capturar|marcar)\s+(?:un |una |el |la |los |las )?"
                      r"(?P<v>[a-z ]+?)(?=\s+(?:en|con)\b|,|$)", n)
        name = _original(text, m.group("v")).strip().capitalize() if m else "Capa nueva"
    args["name"] = name
    crs = re.search(r"\bepsg\s*:?\s*(\d{4,6})\b", n)
    if crs:
        args["crs"] = "EPSG:%s" % crs.group(1)
    elif re.search(r"\butm\s*(?:zona\s*)?(\d{1,2})\s*n?\b", n):
        z = int(re.search(r"\butm\s*(?:zona\s*)?(\d{1,2})", n).group(1))
        args["crs"] = "EPSG:%d" % (32600 + z)
    if re.search(r"\bshape|\bshp\b", n):
        args["format"] = "shp"
    fm = re.search(r"\bcon (?:los |el |un |una |dos |tres )?campos?\s+(?:llamad[oa]s?\s+)?(?P<f>.+?)$", text, re.I)
    if fm:
        fields = []
        for part in re.split(r",|\s+y\s+", fm.group("f")):
            part = part.strip()
            w = re.match(r"([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(?\s*(texto|entero|decimal|fecha)\s*\)?)?", part)
            if w and normalize(w.group(1)) not in ("de", "el", "la"):
                fields.append({"name": w.group(1), "type": (w.group(2) or "texto").lower()})
        if fields:
            args["fields"] = fields
    return _plan("Creo la capa vacía «%s» de %s%s, lista para digitalizar (queda en modo edición)." % (
        name, geom, " en %s" % args["crs"] if "crs" in args else ""), [{"tool": "create_empty_layer", "args": args}])


def centroid_intent(text, n, context):
    if not re.search(r"\b(?:centroides?|un punto en (?:el )?(?:centro|medio) de (?:cada|los|las)|puntos? (?:al|en el) "
                     r"centro de (?:cada|los|las)|centro de cada)\b", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] in ("polygon", "line", "point")]
    lyr = _named_layer(n, layers) or _one(layers, ("polygon",), context)
    if lyr is None:
        polys = [l for l in layers if l["kind"] == "polygon"]
        return _ask("¿De qué capa saco los centroides? Tienes: %s." % _names(polys)) if polys else None
    inside = bool(re.search(r"\bdentro\b|\binterior\b|\bgarantiza", n))
    return _plan("Creo un punto en el centro de cada entidad de «%s»%s." % (
        lyr["name"], " (siempre dentro del polígono)" if inside else ""),
        [{"tool": "centroids", "args": {"layer": lyr["id"], "inside": inside}}])


_CRS_NAMES = {"robinson": "ESRI:54030", "mollweide": "ESRI:54009", "web mercator": "EPSG:3857",
              "mercator": "EPSG:3395", "wgs84": "EPSG:4326", "wgs 84": "EPSG:4326", "geograficas": "EPSG:4326",
              "lcc de inegi": "EPSG:6372", "conica conforme de lambert": "EPSG:6372", "itrf2008 lcc": "EPSG:6372",
              "winkel tripel": "ESRI:54042", "eckert iv": "ESRI:54012", "azimutal": "ESRI:54032"}


def _crs_in(n):
    m = re.search(r"\b(epsg|esri)\s*:?\s*(\d{4,6})\b", n)
    if m:
        return "%s:%s" % (m.group(1).upper(), m.group(2))
    m = re.search(r"\butm\s*(?:zona\s*)?(\d{1,2})\s*(n|s|norte|sur)?\b", n)
    if m:
        z = int(m.group(1))
        return "EPSG:%d" % ((32700 if (m.group(2) or "n").startswith("s") else 32600) + z)
    for k, v in _CRS_NAMES.items():
        if re.search(r"\b%s\b" % k, n):
            return v
    return None


def crs_intent(text, n, context):
    if not re.search(r"\b(?:src|crs|proyeccion|sistema de (?:referencia|coordenadas)|epsg|esri)\b", n):
        return None
    crs = _crs_in(n)
    if crs is None:
        return None
    layers = _layers(context)
    if re.search(r"\b(?:no tiene|sin|le falta|asignale|asigna|define|definele|ponle el src|esta mal|equivocad)\w*\b", n) \
            and not re.search(r"\breproyect|\btransforma|\bconvierte|\bguarda", n):
        lyr = _named_layer(n, layers)
        if lyr is None:
            return None
        return _plan("Le asigno a «%s» el SRC %s (sólo corrige la etiqueta del SRC; las coordenadas no cambian)." % (
            lyr["name"], crs), [{"tool": "set_layer_crs", "args": {"layer": lyr["id"], "crs": crs}}])
    if re.search(r"\b(?:proyecto|mapa|lienzo|vista)\b", n) and re.search(
            r"\b(?:cambia|pon|usa|establece|configura|define|pasa|muestra|ve)\w*\b", n) and \
            not re.search(r"\breproyect\w*\b|\bcapa\b", n):
        return _plan("Cambio el SRC del proyecto a %s (las capas se reproyectan al vuelo; los archivos no cambian)."
                     % crs, [{"tool": "set_project_crs", "args": {"crs": crs}}])
    return None


# ------------------------------------------------------------------ 8. geoprocesos
def crossings_intent(text, n, context):
    if not re.search(r"\b(?:donde (?:se )?cruzan?|puntos? (?:de|donde) (?:cruce|interseccion)|cruces? (?:de|entre)|"
                     r"intersecciones? (?:de|entre)|puntos? donde)\b", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] == "line"]
    named = gk.mentioned_layers(n, layers)
    if len(named) < 2:
        return None
    a, b = named[0], named[1]
    return _plan("Busco los puntos donde «%s» cruza «%s»." % (a["name"], b["name"]),
                 [{"tool": "intersect_layers", "args": {"layer": a["id"], "overlay": b["id"]}}])


def aggregate_intent(text, n, context):
    if not re.search(r"\b(?:agrega|agrupa|disuelve|disolver|une|unifica|junta)\w*\b.*\bpor\b.*\b(?:sumando|suma|"
                     r"sumar|con la suma|totalizando)\b", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] in ("polygon", "line")]
    lyr = _named_layer(n, layers) or _one(layers, ("polygon",), context)
    if lyr is None:
        return None
    fields = _fields(context, lyr["id"])
    m = re.search(r"\bpor\s+(?:el |la |su |cada )?(?:campo\s+)?(?P<g>[a-z_0-9 ]+?)\s+(?:sumando|suma|sumar|con la "
                  r"suma|totalizando)\b(?P<rest>.*)$", n)
    if not m:
        return None
    group = field_in(m.group("g"), fields, lyr["name"])
    if group is None:
        return _ask("¿Por cuál campo agrupo «%s»? Campos: %s." % (lyr["name"], ", ".join(f for f, _ in fields[:14])))
    rest = m.group("rest")
    sums = []
    if re.search(r"\barea|superficie\b", rest):
        sums.append("area_km2")
    for f, t in fields:
        if gk.is_numeric_type(t) and re.search(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(normalize(f)), rest):
            sums.append(f)
    if not sums:
        c = gk.concept_field(fields, rest)
        if c:
            sums.append(c)
    if not sums:
        return None
    return _plan("Junto «%s» por %s y sumo %s en cada grupo." % (lyr["name"], group, ", ".join(sums)),
                 [{"tool": "dissolve_layer", "args": {"layer": lyr["id"], "field": group, "sum_fields": sums}}])


_OTHER_STEP = re.compile(r"\b(?:luego|despues|buffer|recort\w*|interse\w*|y (?:pinta|etiqueta|exporta|calcula|guarda)\w*)\b")


def dissolve_by_intent(text, n, context):
    """«Disuelve los municipios por región»: una entidad por cada valor del campo."""
    m = re.match(r"^(?:por favor\s+)?(?:disuelve\w*|disolver)\s+(?P<a>.+?)\s+(?:por|segun|usando|con)\s+(?:cada\s+)?"
                 r"(?:(?:el|la|los|las|su|sus)\s+)?(?:valor(?:es)? del?\s+)?(?:(?:campo|columna|atributo)\s+)?(?P<g>.+?)\s*[.!]*$", n)
    if not m or _OTHER_STEP.search(n):
        return None
    layers = [l for l in _layers(context) if l["kind"] in ("polygon", "line")]
    lyr = _named_layer(m.group("a"), layers)
    if lyr is None:
        return None
    fields = _fields(context, lyr["id"])
    group = field_in(m.group("g"), fields, lyr["name"])
    if group is None:
        return _ask("¿Por cuál campo agrupo «%s»? Campos: %s." % (
            lyr["name"], ", ".join(f for f, _ in fields[:14]))) if fields else None
    return _plan("Junto «%s» en una entidad por cada valor de %s." % (lyr["name"], group),
                 [{"tool": "dissolve_layer", "args": {"layer": lyr["id"], "field": group}}])


def territorial_sea_intent(text, n, context):
    """«mar territorial: buffer de 22.2 km de las islas sin las islas» → buffer y luego quitar la capa."""
    sea = re.search(r"\bmar territorial\b|\bzona contigua\b|\bzee\b|\bzona economica exclusiva\b", n)
    minus = re.search(r"\b(?:buffer|area de influencia|zona de influencia|franja)\b.*\b(?:sin (?:las|los|el|la)|"
                      r"quitando|menos (?:las|los|el|la)|excluyendo|sin incluir|recortando)\b", n)
    if not (sea or minus):
        return None
    layers = [l for l in _layers(context) if l["kind"] in ("polygon", "line", "point")]
    lyr = _named_layer(n, layers) or _one(layers, ("polygon",), context)
    if lyr is None:
        return None
    dist, unit = _distance(n)
    if dist is None:
        if re.search(r"\bmar territorial\b", n):
            dist, unit = 12, "millas"
        elif re.search(r"\bzona contigua\b", n):
            dist, unit = 24, "millas"
        elif re.search(r"\bzee\b|\beconomica exclusiva\b", n):
            dist, unit = 200, "millas"
        else:
            return _ask("¿A qué distancia hago el buffer de «%s»?" % lyr["name"])
    if re.search(r"\bmillas?\b", n):
        unit = "millas"
    return _plan("Hago el buffer de %g %s alrededor de «%s» y le quito «%s»: queda sólo la franja." % (
        dist, unit, lyr["name"], lyr["name"]),
        [{"tool": "buffer_layer", "args": {"layer": lyr["id"], "distance": dist, "unit": unit, "dissolve": True}},
         {"tool": "difference_layers", "args": {"layer": "ultimo resultado", "overlay": lyr["id"]}}])


# ------------------------------------------------------------------ 9. ráster
def _raster_by_words(n, layers, context, words):
    rasters = [l for l in layers if l["kind"] == "raster"]
    named = gk.mentioned_layers(n, rasters)
    full = [l for l in named if normalize(l["name"]) in n]
    if full:
        return full[0]
    for w in words:
        if re.search(r"\b%s" % w[0], n):
            hit = [l for l in rasters if re.search(w[1], normalize(l["name"]))]
            if hit:
                return hit[-1]
    if named:
        return named[0]
    for w in words:
        if re.search(r"\b%s" % w[0], n):
            hit = [l for l in rasters if re.search(w[1], normalize(l["name"]))]
            if hit:
                return hit[-1]
    one = _one(rasters, ("raster",), context)
    return one


_RASTER_HINTS = [("interpolad", r"^(?:idw|tin)\b|interpol"), ("densidad", r"densidad|kernel|calor"),
                 ("reclasificad", r"reclasif|clases"), ("recortad", r"recort|cortad"), ("kernel", r"kernel|densidad"),
                 ("pendiente", r"pendiente"), ("mde|dem", r"mde|dem|cem|elev")]


def interpolate_table_intent(text, n, context):
    """«interpola la lluvia anual de las estaciones por IDW con píxel de 1000 m»: con una capa de puntos del
    proyecto (estaciones propias) y un campo o una tabla con ese valor; no son los mapas de clima del SMN."""
    if not re.search(r"\binterpol\w*\b", n) or not re.search(r"\b(?:idw|inverso de la distancia|tin|triangulacion|"
                                                            r"kriging|spline)\b", n):
        return None
    layers = _layers(context)
    pts = [l for l in layers if l["kind"] == "point"]
    lyr = _named_layer(n, pts)
    if lyr is None:
        return None
    fields = _fields(context, lyr["id"])
    method = "tin" if re.search(r"\btin\b|triangulacion", n) else "idw"
    px = re.search(r"\b(?:pixel|celda|resolucion)\s+(?:de\s+)?(%s)\s*(km|m|metros|kilometros)?\b" % _NUM, n)
    pixel = None
    if px:
        pixel = float(_number(px.group(1))) * (1000 if (px.group(2) or "").startswith("k") else 1)
    seg = re.sub(r"\b(?:interpol\w*|por|con|idw|tin|pixel|de|las|los|la|el)\b", " ", n)
    f = field_in(seg, fields, lyr["name"], True)
    steps = []
    if f is None:
        # el valor está en una tabla sin geometría con un campo en común: unirla primero
        tables = [l for l in layers if l["kind"] == "table"]
        for t in tables:
            tf = _fields(context, t["id"])
            vf = field_in(seg, tf, t["name"], True) or (field_in(seg, [x for x in tf], t["name"], True))
            common = [a for a, _ in tf if a.lower() in {b.lower() for b, _ in fields} and
                      a.lower() not in ("fid", "id")]
            if (vf or gk.mentioned_layers(n, [t])) and common:
                vf = vf or next((a for a, ty in tf if gk.is_numeric_type(ty)), None)
                if vf is None:
                    continue
                steps.append({"tool": "join_table", "args": {"layer": lyr["id"], "table": t["id"],
                                                             "layer_field": common[0], "table_field": common[0]}})
                f = "%s_%s" % (t["name"], vf)
                break
        if f is None:
            nums = [a for a, ty in fields if gk.is_numeric_type(ty) and normalize(a) not in ("fid", "id")]
            return _ask("¿Qué campo de «%s» interpolo? %s" % (
                lyr["name"], "Campos numéricos: %s." % ", ".join(nums) if nums else
                "No tiene campos numéricos: une primero la tabla con los valores (por ejemplo «une la tabla "
                "lluvia a estaciones por ID»)."))
    args = {"layer": lyr["id"], "field": f, "method": method}
    if pixel:
        args["pixel_size"] = pixel
    steps.append({"tool": "interpolate", "args": args})
    return _plan("Interpolo %s de «%s» por %s%s." % (f, lyr["name"], method.upper(),
                                                    " con píxel de %g m" % pixel if pixel else ""), steps)


def join_check(context):
    return context


def raster_clip_intent(text, n, context):
    if not re.search(r"\b(?:recorta|recortar|corta|cortar|recortalo|cortalo|extrae)\w*\b", n):
        return None
    if not re.search(r"\b(?:raster|interpolad\w*|imagen|mde|dem|densidad|kernel|reclasificad\w*|idw|tin)\b", n) or \
            re.search(r"\bseleccionad|\bseleccion\b", n):
        return None
    layers = _layers(context)
    rasters = [l for l in layers if l["kind"] == "raster"]
    if not rasters:
        return None
    r = _raster_by_words(n, layers, context, _RASTER_HINTS)
    if r is None:
        if re.search(r"\binterpolad|\bidw\b", n):
            return None
        return _ask("¿Cuál ráster recorto? Tienes: %s." % _names(rasters))
    polys = [l for l in layers if l["kind"] == "polygon"]
    mask = next((p for p in polys if normalize(p["name"]) in n), None)
    if mask is None:
        mm = re.search(r"\b(?:contorno|limite|silueta|forma|poligono|mascara) (?:de|del)\s+(?:la |el )?(?P<v>[a-z][a-z ]+?)$",
                       n)
        if mm:
            cands = [p for p in polys if _state_condition("de " + mm.group("v"), text, p, _fields(context, p["id"]))]
            mask = cands[0] if len(cands) == 1 else next((p for p in cands if re.search(
                r"estado|entidad|edo", normalize(p["name"]))), None)
    if mask is None:
        mask = _named_layer(n, polys)
    if mask is None:
        return None
    args = {"layer": r["id"], "mask": mask["id"]}
    after = _clause_after(n, mask)
    fields = _fields(context, mask["id"])
    sc = None
    mm = re.search(r"\b(?:contorno|limite|silueta|forma|poligono) de\s+(?:la |el )?(?P<v>[a-z][a-z ]+?)$", n)
    if mm and not gk.mentioned_layers(mm.group("v"), [mask]):
        sc = _state_condition("de " + mm.group("v"), text, mask, fields)
        if sc is None:
            names = [f for f, t in fields if not gk.is_numeric_type(t) and _NAME_FIELD.match(normalize(f))]
            if names:
                sc = "%s ILIKE %s" % (_q(names[0]), _qs(_original(text, mm.group("v"))))
    elif re.match(r"^(?:de|del)\s+[a-z]", after):
        sc = _state_condition(after, text, mask, fields)
    if sc:
        args["where"] = sc
    return _plan("Recorto «%s» con el contorno de «%s»%s." % (r["name"], mask["name"], " (%s)" % sc if sc else ""),
                 [{"tool": "clip_layer", "args": args}])


def raster_classes_intent(text, n, context):
    """«clasifica el ráster en 11 clases de intervalo igual cada 10 unidades» → estilo discreto."""
    if not re.search(r"\b(?:clasifica|clasificar|clasificalo|divide|dividelo|pinta|simboliza|colorea)\w*\b.*\b(?:\d+ "
                     r"clases|clases|intervalos?|rangos)\b", n):
        return None
    if not re.search(r"\b(?:raster|interpolad\w*|mde|dem|idw|tin|precipitacion|lluvia|temperatura|densidad)\b", n) or \
            re.search(r"\b(?:supervisad|no supervisad|kmeans|k-means|imagen satelital|landsat|sentinel|"
                      r"reclasific)\w*", n):
        return None
    layers = _layers(context)
    r = _raster_by_words(n, layers, context, _RASTER_HINTS)
    rasters = [l for l in layers if l["kind"] == "raster"]
    if r is None:
        if not rasters:
            return None
        return _ask("¿Cuál ráster clasifico? Tienes: %s." % _names(rasters))
    args = {"layer": r["id"], "mode": "discreto"}
    for l in sorted(layers, key=lambda l: -len(l["name"])):
        n = n.replace(normalize(l["name"]), " ")
    cl = re.search(r"\b(\d+)\s+(?:clases|intervalos|rangos)\b", n)
    step = re.search(r"\bcada\s+(%s)\b" % _NUM, n)
    breaks = lab.parse_breaks(n) if re.search(r"\bhasta\b|<|>|,", n) else None
    if breaks:
        args["breaks"] = breaks
    elif step and cl:
        k, s = int(cl.group(1)), float(_number(step.group(1)))
        args["breaks"] = [lab._num(s * i) for i in range(1, k)]
    elif cl:
        args["classes"] = int(cl.group(1))
        args["method"] = "cuantiles" if re.search(r"\bcuantil", n) else "intervalo igual"
    else:
        return None
    ramp = re.search(r"\b(viridis|spectral|rdylgn|ylorrd|blues|greens|reds|ylgnbu|rdylbu|greys|magma|inferno)\b", n)
    if ramp:
        args["ramp"] = ramp.group(1).capitalize() if ramp.group(1) not in ("rdylgn", "ylorrd", "ylgnbu", "rdylbu") \
            else {"rdylgn": "RdYlGn", "ylorrd": "YlOrRd", "ylgnbu": "YlGnBu", "rdylbu": "RdYlBu"}[ramp.group(1)]
    elif re.search(r"\blluvia|precipitacion\b", n + " " + normalize(r["name"])):
        args["ramp"] = "Blues"
    return _plan("Pinto «%s» por clases (%s)." % (r["name"], "límites %s" % args["breaks"] if "breaks" in args else
                                                 "%d clases" % args["classes"]),
                 [{"tool": "set_raster_style", "args": args}])


def dms_intent(text, n, context):
    if not re.search(r"\b(?:grados,? minutos,? (?:y )?segundos|gms|dms|sexagesimal\w*|grados decimales|decimales)\b|"
                     r"\d+\s*°", text.lower() if "°" in text else n):
        return None
    if not re.search(r"\b(?:convierte|convertir|pasa|pasar|transforma|cambia|traduce|cuanto es|a cuanto|"
                     r"en decimal|a decimal|a grados decimales)\w*", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    lyr = _named_layer(n, layers)
    ll = lab.lat_lon(text, west=bool(re.search(r"\bmexico|oeste\b", n)))
    if lyr is None and ll is None and re.search(r"\d+\s*°|\d+ grados", text):
        v = lab.one_angle(text)
        if v is not None:
            return "concept", {"message": "%s = %.6f° (grados decimales: grados + minutos/60 + segundos/3600)." % (
                text[text.find(re.search(r"\d", text).group(0)):].strip(" ?."), v)}
    if lyr is None:
        if ll is not None:
            return "concept", {"message": "En grados decimales: latitud %.6f, longitud %.6f (grados + minutos/60 + "
                                          "segundos/3600; sur y oeste van con signo negativo)." % ll}
        tables = [l for l in layers if l["kind"] in ("table", "point")]
        return _ask("¿Qué tabla tiene las coordenadas en texto? Tienes: %s." % _names(tables)) if tables else None
    fields = [(f, t) for f, t in _fields(context, lyr["id"]) if not gk.is_numeric_type(t)]
    args = {"layer": lyr["id"]}
    lat = field_in("latitud lat", fields, lyr["name"]) if re.search(r"\blat", n) or True else None
    lon = field_in("longitud lon long", fields, lyr["name"])
    lat = next((f for f, _ in fields if re.match(r"^(?:lat|latitud|latitude|y_?gms|lat_?gms|lat_?dms)", normalize(f))),
               None)
    lon = next((f for f, _ in fields if re.match(r"^(?:lon|long|longitud|longitude|x_?gms|lon_?gms|lon_?dms)",
                                                normalize(f))), None)
    one = field_in(n, fields, lyr["name"])
    if lat and lon:
        args["lat_field"], args["lon_field"] = lat, lon
    elif one:
        args["field"] = one
    elif len(fields) == 1:
        args["field"] = fields[0][0]
    else:
        return _ask("¿Qué campo de «%s» trae las coordenadas? Campos de texto: %s." % (
            lyr["name"], ", ".join(f for f, _ in fields)))
    if re.search(r"\b(?:mexico|oeste|west)\b", n):
        args["west"] = True
    return _plan("Convierto a grados decimales las coordenadas de «%s» y creo los puntos." % lyr["name"],
                 [{"tool": "dms_to_decimal", "args": args}])


def kernel_intent(text, n, context):
    if not (re.search(r"\bkernel\b", n) or re.search(r"\b(?:mapa|raster|superficie) de (?:densidad|calor)\b", n) and
            re.search(r"\b(?:radio|pixel|raster|celda|ponderad\w*|peso)\b", n)):
        return None
    if re.search(r"\breclasific|\bpoligoniz|\bvectoriz|\bclases\b|\ba poligonos\b|\ben poligonos\b|"
                 r"\brecorta|\bclasifica", n):
        return None
    if re.search(r"\bdensidad de (?:poblacion|habitantes)\b.*\b(?:por (?:municipio|estado)|mexico)\b", n) and \
            not re.search(r"\bkernel\b", n):
        return None
    layers = _layers(context)
    pts = [l for l in layers if l["kind"] == "point"]
    lyr = _named_layer(n, pts) or _one(pts, ("point",), context)
    if lyr is None:
        return _ask("¿De qué capa de puntos hago la densidad kernel? Tienes: %s." % _names(pts)) if pts else None
    fields = _fields(context, lyr["id"])
    rad = _meters(n, "radio")
    if rad is None:
        rad = _meters(n, "distancia") or _meters(n, "ancho de banda")
    if rad is None:
        return _ask("¿Qué radio de búsqueda uso para la densidad kernel de «%s»? (p. ej. 10 km)" % lyr["name"])
    args = {"layer": lyr["id"], "radius": rad}
    px = _meters(n, "pixel") or _meters(n, "celda") or _meters(n, "resolucion")
    if px:
        args["pixel_size"] = px
    wm = re.search(r"\b(?:ponderad[oa]|ponderando|pesad[oa]|con peso|peso)\s+(?:por|con|de|segun)?\s*(?:el |la )?"
                   r"(?:campo\s+)?(?P<f>[a-z_0-9 ]+?)(?=\s+con\b|\s+y\b|,|$)", n)
    if wm:
        wf = field_in(wm.group("f"), fields, lyr["name"], True) or gk.concept_field(fields, wm.group("f"))
        if wf:
            args["weight_field"] = wf
    polys = [l for l in layers if l["kind"] == "polygon"]
    mk = re.search(r"\b(?:recort\w*|dentro de|mascara)\b(?P<r>.*)$", n)
    if mk:
        m2 = _named_layer(mk.group("r"), polys)
        if m2:
            args["mask"] = m2["id"]
    return _plan("Hago la densidad kernel de «%s» (radio %g m%s%s)." % (
        lyr["name"], rad, ", píxel %g m" % px if px else "", ", ponderada por %s" % args["weight_field"]
        if "weight_field" in args else ""), [{"tool": "kernel_density", "args": args}])


def reclassify_intent(text, n, context):
    if not re.search(r"\breclasific(?:a|ar|alo|ala|ame|ales|alos)\b", n):
        return None
    if re.search(r"\bpendiente", n) and not re.search(r"<|>|\d+\s*-\s*\d+|,", n):
        return None
    layers = _layers(context)
    rasters = [l for l in layers if l["kind"] == "raster"]
    if not rasters:
        return None
    r = _raster_by_words(n, layers, context, _RASTER_HINTS)
    if r is None:
        return _ask("¿Cuál ráster reclasifico? Tienes: %s." % _names(rasters))
    seg = n
    for l in sorted(layers, key=lambda l: -len(l["name"])):
        seg = seg.replace(normalize(l["name"]), " ")
    seg = seg.split(":", 1)[1] if ":" in seg else seg
    breaks = lab.parse_breaks(seg)
    auto = re.search(r"\ben\s+(\d+)\s+clases\b", n)
    if auto and not re.search(r"<|>|\d+\s*-\s*\d+|,", seg):
        return _plan("Reclasifico «%s» en %s clases con límites por cuantiles (redondeados)." % (r["name"],
                                                                                              auto.group(1)),
                     [{"tool": "reclassify_raster", "args": {"layer": r["id"], "breaks": "%s clases" % auto.group(1)}}])
    if not breaks:
        return _ask("¿Con qué límites reclasifico «%s»? Escríbelos así: <50, 50-200, 200-1000, >1000." % r["name"])
    args = {"layer": r["id"], "breaks": breaks}
    lm = re.search(r"\b(?:etiquetas?|nombres?)\s*:?\s*(?P<l>.+)$", text, re.I)
    if lm:
        labels = [x.strip() for x in re.split(r",|\s+y\s+", lm.group("l")) if x.strip()]
        if len(labels) == len(breaks) + 1:
            args["labels"] = labels
    return _plan("Reclasifico «%s» en %d clases con los límites %s." % (r["name"], len(breaks) + 1, breaks),
                 [{"tool": "reclassify_raster", "args": args}])


def polygonize_intent(text, n, context):
    if not re.search(r"\b(?:poligoniza\w*|vectoriza\w*|(?:convierte|convertir|pasa|pasar|transforma)\w*\b.*\b(?:a|en) "
                     r"(?:poligonos|vector\w*|shape))\b", n):
        return None
    layers = _layers(context)
    rasters = [l for l in layers if l["kind"] == "raster"]
    if not rasters:
        return None
    if re.search(r"\b(?:imagen|ortofoto|satelit|landsat|sentinel|foto|clasificacion supervisada|cobertura)\w*\b", n) \
            and not re.search(r"\breclasific|\bclases\b|\bdensidad\b", n):
        return None
    r = _raster_by_words(n, layers, context, _RASTER_HINTS)
    if r is None or not re.search(r"\braster\b|\breclasific|\bclases\b|\bdensidad\b|\bidw\b|\binterpol", n) and \
            not gk.mentioned_layers(n, rasters):
        return None
    dissolve = bool(re.search(r"\bdisuel\w*|\buna? (?:sola )?(?:entidad|poligono) por (?:clase|valor)\b|\bjunta\w*",
                              n))
    return _plan("Convierto «%s» a polígonos (un polígono por zona de igual valor)%s." % (
        r["name"], " y junto los de la misma clase" if dissolve else ""),
        [{"tool": "raster_to_polygons", "args": {"layer": r["id"], "dissolve": dissolve}}])


# ------------------------------------------------------------------ 10. estadísticas
def stacked_chart_intent(text, n, context):
    if not re.search(r"\b(?:barras? apiladas?|apiladas?|barras agrupadas|barras? (?:por|de) series?)\b", n):
        return None
    if re.search(r"\bdiagrama|\ba cada\b|\ben cada\b", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    lyr = _named_layer(n, layers) or _one(layers, ("point", "polygon", "line", "table"), context)
    if lyr is None:
        return _ask("¿De qué capa hago la gráfica? Tienes: %s." % _names(layers)) if layers else None
    fields = _fields(context, lyr["id"])
    texts = [(f, t) for f, t in fields if not gk.is_numeric_type(t)]
    args = {"layer": lyr["id"], "kind": "barras", "stacked": not re.search(r"\bagrupad", n)}
    m = re.search(r"\bpor\s+(?P<a>[a-z_0-9 ]+?)(?:\s+(?:y|segun|por|con|separad[oa]s? por|apilad[oa]s? por)\s+"
                  r"(?:el |la |su )?(?P<b>[a-z_0-9 ]+?))?(?=,|$)", n)
    if m:
        a = field_in(m.group("a"), texts, lyr["name"])
        b = field_in(m.group("b"), texts, lyr["name"]) if m.group("b") else None
        if a:
            args["category_field"] = a
        if b and b != a:
            args["series_field"] = b
    nums = [f for f, t in fields if gk.is_numeric_type(t) and
            re.search(r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(normalize(f)), n) and f != args.get("category_field")]
    if len(nums) >= 2 and "series_field" not in args:
        args["value_fields"] = nums
    if "category_field" not in args:
        return _ask("¿Qué campo va en el eje (las barras)? Campos de «%s»: %s." % (
            lyr["name"], ", ".join(f for f, _ in texts[:12])))
    if "series_field" not in args and "value_fields" not in args:
        return _ask("¿Qué se apila en cada barra de %s? Dime un campo de categorías (p. ej. %s) o varios campos "
                    "numéricos." % (args["category_field"], ", ".join(f for f, _ in texts if
                                                                      f != args["category_field"])[:80] or "tipo"))
    return _plan("Hago una gráfica de barras %s de «%s» por %s." % (
        "apiladas" if args["stacked"] else "agrupadas", lyr["name"], args["category_field"]),
        [{"tool": "make_chart", "args": args}])


def pivot_intent(text, n, context):
    if not re.search(r"\btabla (?:dinamica|resumen|cruzada|de contingencia|pivote)\b|\bpivot\b|\bgroup ?stats\b", n):
        return None
    if re.search(r"\blayout\b|\bcomposicion\b", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    nn = re.sub(r"\btabla (?:dinamica|resumen|cruzada|de contingencia|pivote)\b", " ", n)
    lyr = _named_layer(nn, layers) or _one(layers, ("point", "polygon", "line", "table"), context)
    if lyr is None:
        return _ask("¿De qué capa hago la tabla dinámica? Tienes: %s." % _names(layers)) if layers else None
    fields = _fields(context, lyr["id"])
    rows = re.search(r"(?P<f>[a-z_0-9 ]+?)\s+(?:en|como|por)\s+(?:las\s+)?(?:filas|renglones)\b", n)
    cols = re.search(r"(?P<f>[a-z_0-9 ]+?)\s+(?:en|como|por)\s+(?:las\s+)?columnas\b", n)

    def pick(m):
        if not m:
            return None
        words = m.group("f").split()
        for k in range(1, min(4, len(words)) + 1):
            f = field_in(" ".join(words[-k:]), fields, lyr["name"])
            if f:
                return f
        return None
    rf, cf = pick(rows), pick(cols)
    if not (rf and cf):
        m = re.search(r"\bde\s+(?P<a>[a-z_0-9 ]+?)\s+(?:por|contra|vs|y)\s+(?P<b>[a-z_0-9 ]+?)(?=,|$|\s+con\b)", n)
        if m:
            rf = rf or field_in(m.group("a"), fields, lyr["name"])
            cf = cf or field_in(m.group("b"), fields, lyr["name"])
    if not (rf and cf) or rf == cf:
        return _ask("¿Qué campo va en las filas y cuál en las columnas de la tabla de «%s»? Campos: %s." % (
            lyr["name"], ", ".join(f for f, _ in fields[:14])))
    args = {"layer": lyr["id"], "row_field": rf, "column_field": cf}
    sm = re.search(r"\b(suma|promedio|media|minimo|maximo)\s+(?:de\s+)?(?:la |el )?(?P<f>[a-z_0-9 ]+?)(?=,|$|\s+en\b)", n)
    if sm:
        vf = field_in(sm.group("f"), fields, lyr["name"], True) or gk.concept_field(fields, sm.group("f"))
        if vf:
            args["value_field"] = vf
            args["stat"] = {"promedio": "media"}.get(sm.group(1), sm.group(1))
    return _plan("Hago la tabla dinámica de «%s»: %s en filas, %s en columnas (%s)." % (
        lyr["name"], rf, cf, args.get("stat", "conteo")), [{"tool": "pivot_table", "args": args}])


def layout_table_intent(text, n, context):
    if not re.search(r"\b(?:tabla|tablas|atributos)\b", n) or not re.search(r"\b(?:layout|composicion|diseno de "
                                                                          r"impresion|lamina|plancha|hoja)\b", n):
        return None
    if not re.search(r"\b(?:pon|ponla|agrega|agregala|inserta|insertala|mete|metela|anade|coloca|muestra)\w*\b", n):
        return None
    layers = [l for l in _layers(context) if l["kind"] != "raster"]
    lyr = _named_layer(re.sub(r"\btabla\b", " ", n), layers)
    if lyr is None:
        tables = [l for l in layers if l["kind"] == "table"]
        if re.search(r"\b(?:esa|esta|la ultima|la nueva|resultado|dinamica|resumen)\b", n) and tables:
            lyr = tables[-1]
        else:
            lyr = _one(layers, ("table",), context)
    if lyr is None:
        return _ask("¿Qué tabla pongo en el layout? Tienes: %s." % _names(layers)) if layers else None
    args = {"layer": lyr["id"]}
    tm = re.search(r"\btitulo\s*:?\s*[«\"']?(?P<t>[^«»\"',]+?)[»\"']?(?=,|\s+y\s+(?:la\s+)?fuente|$)", n)
    if tm and tm.group("t").strip() not in ("y", "y fuente", "y la fuente", ""):
        args["title"] = _original(text, tm.group("t").strip())
    elif re.search(r"\btitulo\b", n):
        args["title"] = lyr["name"]
    fm = re.search(r"\bfuente\s*:?\s*[«\"']?(?P<s>[^«»\"']+?)[»\"']?$", text, re.I)
    if fm and normalize(fm.group("s")).strip() not in ("",):
        args["source"] = fm.group("s").strip()
    elif re.search(r"\bfuente\b", n):
        args["source"] = "Fuente: elaboración propia."
    lay = re.search(r"\blayout\s+[«\"'](?P<l>[^«»\"']+)[»\"']", text)
    if lay:
        args["layout"] = lay.group("l")
    return _plan("Pongo la tabla de «%s» en el layout%s." % (lyr["name"], " con título y fuente (revisa el texto de "
                                                                          "la fuente)" if "source" in args else ""),
                 [{"tool": "add_layout_table", "args": args}])


# ------------------------------------------------------------------ orden
_ORDER = [
    bookmark_intent, project_scales_intent, scale_visibility_intent, native_intent, zoom_place_intent,
    relation_intent, conditional_intent, alias_intent,
    territorial_sea_intent, crossings_intent, aggregate_intent, dissolve_by_intent,
    pivot_intent, layout_table_intent, stacked_chart_intent, diagram_intent, graduated_density_intent,
    scaled_layout_intent,
    dms_intent, kernel_intent, reclassify_intent, polygonize_intent, interpolate_table_intent, raster_clip_intent,
    raster_classes_intent,
    empty_layer_intent, centroid_intent, crs_intent,
    categorized_intent, calculator_intent, select_location_intent, select_attr_intent,
]


_LAYER_ALIASES = [(r"\bareas? naturales? protegidas?\b", "anp"), (r"\bcuerpos? de agua\b", "cuerpos de agua")]


def _alias_layers(n, context):
    names = {normalize(l["name"]) for l in _layers(context)}
    for rx, short in _LAYER_ALIASES:
        if short in names and re.search(rx, n):
            n = re.sub(rx, short, n)
    return n


def lab_intent(text, n, context=None):
    """La primera regla de los ejercicios de laboratorio que entiende la petición (sólo con capas en el contexto,
    salvo convertir unas coordenadas escritas en la frase)."""
    n = _alias_layers(normalize(n), context)
    if not context and not re.search(r"\d+\s*°", text or ""):
        return None
    for fn in _ORDER:
        found = fn(text, n, context)
        if found:
            return found
    return None
