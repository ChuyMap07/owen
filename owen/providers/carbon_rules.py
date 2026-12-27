"""«Calcula el carbono forestal de mis árboles, parcelas de 400 m², selva seca» → forest_carbon.

Los datos que cambian el resultado (tamaño de la parcela y ecuación) se preguntan juntos, una sola vez; nunca se suponen."""

import re

from ..core import forest_carbon as F
from ..core.text import normalize
from .course_layers import _ask, _fields, _layers, _named, _plan

_TOPIC = re.compile(r"\bcarbon[oe]?s? (?:forest\w*|florest\w*|del bosque|de (?:la|mi|una) (?:selva|floresta)|do bosque|da floresta|de la foret|almacenad\w*|armazenad\w*|stock\w*|en (?:el bosque|la selva|"
                    r"los arboles|mis arboles|pie))|\bforest carbon\b|\bcarbon (?:stocks?|stored|in (?:the |my )?(?:forest|trees))|\bstocks? de carbon[oe]\b|\bbiomas[as]e?\b|\bbiomass\b|\bco ?(?:2|₂) ?eq?\b|"
                    r"\b(?:carbon[oe]?|co2)\b(?=.*\b(?:arbol(?:es|ado)?|bosques?|selvas?|inventario|parcelas?|trees?|forests?|plots?|arvores?|florestas?|arbres?|forets?|placettes?)\b)")
_DO = re.compile(r"\b(?:calcul\w*|estim\w*|cuant[oa]s?|sac[ao]\w*|obten\w*|dame|haz\w*|quiero|necesito|mide|pasa\w*|convierte\w*|compute|work out|how much|get|give|make|quant[oa]s?|faca|faz|quero|"
                 r"combien|donne\w*|fais|veux)\b|^(?:el |the |o |le )?(?:carbon|biomas)")
_NOT = re.compile(r"^[¿?]?\s*(?:que es|que son|para que|por que|como se|what is|what are|why|o que e|pourquoi|qu'?est)\b|\bhuella\b|\bfootprint\b|\bempreinte\b|\bpegada\b|\bndvi\b|\bsentinel\b|\blandsat\b|"
                  r"\b(?:descarga|baja|download|baixe|baixa|telecharge)\w*\b|\bsoil ?grids\b|\bgedi\b|\binforme\b|\bpractica\b|\blayout\b|\batlas\b|\b(?:pinta|colorea|etiqueta|abre|exporta|filtra|selecciona|suma|promedi)\w*\b|"
                  r"\bdioxido\b|\bemisiones (?:de|del) (?:transporte|industria|autos|coches)")
_EQ = re.compile(r"(?:ecuacion(?:es)?|formula|equation|equacao|modelo)\w*\s*(?:es|son|de biomasa|:|=)?\s*[«\"“]([^»\"”]+)[»\"”]", re.I)
_EQ_BARE = re.compile(r"[«\"“]([^»\"”]*\bD\w*\b[^»\"”]*[\^*][^»\"”]*)[»\"”]")


def _plain(text):
    """Sin acentos y con las mismas letras, para buscar la ecuación sin perder sus signos."""
    return text.translate(str.maketrans("áéíóúãçÁÉÍÓÚÃÇ", "aeiouacAEIOUAC"))


def equation_in(text):
    m = _EQ.search(_plain(text)) or _EQ_BARE.search(_plain(text))
    return m[1].strip() if m else None


def _fields_like(context, layer, what):
    return F.guess(_fields(context, layer["id"]), what)


