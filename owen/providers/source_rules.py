"""Reglas para las fuentes de datos (INEGI), en es/en/pt/fr (normalize quita acentos):

- «descarga las cartas H13A11 y G14C15», «descarga las cartas seleccionadas» → download_inegi_charts
- «agrega todas las curvas de nivel de todas las cartas», «carga los ríos y caminos de H13A11 y I12C83»
  → load_inegi_layers (de lo ya descargado)
- «¿qué cartas tengo descargadas?» → list_inegi_downloads
"""

import re

from ..core import inegi

_VERB = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alas|ala|en)|obten\w*|consigue\w*|traeme|download\w*|"
                   r"get|fetch|grab|baix\w*|telecharg\w*|recupere?)\b")
_WHAT = re.compile(r"\b(?:cartas?|claves?|hojas?|charts?|sheets?|maps?|mapas?|folhas?|cartes?|feuilles?|inegi)\b")
_SELECTED = re.compile(r"\b(?:seleccionad\w*|selected|selecionad\w*|selectionne\w*|de la seleccion|"
                       r"de (?:la|esta) capa|del indice|selectionnee?s?)\b")
_LOADV = re.compile(r"\b(?:carga\w*|agrega\w*|anade\w*|pon|ponme|ponlas|muestra\w*|abre|abreme|mete\w*|"
                    r"load|add|show|open|put|carregue|carrega|adicione|mostre|abra|coloque|charge|ajoute|affiche|"
                    r"ouvre|mets)\b")
_SOURCE = re.compile(r"\b(?:cartas?|inegi|descargad\w*|downloaded|baixad\w*|telecharge\w*|charts?|sheets?|"
                     r"cartes?|folhas?|feuilles?)\b")
_LIST = re.compile(r"\b(?:que|cuales|which|what|quais|quelles?)\b.*\b(?:cartas?|charts?|sheets?|cartes?)\b.*"
                   r"\b(?:descargad\w*|tengo|hay|downloaded|have|baixad\w*|tenho|telechargee?s?|j ai)\b|"
                   r"\b(?:lista|muestra\w*|list|show|liste|mostre)\b.*\bcartas? (?:descargadas|de inegi)\b")


_FILE = re.compile(r"[a-zA-Z]:[\\/]|\.(?:shp|gpkg|tif|tiff|csv|geojson|kml|kmz|dxf|xlsx?)\b|(?:^|\s)/\S+|"
                   r"\b(?:shapefile|archivo|file|fichier|arquivo|carpeta|folder|dossier|pasta|url|wms|wfs)\b",
                   re.I)


_INDEX = re.compile(r"\b(?:muestra\w*|ensena\w*|carga\w*|agrega\w*|pon|ponme|abre|abreme|ver|veo|quiero ver|"
                    r"show|load|add|open|display|see|mostre|carregue|adicione|abra|ver|affiche|charge|ajoute|"
                    r"ouvre|montre|voir)\b.*\b(?:indice|index)\b(?:.*\b(?:cartas?|charts?|cartes?|inegi|"
                    r"50 ?000|50k|topografic\w*|topographi\w*))?|\bindice de (?:las )?cartas\b|"
                    r"\b(?:chart|sheet) index\b|\bindex des cartes\b")
_PLUGIN = re.compile(r"\b(?:complemento|plugin|extension|extensao)\b")
_AREA = re.compile(r"\b(?:caen?|caigan|cubren?|cubra|tocan?|toquen|intersect\w*|dentro|adentro|"
                   r"fall\w*|cover\w*|inside|within|touch\w*|overlap\w*|caem|cobrem|cobre|estao|ficam|"
                   r"tombent|tombe|couvrent|couvre|recouvrent|touchent)\b|\b(?:de|en|para|of|in|for|da|do|na|no|"
                   r"de la|du|dans) (?:el |la |mi |ese |este |esa |esta |my |the |this |that |meu |minha |esse |"
                   r"este |ma |mon |ce |cette )?(?:poligono|polygon|poligonos|area de estudio|zona de estudio|"
                   r"study area|area d etude|zone d etude|area|zona|zone)\b")
