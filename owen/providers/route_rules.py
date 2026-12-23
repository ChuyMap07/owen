"""«Traza una carretera tipo C de Ciudad Victoria a Jaumave» → design_route; «¿qué pide la norma para una vía férrea?» → route_standards."""
import re

from ..core import marco
from ..core import route_norms as N
from ..core.text import normalize
from .course_layers import _ask, _layers, _named, _plan
from .site_rules import _original

_RAIL = (r"(?:via|linea|ruta|tramo) (?:de |del )?(?:ferreas?|ferroviari[ao]s?|ferrocarril|tren)|vias ferreas|ferrocarril(?:es)?|ferrovias?|tren(?! de)|"
         r"railways?|railroads?|rail (?:line|track)s?|train (?:line|track)s?|linhas? (?:ferrea|de trem|ferroviaria)s?|(?:caminho|estrada) de ferro|"
         r"voies? ferree?s?|chemins? de fer|lignes? (?:de train|ferroviaires?|de chemin de fer)")
_ROAD = (r"carreteras?|autopistas?|libramientos?|caminos?(?! de ferro)|terracerias?|vialidad(?:es)?|highways?|roads?|motorways?|freeways?|bypass|"
         r"rodovias?|(?:auto)?estradas?(?! de ferro)|autoroutes?|routes?(?! (?:commerciale|de navigation))")
_KIND = r"(?P<rail>%s)|(?P<road>%s)" % (_RAIL, _ROAD)
_NEW = re.compile(
    r"\b(?:tra[zs](?:a|ar|ame|o|en|as|e|ando)|traces?|tracemos|disen(?:a|ar|ame|e|o)|proyect(?:a|ar|ame|e)|propon(?:er|me|ga|e)?|planea\w*|planific\w*|constru(?:ye|ir|yeme)|"
    r"haz(?:me|le)?|hacer|genera(?:r|me)?|crea(?:r|me)?|dibuja(?:r|me)?|calcula(?:r|me)?|"
    r"design|plan|lay ?out|draw|trace[rz]?|route|propose[rz]?|build|create|generate|make|"
    r"trac(?:e|ar|ez)|projet(?:e|ar|er|ez)|desenh(?:e|ar)|concevoir|concois|concevez|dessine[rz]?|fais|faites|cree[rz]?) "
    r"(?:(?:me|for me|el|un|the|a|o|um|le) )?(?:(?:trazo|trazado|proyecto|diseno|eje|alignment|layout|design|tracado|projeto|trace|projet|axe) "
    r"(?:(?:preliminar|geometrico|completo|new|nuevo) )?(?:de|del|of|for|para|do|da|du|d'une?|pour|para) ?)?"
    r"(?:(?:una?|la|el|an?|the|uma?|a|une?|le|mi|my|minha|ma|otra|another|outra|autre|de la|d'une) )?"
    r"(?:(?:nueva?|new|nova|novo|nouvelle|posible|possible|four-lane|two-lane|freight|passenger|double-track|type [a-d]\d?) )*(?:%s)\b" % _KIND)
# Sin verbo de trazar, sólo si dice de dónde a dónde (o nombra la línea): «quiero una carretera de…», «¿por dónde pasaría una vía férrea de…?»
_WANT = re.compile(
    r"\b(?:quiero|quisiera|necesito|me gustaria|encuentra\w*|busca\w*|calcula\w*|traz\w+|trazo|trazado|proyecto|disen\w+|por donde|cual seria|mejor ruta|opcion\w*|"
    r"i want|i need|i would like|where (?:would|should|could)|find|best (?:route|alignment)|quero|preciso|por onde|encontre|je veux|il faut|par ou|trouve\w*)\b"
    r"(?: [\w-]+){0,7}? (?:%s)\b" % _KIND)
