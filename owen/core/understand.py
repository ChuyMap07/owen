"""Entender como escribe la gente: faltas de ortografía, abreviaturas, formas coloquiales y frases indirectas.

`clean(texto, nombres)` devuelve la petición «limpia» que leen las reglas y el modelo:
- corrige palabras mal escritas comparándolas con el vocabulario de Owen (resources/vocabulario.txt) y con los
  nombres de capas y campos del proyecto (nunca «corrige» un nombre de capa);
- expande abreviaturas de chat («xfa», «q», «tmb», «pls»…);
- quita rodeos al inicio («oye owen, ¿me podrías…?», «a ver si puedes», «quisiera que») y pasa formas
  coloquiales a la orden directa («hazme» → «haz», «ponle» → «pon», «chécame» → «revisa»).

`clarify(texto, contexto)` arma una pregunta con 2-3 interpretaciones cuando nada entiende la petición.
"""

import difflib
import os
import re

from .text import normalize

_HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_VOCAB = None
_RANK = {}     # posición por frecuencia (menor = más común)
_DOMAIN = set()  # palabras de SIG y de las herramientas de Owen: ganan los empates al corregir

# Abreviaturas y escritura de chat (palabra completa, ya normalizada).
ABBREV = {
    "xfa": "por favor", "xfavor": "por favor", "porfa": "por favor", "porfavor": "por favor", "plis": "por favor",
    "pls": "por favor", "plz": "por favor", "porfis": "por favor", "q": "que", "k": "que", "ke": "que", "qe": "que",
    "xq": "porque", "pq": "porque", "porq": "porque", "tmb": "tambien", "tb": "tambien", "tbn": "tambien",
    "tambn": "tambien", "d": "de", "dl": "del", "aki": "aqui", "aca": "aqui", "nd": "nada", "ntp": "no te preocupes",
    "kiero": "quiero", "qiero": "quiero", "aser": "hacer", "aora": "ahora", "orita": "ahorita", "ps": "pues",
    "toons": "entonces", "tons": "entonces", "sta": "esta", "stas": "estas", "dnd": "donde", "cmo": "como",
    "xa": "para", "pa": "para", "pal": "para el", "kien": "quien", "kml": "kml", "ok": "ok", "okey": "ok",
    "km2": "km2", "m2": "m2", "mts": "metros", "mt": "metros", "kms": "km", "klm": "km", "hrs": "horas",
    "ay": "hay", "aber": "a ver", "bufer": "buffer", "bufers": "buffers", "buffers": "buffers",
    "mpio": "municipio", "mpios": "municipios", "edo": "estado", "edos": "estados", "cd": "ciudad",
}

# Formas coloquiales o con pronombre pegado → orden directa (ya normalizadas).
COLLOQUIAL = {
    "hazme": "haz", "haznos": "haz", "hazle": "haz", "ponme": "pon",
    "ponselo": "pon", "ponselas": "pon", "quitale": "quita", "quitales": "quita", "quitame": "quita",
    "borrale": "borra", "borrame": "borra", "checame": "revisa", "chequame": "revisa", "checa": "revisa",
    "chequea": "revisa", "echale": "pon", "echame": "pon", "dame": "muestra", "damelo": "muestra",
    "dimelo": "dime", "pintame": "pinta", "pintale": "pinta", "coloreame": "colorea", "calculame": "calcula",
    "calculale": "calcula", "sacame": "saca", "sacale": "saca", "mideme": "mide", "cuentame": "cuenta",
    "agregame": "agrega", "agregale": "agrega", "anademe": "agrega", "anadele": "agrega", "creame": "crea",
    "generame": "genera", "exportame": "exporta", "guardame": "guarda", "muestrame": "muestra",
    "ensename": "muestra", "enseñame": "muestra", "buscame": "busca", "encuentrame": "encuentra",
    "detectame": "detecta", "clasificame": "clasifica", "recortame": "recorta", "unemelas": "une",
    "acercame": "acerca", "llevame": "llevame", "jalame": "trae", "traeme": "trae", "cambiale": "cambia",
    "cambiame": "cambia", "seleccioname": "selecciona", "filtrame": "filtra", "etiquetame": "etiqueta",
}

