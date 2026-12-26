"""Reglas de la plantilla de mapa con norma (A2): «haz un mapa con norma», «layout tipo INEGI», «mapa con mapa de
ubicación y cuadrícula UTM», «standard map layout», «layout normatizado», «mise en page normalisée».

Entiende es/en/pt/fr directamente (texto ya normalizado, sin acentos) y saca de la frase el título (entre comillas o
después de «titulado/con el título/que se llame»), la capa («de la capa X», «de municipios»), la hoja, la orientación,
la escala («1:50 000») y el autor («elaborado por X»). `to_spanish_phrase` deja la forma canónica en español."""

import re
from ..core.text import normalize
from . import art_rules

_THING = (r"(?:layouts?|mapas?|maps?|plantillas?|templates?|laminas?|composicion(?:es)?|cartes?|mise en page|"
          r"maquettes?|modelos?|diseno de impresion|print layout)")
_NORM = (r"(?:con norma|segun (?:la )?norma|bajo (?:la )?norma|de norma|normad[oa]s?|normalizad[oa]s?|"
         r"normatizad[oa]s?|normalisee?s?|norma cartografica|normas cartograficas|norma de inegi|"
         r"(?:tipo|estilo|formato|como (?:los|las|el|la) de(?:l)?|padrao|padrao do|style|like) inegi|inegi[- ]style|"
         r"standard(?:ized)?|estandar(?:izad[oa])?|oficial|formal|professional|profesional|profissional|"
         r"normes? cartographiques?|cartographic standards?|para imprimir|listo para imprimir|para impresion|"
         r"para (?:la |mi )?clase|ready to print|print-ready)")
_INSET = (r"(?:mapa de (?:ubicacion|localizacion|localizacao|situacion)|recuadro de (?:ubicacion|localizacion)|"
          r"mapa (?:indice|guia) de (?:ubicacion|localizacion)|(?:locator|inset|location|overview) map|"
          r"carte de (?:situation|localisation))")
_MAKE = (r"(?:haz\w*|hace\w*|crea\w*|arma\w*|genera\w*|prepara\w*|disena\w*|elabora\w*|monta\w*|quiero|necesito|"
         r"dame|ponme|make|create|build|generate|prepare|design|faz|faca|crie|cria\w*|gere|monte|elabore|prepare|"
         r"fais|faire|cree|creer|genere|prepare|construis|je veux|i want|i need|quero|preciso)")
_NORM_RX = re.compile(r"\b%s\b.{0,40}\b%s\b|\b%s\b.{0,25}\b%s\b" % (_THING, _NORM, _NORM, _THING))
_INSET_RX = re.compile(r"\b%s\b" % _INSET)
_MAKE_RX = re.compile(r"\b%s\b" % _MAKE)
# Lo que no es una plantilla nueva: revisar o corregir el mapa, descargar, exportar el que ya existe, preguntas.
_SKIP = re.compile(r"\b(?:revis\w*|review\w*|corrig\w*|corrij\w*|fix\w*|descarg\w*|download\w*|baixe|telecharg\w*|"
                   r"exporta\w*|export\w*|(?<!para )imprim\w*|print(?! layout)\b|que es\b|what is\b|o que e\b|qu'?est-ce)")
_GRID_UTM = re.compile(r"\b(?:cuadricula|grid|grade|quadrillage|reticula)\b.{0,15}\butm\b")