_BARE = re.compile(r"^(?:una?|an?|uma?|une?) (?:nueva? |new |nova )?(?:%s)\b" % _KIND)
_REVIEW = re.compile(r"\b(?:revis\w+|verific\w+|comprueb\w+|evalua\w*|check|review|verifie\w*)\b.*\b(?:%s)\b" % _KIND)
_NOT = re.compile(r"\b(?:mas (?:corto|corta|rapido|rapida)|shortest|fastest|quickest|mais (?:curto|rapido)|plus (?:court|rapide)|lleg(?:ar|o)|manej\w+|"
                  r"cuanto (?:tiempo|tarda)|distancia|minutos|isocron\w*|get to|drive)\b")
_STANDARD = re.compile(
    r"\b(?:normas?|normativas?|nom|reglamento|especificaciones|requisitos|radio (?:minimo|de curva\w*)|grado (?:maximo|de curva\w*)|pendientes? (?:maximas?|gobernadora)|"
    r"sobreelevacion|peralte|ancho de (?:la )?(?:corona|calzada)|derecho de via|espiral\w*|visibilidad de parada|curvas? verticale?s?|"
    r"standards?|regulations?|minimum radius|radius|maximum grade|max(?:imum)? (?:grade|gradient|slope)|superelevation|right[- ]of[- ]way|"
    r"raio (?:minimo|de curva)|rampa maxima|inclinacao maxima|superelevacao|faixa de dominio|"
    r"normes?|rayon (?:minimal|minimum|de courbure)|pente maximale|devers|emprise)\b")
_QUESTION = re.compile(r"^(?:y |and |e |et )?(?:que|cual(?:es)?|cuant[oa]s?|como|dime|dame|muestra\w*|ensename|explica\w*|lista\w*|necesito saber|what|which|how|tell|show|give|list|"
                       r"explain|qual|quais|quanto|diga|mostre|liste|quel\w*|combien|dis|montre\w*|donne\w*|explique\w*|norma\w*|radio|pendiente)\b")
_BOTH = re.compile(r"\b(?:carga y (?:de )?pasajeros|pasajeros y (?:de )?carga|freight and passengers?|passengers? and freight|carga e (?:de )?passageiros|"
                   r"fret et (?:de )?(?:voyageurs|passagers)|mixt[ao]s?|mixed|mista)\b")
_FREIGHT = re.compile(r"\b(?:de |para |of |for )?(?:carga|mercancias?|freight|cargo|goods|fret|marchandises)\b")
_PEOPLE = re.compile(r"\b(?:de |para |of |for )?(?:pasajeros|passengers?|passageiros|voyageurs|passagers)\b")
_AGAIN = re.compile(r"^(?:y |and |e |et )?(?:ahora|lo mismo|igual|y si|repite\w*|rehaz\w*|vuelve\w* a|now|the same|same|repeat|redo|what if|agora|o mesmo|repita|refaca|"
                    r"e se|maintenant|la meme chose|et si|refais|repete)\b|^(?:si|if|se|y) ")
_OTHER = re.compile(r"\b(?:pint\w*|color\w*|buffer|bufer|export\w*|mapa?s?|layout|pdf|etiquet\w*|label\w*|zoom|acerc\w*|abr[ei]\w*|descarg\w*|baj[ae]\w*|download|quit\w*|borra\w*|"
                    r"elimin\w*|filtr\w*|selecc?ion\w*|cuant[ao]s|gif|video|dashboard|atlas|gu[ae]rd\w*|carta|censo|poblacion|informe|report\w*|sismos?|clima)\b")
_NUM = {"una": 1, "un": 1, "dos": 2, "cuatro": 4, "two": 2, "four": 4, "duas": 2, "dois": 2, "quatro": 4, "deux": 2, "quatre": 4, "one": 1, "seis": 6, "six": 6}
_THROUGH = (r"(?:pasando|que pase|que pasa|pase|pasa|y pase|passing|going|passando|que passe|en passant|qui passe) (?:primero )?(?:por|through|by|via|pelo|pela|par)|"
            r"through|(?<=[\w|] )via (?!ferre|doble|de |del |unica)")
MARK = " | "


