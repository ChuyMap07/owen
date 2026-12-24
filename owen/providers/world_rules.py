"""Buscador mundial: buscar y comparar fuentes, bajar datos sin cuenta y conectar servicios por su dirección.

Las expresiones valen en es/en/pt/fr sobre el texto en minúsculas y sin acentos, con el mismo largo que el original: así el
nombre de un lugar se copia como lo escribió la persona. `to_spanish_phrase` escribe la misma petición en la forma canónica.
"""
import re
import unicodedata

from ..core import gis_knowledge as gk
from ..core import services, timeline
from ..core import world_catalog as catalog
from ..core import world_data as data
from ..core.text import normalize
from .art_rules import drawn_map
from .course_layers import _ask, _layers, _plan

ASK_ZONE = "¿De qué zona? Escribe un lugar («Reynosa, Tamaulipas»), el nombre de una capa, «esta vista» o «26.08, -98.28, 5 km»."
_GET = (r"(?:descarg\w*|baj(?:a|ar|ame|alo|en)|trae(?:me)?|dame|quiero|necesito|consigue\w*|obten\w*|carga\w*|muestra\w*|agrega\w*|"
        r"anade|pon(?:me)?|ver|mapa (?:de|con)|(?:haz\w*|crea\w*|genera\w*) (?:un |el )?mapa (?:de|con)|"
        r"download|get|fetch|show|load|map (?:of )?|add|i want|i need|give me|"
        r"baix\w*|traga|mostr\w*|carreg\w*|preciso|telecharge\w*|recupere\w*|affiche\w*|montre\w*|je veux|donne)")
_ART = r"(?:el |la |los |las |the |a |an |o |os |as |le |les |l'|un |una |des |du |de la |todos |todas |all |tous |toutes )*"
_LINK = r"(?:en|del?|para|por|sobre|alrededor de|cerca de|in|of|for|from|around|near|em|no|na|do|da|au|a|dans|du|des|pour|autour de)"
_OWN = re.compile(r"\b(?:osm|openstreetmap|inegi|cartas?|sgm|smn|ssn|denue|censo|census|marco geoestadistico|worldcover|copernicus|sentinel|"
                  r"gbif|wdpa|conabio|cenapred|rmgir|eonet|metar|cem|dane|ibge|ine|hojas?|folhas?|planchas?|sheets?|feuilles?|carte [a-z]\d\d|"
                  r"[a-z]\d\d-\d+|series?|regiones (?:terrestres|hidrologicas|marinas|prioritarias)|qfield|layout|leyenda|legend|"
                  r"mapbiomas|postgis|excel|csv|wada|estilo|etiquetas?|campo)\b")
_VIEW = re.compile(r"\b(?:(?:en|de|para|in|of|for|em|da|de la|dans) )?(?:(?:esta|la|this|the|current|cette|a) )?(?:vista(?: actual| del mapa| atual| "
                   r"do mapa)?|current (?:view|extent)|(?:map )?view|vue(?: actuelle| de la carte)?|aqui|here|ici|en pantalla|on screen|na tela|"
                   r"mapa (?:actual|visible)|zona visible)\b")
_ACTIVE = re.compile(r"\b(?:la )?(?:capa|layer|camada|couche) (?:activa|ativa|active)\b|\bactive layer\b|\blo seleccionado\b|\bla seleccion\b")
_COORDS = re.compile(r"(-?\d{1,2}(?:\.\d+)?)\s*,\s*(-?\d{1,3}(?:\.\d+)?)")
_BOX = re.compile(r"-?\d+(?:\.\d+)?(?:\s*,\s*-?\d+(?:\.\d+)?){3}")
_RADIUS = re.compile(r"\b(?:a |en |dentro de |within |in |a menos de |radio de |un radio de |radius of |em |dans |num raio de |raio de |rayon de )*"
                     r"(\d+(?:[.,]\d+)?)\s*(km|kilometros?|kilometers?|quilometros?|kilometres?|m|metros?|meters?|metres?)\b")
_YEARS = re.compile(r"\b(19[89]\d|20[0-4]\d)\b")
_YEAR_PHRASE = re.compile(r"(?<!\w)(?:(?:" + timeline._MONTH_RX + r"|entre|desde|del?|en|para|hasta|al?|y|e|between|from|since|to|until|and|"
                          r"in|for|em|ate|depuis|jusqu'a|et|el ano|ano|year|annee|l'annee|du|au|-|–)\s+)*(?:19[89]\d|20[0-4]\d)\b")

