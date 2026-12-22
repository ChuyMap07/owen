"""Reglas de los mapas del proyecto (las pestañas): «crea un mapa nuevo llamado Geología», «abre el mapa Geología»,
«pasa la capa ríos al mapa Hidrología», «pon los dos mapas lado a lado», «haz un layout con todos los mapas».

«Mapa» es también el mapa que se imprime, el mapa base o «un mapa de climas». Por eso una petición sólo es de pestañas si dice
«pestaña», si nombra un mapa que existe en el contexto («- mapa 'Geología'») o si pide un mapa nuevo sin decir de qué.
Entiende es/en/pt/fr directamente; `to_spanish_phrase` devuelve la misma orden en español.
"""

import re
import unicodedata

TAB = r"(?:pestanas?|tabs?|onglets?|abas?)"
MAP = r"(?:mapas?|maps?|cartes?|pestanas?|tabs?|onglets?|abas?)"
THE = r"(?:(?:el|la|los|las|the|le|les|l'|o|a|os|as|este|esta|estos|estas|this|these|ce|cet|cette|ces|un|una|a|an|one|une|um|uma|mi|mis|my)\s*)"
NAMED = (r"(?:\s*(?:,|:)?\s*(?:y )?(?:llamad[oa]s?|que se llame|con (?:el )?nombre(?: de)?|de nombre|named|called|with the name|chamad[oa]|"
         r"com o nome|que se chame|nommee?|appelee?|avec le nom|qui s'appelle|que l'on appelle)\s*:?\s*(?P<name>.+?))")
END = r"\s*(?:por favor|please|s'il te plait|s'il vous plait)?\W*$"

_NEW = re.compile(
    r"^\W*(?:crea\w*|agrega\w*|anade\w*|abre\w*|abrir|pon\w*|haz\w*|hacer|necesito|quiero|create|add|open|make|new|i (?:want|need)|crie?\w*|adicion\w*|abr[ae]|faca|quero|"
    r"cree\w*|ajoute\w*|ouvre\w*|fais|je veux)?\s*" + THE + r"?"
    r"(?:(?:(?:nuev[oa]|otr[oa]|new|another|empty|blank|nov[oa]|outr[oa]|nouve(?:au|lle)|autre)\s+(?:(?:nuev[oa]|vaci[oa]|empty|blank|vide|vazi[oa])\s+)?" + MAP +
    r")|(?:" + MAP + r"\s+(?:nuev[oa]|vaci[oa]|en blanco|nov[oa]|vazi[oa]|em branco|vide|vierge|nouve(?:au|lle)|(?:en|in|em|dans)\s+(?:otra|una|un|another|a|outra|uma|une|autre)\s*(?:nueva|new|nova|nouvel)?\s*" + TAB +
    r"))|(?P<tab>" + TAB + r"))(?:\s+(?:vaci[oa]|en blanco|empty|vazi[oa]|em branco|vide|vierge))?" + NAMED + r"?" + END)
_VERB_NEW = re.compile(r"^\W*(?:crea|agrega|anade|abr|pon|haz|hacer|necesito|quiero|create|add|open|make|new|i want|i need|crie|criar|adicion|faca|quero|cree|ajoute|ouvre|fais|je veux|nuev|otr|nouv|nov)")

_RENAME = re.compile(
    r"^\W*(?:renombra\w*|rename|renomei\w*|renomme\w*|cambia\w* (?:el |de )?nombre (?:a|de|del)?|cambiale (?:el )?nombre a|change the name of|mude o nome d[oe]|change le nom d[eu])\s*"
    + THE + r"?" + MAP + r"(?:\s+(?!(?:a|como|to|as|para|en)\s)(?P<old>.+?))??\s+(?:a|como|por|to|as|para|en)\s+(?P<name>.+?)" + END)
_CALL_IT = re.compile(r"^\W*(?:ponle|llama(?:le)?|call|name|chame|appelle)\s+(?:de nombre\s+)?(?P<name>.+?)\s+(?:a|al|to)\s+(?:este|esta|this|el)\s+" + MAP + END
                      + r"|^\W*(?:call|name|llama|chame|appelle)\s+(?:a\s+)?(?:este|esta|this|ce|cet|cette)\s+" + MAP + r"\s+(?P<name2>.+?)" + END)
