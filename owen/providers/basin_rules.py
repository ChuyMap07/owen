"""«Saca los parámetros geomorfológicos de la cuenca», «la morfometría de las cuencas en Excel», «dame la plantilla de geomorfología» →
basin_geomorphology. Los datos sueltos («calcula el índice de Gravelius», «haz la curva hipsométrica») siguen en course_hydro."""

import re

from ..core.text import normalize
from .course_layers import _ask, _basin, _dem, _layers, _named, _num, _plan, _streams

_BASIN = r"cuencas?|subcuencas?|microcuencas?|basins?|sub-?basins?|watersheds?|catchments?|bacias?|sub-?bacias?|bassins?(?: versants?)?"
_TOPIC = re.compile(r"\b(?:geo)?morfometri\w*|\bgeomorfometri\w*|\bgeo-?morfolog\w*|\bgeo-?morpholog\w*|\b(?:geo)?morphometr\w*|\bmorphometri\w*")
_PART = re.compile(r"\bhipsometri\w*|\bhypsometri\w*|\bgravelius\b|\bcompacidad\w*|\bcompactness\b|\bcompacidade\b|\bcompacite\b|\bfrecuencias? altimetric\w*|"
                   r"\brectangulo equivalente\b|\bfactor de forma\b|\belongacion\b|\bdensidad de drenaje\b|\baltitud(?:es)? (?:media|mediana|frecuente)s?")
_BOOK = re.compile(r"\bexcel\b|\bxlsx?\b|\bhojas? de calculo\b|\bspread ?sheets?\b|\bworkbook\b|\bplanil(?:ha|la)s?\b|\btableur\b|\bfeuilles? de calcul\b|\blibro de calculo\b")
_BLANK = re.compile(r"\bplantillas?\b|\btemplates?\b|\bmodelos? em branco\b|\bmodele vierge\b|\ben blanco\b|\bem branco\b|\bblank\b|\bmachote\b|\bgabarits?\b")
_NOT = re.compile(r"^[¿?]?\s*(?:que|para que|por que|cual es la diferencia|como se|what|why|o que|por que|qu'?est|pourquoi)\b|\bpracticas?\b|\bejercicios?\b|\brecetas?\b|"
                  r"\bprocedimientos?\b|\binforme\b|\breporte\b|\bword\b|\blayout\b|\batlas\b|\bdashboard\b|\b(?:descarga|baja|download|baixa|telecharge)\w*\b|\bunidades geomorf|"
                  r"\b(?:abre|open|carga|load|agrega)\w*\b.*\.xlsx?\b|\b(?:une|unir|join)\b")


def basin_intent(text, n, context=None):
    topic, book, part = _TOPIC.search(n), _BOOK.search(n), _PART.search(n)
    about = re.search(r"\b(?:%s)\b" % _BASIN, n)
    if _NOT.search(n) or not (topic or (book and (part or about))):
        return None
    if topic and not (about or book or _BLANK.search(n) or re.search(r"\bparamet\w*|\bindic\w*", n)):
        return None                              # «geomorfología» a secas puede ser una capa o un tema
    if _BLANK.search(n):
        return _plan("Te hago la plantilla de Excel en blanco para llenarla a mano.", [{"tool": "basin_geomorphology", "args": {"template": True}}])
    if book and about and not (topic or part) and not re.search(r"\bparamet\w*|\bindic\w*|\banali\w*|\bmide\w*|\bmedi\w*|\bmeasure\w*", n):
        return None                              # «exporta la cuenca a Excel» es su tabla de atributos
    polys = [l for l in _layers(context, "polygon")]
    many = [l for l in _named(n, polys) if normalize(l["name"]) in n]
    base = [many[0]] if len(many) == 1 else many or ([_basin(n, context)] if _basin(n, context) else [])
    if not base and re.search(r"subcuenca|microcuenca|sub-?bac|sub-?basin", n + " " + " ".join(normalize(l["name"]) for l in polys)):
        base = [l for l in polys if re.search(r"cuenca|basin|bacia|bassin", normalize(l["name"]))][-1:]
    d, s = _dem(n, context), _streams(n, context)
    if not (base and d):
        if not (book or re.search(r"geomorf|geomorph", n)):
            return None                          # sin MDE, la morfometría rápida todavía da área, perímetro y Gravelius
        if not base:
            return _ask("¿Cuál es la capa de la cuenca (polígono)? Si aún no la tienes: «delimita la cuenca con salida en x, y».")
        return _ask("¿Qué MDE uso para la cuenca? Si no tienes uno: «descarga el relieve de Copernicus de %s»." % base[0]["name"])
    args = {"basins": [l["id"] for l in base], "dem": d["id"]}
    if s:
        args["streams"] = s["id"]
    step = _num(r"\b(?:cada|every|a cada|tous les|toutes les) (\d+(?:[.,]\d+)?)\s*(?:m|metros|meters|metres)\b", n) or \
        _num(r"\b(?:intervalos?|equidistancia|franjas|clases|interval|intervalle)\s*(?:altimetricos?)?\s*(?:de|of)?\s*(\d+(?:[.,]\d+)?)\s*(?:m|metros|meters|metres)\b", n)
    if step:
        args["interval"] = step
    say = "Calculo los parámetros geomorfológicos de «%s» y los entrego en Excel con sus gráficas." % base[0]["name"] if len(base) == 1 else \
        "Calculo los parámetros geomorfológicos de %d cuencas y las comparo en un solo Excel." % len(base)
    return _plan(say, [{"tool": "basin_geomorphology", "args": args}])


def to_spanish_phrase(text, context=None):
    """en/pt/fr → la misma petición como la escriben las reglas."""
    n = normalize(text)
    found = basin_intent(text, n, context)
    if not found:
        return None
    if found[0] != "plan":
        return "parametros geomorfologicos de la cuenca en excel"
    a = found[1]["steps"][0]["args"]
    if a.get("template"):
        return "dame la plantilla en blanco de geomorfologia de cuencas en excel"
    names = {l["id"]: l["name"] for l in _layers(context)}
    out = "parametros geomorfologicos de las cuencas %s en excel con el mde «%s»" % (" y ".join("«%s»" % names[i] for i in a["basins"]), names[a["dem"]])
    if a.get("streams"):
        out += " y los rios «%s»" % names[a["streams"]]
    return out + (" cada %g m" % a["interval"] if a.get("interval") else "")