_TITLE_RX = [
    re.compile(r"[«\"“]([^»\"”]{3,80})[»\"”]"),
    re.compile(r"\b(?:con (?:el )?)?t[ií]tulo\s*:?\s+(?!de\b|del\b|y\b)(?P<t>[^,;]+?)\s*(?:[,;]|\.?$|\s+(?:a escala|escala|"
               r"tama[nñ]o|hoja|elaborad[oa]|hech[oa] por|autor)\b)", re.I),
    re.compile(r"\b(?:titulad[oa]|con (?:el )?titulo|que se llame|llamad[oa]|titled|called|named|com o titulo|"
               r"intitulad[oa]|intitulee?|avec le titre|appelee?)\s+(?P<t>.+?)(?:\s*(?:,|;|\.|$)|\s+(?:en|de (?:las? capas?|tama[nñ]o|hoja)|con|"
               r"tamano|hoja|escala|elaborad[oa]|hech[oa] por|por|on|in|with|scale|em|com|sur|avec|echelle)\b)", re.I),
]
_SCALE_RX = re.compile(r"\b(?:escala|scale|echelle)?\s*1\s*:\s*(\d{1,3}(?:[ .,]?\d{3})+|\d+)\b")
_SCALE_WORD = re.compile(r"\b(?:escala|scale|echelle)\s+(?:de\s+|of\s+)?(\d{1,3}(?:[ .,]?\d{3})+|\d{4,})\b")
_AUTHOR_RX = re.compile(r"\b(?:elaborad[oa] por|hech[oa] por|autor(?:a)?:?|made by|author:?|by|feito por|"
                        r"elaborado por|realise par|auteur:?)\s+(?P<a>[^,;.]+?)(?:\s*(?:,|;|\.|$)|\s+(?:en|con|de "
                        r"tamano|escala|with|scale|com|avec)\b)", re.I)
_LAYER_RX = re.compile(r"\b(?:de|del|of|da|do|des|du)\s+(?:la\s+|el\s+|the\s+|a\s+|o\s+|la\s+)?"
                       r"(?:capa|layer|camada|couche)\s+(?P<l>[\w\- .]+?)(?:\s*(?:,|;|$)|\s+(?:con|en|tamano|hoja|escala|"
                       r"titulad\w*|with|on|in|at|scale|titled|com|em|na|a escala|avec|sur|a l|y|and|e|et)\b)", re.I)
_PAPER_RX = re.compile(r"\b(doble carta|tabloide|carta|oficio|letter|legal|tabloid|a[0-5])\b")
_ORIENT_RX = re.compile(r"\b(horizontal|vertical|apaisad[oa]|landscape|portrait|paisagem|retrato|paysage)\b")


def _title(text):
    for rx in _TITLE_RX:
        m = rx.search(text)
        if m:
            t = (m.groupdict().get("t") or m.group(1)).strip(" «»\"“”'")
            if t:
                return t[:1].upper() + t[1:]
    return None


def _author(text):
    """«made by Ana» sí; «population by state» no es un autor: con «by» a secas el nombre va con mayúscula."""
    m = _AUTHOR_RX.search(text)
    if m and re.match(r"(?i)by\b", m.group(0)) and not m.group("a").strip()[:1].isupper():
        return None
    return m


def _int(s):
    try:
        return int(re.sub(r"[ .,]", "", s))
    except ValueError:
        return None


