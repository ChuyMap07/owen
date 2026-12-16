"""Reglas para los mapas de población de México (Censo 2020 dentro del complemento), en es/en/pt/fr:

- «mapa de población absoluta y relativa de México», «densidad de población por estado», «mapa del crecimiento de la
  población 2010-2020», «pirámide de población de México», «pirámide de población de Jalisco», «población urbana por
  localidad», «hablantes de lengua indígena por municipio», «mapa de la población afromexicana», «saldo neto
  migratorio por estado», «mapa de la PEA por entidad», «population pyramid of Mexico»…
  → make_population_map(topic, level, state)

Son mapas de TODO el país. Si la frase nombra un estado (salvo la pirámide), es el Censo de ese estado
(censo_rules: «población indígena por municipio de Chiapas»). Cede también con seleccionar/filtrar/campo (una capa
que ya está cargada) y con otros países.
"""

import re

from ..core import marco, poblacion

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


def population_intent(text, n, context=None):
    from .source_rules import _FILE
    if _FILE.search(text) or _OTHER.search(n) or _EDIT.search(n):
        return None
    topic = poblacion.topic_of(n)
    if not topic:
        return None
    if topic != "piramide" and not _MAP.search(n):
        return None
    states = [c for c in marco.states_in(n) if c != "00"]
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
        return None                           # de un estado: censo_rules baja el Censo de ese estado
    if _DOWNLOAD.search(n) and not _MEXICO.search(n):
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
    if level and level != poblacion.TOPICS[topic]["level"]:
        args["level"] = level
    lv = level or poblacion.TOPICS[topic]["level"]
    msg = {"estados": "Hago el mapa «%s» de México por estado con el Censo de INEGI.",
           "municipios": "Hago el mapa «%s» de México por municipio con el Censo de INEGI.",
           "localidades": "Hago el mapa «%s» de México por localidad con el Censo de INEGI."}[lv]
    return "plan", {"message": msg % poblacion.title_for(topic),
                    "steps": [{"tool": "make_population_map", "args": args}]}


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
    out = _ES[args["topic"]]
    if args.get("state"):
        out += " de " + args["state"]
    if args.get("level"):
        out += _PER[args["level"]]
    return out
