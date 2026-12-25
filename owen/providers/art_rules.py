"""Lo artístico de un mapa con diseño, dicho con palabras: el estilo dibujado («en acuarela», «tipo Tierra Media», «como los de
John Nelson»), el trato del lugar que se resalta («que Jalisco flote y lo demás en gris»), el papel, la vista del planeta, el
relieve oblicuo, las barras por año y el tamaño de los puntos. Entiende es/en/pt/fr; lo usan `layout_rules` (mapa nuevo) y
`edit_layout_rules` (uno que ya existe). `to_text` escribe lo mismo en español para que las reglas lo vuelvan a leer."""

import re

from ..core import map_style as S
from ..core.text import normalize

_AS = r"(?:estilo|tipo|como|modo|en|de|look|style|mode|like|as|an?|the|com|avec|comme|con|un|una|um|uma)"
# Frases que por sí solas piden el dibujo. Lo que también puede ser otra cosa («croquis», «cartel», «bloques») exige «estilo», «tipo»…
_STYLE = re.compile(
    r"\bacuarelas?\b|\bwater ?colou?rs?\b|\baquarelles?\b|\baquarelas?\b|"
    r"\blego\b|\bladrillos? de juguete\b|\btoy bricks?\b|"
    r"\btierra media\b|\btolkien\b|\bmiddle[- ]earth\b|\bterra media\b|\bterre du milieu\b|\bsenor de los anillos\b|\blord of the rings\b|"
    r"\bmapa del tesoro\b|\btreasure map\b|\bmapa do tesouro\b|\bcarte au tresor\b|\b(?:de|estilo|tipo) fantasia\b|\bfantasy(?: style)? map\b|"
    r"\bplumillas?\b|\ba tinta\b|\btinta china\b|\bachurados?\b|\bhachures?\b|\bpen[- ]and[- ]ink\b|\bbico de pena\b|\ba la plume\b|"
    r"\b(?:hech[oa]s?|dibujad[oa]s?|trazad[oa]s?|como) a mano\b|\ba lapiz\b|\bcon lapices\b|\bhand[- ]drawn\b|\bpencil(?: drawing| sketch)?\b|"
    r"\bdesenhad[oa] a mao\b|\ba lapis\b|\bdessinee? a la main\b|\bau crayon\b|"
    r"\bperfiles apilados\b|\bjoy ?plot\b|\bjoy division\b|\bunknown pleasures\b|\bridge ?lines?\b|\blignes de crete\b|"
    r"\btanaka\b|\bcurvas? iluminadas?\b|\billuminated contours?\b|\bcurvas? iluminadas?\b|\bcourbes? illuminees?\b|"
    r"\btipografic[oa]\b|\btypographic\b|\btypographique\b|\b(?:hech[oa]|dibujad[oa]|formad[oa]|made|drawn) (?:solo |only |nada mas )?"
    r"(?:de|con|of|with|from) (?:puras |los |the )?(?:palabras|letras|nombres|words|letters|names)\b|"
    r"\bparque nacional (?:antiguo|vintage)\b|\bnational park poster\b|\b(?:cartel|poster|afiche|affiche) (?:de |do |of )?(?:un )?(?:parque|national)\b|\bwpa\b|"
    r"\b(?:relieve|fondo) (?:marino|submarino|del mar)\b|\bbatimetric[oa]\b|\bbathymetric\b|\bsea ?floor\b|\bocean floor\b|\bfond marin\b|\bfundo do mar\b|"
    r"\b(?:relieve|terreno|sombras?|luz|mapa|estilo|look) (?:muy )?(?:dramatic|cinematografic|epic)[oa]s?\b|\b(?:dramatic|cinematic) (?:relief|terrain|map|light|style)\b|"
    r"\brelief dramatique\b|\brelevo dramatico\b|"
    r"\b" + _AS + r" (?:un |una |a |um |uma |estilo )?(?:cartel|poster|afiche|affiche|boceto|croquis|sketch|croqui|esboco|crestas|bloques|bricks|briques|blocos|grabado|"
    r"dramatico|dramatic|dramatique|iluminado|marino|plumilla|fantasia|tipografico|acuarela)\b(?! de (?:ubicacion|localizacion))|"
    r"\b(?:poster|sketch|sketchy|lego|brick|fantasy|watercolor|dramatic) style\b")