def normed_intent(text, n, context=None):
    """("plan", {...}) con create_normed_layout, o None."""
    if _SKIP.search(n):
        return None
    norm = bool(_NORM_RX.search(n))
    inset = bool(_INSET_RX.search(n))
    grid = bool(_GRID_UTM.search(n))
    thing = bool(re.search(r"\b%s\b" % _THING, n))
    if not (norm or (inset and (thing or _MAKE_RX.search(n))) or (grid and inset)):
        return None
    if not norm and not _MAKE_RX.search(n) and not thing:
        return None
    # «oficial/formal/profesional» solos son demasiado amplios: piden además el verbo y la palabra mapa/layout
    if norm and not inset and re.search(r"\b(?:oficial|formal|professional|profesional|profissional|standard|"
                                        r"estandar)\b", n) and not re.search(r"\bnorm|\binegi\b", n):
        if not (_MAKE_RX.search(n) and re.search(r"\b(?:layout|plantilla|template|lamina|mise en page|maquette)\b",
                                                 n)):
            return None
    args = {}
    title = _title(text)
    if title:
        args["title"] = title
    m = _LAYER_RX.search(n)
    if m:
        args["layer"] = m.group("l").strip()
    elif context:
        from ..core import gis_knowledge as gk
        rest = n
        if title:
            rest = rest.replace(normalize(title), " ")
        rest = re.sub(r"\b(?:t[ií]tulo|titulad\w*)\b.*$", " ", rest)
        layers = gk.context_layers(context)
        named = gk.mentioned_layers(rest, layers)
        if not named and re.search(r"\b(?:mde|dem|cem|mdt|relieve|elevacion\w*)\b", rest):
            named = [l for l in layers if l["kind"] == "raster" and re.search(
                r"\b(?:mde|dem|cem|mdt|srtm|elevaci\w*)\b", normalize(l["name"])) and not re.search(
                r"\b(?:pendientes?|sombreado|hillshade)\b", normalize(l["name"]))]
            named = named if len(named) == 1 else []
        if named:
            args["layer"] = named[0]["name"]
    m = _SCALE_RX.search(n) or _SCALE_WORD.search(n)
    if m:
        value = _int(m.group(1))
        if value and value >= 500:
            args["scale"] = value
    m = _author(text)
    if m and not re.match(r"(?i)(?:la|el|the|a|o|le)\b", m.group("a").strip()):
        args["author"] = m.group("a").strip()
    m = re.search(r"\b(?:tamano|hoja|papel|formato|en|size|taille|tamanho|folha)\s+(doble carta|tabloide|carta|oficio|letter|"
                  r"legal|tabloid|a[0-5])\b", n) or _PAPER_RX.search(n)
    if m and (m.group(0) != m.group(1) or not re.search(r"\bcarta (?:topografica|geologica)|\bcarta [a-i]\d{2}", n)):
        args["size"] = {"letter": "carta", "tabloid": "doble carta", "tabloide": "doble carta"}.get(m.group(1),
                                                                                                  m.group(1))
    m = _ORIENT_RX.search(n)
    if m:
        args["orientation"] = "horizontal" if m.group(1) in ("horizontal", "apaisado", "apaisada", "landscape",
                                                             "paisagem", "paysage") else "vertical"
    if re.search(r"\bsin (?:mapa de )?(?:ubicacion|localizacion)\b|\bwithout (?:a |the )?(?:locator|inset)", n):
        args["inset"] = False
    return "plan", {"message": "Armo el mapa con norma cartográfica: marco, cuadrícula UTM, mapa de ubicación, "
                               "simbología, escalas, norte y créditos.",
                    "steps": [{"tool": "create_normed_layout", "args": args}]}


def to_spanish_phrase(text, context=None):
    """en/pt/fr → «haz un layout con norma …» con el título, la capa y la escala de la frase."""
    from ..core.text import normalize
    found = normed_intent(text, normalize(text).replace("’", "'"), context)
    if not found:
        return None
    args = found[1]["steps"][0]["args"]
    out = "haz un layout con norma"
    if args.get("layer"):
        out += " de la capa %s" % args["layer"]
    if args.get("scale"):
        out += " escala 1:%d" % args["scale"]
    if args.get("size"):
        out += " tamaño %s" % args["size"]
    if args.get("orientation"):
        out += " " + args["orientation"]
    if args.get("inset") is False:
        out += " sin mapa de ubicacion"
    if args.get("author"):
        out += " elaborado por %s" % args["author"]
    if args.get("title"):
        out += " titulado «%s»" % args["title"]
    return out


# ------------------------------------------------------------------ mapa con diseño (design_map, 2.48.0)
_PRETTY = (r"(?:bonit[oa]s?|bell[oa]s?|hermos[oa]s?|lind[oa]s?|chul[oa]s?|elegantes?|atractiv[oa]s?|estetic[oa]s?|"
           r"profesional(?:es)?|presentables?|con (?:buen )?diseno|pretty|beautiful|nice|elegant|stylish|professional|"
           r"good[- ]looking|belos?|elegantes?|profissiona(?:l|is)|jolie?s?|beaux?|belles?|elegante?s?|professionnel\w*)")