def _number(text):
    return float(text.replace(",", "."))


def _pull(n, pattern, found):
    """Quita de la frase el trozo que ya se entendió y deja una marca, para que no se cuele en los nombres de lugares."""
    m = re.search(pattern, n)
    if m:
        found(m)
        n = n[:m.start()] + MARK + n[m.end():]
    return n


def _options(n, kind):
    """(opciones, frase sin ellas)."""
    out = {}
    before = r"(?:,? ?\b(?:y|and|e|et|pero|but|mas|mais)\b )?,? ?(?:\b(?:a|con|de|para|at|with|of|for|com|avec|en|in|em|que sea|una|uma|une|an?|sin pasar de|sin mas de) )*"
    n = _pull(n, before + r"(?:(?:la |the |uma |une )?(?:velocidad|design speed|speed|velocidade|vitesse) (?:maxima |de proyecto |de projeto |de projet |of )*(?:de |of |a )*)?"
              r"(\d{2,3}) ?(?:km ?/ ?h|kmh|kph|km por hora|kilometros por hora|quilometros por hora|km par heure)\b", lambda m: out.update(speed=int(m[1])))
    grade = r"(?:pendientes?|grade|gradient|slope|rampa|inclinacao|declividade|pente|declivite)"
    top = r"(?:maxim[ao]s?|maximum|max|maximale?|tope|limite)"
    keep = lambda m: out.update(max_grade=_number(m[1]))  # noqa: E731
    if "speed" not in out:
        n = _pull(n, r"(?<= )a (\d{2,3})$", lambda m: out.update(speed=int(m[1])))
    n2 = _pull(n, before + r"(?:(?:la|el|una|the|a|uma|une) )?(?:%s )?%s(?: %s)?(?: (?:de|del|of|a|al|hasta|em|=|<))*,? ?(\d{1,2}(?:[.,]\d+)?) ?(?:%%|por ?ciento|percent|pour cent)" % (
        top, grade, top), keep)
    n = n2 if n2 != n else _pull(n, before + r"(?:(?:maximo|max|mas|more than|than) )?(\d{1,2}(?:[.,]\d+)?) ?(?:%%|por ?ciento|percent|pour cent) (?:(?:de|of|max\w*) )*%s(?: %s)?" % (grade, top), keep)
    n = _pull(n, before + r"(?:terreno|terrain|relevo|relief) (plano|lomerio|montanoso|ondulado|plat|flat|hilly|mountainous|montanhoso|accidente|montagneux|vallonne)\b|"
              + before + r"(flat|hilly|mountainous) terrain\b", lambda m: out.update(terrain={
                  "p": "plano", "f": "plano", "l": "lomerio", "o": "lomerio", "h": "lomerio", "v": "lomerio"}.get((m[1] or m[2])[0], "montanoso")))
    if kind == "carretera":
        n = _pull(n, before + r"(\d|dos|cuatro|two|four|duas|dois|quatro|deux|quatre|seis|six)[ -](?:carriles|lanes?|faixas|voies|pistas)\b",
                  lambda m: out.update(lanes=int(m[1]) if m[1].isdigit() else _NUM[m[1]]))
        n = _pull(n, before + r"(?:tipo|type|clase|categoria|class) ?(et ?[24]?|[a-z] ?[24]?)\b", lambda m: out.update(type=m[1].replace(" ", "").upper()))
        if "type" in out and out["type"] not in ("ET4", "A4"):
            out["type"] = out["type"].rstrip("24")
        if "type" not in out and re.search(r"\b(?:autopistas?|motorways?|freeways?|autoestradas?|autoroutes?)\b", n):
            out["type"] = "A4"
        elif "type" not in out and re.search(r"\bterracerias?\b|\bcamino (?:rural|vecinal|de terraceria|saca ?cosechas?)\b|\brural road\b|\bestrada rural\b|\broute rurale\b", n):
            out["type"] = "D"
        n = re.sub(r"\b(camino|road|estrada|route) (?:rural|vecinal|de terraceria|rurale)\b", r"\1", n)
        if out.get("lanes") == 4 and "type" not in out:
            out["type"] = "A4"
        if out.get("type") in ("A4", "ET4"):
            out.pop("lanes", None)
    else:
        n = _pull(n, before + r"(?:doble via|via doble|double[- ]tracks?|via dupla|double voie|(?:2|dos|two|duas|deux) (?:vias|tracks|voies))\b", lambda m: out.update(tracks=2))
        n = _pull(n, before + r"(?:via unica|via sencilla|single[- ]track|voie unique)\b", lambda m: out.update(tracks=1))
        for rx, use in ((_BOTH, "mixta"), (_FREIGHT, "carga"), (_PEOPLE, "pasajeros")):
            if rx.search(n):
                out["type"], n = use, rx.sub(MARK, n)
                break
        n = _pull(n, before + r"(?:alta velocidad|high[- ]speed|alta velocidade|grande vitesse)\b", lambda m: (out.setdefault("speed", 250), out.setdefault("type", "pasajeros")))
    return out, n


