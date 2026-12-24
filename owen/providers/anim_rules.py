"""Mapas que cambian en el tiempo (2.55.0): «haz un GIF de los incendios por mes», «video de cómo creció la población»,
«anima la capa huracanes», «quiero ver cómo ha cambiado el NDVI con el tiempo», «ahora más lento y en video».

Entiende es/en/pt/fr. No necesita saber qué capa tiene fechas: `make_time_animation` lo averigua. Si la persona nombra algo
que no está en el proyecto, el nombre pasa tal cual para que la herramienta lo diga en vez de animar otra cosa. Los sismos se
bajan antes si no están cargados."""

import re

from ..core import gis_knowledge as gk
from ..core import timeline as T
from ..core.text import normalize

_STRONG, _SOFT = T.STRONG, T.SOFT
_SHOW = re.compile(r"\b(?:como|how|comment|ver|vea\w*|muestr\w*|mostr\w*|mapa\w*|haz\w*|hace\w*|crea\w*|genera\w*|quiero|visualiz\w*|represent\w*|show|see|"
                   r"map|make|create|want|mostr\w*|voir|montr\w*|carte|fais|quero|faca|faz)\b")
_NOT = re.compile(
    r"\b(?:que es|what is|o que e|qu'?est[- ]ce que|video ?tutorial\w*|tutorial\w*|youtube|tarjeta de video|dron|drone|"
    r"camara|camera|controlador temporal|temporal controller|graficas?|graficos?|charts?|perfil|tendencia|trend|"
    r"desactiva\w*|apaga\w*|elimina\w*|borra\w*|abre|reproduce|inserta\w*|busca\w*)\b|"
    r"\b(?:carga\w*|abr[eir]\w*|convierte|corta|edita|agrega|anade|load|open|import\w*)\s+(?:el|la|un|una|este|esta|mi|the|a|this)?\s*"
    r"(?:gif|video|animacion|animation)\b")
_ASK = re.compile(r"\b(?:que|which|what|quais|quelles?|quels?)\s+(?:de\s+)?(?:capas?|layers?|camadas?|couches?|datos|data|dados|donnees|"
                  r"puedo|podemos|se puede\w*|can|posso|puis|peut)\b.*\b(?:anim\w+|gifs?|videos?)\b|"
                  r"\b(?:cuales|algun[ao]?s?|any)\b.*\b(?:capas?|layers?)\b.*\b(?:anim\w+|gifs?|videos?)\b|"
                  r"^\W*(?:puedes|sabes|se puede|can you|do you know how to|voce pode|voce sabe|peux[- ]tu|sais[- ]tu)\b"
                  r"(?!.*\b(?:de|del|of|with|con|from|da|do|des|du)\b)")
_AGAIN = re.compile(r"^\W*(?:ahora|y ahora|hazl[oa]|ponl[oa]|repitel[oa]|repite|rehazl[oa]|lo mismo|l[oa] quiero|dejal[oa]|pasal[oa]|"
                    r"cambial[oa]|que (?:dure|vaya)|mas (?:lento|rapido|despacio)|pero|otra vez|now|make it|do it|same|slower|faster|again|"
                    r"agora|faca-?o|mais (?:lento|devagar|rapido)|maintenant|refais\w*|plus (?:lent|vite|rapide)\w*)\b")
_GENERIC = re.compile(
    r"^(?:mis?|las?|los|el|un|una|este|esta|estos|estas|esto|eso|my|the|this|these|minhas?|meus?|mes|ma|mon|cette|ce|"
    r"capas?|layers?|camadas?|couches?|mapas?|maps?|cartes?|datos?|data|dados|donnees|tiempo|time|tempo|temps|evolucion|evolution|"
    r"evolucao|cambios?|changes?|mudancas?|activa|active|actual|current|visibles?|proyecto|project|projeto|projet|lo|que|algo|"
    r"todo|anos?|years?|ans|fechas?|dates?|datas?|series?|temporal\w*|animad\w*|como|how|ha|han|has|"
    r"have|en|de|del|con|y|a|o|se|of|in|with|and|al|largo|segundos?|seconds?|secondes?|\d+)$")