_IMPROVE = (r"(?:embellec\w*|redisen\w*|(?:haz|pon|deja)\w* (?:mas )?(?:bonit|linde|bell|elegant)\w*|"
            r"mejora\w* (?:el )?(?:diseno|aspecto|apariencia|estetica)(?: de(?:l)?)?|beautify|redesign|"
            r"improve the (?:design|look)(?: of)?|make (?:my|the|this|it)\b.{0,20}(?:prettier|nicer|beautiful)|embelez\w*|redesenh\w*|"
            r"melhor\w* (?:o )?(?:design|visual|aparencia)(?: d[eoa])?|embelli\w*|ameliore\w* (?:le )?design(?: d[eu])?)")
_MAP = r"(?:mapas?|maps?|layouts?|laminas?|composicion(?:es)?|cartes?|mise en page)"
_SCREEN = (r"(?:para|en|for|on|pour|em|tamano|formato|format|size)\s+(?:mis?\s+|las?\s+|una?\s+|my\s+|a\s+|the\s+|as?\s+|"
           r"minhas?\s+|les\s+|mes\s+|une\s+|ma\s+)?(?P<w>historias?|story|stories|instagram|facebook|linkedin|tiktok|"
           r"redes(?: sociales| sociais)?|social media|reseaux(?: sociaux)?|cuadrad[oa]|square|carre|quadrado|"
           r"presentacion(?:es)?|presentation|apresentacao|diapositivas?|slides?|16[:x]9)")
_STYLE = (r"(?:estilo|modo|tema|fondo|style|mode|theme|tipo)\s+(?:de\s+)?(?P<s>oscuro|negro|nocturno|atlas|antiguo|clasico|"
          r"brillante|brillo|luciernaga|neon|firefly|glow|pastel|academico|cientifico|tesis|suizo|suizo de relieve|imhof|swiss|"
          r"recorte(?: de papel)?|recortado|paper ?cut|academic|scientific|statistical|estadistico|brilhante|suico|suisse|academique|"
          r"vintage|claro|blanco|minimalista|moderno|dark|night|light|classic|old|minimal|escuro|antigo|classico|sombre|"
          r"ancien|classique|clair)|(?P<s2>dark|light)[ -](?:style|mode|theme)|"
          r"(?P<s4>glowing|firefly|paper ?cut|pastel|swiss|academic|dark|vintage|minimalist|brillante|pastel|academico|suizo)[ -](?:style|map)|"
          r"(?:mapa|carte|layout)\s+(?:en\s+)?(?P<s5>suizo|suisse|academico|academique|brillante|pastel|neon|oscuro|sombre|escuro|antiguo|antigo|clasico|minimalista)\b|"
          r"(?:con|en|with|in|com|em|avec)\s+(?:colores\s+|cores\s+|couleurs\s+|soft\s+)?(?P<s6>pastel(?:es)?|recorte de papel|"
          r"efecto (?:de )?(?:brillo|neon|recorte|papel recortado))\b|(?:en|in|em)\s+(?P<s3>oscuro|dark)\b")
_NOT_DESIGN = re.compile(
    r"\b(?:mapas? base|basemaps?|base ?maps?|fond de carte|mapa de calor|heat ?map|interfaz|complemento|plugin|qgis|"
    r"chat|descarg\w*|download\w*|baix\w*|telecharg\w*|revis\w*|corrig\w*|corrij\w*|exporta\w*|que es|what is|"
    r"como (?:hago|puedo|se)|how (?:do|can|to)|por que|why)\b")


# «mapa de Jalisco en acuarela», «el terreno como lo haría John Nelson»: con el dibujo dicho no hace falta el verbo
_MAP_FIRST = re.compile(r"^\W*(?:(?:un|una|el|la|a|an|the|um|uma|une|le|ahora|now) )*%s\b" % _MAP)