def _said_layers(n, context):
    """({line, avoid, dem}, frase sin esos trozos): capas del proyecto que la frase nombra."""
    out, polygons = {}, _named(n, _layers(context, "polygon"))
    wild = r"(?:(?:la|las|el|los|mi|mis|the|my|a|as|o|os|minha|meu|le|les|ma|mon) )?(?:(?:zonas?|areas?|poligonos?) (?:de|da|do|of) (?:la |the )?)?(?:(?:capa|layer|camada|couche) (?:de )?)?«?\"?"
    for layer in polygons:
        name = re.escape(normalize(layer["name"]))
        rx = (r"(?:,? ?\b(?:y|and|e|et|pero|but) )?,? ?\b(?:evit\w*|avoid\w*|(?:sin|without|sem|sans) (?:tocar|cruzar|pasar por|entrar (?:en|a)|touching|crossing|passar por|toucher|traverser|passer par)|"
              r"en evitant|que no (?:pase por|toque|cruce)|fuera de|outside|fora de|hors de) (?:que \w+ (?:por )?)?%s%s»?\"?" % (wild, name))
        if re.search(rx, n):
            return {**out, "avoid": layer["id"]}, _rest_layers(re.sub(rx, MARK, n), context, out)
    return out, _rest_layers(n, context, out)


def _rest_layers(n, context, out):
    lead = (r"(?:,? ?\b(?:y|and|e|et) )?,? ?\b(?:con|y|and|e|et|usa(?:ndo)?|sobre|siguiendo|sigue|por|segun|a partir de|desde|de|revis\w+|verific\w+|comprueb\w+|check|review|with|using|along|following|on|from|com|usando|seguindo|avec|en suivant|sur|suivant) "
            r"(?:(?:la|el|los|las|mi|mis|the|my|a|o|os|minha|meu|meus|le|les|ma|mon|mes) )?")
    word = r"(?:(?:capa|layer|camada|couche|linea|line|linha|ligne|trazo|puntos|points|pontos|eje|mde|mdt|dem|raster|modelo de elevacion) (?:de (?:la capa )?|called |llamad[ao] )?)"
    for layer in _named(n, _layers(context, "raster", "line", "point")):
        name = re.escape(normalize(layer["name"]))
        need = word if layer["kind"] != "raster" else word + "?"
        rx = lead + "%s(?:%s)*«?\"?%s»?\"?" % (need, word, name)
        quoted = lead + "«%s»" % name
        for r in (rx, quoted):
            if re.search(r, n):
                out["dem" if layer["kind"] == "raster" else "line"] = layer["id"]
                n = re.sub(r, MARK, n)
                break
    if "line" not in out and re.search(lead + r"(?:linea|trazo|line|linha|ligne)(?: que (?:dibuje|trace|hice)| i drew)?\b", n):
        lines = _layers(context, "line")
        if len(lines) == 1:
            out["line"] = lines[0]["id"]
        else:
            out["which"] = [l["name"] for l in lines]
    return n