_WHICH = re.compile(r"^[¿]?(?:que|cuales|which|what|quais|quelles?)\b")


# «la que acabas de descargar», «esa carta», «la última estación»… (texto ya normalizado: sin acentos)
_LATEST = re.compile(
    r"\b(?:(?:que|la que|las que|lo que|el que|los que)\s+(?:acab\w* de|recien)\s+(?:descarg\w*|baj\w*|traer|traj\w*)|"
    r"que (?:descargaste|descargue|descargamos|bajaste|baje|bajamos|trajiste)|recien (?:descargad\w*|bajad\w*)|"
    r"(?:la |el |las |los )?ultim[ao]s? (?:cartas?|estacion\w*|descargad\w*|hojas?)|"
    r"(?:esa|esta|esas|estas) (?:cartas?|hojas?|estacion\w*)|"
    r"(?:i |you )?just downloaded|last (?:downloaded|chart|map|station|sheet)|(?:that|this) (?:chart|sheet|station)|"
    r"(?:que )?(?:voce )?acab\w* de baix\w*|ultim[ao] (?:carta|estacao|folha|baixad\w*)|(?:essa|esta) (?:carta|estacao|folha)|"
    r"(?:que tu )?viens? de telecharg\w*|derniere (?:carte|station|feuille)|(?:cette) (?:carte|station|feuille))\b")
_WANT = re.compile(r"\b(?:quiero|dame|necesito|me (?:cargas|pones|agregas|anades|muestras)|want|give me|quero|"
                   r"preciso|me de|je veux|donne\w*)\b")


_ALL = re.compile(r"\b(?:tod[ao]s (?:las |mis |los |as )?(?:cartas|hojas|descargad\w*)|cada carta|"
                  r"(?:las|mis) cartas(?! que acabas| que descargue)|todas|all (?:the |my )?(?:charts|sheets|maps|"
                  r"downloaded)|every (?:chart|sheet)|each chart|toutes les cartes|chaque carte|"
                  r"todas as cartas|(?:as|minhas) cartas|cada carta)\b")


def latest_in(context, prefix):
    """La clave «más reciente» de la línea de contexto que empieza con `prefix` (p. ej. «Cartas de INEGI descargadas»)."""
    for line in str(context or "").splitlines():
        if line.startswith(prefix):
            m = re.search(r"la m[aá]s reciente: ([\w-]+)", line)
            if m:
                return m.group(1)
            only = re.findall(r"(?::|,)\s*([A-Z]\d{2}-?[A-D0-9][\w-]*|\d{4,5})(?=,|$|;| \()", line)
            return only[0] if len(only) == 1 else None
    return None


def strip_latest(n):
    return _LATEST.sub(" ", n)


def area_layer(text, context):
    """Capa de área que nombra la frase; «este/ese polígono» o «mi área» sin nombre → la capa activa."""
    from ..core import gis_knowledge as gk
    layers = [l for l in gk.context_layers(context or "") if l["kind"] not in ("raster", "table")
              and "indice de cartas" not in normalize_name(l["name"])
              and "estaciones climatologicas smn" not in normalize_name(l["name"])]
    named = gk.mentioned_layers(text, layers) if layers else []
    if named:
        return named[0]["id"], named[0]["name"]
    return "capa activa", None


def normalize_name(name):
    from ..core.text import normalize
    return normalize(name or "")