# La hoja del mapa («mapa carta», «en hoja oficio»), no «las curvas de esa carta».
_SHEET_RX = re.compile(r"\b(?:mapa|tamano|hoja|papel|formato)(?: de| tamano)* (?:doble carta|tabloide|carta|oficio|legal|a[0-5])\b")
_PARTS_RX = re.compile(r"\b(titulo|leyenda|simbologia|escala|norte|rosa de los vientos|creditos)\b")


def _own_topic(n, context):
    """«un mapa carta con leyenda» o «un mapa de los predios con…»; no «un mapa de geología de Michoacán» (no está abierto)."""
    m = re.search(r"\bmapa(?: \w+)? (?:de|del|sobre|con) (?!(?:el |la )?(?:titulo|leyenda|simbologia|escala|norte|rosa|creditos)\b)(.+)", n)
    if not m or re.match(r"(?:tamano|hoja|carta|oficio)\b", m.group(1)):
        return True
    from ..core import gis_knowledge as gk
    return bool(context) and bool(gk.mentioned_layers(m.group(1), gk.context_layers(context)))


def _design_title(text, n):
    """«un mapa bonito de los ríos de Colima para redes» → «Ríos de Colima»."""
    m = re.search(r"\b(?:mapa|map|carte|l[aá]mina|layout)\b(?:\s+(?:muy\s+|m[aá]s\s+)?[\w-]+)??\s+(?:de|del|of|do|da|du|des)\s+"
                  r"(?P<t>.+?)(?=\s*(?:[,;.]|$)|\s+(?:con|para|en|estilo|modo|tama[nñ]o|a escala|escala|tipo|with|for|in|"
                  r"style|at|pour|avec|com|em|vertical|horizontal|como|al estilo|desde|visto|vista|resaltando|donde|que|like|comme|"
                  r"from|highlighting|where|hech[oa]|dibujad[oa]|sobre|on|dans|sur|depuis|no estilo|num|oblicu\w*)\b)", text, re.I)
    if not m or art_rules.style_in(normalize(m.group("t"))) or re.match(
            r"(?i)(?:todo el )?mundo\b|(?:puras |solo |only )*(?:palabras|letras|nombres|words|letters)$", m.group("t")):
        return None
    t = re.sub(r"^(?:las?|los|el|the|os?|as?|les?|mis?|my)\s+", "", m.group("t").strip(" «»\"“”'"), flags=re.I)
    if len(t) < 3 or re.search(r"^(?:esto|esta vista|lo que|aqu[ií]|capas?|vista|proyecto|this|view)\b", t, re.I):
        return None
    return t[:1].upper() + t[1:]