_TAIL = re.compile(r"\s*(?:\||[;:?!]|\.(?:\s|$)|,? \b(?:por favor|please|s'il (?:te|vous) plait|con todo|con (?:las|sus|la|los)|segun|cumpliendo|que cumpla|respetando|conforme|with all|"
                   r"according|following|que sea|y (?:que|dame|dime|revisa|haz|pon|muestra|abre|dibuja)|and (?:give|show|check)|para que|usando|en (?:color )?(?:rojo|azul|verde|negro|amarillo|naranja|morado)|go$|pass$|con norma\w*|de acuerdo)\b).*$")


def _clean(raw, text):
    raw = _TAIL.sub("", raw).strip(" ,.|")
    raw = re.sub(r"^(?:rural|vecinal|de terraceria) ", "", raw)
    raw = re.sub(r"^(?:el|la|los|las) (?=(?:capa|punto|pueblo|ciudad|municipio|ejido|puerto|estacion|localidad)\b)", "", raw)
    raw = re.sub(r"^(?:(?:capa|punto|pueblo|ciudad(?! (?:de mexico|victoria|\w+$))|municipio|localidad|town|city|layer) (?:de |of )?)", "", raw)
    if not raw or len(raw.split()) > 9:
        return ""
    said = _original(text, raw)
    m = re.match(r"(.+?),? (?:en|in|em) (?:el estado de )?(.+)$", said)         # «Jaumave en Tamaulipas»
    if m and marco.states_in(normalize(m[2])):
        said = "%s, %s" % (m[1].strip(" ,"), m[2])
    return said


def _split_places(raw, text):
    out = []
    for piece in re.split(r"\s*,\s*|\s+(?:y|and|e|et|luego|then|depois|puis)\s+(?:por |through |by |par )?", raw):
        if not piece:
            continue
        if out and marco.states_in(piece) and normalize(marco.state([c for c in marco.states_in(piece)][-1])["short"]) in (piece, piece.replace("estado de ", "")):
            out[-1] += ", " + _clean(piece, text)
        elif _clean(piece, text):
            out.append(_clean(piece, text))
    return out


def _coords(n):
    return re.findall(r"-?\d{1,3}\.\d+ ?[,; ] ?-?\d{1,3}\.\d+", n)


def _ends(text, n):
    """{start, end, via} de la frase ya sin opciones."""
    out = {}
    pairs = _coords(n)
    if len(pairs) >= 2:
        out = {"start": pairs[0], "end": pairs[1]}
        if len(pairs) > 2:
            out["via"] = pairs[2:]
        return out
    for stop in ("desde|from|hasta", "de|desde|from|hasta"):         # «por Sola de Vega» y «pasando por Tula de Jaumave a Ocampo»
        m = re.search(r"(?:^|[ ,|])(?:%s) (?P<v>.+?)(?=$|\||;|\.(?:\s|$)|,? (?:%s) )" % (_THROUGH, stop), n)
        via = _split_places(_TAIL.sub("", m["v"]), text) if m else []
        if via:
            left = _ends(text, n[:m.start()] + MARK + n[m.end():])
            if left or stop.startswith("de|"):
                return {**left, "via": via}
    n = re.sub(r"(?:\s*\|\s*)+", MARK, n)
    for rx in (r"(?:^|[ ,|])(?:entre|between) (?P<a>[^|]+?),? (?:y|and|e|et|&) (?P<b>[^|]+)",
               r"(?:^|[ ,|])(?:que |to |pour |para )?(?:una?|unir|conect\w*|comuni\w*|enlac\w*|liga\w*|ligue|connect\w*|link\w*|joining|join|relian?t?|relier) (?!carretera|via|autopista)(?P<a>[^|]+?),? "
               r"(?:con|y|a|to|with|and|com|e|avec|et) (?P<b>[^|]+)",
               r"(?:^|[ ,|])(?:de|desde|del|from|depuis|da|do) (?P<a>[^|]+?),? (?:a|al|hasta|hacia|to|ate|jusqu'a|jusqu'au|au|para) (?P<b>[^|]+)"):
        for m in re.finditer(rx, n):
            a, b = _clean(m["a"], text), _clean(m["b"], text)
            if a and b and not re.match(r"(?:las?|los|normas?|carga|acuerdo)$", normalize(a)):
                out.update(start=a, end=b)
                return out
    return out