# qué bajar → palabras (es/en/pt/fr)
_THEMES = (
    ("bosque", r"(?:mapa de )?(?:la |el )?(?:perdida (?:de |del )?(?:la )?(?:bosques?|arbolado|arboles|cobertura (?:forestal|arborea))|deforestacion|"
               r"deforestation|(?:forest|tree(?: cover)?) loss|perda de (?:floresta|cobertura arborea)|desmatamento|perte (?:de foret|forestiere))"),
    ("cobertura", r"(?:cambios? (?:de|en) (?:la )?)?(?:coberturas? (?:de la tierra|del? suelo|terrestre)|cobertura do solo|mancha urbana|"
                  r"crecimiento urbano|expansion urbana|crescimento urbano|land ?cover(?: change)?|urban (?:growth|sprawl|expansion|footprint)|"
                  r"croissance urbaine|etalement urbain|tache urbaine|occupation du sol)"),
    ("agua_superficial", r"(?:agua superficial|aguas superficiales|frecuencia (?:del|de) agua|historia del agua|surface water|water (?:frequency|"
                         r"history|occurrence)|agua de superficie|eaux? de surface)"),
    ("luz_nocturna", r"(?:luz nocturna|luces nocturnas|luces de noche|iluminacion nocturna|night ?-?(?:time )?lights?|luzes? noturnas?|"
                     r"lumieres? nocturnes?)"),
    ("poblacion_malla", r"(?:(?:cuadricula|malla|raster|grilla) de (?:la )?poblacion|poblacion (?:en (?:cuadricula|malla|raster)|estimada|por cuadro)|"
                        r"population grid|gridded population|estimated population|grade de populacao|populacao estimada|grille de population|"
                        r"population estimee)"),
    ("limites", r"(?:limites? (?:administrativos? |politicos? )?(?:de )?(?:los |las )?)?(?:municipios|estados|departamentos|provincias|regiones|"
                r"cantones|condados|comunas|colonias|barrios|municipalities|states|provinces|departments|counties|regions|neighbou?rhoods|"
                r"municipalites|departements|communes|quartiers|bairros|provincias)|limites? (?:administrativos?|politicos?)|"
                r"administrative (?:boundaries|limits)|limites administratives"),
    ("edificios", r"(?:huellas de )?(?:edificios|edificaciones|construcciones)|building footprints|buildings|predios|edificacoes|batiments"),
    ("calles", r"calles|vialidades|red vial|carreteras|caminos|streets|roads|road network|ruas|estradas|rues|routes"),
    ("agua", r"rios(?: y lagos)?|lagos|cuerpos de agua|rivers(?: and lakes)?|lakes|water bodies|rios e lagos|rivieres|cours d'eau|lacs"),
)
_PLACES = "|".join(rx for rx, _c in data.PLACES.values()) + r"|negocios|comercios|puntos de interes|businesses|points of interest|pois?|commerces"
_PEOPLE = re.compile(r"\b(?:cuant[oa]s? (?:gente|personas|habitantes|poblacion) (?:vive|viven|hay|habitan?)|how many people (?:live|are)|"
                     r"quantas pessoas (?:vivem|moram|ha)|combien de (?:personnes|gens|habitants) (?:vivent|habitent|y a-t-il))\b")
_LOST = re.compile(r"\bcuant[oa]s? (?:bosque|arbolado|arboles|selva)s? (?:perdio|se perdio|perdieron|ha perdido|se ha perdido)|"
                   r"how much forest (?:did|has|was)|quanta floresta (?:perdeu|foi)|combien de foret")
_GREW = re.compile(r"\b(?:cuanto|que tanto) (?:ha )?(?:crecio|crecido|crece|se expandio)\b(?! la poblacion)|how much (?:did|has) (?=.*\b(?:grow|grown|grew)\b)")
_CONCEPT = re.compile(r"^(?:que es|que son|que significa|explica|define|para que sirve|what is|what are|explain|o que e|qu'est)\b")