def design_intent(text, n, context=None, palette=None):
    """("plan", …) con design_map: «hazme un mapa bonito», «mapa estilo atlas», «embellece mi layout», «para Instagram»."""
    if _NOT_DESIGN.search(n) or not re.search(r"\b%s\b" % _MAP, n):
        return None
    improve = re.search(r"\b%s" % _IMPROVE, n)
    make = _MAKE_RX.search(n)
    pretty = re.search(r"\b%s\b.{0,12}\b%s\b|\b%s\b.{0,60}\b%s\b" % (_PRETTY, _MAP, _MAP, _PRETTY), n)
    screen = re.search(r"\b%s\b" % _SCREEN, n)
    style = re.search(r"\b(?:%s)" % _STYLE, n)
    art = art_rules.options(text, n, context)
    # «un mapa carta horizontal con leyenda, escala y norte»: con hoja o con dos elementos ya es un mapa para imprimir
    sheet = (make or _MAP_FIRST.search(n)) and re.search(r"\bmapa\b", n) and "layout" not in n and not _SCALE_RX.search(n) and (
        _SHEET_RX.search(n) or _ORIENT_RX.search(n) or len(set(_PARTS_RX.findall(n))) >= 2) and _own_topic(n, context)
    if not (improve or palette or (make or _MAP_FIRST.search(n)) and art or make and (pretty or screen or style) or sheet):
        return None
    args = {"palette": palette} if palette else {}
    title = _title(text)
    names = re.findall(r"^\s*- layout '(.+?)'", context or "", re.M)
    if improve and names and not title:
        named = [x for x in names if normalize(x) in n]
        args["layout"] = max(named, key=len) if named else names[-1]
    elif title or _design_title(text, n):
        args["title"] = title or _design_title(text, n)
    if style:
        from ..core.map_style import parse_style
        args["style"] = parse_style(next(g for g in style.groups() if g))
    args.update(art)
    if art.get("symbols") and "style" not in args:
        from ..core.map_style import SYMBOLS
        fits = SYMBOLS[re.match(r"\w+", art["symbols"]).group(0)][1]
        if fits != "claro":
            args["style"] = fits            # cada simbología luce sobre un fondo distinto
    if art.get("focus") and normalize(args.get("title") or "") == normalize(art["focus"]):
        args.pop("title")                   # «resaltando "Jalisco"» no es el título
    if screen:
        from ..core.map_style import parse_screen
        args["size"] = parse_screen(screen.group("w"))[0]
    else:
        m = _PAPER_RX.search(n)
        if m:
            args["size"] = {"letter": "carta", "tabloid": "doble carta", "tabloide": "doble carta"}.get(m.group(1),
                                                                                                      m.group(1))
        m = _ORIENT_RX.search(n)
        if m:
            args["orientation"] = "horizontal" if m.group(1) in ("horizontal", "apaisado", "apaisada", "landscape",
                                                                 "paisagem", "paysage") else "vertical"
    m = _SCALE_RX.search(n) or _SCALE_WORD.search(n)
    if m and (_int(m.group(1)) or 0) >= 500:
        args["scale"] = _int(m.group(1))
    m = _author(text)
    if m and not re.match(r"(?i)(?:la|el|the|a|o|le)\b", m.group("a").strip()):
        args["author"] = m.group("a").strip()
    if context and "layout" not in args:
        from ..core import gis_knowledge as gk
        rest = n
        if title and normalize(title) in n:         # sólo el título: el nombre de la capa puede ser igual
            at = n.rfind(normalize(title))
            rest = n[:at] + " " + n[at + len(normalize(title)):]
        if art.get("focus"):
            rest = rest.replace(normalize(art["focus"]), " ")
        named = gk.mentioned_layers(rest, gk.context_layers(context))
        if len(named) == 1:
            args["layer"] = named[0]["name"]
    return "plan", {"message": "Hago el mapa con diseño: título, simbología, ubicación, escala, norte y fuente.",
                    "steps": [{"tool": "design_map", "args": args}]}


def design_to_spanish(text, context=None):
    """en/pt/fr → «haz un mapa bonito …» con lo que pidió la frase."""
    found = design_intent(text, normalize(text).replace("’", "'"), context)
    if not found:
        return None
    return spanish_design(found[1]["steps"][0]["args"])


def spanish_design(a, field=None):
    """Frase en español que las reglas entienden, con los datos de design_map."""
    out = "embellece el layout %s" % a["layout"] if a.get("layout") else "haz un mapa bonito"
    if a.get("layer"):
        out += " de la capa %s" % a["layer"]
    if field:
        out += " por el campo %s" % field
    out += art_rules.to_text(a)
    if a.get("size"):
        out += {"cuadrado": " para redes sociales", "historia": " para historias",
                "presentacion": " para presentacion"}.get(a["size"], " tamaño %s" % a["size"])
    if a.get("orientation"):
        out += " " + a["orientation"]
    if a.get("scale"):
        out += " escala 1:%d" % a["scale"]
    if a.get("author"):
        out += " elaborado por %s" % a["author"]
    if a.get("title"):
        out += " titulado «%s»" % a["title"]
    return out