def _kind_of(m):
    return "ferrocarril" if m["rail"] else "carretera"


def _message(args, names):
    what = "una vía férrea" if args["kind"] == "ferrocarril" else "una carretera tipo %s" % args.get("type", "C")
    if args.get("line"):
        first = "Trazo %s siguiendo «%s». " % (what, names.get(args["line"], args["line"]))
    else:
        first = "Trazo %s de %s a %s. " % (what, args["start"], args["end"])
    return first + "Bajo el terreno si hace falta, busco la mejor ruta y la reviso contra las normas. Es un anteproyecto y se puede deshacer."


def _names(context):
    return {l["id"]: l["name"] for l in _layers(context)}


def _follow_up(text, n, context):
    """«ahora a 60 km/h», «lo mismo evitando la capa X», «ahora como vía férrea», «repite el trazo»."""
    if not N.LAST or not _AGAIN.search(n) or _OTHER.search(n):
        return None
    args = dict(N.LAST)
    m = re.search(r"\b(?:%s)\b" % _KIND, n)
    kind = _kind_of(m) if m else args["kind"]
    layers, rest = _said_layers(n, context)
    options, rest = _options(rest, kind)
    ends = _ends(text, rest)
    if kind != args["kind"]:
        for k in ("type", "speed", "lanes", "tracks", "max_grade"):
            args.pop(k, None)
    elif options.get("type") and options["type"] != args.get("type"):
        args.pop("speed", None) if "speed" not in options else None
        args.pop("lanes", None)
    elif not (options or layers.get("avoid") or layers.get("line") or layers.get("dem") or ends) and \
            not re.search(r"\b(?:trazo|trazado|alignment|route|tracado|trace)\b", n):
        return None
    layers.pop("which", None)
    if "start" in ends:
        args.pop("line", None)
        args.pop("via", None)
    if layers.get("line"):
        for k in ("start", "end", "via"):
            args.pop(k, None)
    args.update(kind=kind, **options, **layers, **ends)
    args.pop("title", None)
    return _plan("Repito el trazo con ese cambio. " + _message(args, _names(context)), [{"tool": "design_route", "args": args}])


def _args(text, n, m, kind, context):
    """(argumentos, lo que falta aclarar, resto de la frase) de lo que se pide trazar."""
    layers, rest = _said_layers(n[:m.start(1 if m["rail"] else 2)] + MARK + n[m.end():], context)
    options, rest = _options(rest, kind)
    # «autopista», «camino rural», «ferrocarril de carga»: lo dice el propio nombre
    near = m[0] + re.match(r"(?: \w+)?(?: \w+)?", n[m.end():])[0]
    options.update({k: v for k, v in _options(near, kind)[0].items() if k not in options})
    which = layers.pop("which", None)
    ends = {} if layers.get("line") else _ends(text, _AFTER.sub(" ", rest))
    return {"kind": kind, **options, **layers, **ends}, which


# «una carretera y una vía férrea de A a B»: las dos, una tras otra.
_ALSO = re.compile(r"^,? (?:y|and|e|et|mas|o|or) (?:tambien |also )?(?:(?:una?|la|el|an?|the|uma?|une?) )?(?:%s)\b" % _KIND)
_AFTER = re.compile(r"\b(?:para|for|pour) (?=\|)")


