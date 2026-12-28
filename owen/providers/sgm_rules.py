"""Reglas para la fuente SGM (cartas geológico-mineras del Servicio Geológico Mexicano), en es/en/pt/fr:

- «descarga la carta geológica G14-A61» / «baja y vectoriza la carta del SGM g14c67»  → download_sgm_charts(codes)
- «… sin vectorizar» / «sólo el PDF»                                                   → vectorize=False
- «… con etiquetas»                                                                     → labels=True
- «descarga la carta de geología de México G14-C73» / «baja la geología de G14-C73»  → lo mismo
- «descarga las cartas geológicas que caen en ese polígono / en la cuenca»              → download_sgm_charts(area)
- «descarga los rumbos y echados de G14-C67»                                            → download_sgm_charts(codes)
- «muestra el índice de cartas geológicas (1:250 000)»                                  → show_sgm_index
- «muéstrame el índice de geología de México» / «índice geológico» → lo mismo
- «¿qué cartas geológicas caen en la cuenca?»                                           → sgm_charts_for_area
- «¿qué cartas geológicas tengo descargadas?»                                           → list_sgm_downloads

Una frase con la ruta de un PDF («vectoriza C:\\cartas\\G14-A61.pdf») se queda en import_map_pdf.
"""

import re

from ..core import countries, sgm

_GEO = re.compile(r"\b(?:geologic\w*|geologico[- ]miner\w*|geological|geologique\w*|sgm|servicio geologico)\b")
_CHART = re.compile(r"\b(?:cartas?|charts?|maps?|mapas?|sheets?|hojas?|cartes?|folhas?|feuilles?)\b")
_DOWN = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alas|ala)|obten\w*|consigue\w*|traeme|trae|vectoriz\w*|"
                   r"digitaliz\w*|importa\w*|download\w*|fetch|get|grab|baix\w*|telecharg\w*|vectoris\w*|"
                   r"dame|quiero|necesito|want|need|preciso|veux)\b")
_SHOW = re.compile(r"\b(?:muestra\w*|ensena\w*|carga\w*|agrega\w*|anade\w*|pon|ponme|abre|ver|show|load|add|open|"
                   r"display|mostre|carregue|adicione|abra|affiche|charge|ajoute|montre|voir)\b")
_INDEX = re.compile(r"\b(?:indices?|index|indexes|indice|mosaico|cuadricula|grid)\b")
_NOVEC = re.compile(r"\b(?:sin vectorizar|solo (?:el )?pdf|nada mas (?:el )?pdf|unicamente (?:el )?pdf|sin importar|"
                    r"without vectoriz\w*|only the pdf|just the pdf|sem vetoriz\w*|so o pdf|apenas o pdf|"
                    r"sans vectoris\w*|seulement le pdf)\b")
_LABELS = re.compile(r"\b(?:con (?:las )?etiquetas|etiquetad\w*|with labels|com (?:os )?rotulos|com etiquetas|"
                     r"avec (?:les )?etiquettes)\b")
# además de los del informe, los rumbos y echados que sólo están dibujados en la carta
_BOTH = re.compile(r"\b(?:con|with|com|avec) (?:tambien )?(?:los|the|os|les) (?:simbolos|symbols|symboles) (?:de la carta|"
                   r"dibujados|(?:on|from|of) the (?:chart|map|sheet)|da carta|de la (?:carte|feuille))\b|"
                   r"\bdel informe y (?:de )?la carta\b")
_SCALE250 = re.compile(r"\b(?:1\s*:\s*)?250[ ,.]?000\b|\b250\s?k\b")
_WHICH = re.compile(r"^[¿]?(?:que|cuales|cuantas|which|what|how many|quais|quantas|quelles?|combien)\b")
_MINE = re.compile(r"\b(?:tengo|descargad\w*|downloaded|have|tenho|baixad\w*|j ai|telechargee?s)\b")


_GEO_TXT = re.compile(r"(?i)\bgeol[oó]gic\w*(?:[- ]miner\w*)?|\bgeological\b|\bg[ée]ologiques?\b|\bSGM\b|"
                      r"servicio geol[oó]gico mexicano")