_VIEW = re.compile(
    r"\b(?:desde|from|desde o|depuis|visto (?:desde|del?)|centrad[oa] en|centered on|sobre|vista (?:del?|desde)|en|proyeccion|over|au-dessus du) (?:el |the |le |o )?"
    r"(?P<p>polo (?:sur|norte|sul)|south pole|north pole|pole (?:sud|nord))\b|"
    r"\b(?:en|sobre|como|on|in|as|num|em|sur|dans) (?:un |el |a |the |um |o |le )?(?P<g>globo(?: terraqueo)?|globe|esfera|sphere)\b|"
    r"\b(?P<s>(?:visto |vista )?desde el espacio|(?:seen |viewed )?from space|(?:visto )?do espaco|(?:vu )?depuis l'espace)\b|"
    r"\b(?P<m>planisferio|mapamundi|equal earth|(?:mapa|vista) (?:de |del )?(?:todo el mundo|mundo entero|mundo completo)|"
    r"(?:whole|entire) world|world view|mundo inteiro|monde entier)\b")
_TEXTURE = re.compile(
    r"\b(?:papel|hoja|mapa|paper|folha|papier|sheet) (?:muy |ya |algo )?(?P<a>doblad[oa]|arrugad[oa]|gastad[oa]|desgastad[oa]|viej[oa]|rot[oa]|amassad[oa]|dobrad[oa]|velh[oa]|"
    r"plie|froisse|use)\b|\b(?P<b>folded|crumpled|wrinkled|worn|tattered|old) (?:paper|map|sheet)\b|"
    r"\b(?P<c>dobleces|pliegues|arrugas|folds|creases|plis)\b|\b(?P<d>vineta|vinetado|vignett\w*|vinheta|(?:orillas|bordes) oscur[oa]s)\b|"
    r"\b(?P<e>textura|paper texture|texture (?:de )?papier|papel con textura)\b")
_OBLIQUE = re.compile(r"\b(?:oblicu\w*|oblique|obliquo|obliqua|montanas (?:levantadas|de pie|paradas)|relieve (?:inclinado|levantado|parado))\b")
_BARS = re.compile(
    r"\b(?:barras?|graficas?|histograma|linea|bars?|chart|histogram|timeline|grafico|barres?|graphique|frise) (?:de |del |of |per |by |do |da |du |par |de los |chart )?(?:tiempo|"
    r"(?:por |cada )?anos?|year|years|time|tempo|por ano|ans?|annees?|temps|chronologique)\b|\btimeline\b")
_SIZE = re.compile(
    r"\b(?:tamano|tamanio|size[ds]?|taille|tamanho)(?: de los (?:puntos|circulos)| of the (?:points|circles)| des points| dos pontos)? "
    r"(?:segun|por|de acuerdo a|conforme a|by|according to|selon|par|conforme) (?:su |la |el |the |its |a |o |le |leur )?(?:campo |field |champ )?"
    r"[«\"']?(?P<f>\w+)")