def carbon_intent(text, n, context=None):
    if not _TOPIC.search(n) or not _DO.search(n) or _NOT.search(n):
        return None
    layers = _layers(context, "point", "table")
    ready = [l for l in layers if _fields_like(context, l, "dbh")]
    named = [l for l in _named(n, layers) if normalize(l["name"]) in n]
    trees = next((l for l in named if l in ready), None) or (ready[0] if ready else None)
    if not trees:
        if named or not re.search(r"forest|florest|bosque|selva|arbol|tree|arvore|arbre|foret|inventari|parcela|plot", n):
            return None                          # «calcula la biomasa» con otra capa: que lo vea el modelo
        return _ask("Para calcular el carbono forestal necesito tu inventario de campo: una capa o tabla con un renglón por árbol, su diámetro en centímetros y la clave de su parcela. "
                    "Agrégala al proyecto y vuelve a pedírmelo.")
    args = {"trees": trees["id"]}
    others = [l for l in _layers(context) if l["id"] != trees["id"] and l["kind"] != "raster"]
    plots = [l for l in others if l["kind"] in ("point", "polygon", "table") and _fields_like(context, l, "plot")]
    if plots:
        args["plots"] = plots[0]["id"]
    strata = [l for l in _layers(context, "polygon") if l not in plots and (normalize(l["name"]) in n or re.search(r"estrato|stratum|strata|tipos? de (?:bosque|vegetacion)|rodal", normalize(l["name"])))]
    if strata:
        args["strata"] = strata[0]["id"]
    ha = re.search(r"\b(\d[\d,. ]*?)\s*(?:ha|hectareas?|hectares?)\b", n)
    if ha and not strata:
        args["area_ha"] = _amount(ha[1])
    size, zone, eq = F.parse_area(text), F.zone_in(text), equation_in(text)
    if size:
        args["plot_area"] = "%g" % size
    if zone:
        args["zone"] = zone
    if eq:
        args["equation"] = eq
    names = _fields(context, trees["id"])
    kg = next((f for f in names if re.match(r"(?:biomasa|biomass|biomasse|agb)", normalize(f))), None)
    if kg and not eq and normalize(kg) in n:
        args["biomass"] = kg
    missing = []
    if not size and not _fields_like(context, trees, "plot_area") and not (plots and _fields_like(context, plots[0], "plot_area")):
        missing.append("el tamaño de las parcelas (por ejemplo «parcelas de 400 m²» o «radio de 11.28 m»)")
    if not eq and "biomass" not in args and not (zone and F.ZONES[zone][3]):
        missing.append("la ecuación de biomasa: dime si es selva húmeda, subhúmeda o seca y uso la de Chave (2014), o escribe la de tus especies, como ecuación «0.084*D^2.475»")
    if missing:
        return _ask("Para calcular el carbono forestal de «%s» me falta %s." % (trees["name"], "; ".join(missing)))
    return _plan("Calculo la biomasa, el carbono y el CO₂e de «%s» por parcela y por hectárea, y te lo entrego en Excel y en el mapa." % trees["name"], [{"tool": "forest_carbon", "args": args}])


def _amount(text):
    """«1,250», «1250.5», «12 000» → número. Coma seguida de tres cifras = miles."""
    t = re.sub(r"(?<=\d)[, ](?=\d{3}(?:\D|$))", "", text.strip())
    return float(t.replace(",", ".").replace(" ", "").rstrip("."))


def answered_carbon(question, reply):
    """Si Owen preguntó el tamaño de la parcela o la ecuación y contestaron con eso, lo que se agrega a la petición."""
    if not re.search(r"carbono forestal de «.*me falta|forest carbon of “.*I still need|carbono florestal de «.*falta-me|carbone forestier de « .*il me manque", question or "", re.S):
        return None
    r = (reply or "").strip()
    if not r or len(r) > 400 or not (F.parse_area(r) or F.zone_in(r) or equation_in(r) or re.search(r"\bD\b.*[\^*]", r)):
        return None
    if not equation_in(r) and re.search(r"\bD\b.*[\^*]", r):         # la ecuación sola, sin comillas
        parts = re.split(r",\s+|\s+(?:y|and|e|et)\s+", r)
        mine = [p for p in parts if re.search(r"\bD\b.*[\^*]", p)]
        r = ", ".join([p for p in parts if p not in mine] + ["ecuación «%s»" % "; ".join(p.strip(" .") for p in mine)])
    return r


def to_spanish_phrase(text, context=None):
    """en/pt/fr → la misma petición como la escriben las reglas."""
    found = carbon_intent(text, normalize(text), context)
    if not found:
        return None
    layers = {l["id"]: l["name"] for l in _layers(context)}
    if found[0] != "plan":
        ready = [l for l in _layers(context, "point", "table") if _fields_like(context, l, "dbh")]
        out = "calcula el carbono forestal de los arboles «%s»" % ready[0]["name"] if ready else "calcula el carbono forestal de mi inventario"
        a = {"plot_area": F.parse_area(text), "zone": F.zone_in(text), "equation": equation_in(text)}
    else:
        a = found[1]["steps"][0]["args"]
        out = "calcula el carbono forestal de los arboles «%s»" % layers[a["trees"]]
    if a.get("plot_area"):
        out += ", parcelas de %s m2" % ("%g" % float(a["plot_area"]))
    if a.get("zone"):
        out += ", %s" % a["zone"].replace("_", " ")
    if a.get("strata"):
        out += ", estratos «%s»" % layers[a["strata"]]
    if a.get("area_ha"):
        out += ", %.10g ha" % a["area_ha"]
    if a.get("biomass"):
        out += ", con el campo %s" % a["biomass"]
    if a.get("equation"):
        out += ", ecuación «%s»" % a["equation"]
    return out
