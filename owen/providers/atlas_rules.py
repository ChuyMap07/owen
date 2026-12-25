"""Mapas en serie y dashboards con el atlas (2.56.0), con CUALQUIER capa: «un mapa por cada municipio», «mapas de los 10
municipios más poblados», «divide la cuenca en 12 hojas», «un dashboard de las colonias con las escuelas», «exporta el
atlas en PDF», «el dashboard en estilo oscuro».

`_read` saca de la frase qué se recorre, con qué datos y cómo se ve; `_plan_for` arma los pasos: si la capa está en el
proyecto se usa, y si no, para estados, municipios, localidades y AGEB primero se baja de INEGI (Marco o Censo). Entiende
es/en/pt/fr directamente; `to_spanish_phrase` deja la forma canónica en español."""

import re

from ..core import censo, marco
from ..core import gis_knowledge as gk
from ..core.text import normalize
from . import layout_rules as LR

_EACH = r"(?:(?:por|para|de|en|a) cada|cada|(?:for|per|of) (?:each|every)|each|every|(?:para|por|de) cada|(?:par|pour|de) chaque|chaque)"
_PAGE = (r"(?:mapas?|laminas?|planos?|pdfs?|paginas?|hojas?|fichas?|croquis|maps?|pages?|sheets?|cartes?|planches?|folhas?|feuilles?|"
         r"layouts?|atlas)")
_DASH = re.compile(r"\b(?:dashboards?|dash ?boards?|tableros?(?! de (?:ajedrez|anuncios))|cuadros? de mando|"
                   r"panel(?:es)? (?:de |con )(?:control|indicadores|datos|estadistic\w*|cifras|informacion)|infografias?|"
                   r"infographics?|scoreboards?|painel(?: de \w+)?|paineis|infograficos?|tableaux? de bord|infographies?)\b")
_ATLAS = re.compile(r"\batlas\b(?! (?:de|del|of|do|des) (?:riesgos?|peligros?|risks?|hazards?|riscos?|risques?))")
_STYLE_ATLAS = re.compile(r"\b(?:estilo|tipo|modo|style|tema|theme) (?:de |d')?atlas\b|\batlas[- ]style\b")
_SERIES = re.compile(r"\b(?:mapas?|laminas?|maps?|cartes?|planos?)\s+(?:en|por|de forma|de manera)\s+(?:serie|masa|masiv\w*|lotes?|automatic\w*)\b|"
                     r"\bseries? (?:de|of) (?:mapas|laminas|maps|cartes|planos)\b|\bmap series\b|\bmapas (?:masivos|seriados)\b|"
                     r"\bbatch (?:of )?maps\b|\bcartes en serie\b")
_PER = re.compile(r"\b(?:un[ao]?|an?|une)?\s*%s\b(?:\s+[\w-]+){0,5}?\s+%s\s+(?P<u>[^\W\d_]+(?: electoral(?:es)?)?)" % (_PAGE, _EACH))
_PER2 = re.compile(r"\b(?:por|para|de|en|for|per|par|pour) (?:cada|each|every|chaque)\s+(?P<u>[^\W\d_]+)\b[ ,]+(?:.{0,30}\b)?"
                   r"(?:un[ao]?|an?|une|su|its|son|sa|seu)\s+%s\b" % _PAGE)
_ONE_EACH = re.compile(r"\b%s\b[^.;]{0,40}?,?\s*(?:un[ao]?|one|um[a]?|une?)\s+%s\s+(?P<u>[^\W\d_]+)" % (_PAGE, _EACH))
_FICHA = re.compile(r"\b(?:fichas?|fact ?sheets?|reportes?|cedulas?)\b(?:\s+(?:informativas?|estadisticas?|descriptivas?|tecnicas?|resumen))?\s+"
                    r"(?:%s|por|para|by|per|of|par)\s+(?P<u>(?:municip|estado|localid|coloni|ageb|barrio|distrit|cuenca|seccion|region|zona|state|"
                    r"commune|parcel|predio)\w*)" % _EACH)
_PDF_BY = re.compile(r"\b(?:pdfs?|mapas?|laminas?|maps?) (?:individuales? |separados? |independientes? )(?:por|para|de|of|for|by|par) "
                     r"(?:cada |los |las |each |chaque )?(?P<u>[^\W\d_]+)|\bpdf por (?P<u2>[^\W\d_]+)")
_ALL = re.compile(r"\b(?:mapas|laminas|maps|cartes|planos) (?:de|of|des|dos|das|for) (?:tod[oa]s|all|toutes?|tous) "
                  r"(?:(?:los|las|the|les|os|as) )?(?P<u>[^\W\d_]+)")
_NUM_WORD = {"dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "doce": 12,
             "quince": 15, "veinte": 20, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "ten": 10, "twelve": 12, "dez": 10,
             "dix": 10, "cinq": 5, "quatre": 4, "quatro": 4, "deux": 2, "trois": 3, "twenty": 20, "dois": 2, "duas": 2}
_N = r"(?P<n>\d{1,3}|%s)" % "|".join(_NUM_WORD)
_TOP = re.compile(r"\b(?:(?:los|las|the|os|as|les|cada un[oa] de los|cada una de las)\s+)?%s\s+(?P<u>[^\W\d_]+)\s+(?:(?:con|with|com|avec)\s+)?"
                  r"(?P<d>mas|menos|mayor(?:es)?|menor(?:es)?|most|least|mais|maior(?:es)?|les plus|les moins|plus de|the (?:most|highest|"
                  r"lowest|largest)|highest|lowest|largest)\s+(?P<f>.+)" % _N)
_TOP2 = re.compile(r"\b(?:the )?(?:top|primer[oa]s)\s+%s\b" % _N)
_TOP3 = re.compile(r"\bthe %s (?P<d>most|least|largest|smallest) (?P<f>populated|populous|big|large)?\s*(?P<u>[^\W\d_]+)" % _N)
_GRID = re.compile(r"\b(?:divid\w*|divis\w*|parte\w*|parti\w*|separa\w*|corta\w*|split|cut|break|decoup\w*|diviser?|reparte\w*|tesel\w*)\b.*?"
                   r"\b(?:en|in|into|em|por)\s+(?:un[ao]s? )?(?:%s\s+)?(?:hojas|laminas|cuadros|mapas|paginas|partes|cuadrantes|sheets|"
                   r"tiles|maps|pages|folhas|feuilles|planches)\b" % _N)