# Rodeos al inicio de la petición (se quitan; el resto queda igual).
_LEAD = re.compile(
    r"^(?:(?:oye|hola|hey|buenas|buenos dias|buenas tardes|buenas noches|ey|owen|copiloto|amigo|disculpa|"
    r"perdon|una pregunta|pregunta|oye owen|hola owen)[\s,!.:;]+)*"
    r"(?:(?:me |nos )?(?:puedes|podrias|pudieras|puedas|podras|podrá|podra|seria posible|es posible|"
    r"sera que puedes|sera posible|crees que puedas|me harias el favor de|me haces el favor de|"
    r"hazme el favor de|me ayudas a|me ayudarias a|ayudame a|quisiera que|quiero que|necesito que|"
    r"me gustaria que|a ver si puedes|a ver si|se puede|se podra|se podria|hay forma de|hay manera de|"
    r"como le hago para|como puedo|como hago para|quiero|quisiera|necesito|me gustaria)\s+)+",
)
_TAIL = re.compile(r"[\s,]*(?:por favor|porfa|gracias|plis|pls|xfa|si se puede|si puedes|porfavor)[\s.!?]*$")

_WORD = re.compile(r"[a-zñ0-9_]+")
_DO = re.compile(r"\b(?:que )?(?:me |nos )?(?:hagas|hicieras|hiciera|harias|haces|haria)\b")


def vocabulary():
    global _VOCAB
    if _VOCAB is None:
        words = set(ABBREV.values()) | set(COLLOQUIAL.values())
        path = os.path.join(_HERE, "resources", "vocabulario.txt")
        try:
            with open(path, encoding="utf-8") as fh:
                for i, line in enumerate(fh):
                    w = line.strip()
                    if w and not w.startswith("#"):
                        words.add(w)
                        _RANK.setdefault(w, i)
        except OSError:
            pass
        try:
            with open(os.path.join(_HERE, "resources", "vocabulario_sig.txt"), encoding="utf-8") as fh:
                _DOMAIN.update(w.strip() for w in fh if w.strip())
            words |= _DOMAIN
        except OSError:
            pass
        try:
            from .router import CATEGORIES
            for kws in CATEGORIES.values():
                for k in kws:
                    words |= set(_WORD.findall(normalize(k)))
        except Exception:  # noqa: BLE001
            pass
        _VOCAB = words
    return _VOCAB


def _by_first(vocab):
    idx = {}
    for w in vocab:
        if len(w) >= 3:
            idx.setdefault(w[0], []).append(w)
    return idx


_INDEX = {}


_LETTERS = "abcdefghijklmnñopqrstuvwxyz"


def _edits1(word):
    splits = [(word[:i], word[i:]) for i in range(len(word) + 1)]
    deletes = [a + b[1:] for a, b in splits if b]
    transposes = [a + b[1] + b[0] + b[2:] for a, b in splits if len(b) > 1]
    replaces = [a + c + b[1:] for a, b in splits if b for c in _LETTERS]
    inserts = [a + c + b for a, b in splits for c in _LETTERS]
    return set(deletes + transposes + replaces + inserts)


_SUFFIXES = ("s", "es", "as", "os", "a", "o", "mente")
_ENCL = ("melo", "mela", "selo", "sela", "noslo", "lo", "la", "los", "las", "le", "les", "me", "nos", "te")


def plausible(word):
    """¿Es una forma válida de una palabra conocida? (plural, femenino, imperativo, con pronombre pegado…)"""
    vocab = vocabulary()
    if word in vocab:
        return True
    for suf in _SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 3:
            stem = word[:-len(suf)]
            if stem in vocab or stem + "o" in vocab or stem + "a" in vocab or stem + "e" in vocab:
                return True
    # imperativo de verbos -ar/-er/-ir: «inspecciona» (inspeccionar), «repara», «enmarca», «mapea», «fusiona»
    if word + "r" in vocab or word[:-1] + "ir" in vocab or word[:-1] + "er" in vocab:
        return True
    for enc in _ENCL:   # «guardalo», «ponselo», «recortalas»
        if word.endswith(enc) and len(word) - len(enc) >= 3:
            base = word[:-len(enc)]
            if base in vocab or base + "r" in vocab or plausible_stem(base):
                return True
    return False


def plausible_stem(base):
    vocab = vocabulary()
    return base in vocab or base + "r" in vocab or base[:-1] + "ir" in vocab