_NOUN_GEO = r"geolog[ií]a|geology|g[ée]ologie"
_INDEX_WORD = r"[ií]ndices?|index(?:es)?"
_SPOKEN = (
    # «el índice de (la) geología», «índice geológico», «índice minero», «geology index» = índice de cartas geológicas
    (re.compile(r"(?i)\b(%s)\s+(?:(?:de|da|du|des|of|for)\s+)?(?:(?:la|las|the|a)\s+)?(?:%s|geol[oó]gic\w*(?:[- ]miner\w*)?|"
                r"g[ée]ologiques?|miner[ao]s?|miner[ií]a)\b(?!\s+(?:cartas?|maps?|charts?))" % (_INDEX_WORD, _NOUN_GEO)),
     r"\1 de cartas geologicas"),
    (re.compile(r"(?i)\b(?:geology|geological)\s+index\b"), "indice de cartas geologicas"),
    # «carta de geología», «mapa de la geología», «carte de géologie» = carta geológica
    (re.compile(r"(?i)\b(cartas?|mapas?|hojas?|cartes?|folhas?|feuilles?)\s+(?:de\s+(?:la\s+|a\s+)?|da\s+)?(?:%s)\b" % _NOUN_GEO), r"\1 geologica"),
    (re.compile(r"(?i)\b(?:geology)\s+(charts?|maps?|sheets?)\b"), r"geological \1"),
    (re.compile(r"(?i)\bcartas?\s+miner[ao]s?\b"), "carta geologica minera"),
    # «la geología de (la carta) G14-C73»
    (re.compile(r"(?i)\b(?:%s)\s+(?:(?:de|da|du|of|for|en)\s+)?(?:(?:la|the|a)\s+)?(?:(?:carta|hoja|chart|sheet|map|folha|carte|feuille)\s+)?"
                r"(?=[a-i]\d{2}[- ]?[a-d]?\d{1,2}\b)" % _NOUN_GEO), "carta geologica "),
)


def spoken(text):
    """«Carta de geología» y «la geología de G14-C73» dicho como lo entienden las reglas: «carta geologica»."""
    for rx, new in _SPOKEN:
        text = rx.sub(new, text)
    return text


def _area(text, context):
    """La capa del área, sin dejar que «geológicas» nombre a una capa «geología»."""
    from .source_rules import area_layer
    return area_layer(_GEO_TXT.sub(" ", str(text)), context)


def _area_words(n):
    from .source_rules import _AREA
    return bool(_AREA.search(n))


def is_sgm(text, n):
    if re.search(r"\.pdf\b", str(text), re.I):
        return False
    if _GEO.search(n) and (_CHART.search(n) or sgm.codes_in(text)):
        return True
    # «descarga los datos estructurales (o las zonas de alteración) de G14-C67»: vienen con su carta geológica
    return bool(_DOWN.search(n) and sgm.codes_in(text) and {"datos", "alteracion"} & set(sgm.parts_in(text)))


_NODOWN = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alas|ala)|vectoriz\w*|digitaliz\w*|download\w*|baix\w*|"
                     r"telecharg\w*|vectoris\w*|vetoriz\w*|import\w*)\b")
_LOADV = re.compile(r"\b(?:carga\w*|agrega\w*|anade\w*|pon|ponme|ponle|abre|mete\w*|muestra\w*|quiero|dame|"
                    r"necesito|load|add|open|show|carregue|carrega\w*|adicione|abra|mostre|charge\w*|ajoute\w*|"
                    r"ouvre|montre\w*|affiche\w*)\b")
_STRONG = re.compile(r"\b(?:contactos?|estructuras?|fallas?|pliegues?|fracturas?|contacts?|faults?|falhas?|"
                     r"contatos?|estruturas?|failles?|rumbos?|echados?|buzamientos?|strikes?|"
                     r"(?:datos|mediciones) estructurales|dados estruturais|structural (?:data|measurements?)|"
                     r"donnees structurales|mergulhos?|pendages?|(?:zonas? de |areas? de |zones? d )?(?:alteraci\w+|alteracao|alteracoes)|alterations?)\b")