_COVER = re.compile(r"\b(?:hojas|laminas|mapas|planos|sheets|maps|folhas|feuilles|planches)\b.*?\b(?:que cubran|para cubrir|que cubra|covering|"
                    r"to cover|que cubram|cobrindo|qui couvrent|pour couvrir)\b")
_EXPORT = re.compile(r"\b(?:exporta\w*|export\w*|guarda\w*|saca\w*|imprime\w*|save|print|salve|salva|enregistre\w*|imprim\w*)\b")
_EXISTING = re.compile(r"\bl'atlas\b|\b(?:el|mi|este|ese|del|al|the|my|this|o|meu|esse|le|mon|ce)\s+(?:atlas|dashboard|tablero|panel(?: de \w+)?|"
                       r"infografia|painel|tableau de bord|cuadro de mando)\b|"
                       r"\b(?:los|las|tod[oa]s (?:los|las)|mis|the|all (?:the )?|os|as|les|toutes les|todas as)\s*(?:mapas|laminas|paginas|hojas|maps|pages|"
                       r"cartes)(?: del atlas| del dashboard| en serie| of the atlas| do atlas| de l'atlas)?\b")
_MAKE = re.compile(r"\b(?:%s|automatiza\w*|automate|automatis\w*|convierte\w*|vuelve\w*|turn|transforma\w*|pasa\w*|saca\w*|puedes|construye\w*|"
                   r"exporta\w*|export\w*|imprime\w*|muestra\w*|muestrame|resume\w*|show|can you|mostre|montre\w*|divid\w*)\b" % LR._MAKE[3:-1])
_CONVERT = re.compile(r"\b(?:convierte\w*|vuelve\w*|transforma\w*|pasa\w*|haz\w*|turn|convert\w*|converta)\b.*\b(?:layout|mapa|diseno)\b.*"
                      r"\b(?:en|como|into|to|em|en un)\s+(?:un |an )?atlas\b|\b(?:vuelve\w*|haz\w*|pon\w*) (?:un )?atlas (?:mi|el|al|este) (?:layout|mapa|diseno)\b")
_SKIP = re.compile(r"\b(?:que es|what is|o que e|qu'?est-ce|que son|como (?:hago|puedo|se|funciona)|how (?:do|can|to)|para que sirve|"
                   r"practica|ejercicio para|gifs?|videos?|animaci\w*|animat\w*|animad\w*|climogramas?|perfil(?:es)?|"
                   r"revis\w*|corrig\w*|descarga (?:la|las) cartas?|complemento|plugin|power ?bi|qfield|borra\w*|elimina\w*)\b")
_TIME = re.compile(r"\b(?:cada|each|every|chaque|per)\s+(?:ano|mes|dia|semana|hora|fecha|periodo|year|month|day|week|date|annee|mois|jour)\b")
_REFRESH = re.compile(r"\b(?:actualiza\w*|refresca\w*|rehaz\w*|vuelve a hacer|update|refresh|redo|atualiz\w*|refa\w*|mets a jour)\b")
_UNITS_ANY = re.compile(r"^(?:un[oa]|entidad(?:es)?|elementos?|poligonos?|registros?|objetos?|features?|one|capa|zonas?|areas?|sitios?|"
                        r"lugar(?:es)?|fila|renglon|element|polygone?s?|entite|feicao)$")
_LEVEL_OF = (("municipios", r"^(?:municip\w*|alcaldia\w*|commune\w*|count(?:y|ies))$"),
             ("estados", r"^(?:estados?|states?|etats?)$"),
             ("localidades", r"^(?:localidad\w*|localit\w*|poblados?|localidade\w*)$"),
             ("ageb", r"^agebs?$"), ("manzanas", r"^(?:manzanas?|quarteir\w*|ilots?)$"))
_UNIT_ES = {"municipios": "municipio", "estados": "estado", "localidades": "localidad", "ageb": "AGEB", "manzanas": "manzana"}
_ONLY = re.compile(r"(?<!un )(?<!en )\b(?:s[oó]lo|solamente|[uú]nicamente|only|just|apenas|somente|seulement|uniquement)\s+(?:(?:de|para|con|for|of|pour|"
                   r"las? de|los? de|incluye|muestra)\s+)?(?P<l>.+)$", re.I)
_ONLY_FEATURE = re.compile(
    r"\b(?:solo|solamente|unicamente|only|apenas|seulement)\s+(?:se vea |muestre |el |la |the |o |a |le |l'|su |ese |esa |cada )+"
    r"(?:poligono|entidad|municipio|estado|colonia|cuenca|zona|lugar|area|territorio|feature|municipality|commune)\b|"
    r"\b(?:sin|ocult\w+|quit\w+|borr\w+|apag\w+|without|hide|hiding|sem|sans|masqu\w+) (?:lo de |lo que (?:esta|queda) |el resto|los vecinos|"
    r"(?:lo |los )?demas|(?:the )?(?:rest|neighbou?rs|outside)|o resto|os vizinhos|le reste|les voisins)|\brecortad[oa]s? (?:al?|por|con)\b")
_NO_HL = re.compile(r"\bsin resaltar\b|\bno resaltes\b|\bwithout highlight\w*|\bsem destacar\b|\bsans surligner\b")
_SAME = re.compile(r"\b(?:(?:a )?la misma escala|misma escala|una sola escala|escala (?:fija|unica|igual)|same scale|mesma escala|meme echelle)\b")
_ONE_FILE = re.compile(r"\b(?:un solo|un unico|un mismo|a single|one single|um unico|um so|un seul|single|one)\s+(?:pdf|archivo|file|arquivo|fichier|documento)\b"
                       r"|\btodo junto\b|\bjuntos\b|\ben un pdf\b|\bpdf con tod[oa]s\b")
_MANY_FILES = re.compile(r"\b(?:por separado|separad[oa]s|individual(?:es)?|independientes|separate(?:ly)?|separes?|"
                         r"(?:un|uno|one|um|un fichier|un archivo|cada uno) (?:pdf |png |jpg |archivo |file |arquivo )?(?:por|para|per|for|each|par|pour) "
                         r"(?:cada |each |every |chaque )?(?:uno|una|pagina|page|municipio|estado|mapa|map)|pdfs por|un pdf por cada)\b")