_DUP = re.compile(r"^\W*(?:duplica\w*|duplicate|dupliqu\w*|copia\w*|copy|copie\w*|clona\w*|clone\w*|haz una copia de(?:l)?|make a copy of|faca uma copia d[oe]|fais une copie d[eu])\s*"
                  + THE + r"?" + MAP + r"(?:\s+(?P<old>.+?))??(?:\s+(?:como|as|comme|con el nombre|llamad[oa])\s+(?P<name>.+?))?" + END)
_DEL = re.compile(r"^\W*(?:elimina\w*|borra\w*|quita\w*|delete|remove|exclu\w*|apag[ue]\w*|remov\w*|supprim\w*|efface\w*|enleve\w*)\s*" + THE + r"?(?P<word>" + MAP + r")(?:\s+(?P<old>.+?))?" + END)
_GO = re.compile(r"^\W*(?:abre\w*|abrir|ve(?:te)?|vamos|ir|cambia\w*|cambiate|pasa\w*|pasate|regresa\w*|vuelve\w*|muestra\w*|muestrame|activa\w*|ensena\w*|open|go(?: back)?|switch|show(?: me)?|activate|back|"
                 r"va|volte|mude|mostre|abra|ative|ouvre\w*|passe|reviens|montre\w*|affiche\w*|change)\s*(?:a|al|to|para|pro|ao|sur|au|vers)?\s*" + THE + r"?(?P<word>" + MAP + r")(?:\s+(?:de |del |of )?(?P<old>.+?))?" + END)
_POSITION = re.compile(r"^\W*(?:abre\w*|ve(?:te)?|ir|cambia\w*|pasa\w*|vuelve\w*|regresa\w*|muestra\w*|open|go(?: back)?|switch|show|va|volte|mude|abra|ouvre|passe|reviens|montre)\s*(?:a|al|to|para|ao|au|sur)?\s*"
                       r"(?:el|la|the|o|a|le|l')?\s*(?P<old>otr[oa]|other|outr[oa]|autre|primer[oa]?|first|segund[oa]|second|tercer[oa]?|third|ultim[oa]|last)\s+(?P<word>" + MAP + r")" + END)

_SIDE = re.compile(r"\b(?:lado a lado|(?:uno|una) al? lado de(?:l)? (?:otro|otra)|a la vez|al mismo tiempo|side by side|side-by-side|next to each other|at the same time|"
                   r"cote a cote|en meme temps|ao mesmo tempo|juntos en pantalla|al lado|ao lado|a cote)\b")
_COUNT = re.compile(r"\b(?:los|las|mis|both|the|my|os|as|meus|les|mes)\s+(?:(?:dos|tres|cuatro|two|three|four|dois|duas|quatro|deux|trois|quatre)\s+)?" + MAP + r"\b|\b(?:dos|two|deux|dois|both|ambos|todos los|all (?:the )?|tous les|todos os)\s*" + MAP + r"\b")
_CLOSE = re.compile(r"^\W*(?:cierra\w*|quita\w*|close|remove|fech\w*|ferme\w*)\s+" + THE + r"?(?:vistas?|views?|vues?|mapas?|maps?|cartes?|pestanas?)\s+(?:de(?:l)? |que estan? |d')?(?:al lado|de al lado|on the side|side by side|ao lado|a cote|lado a lado)" + END)
_LINK = re.compile(r"^\W*(?P<verb>(?:des|un)?(?:enlaz|sincroniz|vincul|lier?\b|link|sync\w*|synchronis)\w*|(?:de)?lie\b|desvincul\w*)\s+" + THE + r"?(?:(?:dos|two|deux|dois|duas)\s+)?(?:vistas?|views?|vues?|" + MAP + r")\b(?P<rest>.*)$")

_SEND = re.compile(
    r"^\W*(?P<verb>mueve\w*|mover|muev\w*|pasa\w*|manda\w*|envia\w*|lleva\w*|copia\w*|move|send|copy|mova|mover|envie\w*|copie\w*|passe|deplace\w*|envoie\w*|mande)\s+"
    r"(?P<layers>.+?)\s+(?:a|al|en|hacia|to|into|onto|para|pro|ao|vers|sur|dans|au)\s*" + THE + r"?(?:(?P<adj>nuev[oa]|otr[oa]|new|other|another|nov[oa]|outr[oa]|nouve(?:au|lle)|autre)\s+)?"
    r"(?P<word>" + MAP + r")(?:\s+(?P<adj2>nuev[oa]|vaci[oa]|nov[oa]|nouve(?:au|lle)))?(?:" + NAMED + r"|\s+(?:de |of )?(?P<dest>.+?))?" + END)