def area_intent(text, n, context=None):
    """«descarga las cartas que caen en ese polígono» / «¿qué cartas cubren municipios?»."""
    if not re.search(r"\b(?:cartas?|charts?|sheets?|cartes?|folhas?|feuilles?)\b", n) or not _AREA.search(n):
        return None
    if inegi.codes_in(text) or _SELECTED.search(n):
        return None
    area, name = area_layer(text, context)
    if _VERB.search(n):
        msg = ("Descargo de INEGI las cartas que caen en «%s»." % name) if name else \
            "Descargo de INEGI las cartas que caen en la capa activa."
        return "plan", {"message": msg,
                        "steps": [{"tool": "download_inegi_charts", "args": {"area": area}}]}
    if _WHICH.search(n) or re.search(r"\b(?:dime|lista|muestra\w*|tell me|list|show|diga|liste|dis-moi)\b", n):
        return "plan", {"message": "Busco qué cartas caen en esa área.",
                        "steps": [{"tool": "inegi_charts_for_area", "args": {"area": area}}]}
    return None


# lo que puede acompañar a «índice» para que sea el de cartas topográficas de INEGI
_INDEX_TAIL = re.compile(r"\b(?:de|del|la|las|el|los|en|al|a|mi|the|of|on|to|in|my|da|do|das|dos|no|du|des|le|les|sur|dans|"
                         r"cartas?|charts?|cartes?|hojas?|sheets?|folhas?|feuilles?|mapas?|maps?|topografic\w*|topographi\w*|"
                         r"inegi|mexico|mexicanas?|mexique|nacional|nationale?|republica|pais|completo|escala|scale|echelle|mil|"
                         r"mapa|lienzo|canvas|pantalla|proyecto|qgis|por favor|please|s il vous plait|otra vez|again|de nuevo|"
                         r"ya|owen|con|with|avec|com|y|and|descargad\w*|downloaded|baixad\w*|vectorial\w*|disponibles?|available|1|50|000|50k|50000)\b|[^a-z0-9]+")


def index_intent(text, n, context=None):
    """El índice 1:50 000 de INEGI. «El índice de geología» o «el índice de calor» no son ése: antes cualquier
    «muestra el índice de…» lo abría."""
    tail = re.split(r"\b(?:indice|index)\b", n, maxsplit=1)
    if len(tail) > 1 and _INDEX_TAIL.sub("", tail[1]):
        return None
    if _INDEX.search(n) and not _PLUGIN.search(n) and not _AREA.search(n):
        return "plan", {"message": "Muestro el índice de cartas 1:50 000 de INEGI.",
                        "steps": [{"tool": "show_inegi_index", "args": {}}]}
    return None


def _labels(prefixes, n=""):
    names = {p: label for p, label, _w in inegi.THEMES}
    out = []
    for p in prefixes:
        # «carreteras» / «calles» comparten tema (vialidades): se conserva la palabra para no cargar ambas
        named = [k for k, ws in inegi.ALIAS_WORDS.items() if inegi.KEY_ALIASES[k][0] == p and
                 any(re.search(r"\b%s\b" % w, n) for w in ws)]
        if named and len(named) < len([k for k in inegi.ALIAS_WORDS if inegi.KEY_ALIASES[k][0] == p]):
            out.append(inegi.KEY_ALIASES[named[0]][1].lower())
        else:
            out.append(names.get(p, p).lower())
    return ", ".join(out)