_FAST = re.compile(r"\b(?:rapid\w*|faster|fast|quick\w*|vite|veloz)\b")
_SLOW = re.compile(r"\b(?:lent\w*|despacio|slow\w*|devagar|lentement|pausad\w*)\b")
_SECONDS = re.compile(r"\b(\d+(?:[.,]\d+)?)\s*(?:segundos?|segs?|seconds?|secs?|secondes?|s)\b")
_MINUTE = re.compile(r"\b(?:de|dure|dura|of|lasting|um|un|one|una)\s+(?:1|un|one|um|une)?\s*(?:minuto|minute)\b")
_ALONE = re.compile(r"\b(?:sol[oa]s?|solamente|unicamente|only|just|apenas|somente|seulement|uniquement)\b.{0,30}\b(?:de cada|cada|each|every|chaque)\b|"
                    r"\b(?:sol[oa]s?|solamente|unicamente|only|just|apenas|somente|seulement|uniquement)\s+(?:l[oa]s?|el|those|the|os?|as?|"
                    r"ceux|celles|les)?\s*(?:que|de|del|of|from|do|da|cada|each|chaque)\b|\bsin acumular\w*|\bpor separado\b|"
                    r"\bque (?:desaparezca|se borre)\w*|\bsin que se (?:acumul|junt|sum|encim)\w*|\bwithout accumulat\w*|\bsem acumular\b|\bsans cumul\w*")
_ADDING = re.compile(r"\bacumul\w*|\bcumulativ\w*|\baccumulat\w*|\bcumul\w*|\bque se (?:vayan|van) (?:sumando|juntando|agregando)\b|"
                     r"\bsin borrar\w*")
_VIEW = re.compile(r"\b(?:vista actual|lo que (?:se ve|estoy viendo)|esta (?:zona|vista|area)|current view|this area|vue actuelle|"
                   r"vista atual)\b")
_SOURCE = re.compile(r"\b(?:fuente|source|fonte)\s*(?::|de los datos:?|es|is)?\s+(?P<s>[^,;.\n]{2,80})", re.I)
_TALL = re.compile(r"\b(?:vertical|shorts?|estado de whatsapp|portrait)\b")
_OUT = re.compile(r"((?:[A-Za-z]:[\\/]|/)[^\"'«»\n]+?\.(?:gif|mp4))\b", re.I)
_VALUE = re.compile(r"\b(?:con|por|segun|usando|pintad[oa] (?:por|con)|colorea\w* (?:por|con)|by|using|colou?red by|selon|par)\s+(?:el\s+|la\s+|the\s+|o\s+|a\s+|le\s+)?"
                    r"(?:campo|columna|variable|valor|field|column|value|coluna|champ|colonne)\s+(?:de\s+|of\s+)?[«\"']?(?P<f>\w+)", re.I)


def _format(n):
    video = bool(re.search(r"\b(?:videos?|video ?clips?|mp4|reels?|tiktok|shorts?|time[- ]?lapses?)\b", n))
    gif = bool(re.search(r"\bgif(?:t?s)?\b|\bgift\b", n))
    return "ambos" if video and gif else "mp4" if video else "gif" if gif else None


def _options(text, n):
    """Lo que pide la frase sobre la animación, sin importar de qué capa se trate."""
    from . import layout_rules as L
    from ..core.map_style import parse_screen, parse_style
    from .art_rules import style_in
    a = {}
    fmt = _format(n)
    if fmt:
        a["format"] = fmt
    m = re.search(r"\b%s\b" % L._SCREEN, n)
    if m:
        a["size"] = parse_screen(m.group("w"))[0]
    elif _TALL.search(n) or re.search(r"\b(?:reels?|tiktok)\b", n):
        a["size"] = "historia"
    elif re.search(r"\bcuadrad[oa]\b|\bsquare\b|\binstagram\b", n):
        a["size"] = "cuadrado"
    m = re.search(r"\b(?:%s)" % L._STYLE, n)
    if m:
        a["style"] = parse_style(next(g for g in m.groups() if g))
    elif style_in(n):
        a["style"] = style_in(n)
    elif re.search(r"\b(?:pastel(?:es)?|pasteis)\b", n):
        a["style"] = "pastel"
    title = L._title(text)
    if not title:                                             # sin comillas, al final: «y que se titule Se vacía el campo»
        m = re.search(r"\bse (?:titule|llame)\s+(?P<t>[^,;.\n«»\"]{3,90})\s*[.!]?$", text, re.I)
        title = m and m.group("t").strip()
    if title:
        a["title"] = title
    step = T.step_in(n)
    if step:
        a["step"] = T.step_text(step)
    m = _SECONDS.search(n)
    if m and not re.search(r"\b(?:cada|every|each|par)\s+%s" % re.escape(m.group(1)), n):
        a["seconds"] = float(m.group(1).replace(",", "."))
        a["seconds"] = int(a["seconds"]) if a["seconds"] == int(a["seconds"]) else a["seconds"]
    elif _MINUTE.search(n):
        a["seconds"] = 60
    elif _SLOW.search(n):
        a["speed"] = 0.5
    elif _FAST.search(n):
        a["speed"] = 2
    if _ALONE.search(n):
        a["mode"] = "periodo"
    elif _ADDING.search(n):
        a["mode"] = "acumulado"
    if _VIEW.search(n):
        a["extent"] = "vista"
    m = _SOURCE.search(text)
    if m:
        a["source"] = m.group("s").strip(" «»\"“”'")
    m = _OUT.search(text)
    if m:
        a["path"] = m.group(1)
        a.pop("format", None)
    return a


