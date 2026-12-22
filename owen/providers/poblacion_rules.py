"""Reglas para los mapas de población de México (Censo de INEGI, se baja la primera vez), en es/en/pt/fr:

- «mapa de población absoluta y relativa de México», «densidad de población por estado», «mapa del crecimiento de la
  población 2010-2020», «pirámide de población de México», «pirámide de población de Jalisco», «población urbana por
  localidad», «hablantes de lengua indígena por municipio», «mapa de la población afromexicana», «saldo neto
  migratorio por estado», «mapa de la PEA por entidad», «population pyramid of Mexico»…
  → make_population_map(topic, level, states)
- variantes con cualquier variable del Censo para todo el país: «mapa de viviendas con internet de México por
  estado», «escolaridad por municipio de todo el país» → make_population_map(variable=…, level)
- crecimiento, migración, población urbana y pirámide de algunos estados: «crecimiento de la población de Jalisco y
  Colima por municipio» → make_population_map(topic, states)

Las demás variables de UN estado siguen en censo_rules (baja el Censo de ese estado, también por AGEB o manzana).
Cede también con seleccionar/filtrar/campo (una capa que ya está cargada) y con otros países.
"""

import re

from ..core import censo, marco, poblacion

_MAP = re.compile(r"\b(?:mapas?|map|maps|carte|cartes|haz\w*|hace\w*|hazme|crea\w*|genera\w*|elabora\w*|dibuja\w*|"
                  r"muestra\w*|show|make|draw|create|faz|fazer|mostre|montre|fais|dame|quiero|necesito|pon\w*|"
                  r"escala|scale|echelle|por (?:estado|entidad|municipio|localidad)|by (?:state|municipality)|"
                  r"tematico|thematic|coropletas?|choropleth)\b")
_MEXICO = re.compile(r"\b(?:mexico|mexicana?|mexicanos?|mexican|mexique|del pais|nacional|national|republica|"
                     r"todo el pais|todos los estados|todas las entidades|todos los municipios|country)\b")
_EDIT = re.compile(r"\b(?:selecciona\w*|select\w*|filtra\w*|filter\w*|campo|field|columna|column|etiqueta\w*|"
                   r"label\w*|buffer|calcula\w*)\b")
_OTHER = re.compile(r"\b(?:mundo|world|monde|estados unidos de america|usa|eeuu|united states|etats unis|brasil|"
                    r"brazil|argentina|peru|colombia|chile|guatemala|espana|spain|canada|europa|africa|asia)\b")
_DOWNLOAD = re.compile(r"\b(?:descarg\w*|baj\w*|download\w*|baix\w*|telecharg\w*|censo de|ageb|manzanas?)\b")


_ONLY_HERE = ("crecimiento", "migracion", "urbana", "piramide")     # el Censo de un estado no los hace
_DETAIL = re.compile(r"\b(?:ageb|agebs|manzanas?|blocks?|descarg\w*|baj[ao]\w*|download\w*|baix\w*|telecharg\w*)\b")


_PLAN_MSG = {"estados": "Hago el mapa «%s» de %s por estado con el Censo de INEGI (lo bajo si hace falta).",
             "municipios": "Hago el mapa «%s» de %s por municipio con el Censo de INEGI (lo bajo si hace falta).",
             "localidades": "Hago el mapa «%s» de %s por localidad con el Censo de INEGI (lo bajo si hace falta)."}


def _plan(args, lv, title, states):
    where = poblacion.place_name(states) if states else "México"
    return "plan", {"message": _PLAN_MSG[lv] % (title, where),
                    "steps": [{"tool": "make_population_map", "args": args}]}