_FORMAT = re.compile(r"\b(pdfs?|pngs?|jpe?gs?|svgs?|imagen(?:es)?|images?|imagens|fotos?)\b")
_SUMMARY = re.compile(r"\b(?:en )?(?:una|un|one|a|uma|une)\s+(?:sola|single|unica|so|seule)\s+(?:hoja|pagina|lamina|page|sheet|folha)\b|"
                      r"\b(?:resumen|resumido|general|resume|summary|overview|overall|resumo|geral)\b|\bde toda la capa\b|\bun solo (?:dashboard|tablero)\b")
_CHARTS = (("linea", r"(?:grafic\w+ |chart |graphique )?(?:de |en |a )?lineas?(?= |$|,)(?! (?:de costa|ferrea|electrica|de transmision))|evolucion|"
                     r"tendencias?|line (?:chart|graph)|linha|evolution|evolucao"),
           ("dona", r"donas?|donut|doughnut|(?:grafic\w+|chart|diagrama|graphique)\s+(?:de |en )?(?:pastel|pay|pie|pizza|circular(?:es)?|anillo)|pie chart|pizza|camembert"),
           ("barras", r"barras?(?! de escala)|bar (?:chart|graph)|columnas?|barres"),
           ("ranking", r"ranking|clasificacion|(?:los |las )?(?:mas altos|primeros lugares)|classement"),
           ("tabla", r"tablas?(?! de atributos)|table|tabela|tableau(?! de bord)"),
           ("categorias", r"por (?:categoria|tipo|clase)s?|by (?:category|type)|por categoria|par (?:categorie|type)"))
_STOP = (r"\s+(?:con (?:estilo|titulo|el titulo|la misma)|en (?:estilo|modo|pdf|png|jpg|vertical|horizontal|un|una|tamano|hoja|formato)|"
         r"estilo|titulad\w*|a escala|escala|tamano|vertical|horizontal|y (?:exporta|guarda|expor|que|resalta|usa|ponle)\w*|para (?:imprimir|instagram|"
         r"redes|presentacion)|in (?:pdf|png|dark|a)|and (?:export|save)\w*|et exporte\w*|e exporte\w*|with (?:title|style)|style|"
         r"del layout|que se\b|por cada|elaborad\w*|hech[oa] por|usando|using)\b")


# ------------------------------------------------------------------ partes de la frase
def _count(m):
    v = m.group("n") if m and m.groupdict().get("n") else None
    return None if v is None else int(v) if v.isdigit() else _NUM_WORD.get(v)


def _cut(text):
    """El texto hasta donde empieza otra cosa («… en PDF», «… con estilo oscuro»)."""
    n = normalize(text)
    if len(n) == len(text):
        m = re.search(_STOP, n)
        if m:
            text = text[:m.start()]
    else:
        m = re.search(_STOP, text, re.I)
        text = text[:m.start()] if m else text
    return text.strip(" ,.;:")


def _list(text):
    quoted = re.findall(r"[«\"“]([^»\"”]{2,60})[»\"”]", text)
    if quoted:
        return quoted
    parts = [re.sub(r"^(?:y|e|and|et|el|la|los|las|de|the|municipios? de|estados? de|municipio|estado)\s+", "", p.strip(), flags=re.I)
             for p in re.split(r"\s*[,;]\s*|\s+(?:y|e|and|et|&)\s+", _cut(text))]
    return [p.strip(" «»\"“”.") for p in parts if len(p.strip(" «»\"“”.")) > 1]


def _layouts(context):
    return re.findall(r"^\s*- layout '(.+?)'(.*)$", context or "", re.M)


def _made(n, context, kind=None):
    """Nombre del atlas o dashboard que ya existe y del que habla la frase (el último si no lo nombra)."""
    boards = [name for name, rest in _layouts(context) if ", dashboard" in rest or re.match(r"(?i)dashboard\b", name)]
    have = [name for name, rest in _layouts(context) if ", atlas" in rest or name in boards or re.match(r"(?i)atlas\b", name)]
    named = [x for x in have if normalize(x) in n]
    if named:
        return max(named, key=len)
    want = boards if kind == "dashboard" else [x for x in have if x not in boards] if kind == "atlas" else have
    return (want or (have if kind != "dashboard" else []) or [None])[-1]


def _level(word):
    return next((lv for lv, rx in _LEVEL_OF if word and re.match(rx, word)), None)


def _stem(word):
    word = normalize(word)
    for end in ("iones", "es", "s"):
        if word.endswith(end) and len(word) - len(end) >= 4:
            return word[:-len(end)] + ("ion" if end == "iones" else "")
    return word


def _for_unit(unit, layers):
    """Capas del proyecto cuyo nombre dice esa unidad («colonia» → «Colonias de Reynosa»)."""
    stem = _stem(unit)[:9]
    level = _level(unit)
    rx = dict((lv, r.strip("^$")) for lv, r in _LEVEL_OF).get(level)
    out = []
    for l in layers:
        words = re.findall(r"[^\W\d_]+", normalize(l["name"]))
        if any(w.startswith(stem) or (rx and re.fullmatch(rx, w)) for w in words):
            out.append(l)
    # «Estados y municipios»… o «Ríos por municipio»: gana la que EMPIEZA con la unidad
    first = [l for l in out if normalize(l["name"]).startswith(stem)]
    return first or out


def _state_filter(layer, fields, cve):
    """Expresión que deja sólo lo de un estado en una capa de varios, o None si no hace falta o no se puede."""
    for name, _t in fields.get(layer["id"], []):
        n = normalize(name)
        if n in ("cve_ent", "cveent", "ent", "entidad_cve", "cve_estado"):
            return '"%s" = \'%s\'' % (name, cve)
        if n in ("cvegeo", "cve_geo"):
            return 'left("%s", 2) = \'%s\'' % (name, cve)
        if n in ("nom_ent", "nomgeo_ent", "entidad", "estado", "nom_estado", "state"):
            return '"%s" ILIKE \'%s%%\'' % (name, marco.state(cve)["short"])
    return None