def _period(n):
    from ..core import ssn
    found = ssn.period_in(re.sub(r"\b(?:por|cada|by|per|every|par)\s+(?:\d+\s+)?(?:anos?|mes(?:es)?|years?|months?)\b", " ", n))
    return (found[0], found[1]) if found else None


def _groups(layers, context):
    """({nombre común: capas} de las series por fecha, {id: [campos]})."""
    names = {}
    for g in T.group_series([x["name"] for x in layers]):
        if g["stem"]:
            names[g["stem"]] = [n for _w, n in g["items"]]
    return names, gk.context_fields(context or "")


def _has_time(layer, fields):
    kinds = [(f, "fecha" if re.search(r"date|timestamp", t.lower()) else "entero" if gk.is_numeric_type(t) else "texto")
             for f, t in fields.get(layer["id"], [])]
    return any(T.field_score(f, k) > 1 for f, k in kinds) or bool(T.group_series([f for f, k in kinds if k == "entero"]))


def _subject(n):
    """De qué se trata, si la persona nombró algo: «gif de los incendios de 2019 a 2023» → «incendios»."""
    m = re.search(r"\b(?:de|del|of|da|do|dos|das|des|du|anima\w*|animate|anime[rz]?|como|how)\s+(?P<s>.+)$", n)
    if not m:
        return None
    s = re.split(r"\s*[,;.]|\s+(?:por|cada|by|per|every|desde|entre|from|between|para|for|pour|en|in|em|con|with|com|avec|que|estilo|"
                 r"style|a lo largo|over|through|year|month|titulad\w*|titled|ano|mes|(?:19|20)\d{2}|par|depuis|since|sin|sem|sans|"
                 r"solo|only|\d+ segundos)\b", " " + m.group("s"))[0]
    s = re.sub(r"\b%s\b" % T.CHANGE, " ", s)
    words = [w for w in re.findall(r"[\w-]+", s) if not _GENERIC.match(w) and not _STRONG.search(w)]
    out = " ".join(words)
    return out if len(out) >= 3 else None