_LAYER_WORD = re.compile(r"^(?:(?:(?:las?|el|los|the|as?|os?|les?|mis?|my)\s+|l'))?(?:(?:capas?|layers?|camadas?|couches?)\s+)?(?:(?:de|del|of)\s+(?=\S+\s*$))?", re.I)
_LAYOUT = re.compile(r"\b(?:layouts?|hojas?|laminas?|composici?on|composicao|sheets?|pages?|paginas?|feuilles?|folhas?|mise en page)\b")
_MAKE = re.compile(r"\b(?:haz\w*|hacer|crea\w*|arma\w*|pon\w*|junta\w*|prepara\w*|mete\w*|quiero|make|create|put|build|faca|crie|coloque|junte|fais|cree\w*|mets|met)\b")
_LIST = re.compile(r"^\W*(?:(?:que|cuales|cuantos|which|what|how many|quais|quantos|quels?|quelles?|combien de) (?:son (?:los |mis )?|sao os |sont les |are the )?" + MAP + r"\s*(?:hay|tengo|tiene|existen|are there|do i have|does|ha|tenho|tem|existem|y a-t-il|ai-je|il y a|j'ai)?"
                   r"(?:\s*(?:en |in |no |neste |dans )?(?:el |este |mi |the |this |my |o |le |ce )?(?:proyecto|project|projeto|projet)?(?: have)?)?"
                   r"|(?:lista\w*|muestra\w*|dime|list|show|liste\w*|mostre|montre\w*)\s+" + THE + r"?(?:(?:mapas|maps|cartes)\s+(?:del?|of|in|do|du|de)\s+(?:the |este |my |mi |o |le )?(?:proyecto|project|projeto|projet)|(?:pestanas|tabs|onglets|abas)(?: .{0,25})?))" + END)
_LAYERS_IN = re.compile(r"^\W*(?:que|cuales|which|what|quais|quelles?)\s+(?:son las )?(?:capas|layers|camadas|couches)\s+(?:tiene|hay en|estan en|are in|does|tem|estao n[oa]|ha n[oa]|a|sont dans)\s*" + THE + r"?" + MAP + r"\s+(?P<old>.+?)(?:\s+(?:have|has))?" + END)


def fold(text):
    """Minúsculas y sin acentos, con el MISMO largo que el texto: así se puede recortar el nombre como lo escribió la persona."""
    out = []
    for ch in str(text):
        base = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c)).lower()
        out.append("'" if ch in "’‘" else base if len(base) == 1 else ch.lower()[:1])
    return "".join(out)


def known(context):
    """Nombres de los mapas del proyecto, en orden, y el activo."""
    found = re.findall(r"^- mapa '([^'\n]+)'( \(activo\))?", context or "", re.M)
    return [n for n, _a in found], next((n for n, a in found if a), None)


def _clean(name):
    return re.sub(r"\s+", " ", name or "").strip(" \t\n\"'«»“”.,;:!?¡¿")


def _match(ref, names):
    """El mapa del contexto que se nombra, o None."""
    want = fold(_clean(ref))
    if not want:
        return None
    for name in names:
        if fold(name) == want:
            return name
    bare = re.sub(r"^(?:mapa|map|carte|pestana|tab|de|del|numero|number)\s+", "", want)
    for name in names:
        if fold(name) == bare or fold(name) == "mapa " + bare or fold(name) == "map " + bare:
            return name
    if bare.isdigit() and 1 <= int(bare) <= len(names):
        return names[int(bare) - 1]
    return None


def _named_in(text, names):
    """Los mapas del contexto que aparecen en la petición, en el orden en que se dicen."""
    f, out = " " + fold(text) + " ", []
    for name in sorted(names, key=len, reverse=True):
        at = re.search(r"(?<!\w)%s(?!\w)" % re.escape(fold(name)), f)
        if at:
            out.append((at.start(), name))
            f = f[:at.start()] + " " * (at.end() - at.start()) + f[at.end():]
    return [n for _p, n in sorted(out)]


def _plan(message, tool, **args):
    return "plan", {"message": message, "steps": [{"tool": tool, "args": {k: v for k, v in args.items() if v is not None}}]}


def _position(word, names, active):
    if re.match(r"otr|other|outr|autre", word):
        rest = [n for n in names if n != active]
        return rest[0] if len(rest) == 1 else None
    index = next((i for start, i in (("prim", 0), ("first", 0), ("seg", 1), ("second", 1), ("terc", 2), ("third", 2), ("ult", -1), ("last", -1))
                  if word.startswith(start)), None)
    return names[index] if index is not None and names and index < len(names) else None


