"""Peticiones de prospección minera: «busca zonas con potencial minero en la carta G14-C67», «¿dónde conviene muestrear oro en esta vista?»."""

import re

from ..core import inegi
from ..core.text import normalize
from .change_rules import _VIEW, _place
from .course_rules import _ask, _layers, _named, _plan

_METAL = r"(?:oro|plata|cobre|zinc|plomo|hierro|litio|fluorita|estano|antimonio|manganeso|molibdeno|minerales?|metales|mineralizacion|yacimientos?)"
_WANT = re.compile(
    r"\bprospec(?:cion|tividad|tar)\w*\b(?!.* de mercado)|\b(?:potencial|favorabilidad|interes|potencialidad|objetivos?|blancos?) (?:para )?(?:miner\w*|"
    r"de (?:exploracion|%(m)s))\b|\bzonas? (?:mineralizadas?|de alteracion)\b|\balteracion\w* (?:hidrotermal\w*|de (?:la )?roca)\b|"
    r"\bexploracion minera\b|\bdonde\b.*\b(?:hay|haya|habra|puede haber|podria haber|busco|buscar|muestrear|explorar|encontrar|exista|existe)\b.*\b%(m)s\b|"
    r"\b(?:busca|buscar|encuentra|detecta|explora|localiza|identifica)\w*\b[^.]*\b(?:oro|plata|cobre|zinc|litio|minerales|mineralizacion|yacimientos)\b"
    % {"m": _METAL})
_NOT = re.compile(r"\b(?:que es|que son|que significa|explica\w*|define|precio\w*|concesiones (?:vigentes|libres|mineras)|costa de oro|silao|layout|descarga(?:r|me)? (?:la|las) cartas?|"
                  r"color(?:es)?|cuant[oa]s|lista\w*|selecciona\w*|filtra\w*|etiqueta\w*|indice de cartas)\b")
_FAULTS = re.compile(r"\b(?:fall|fractur|estructur|lineament)")
_KNOWN = re.compile(r"\b(?:minas?\b|yacimiento|veta|deposito|manifestacion|prospecto)")
# opción aparte: comparar con los sitios de oro que ya se conocen (`gold_targets`). Hay que pedirla; «¿dónde hay oro?» sigue siendo la general
_SITES = r"(?:sitios?|minas?|yacimientos?|depositos?|vetas?|lugares|prospectos?)"
_GOLD = re.compile(r"\bmodelo (?:de|del|para|de los sitios (?:de|con)) oro\b|"
                   r"\b(?:parecid\w*|se parec\w*|similar\w*|semejantes?|segun|aprend\w*|con base en|basad\w* en|compara\w* con|a partir de)\b[^.?!]*\b%s\b[^.?!]{0,25}\b(?:oro|auriferos?)\b" % _SITES)
_GOLD_CLAUSE = re.compile(r"(?i)\b(?:(?:que )?(?:m[aá]s )?se parec\w*|parecid\w*|similar\w*|semejantes?|seg[uú]n|aprend\w*|con base en|basad\w* en|compara\w* con|a partir de|(?:con |usa(?:ndo)? )?el modelo)\b"
                          r"[^.?!]*?\b(?:oro|aur[ií]feros?)\b(?: (?:que )?(?:ya )?(?:se )?conocid?\w*)?")
# «por roca y fallas»: la opción que mira más cosas de la carta (`core/gold_rocks.py`)
_ROCKS = re.compile(r"\b(?:por|segun|usando|con|contando) (?:(?:el |la |las )?(?:tipos? de )?)rocas? y (?:(?:por )?(?:el |la |las )?(?:(?:tipos?|clases?) de )?)fallas?\b(?! (?:de|del)\b)")
_ROCKS_CLAUSE = re.compile(r"(?i),?\s*\b(?:por|seg[uú]n|usando|con|contando) (?:(?:el |la |las )?(?:tipos? de )?)rocas? y (?:(?:por )?(?:el |la |las )?(?:(?:tipos?|clases?) de )?)fallas?\b")
_ROCKS_GOLD = re.compile(r"\b(?:mapa|modelo|parecido) (?:de|del|para) oro\b")
_ALTERED = re.compile(r"\balteraci\w+\b")
# «busca oro cerca de minas conocidas»: es la búsqueda con las zonas de alteración, que sobre todo reencuentra lo conocido
_NEAR = re.compile(r"\b(?:cerca|alrededor(?:es)?|junto|en torno) (?:de|a) (?:las |los |otr[ao]s )?%s (?:(?:de oro|auriferos?) )?(?:que )?(?:ya )?(?:se )?conoc\w+" % _SITES)
_NEAR_CLAUSE = re.compile(r"(?i)\b(?:cerca|alrededor(?:es)?|junto|en torno) (?:de|a) [^.?!]*?\bconoc\w+")
_NO_ALTERED = re.compile(r"\bsin (?:usar |contar |tomar en cuenta )?(?:(?:las|la) )?(?:zonas? de )?alteraci\w+")
# las zonas que ya trae la carta del SGM no se buscan con satélite: se cargan o se bajan con ella (`sgm_rules`)
_CHART_ALTERED = re.compile(r"^\W*(?:por favor )?(?:carga|agrega|anade|pon|abre|muestra|ensena|descarga|baja|dame|quiero|necesito)\w*\b.*\balteraci\w+")
_NOT_CHART = re.compile(r"\b(?:satelit\w*|sentinel|imagen(?:es)?|potencial|prospec\w*|puntos|muestre\w*|muestras|busca\w*|encontrar|vista|pantalla)\b")