def correct_word(word, extra=()):
    """La palabra corregida, o la misma si no hay una parecida con seguridad.

    Primero busca palabras a un solo error de distancia (letra de más, de menos, cambiada o dos letras al revés)
    y escoge la más común; si no hay, una muy parecida con la misma letra inicial.
    """
    vocab = vocabulary()
    if len(word) < 4 or word.isdigit() or word in vocab or word in extra or plausible(word):
        return word
    rank = lambda w: _RANK.get(w, 10 ** 6)  # noqa: E731
    near = [w for w in _edits1(word) if (w in vocab or w in extra) and len(w) >= 3]
    if near:
        # Al teclear es más común COMERSE una letra o invertir dos que agregar una: se prefiere la palabra
        # más larga o del mismo largo, y luego la más común.
        def kind(w):
            return 0 if len(w) > len(word) else (1 if sorted(w) == sorted(word) else (2 if len(w) == len(word)
                                                                                      else 3))
        return min(near, key=lambda w: (0 if w in extra else 1, 0 if w in _DOMAIN else 1, kind(w), rank(w)))
    key = id(vocab)
    if key not in _INDEX:
        _INDEX.clear()
        _INDEX[key] = _by_first(vocab)
    pool = _INDEX[key].get(word[0], []) + [w for w in extra if w[:1] == word[:1]]
    hits = [h for h in difflib.get_close_matches(word, pool, n=6, cutoff=0.84) if abs(len(h) - len(word)) <= 2]
    if not hits:
        return word
    return max(hits, key=lambda h: (round(difflib.SequenceMatcher(None, word, h).ratio(), 2), h in _DOMAIN, -rank(h)))


def clean(text, names=()):
    """Petición normalizada (sin acentos, minúsculas) y corregida. `names`: nombres de capas/campos."""
    n = normalize(fix_phrases(text or ""))
    if not n:
        return n
    protected = set()
    for name in names:
        protected |= set(_WORD.findall(normalize(name)))
    out = []
    for token in re.findall(r"[a-zñ0-9_]+|[^a-zñ0-9_]+", n):
        if not _WORD.fullmatch(token):
            out.append(token)
            continue
        if token in protected:
            out.append(token)
            continue
        token = ABBREV.get(token, token)
        token = COLLOQUIAL.get(token, token)
        if " " not in token:
            fixed = correct_word(token, protected)
            token = COLLOQUIAL.get(fixed, fixed)
        out.append(token)
    result = "".join(out)
    result = re.sub(r"[¿¡]", "", result)
    result = _DO.sub("haz", result)
    result = re.sub(r"^has\b", "haz", result)
    result = re.sub(r"(?<=[a-z]) x (?=[a-z]{3})", " por ", result)
    stripped = _LEAD.sub("", result).strip()
    stripped = _TAIL.sub("", stripped).strip(" ?.!")
    return stripped or result.strip()


# Faltas que son palabras válidas sueltas («curas», «mascaro») y sólo se ven mal dentro de la frase.
_PHRASE_FIX = [
    (re.compile(r"(?i)\b(?:curas|cuvas|crvas|curbas|curvs)(\s+de\s+nivel)\b"), r"curvas\1"),
    (re.compile(r"(?i)\b(por|con|de|la|una)\s+(?:mascaro|mascra|mascar|mazcara|maskara)\b"), r"\1 máscara"),
]


def fix_phrases(text):
    for rx, rep in _PHRASE_FIX:
        text = rx.sub(rep, text)
    return text


# Lo que se copia tal cual: texto entre comillas, rutas con unidad («D:/Campo», «C:\\datos») y direcciones web.
# Antes «D:/Campo/x» se volvía «de:/Campo/x» (la «d» suelta es la abreviatura de «de») y la ruta ya no existía.
_VERBATIM = re.compile(r'"[^"\n]*"|«[^»\n]*»|\b[A-Za-z]:[\\/][^\s"«»]*|\bhttps?://\S+|'
                       r'[\w\-()]+\.(?:dwg|dxf|dgn|gdb|lyrx?|mapx|aprx|[mlp]pkx?|mdb|mxd)\b|\b(?:[Tt]ipo|[Tt]ype) [A-D]\d?\b')