def anim_intent(text, n, context=None):
    """("plan", …) con make_time_animation (o list_time_layers), o None."""
    n = n.replace("’", "'")
    if _NOT.search(n):
        return None
    strong = _STRONG.search(n)
    if T.LAST and _AGAIN.search(n):
        found = _follow_up(text, n, strong)
        if found:
            return found
    soft = not strong and _SOFT.search(n) and _SHOW.search(n)
    if not strong and not soft:
        return None
    if strong and _ASK.search(n):
        return "plan", {"message": "Reviso qué capas tienen fechas.", "steps": [{"tool": "list_time_layers", "args": {}}]}
    layers = gk.context_layers(context or "")
    series, fields = _groups(layers, context)
    args = _options(text, n)
    rest = n
    if args.get("title"):
        rest = rest.replace(normalize(args["title"]), " ")
    if args.get("source"):
        rest = rest.replace(normalize(args["source"]), " ")
    # ---- la capa
    spoken = re.sub(r"[_-]+", " ", rest)
    named = gk.mentioned_layers(rest, layers) if layers else []
    exact = [x for x in named if re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(normalize(x["name"])), rest)]
    common = [s for s in series if re.search(r"(?<![a-z0-9])%s(?![a-z0-9])" % re.escape(s), spoken)]
    dated = [x for x in exact if T.date_in_name(x["name"])]
    period_text = rest
    if len(dated) >= 2:
        args["layers"] = [x["name"] for x in dated]
        for x in dated:
            period_text = period_text.replace(normalize(x["name"]), " ")
    elif common and not (exact and not dated):
        args["layer"] = max(common, key=len)
    elif named:
        first = next((x for x in named if _has_time(x, fields)), named[0])
        args["layer"] = first["name"]
        period_text = period_text.replace(normalize(first["name"]), " ")
        _value(args, text, rest, first, fields.get(first["id"], []))
    quakes = re.search(r"\b(?:sismos?|sismicidad|temblores?|terremotos?|earthquakes?|quakes?|seismes?)\b", rest)
    have = [x for x in named if re.search(r"sism|temblor|terremot|quake|seism", normalize(x["name"]))]
    if soft:                                                  # sin la palabra GIF o video sólo vale con datos a la mano
        if not (args.get("layers") or common or (named and _has_time(first, fields)) or
                (not named and _by_variable(rest, layers, fields))):
            return None
    if quakes and not have:
        return _with_quakes(text, n, context, args)
    if not args.get("layer") and not args.get("layers"):
        # la variable de unas columnas por año: «video de la población» con POB_2010, POB_2020
        hit = _by_variable(rest, layers, fields)
        if hit:
            args["layer"], args["value"] = hit
        else:
            what = _subject(rest)
            if what:
                args["layer"] = what
    span = _period(period_text)
    if span and not args.get("layers"):
        args["start"], args["end"] = span
    kind = {"mp4": "el video", "ambos": "el GIF y el video"}.get(args.get("format"), "el GIF")
    msg = "Hago %s de cómo cambia en el tiempo." % kind
    if args.get("format") in ("mp4", "ambos"):
        msg += " Si tu computadora no tiene ffmpeg, lo bajo una sola vez."
    return "plan", {"message": msg, "steps": [{"tool": "make_time_animation", "args": args}]}


def _value(args, text, n, layer, fields):
    """Campo que se pinta o campo de fecha, si la frase lo dice."""
    m = _VALUE.search(text)
    names = {normalize(f): (f, t) for f, t in fields}
    word = normalize(m.group("f")) if m else None
    if word in names:
        f, t = names[word]
        kind = "fecha" if re.search(r"date|timestamp", t.lower()) else "entero"
        args["time_field" if kind == "fecha" or T.field_score(f, kind) > 1 else "value"] = f
        return
    stems = [g["stem"] for g in T.group_series([f for f, t in fields if gk.is_numeric_type(t)])]
    clean = n.replace(normalize(layer["name"]), " ")
    for s in stems:
        if s and (re.search(r"\b%s\b" % re.escape(s), clean) or _same_variable(s, clean)):
            args["value"] = s
            return
    if stems:
        return
    for key, (f, t) in names.items():
        if len(key) >= 3 and gk.is_numeric_type(t) and T.field_score(f, "entero") <= 1 and re.search(
                r"(?<![a-z0-9_])%s(?![a-z0-9_])" % re.escape(key), clean):
            args["value"] = f
            return


def _same_variable(stem, n):
    full = normalize(T.variable_name(stem))
    return len(full) >= 5 and full != stem and re.search(r"\b%s\b" % re.escape(full), n) is not None


def _by_variable(n, layers, fields):
    for x in layers:
        for g in T.group_series([f for f, t in fields.get(x["id"], []) if gk.is_numeric_type(t)]):
            s = g["stem"]
            if s and (re.search(r"\b%s\b" % re.escape(s), n) or _same_variable(s, n)):
                return x["name"], s
    return None


def _with_quakes(text, n, context, args):
    """Primero baja los sismos que pide la frase y luego los anima."""
    from .ssn_rules import ssn_intent
    plain = re.sub(r"\b%s\b" % T.MAKES, " ", n)
    plain = re.sub(r"\b(?:por|cada|by|per|every)\s+(?:\d+\s+)?(?:anos?|mes(?:es)?|semanas?|dias?|years?|months?|weeks?|days?)\b|"
                   r"\b\d+\s+(?:segundos?|seconds?)\b|\b%s\b" % T.OVER, " ", plain)
    plain = "descarga " + re.sub(r"^\W*(?:haz\w*|crea\w*|genera\w*|quiero|make|create)?\s*(?:un|una|el|a|an)?\s*(?:y\s+)?(?:de|del|of)?\s*",
                                 "", " ".join(plain.split()))
    found = ssn_intent(plain, plain, context)
    if not found or found[0] != "plan":
        return found
    steps = [s for s in found[1]["steps"] if s["tool"] == "download_ssn_quakes"]
    if not steps:
        return None
    steps.append({"tool": "make_time_animation", "args": dict(args, layer="sismos")})
    return "plan", {"message": "Bajo los sismos y hago con ellos la animación en el tiempo.", "steps": steps}