def _from_chart(text, n, context):
    """«Carga las zonas de alteración de G14-C67»: las dibujadas en la carta."""
    m = _CHART_ALTERED.match(n)
    if not m or _NOT_CHART.search(n):
        return False
    if _codes(text) or re.search(r"\bcartas? (?:geologic\w*|del sgm)\b", n):
        return True
    # sin decir de dónde: la carta que ya se bajó
    return bool(re.search(r"\balteraci\w+(?: hidrotermal)?\W*$", n)) and "Cartas geológicas del SGM descargadas" in (context or "")


ASK = "¿De qué zona? Puede ser la clave de una carta 1:50 000 (G14-C67), una capa de polígonos, un lugar o «esta vista»."


def _codes(text):
    """Claves 1:50 000 con o sin el guion del SGM (G14C67, G14-C67)."""
    return inegi.codes_in(re.sub(r"(?i)\b([a-i]\d{2})-([a-f]\d{2})\b", r"\1\2", text))


def _where(text, n, context, skip=()):
    codes = _codes(text)
    if codes:
        return {"codes": codes[:1]}
    layers = [x for x in _named(n, _layers(context, "polygon")) if x["id"] not in skip]
    if len(layers) == 1:
        return {"area": layers[0]["id"]}
    if _VIEW.search(n):
        return {"area": "vista"}
    # «de oro en Taxco»: lo que se busca no es el lugar
    rest = re.sub(r"(?i)\s+(?:con|usa|usando|y|propon\w*|dame|with|and)\s+(?:.*\b)?(?:puntos|fallas|geolog[ií]a|alteraci[oó]n|minas|yacimientos|sat[eé]lite|sentinel)\b.*$", "", text)
    rest = re.sub(r"(?i)\b(?:de|para|con)\s+(?:(?:la|el|los|las)\s+)?(?:oro|plata|cobre|zinc|plomo|hierro|litio|minerales?|metales|exploraci[oó]n|alteraci[oó]n|inter[eé]s|potencial|roca|"
                  r"yacimientos?|muestreo)\b", " ", rest)
    place = _place(rest, normalize(rest))
    if place and not re.match(r"(?:donde|que|la zona|el area|mi|este|esta|mexico$)\b", normalize(place)):
        return {"area": place}
    return None