_FIND = re.compile(
    r"^(?:(?:hay|tienes|existen?|are there|is there|do you have|ha|existem|y a-t-il) (?:datos|fuentes|informacion|data(?:sets?)?|sources|dados|fontes|"
    r"donnees|des donnees)|(?:que|cuales|what|which|quais|quelles?|quels?) (?:son las )?(?:bases de )?(?:datos|fuentes|informacion|data(?:sets?)?|sources?|dados|fontes|"
    r"donnees)\b(?: de datos| abiertos?| geograficos?| sources| de dados)*(?: (?:hay|existen?|tienes|puedo \w+|se pueden? \w+|sirven|are there|"
    r"is there|exist|available|do you have|can i \w+|ha|existem|y a-t-il|disponibles?|disponiveis))*|"
    r"(?:busca\w*|encuentra\w*|lista\w*|muestra\w*|dime|recomienda\w*|find|search(?: for)?|list|show(?: me)?|suggest|procur\w*|busque|liste\w*|"
    r"cherche\w*|trouve\w*) " + _ART + r"(?:fuentes|bases de datos|datos|data ?sets?|data sources|sources|data|fontes|dados|donnees)"
    r"(?: de datos| abiertos| de dados| de donnees| ouvertes)*|"
    r"donde (?:puedo )?(?:encuentro|encontrar|consigo|conseguir|descargo|descargar|bajo|bajar|hay) " + _ART + r"(?:datos|informacion|fuentes)?|"
    r"where can i (?:find|get|download) (?:data|sources|datasets)?|onde (?:encontro|posso encontrar|baixo) (?:dados)?|"
    r"ou (?:trouver|puis-je trouver|telecharger) (?:des donnees)?|"
    r"(?:fuentes|sources|fontes) (?:de (?:datos|dados|donnees) )?)(?=\s|$)")
_NUMBER = r"(?:la |el |las |los |the |number |a |o |le |numero |opcion |fuente |option |source |fonte )*(\d{1,2})"
_TAKE = re.compile(r"^(?:descarg\w*|baj\w*|trae\w*|abre|abrir|carga\w*|conecta\w*|download|get|open|load|baix\w*|abra|telecharge\w*|ouvre\w*)\s+"
                   + _NUMBER + r"(?:st|nd|rd|th)?(?:\s+" + _LINK + r"\s+(.+))?$")
_COMPARE = re.compile(r"^(?:compara\w*|(?:se )?puede[no]? (?:cruzar|combinar|mezclar)|puedo (?:cruzar|combinar|mezclar|usar juntas)|compare\w*|"
                      r"can i (?:combine|cross)|posso (?:cruzar|combinar)|puis-je (?:croiser|combiner))\s+(?:las fuentes |fuentes |sources )?(.+)$")
_AND = re.compile(r"\s*(?:,|\by\b|\bcon\b|\band\b|\bwith\b|\be\b|\bcom\b|\bet\b|\bavec\b)\s*")
_PORTAL = (("hdx", r"hdx|humdata|humanitarian data exchange"), ("mexico", r"datos\.gob\.mx"), ("chile", r"datos\.gob\.cl"),
           ("argentina", r"datos\.gob\.ar"), ("peru", r"datosabiertos\.gob\.pe"))
_SEARCH = re.compile(r"^(?:busca\w*|encuentra\w*|find|search(?: for)?|procur\w*|busque|cherche\w*)\s+")
_CONNECT = re.compile(r"\b(?:conect\w*|agrega\w*|anad\w*|abr(?:e|ir)|carga\w*|usa\w*|que (?:capas )?(?:tiene|hay)|lista\w*|muestra\w*|revisa\w*|baja\w*|"
                      r"descarg\w*|connect|add|open|load|show|list|use|what'?s in|abra|adicione|carregue|baixe|ajoute\w*|ouvre\w*|charge\w*|"
                      r"connecte\w*|wms|wfs|wmts|xyz|arcgis|stac|ckan|servicio|service|servico)\b")


def low(text):
    """Minúsculas sin acentos y con el MISMO largo, para cortar el texto original por posición."""
    out = []
    for c in text:
        base = "".join(x for x in unicodedata.normalize("NFKD", c) if not unicodedata.combining(x)).lower()
        out.append(base if len(base) == 1 else c.lower() if len(c.lower()) == 1 else c)
    return "".join(out).replace("’", "'")


def _cut(text, span):
    return text[:span[0]] + " " + text[span[1]:]