def _follow_up(text, n, strong):
    """«ahora más lento», «hazlo en video», «lo mismo pero por año»: repite la última animación con ese cambio."""
    if re.search(r"\b(?:layout|capa|etiquetas?|simbologia|leyenda|layer|buffer)\b", n):
        return None
    new = _options(text, n)
    span = _period(n)
    if span:
        new["start"], new["end"] = span
    if not new or (set(new) <= {"style", "title", "source", "size", "start", "end", "step"} and not strong and
                   not re.search(r"\b(?:lo mismo|repite\w*|rehaz\w*|same|again|otra vez|hazl[oa]|refais\w*)\b", n)):
        return None
    args = dict(T.LAST)
    if "seconds" in new:
        args.pop("speed", None)
    if "speed" in new and "seconds" in args:
        new["seconds"] = round(args["seconds"] / new.pop("speed"), 1)
    elif "speed" in new:
        new["speed"] = round(new["speed"] * float(args.get("speed") or 1), 3)
    args.pop("path", None)
    args.update(new)
    return "plan", {"message": "Repito la animación con ese cambio.", "steps": [{"tool": "make_time_animation", "args": args}]}


def to_spanish_phrase(text, context=None):
    """en/pt/fr → «haz un gif de la capa X por mes…» con lo que pidió la frase."""
    n = normalize(text).replace("’", "'")
    found = anim_intent(text, n, context)
    if not found or found[0] != "plan":
        return None
    steps = found[1]["steps"]
    a = steps[-1]["args"]
    if steps[-1]["tool"] == "list_time_layers":
        return "que capas puedo animar"
    if len(steps) > 1 or T.LAST and _AGAIN.search(n):
        return None if len(steps) == 1 else _quake_phrase(text, context, a)
    out = "haz un %s" % {"mp4": "video", "ambos": "gif y video"}.get(a.get("format"), "gif")
    if a.get("layers"):
        out += " de %s" % " y ".join(a["layers"])
    elif a.get("layer"):
        out += " de la capa %s" % a["layer"]
    if a.get("value"):
        out += " con el campo %s" % a["value"]
    return out + _tail(a)


def _quake_phrase(text, context, a):
    from .ssn_rules import to_spanish_phrase as quakes
    n = re.sub(r"\b%s\b" % T.MAKES, "map", normalize(text))
    base = quakes(n, context)
    if not base:
        return None
    return "haz un %s de %s%s" % ({"mp4": "video", "ambos": "gif y video"}.get(a.get("format"), "gif"),
                                  re.sub(r"^(?:(?:haz|descarga|make|create|faz|faca|fais)\s+)?(?:(?:a|una?|une|uma?)\s+)?(?:mapa?\s+)?(?:(?:de|of|des|dos)\s+)?", "", base),
                                  _tail({k: v for k, v in a.items() if k not in ("start", "end")}))


def _tail(a):
    out = ""
    if a.get("step"):
        out += " cada %s" % a["step"]
    if a.get("start"):
        out += " de %s a %s" % (a["start"], a["end"])
    if a.get("mode"):
        out += " acumulado" if a["mode"] == "acumulado" else " sin acumular"
    if a.get("style"):
        out += " estilo %s" % a["style"]
    if a.get("size"):
        out += {"cuadrado": " para redes sociales", "historia": " para historias"}.get(a["size"], " para presentacion")
    if a.get("seconds"):
        out += " de %g segundos" % a["seconds"]
    elif a.get("speed"):
        out += " lento" if a["speed"] < 1 else " rapido"
    if a.get("extent"):
        out += " de la vista actual"
    if a.get("source"):
        out += ", fuente: %s" % a["source"]
    if a.get("title"):
        out += ", titulado «%s»" % a["title"]
    return out