# «traza una carretera de Güémez a Llera»: los pueblos chicos no están en el vocabulario y se «corregían» (Llera → lleras).
_ROUTE = re.compile(r"(?i)\b3 ?-?d\b|\b(?:stl|glb)\b|\b(?:tra[zsc]\w*|dise[nñ]\w*|prop\w+|plane\w*|plan|design|projet\w*)\b.*\b(?:carretera|autopista|libramiento|camino|v[ií]a|tren|ferrocarril|road|highway|"
                    r"rail\w*|rodovia|ferrovia|estrada|route|autoroute|voie|chemin)\b|\b(?:pasando|passing|passando|passant)\b|"
                    r"\b(?:carretera|autopista|libramiento|f[eé]rrea|tren|ferrocarril|road|highway|railway|railroad)\b.*\b(?:de|desde|entre|from|between) (?-i:[A-ZÁÉÍÓÚÑ])\w+.* "
                    r"(?:a|al|hasta|y|to|and) (?-i:[A-ZÁÉÍÓÚÑ])|"
                    r"^\W*(?:de|desde) (?-i:[A-ZÁÉÍÓÚÑ])[^|]* (?:a|hasta) (?-i:[A-ZÁÉÍÓÚÑ])")


def fix_words(text, names=(), route=None):
    """Igual que `clean` pero conserva mayúsculas, acentos y el resto de la frase: sólo cambia las palabras
    mal escritas, abreviadas o coloquiales. Es lo que lee el modelo."""
    text = text or ""
    if _VERBATIM.search(text):
        route = bool(_ROUTE.search(text)) if route is None else route
        parts, last = [], 0
        for m in _VERBATIM.finditer(text):
            parts.append(fix_words(text[last:m.start()], names, route) if text[last:m.start()].strip() else text[last:m.start()])
            parts.append(m.group(0))
            last = m.end()
        tail = text[last:]
        parts.append(fix_words(tail, names, route) if tail.strip() else tail)
        return "".join(parts)
    text = fix_phrases(text)
    route = bool(_ROUTE.search(text)) if route is None else route
    protected = set()
    for name in names:
        protected |= set(_WORD.findall(normalize(name)))
    out = []
    for token in re.findall(r"\w+|\W+", text or ""):
        nt = normalize(token)
        if route and out and token[0].isupper() and token[1:].islower():
            out.append(token)
            continue
        if not _WORD.fullmatch(nt or "-") or nt in protected:
            out.append(token)
            continue
        if len(nt) <= 2 and re.search(r"\d-?$", "".join(out)):   # claves como «24-k» o «9g»: no es «que»
            out.append(token)
            continue
        rep = ABBREV.get(nt, nt)
        rep = COLLOQUIAL.get(rep, rep)
        if " " not in rep:
            rep = correct_word(rep, protected)
            rep = COLLOQUIAL.get(rep, rep)
        out.append(token if rep == nt else rep)
    return "".join(out)


def clean_keep(text, names=()):
    """Como `clean`, pero conserva mayúsculas y acentos (para textos que se copian tal cual, p. ej. títulos)."""
    fixed = fix_words(text, names)
    fixed = re.sub(r"[¿¡]", "", fixed)
    fixed = re.sub(r"(?i)\b(?:que )?(?:me |nos )?(?:hagas|hicieras|hiciera|harias|haces|haria)\b", "haz", fixed)
    fixed = re.sub(r"(?i)^has\b", "haz", fixed.strip())
    fixed = re.sub(r"(?i)(?<=[a-záéíóúñ]) x (?=[a-záéíóúñ]{3})", " por ", fixed)
    norm = normalize(fixed)
    if len(norm) == len(fixed.strip().lower()):
        m = _LEAD.match(norm)
        if m and m.end() < len(norm):
            fixed = fixed.strip()[m.end():]
            norm = norm[m.end():]
        t = _TAIL.search(norm)
        if t and t.start() > 0:
            fixed = fixed[:t.start()]
    return fixed.strip(" ?.!") or text


def context_names(context):
    """Nombres de capas y campos del contexto del proyecto (para no «corregirlos»)."""
    names = []
    for line in (context or "").splitlines():
        m = re.match(r"\s*- (.+?) \[id=", line)
        if m:
            names.append(m.group(1))
        f = re.search(r"campos: (.+)$", line)
        if f:
            names += [c.split(":")[0] for c in f.group(1).split(",")]
    return names