def load_layers_intent(text, n, context=None):
    """«carga los contactos de G14-C67», «agrega las estructuras de la última carta geológica», «pon el fondo de
    G14-A61»: capas de cartas YA vectorizadas, sin volver a vectorizar (load_sgm_layers)."""
    from .source_rules import _ALL, _LATEST, latest_in, strip_latest
    if re.search(r"\bindice de cartas geologicas\b", spoken(n)) and not _STRONG.search(n):
        return None                       # «el índice de geología del SGM» no son los contactos
    nn = strip_latest(n)                  # «la que acabas de descargar» no es pedir otra descarga
    bare = re.match(r"^\W*(?:las?|los|el|sus?|the|os|as|les)?\s*(?:contactos?|estructuras?|fallas?|pliegues?|"
                    r"fracturas?|contacts?|faults?|failles?|falhas?|rumbos?|echados?|strikes?|dips?|(?:datos|dados) estructurales|"
                    r"dados estruturais|structural (?:data|measurements?)|donnees structurales)\b", nn)   # «(quiero) las fallas»
    if re.search(r"\.pdf\b", str(text), re.I) or _NODOWN.search(nn) or not (_LOADV.search(nn) or bare):
        return None
    parts = sgm.parts_in(text)
    if not parts:
        return None
    codes = sgm.codes_in(text)
    have = "Cartas geológicas del SGM descargadas" in (context or "")
    geo = bool(_GEO.search(n))
    if not (codes or geo or (have and _STRONG.search(n))):
        return None
    if parts == ["fondo"] and not (codes or geo):
        return None
    if not geo and not _STRONG.search(n) and parts == list(sgm.ALL_PARTS):
        # «carga todas las capas de la F14A37»: sin decir geología es la de INEGI, salvo que sólo esté la del SGM
        lines = (context or "").splitlines()
        sgm_line = next((l for l in lines if "Cartas geológicas del SGM descargadas" in l), "")
        inegi_line = next((l for l in lines if "Cartas de INEGI descargadas" in l), "")
        if re.search(r"\binegi\b", n) or not all(c in sgm_line and c.replace("-", "") not in inegi_line for c in codes):
            return None
    args = {"what": ", ".join(sgm.SAID.get(p, p) for p in parts)}
    if codes:
        args["codes"] = codes
    elif _LATEST.search(n):
        last = latest_in(context, "Cartas geológicas del SGM descargadas")
        if last:
            args["codes"] = [last]
    elif _ALL.search(n):
        args["all"] = True
    elif have:
        last = latest_in(context, "Cartas geológicas del SGM descargadas")
        if last:
            args["codes"] = [last]
    names = {"contactos": "contactos", "estructuras": "estructuras", "fondo": "carta de fondo",
             "datos": "datos estructurales", "alteracion": "zonas de alteración"}
    what = ", ".join(names[p] for p in parts)
    where = ", ".join(args["codes"]) if args.get("codes") else ("todas las cartas" if args.get("all") else
                                                                "la carta más reciente")
    return "plan", {"message": "Cargo %s de %s (SGM), sin volver a vectorizar." % (what, where),
                    "steps": [{"tool": "load_sgm_layers", "args": args}]}