def map_tabs_intent(text, n=None, context=None):
    text = str(text or "").strip()
    f = fold(text)
    if not re.search(r"\b" + MAP + r"\b|\b(?:vistas?|views?|vues?)\b", f):
        return None
    names, active = known(context)
    part = lambda m, g: _clean(text[m.start(g):m.end(g)]) if m and m.group(g) else ""  # noqa: E731
    is_tab = lambda m: bool(re.match(TAB, m.group("word")))  # noqa: E731

    if _CLOSE.search(f):
        return _plan("Cierro las vistas de al lado.", "show_maps", maps=[])
    m = _LIST.search(f)
    if m:
        return _plan("Estos son los mapas del proyecto.", "list_maps")
    m = _LAYERS_IN.search(f)
    if m and _match(part(m, "old"), names):
        return _plan("Reviso las capas de cada mapa.", "list_maps")

    m = _LINK.search(f)
    if m and (len(names) > 1 or re.search(r"vist|view|vue", f)):
        off = re.match(r"des|un|del", m.group("verb"))
        center = re.search(r"\b(?:centro|center|centre)\b", m.group("rest")) and not re.search(r"\b(?:escala|scale|echelle|zoom)\b", m.group("rest"))
        return _plan("Dejo las vistas sin enlazar." if off else "Enlazo las vistas.", "show_maps", maps=[],
                     link="no" if off else "centro" if center else "escala")

    # varios mapas a la vez: en una hoja o lado a lado
    said = _named_in(text, names)
    several = len(said) > 1 or bool(_COUNT.search(f))
    if several and _LAYOUT.search(f) and _MAKE.search(f) and (len(names) > 1 or re.search(r"\b(?:todos|all|tous|both|ambos)\b", f)) \
            and not re.search(r"\bpor cada\b|\bfor each\b|\bpara cada\b|\bpour chaque\b|\batlas\b|\bexport\w*|\bimprim\w*|\bprint\w*", f):
        title = re.search(r"\b(?:titulo|title|titre)\s*:?\s*(?P<t>.+?)" + END, f)
        legend = False if re.search(r"\b(?:sin|without|sem|sans)\s+(?:las? |les? )?(?:leyendas?|legends?|legendas?|legendes?)\b", f) else None
        return _plan("Armo una hoja con esos mapas.", "create_maps_layout", maps=said if len(said) > 1 else None,
                     title=_clean(text[title.start("t"):title.end("t")]) if title else None, legend=legend)
    if _SIDE.search(f) and len(names) > 1 and (several or said):
        chosen = said if len(said) > 1 else ([active] + said if said and active and said[0] != active else [active] + [x for x in names if x != active][:3])
        if len(chosen) > 1:
            return _plan("Pongo los mapas lado a lado.", "show_maps", maps=[c for c in chosen if c])

    m = _SEND.search(f)
    if m and not re.search(r"\b(?:estilo|style|simbologia|imagen|captura|coordenadas|titulo|leyenda)\b", m.group("layers")):
        new = bool(re.match(r"nuev|new|nov|nouv", (m.group("adj") or "") + (m.group("adj2") or "")) or (m.group("adj2") or ""))
        other = bool(re.match(r"otr|other|another|outr|autre", m.group("adj") or ""))
        raw = part(m, "name") or part(m, "dest")
        target = _match(raw, names) or (raw if raw and (new or m.group("name") or is_tab(m)) else None)
        if target is None and other and not raw:
            rest = [x for x in names if x != active]
            if len(rest) != 1:
                if not names:
                    return None
                return "ask_info", {"message": "¿A cuál mapa la paso: %s?" % ", ".join(rest)} if rest else None
            target = rest[0]
        if target is None and new and not raw:
            target = "Mapa %d" % (max(len(names), 1) + 1)
        if target:
            layers = _layers(text[m.start("layers"):m.end("layers")])
            if layers:
                copy = bool(re.match(r"cop", m.group("verb")))
                exists = _match(target, names) is not None
                return _plan(("Copio %s al mapa %s." if copy else "Paso %s al mapa %s.") % (", ".join(layers), target), "send_layers_to_map",
                             layers=layers, map=target, copy=True if copy else None, create=None if exists else True)

    m = _RENAME.search(f)
    if m:
        old = part(m, "old")
        found = _match(old, names) if old else None
        if not old or found or re.search(r"\b" + TAB + r"\b", f):
            return _plan("Cambio el nombre del mapa.", "manage_map", action="renombrar", map=found or old or None, new_name=part(m, "name"))
    m = _CALL_IT.search(f)
    if m:
        return _plan("Cambio el nombre del mapa.", "manage_map", action="renombrar", new_name=part(m, "name") or part(m, "name2"))
    m = _DUP.search(f)
    if m:
        old = part(m, "old")
        if not old or fold(old) in ("activo", "actual", "active", "current") or _match(old, names):
            return _plan("Hago una copia del mapa.", "manage_map", action="duplicar", map=_match(old, names), new_name=part(m, "name") or None)
    m = _DEL.search(f)
    if m:
        found = _match(part(m, "old"), names)
        if found and fold(found) == "base" and not is_tab(m) and "Base" not in text:
            return None                                       # «borra el mapa base»: el de fondo (OpenStreetMap…), no la pestaña
        if found or (is_tab(m) and part(m, "old")):
            return _plan("Quito ese mapa del proyecto.", "manage_map", action="eliminar", map=found or part(m, "old"))

    m = _GO.search(f)
    if m and part(m, "old"):
        found = _match(part(m, "old"), names)
        if found:
            return _plan("Abro el mapa %s." % found, "show_maps", maps=[found])
    m = _POSITION.search(f)
    if m and len(names) > 1:
        found = _position(m.group("old"), names, active)
        if found:
            return _plan("Abro el mapa %s." % found, "show_maps", maps=[found])

    m = _NEW.search(f)
    if m and _VERB_NEW.search(f) and (not m.group("tab") or re.search(r"nuev|new|nov|nouv|otra|una|un |another|uma|une|crea|agrega|anade|add|create|crie|ajoute", f)):
        return _plan("Creo un mapa nuevo.", "manage_map", action="nuevo", new_name=part(m, "name") or None)
    return None