# ------------------------------------------------------------------ cuando nada entiende la petición
_INTERPRETATIONS = [
    ("geoia", ("detect", "clasific", "segment", "arbol", "casa", "edific", "techo", "auto", "barco", "avion", "agua",
               "inund", "cobertura", "ia ", "inteligencia", "modelo"),
     "Detectar objetos con IA en la imagen o el mapa base (edificios, árboles, autos…)",
     "detecta {obj} en la vista"),
    ("simbologia", ("pinta", "color", "estilo", "simbolo", "relleno", "borde", "transparen", "categor", "gradu"),
     "Cambiar colores o el estilo de una capa", "pinta {layer} de verde"),
    ("consulta", ("cuant", "cual", "mayor", "menor", "mas ", "total", "suma", "promedio", "lista", "tabla", "dato"),
     "Consultar o resumir los datos de una capa", "cuántas entidades tiene {layer}"),
    ("medir", ("area", "superficie", "distancia", "longitud", "perimetro", "km", "metros", "hectar"),
     "Medir áreas o distancias", "calcula el área en km² de {layer}"),
    ("geoproceso", ("buffer", "recort", "une", "unir", "disolv", "intersec", "reproyect", "centroid", "junta"),
     "Hacer un geoproceso (buffer, recortar, unir…)", "haz un buffer de 500 m a {layer}"),
    ("layout", ("layout", "imprimir", "pdf", "leyenda", "titulo", "escala", "norte", "hoja", "diseño", "diseno"),
     "Armar un mapa para imprimir (layout)", "crea un layout carta con título, leyenda, escala y norte"),
    ("capas", ("capa", "oculta", "muestra", "carga", "agrega", "abre", "quita", "borra"),
     "Mostrar, ocultar o cargar capas", "qué capas hay en el proyecto"),
    ("vista", ("zoom", "acerca", "aleja", "centra", "ve a", "llevame", "vista", "lienzo"),
     "Moverme en el mapa (zoom, centrar)", "acércate a {layer}"),
]
_OBJ = re.compile(r"\b(arboles|casas|edificios|techos|autos|carros|barcos|aviones|tanques|caminos|calles)\b")


def clarify(text, context=None):
    """(mensaje, opciones) con 2-3 interpretaciones probables de una petición que no se entendió."""
    n = normalize(text) + " "
    layer_names = [ln for ln in (re.findall(r"- (.+?) \[id=", context or ""))]
    layer = layer_names[0] if layer_names else "la capa"
    obj = (_OBJ.search(n).group(1) if _OBJ.search(n) else "los edificios")
    scored = []
    for key, words, label, example in _INTERPRETATIONS:
        score = sum(1 for w in words if w in n)
        if score:
            scored.append((score, label, example.format(layer=layer, obj=obj)))
    scored.sort(key=lambda s: -s[0])
    if not scored:
        by_key = {k: (lbl, ex) for k, _w, lbl, ex in _INTERPRETATIONS}
        scored = [(0, by_key[k][0], by_key[k][1].format(layer=layer, obj=obj))
                  for k in ("consulta", "capas", "simbologia")]
    options = [s[2] for s in scored[:3]]
    lines = "\n".join("%d. %s — p. ej. «%s»" % (i + 1, s[1], s[2]) for i, s in enumerate(scored[:3]))
    message = ("No estoy seguro de qué quieres hacer. ¿Es alguna de estas?\n%s\nElige una (o escribe el número), "
               "o dímelo con otras palabras." % lines)
    return message, options


_PICK = re.compile(r"^(?:la |el |opcion |la opcion |numero )?(?P<n>[1-3]|primera|primero|segunda|segundo|tercera|"
                   r"tercero|uno|dos|tres)(?: opcion)?[.!]?$")
_ORD = {"primera": 1, "primero": 1, "uno": 1, "segunda": 2, "segundo": 2, "dos": 2, "tercera": 3, "tercero": 3,
        "tres": 3}


def picked_option(text, options):
    """Si el usuario contestó «2», «la segunda»… a una pregunta con opciones, la opción elegida."""
    if not options:
        return None
    m = _PICK.match(normalize(text))
    if not m:
        return None
    v = m.group("n")
    i = int(v) if v.isdigit() else _ORD[v]
    return options[i - 1] if 1 <= i <= len(options) else None


_QUOTED = re.compile(r"«([^»]{2,120})»")


def answered_state(question, reply):
    """Si Owen preguntó «¿De qué estado…?» y contestaron sólo con el nombre («Colima», «de Jalisco»), el estado."""
    if not re.search(r"¿De qué estado|Which state|De qual estado|De quel (?:État|état)", question or ""):
        return None
    from .marco import state, states_in
    r = normalize(reply or "")
    cves = [c for c in states_in(r) if c != "00"]
    if len(cves) != 1 or len(r.split()) > 5:
        return None
    left = r.replace(normalize(state(cves[0])["short"]), " ")
    left = re.sub(r"\b(?:de|del|la|el|en|estado|para|of|the|for|do|da|du|pour|por favor|please)\b|[^\w]", " ", left)
    return None if len(left.split()) > 1 else state(cves[0])["short"]