def _field(phrase, fields, name=""):
    """Campo que nombra la frase: por su nombre, por su tema del Censo o por la idea («más poblados»)."""
    from .lab_rules import _pop_field, field_in
    if not fields:
        return None
    exact = [f for f, _t in fields if re.search(r"(?<![\w])%s(?![\w])" % re.escape(normalize(f)), normalize(phrase))]
    if exact:
        return max(exact, key=len)
    cols = {c.upper(): f for f, _t in fields for c in (f,)}
    for c in censo.variables_in(phrase):
        if c in cols and c != "POBTOT":
            return cols[c]
    if re.search(r"\b(?:pobla\w*|habitant\w*|popul\w*|gente|people|peupl\w*|personas)\b", normalize(phrase)):
        found = cols.get("POBTOT") or _pop_field(fields)
        if found:
            return found
    if re.search(r"\b(?:grandes?|extens\w*|superficie|area|largest|biggest|smallest|pequen\w*|chic[oa]s?|maiores|grands?|petits?)\b", normalize(phrase)):
        size = [f for f, t in fields if gk.is_numeric_type(t) and re.search(r"^(?:area|sup(?:erf\w*)?|shape_?area|st_area\w*|hect\w*|has?|km2)(?:_|$)|_(?:km2|ha)$",
                                                                          normalize(f))]
        return size[0] if size else "$area"
    return gk.concept_field(fields, phrase) or gk.field_for(fields, phrase) or field_in(phrase, fields, name, numeric=True)


def _title_of(text):
    t = re.sub(r"(?i)\b(?:capa|layer|camada|couche|campo|field|champ|s[oó]lo|only|layout)\s+(?:«[^»]*»|\"[^\"]*\"|“[^”]*”)(?:\s*[,y]\s*(?:«[^»]*»|\"[^\"]*\"))*",
               " ", text)
    # «con el título Municipio de {NOMGEO}»: LR._title corta en «de»
    m = re.search(r"\b(?:con (?:el )?t[ií]tulo|titulad[oa]s?|que diga[n]?|que se llame[n]?|titled|with (?:the )?title|com o t[ií]tulo|"
                  r"avec le titre|intitul[eé]e?s?)\s*:?\s*[«\"“]?(?P<t>[^»\"”,;]+)", t, re.I)
    if m:
        out = m.group("t")
        cut = re.search(r"(?i)\s+(?:en (?:pdf|png|estilo|vertical|horizontal|tama[nñ]o)|estilo|a escala|y (?:exp|guard)\w*|and (?:export|save)\w*|"
                        r"con (?:estilo|la|los|las)|tama[nñ]o|s[oó]lo)\b", out)
        return (out[:cut.start()] if cut else out).strip(" .") or None
    return None


def _look(text, n):
    """Estilo, hoja, orientación y autor, comunes a los mapas en serie y a los dashboards."""
    from ..core.map_style import parse_screen, parse_style
    out = {}
    m = re.search(r"\b(?:%s)" % LR._STYLE, n)
    if m and not re.search(r"\b(?:grafic\w+|diagrama|chart) (?:de |en )?%s" % re.escape(m.group(0)), n):
        out["style"] = parse_style(next(g for g in m.groups() if g))
    from .art_rules import style_in
    if "style" not in out and style_in(n):
        out["style"] = style_in(n)
    m = re.search(r"\b%s\b" % LR._SCREEN, n)
    if m and parse_screen(m.group("w")):
        out["size"] = parse_screen(m.group("w"))[0]
    else:
        m = LR._PAPER_RX.search(n)
        if m and not re.search(r"\bcarta (?:topografica|geologica)", n):
            out["size"] = {"letter": "carta", "tabloid": "doble carta", "tabloide": "doble carta"}.get(m.group(1), m.group(1))
        m = LR._ORIENT_RX.search(n)
        if m:
            out["orientation"] = "horizontal" if m.group(1) in ("horizontal", "apaisado", "apaisada", "landscape", "paisagem",
                                                                "paysage") else "vertical"
    m = LR._AUTHOR_RX.search(text)
    if m and not re.match(r"(?i)(?:la|el|the|a|o|le|cada|page|p[aá]gina|municip\w*|estados?|state)\b", m.group("a").strip()):
        out["author"] = m.group("a").strip()
    title = _title_of(text)
    if title:
        out["title"] = title
    return out


def _output(n, default_single):
    """{format, single_pdf} si la frase pide archivos; {} si no."""
    m = _FORMAT.search(n)
    if not m and not _EXPORT.search(n):
        return {}
    word = (m.group(1) if m else "pdf").rstrip("s")
    fmt = "pdf" if word == "pdf" else "jpg" if word in ("jpg", "jpeg", "foto") else "svg" if word == "svg" else "png"
    out = {"format": fmt}
    if fmt == "pdf":
        out["single_pdf"] = False if _MANY_FILES.search(n) else True if _ONE_FILE.search(n) else default_single
    return out


def _charts(n):
    return [k for k, rx in _CHARTS if re.search(r"\b(?:%s)\b" % rx, n)]