# simbología de Simbología avanzada → cómo se pide dentro de un mapa. «grabado» a secas es la plumilla del terreno.
_SYMBOL = [(k, re.compile(r"\b(?:%s)(?![a-z0-9])" % rx)) for k, rx in (
    ("cruz", r"punto(?:s)? de cruz|bordad[oa]s?|cross-? ?stitch(?:ed)?|embroider\w*|ponto cruz|point de croix"),
    ("madera", r"grabados? en madera|xilografias?|wood ?cuts?|xilogravuras?|gravures? sur bois"),
    ("rayado", r"rayad[oa]s? con sombra|rayas con sombra|shadowed hatch\w*|hachura com sombra|hachures? ombrees?"),
    ("oleaje", r"(?:con |de )?oleaje|con olas|with waves|vagues"),
    ("costa", r"lineas de agua|water ?lines|linhas d'agua|lignes d'eau"),
    ("punteado", r"punteado(?: costero)?|coastal stippl\w*|stippl\w*|pontilhado|pointille\w*"),
    ("humo", r"limites suaves|como (?:de )?humo|efecto humo|soft boundaries|smoke effect|fumaca|fumee"),
    ("orbe", r"(?:esferas?|canicas?|bolitas?) de vidrio|canicas?|glass (?:orbs?|spheres?|marbles?)|esferas? de vidro|billes? de verre"),
    ("destello", r"destellos|sparkles?|cintil\w*|scintill\w*"),
    ("rio", r"(?:que )?se (?:van )?ensanch\w+|tapered (?:rivers?|lines?)|tapering|afinad\w+|fusele\w*"),
    ("cometa", r"como cometas|cometas|comets|cometes"),
    ("montanas", r"montan[ae]s? (?:a pluma|dibujad[ao]s?)|(?:hand-?)?drawn mountains|montanhas desenhadas|montagnes dessinees"),
    ("cerros", r"cerros? (?:a pluma|dibujados?)|(?:hand-?)?drawn hills|colinas desenhadas|collines dessinees"),
    ("arboles", r"arbol(?:es)? (?:a pluma|dibujados?)|(?:hand-?)?drawn trees|arvores desenhadas|arbres dessines"),
)]
_SYMBOL_TEXT = {"cruz": "punto de cruz", "madera": "grabado en madera", "rayado": "rayado con sombra", "oleaje": "oleaje", "costa": "lineas de agua",
                "punteado": "punteado costero", "humo": "limites suaves", "orbe": "esferas de vidrio", "destello": "destellos", "rio": "se ensancha",
                "cometa": "como cometas", "montanas": "montanas a pluma", "cerros": "cerros a pluma", "arboles": "arboles a pluma"}

_REST = (r"(?:lo demas|el resto|todo lo demas|lo de afuera|alrededor|los alrededores|the rest|everything else|surroundings|o resto|os arredores|le reste|"
         r"les alentours|los demas(?: estados| municipios)?|afuera|fuera)")