def sgm_intent(text, n, context=None):
    loaded = load_layers_intent(text, n, context)      # aquí «la geología» son los contactos ya vectorizados
    wanted = sgm.codes_in(text)
    if loaded and not (wanted and re.search(r"\bmapas? de (?:la )?geologia\b", n) and _DOWN.search(n)
                       and not any(c in (context or "") for c in wanted)):
        return loaded                                  # «quiero el mapa de geología» de una carta sin bajar: descargarla
    if not re.search(r"\.pdf\b", str(text), re.I):
        text, n = spoken(str(text)), spoken(n)
    if not is_sgm(text, n):
        return None
    if _INDEX.search(n) and not wanted and countries.country_in(n):
        return None                                    # «el índice geológico de Perú» no es del SGM
    scale = "250000" if _SCALE250.search(n) else None
    codes = sgm.codes_in(text)
    from .source_rules import _LATEST, latest_in, strip_latest
    if not codes and _LATEST.search(n):          # «vectoriza la carta geológica que acabas de descargar»
        last = latest_in(context, "Cartas geológicas del SGM descargadas")
        if last:
            codes = [last]
            n = strip_latest(n)
    if not codes and re.search(r"\bcartas? geologic\w*(?: minera\w*)? (?:de|del|para)\b", n):
        codes = sgm.by_name(re.split(r"\bcartas? geologic\w*", text, 1, flags=re.I)[-1] if re.search(
            r"(?i)cartas? geol", text) else n, 250000 if scale else 50000)
        if codes and not _DOWN.search(n) and not re.match(r"^\s*(?:la )?carta", n):
            n = "descarga " + n             # «dame la carta geológica de Pachuca»: bajarla
    if _WHICH.search(n) and _MINE.search(n) and not codes:
        return "plan", {"message": "Reviso las cartas geológicas del SGM descargadas.",
                        "steps": [{"tool": "list_sgm_downloads", "args": {}}]}
    if _INDEX.search(n) and not codes and (_SHOW.search(n) or not _DOWN.search(n)):
        args = {"scale": scale} if scale else {}
        return "plan", {"message": "Pongo en el mapa el índice de cartas geológicas del SGM.",
                        "steps": [{"tool": "show_sgm_index", "args": args}]}
    if codes:
        if not _DOWN.search(n) and not re.match(r"^\s*(?:la )?carta", n):
            return None
        args = {"codes": codes}
        if _NOVEC.search(n):
            args["vectorize"] = False
        if _LABELS.search(n):
            args["labels"] = True
        if _BOTH.search(n):
            args["data_from"] = "ambos"
        rows = [sgm.lookup(c) for c in codes]
        if len(codes) == 1:
            msg = "Descargo del SGM la carta geológica %s%s%s." % (
                codes[0], (" (%s)" % rows[0]["nombre"]) if rows[0] else "",
                "" if args.get("vectorize") is False else " y la vectorizo: contactos, estructuras y fondo")
        else:
            msg = "Descargo del SGM %d cartas geológicas (%s)%s." % (
                len(codes), ", ".join(codes),
                "" if args.get("vectorize") is False else " y las vectorizo")
        return "plan", {"message": msg, "steps": [{"tool": "download_sgm_charts", "args": args}]}
    if _area_words(n) or re.search(r"\b(?:seleccionad\w*|selected)\b", n):
        area, name = _area(text, context)
        where = ("«%s»" % name) if name else "la capa activa"
        args = {"area": area}
        if scale:
            args["scale"] = scale
        if _WHICH.search(n) and not re.search(r"\b(?:descarg\w*|baj\w*|download\w*|baix\w*|telecharg\w*)\b", n):
            return "plan", {"message": "Busco las cartas geológicas del SGM que caen en %s." % where,
                            "steps": [{"tool": "sgm_charts_for_area", "args": args}]}
        if _DOWN.search(n):
            if _NOVEC.search(n):
                args["vectorize"] = False
            if _LABELS.search(n):
                args["labels"] = True
            return "plan", {"message": "Descargo del SGM las cartas geológicas que caen en %s%s." % (
                where, "" if args.get("vectorize") is False else " y las vectorizo"),
                "steps": [{"tool": "download_sgm_charts", "args": args}]}
    if re.fullmatch(r"\W*%s (?:la |las |una |unas |el |the |a |uma |as |une |les )?(?:cartas? geologicas?|geological (?:charts?|maps?))"
                    r"(?: miner\w*)?(?: del sgm)?(?: (?:de|of|do|du) mexico)?\W*" % _DOWN.pattern, n):
        return "ask_info", {"message": "¿Qué carta geológica descargo? Dime su clave, p. ej. G14-C67, o el nombre, p. ej. "
                                       "«Pachuca». Para verlas en el mapa, pide «muestra el índice de geología»."}
    return None


def to_spanish_phrase(text, context=None):
    """en/pt/fr → frase en español que las reglas entienden (claves y capas intactas)."""
    from ..core.text import normalize
    n = normalize(text).replace("’", "'")
    found = sgm_intent(text, n, context)
    if not found:
        return None
    step = found[1]["steps"][0]
    tool, args = step["tool"], step["args"]
    if tool == "list_sgm_downloads":
        return "que cartas geologicas tengo descargadas"
    if tool == "load_sgm_layers":
        out = "carga %s de la carta geologica" % args["what"].replace(", ", " y ")
        if args.get("codes"):
            return out + " " + " y ".join(args["codes"])
        return out + (" de todas las cartas" if args.get("all") else " que acabas de descargar")
    if tool == "show_sgm_index":
        return "muestra el indice de cartas geologicas" + (" 1:250 000" if args.get("scale") else "")
    tail = (" sin vectorizar" if args.get("vectorize") is False else "") + \
        (" con etiquetas" if args.get("labels") else "") + \
        (" con los simbolos de la carta" if args.get("data_from") else "")
    if args.get("codes"):
        return "descarga la carta geologica %s%s" % (" y ".join(args["codes"]), tail)
    _id, name = _area(text, context)
    where = ("«%s»" % name) if name else "este poligono"
    if tool == "sgm_charts_for_area":
        return "que cartas geologicas caen en %s" % where
    return "descarga las cartas geologicas que caen en %s%s" % (where, tail)