def prospecting_intent(text, n, context=None):
    near = bool(_NEAR.search(n)) and bool(re.search(r"\b(?:oro|auriferos?)\b", n))
    by_rock = bool(_ROCKS.search(n))
    gold = near or bool(_GOLD.search(n)) or by_rock and bool(_ROCKS_GOLD.search(n))
    if not (gold or _WANT.search(n)) or _NOT.search(n):
        return None
    if not gold and _from_chart(text, n, context):
        return None
    args = {}
    if gold and (near or _ALTERED.search(n)) and not _NO_ALTERED.search(n):
        args["alteration"] = True
    if gold:
        if by_rock:
            args["rocks"] = True
            text = _ROCKS_CLAUSE.sub(" ", text)
        text = _NEAR_CLAUSE.sub(" ", _GOLD_CLAUSE.sub(" ", text))
        n = normalize(text)
    m = re.search(r"\b(\d{1,3}) (?:puntos|sitios|muestras|lugares)\b", n)
    if m and 1 <= int(m[1]) <= 200:
        args["points"] = int(m[1])
    lines = [x for x in _named(n, _layers(context, "line")) if _FAULTS.search(normalize(x["name"])) and _FAULTS.search(n)]
    if len(lines) == 1:
        args["faults"] = lines[0]["id"]
    known = [x for x in _named(n, _layers(context, "point")) if _KNOWN.search(normalize(x["name"])) and _KNOWN.search(n)]
    if len(known) == 1:
        args["known"] = known[0]["id"]
    rocks = [x for x in _named(n, _layers(context, "polygon")) if re.match(r"(?:geolog|litolog|rocas?\b|contactos\b|unidades geol)", normalize(x["name"]))]
    if len(rocks) == 1:
        args["geology"] = rocks[0]["id"]
    where = _where(text, n, context, {x["id"] for x in rocks})
    if not where:
        return _ask(ASK)
    if gold:
        return _plan("Comparo la geología de la zona con la de los sitios donde el SGM ya marcó oro y ordeno dónde revisar primero. No es una probabilidad ni confirma que "
                     "haya oro.", [{"tool": "gold_targets", "args": dict(where, **args)}])
    return _plan("Busco señales de alteración en varias imágenes de satélite, las junto con las fallas y rocas de la carta geológica y propongo dónde muestrear. "
                 "Ordena dónde mirar primero; no confirma que haya mineral.", [{"tool": "mineral_targets", "args": dict(where, **args)}])


_FOREIGN = re.compile(r"\b(?:mineral (?:prospecti\w*|exploration|potential|targets?)|mining potential|hydrothermal alteration|"
                      r"(?:where|find|look for|search for|locate)\b.*\b(?:gold|silver|copper|mineral deposits?|ore)|prospeccao mineral|potencial mineral|alteracao hidrotermal|"
                      r"(?:onde|procur\w*|busqu\w*|encontr\w*)\b.*\b(?:ouro|prata|cobre|minerios?|jazidas?)|prospection miniere|potentiel minier|alteration hydrothermale|"
                      r"(?:ou|cherch\w*|trouv\w*)\b.*\b(?:de l or|l or|argent|cuivre|gisements?))\b")


_FOREIGN_GOLD = re.compile(r"\b(?:similar|resembl\w*|looks? like|alike|based on|parecid\w*|semelhantes?|com base|semblables?|similaires?|ressembl\w*|d apres)\b.*\b(?:gold|ouro|or)\b|"
                           r"\bgold model\b|\bmodelo de ouro\b|\bmodele d or\b")


def to_spanish_phrase(text, context=None):
    n = normalize(text)
    if not (_FOREIGN.search(n) or _FOREIGN_GOLD.search(n)) or re.search(r"\b(?:what is|what are|o que e|qu est ce|price|preco|prix|color\w*|cor\b|couleur)\b", n):
        return None
    codes, layers = _codes(text), _named(n, _layers(context, "polygon"))
    view = re.search(r"\b(?:this (?:view|area)|(?:map|current) view|on screen|here|esta (?:vista|area)|na tela|nesta (?:vista|area)|aqui|cette (?:vue|zone)|ici|a l ecran)\b", n)
    where = "la carta " + codes[0] if codes else "«%s»" % layers[0]["name"] if len(layers) == 1 else "esta vista" if view else None
    if not where:
        m = re.search(r"\b(?:in|near|around|em|perto de|a|pres de|dans)\s+([A-ZÁÉÍÓÚ][^\d?!.]{2,60})", text)
        where = m[1].strip(" ,") if m else None
    altered = _FOREIGN_GOLD.search(n) and re.search(r"\b(?:alteration|alteracao|alteracoes)\b", n) and not re.search(r"\b(?:without|sem|sans)\b", n)
    rocks = _FOREIGN_GOLD.search(n) and re.search(r"\b(?:by|using) rocks?(?: types?)? and faults?\b|\bpor rochas? e falhas?\b|\bpar roches? et (?:par )?failles?\b", n)
    points = re.search(r"\b(\d{1,3}) (?:\w+ )?(?:points?|pontos?|samples?|amostras?|echantillons?)\b", n)
    return "busca zonas %s%s%s" % ("parecidas a los sitios con oro conocidos" if _FOREIGN_GOLD.search(n) else "con potencial minero", " en " + where if where else "", " y propon %s puntos" % points[1] if points else "") + (" usando las zonas de alteracion" if altered else "") + (" por roca y fallas" if rocks else "")