def _layers(raw):
    """«las capas ríos, presas y pozos» → ["ríos", "presas", "pozos"]. «esta capa» → la activa."""
    out = []
    for piece in re.split(r"\s*,\s*(?:y |and |e |et )?|\s+(?:y|e|and|et)\s+", raw.strip()):
        name = _clean(piece)
        if re.match(r"^(?:esta|this|esa|essa|cette|a) (?:capa|layer|camada|couche)$|^(?:la )?capa activa$|^la$|^it$|^esto$", fold(name)):
            name = "capa activa"
        else:
            cut = _LAYER_WORD.match(fold(name))
            name = _clean(name[cut.end():]) if cut and cut.end() < len(name) else name
        if name and name not in out:
            out.append(name)
    return out


def to_spanish_phrase(text, context=None):
    found = map_tabs_intent(text, None, context)
    if not found or found[0] != "plan":
        return None
    step = found[1]["steps"][0]
    a, tool = step["args"], step["tool"]
    if tool == "list_maps":
        return "qué mapas hay en el proyecto"
    if tool == "show_maps":
        if a.get("link"):
            return "desenlaza las vistas" if a["link"] == "no" else "enlaza las vistas por %s" % a["link"]
        if not a["maps"]:
            return "cierra las vistas de al lado"
        return "abre el mapa %s" % a["maps"][0] if len(a["maps"]) == 1 else "pon lado a lado los mapas %s" % " y ".join(a["maps"])
    if tool == "create_maps_layout":
        return ("haz un layout con %s%s%s" % ("los mapas " + " y ".join(a["maps"]) if a.get("maps") else "todos los mapas",
                                              " sin leyendas" if a.get("legend") is False else "", " con el título " + a["title"] if a.get("title") else ""))
    if tool == "send_layers_to_map":
        where = " un mapa nuevo llamado %s" % a["map"] if a.get("create") else "l mapa %s" % a["map"]
        return "%s las capas %s a%s" % ("copia" if a.get("copy") else "pasa", " y ".join(a["layers"]), where)
    if a["action"] == "nuevo":
        return "crea un mapa nuevo" + (" llamado %s" % a["new_name"] if a.get("new_name") else "")
    if a["action"] == "renombrar":
        return "renombra el mapa %sa %s" % (a["map"] + " " if a.get("map") else "", a["new_name"])
    if a["action"] == "duplicar":
        return "duplica el mapa%s%s" % (" " + a["map"] if a.get("map") else "", " como " + a["new_name"] if a.get("new_name") else "")
    return "elimina la pestaña %s" % a["map"]