_FX = (
    ("despegado", re.compile(r"\b(?:(?:orillas?|bordes?|esquinas?|contornos?|puntas?) (?:se |que se |este |esten |como )?(?:despeg\w+|desprend\w+|levantad[oa]s?)|despegad[oa]s?|"
                             r"peel(?:ed|ing)?(?: up| off)?(?: edges?| corners?)?|borda descolada|bord decolle|decolle\w*|descolad[oa]s?)\b")),
    ("desenfoque", re.compile(r"\b(?:desenfoc\w*|desenfoque|borros[oa]s?|difumin\w*|blur\w*|flou\w*|desfoc\w*)\b")),
    ("gris", re.compile(r"\b%s\b.{0,25}\b(?:en |in |em )?(?:gris(?:es)?|blanco y negro|sin color|gr[ae]y(?:scale)?|black and white|cinza|preto e branco|"
                        r"noir et blanc)\b|\b(?:efecto|effect|efeito|effet) gris\b" % _REST)),
    ("elevado", re.compile(r"\b(?:flote|flota|flotando|flotante|elevad[oa]|levantad[oa]|eleve|levante|raised|floating|float|lift(?:ed)?|elevated|flutu\w*|"
                           r"sureleve\w*|flotte\w*)\b")),
    ("hundido", re.compile(r"\b(?:hundid[oa]|sumid[oa]|hunde|hunda|calad[oa]|sunken|recessed|depressed|afundad[oa]|enfonce\w*)\b")),
    ("banda", re.compile(r"\b(?:banda|franja|borde) (?:de color )?(?:interior|por dentro|adentro)\b|\binner (?:band|glow)\b|\b(?:efecto )?banda\b(?! ?\d)|"
                         r"\bnational geographic\b|\bfaixa interna\b|\bbande interieure\b")),
)
_NAME = r"(?P<p>[A-ZÁÉÍÓÚÑÂÊÔÃÕÇ][\wáéíóúñüâêôãõç.'-]*(?:\s+(?:de |del |de la |of |do |da |du )?[A-ZÁÉÍÓÚÑ][\wáéíóúñü.'-]*)*)"
_PLACE = (
    re.compile(r"(?i:\b(?:resalt\w+|destac\w+|destaqu\w+|enfoc\w+|enfoqu\w+|highlight\w*|mets en [ée]vidence|metti?ant en [ée]vidence|focus(?:ing|ed)? on|hund[ae]\w*|elev[ae]\w*|levant[ae]\w*|raise|lift|sink)\s+"
               r"(?:s[oó]lo\s+|only\s+)?(?:el (?:estado|municipio) de\s+|the state of\s+|a\s+|en\s+|to\s+)?)[«\"']?" + _NAME),
    re.compile(r"(?i:\b(?:que|donde|con|where|with|make|com|o[nù]|avec|onde|faz)\s+(?:se vea\s+|se note\s+|el (?:estado|municipio) de\s+)?)[«\"']?" + _NAME +
               r"[»\"']?\s+(?i:(?:se vea|salga|quede|aparezca|tenga|lleve|has|est[eé]|looks?|is|appears?|to|pare[cç]a|soit|fique|como|muy)?\s*(?:flot\w*|flut\w*|float\w*|despegad\w*|(?:la |una )?(?:orilla|borde|esquina) (?:se )?(?:despeg|desprend)\w*|a? ?peel\w*|elevad\w*|eleve|levantad\w*|raised|hundid\w*|sunken|"
               r"resaltad\w*|highlighted|a color|en color|in colou?r|sur[eé]lev\w*|afundad\w*|enfonc\w*|con (?:la |una )?(?:banda|franja)))"),
)


def style_in(n):
    """Estilo dibujado que pide la frase normalizada, «john nelson» o None."""
    if S.NELSON.search(n):
        return "john nelson"
    m = _STYLE.search(n)
    if not m:
        return None
    word = m.group(0)
    if "bathymetr" in word or "batimetr" in word or "marino" in word or "del mar" in word:
        return "marino"
    if re.search(r"parque|national|wpa", word):
        return "cartel"
    if re.search(r"tesoro|treasure|tesouro|tresor|lord of", word):
        return "fantasia"
    if re.search(r"plume", word):
        return "plumilla"
    if re.search(r"palabras|letras|nombres|words|letters|names", word):
        return "tipografico"
    if re.search(r"\bmain\b|\bmao\b|crayon|croqui|esboco", word):
        return "boceto"
    key = S.parse_style(word, default="")
    return key or None


def options(text, n, context=None):
    """Parámetros de design_map que dice la frase: {} si no trae nada de esto."""
    out = {}
    quoted = re.sub(r"[«\"“].*?[»\"”]", " ", n)     # lo que va entre comillas es un título, no un estilo
    symbols = _symbols(quoted, context)
    if symbols:
        out["symbols"] = symbols
        quoted = _strip_symbols(quoted)
    style = style_in(quoted)
    if style:
        out["style"] = style
    m = _VIEW.search(quoted)
    if m:
        out["view"] = S.parse_view(m.group("p") or "") if m.group("p") else "mundo" if m.group("m") else "globo"
    words = [g for m in _TEXTURE.finditer(quoted) for g in m.groups() if g]
    if words:                           # «textura de papel doblado»: manda el doblez
        word = next((w for w in words if not re.match(r"text|paper|papel", w)), words[0])
        out["texture"] = "arrugado" if re.search(r"arrug", word) else "doblado" if re.search(r"fold|crease|plis|dobl", word) else \
            S.parse_texture(word) or "gastado"
    if _OBLIQUE.search(quoted):
        out["oblique"] = True
    m = _BARS.search(quoted)
    if m:
        f = re.search(r"\b(?:campo|field|champ) [«\"']?(\w+)", quoted[m.end():])
        out["timeline"] = f.group(1) if f else "sí"
    m = _SIZE.search(quoted)
    if m:
        out["size_by"] = m.group("f")
    place = next((p for p in (rx.search(text) for rx in _PLACE) if p), None)
    if place:
        name = place.group("p").strip(" .'")
        if normalize(name).split()[0] not in ("instagram", "facebook", "owen", "qgis"):
            out["focus"] = name
    for key, rx in _FX:
        if rx.search(quoted) and (out.get("focus") or key == "despegado" or key in ("desenfoque", "gris") and re.search(r"\b%s\b" % _REST, quoted)
                                  or re.search(r"\befecto\b", quoted)):
            out["focus_effect"] = key
            break
    return out


