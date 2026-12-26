"""«¿Dónde conviene poner una clínica en Reynosa?» → site_study; «prioriza sitios» sin lugar → el asistente con capas propias."""
import re

from ..core import marco
from ..core import site_study as S
from ..core.text import normalize
from .course_layers import _ask, _fields, _layers, _named, _plan

_DIALOG = re.compile(
    r"\b(?:compara(?:r)? escenarios|analiza(?:r)? la sensibilidad|cambio los pesos) "
    r"(?:de|para|en) (?:(?:los|las|mis) )?(?:sitios|ubicaciones|emplazamientos)\b|"
    r"\b(?:compare site scenarios|comparar cenarios de locais|comparer les scenarios de sites)\b|"
    r"\b(?:prioriz(?:a|ar)|compara|evalua|ordena|rank|prioritize|priorize|classer) "
    r"(?:(?:los|las|mis|os|les|the) )?(?:sitios|ubicaciones|emplazamientos|sites|locais)\b|"
    r"\bmejores? (?:sitios|zonas|ubicaciones|lugares) para (?:construir|instalar|ubicar|poner)\b")
_WHERE = re.compile(
    # español
    r"\bdonde (?:\w+ ){0,3}?(?:conviene|convendria|necesita\w*|falta\w*|hacen? falta|pong[oa]\w*|pon(?:er|dria\w*|emos)|construi\w*|"
    r"abri\w*|ubic\w*|instal\w*|coloc\w*|deberia\w*|urge\w*)\b|"
    r"\b(?:mejor(?:es)?|buen(?:os|as|a)?) (?:\d{1,2} )?(?:sitios?|lugar(?:es)?|zonas?|ubicacion(?:es)?|colonias?|terrenos?|puntos?|partes?) para\b|"
    r"\b(?:busca\w*|encuentra\w*|elige\w*|escoge\w*|propon\w*|recomienda\w*|sugiere\w*|necesito|quiero) (?:un |una |el |la )?"
    r"(?:mejor |buen |buena )?(?:sitio|lugar|zona|ubicacion|terreno|punto)s? para\b|"
    r"\bestudio de (?:ubicacion|localizacion|sitios?|emplazamiento)\b|\b(?:alternativas|opciones) (?:\w+ ){0,3}?para\b|"
    # inglés
    r"\bwhere (?:\w+ ){0,3}?(?:should|would|could|can|to|is|are|do) (?:\w+ ){0,3}?(?:put|build|open|place|locate|install|need(?:ed)?|missing|lacking)\b|"
    r"\bwhere (?:is|are) (?:\w+ ){1,4}?(?:needed|missing|lacking)\b|"
    r"\bbest (?:\d{1,2} )?(?:places?|sites?|locations?|areas?|zones?|spots?) (?:for|to)\b|\b(?:find|suggest|pick) (?:a |the )?(?:good |best )?"
    r"(?:place|site|location|spot)s? (?:for|to)\b|\brank sites for\b|"
    # portugués
    r"\bonde (?:\w+ ){0,3}?(?:conve\w*|coloc\w*|constru\w*|abri\w*|instal\w*|falta\w*|precisa\w*|dev\w*)\b|"
    r"\bmelhor(?:es)? (?:\d{1,2} )?(?:loca(?:l|is)|lugar(?:es)?|areas?|zonas?|pontos?) para\b|"
    # francés
    r"\bou (?:\w+ |[\w-]+ ){0,3}?(?:faut|faudrait|mettre|construire|installer|ouvrir|implanter|manque\w*|devra\w*)\b|"
    r"\bmeilleure?s? (?:endroits?|sites?|lieux?|zones?|emplacements?) pour\b")
_NOT = re.compile(r"\bparques? (?:solar|eolic|industrial|nacional|tecnologic|de diversiones)\w*|\bbancos? de (?:materiales?|nivel\w*|datos|arena|"
                  r"tierra|piedra)|\bmercado (?:laboral|inmobiliario)|\b(?:solar|wind|industrial|national) parks?\b|\bparcs? (?:solaire|eolien|national)")
_AGAIN = re.compile(r"^(?:y )?(?:ahora|lo mismo|igual|repite\w*|rehaz\w*|haz(?:lo|me)? (?:lo mismo|otra vez)|y si|now|same|agora|o mesmo|maintenant|"
                    r"la meme chose|et si)\b|\b(?:estudio|study|estudo|etude)\b")