# ------------------------------------------------------------------ lectura completa
def _read(text, n, context):
    """dict con todo lo que pidió la frase, o None si no es de aquí."""
    if _SKIP.search(n) or _TIME.search(n) or n.endswith("?") and not re.match(r"^\W*(?:me |puedes|podrias|can you|could you|peux|pode)", n):
        return None
    ficha = _FICHA.search(n) if not re.search(r"\b(?:captur\w*|fotos?|campo|qfield|levantamiento)\b", n) else None
    dash = _DASH.search(n) or ficha
    per = ficha or _PER.search(n) or _PER2.search(n) or _PDF_BY.search(n) or _ALL.search(n) or _ONE_EACH.search(n)
    atlas = _ATLAS.search(n) and not _STYLE_ATLAS.search(n)
    series = _SERIES.search(n)
    grid = _GRID.search(n) or (_COVER.search(n) if LR._SCALE_RX.search(n) else None)
    top = _TOP.search(n) or _TOP3.search(n)
    # «mapas de los 10 municipios más poblados» (en plural) son una serie; «un mapa de los 10…» es uno solo
    many = top and re.search(r"\b(?:mapas|laminas|fichas|maps|cartes|planos)\b", n)
    if not (dash or per or atlas or series or grid or many):
        return None
    unit = None
    if per:
        unit = per.groupdict().get("u") or per.groupdict().get("u2")
    if not unit and dash:
        m = re.search(r"\b(?:por|para|de|en|for|per|of|par|pour|by)\s+(?:cada|each|every|chaque)\s+([^\W\d_]+)", n) or \
            re.search(r"\b(?:por|by|par)\s+(municipios?|estados?|localidad(?:es)?|agebs?|colonias?|municipality|state|municipalit\w+|commune|etat)\b", n)
        unit = m.group(1) if m else None
    if not unit and (atlas or series):
        m = re.search(r"\b(?:por|de (?:tod[oa]s )?(?:los|las)|para (?:los|las)|by|of (?:the|all)|for (?:the|all)|par|des|dos|das)\s+(?!10\b)([^\W\d_]{4,})", n)
        unit = m.group(1) if m else None
        if unit and _FORMAT.match(unit) or unit in ("serie", "lotes", "separado", "medio", "favor"):
            unit = None
    if unit == "uno" or unit == "una" or unit == "one" or unit == "um" or unit == "uma":
        m = re.search(r"\b(%s)\b" % "|".join(rx.strip("^$") for _l, rx in _LEVEL_OF), n)
        unit = m.group(1) if m else unit
    o = {"kind": "dashboard" if dash else "atlas", "unit": unit, "clear": bool(per or series)}
    if grid and not dash:
        o["grid"] = _count(grid) if grid.re is _GRID and _count(grid) else 0
    o.update(_look(text, n))
    m = LR._SCALE_RX.search(n) or LR._SCALE_WORD.search(n)
    if m and not dash and (LR._int(m.group(1)) or 0) >= 500:
        o["scale"] = LR._int(m.group(1))
    if _SAME.search(n) and "scale" not in o:
        o["same_scale"] = True
    if _ONLY_FEATURE.search(n):
        o["only_feature"] = True
    if _NO_HL.search(n):
        o["highlight"] = False
    if top:
        o["top"] = _count(top)
        o["down"] = bool(re.search(r"^(?:menos|menor|least|les moins|the lowest|lowest|smallest)|\b(?:pequen\w*|chic[oa]s?|baj[oa]s?|petits?)\b", "%s %s" % (top.group("d"), top.group("f") or "")))
        o["by_text"] = _cut((top.group("d") + " " + (top.group("f") or "")).strip())
        if not unit or _UNITS_ANY.match(unit):
            o["unit"] = top.group("u")
    elif _TOP2.search(n):
        o["top"] = _count(_TOP2.search(n))
        m = re.search(r"\b(?:por|segun|en|by|in|par|selon) (?P<f>[^,.]+)", n[_TOP2.search(n).end():])
        if m:
            o["by_text"] = _cut(m.group("f"))
    m = _ONLY.search(text)
    if m and not o.get("only_feature") and not re.match(r"(?i)\s*(?:pdf|png|archivo|file|hoja|p[aá]gina|dashboard|tablero|se\b|una?\b|escala)", m.group("l")):
        names = _list(m.group("l"))
        if names and all(len(x) < 60 for x in names):
            o["names"] = names
    if dash:
        if _SUMMARY.search(n):
            o["summary"] = True
        kinds = _charts(n)
        if kinds:
            o["charts"] = kinds
    o["out"] = _output(n, bool(dash))
    return o


def _layer_word(text):
    """La capa dicha con todas sus letras: «de la capa X»."""
    m = re.search(r"\b(?:capa|layer|camada|couche)\s+(?:[«\"“](?P<q>[^»\"”]+)[»\"”])", text, re.I)
    return m.group("q").strip() if m else None


def _pick(o, text, n, context):
    """(capa que se recorre, las demás nombradas, pregunta)."""
    layers = [l for l in gk.context_layers(context) if l["kind"] in ("polygon", "line", "point")] if context else []
    if not layers:
        return None, [], None
    said = _layer_word(text)
    if said:
        hit = [l for l in layers if normalize(l["name"]) == normalize(said)]
        if hit:
            rest = n.replace(normalize(said), " ")
            return hit[0], [l for l in gk.mentioned_layers(rest, layers) if l is not hit[0]], None
    clean = n
    for bit in [o.get("title")] + (o.get("names") or []):
        if bit:
            clean = clean.replace(normalize(bit), " ")
    clean = _DASH.sub(" ", _ATLAS.sub(" ", clean))
    named = gk.mentioned_layers(clean, layers)
    whole = [l for l in named if normalize(l["name"]) in n]
    unit = o.get("unit")
    cover = None
    if unit and not _UNITS_ANY.match(unit):
        fit = _for_unit(unit, layers)
        full = [l for l in fit if normalize(l["name"]) in n]
        fit = full or fit
        if len(fit) > 1:
            shapes = [l for l in fit if l["kind"] == "polygon"]
            fit = shapes or fit
        if len(fit) > 1:
            act = gk.active_layer(context)
            cves = [c for c in marco.states_in(n) if c != "00"]
            by_state = [l for l in fit if cves and normalize(marco.state(cves[0])["short"]) in normalize(l["name"])]
            fit = by_state or [l for l in fit if l["id"] == act] or fit
        if len(fit) > 1:
            return None, [], "¿Con cuál capa hago las páginas? Encontré varias: %s." % ", ".join("«%s»" % l["name"] for l in fit[:6])
        cover = fit[0] if fit else None
        if cover is None and whole and o["kind"] == "atlas" and not _level(unit):
            cover = whole[0]
    else:
        shapes = [l for l in whole if l["kind"] == "polygon"] or [l for l in named if l["kind"] == "polygon"]
        cover = (shapes or whole or named or [None])[0]      # «de las colonias con las escuelas»: se recorren los polígonos
        if cover is None and (unit or o.get("grid") is not None or not _named_theme(o, n)):
            act = gk.active_layer(context)
            cover = next((l for l in layers if l["id"] == act and (l["kind"] == "polygon" or o["kind"] == "dashboard")), None)
            if cover is None:
                shapes = [l for l in layers if l["kind"] == "polygon"]
                cover = shapes[0] if len(shapes) == 1 else layers[0] if len(layers) == 1 else None
    rest = [l for l in named if l is not cover]
    return cover, rest, None


def _named_theme(o, n):
    """¿La frase habla de un dato o un lugar que se puede bajar (población, un estado)?"""
    return bool(marco.states_in(n) or censo.variables_in(n))


def _args(o, cover, fields):
    """Argumentos comunes de create_atlas / create_dashboard."""
    args = {"layer": cover}
    for k in ("title", "style", "size", "orientation", "author", "names", "scale", "same_scale", "only_feature", "summary",
              "charts", "grid", "highlight"):
        if o.get(k) is not None:
            args[k] = o[k]
    if o.get("top"):
        args["top"] = o["top"]
        by = _field(o.get("by_text") or "", fields, cover) if o.get("by_text") else None
        if by:
            args["by"] = ("-" if o.get("down") else "") + by
    if o.get("out"):
        args["export"] = True
        args.update(o["out"])
    return args