def load_intent(text, n, context=None):
    """«agrega todas las curvas de nivel de todas las cartas» → load_inegi_layers."""
    latest = bool(_LATEST.search(n))
    nn = strip_latest(n)                    # «la que acabas de descargar» no es pedir otra descarga
    nn = re.sub(r"\b(?:descargad[ao]s?|downloaded|baixad[ao]s|telecharge[e]?s)\b", " ", nn)   # «las cartas descargadas»
    # Sin verbo vale si señala la carta recién bajada: «(quiero) las curvas de nivel de la carta que acabas de
    # descargar» (la limpieza del chat quita «quiero»). Con «haz/calcula…» o un DEM serían curvas de un ráster.
    bare = latest and not re.search(r"\b(?:haz\w*|calcul\w*|genera\w*|crea\w*|extrae\w*|dem|mde|raster|"
                                    r"make|compute|generate|create)\b", nn)
    if not (_LOADV.search(nn) or _WANT.search(nn) or bare) or _VERB.search(nn) or _FILE.search(text):
        return None
    themes = inegi.themes_in(text)
    codes = inegi.codes_in(text)
    if not themes and codes and re.search(r"\b(?:todo|todas (?:las|sus) capas|everything|all (?:the |its )?layers)\b", n) and \
            not re.search(r"\bgeolog\w*|\bsgm\b", n):              # «carga todas las capas de la F14A37»
        return "plan", {"message": "Cargo todas las capas de %s de INEGI." % ", ".join(codes),
                        "steps": [{"tool": "load_inegi_layers", "args": {"what": "todo", "codes": codes}}]}
    if not themes:
        return None
    guessed = False
    if not codes and (latest or not _ALL.search(n)):
        # «agrega las curvas de nivel» (sin clave): la carta más reciente, no las de días anteriores; todas sólo
        # si lo pide («de todas las cartas», «de las cartas descargadas»)
        last = latest_in(context, "Cartas de INEGI descargadas")
        if last:
            codes = [last]
            guessed = not latest
    have = "Cartas de INEGI descargadas" in (context or "")
    if not (codes or _SOURCE.search(n) or have):
        return None
    if (not codes or guessed) and not _SOURCE.search(n) and context:     # «carga los ríos»: si es una capa del
        from ..core import gis_knowledge as gk                             # proyecto, no es INEGI
        if gk.mentioned_layers(text, gk.context_layers(context)):
            return None
    args = {"what": _labels(themes, n)}
    if codes:
        args["codes"] = codes
    msg = ("Cargo %s de %s de INEGI." % (args["what"], ", ".join(codes))) if codes else \
        ("Cargo %s de todas las cartas descargadas de INEGI." % args["what"])
    if guessed and "la más reciente" in (context or ""):
        msg = ("Cargo %s de %s, la carta más reciente (para todas, pide «de todas las cartas»)." %
               (args["what"], codes[0]))
    return "plan", {"message": msg,
                    "steps": [{"tool": "load_inegi_layers", "args": args}]}


def download_intent(text, n, context=None):
    from .priority import first
    return first("fuentes", text, n, context)    # clima > SMN > SGM > otros países > INEGI: priority.LEVELS


def list_intent(text, n, context=None):
    if _LIST.search(n):
        return "plan", {"message": "Reviso las cartas de INEGI descargadas.",
                        "steps": [{"tool": "list_inegi_downloads", "args": {}}]}
    return None


def inegi_download_intent(text, n, context=None):
    if not _VERB.search(n):
        return None
    codes = inegi.codes_in(re.sub(r"(?i)(?<![\w\\/])([A-I]\d{2})-([A-D]\d{2})\b", r"\1\2", str(text)))    # «G14-C73» = G14C73
    if codes:
        if not (_WHAT.search(n) or len(" ".join(n.split())) < 60):
            return None
        msg = ("Descargo de INEGI la carta %s en SHP, la edición más reciente." % codes[0]) if len(codes) == 1 else \
            ("Descargo de INEGI %d cartas (%s) en SHP, la edición más reciente." % (len(codes), ", ".join(codes)))
        steps = [{"tool": "download_inegi_charts", "args": {"codes": codes}}]
        themes = inegi.themes_in(text)       # «descarga la F14B24 y cárgame las curvas de nivel»: dos pasos
        if themes and (_LOADV.search(n) or _WANT.search(n) or re.search(r"\b(?:con sus|y sus|with (?:its|their)|"
                                                                        r"com (?:suas|seus)|avec ses)\b", n)):
            what = _labels(themes, n)
            steps.append({"tool": "load_inegi_layers", "args": {"what": what, "codes": codes}})
            msg = msg[:-1] + " y cargo %s al proyecto." % what
        return "plan", {"message": msg, "steps": steps}
    if _WHAT.search(n) and _SELECTED.search(n):
        return "plan", {"message": "Descargo de INEGI las cartas seleccionadas de la capa activa.",
                        "steps": [{"tool": "download_inegi_charts", "args": {"layer": "capa activa"}}]}
    return None