def route_intent(text, n, context=None):
    n = re.sub(r"\s+", " ", n.replace("¿", "").replace("¡", "").replace("’", "'")).strip(" ?!")
    new = _NEW.search(n)
    loose = None if new or _NOT.search(n) or _OTHER.search(n) else _WANT.search(n) or _BARE.search(n) or _REVIEW.search(n)
    ask = re.search(r"\b(?:%s)\b" % _KIND, n)
    m = new or loose
    found = None
    if m:
        kind = _kind_of(m)
        found, which = _args(text, n, m, kind, context)
        if found.get("line") or found.get("start") and found.get("end"):
            kinds, also = [found], _ALSO.search(n[m.end():])
            if also and _kind_of(also) != kind:
                rest = n[:m.end()] + n[m.end() + also.end():]
                found, _w = _args(text, rest, m, kind, context)
                other, _w = _args(text, rest, m, _kind_of(also), context)
                kinds = [found, other]
            names = _names(context)
            return _plan(" ".join([_message(a, names) for a in kinds[:1]] + ["Después trazo la otra para que las compares."] * (len(kinds) - 1)),
                         [{"tool": "design_route", "args": a} for a in kinds])
    if ask and _STANDARD.search(n) and _QUESTION.search(n) and not _OTHER.search(n):
        args, rest = _options(n, _kind_of(ask))  # sin «tipo B»: no es la capa «tipo de suelo»
        if _named(rest, _layers(context)):
            return None
        return _plan("Te muestro los valores que se usan y de qué documento sale cada uno.",
                     [{"tool": "route_standards", "args": {"kind": _kind_of(ask), **args}}])
    if not new:
        return _follow_up(text, n, context)
    word = new["road"] or ""
    if word.endswith("s") or _named(n, _layers(context, "line")) or _OTHER.search(n) or re.search(r"\b(?:perfil|osm|openstreetmap)\b", n):
        return None                                           # «dibuja las carreteras»: las que ya existen
    if which:
        return _ask("¿Cuál es tu línea? Dímelo así: «con la línea de la capa %s»." % which[0])
    return _ask("¿De dónde a dónde va el trazo? Por ejemplo «de Ciudad Victoria a Jaumave, Tamaulipas». También puedo seguir una línea "
                "que hayas dibujado: dime el nombre de su capa.")


def to_spanish_phrase(text, context=None):
    """en/pt/fr → la misma petición como la escriben las reglas."""
    n = normalize(text)
    found = route_intent(text, n, context)
    if not found:
        return None
    kind, data = found
    if kind != "plan":
        return "traza una via ferrea" if re.search(_RAIL, n) else "traza una carretera"
    step = data["steps"][0]
    a, names = step["args"], _names(context)
    rail = a["kind"] == "ferrocarril"
    out = "que pide la norma para una " if step["tool"] == "route_standards" else "traza una "
    out += "via ferrea" if rail else "carretera"
    if len(data["steps"]) > 1:
        out += " y una " + ("carretera" if rail else "via ferrea")
    if a.get("type"):
        out += (" mixta" if a["type"] == "mixta" else " de " + a["type"]) if rail else " tipo " + a["type"]
    if a.get("lanes"):
        out += " de %d carriles" % a["lanes"]
    if a.get("tracks"):
        out += " de doble via" if a["tracks"] == 2 else " de via unica"
    if a.get("line"):
        out += " con la linea «%s»" % names.get(a["line"], a["line"])
    elif a.get("start"):
        out += " de %s a %s" % (a["start"], a["end"])
        if a.get("via"):
            out += " pasando por " + ", ".join(a["via"])
    if a.get("speed"):
        out += " a %d km/h" % a["speed"]
    if a.get("max_grade"):
        out += " con pendiente maxima de %g %%" % a["max_grade"]
    if a.get("terrain"):
        out += " en terreno " + a["terrain"]
    if a.get("dem"):
        out += " con el MDE «%s»" % names.get(a["dem"], a["dem"])
    if a.get("avoid"):
        out += " evitando la capa «%s»" % names.get(a["avoid"], a["avoid"])
    return out