def _states(n, unit=None):
    """Estados nombrados. «cada estado de México» es el país, no el Estado de México."""
    cves = marco.states_in(n)
    if _level(unit or "") == "estados" and cves == ["15"]:
        return ["00"]
    return cves


def _download(o, n):
    """(paso de descarga, nombre de la capa que deja, campos que trae) para estados, municipios, localidades y AGEB, o
    una pregunta, o None si no hay de dónde bajarla."""
    level = _level(o.get("unit") or "")
    cves = _states(n, o.get("unit"))
    states = [c for c in cves if c != "00"]
    mexico = "00" in cves or bool(re.search(r"\b(?:mexico|pais|republica|nacional|country|pays)\b", n))
    cols = censo.variables_in(n)
    if o["kind"] == "dashboard" and not cols and level is None and not (states and re.search(r"\b(?:censo|census|municip\w*)\b", n)):
        if not states:
            return None
    if o["kind"] == "atlas" and level is None:
        return None
    level = level or "municipios"
    need_data = o["kind"] == "dashboard" or bool(cols) or bool(o.get("top"))
    if not states:
        if level == "estados" or mexico:
            if not need_data:
                return {"tool": "download_marco_geo", "args": {"levels": [level], "states": ["México"]}}, \
                    "%s de México" % marco.LEVELS[level][1], []
            from ..core import poblacion as P
            only = [c for c in cols if c != "POBTOT"]
            topic, var = P.topic_of(n) or "poblacion", None
            if topic in ("piramide", "urbana") or (only and topic == "poblacion"):
                topic, var = ("variable", only[0]) if only else ("poblacion", None)
            lv = level if level in ("estados", "municipios") else "municipios"
            args = {"topic": topic, "level": lv}
            if var:
                args["variable"] = var
            info = P.info(topic, var)
            name = P.title_for(topic, variable=var)
            if info.get("circles"):
                name += " — " + info["label"]
            return {"tool": "make_population_map", "args": args}, name, [("NOMBRE", "String"), ("POBTOT", "Real")] + \
                ([(var, "Real")] if var else [])
        if o["kind"] == "dashboard":
            return "¿De qué estado? No veo esa capa en el proyecto, pero puedo bajar los datos de INEGI: dime por ejemplo «un dashboard " \
                   "por cada municipio de Colima»."
        return "¿De qué estado? No veo esa capa en el proyecto, pero la puedo bajar de INEGI: dime por ejemplo «un mapa por cada " \
               "municipio de Colima»."
    if len(states) > 1:
        return "Hazlo de un estado a la vez: ¿empiezo con %s?" % marco.state(states[0])["short"]
    short = marco.state(states[0])["short"]
    if level == "estados":              # «un mapa por estado de Colima» no tiene sentido: sus municipios
        level = "municipios"
    if need_data:
        args = {"states": [short], "level": level}
        only = [c for c in cols if c != "POBTOT"]
        if o["kind"] == "dashboard":      # con que se pida «población» se ve mejor con hombres, mujeres y viviendas
            more = ["POBFEM", "POBMAS", "VIVTOT", "GRAPROES", "VPH_INTER"] if not only else ["POBTOT"]
            only = only + [c for c in more if c not in only]
        if only:
            args["variables"] = only
        census = censo.CENSUSES[0] if not isinstance(censo.CENSUSES, dict) else next(iter(censo.CENSUSES.values()))
        return {"tool": "download_census", "args": args}, censo.layer_name(level, short, census), \
            [("POBTOT", "Real")] + [(c, "Real") for c in only]
    return {"tool": "download_marco_geo", "args": {"states": [short], "levels": [level]}}, \
        "%s de %s" % (marco.LEVELS[level][1], short), []


def _existing(text, n, context):
    """Exportar, actualizar o cambiar el atlas/dashboard que ya está hecho."""
    dash, atlas = _DASH.search(n), _ATLAS.search(n) and not _STYLE_ATLAS.search(n)
    pages = _EXISTING.search(n)
    if not pages or _SKIP.search(n):
        return None
    kind = "dashboard" if dash else "atlas" if atlas else None
    name = _made(n, context, kind)
    if not name:
        return None
    tool = "create_dashboard" if _is_board(name, context) else "create_atlas"
    if _PER.search(n) and not re.search(r"\b(?:un|uno|one) (?:pdf|png|archivo|imagen|file)", n):
        return None
    if _EXPORT.search(n) and not re.search(r"\b(?:capa|layer)\b", n):
        out = _output(n, True)
        args = {"layout": name, "format": out.get("format", "pdf")}
        if args["format"] == "pdf":
            args["single_pdf"] = out.get("single_pdf", True)
        return {"steps": [{"tool": "export_atlas", "args": args}], "message": "Exporto todas las páginas."}
    if not (dash or atlas):
        return None
    if not re.search(r"\b(?:%s|cambia\w*|pon\w*|usa\w*|deja\w*|agrega\w*|anade\w*|que|solo|en|con|a|add|change|use|put|set|only|in|with|mude|"
                     r"adicione|ajoute\w*|mets)\b" % _REFRESH.pattern[5:-3], n):
        return None
    o = _look(text, n)
    m = LR._SCALE_RX.search(n)
    if m and tool == "create_atlas" and (LR._int(m.group(1)) or 0) >= 500:
        o["scale"] = LR._int(m.group(1))
    if tool == "create_atlas" and _SAME.search(n) and "scale" not in o:
        o["same_scale"] = True
    if tool == "create_atlas" and _ONLY_FEATURE.search(n):
        o["only_feature"] = True
    m = re.search(r"\bt[ií]tulo\b(?:\s+(?:de(?:l)?|al?)\s+(?:atlas|dashboard|tablero|panel))?\s*(?:a|por|que diga|:)?\s+(?P<t>.+)$|"
                  r"\btitle\b(?: of the (?:atlas|dashboard))?\s*(?:to|:)?\s+(?P<t2>.+)$", text, re.I)
    if m and "title" not in o and not re.search(
            r"\b(?:grande|chic[oa]|pequen\w*|centr\w*|color|rojo|azul|negrita\w*|letra|arriba|abajo|izquierda|derecha|fuente|bigger|smaller|"
            r"bold|red|blue|center\w*)\b", normalize(m.group("t") or m.group("t2"))):
        o["title"] = (m.group("t") or m.group("t2")).strip(" «»\"“”.")
    m = _ONLY.search(text)
    if m and not o.get("only_feature"):
        names = _list(m.group("l"))
        if names:
            o["names"] = names
    if tool == "create_dashboard":
        layers = [l for l in gk.context_layers(context) if l["kind"] != "raster"]
        plus = "+" if re.search(r"\b(?:agrega\w*|anade\w*|incluye\w*|suma\w*|tambien|add|include|also|adicione|ajoute\w*)\b", n) else ""
        add = [l["name"] for l in gk.mentioned_layers(n.replace(normalize(name), " "), layers)]
        if add and re.search(r"\b(?:agrega\w*|anade\w*|incluye\w*|con|suma\w*|add|include|adicione|ajoute\w*)\b", n):
            o["related"] = [plus + x for x in add]
        kinds = _charts(n)
        if kinds:
            o["charts"] = [plus + k for k in kinds]
        if _SUMMARY.search(n):
            o["summary"] = True
    if not o and not _REFRESH.search(n):
        return None
    return {"steps": [{"tool": tool, "args": dict(o, layout=name)}],
            "message": "Rehago el dashboard con ese cambio." if tool == "create_dashboard" else "Rehago el atlas con ese cambio."}