def _strip_symbols(n):
    for _k, rx in _SYMBOL:
        n = rx.sub(" ", n)
    return n


def _symbols(n, context):
    """«Municipios en punto de cruz y Ríos que se ensanchan» → «cruz:Municipios, rio:Ríos»; sin capa cerca, sólo la simbología."""
    from ..core import gis_knowledge as gk
    layers = gk.context_layers(context) if context else []
    out, start = [], 0
    hits = sorted((m.start(), m.end(), k) for k, rx in _SYMBOL for m in [rx.search(n)] if m)
    for i, (a, b, key) in enumerate(hits):
        if a < start:
            continue                        # «punteado» dentro de otra
        end = hits[i + 1][0] if i + 1 < len(hits) else len(n)
        before, after = n[start:a], re.split(r"[,;.]| y | and | e | et ", n[b:end], maxsplit=1)[0]
        named = gk.mentioned_layers(before, layers) or gk.mentioned_layers(after, layers)
        if len(named) > 1:                  # la que está más cerca
            named = sorted(named, key=lambda l: before.rfind(normalize(l["name"])))[-1:]
        kinds = S.SYMBOLS[key][0].split()
        named = [l for l in named if l["kind"] in kinds]
        out.append(key + (":" + named[0]["name"] if named else ""))
        start = b
    return ", ".join(out) or None


def drawn_map(text, n):
    """¿Pide un mapa dibujado (con estilo, papel, vista del planeta…) y no bajar datos?"""
    return bool(re.search(r"\b(?:mapas?|maps?|cartes?)\b", n)) and not re.search(r"\b(?:descarg|baja|download|baix|telecharg)\w*", n) and \
        bool(set(options(text, n)) - {"focus", "size_by"})


def to_text(a):
    """Frase en español con esas opciones."""
    out = ""
    style = a.get("style")
    if style:
        out += " como los de John Nelson" if style == "john nelson" else " estilo %s" % style
    for part in str(a.get("symbols") or "").split(","):
        key, _s, layer = part.strip().partition(":")
        if key in _SYMBOL_TEXT:
            out += (" con %s" % layer if layer else " con") + " " + ("que " if key == "rio" else "en " if layer else "") + _SYMBOL_TEXT[key]
    if a.get("view"):
        out += {"globo": " en un globo", "mundo": " en planisferio"}.get(a["view"], " desde el %s" % a["view"])
    if a.get("texture"):
        out += {"vineta": " con viñeta", "papel": " con textura de papel"}.get(a["texture"], " en papel %s" % a["texture"])
    if a.get("oblique"):
        out += " con relieve oblicuo"
    if a.get("timeline"):
        out += " con barras por año" + ("" if a["timeline"] == "sí" else " del campo %s" % a["timeline"])
    if a.get("size_by"):
        out += " con tamaño según %s" % a["size_by"]
    if a.get("focus"):
        out += " resaltando %s" % a["focus"]
    if a.get("focus_effect"):
        out += " con efecto %s" % a["focus_effect"]
    return out