def population_intent(text, n, context=None):
    from .source_rules import _FILE
    if _FILE.search(text) or _OTHER.search(n) or _EDIT.search(n):
        return None
    topic = poblacion.topic_of(n)
    states = [c for c in marco.states_in(n) if c != "00"]
    if not topic and not states and _MEXICO.search(n) and _MAP.search(n) and not _DOWNLOAD.search(n) and \
            re.search(r"\b(?:poblacion|habitantes|population|populacao|gente)\b", n) and \
            not [c for c in censo.variables_in(n) if c != "POBTOT"]:
        topic = "crecimiento" if re.search(r"\b(?:crec\w*|cresc\w*|growth|croissance)\b", n) else "poblacion"
    if not topic:
        return _variable_intent(n, states)
    if topic != "piramide" and not _MAP.search(n):
        return None
    if topic == "piramide":
        if len(states) > 1:
            return "ask_info", {"message": "Hago una pirámide a la vez: ¿de México o de qué estado?"}
        args = {"topic": "piramide"}
        if states:
            args["state"] = marco.state(states[0])["short"]
        place = args.get("state") or "México"
        return "plan", {"message": "Hago la pirámide de población 2020 de %s con el Censo de INEGI." % place,
                        "steps": [{"tool": "make_population_map", "args": args}]}
    if states:
        if topic not in _ONLY_HERE or _DETAIL.search(n):
            return None                       # de un estado: censo_rules baja el Censo de ese estado
    elif _DOWNLOAD.search(n) and not _MEXICO.search(n):
        return None                           # «descarga el censo…» sin estado: censo_rules pregunta cuál
    # «población» sola es muy común: sin México/nacional/escala ni «absoluta/relativa/densidad» no es de aquí
    if topic == "poblacion" and not (_MEXICO.search(n) or poblacion.level_in(n, topic)
                                     or re.search(r"\b(?:absoluta|relativa|densidad|density|densidade|densite)\b", n)):
        return None
    if topic in ("indigena", "afro", "pea", "urbana") and not (_MEXICO.search(n) or poblacion.level_in(n, topic)
                                                               or re.search(r"\bmapa|map|carte\b", n)):
        return None
    level = poblacion.level_in(n, topic)
    args = {"topic": topic}
    if states:
        args["states"] = [marco.state(c)["short"] for c in states]
    lv = poblacion.level_for(topic, level)
    if states and not level and lv == "estados" and "municipios" in poblacion.TOPICS[topic]["levels"]:
        lv = "municipios"
    if level and lv != poblacion.TOPICS[topic]["level"]:
        args["level"] = lv
    return _plan(args, lv, poblacion.title_for(topic), states)


def _variable_intent(n, states):
    """Cualquier otra variable del Censo de TODO el país (o de varios estados) por estado o municipio."""
    if _DOWNLOAD.search(n) or states or not _MAP.search(n):
        return None
    cols = [c for c in censo.variables_in(n) if c != "POBTOT"]
    if not cols:
        return None
    # «hogares con internet»: «hogares» sólo es el denominador de la que se pide
    cols = [c for c in cols if c not in ("TOTHOG", "VIVTOT", "TVIVPARHAB", "TVIVHAB")] or cols
    level = poblacion.level_in(n, "poblacion")
    if not (_MEXICO.search(n) or level in ("estados", "municipios")):
        return None                           # sin país ni escala: censo_rules pregunta el estado
    col = cols[0]
    if col in ("P3YM_HLI", "POB_AFRO", "PEA"):
        topic = {"P3YM_HLI": "indigena", "POB_AFRO": "afro", "PEA": "pea"}[col]
        args = {"topic": topic}
        title = poblacion.title_for(topic)
    else:
        args = {"topic": "variable", "variable": col}
        title = poblacion.title_for("variable", variable=col)
    lv = level if level in ("estados", "municipios") else "estados"
    if lv != "estados":
        args["level"] = lv
    return _plan(args, lv, title, states)


_ES = {"poblacion": "mapa de poblacion absoluta y relativa de mexico", "crecimiento": "mapa del crecimiento de la "
       "poblacion de mexico", "piramide": "piramide de poblacion", "urbana": "mapa de la poblacion urbana de mexico",
       "indigena": "mapa de hablantes de lengua indigena de mexico", "afro": "mapa de la poblacion afromexicana",
       "migracion": "mapa del saldo neto migratorio de mexico", "pea": "mapa de la poblacion economicamente activa "
       "de mexico"}
_PER = {"estados": " por estado", "municipios": " por municipio", "localidades": " por localidad", "nacional": ""}


def to_spanish_phrase(text, context=None):
    from ..core.text import normalize
    n = normalize(text).replace("’", "'")
    found = population_intent(text, n, context)
    if not found or found[0] != "plan":
        return None
    args = found[1]["steps"][0]["args"]
    if args["topic"] == "variable":
        out = "mapa de %s de mexico" % censo.LABEL.get(args["variable"], args["variable"]).lower()
    else:
        out = _ES[args["topic"]]
    if args.get("state"):
        out += " de " + args["state"]
    if args.get("states"):
        out = out.replace(" de mexico", "") + " de " + " y ".join(args["states"])
    if args.get("level"):
        out += _PER[args["level"]]
    return out