def _edit(text, n, context):
    """Cambio suelto («quita el norte del dashboard») sobre ese atlas o dashboard y no sobre otro layout."""
    from .edit_layout_rules import edit_intent
    name = _made(n, context, "dashboard" if _DASH.search(n) else "atlas")
    rest = re.sub(r"(?i)\s*\b(?:del|de|en|al|a|of|from|in|do|no|du|dans)\s+(?:el|la|mi|este|the|my|le)?\s*(?:atlas|dashboard|tablero|painel|"
                  r"tableau de bord)(?:\s+%s)?" % re.escape(name), "", text).strip()
    found = edit_intent(rest, normalize(rest), context) if rest and rest != text else None
    if found and found[0] == "plan":
        for s in found[1]["steps"]:
            s["args"]["layout"] = name
        return found
    return None


def atlas_intent(text, n, context=None):
    """("plan", …) con create_atlas, create_dashboard o export_atlas; pregunta si falta el lugar; None si no es de aquí."""
    if re.search(r"\bwada\b|\bsanzo\b|\b(?:combinacion|combinacao|combinaison|combination|paleta|palette) (?:n\w* )?\d", n):
        return _with_palette(text, n, context)
    return _intent(text, n, context)


def _with_palette(text, n, context):
    """La misma petición sin la paleta, y la paleta como parámetro: «un mapa por cada colonia con la combinación 45 de Wada»."""
    from .palette_rules import split
    if not (_DASH.search(n) or _ATLAS.search(n) or _PER.search(n) or _PER2.search(n) or _SERIES.search(n) or _GRID.search(n) or
            _ONE_EACH.search(n) or _TOP.search(n)):
        return None
    spec, rest = split(text, context)
    if spec is None:
        return None
    rn = normalize(rest)
    found = _intent(rest, rn, context)
    steps = found[1].get("steps") or [] if found else []
    if steps and steps[-1]["tool"] in ("create_atlas", "create_dashboard"):
        steps[-1]["args"]["palette"] = spec
        return found
    if found and found[0] != "plan":
        return found
    name = _made(n, context, "dashboard" if _DASH.search(n) else "atlas") if _EXISTING.search(n) and not found else None
    if not name:
        return None
    tool = "create_dashboard" if _is_board(name, context) else "create_atlas"
    return "plan", {"message": "Le pongo esos colores.", "steps": [{"tool": tool, "args": {"layout": name, "palette": spec}}]}


def _is_board(name, context):
    return bool(re.match(r"(?i)dashboard\b", name)) or any(x == name and ", dashboard" in rest for x, rest in _layouts(context))


def _intent(text, n, context=None):
    """Lo mismo, sin paletas."""
    found = _existing(text, n, context)
    if found:
        return "plan", found
    if _EXISTING.search(n) and (_DASH.search(n) or _ATLAS.search(n)) and _made(n, context) and not _PER.search(n) and \
            not _CONVERT.search(n):
        return _edit(text, n, context)          # «haz más grande el título del atlas»: lo atienden las reglas del layout
    o = _read(text, n, context)
    if not o or not (o.pop("clear") or _MAKE.search(n) or re.match(r"^\W*(?:un[ao]?s?|an?|une|mapas?|atlas|dashboards?|tableros?|panel|maps?|infografia)\b", n)
                     or o.get("grid") is not None):
        return None
    dash = o["kind"] == "dashboard"
    if not dash and not o.get("unit") and o.get("grid") is None and re.search(r"\b(?:exporta\w*|export\w*)\b", n) and _made(n, context):
        return None
    cover, rest, question = _pick(o, text, n, context)
    if question:
        return "ask_info", {"message": question}
    fields = gk.context_fields(context) if context else {}
    cves = [c for c in _states(n, o.get("unit")) if c != "00"]
    steps, extra = [], None
    if cover and cves and _level(o.get("unit") or "") not in (None, "estados") and \
            normalize(marco.state(cves[0])["short"]) not in normalize(cover["name"]):
        extra = _state_filter(cover, fields, cves[0])
        shorts = [normalize(marco.state(c)["short"]) for c in marco.states_in(cover["name"])]
        if shorts and shorts != ["mexico"]:
            cover, extra = None, None          # «Municipios de Jalisco» no sirve para Colima: se baja
    if cover and dash and _level(o.get("unit") or "") and censo.variables_in(n) and cves and not any(
            gk.is_numeric_type(t) and not re.match(r"(?i)(?:fid|id|cve\w*|objectid|shape\w*|area\w*|perim\w*)$", f)
            for f, t in fields.get(cover["id"], [])):
        cover = None                            # la capa sólo trae nombres: los datos vienen del Censo
    if cover:
        mine = fields.get(cover["id"], [])
        if o.get("top") and o.get("by_text") and not _field(o["by_text"], mine, cover["name"]) and _level(o.get("unit") or "") and cves \
                and re.search(r"pobla|popul|habit|peupl", o["by_text"]):
            cover = None                        # «los 10 más poblados» de una capa sin población: Censo
        else:
            args = _args(o, cover["name"], mine)
            if extra:
                args["filter"] = extra
    if not cover:
        got = _download(o, n)
        if isinstance(got, str):
            return "ask_info", {"message": got}
        if not got:
            return "ask_info", {"message": "¿De qué capa hago el dashboard? Dime una del proyecto, o un lugar "
                                "para bajar su Censo: «un dashboard de población de Colima»." if dash else
                                "¿Qué capa recorre el atlas (una página por entidad)?"}
        step, name, mine = got
        steps.append(step)
        args = _args(o, name, mine)
        if o.get("top") and "by" not in args:
            args["by"] = "POBTOT"
    if dash:
        if cover:
            wanted = []
            tail = re.search(r"\b(?:con|de|sobre|muestre\w*|with|of|about|showing|com|avec)\b(.+)$", _cut_look(n))
            if tail:
                for bit in re.split(r"\s*,\s*|\s+(?:y|e|and|et|con|with|de|of)\s+", tail.group(1)):
                    if bit.strip() and not any(l["name"] and normalize(l["name"]) == bit.strip() for l in [cover] + rest):
                        f = _field(bit, mine, cover["name"])
                        if f and f not in wanted and not re.search(r"^(?:nom|cve|name)", normalize(f)):
                            wanted.append(f)
            if wanted:
                args["fields"] = wanted
        if rest:
            args["related"] = [l["name"] for l in rest][:4]
    else:
        if o.get("grid") is not None and not _level(o.get("unit") or ""):
            args["grid"] = o["grid"]
        if rest and re.search(r"\b(?:con|with|com|avec|mostrando|que muestre\w*|showing)\b", n):
            args["layers"] = [args["layer"]] + [l["name"] for l in rest]
    names = [x for x, _r in _layouts(context) if not re.match(r"(?i)(?:atlas|dashboard)\b", x)]
    if not dash and _CONVERT.search(n) and names:
        args["layout"] = next((x for x in names if normalize(x) in n), names[-1])
    steps.append({"tool": "create_dashboard" if dash else "create_atlas", "args": args})
    if dash:
        message = "Bajo los datos y armo el dashboard." if len(steps) > 1 else "Armo el dashboard de «%s»." % args["layer"]
    elif o.get("grid") is not None:
        message = "Divido «%s» en hojas y hago un mapa de cada una." % args["layer"]
    else:
        message = "Bajo la capa y hago un mapa por cada entidad." if len(steps) > 1 else \
            "Hago un mapa por cada entidad de «%s»." % args["layer"]
    return "plan", {"message": message, "steps": steps}