def _full_name(low_text, layers):
    """Capas cuyo nombre completo está en la petición; gana el más largo."""
    hits = [l for l in layers if len(l["name"]) > 2 and re.search(r"(?<!\w)%s(?!\w)" % re.escape(normalize(l["name"])), low_text)]
    hits.sort(key=lambda l: -len(l["name"]))
    return hits[:1]


def zone_of(rest, context):
    """(zona para la herramienta, ¿es una capa?) en lo que quedó de la petición, o (None, False)."""
    l = low(rest)
    m = _BOX.search(l)
    if m:
        return re.sub(r"\s+", "", m[0]), False
    radius, metres = _RADIUS.search(l), None
    if radius:
        metres = "%s %s" % (radius[1].replace(",", "."), "km" if radius[2][0] in "kq" else "m")
    m = _COORDS.search(l)
    if m:
        return "%s, %s, %s" % (m[1], m[2], metres or "5 km"), False
    named = _full_name(re.sub(r"\s+", " ", l), _layers(context))
    if named:
        return named[0]["name"], True
    m = _ACTIVE.search(l)
    if m:
        active = gk.active_layer(context or "")
        return active, bool(active)
    if _VIEW.search(l):
        return "vista", False
    if radius:
        rest = _cut(rest, radius.span())
    while True:                                   # quita años y enlaces sueltos hasta que quede el nombre del lugar
        m = _YEAR_PHRASE.search(low(rest))
        if not m:
            break
        rest = _cut(rest, m.span())
    rest = re.sub(r"\s+", " ", rest).strip(" .,;:?!¿¡")
    lead = re.compile(r"^(?:(?:%s|la zona de|the area of|municipio de|ciudad de(?! mexico)|city of|alrededor|cerca|around|y|e|and|et)\s+)+" % _LINK)
    m = lead.match(low(rest))
    rest = rest[m.end():] if m else rest
    rest = re.sub(r"(?i)^(?:el|la|los|las|the)\s+(?=(?:ciudad|municipio|estado|cuenca|valle|city|state)\b)", "", rest)
    if re.search(r"(?i)\s(?:en|por|a|de|y|in|of)$", rest):
        rest = rest.rsplit(" ", 1)[0]
    words = low(rest).split()
    if not words or len(words) > 7 or re.search(r"\b(?:recientes?|ultim[oa]s?|nuev[oa]s|latest|y luego|despues|exporta\w*|recorta\w*|calcula\w*|selecciona\w*|que tengan?|donde|con|cada|por|"
                                                r"capa|proyecto|mundo|todo|mi|mis|mapa|map|with|each|every|layer|then)\b", low(rest)):
        return None, False
    return ("a %s de %s" % (metres, rest)) if metres else rest, False


def _years(l):
    return [int(y) for y in _YEARS.findall(l)]


def _service(text, l, context):
    url = services.find_url(text)
    if not url:
        return None
    if re.search(r"\.(?:dwg|dxf|qgz|qgs)$", url.lower()):
        return None
    rest = l.replace(low(url), " ").strip(" .,;:?¿")
    if rest and not _CONNECT.search(rest):
        return None
    args = {"url": url}
    m = re.search(r"\b(?:la |the |a )?(?:capa|layer|camada|couche|coleccion|collection)\s+[«\"']?([^«»\"']+?)[»\"']?\s*(?:\b(?:de|del|from|of|do|da|en)\b.*)?$",
                  re.split(r"https?://", text, maxsplit=1)[0].strip(), re.I)
    after = re.search(r"https?://\S+\s+(?:.*?\b(?:capa|layer|camada|couche|coleccion|colección|collection)\s+)[«\"']?([^«»\"']+)", text, re.I)
    name = (after or m)
    if name and low(name[1]).strip() not in ("de", "del", "wms", "wfs", "xyz", "nueva"):
        args["layer"] = name[1].strip(" .,")
    search = _SEARCH.match(l)
    if search and re.search(r"\b(?:en|in|em|dans)\s+https?://", l):
        args["layer"] = re.sub(r"(?i)\s+(?:en|in|em|dans)\s+https?://.*$", "", text[search.end():]).strip()
    return _plan("Reviso esa dirección para ver qué servicio es.", [{"tool": "connect_data_service", "args": args}])