def answered_place(question, reply):
    """Si Owen preguntó «¿En qué municipio…?» y contestaron sólo con el lugar («Reynosa», «en Celaya, Guanajuato»), el lugar."""
    if "¿En qué municipio" not in (question or ""):
        return None
    r = (reply or "").strip(" .!¡¿?")
    if not r or len(r.split()) > 9 or re.search(r"\d(?!\d{4}$)", r):
        return None
    if re.match(r"(?:no|si|ok|cancela\w*|olvida\w*|deja\w*|gracias|mejor|pinta\w*|abre|carga|descarga\w*|quita\w*|haz\w*|donde|que|cual|"
                r"como|cuant\w*|usa\w*|con|la capa|mi capa)\b", normalize(r)):
        return None
    return re.sub(r"^(?:(?:en|de|del|es|para) )?(?:(?:el )?municipio de |la ciudad de )?", "", r, flags=re.I).strip() or None


def answered_route(question, reply):
    """Si Owen preguntó «¿De dónde a dónde…?» y contestaron «de Victoria a Jaumave» o «Victoria - Jaumave», ese tramo."""
    if not re.search(r"¿De dónde a dónde|Where does it start|De onde para onde|D'où à où", question or ""):
        return None
    r = (reply or "").strip(" .!¡¿?")
    m = re.match(r"(?i)(?:(?:de|desde|from|entre|between) )?(.{2,80}?)(?: (?:a|al|hasta|hacia|to|até|à|y|and|et|e) | ?(?:-|–|→|->) )(.{2,140})$", r)
    if not m or re.match(r"(?:no|cancela\w*|olvida\w*|deja\w*|mejor|pinta\w*|abre|carga|descarga\w*|quita\w*|haz\w*|usa\w*|con|la capa|ve)\b", normalize(r)):
        return None
    return "de %s a %s" % (m[1].strip(" ,"), m[2].strip(" ,"))


def answered_zone(question, reply):
    """Si Owen preguntó «¿De qué zona?» y contestaron con un lugar, una capa, coordenadas o «esta vista», esa zona."""
    if not re.search(r"¿De qué zona\?|Which area\?|De qual área\?|De quelle zone", question or ""):
        return None
    r = (reply or "").strip(" .!¡")
    r = re.sub(r"(?i)^(?:(?:de|del|en|para|of|for|in|da|do|em|pour|dans)\s+)", "", r)
    if not r or len(r.split()) > 7 or "?" in r or re.match(
            r"(?i)(?:descarg|baj[ae]|carga|haz|crea|pinta|borra|cancela|olvida|nada|no\b|busca|exporta|download|make|cancel|baixe|t[eé]l[eé]charge)", r):
        return None
    return r


def answered_choice(question, reply):
    """Si Owen preguntó «¿Con cuál capa…? Encontré varias: «A», «B»» y el usuario contestó con una de ellas
    («curvas de nivel G14D83», «la de G14D83», «B»), el nombre elegido; si no, None."""
    names = _QUOTED.findall(question or "")
    r = normalize(reply or "")
    if len(names) < 2 or not r or len(r.split()) > 8:
        return None
    m = _PICK.match(r)
    if m:                     # «la segunda»
        v = m.group("n")
        i = int(v) if v.isdigit() else _ORD[v]
        return names[i - 1] if 1 <= i <= len(names) else None
    full = [nm for nm in names if normalize(nm) in r or r in normalize(nm) and len(r) >= 4]
    if len(full) == 1:
        return full[0]
    words = [w for w in _WORD.findall(r) if len(w) >= 3 or re.search(r"\d", w)]
    if not words:
        return None
    hits = [nm for nm in names if all(w in normalize(nm) for w in words if re.search(r"\d", w))
            and any(w in normalize(nm) for w in words)]
    # la palabra que distingue (clave, número, nombre) tiene que estar en una sola
    distinct = [nm for nm in hits if any(w in normalize(nm) and sum(w in normalize(o) for o in names) == 1
                                         for w in words)]
    return distinct[0] if len(distinct) == 1 else None