def _cut_look(n):
    return re.split(r"\b(?:estilo|titulad\w*|con (?:el )?titulo|exporta\w*|en pdf|en png|solo|elaborad\w*|style|titled|export)\b", n)[0]


# ------------------------------------------------------------------ en/pt/fr
def to_spanish_phrase(text, context=None):
    """en/pt/fr → la petición canónica en español, con todo lo que se entendió."""
    n = normalize(text).replace("’", "'")
    found = atlas_intent(text, n, context)
    if not found or found[0] != "plan":
        return None
    steps = found[1]["steps"]
    last = steps[-1]
    a = last["args"]
    if last["tool"] == "export_atlas":
        return "exporta el atlas %s en %s%s" % (a["layout"], a["format"], "" if a.get("single_pdf", True) else " por separado")
    word = "dashboard" if last["tool"] == "create_dashboard" else "atlas"
    if a.get("layout") and "layer" not in a:
        out = "actualiza el %s %s" % (word, a["layout"])
    elif len(steps) > 1:
        first = steps[0]["args"]
        lv = (first.get("levels") or [first.get("level") or "municipios"])[0]
        place = (first.get("states") or ["México" if lv == "estados" else "la república"])[0]
        out = "haz un %s por cada %s de %s" % ("dashboard" if word == "dashboard" else "mapa", _UNIT_ES.get(lv, lv).lower(), place)
        vars_ = [c for c in censo.variables_in(n)]
        if vars_:
            out += " con " + " y ".join(censo.LABEL[c].lower() for c in vars_)
    elif a.get("layout"):
        out = "convierte el layout %s en un atlas de la capa «%s»" % (a["layout"], a["layer"])
    elif a.get("grid") is not None:
        out = "divide la capa «%s» en %s hojas" % (a["layer"], a["grid"] or "")
    else:
        out = "haz un %s de la capa «%s»" % (word, a["layer"])
        places = [c for c in _states(n) if c != "00"]
        if a.get("filter") and places:
            out = "haz un mapa por cada municipio de %s de la capa «%s»" % (marco.state(places[0])["short"], a["layer"])
    if a.get("top"):
        by = a.get("by") or "POBTOT"
        out += " de los %d elementos con %s %s" % (a["top"], "menor" if by.startswith("-") else "mayor", by.lstrip("-"))
    plus = any(x.startswith("+") for x in (a.get("related") or []) + (a.get("charts") or []))
    if plus:
        out = "agrega al dashboard %s" % a["layout"]
    extra = [x.lstrip("+") for x in a.get("related") or []] + [x for x in a.get("layers") or [] if x != a.get("layer")]
    if a.get("fields"):
        out += " con " + " y ".join(a["fields"])
    if extra:
        out += " con " + " y ".join(extra)
    if a.get("charts"):
        out += " con " + " y ".join({"linea": "linea", "dona": "dona", "barras": "barras", "tabla": "tabla", "ranking": "ranking",
                                     "categorias": "por categoria"}[c.lstrip("+")] for c in a["charts"])
    if a.get("summary"):
        out += " en una sola hoja"
    if a.get("scale"):
        out += " escala 1:%d" % a["scale"]
    if a.get("same_scale"):
        out += " a la misma escala"
    if a.get("only_feature"):
        out += " ocultando el resto"
    if a.get("style"):
        out += " estilo %s" % a["style"]
    if a.get("palette"):
        out += " con la combinación %s de Wada" % a["palette"] if a["palette"].isdigit() else " con colores de Wada %s" % a["palette"]
    if a.get("size"):
        out += {"cuadrado": " para redes sociales", "historia": " para historias", "presentacion": " para presentacion"}.get(
            a["size"], " tamaño %s" % a["size"])
    if a.get("orientation"):
        out += " " + a["orientation"]
    if a.get("export"):
        out += " en %s" % a["format"]
        if a["format"] == "pdf":
            out += " todo junto" if a.get("single_pdf") else " por separado"
    if a.get("author"):
        out += " elaborado por %s" % a["author"]
    if a.get("title"):
        out += ", con el título «%s»" % a["title"]
    if a.get("names"):
        out += ", sólo %s" % ", ".join("«%s»" % x for x in a["names"])
    return out