def _portal(text, l):
    m = _SEARCH.match(l)
    if not m:
        return None
    for key, rx in _PORTAL:
        p = re.search(r"\s+(?:en|in|on|em|no|dans|sur)\s+(?:el portal |the )?(?:%s)\b" % rx, l)
        if p and p.start() > m.end() - 1:
            what = re.sub(r"(?i)^(?:los |las |the |datos de |data on )+", "", text[m.end():p.start()].strip())
            return _plan("Busco en ese portal los archivos que QGIS puede abrir.",
                         [{"tool": "search_open_portal", "args": {"text": what, "portal": key}}])
    return None


def _latest():
    """¿Los números se refieren a la última lista de fuentes o a la de capas de un servicio?"""
    opened = services.LAST
    a, b = catalog.LAST.get("at", 0), opened.get("at", 0)
    if not (a or b):
        return None, None
    return ("fuentes", catalog.LAST) if a >= b else ("servicio", opened)


def _numbered(text, l, context):
    m = _TAKE.match(l.strip(" .?!"))
    if not m:
        return None
    kind, last = _latest()
    i = int(m[1])
    if kind == "servicio":
        if not 1 <= i <= len(last["layers"]):
            return None
        return _plan("Abro la número %d de la lista." % i, [{"tool": "connect_data_service", "args": {"layer": str(i)}}])
    if kind != "fuentes" or not 1 <= i <= len(last["ids"]):
        return None
    e = catalog.entry(last["ids"][i - 1])
    zone = zone_of(text.strip(" .?!")[m.start(2):], context)[0] if m[2] else last.get("zone")
    if e.get("source"):
        if not zone:
            return _ask(ASK_ZONE)
        return _plan("Bajo sólo la zona que pediste.", [{"tool": "download_world_data", "args": {"source": e["source"], "zone": zone}}])
    if e.get("example"):
        return "concept", {"message": "Pídela así: «%s»." % e["phrase"]}
    if e.get("phrase"):
        phrase = e["phrase"]
        if "{z}" in phrase:
            if not zone:
                return _ask(ASK_ZONE)
            phrase = phrase.replace("{z}", {"vista": "la vista actual"}.get(zone, zone))
        from .priority import first
        found = first("general", phrase, normalize(phrase), context)
        if found:
            return found
        return "concept", {"message": "Pídela así: «%s»." % phrase}
    return "concept", {"message": "Todavía no la bajo por ti. Está en %s" % e["url"]}


def _compare(l):
    m = _COMPARE.match(l.strip(" .?!"))
    if not m:
        return None
    parts = [p for p in _AND.split(m[1]) if p]
    numbers = [re.fullmatch(_NUMBER, p) for p in parts]
    if len(parts) < 2 or len(parts) > 4:
        return None
    if all(numbers):
        if _latest()[0] != "fuentes":
            return None
        values = [x[1] for x in numbers]
    else:
        parts = [re.sub(r"^(?:el|la|los|las|the|o|a|le|l')\s*", "", p) for p in parts]
        if any(n or not catalog.pick(p) for n, p in zip(numbers, parts)):
            return None
        values = [catalog.pick(p)["id"] for p in parts]
    if len(set(values)) < len(values):
        return None
    return _plan("Reviso fechas, detalle, método y licencia.", [{"tool": "compare_data_sources", "args": {"sources": values}}])


def _finder(text, l, context):
    m = _FIND.match(l.strip())
    if not m:
        return None
    tail = text.strip()[m.end():]
    t = low(tail)
    if re.search(r"\b(?:capa|proyecto|tabla|campos?|layer|project|descargad\w*|downloaded|bajado|tengo)\b", t) and not _ACTIVE.search(t):
        return None
    best = None
    for key, (_name, rx) in catalog.TOPICS.items():
        hit = re.search(r"\b(?:%s)\b" % rx, t)
        if hit and (best is None or (hit.start(), -len(hit[0])) < (best[1].start(), -len(best[1][0]))):
            best = (key, hit)
    if best is None:
        if re.match(r"^(?:busca|encuentra|find|procur|cherche)\w* .*(?:fuentes|sources|fontes)", l) and len(l.split()) <= 5:
            return _ask("¿De qué tema? Por ejemplo población, bosque, agua, relieve, clima, calles, edificios o límites.")
        return None
    key, hit = best
    args = {"topic": key}
    rest = re.sub(r"(?i)^\s*(?:(?:hay|existen?|tienes|disponibles?|exist|available|are there|existem|existent)\b\s*)+", " ", tail[hit.end():])
    zone, _is = zone_of(rest, context)
    if zone:
        args["zone"] = zone
    years = _years(t)
    if years:
        args["year"] = years[0]
    return _plan("Busco qué fuentes hay y qué cuidar de cada una.", [{"tool": "find_data_sources", "args": args}])