_CUT = re.compile(r"\s*(?:[.;:?!]|,? ?\d|,? \b(?:con|with|com|avec|usando|using|utilisant|evita\w*|evitando|avoid\w*|evite\w*|en evitant|sin contar|"
                  r"excluye\w*|excluyendo|excluding|fuera de|a menos de|within|dame|dime|give|y (?:que|dame|dime|evita|no)|considera\w*|tomando|"
                  r"pero|but|mas|mais|para que|radio|pesos?|por favor|please|que|donde|segun|cerca|lejos)\b).*$")
_AVOID = r"evit\w*|avoid\w*|exclu\w*|sin contar|fuera de|outside|fora d[aeo]s?|hors d\w*|sauf|except\w*|no (?:en|dentro)"
_CRITERIA = ((r"poblacion|gente|personas|habitantes|demanda|people|population|demand|populacao|pessoas|gens|population|demande", 0),
             (r"lejania|lejos|distancia|falta de servicio|servicios?|cobertura|distance|far|service|coverage|distancia ao servico|servico|"
              r"eloignement|loin", 1),
             (r"vias?|vialidad(?:es)?|calles?|carreteras?|acceso|roads?|access|streets?|estradas?|acesso|routes?|acces|rues?", 2))


def _original(text, wanted):
    """El trozo de `text` (con sus acentos y mayúsculas) que corresponde a `wanted`, ya normalizado."""
    words = re.findall(r"\S+", text)
    plain = [normalize(w).strip(".,;:¿?¡!«»\"'") for w in words]
    target = [w.strip(".,;:«»\"'") for w in wanted.split()]
    for i in range(len(plain) - len(target) + 1):
        if plain[i:i + len(target)] == target:
            return " ".join(words[i:i + len(target)]).strip(" .,;:¿?¡!«»\"'")
    return wanted


def _place(text, rest):
    """({place, state}, resto) del «en Reynosa, Tamaulipas» que sigue al servicio. rest ya normalizado."""
    m = re.search(r"(?:^|[\s,])(?:en|in|em|dans|a|pour|para|de|del|of|for)\s+(?:(?:el|la|los|the|o|le) )?(?:municipio |(?:ciudad(?! de mexico)|municipio|alcaldia|"
                  r"city|municipality|cidade|ville) (?:de |of ))?(?=\w)(.+)$", rest)
    if not m:
        return {}
    raw = _CUT.sub("", m.group(1)).strip(" ,.")
    raw = re.sub(r"\s*\((.+?)\)\s*$", r", \1", raw)
    raw = re.sub(r"^(?:mi|my|minha|ma) (?:ciudad|municipio|colonia|zona|city|town|cidade|ville)$", "", raw)
    if not raw or len(raw.split()) > 9 or re.match(r"(?:capa|layer|camada|couche|este|esta|this|mi|la vista|aqui|mas de|menos de|cerca|lejos|dentro|fuera|\d)\b", raw):
        return {}
    if "," in raw:
        name, state = (p.strip() for p in raw.split(",", 1))
        state = state.split(",")[0].strip()
        if marco.states_in(state) or marco.plain(state) in ("mexico", "edomex"):
            return {"place": _original(text, name), "state": _original(text, state)}
        return {"place": _original(text, name)}
    cves = [c for c in marco.states_in(raw) if c != "00"]
    if cves:
        info = marco.state(cves[-1])
        for syn in sorted((s for k, _n, _s, syns in marco.STATES if k == cves[-1] for s in syns), key=len, reverse=True):
            cut = re.sub(r"\s*(?:\b(?:de|en|del|in|of|em)\s+)?(?:estado de )?\b%s$" % re.escape(syn), "", raw)
            if cut != raw and cut.strip():
                return {"place": _original(text, cut.strip()), "state": info["short"]}
        if raw in [marco.plain(info["short"]), marco.plain(info["name"])] or raw in [
                s for k, _n, _s, syns in marco.STATES if k == cves[-1] for s in syns]:
            return {"only_state": info["short"], "cve": cves[-1]}
    return {"place": _original(text, raw)}