def _download(text, l, context):
    if _OWN.search(l) or _CONCEPT.match(l):
        return None
    from ..core import inegi
    from .source_rules import _LATEST
    if inegi.codes_in(text) or _LATEST.search(l):       # «la carta que acabas de descargar» no es un lugar
        return None
    text = text.strip(" .?!¿¡")
    l = low(text)
    years = _years(l)
    over = re.search(r"\s*\b(?:(?:de|from|en|do|da)\s+)?overture(?: maps)?\b", l)
    if over:
        text = _cut(text, over.span())
        l = low(text)
    verb = re.match(r"^%s\s+%s" % (_GET, _ART), l)
    rest, args, kind = text, {}, None
    ask = next(((k, m) for k, rx in (("poblacion_malla", _PEOPLE), ("bosque", _LOST), ("cobertura", _GREW)) for m in [rx.search(l)] if m), None)
    if ask:
        kind, m = ask
        rest = _cut(text, m.span())
        rest = re.sub(r"(?i)\b(?:live|grow|grown|grew|lose|lost|did|has|hay|la mancha urbana(?: de)?|the city of)\b", " ", rest)
        if kind == "poblacion_malla":
            zone, is_layer = zone_of(rest, context)
            # un lugar con nombre se contesta mejor con el censo: la cuadrícula es para zonas sin cifra oficial
            if not zone or not (is_layer or zone == "vista" or _COORDS.search(zone) or _RADIUS.search(zone)):
                return None
        if kind == "cobertura" and len(years) < 1:
            return None
    else:
        start = verb.end() if verb else 0
        bare = re.match(r"^(?:los|las|the|os|as|les) ", l)
        start = start or (bare.end() if bare else 0)
        for key, rx in _THEMES + (("lugares", _PLACES),):
            m = re.match(r"(?:%s)\b" % rx, l[start:])
            if m:
                kind, rest = key, text[start + m.end():]
                break
        if not kind:
            return None
        if not verb and not over and (not rest.strip() or kind in data.VECTORS):
            # «(quiero) los edificios de Cancún»: el corrector ya quitó «quiero»; sin artículo no es una petición clara
            m2 = re.match(r"^(?:los|las|the|os|as|les) (?:%s)\b (?:de|en|of|in|em|do|da|a) \w" % dict(_THEMES).get(kind, _PLACES), l)
            if not m2:
                return None
        if kind == "lugares":
            place = data.place_kind(m[0])
            if place:
                args["category"] = place
        elif kind == "limites":
            args["level"] = data.level_in(m[0]) or "municipios"
    zone, is_layer = zone_of(rest, context)
    vector = kind in data.VECTORS
    if vector and not over:
        if is_layer or (zone == "vista" and kind != "limites"):       # con una capa o la vista ya lo hacen OpenStreetMap y sus reglas
            return None
        if kind == "limites" and (not zone or not _abroad(zone)):
            return None                                # en México, el Marco Geoestadístico de INEGI
        if kind == "agua" and not zone:
            return None
    if not zone:
        if rest.strip(" ,.;") and not years and _named_layer(rest, context):
            return None
        if kind in ("edificios", "calles", "lugares") and not over and not re.match(r"^(?:descarg|baj|download|baix|telecharg)", l):
            return None                                # «carga los caminos»: los de la carta que ya está bajada
        return _ask(ASK_ZONE) if verb or over or years or not vector else None
    args = dict({"source": kind, "zone": zone}, **args)
    if kind in ("cobertura", "bosque", "luz_nocturna") and years:
        args["year"] = years[0]
        if len(years) > 1 and kind != "luz_nocturna":
            args["year2"] = years[1]
        elif kind == "cobertura" and re.search(r"\b(?:desde|a la fecha|hasta hoy|since|until now|desde|depuis|cambio|crec\w+|grow\w*)\b", l):
            args["year2"] = _this_year() - 1
    if kind == "luz_nocturna":
        month = re.search(r"\b(%s)\b(?= (?:de |of |du )?(?:19|20)\d\d)" % timeline._MONTH_RX, l)
        if month:
            args["month"] = timeline._MONTHS[month[1]]
    say = {"poblacion_malla": "Sumo las personas estimadas dentro de esa zona."}.get(kind, "Bajo sólo la zona que pediste.")
    return _plan(say, [{"tool": "download_world_data", "args": args}])