# Municipios que se llaman igual que su estado: «en Puebla» es la ciudad.
_SAME = {"01", "04", "06", "08", "10", "11", "20", "21", "22", "24", "29", "32"}


def _population_field(names):
    return next((f for f in names if re.fullmatch(r"(?i)(?:pobtot|pob_?total|poblacion(?:_?total)?|habitantes|pob|pop(?:ulation)?|"
                                                  r"pop_?tot(?:al)?|populacao|poptotal|tot_?pop)", normalize(f))), None)


def _own_layers(n, context):
    """Capas del proyecto que la frase pide usar. Sólo si dice «capa» (o «mis»): «escuela» no debe tomar la capa Escuelas."""
    if not re.search(r"\b(?:capas?|layers?|camadas?|couches?|mis?|my|minhas?|meus?|mes)\b|«", n):
        return {}, None
    out = {}

    def said(kind):
        """Nombradas como capa: «la capa X», «mis X», «X». Que la frase traiga la palabra «escuela» no nombra la capa Escuelas."""
        return [l for l in _named(n, _layers(context, kind)) if re.search(
            r"(?:\b(?:capas?|layers?|camadas?|couches?|mis?|my|minhas?|meus?|mes) (?:de )?(?:las? |los? )?|«)%s\b" % re.escape(normalize(l["name"])), n)]
    for layer in said("polygon"):
        name = re.escape(normalize(layer["name"]))
        if re.search(r"\b(?:%s)\b[^.;]{0,40}?%s" % (_AVOID, name), n):
            out["exclude"] = layer["id"]
        elif "population" not in out:
            asked = re.search(r"%s»?\s*,? (?:con |y |with |and |com |e |avec |et )?(?:el |the |o |le )?(?:campo|field|champ) «?([\w-]+)" % name, n)
            fields = _fields(context, layer["id"])
            got = next((f for f in fields if asked and normalize(f) == asked.group(1)), None) or _population_field(fields)
            if not got:
                return out, layer
            out.update(population=layer["id"], field=got)
    for layer in said("point"):
        name = re.escape(normalize(layer["name"]))
        if re.search(r"\b(?:alternativ\w*|candidat\w*|sitios?|terrenos?|predios?|opcion\w*|compar\w*|prioriz\w*|options?|sites?|alternatives?|locais)"
                     r"\b[^.;]{0,30}?%s" % name, n) and "sites" not in out:
            out["sites"] = layer["id"]
        elif "services" not in out:
            out["services"] = layer["id"]
    roads = said("line")
    if roads:
        out["roads"] = roads[0]["id"]
    return out, None


def _options(n):
    """Pesos, radio y cuántas zonas."""
    out = {}
    m = re.search(r"\b(?:radio|a menos de|radius|within|raio|rayon|a menos|moins de)\b\D{0,12}?(\d+(?:[.,]\d+)?)\s*(km|kilomet\w*|quilomet\w*|m|metros?|metres?|meters?)\b", n)
    if m:
        out["radius_m"] = float(m[1].replace(",", ".")) * (1000 if m[2][0] in "kq" else 1)
    m = re.search(r"\b(?:las? |los |the |as |os |les )?(\d{1,2}|dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez) (?:mejores|zonas|sitios|lugares|"
                  r"best|places|sites|zones|areas|melhores|locais|endroits|meilleur\w*|opciones)\b", n)
    if m:
        words = ("cero", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez")
        out["count"] = int(m[1]) if m[1].isdigit() else words.index(m[1])
    given = {}
    said = re.search(r"%|\bpesos?\b|\bweights?\b|\bpoids\b|por ciento|percent", n)
    for rx, i in _CRITERIA if said else ():
        m = re.search(r"\b(\d{1,3}) ?(?:%%|por ciento|percent|pour cent)? ?(?:(?:a|de|para|en|for|to|on|pour|of) )?(?:(?:la|las|el|los|the|a|o|as) )?(?:%s)\b" % rx, n)
        if m and i not in given and int(m[1]) <= 100:
            given[i] = int(m[1])
    m = re.search(r"\b(?:pesos?|weights?|poids) (?:de |of )?(\d{1,3})\D{1,5}(\d{1,3})\D{1,7}(\d{1,3})\b", n)
    if m:
        given = {i: int(v) for i, v in enumerate(m.groups())}
    if given and sum(given.values()) <= 100:
        rest = [i for i in range(3) if i not in given]
        left, base = 100 - sum(given.values()), sum(S.WEIGHTS[i] for i in rest) or 1
        vals = [given.get(i, left * S.WEIGHTS[i] / float(base)) for i in range(3)]
        if sum(vals) > 0:
            out["weights"] = S.weights_from(vals)
    if "weights" not in out:
        for rx, i in _CRITERIA:
            if re.search(r"\b(?:mas (?:peso|importancia|importante|prioridad)|(?:importa|cuenta|pesa) mas|que (?:importe|pese|cuente) mas|more (?:weight|"
                         r"importan\w*)|matters? more|mais (?:peso|importan\w*)|plus (?:de poids|d'importance|importan\w*))\b"
                         r"[^.;]{0,25}?\b(?:%s)\b" % rx, n):
                out["stress"] = i
                break
    return out


def _finish(args, options):
    args = dict(args)
    up = options.pop("stress", None)
    args.update(options)
    if up is not None:
        args["weights"] = S.stress(args.get("weights") or list(S.WEIGHTS), up)
    return args


def _message(args):
    label = S.SERVICES[args["service"]][0]
    if args.get("population"):
        first = "Estudio dónde conviene poner %s con tu capa de población. " % label
    else:
        first = "Estudio dónde conviene poner %s en %s. " % (label, args["place"])
    missing = []
    if not args.get("population"):
        missing.append("la población por zona del Censo de INEGI")
    if not args.get("services"):
        missing.append("los servicios que ya existen")
    if not args.get("roads") and (args.get("weights") or S.WEIGHTS)[2]:
        missing.append("las vías principales")
    return first + ("Yo consigo lo que falta: %s. " % ", ".join(missing) if missing else "") + \
        "No cambio tus capas y el resultado se puede deshacer."


def study_intent(text, n, context=None):
    n = n.replace("¿", "").replace("¡", "").strip()
    if _NOT.search(n):
        return None
    where = _WHERE.search(n)
    ranked = _DIALOG.search(n)
    if S.LAST and not where and not ranked:
        found = _follow_up(text, n, context)
        if found:
            return found
    if not where and not ranked:
        return None
    hit = S.service_match(n[(where or ranked).start():])
    if not hit:
        return None
    key, _start, end = hit
    offset = (where or ranked).start()
    layers, doubt = _own_layers(n, context)
    if doubt:
        return _ask("¿Qué campo de «%s» tiene la población? Dímelo así: «con la capa %s, campo …»." % (doubt["name"], doubt["name"]))
    args = {"service": key, **layers}
    if not layers.get("population"):
        found = _place(text, n[offset + end:]) or _place(text, _before(n[:offset + hit[1]]))
        if found.get("only_state"):
            if found["cve"] not in _SAME:
                if ranked and not where:
                    return None
                return _ask("¿En qué municipio de %s? Lo estudio ciudad por ciudad." % found["only_state"])
            found = {"place": found["only_state"], "state": found["only_state"]}
        if not found.get("place"):
            if ranked and not where:
                return None                     # «prioriza sitios para una clínica»: el asistente con capas propias
            if re.search(r"\bcapas?\b|\blayers?\b", n) and layers:
                return None
            return _ask("¿En qué municipio? Por ejemplo «Reynosa, Tamaulipas». En otro país, dime qué capa de polígonos tiene la población.")
        args.update(found)
    args = _finish(args, _options(n))
    return _plan(_message(args), [{"tool": "site_study", "args": args}])


def _before(head):
    """«en Reynosa, ¿dónde conviene una clínica?»: el lugar va antes."""
    m = re.match(r"^((?:en|in|em|dans|a) [^?]+?),? *(?:donde|where|onde|ou|cual\w*|which|qual|que)\b", head)
    return m.group(1) if m else ""


_LEAD = re.compile(r"^(?:(?:y|and|e|et) )?(?:ahora|lo mismo|igual|y si|now|the same|same|agora|o mesmo|maintenant|la meme chose|et si|repite\w*|rehaz\w*|"
                   r"haz(?:lo|me)?|do|make|faz|faca|fais|estudio|el|the|o|l'|study|estudo|etude|pero|but|mas|mais|es|fuera|otra vez|de nuevo|again)\b[ ,]*")
_OTHER = re.compile(r"\b(?:pint\w*|color\w*|buffer|bufer|export\w*|mapa?s?|layout|pdf|etiquet\w*|label\w*|zoom|acerc\w*|abr[ei]\w*|descarg\w*|baja\w*|"
                    r"download|quit\w*|borra\w*|elimin\w*|filtr\w*|selecc?ion\w*|cuant[ao]s|gif|video|dashboard|atlas|gu[ae]rd\w*|curvas|carta)\b")


def _follow_up(text, n, context):
    """«ahora con más peso a la población», «lo mismo en Matamoros», «¿y si es para una primaria?»: el último estudio con ese cambio."""
    if not _AGAIN.search(n) or _OTHER.search(n):
        return None
    rest, before = n, None
    while rest != before:
        before, rest = rest, _LEAD.sub("", rest)
    args = dict(S.LAST)
    layers, _doubt = _own_layers(n, context)
    options, new = _options(n), {}
    hit = S.service_match(rest)
    if hit and hit[1] <= 12 and re.match(r"(?:(?:para|con|for|with|pour|avec|com|pra) )?(?:un[aeo]?|an?|l[ao]s?|uma?)? ?$", rest[:hit[1]]):
        if hit[0] != args.get("service"):
            new["service"] = hit[0]
        rest = rest[hit[2]:].strip(" ,")
    if re.match(r"(?:en|in|em|a|dans) (?!capa|layer|la capa|otr[oa]\b)\w", rest) and not args.get("population"):
        found = _place(text, rest)
        if found.get("only_state") and found["cve"] in _SAME:
            found = {"place": found["only_state"], "state": found["only_state"]}
        if found.get("place"):
            args.pop("state", None)
            new.update(found)
    if not (options or new or set(layers) & {"exclude", "sites", "services", "roads"}):
        return None
    args = _finish({**args, **layers, **new}, options)
    return _plan("Repito el estudio con ese cambio. " + _message(args), [{"tool": "site_study", "args": args}])


def site_intent(text, n, context=None):
    found = study_intent(text, n, context)
    if found:
        return found
    if _DIALOG.search(n) and not _NOT.search(n):
        return _plan("Abro la evaluación de sitios. Elige puntos y criterios. Revisaremos las distancias "
                     "y las exclusiones antes de crear un mapa.", [{"tool": "open_site_planner", "args": {}}])
    return None


def to_spanish_phrase(text, context=None):
    """en/pt/fr → la misma petición como la escriben las reglas, con todo lo que pidió la frase."""
    n = normalize(text).replace("’", "'")
    found = site_intent(text, n, context)
    if not found:
        return None
    kind, data = found
    if kind != "plan":
        hit = S.service_match(n)
        return "donde conviene poner %s" % S.SERVICES[hit[0]][0] if hit else None
    step = data["steps"][0]
    if step["tool"] == "open_site_planner":
        return "compara escenarios de sitios" if re.search(r"scenario|cenario", n) else "prioriza sitios"
    a = step["args"]
    names = {l["id"]: l["name"] for k in ("polygon", "point", "line") for l in _layers(context, k)}
    out = "donde conviene poner %s" % S.SERVICES[a["service"]][0]
    if a.get("place") and not a.get("population"):
        out += " en %s" % a["place"] + (", %s" % a["state"] if a.get("state") else "")
    if a.get("population"):
        out += ", con la poblacion de la capa «%s» campo %s" % (names.get(a["population"], a["population"]), a["field"])
    if a.get("sites"):
        out += ", con las alternativas de la capa «%s»" % names.get(a["sites"], a["sites"])
    if a.get("services"):
        out += ", con los servicios de la capa «%s»" % names.get(a["services"], a["services"])
    if a.get("roads"):
        out += ", con las vias de la capa «%s»" % names.get(a["roads"], a["roads"])
    if a.get("exclude"):
        out += ", evita la capa «%s»" % names.get(a["exclude"], a["exclude"])
    if a.get("weights"):
        out += ", con pesos %d, %d, %d" % tuple(a["weights"])
    if a.get("radius_m"):
        out += ", con radio de %g m" % a["radius_m"]
    if a.get("count"):
        out += ", dame %d zonas" % a["count"]
    return out