def _this_year():
    from datetime import date
    return date.today().year


def _named_layer(rest, context):
    return bool(gk.mentioned_layers(normalize(rest), _layers(context)))


def _abroad(zone):
    """¿La zona es de otro país? Los nombres sueltos de México se quedan con INEGI."""
    from ..core import marco
    n = normalize(zone)
    if re.search(r"\bmexico\b", n) or [c for c in marco.states_in(n) if c != "00"] or n == "vista":
        return False
    return True


def service_intent(text, n, context=None):
    """Direcciones web, portales CKAN y «abre la 3» después de una lista."""
    l = low(text).strip()
    return _service(text, l, context) or _portal(text.strip(), l) or _numbered(text, l, context)


# «pon los ríos hasta arriba», «put the rivers on top»: ordenar las capas, no bajar datos de un lugar llamado así
_STACK = re.compile(r"\b(?:hasta (?:el )?(?:arriba|abajo|frente|fondo)|(?:arriba|abajo|encima|debajo) de (?:todo|todos|todas|la capa)|al (?:frente|fondo|tope)|"
                    r"(?:to|on|at) (?:the )?(?:top|bottom|front|back)|no topo|para o (?:topo|fundo)|em cima de tud[oa]|"
                    r"tout en (?:haut|bas)|au[- ]dessus de tou[st]?|au premier plan)\b")


def world_intent(text, n, context=None):
    l = low(text).strip()
    if _STACK.search(l):
        return None
    if drawn_map(text, n):              # «los estados en papel doblado», «… en un globo»: no son zonas que bajar
        return None
    return _finder(text, l, context) or _compare(l) or _download(text, l, context)


# ------------------------------------------------------------------ en/pt/fr → forma canónica
_SAY = {"edificios": "descarga los edificios de Overture", "calles": "descarga las calles de Overture", "agua": "descarga los ríos y lagos de Overture",
        "cobertura": "descarga la cobertura del suelo", "bosque": "descarga la pérdida de bosque", "agua_superficial": "descarga el agua superficial",
        "luz_nocturna": "descarga la luz nocturna", "poblacion_malla": "descarga la población estimada"}


def to_spanish_phrase(text, context=None):
    n = normalize(text)
    found = service_intent(text, n, context) or world_intent(text, n, context)
    if not found or found[0] != "plan" or len(found[1]["steps"]) != 1:
        return None
    step = found[1]["steps"][0]
    tool, a = step["tool"], step["args"]
    where = " de %s" % {"vista": "la vista actual"}.get(a.get("zone"), a.get("zone")) if a.get("zone") else ""
    if tool == "connect_data_service":
        if "url" not in a:
            return "abre la %s" % a["layer"]
        return "conecta %s%s" % (a["url"], " capa %s" % a["layer"] if a.get("layer") else "")
    if tool == "search_open_portal":
        return "busca %s en %s" % (a["text"], {"hdx": "HDX", "mexico": "datos.gob.mx", "chile": "datos.gob.cl", "argentina": "datos.gob.ar",
                                                "peru": "datosabiertos.gob.pe"}[a["portal"]])
    if tool == "find_data_sources":
        word = catalog.TOPICS[a["topic"]][0]
        return "busca fuentes de %s%s%s" % (word, " en" + where[3:] if where else "", " %d" % a["year"] if a.get("year") else "")
    if tool == "compare_data_sources":
        return "compara " + " y ".join(("la %s" % s) if s.isdigit() else s.replace("_", " ") for s in a["sources"])
    if tool != "download_world_data":
        return None
    head = _SAY.get(a["source"]) or ("descarga %s de Overture" % (a.get("category") or "negocios") if a["source"] == "lugares"
                                     else "descarga %s de Overture" % a.get("level", "municipios"))
    years = " entre %d y %d" % (a["year"], a["year2"]) if a.get("year2") else " de %d" % a["year"] if a.get("year") else ""
    if a.get("month"):
        years = " de %s%s" % (timeline.LONG["es"][a["month"] - 1], years)
    return head + where + years
