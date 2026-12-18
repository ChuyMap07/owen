"""Reglas (sin modelo) para las herramientas de datos, selección, orden de capas, coordenadas y ráster.

`data_intent(text, n, context)` devuelve uno de:
    ("plan", {"message", "steps"})          -> ejecutar esos pasos
    ("ask_info", {"message"})               -> falta un dato: preguntar
    ("measure_place", {"what", "layer"?})   -> localizar un lugar con find_features y medirlo
    None                                    -> no es de aquí (siguen las demás reglas o el modelo)

Sólo responde cuando la petición es clara y las capas/campos se reconocen en el contexto del proyecto;
lo dudoso o compuesto se deja al modelo. Puro: sin QGIS.
"""

import re

from ..core import gis_knowledge as gk
from ..core.designer import in_designer
from ..core.text import normalize

_VERBS = (r"selecciona|deselecciona|pinta|colorea|filtra|crea|creame|haz|hazme|extrae|acercate|zoom|muestra|oculta|"
          r"busca|genera|exporta|saca|calcula|cambia|pon|ponle|agrega|anade|guarda|abre|duplica|sube|baja|mueve|"
          r"etiqueta|carga|quita|borra|elimina|invierte|recorta|une|dime|cuenta")
# Varias órdenes en una frase: mejor que las planee el modelo.
_COMPOUND = re.compile(r"[;\n]|\b(?:y|e|luego|despues|ademas|tambien)\s+(?:luego\s+|despues\s+|tambien\s+)?"
                       r"(?:(?:%s)\b|\w{3,}(?:ala|alo|ale|alas|alos|ela|elo|ele|nla|nlo|nle))" % _VERBS)
_ACTIVE = re.compile(r"\b(?:mi capa|esta capa|(?:la )?capa activa|capa actual|(?:la )?capa seleccionada)\b")
_SELECTED = re.compile(r"\b(?:seleccion|s\w{0,2}lec+ionad[oa]s?)\b")

_ZOOM_FULL = re.compile(
    r"\b(?:zoom|vista)\s+(?:a\s+|al\s+|de\s+)?(?:total|completo|completa|general|todo|toda la extension|"
    r"todo el mapa|todo el proyecto|todas las capas|(?:la\s+)?extension (?:completa|total))\b|"
    r"\b(?:ver|ve|muestrame|muestra|ensename)\s+(?:a\s+)?todo el (?:mapa|proyecto)\b|"
    r"\bzoom(?:ea)?\s+(?:a\s+)?(?:la\s+)?extension (?:completa|total)\b|"
    r"\baleja(?:te)?\s+(?:hasta|para)\s+ver\s+todo\b|^(?:ver todo|zoom a todo|muestrame todo|vista completa)$")
_CLEAR_SEL = re.compile(r"\b(?:deselecciona\w*|desmarca\w*)\b|\b(?:quita\w*|limpia\w*|borra\w*|elimina\w*|cancela\w*)\s+"
                        r"(?:la\s+|toda la\s+|las\s+|todas las\s+)?seleccion(?:es)?\b")
_INVERT_SEL = re.compile(r"\binvi?er\w+\s+(?:la\s+)?seleccion\b")
_ZOOM_SEL = re.compile(r"\b(?:zoom|acerca\w*|ve|ir|centra\w*|enfoca\w*|llevame)\b.*\b(?:a|en|sobre)\s+(?:la seleccion|"
                       r"lo seleccionado|l[oa]s seleccionad[oa]s|(?:las\s+)?entidades seleccionadas|"
                       r"(?:los\s+)?objetos seleccionados)\b")
_SAVE_PROJECT = re.compile(r"\b(?:guarda\w*|salva\w*)\s+(?:el\s+|mi\s+|este\s+)?proyecto\b")
_ATTR_TABLE = re.compile(r"\b(?:abre\w*|abrir|muestra\w*|mostrar|ver|ensena\w*)\s+(?:la\s+|su\s+)?tabla"
                         r"(?:\s+de\s+atributos)?\b")
_DUPLICATE = re.compile(r"\b(?:duplica\w*|haz(?:me)? (?:una )?copia de|copia)\s+(?:la\s+|mi\s+)?capa\b|"
                        r"\bduplica\w*\b")
_MOVE_VERB = re.compile(r"\b(?:sube\w*|subir|baja\w*|bajar|mueve\w*|mover|manda\w*|mandar|pon\w*|poner|coloca\w*|"
                        r"pasa\w*|pasar|lleva\w*|envia\w*|trae\w*|deja\w*)\b")
_MOVE_TOP = re.compile(r"\b(?:hasta arriba|arriba de tod[oa]s?|al frente|encima de tod[oa]s?|al principio|"
                       r"hasta el frente|por encima de tod[oa]s?|al tope|primer lugar)\b")
_MOVE_BOTTOM = re.compile(r"\b(?:hasta abajo|al fondo|abajo de tod[oa]s?|debajo de tod[oa]s?|al final|hasta el fondo|"
                          r"por debajo de tod[oa]s?|ultimo lugar)\b")
_MOVE_ABOVE = re.compile(r"\b(?:encima de|arriba de|por encima de|sobre)\b")
_MOVE_BELOW = re.compile(r"\b(?:debajo de|abajo de|por debajo de|detras de)\b")
_MAKE_SHADE = re.compile(r"^(?:haz|hazme|genera\w*|crea\w*|calcula\w*|saca\w*)\s+(?:un|el)\s+(?:relieve\s+)?sombreado"
                         r"(?:\s+del?\s+(?P<dem>.+?))?\s+y\s+(?:ponlo|ponla|colocalo|metelo|dejalo|mandalo|pasalo)\s+"
                         r"(?P<pos>debajo|abajo|encima|arriba)\s+de\s+(?P<ref>.+)$")
_COORDS = re.compile(r"(?<![\d.])(?P<a>-?\d{1,3}\.\d+)\s*[°]?\s*(?:,|;|\s)\s*(?P<b>-?\d{1,3}\.\d+)(?![\d.])")
_GO = re.compile(r"\b(?:ve|ir|vamos|llevame|zoom|centra\w*|acerca\w*|ubica\w*|coordenadas?|lat|latitud|posicion|punto)\b")
_SCALE = re.compile(r"\b(?:escala\s+)?1\s*:\s*(?P<s>\d[\d,. ]*\d)\b")
_COUNT_BY = re.compile(r"\bcuant[oa]s\s+(?P<what>.+?)\s+(?:hay\s+|existen\s+|tengo\s+)?(?:por|segun|para cada|en cada)\s+"
                       r"(?:cada\s+)?(?P<field>[\w ]+?)\s*[?.!]*$")
_STAT_BY = re.compile(r"\b(?P<stat>suma|total|promedio|media|maximo|minimo)\s+(?:de\s+|del\s+)?(?:la\s+|el\s+)?"
                      r"(?P<value>[\w ]+?)\s+(?:por|segun|para cada)\s+(?:cada\s+)?(?P<field>[\w ]+?)"
                      r"(?:\s+(?:de|en|del)\s+(?:la\s+|el\s+|los\s+|las\s+)?(?:capa\s+)?(?P<layer>.+?))?\s*[?.!]*$")
_TOP_N = re.compile(r"\b(?:(?:l[oa]s\s+)?(?P<n>\d+)|(?P<one>el|la))\s+(?P<what>.+?)\s+(?:con|de)\s+"
                    r"(?P<dir>mayor|mas|menor|menos)\s+(?P<field>[\w ]+?)\s*[?.!]*$")
_SUPERLATIVE = re.compile(r"\b(?:(?:l[oa]s\s+)?(?P<n>\d+)|(?P<one>el|la))\s+(?P<what>.+?)\s+(?P<dir>mas|menos)\s+"
                          r"(?P<adj>poblad\w+|grandes?|extens\w+|pequen\w+|chic\w+|larg\w+|cort\w+|alt\w+|baj\w+)"
                          r"\s*[?.!]*$")
_SMALL = re.compile(r"^(?:pequen|chic|cort|baj)")
_MEASURE_SEL = re.compile(r"\b(?:longitud|largo|area|superficie|perimetro|extension|medida)\s+(?:total\s+)?de\s+"
                          r"(?:lo seleccionado|la seleccion|l[oa]s\s+(?:\w+\s+)?seleccionad[oa]s)\b")
_MEASURE = re.compile(
    r"\b(?:cuanto\s+mide\w*|cuanto\s+ocupa\w*|que\s+(?:area|superficie|longitud|extension|tamano|perimetro)\s+"
    r"(?:total\s+)?(?:tiene\w*|ocupa\w*|mide\w*|abarca\w*)|cual\s+es\s+(?:el\s+area|la\s+superficie|la\s+longitud|"
    r"el\s+perimetro|la\s+extension)(?:\s+total)?\s+de|(?:superficie|longitud|area|extension)\s+total\s+de|"
    r"^mide(?:me)?|cuant[oa]s\s+(?:km2?|kilometros|hectareas|has?|metros)(?:\s+cuadrados)?\s+"
    r"(?:de|tiene\w*|mide\w*|hay(?:\s+de|\s+en)?|ocupa\w*|suman?))\s+(?P<what>.+?)\s*[?.!]*$")
_CALC_VERB = re.compile(r"\b(?:calcula\w*|agrega\w*|anade\w*|crea\w*|obten\w*|saca\w*|pon\w*|genera\w*)\b")
_CALC_WHAT = re.compile(r"\b(?P<m>area|superficie|perimetro|longitud|largo)\b")
_CALC_UNIT = re.compile(r"\b(?P<u>km2|km 2|kilometros cuadrados|hectareas|has?|m2|metros cuadrados|km|kilometros|"
                        r"metros)\b")
_FIELD_WORD = re.compile(r"\b(?:campo|columna|atributo)s?\b")
_COORD_FIELDS = re.compile(r"\b(?:agrega\w*|anade\w*|calcula\w*|crea\w*|pon\w*)\b.*\b(?:coordenadas|latitud y longitud|"
                           r"longitud y latitud|lat(?:itud)? ?(?:y|/) ?lon(?:gitud)?|x ?(?:y|/|,) ?y)\b.*"
                           r"\b(?:campos?|columnas?|tabla|atributos|a (?:la|los|las|cada)|de (?:la|los|las|cada))\b")
_RASTER_STAT = re.compile(r"\b(?:altitud|elevacion|altura|cota|valor)\w*\s+(?:maxim\w*|minim\w*|medi[ao]|promedio|"
                          r"mas alt\w*|mas baj\w*)\b|\b(?:maxim\w*|minim\w*|medi[ao]|promedio|mayor|menor)\s+"
                          r"(?:altitud|elevacion|altura|cota)\b|\b(?:estadisticas?|rango de valores|minimo y maximo|"
                          r"valores? (?:minimo|maximo))\s+(?:del?|de la)\s+(?:raster|dem|mde|imagen|capa raster)\b|"
                          r"\bpunto mas (?:alto|bajo)\b|\bque tan alto\b")
_ZONAL = re.compile(r"\b(?:estadisticas? zonal\w*|zonal)\b|\b(?:altitud|elevacion|altura|pendiente|ndvi|precipitacion|"
                    r"temperatura|valor)\s+(?P<stat>medi[ao]|promedio|maxim[ao]|minim[ao])\s+(?:del?\s+.{2,60}?\s+)?"
                    r"(?:por|de cada|en cada|para cada)\b|\b(?P<stat2>medi[ao]|promedio|maxim[ao]|minim[ao])\s+de\s+"
                    r"(?:altitud|elevacion|altura|pendiente|ndvi)\s+(?:por|de cada|en cada)\b")
_JOIN = re.compile(r"\b(?:une|unir|uneme|junta|juntar|enlaza|enlazar|relaciona|relacionar|vincula|vincular|"
                   r"haz(?:me)? (?:un |una )?(?:join|union)(?: de)?|join)\s+(?P<a>.+?)\s+(?:a|con|en)\s+(?P<b>.+?)\s+"
                   r"(?:por|usando|mediante|a traves de)\s+(?:el\s+|la\s+)?(?:campo\s+|clave\s+|columna\s+)?"
                   r"(?P<f>\w+)\s*[?.!]*$")
_HEATMAP = re.compile(r"\b(?:mapa de calor|heat ?map|mapa de densidad)\b")
_PROPORTIONAL = re.compile(r"\b(?:simbolos? proporcional\w*|proporcional(?:es)? a|tamano (?:segun|proporcional|por)|"
                           r"circulos proporcionales|burbujas)\b.*?\b(?:por|segun|a|con|usando)\s+(?:el\s+|la\s+)?"
                           r"(?:campo\s+)?(?P<field>\w+)\s*[?.!]*$")
_FEATURE_COUNT = re.compile(r"\b(?:conteo|numero|cantidad|recuento|total)\s+de\s+(?:entidades|objetos|elementos|"
                            r"registros)\b.*\b(?:leyenda|panel|capas|nombre)\b|\bmuestra\w*\s+(?:el\s+)?conteo de "
                            r"entidades\b")
_HIDE = re.compile(r"\b(?:quita\w*|oculta\w*|desactiva\w*|esconde\w*|apaga\w*)\b")
_NDVI = re.compile(r"\bndvi\b")
_BAND_NUMS = re.compile(r"\bbandas?\s+(?P<a>\d{1,2})\s*(?:y|,|/|e)\s*(?P<b>\d{1,2})\b")
_NIR_HINT = re.compile(r"nir|infrarroj|b0?8a?\b|b0?5\b|_8\b|_5\b")
_RED_HINT = re.compile(r"\bred\b|roj[oa]|b0?4\b|_4\b")
_CSV_PATH = re.compile(r"([a-zA-Z]:[\\/][^\n\"']*?\.(?:csv|txt|tsv)|(?:/|~/)[^\s\"']+\.(?:csv|txt|tsv))", re.I)
_LOAD = re.compile(r"\b(?:carga\w*|abre\w*|agrega\w*|anade\w*|importa\w*|sube\w*|trae\w*)\b")
_MAP_IMAGE = re.compile(r"\b(?:guarda\w*|exporta\w*|saca\w*|toma\w*|haz\w*)\b.*\b(?:imagen|captura|png|foto|pantallazo)\b"
                        r".*\b(?:del mapa|del lienzo|de la vista|de pantalla|de lo que (?:veo|se ve))\b|"
                        r"\bcaptura (?:del mapa|de pantalla|del lienzo)\b")
_PATH = re.compile(r"([a-zA-Z]:[\\/][^\n\"']+|(?:/|~/)[^\s\"']+)")
_TABLE_PATH = re.compile(r"([a-zA-Z]:[\\/][^\n\"'«»]*?\.(?:xlsx|xls|ods|csv|txt)|(?:/|~/)[^\s\"'«»]+\.(?:xlsx|xls|ods|"
                         r"csv|txt))", re.I)
_ART = re.compile(r"^(?:de\s+|del\s+|en\s+)?(?:el\s+|la\s+|los\s+|las\s+|mi\s+|mis\s+)?(?:capa\s+(?:de\s+)?)?")


_SEL_LINE = re.compile(r"^- .+? \[id=(?P<id>[^\]]+)\] .*\b\d+ seleccionadas\b", re.M)


def _selected_ids(context):
    """Ids de las capas que el contexto marca con entidades seleccionadas."""
    return {m.group("id") for m in _SEL_LINE.finditer(context or "")}


def _plan(message, tool, args):
    return "plan", {"message": message, "steps": [{"tool": tool, "args": args}]}


def _vectors(layers):
    return [l for l in layers if l["kind"] != "raster"]


def _one_layer(n, context, layers, kinds=None, allow_only=True):
    """Capa nombrada en la petición (o la activa / la única de ese tipo). None si no está claro."""
    pool = [l for l in layers if l["kind"] != "raster"] if kinds is None else [l for l in layers if l["kind"] in kinds]
    named = [l for l in gk.mentioned_layers(n, layers) if l in pool]
    if named:
        return named[0]
    active = gk.active_layer(context)
    if _ACTIVE.search(n) and active:
        return next((l for l in pool if l["id"] == active), None)
    if allow_only and len(pool) == 1:
        return pool[0]
    return None


def _layer_by_phrase(phrase, pool):
    """Capa de `pool` que la frase nombra con sus propias palabras («las escuelas» → Planteles_educativos)."""
    from ..core.text import best_layer
    name, _score = best_layer(phrase, [l["name"] for l in pool], threshold=0.8)
    same = [l for l in pool if l["name"] == name] if name else []
    return same[0] if len(same) == 1 else None


_FILLER = set("el la los las de del capa capas mi mis tod todo toda todos todas hay tiene tienen total en un una "
              "que mide miden y a".split())


def _extra_words(phrase, layer):
    """Palabras de la frase que NO son parte del nombre de la capa («fuerte» en «río Fuerte» con la capa Rios)."""
    from ..core.text import similarity
    tokens = re.findall(r"[a-z0-9]+", normalize(layer["name"]))
    extra = []
    for w in re.findall(r"[a-z0-9]+", normalize(phrase)):
        if w in _FILLER or len(w) < 3:
            continue
        stem = w[:-1] if w.endswith("s") else w
        if not any(t.startswith(stem[:5]) or similarity(w, t) >= 0.7 for t in tokens):
            extra.append(w)
    return extra


def _name_of(layer):
    return layer["name"] if layer else ""


_ACT_VERB = re.compile(r"^(?:(?:oye|owen|copiloto|por favor|porfa)[, ]+)*(?:(?P<paint>pinta\w*|colorea\w*|resalta\w*)|"
                       r"(?P<select>selecciona\w*)|(?P<zoom>acerca\w*|haz(?:me)? zoom|zoom|llevame|centra\w*)|"
                       r"(?P<extract>(?:crea\w*|haz(?:me)?|genera\w*) una capa (?:nueva )?(?:solo )?con|extrae\w*))\s+"
                       r"(?P<rest>.+)$")
_ACT_TAIL = re.compile(r"\s+(?:a|en) una capa nueva$|\s+en el mapa$|\s+(?:por favor|porfa|gracias)$")


def _superlative_action(n, context, layers, fields_by_layer):
    """«Pinta de rojo el municipio más poblado»: consulta cuál es (query_features) y luego actúa sobre él.

    Devuelve la intención «superlative_action» con el primer paso y lo necesario para el segundo, o None.
    """
    from ..core.text import COLORS
    m = _ACT_VERB.match(n)
    if not m:
        return None
    action = next(k for k in ("paint", "select", "zoom", "extract") if m.group(k))
    rest, color = m.group("rest"), None
    for _ in range(2):
        rest = _ACT_TAIL.sub("", rest)
    if action == "paint":
        names = sorted((c for c in COLORS if len(c) > 2), key=len, reverse=True)
        cm = re.search(r"\s*\b(?:de|en|con|a)\s+(?:color\s+)?(?P<c>%s)\b" % "|".join(map(re.escape, names)), rest)
        if not cm:
            return None
        color, rest = cm.group("c"), (rest[:cm.start()] + rest[cm.end():]).strip()
    rest = re.sub(r"^(?:a\s+|al\s+)", lambda mm: "el " if mm.group(0).strip() == "al" else "", rest.strip())
    lyr = field = None
    sm = _SUPERLATIVE.search(rest)
    if sm:
        lyr = _one_layer(sm.group("what"), context, _vectors(layers), allow_only=False)
        field = gk.concept_field(fields_by_layer.get(lyr["id"], []), sm.group("adj")) if lyr else None
        desc = (sm.group("dir") == "mas") != bool(_SMALL.match(sm.group("adj")))
    else:
        sm = _TOP_N.search(rest)
        if sm:
            lyr = _one_layer(sm.group("what"), context, _vectors(layers), allow_only=False)
            fields = fields_by_layer.get(lyr["id"], []) if lyr else []
            field = gk.field_for(fields, sm.group("field"), numeric=True) or gk.concept_field(fields, sm.group("field"))
            desc = sm.group("dir") in ("mayor", "mas")
    if not (sm and lyr and field):
        return None
    count = int(sm.group("n")) if sm.group("n") else 1
    step = {"tool": "query_features", "args": {"layer": lyr["id"], "order_by": field, "descending": desc,
                                               "limit": max(1, min(count, 50))}}
    return "superlative_action", {"action": action, "color": color, "layer": lyr["id"], "layer_name": lyr["name"],
                                  "field": field, "steps": [step],
                                  "message": "Primero consulto '%s' ordenando por %s para saber cuál es."
                                             % (lyr["name"], field)}


def data_intent(text, n, context):  # noqa: C901 - una rama por tipo de petición
    if _COMPOUND.search(n):
        return None
    layers = gk.context_layers(context)
    designer = in_designer(context)

    ops = _layer_ops(n, context, layers) if not designer else None
    if ops:
        return ops

    # ---- vista y selección
    if _ZOOM_FULL.search(n) and not designer:
        return _plan("Muestro todo el mapa.", "zoom_full", {})
    if _INVERT_SEL.search(n):
        lyr = _one_layer(n, context, layers)
        return _plan("Invierto la selección.", "invert_selection", {"layer": lyr["id"] if lyr else "capa activa"})
    if _ZOOM_SEL.search(n):
        named = [l for l in gk.mentioned_layers(n, layers) if l["kind"] != "raster"]
        return _plan("Me acerco a lo seleccionado.", "zoom_to_selection", {"layer": named[0]["id"]} if named else {})
    if _CLEAR_SEL.search(n):
        named = [l for l in gk.mentioned_layers(n, layers) if l["kind"] != "raster"]
        return _plan("Quito la selección.", "clear_selection", {"layer": named[0]["id"]} if named else {})
    m = _COORDS.search(n)
    if m and _GO.search(n) and not designer and not re.search(r"\b(?:buffer|punto en|crea|agrega|anade)\b", n):
        args = {"lat": float(m.group("a")), "lon": float(m.group("b"))}
        s = _SCALE.search(n)
        if s:
            args["scale"] = int(re.sub(r"[^\d]", "", s.group("s")))
        return _plan("Centro el mapa en esas coordenadas.", "zoom_to_coordinates", args)

    # ---- proyecto y capas
    if _SAVE_PROJECT.search(n):
        path = _PATH.search(text)
        return _plan("Guardo el proyecto.", "save_project", {"path": path.group(1).strip()} if path else {})
    if _MAP_IMAGE.search(n) and not designer and not re.search(r"\b(?:layout|composicion|pdf)\b", n):
        return _plan("Guardo la vista del mapa como imagen.", "export_map_image", {})
    tab = _TABLE_PATH.search(text)
    attached = bool(tab) and "archivo adjunto" in n
    if tab and (_LOAD.search(n) or re.search(r"\b(?:puntos|coordenadas|ubica|ubicaciones)\b", n) or (
            attached and re.search(r"\b(?:carga|agrega|anade|pon|mete|abre|sube|muestra|dibuja|grafica)\w*\b|"
                                   r"\b(?:mapa|capa)\b", n))) and (
            not tab.group(1).lower().endswith((".csv", ".txt", ".tsv")) or
            re.search(r"\b(?:puntos|coordenadas|utm|nad ?27|itrf|lambert|geografic|grados|epsg)\w*", n)) and \
            not re.search(r"\b(?:une|unir|unelo|uneme|junta|join|vincula)\w*\b", n):
        args = {"path": tab.group(1).strip()}
        sysm = re.search(r"\b((?:utm|nad ?27|itrf ?2008|itrf|wgs ?84|epsg|lambert|cono\w*|geografic\w*|grados|"
                         r"inegi)[\w :./-]{0,30})", normalize(re.sub(r"Archivo adjunto:\s*«?", " ", text[:tab.start()] + " " + text[tab.end():])))
        if sysm:
            args["crs"] = sysm.group(1).strip(" .")
        sh = re.search(r"\bhoja\s+[«\"']?([^«»\"',.]+?)[»\"']?(?:\s|,|\.|$)", text[tab.end():])
        if sh:
            args["sheet"] = sh.group(1).strip()
        return _plan("Cargo los puntos de la tabla.", "add_points_from_table", args)
    csv = _CSV_PATH.search(text)
    if csv and _LOAD.search(n):
        return _plan("Cargo el archivo de texto delimitado.", "add_csv_layer", {"path": csv.group(1).strip()})
    if _ATTR_TABLE.search(n) and not re.search(r"\b(?:une|unir|join|csv|excel)\b", n):
        lyr = _one_layer(n, context, layers)
        tm = re.search(r"\btabla(?:\s+de\s+atributos)?\s+(?:de|del)\s+(?P<x>.+?)(?:\s+(?:por favor|porfa|gracias))?"
                       r"\s*[?.!]*$", n)
        if lyr is None and tm and not _ACTIVE.search(n):
            lyr = _layer_by_phrase(tm.group("x"), _vectors(layers))
            if lyr is None:
                return None  # nombra algo que no reconozco como capa: no abrir la activa por error
        if lyr or gk.active_layer(context):
            return _plan("Abro la tabla de atributos.", "open_attribute_table",
                         {"layer": lyr["id"] if lyr else "capa activa"})
        return "ask_info", {"message": "¿De qué capa abro la tabla de atributos?"}
    if _FEATURE_COUNT.search(n):
        named = [l for l in gk.mentioned_layers(n, layers) if l["kind"] != "raster"]
        args = {"layer": named[0]["id"]} if named else {}
        if _HIDE.search(n):
            args["show"] = False
        return _plan("Cambio el conteo de entidades en el panel de capas.", "show_feature_count", args)
    if _DUPLICATE.search(n) and not designer and not re.search(r"\b(?:layout|composicion|duplicad[oa]s)\b", n):
        named = gk.mentioned_layers(n, layers)
        if len(named) == 1 or (named and len(layers) > 1):
            return _plan("Duplico la capa '%s'." % named[0]["name"], "duplicate_layer", {"layer": named[0]["id"]})
        if _ACTIVE.search(n):
            return _plan("Duplico la capa activa.", "duplicate_layer", {"layer": "capa activa"})
    made = _make_and_place(n, layers) if not designer else None
    if made:
        return made
    if _MOVE_VERB.search(n) and not designer and not re.search(r"\b(?:etiquetas?|layout|leyenda|titulo|norte)\b", n):
        named = gk.mentioned_layers(n, layers)
        if named:
            if _MOVE_TOP.search(n):
                return _plan("Subo '%s' hasta arriba." % named[0]["name"], "move_layer",
                             {"layer": named[0]["id"], "position": "arriba"})
            if _MOVE_BOTTOM.search(n):
                return _plan("Mando '%s' al fondo." % named[0]["name"], "move_layer",
                             {"layer": named[0]["id"], "position": "abajo"})
            above, below = _MOVE_ABOVE.search(n), _MOVE_BELOW.search(n)
            if (above or below) and len(named) >= 2:
                pos = "encima" if above else "debajo"
                return _plan("Pongo '%s' %s de '%s'." % (named[0]["name"], pos, named[1]["name"]), "move_layer",
                             {"layer": named[0]["id"], "position": pos, "reference": named[1]["id"]})

    # ---- simbología temática
    theme = _thematic(n, context, layers) if not designer else None
    if theme:
        return theme
    if _HEATMAP.search(n) and not re.search(r"\b(?:raster|interpol\w*|kernel|capa nueva)\b", n):
        lyr = _one_layer(n, context, layers, kinds=("point",))
        if lyr:
            args = {"layer": lyr["id"]}
            wm = re.search(r"\b(?:ponderad\w+|pesad\w+|peso)\s+(?:por|con|segun|de)\s+(?:el\s+|la\s+)?(?:campo\s+)?"
                           r"(?P<f>\w+)", n)
            if wm:
                fields = gk.context_fields(context).get(lyr["id"], [])
                weight = gk.field_for(fields, wm.group("f"), numeric=True) or gk.concept_field(fields, wm.group("f"))
                if not weight:
                    return None  # pide un peso que no reconozco: que lo resuelva el modelo
                args["weight_field"] = weight
            return _plan("Muestro '%s' como mapa de calor." % lyr["name"], "set_heatmap_style", args)
        points = [l for l in layers if l["kind"] == "point"]
        return "ask_info", {"message": "¿De qué capa de puntos hago el mapa de calor? " + (
            "Tienes: %s." % ", ".join(l["name"] for l in points) if points else
            "No veo capas de puntos en el proyecto.")}
    m = _PROPORTIONAL.search(n)
    if m:
        lyr = _one_layer(n, context, layers, kinds=("point", "line"))
        fields = gk.context_fields(context).get(lyr["id"], []) if lyr else []
        field = gk.field_for(fields, m.group("field"), numeric=True)
        if lyr and field:
            return _plan("Símbolos proporcionales en '%s' según %s." % (lyr["name"], field),
                         "set_proportional_symbols", {"layer": lyr["id"], "field": field})

    # ---- ráster
    from .geoai_rules import geoai_intent
    ai = geoai_intent(text, n, context)
    if ai:
        return ai
    rasters = [l for l in layers if l["kind"] == "raster"]
    z = _ZONAL.search(n)
    if z and rasters:
        ras = _one_layer(n, context, layers, kinds=("raster",))
        polys = _one_layer(n, context, layers, kinds=("polygon",))
        if ras and polys:
            stat = normalize(z.groupdict().get("stat") or z.groupdict().get("stat2") or "")
            if not stat:
                anywhere = re.search(r"\b(medi[ao]|promedio|maxim[ao]|minim[ao])\b", n)
                stat = anywhere.group(1) if anywhere else ""
            args = {"raster": ras["id"], "polygons": polys["id"]}
            if stat:
                args["stats"] = ["maximo" if stat.startswith("max") else "minimo" if stat.startswith("min")
                                 else "media"]
            return _plan("Calculo estadísticas de '%s' en cada polígono de '%s'." % (ras["name"], polys["name"]),
                         "zonal_statistics", args)
    if _RASTER_STAT.search(n) and not re.search(r"\b(?:por|en cada|de cada|para cada)\b", n):
        ras = _one_layer(n, context, layers, kinds=("raster",)) or _dem_layer(n, layers)
        if ras:
            return _plan("Consulto las estadísticas de '%s'." % ras["name"], "raster_statistics",
                         {"layer": ras["id"]})
        if not rasters and re.search(r"\b(?:dem|mde|raster|altitud|elevacion)\b", n):
            return "ask_info", {"message": "No hay ninguna capa ráster (DEM) en el proyecto; carga una primero."}
    if _NDVI.search(n) and _CALC_VERB.search(n):
        named = [l for l in gk.mentioned_layers(n, rasters)]
        nir = [l for l in (named or rasters) if _NIR_HINT.search(normalize(l["name"]))]
        red = [l for l in (named or rasters) if _RED_HINT.search(normalize(l["name"])) and l not in nir]
        bands = _BAND_NUMS.search(n)
        if len(nir) == 1 and len(red) == 1:
            return _plan("Calculo el NDVI con '%s' (NIR) y '%s' (rojo)." % (nir[0]["name"], red[0]["name"]), "ndvi",
                         {"nir": nir[0]["id"], "red": red[0]["id"]})
        image = named[0] if len(named) == 1 else (rasters[0] if len(rasters) == 1 else None)
        if image and bands:
            return _plan("Calculo el NDVI de '%s' (NIR banda %s, rojo banda %s)." % (
                image["name"], bands.group("a"), bands.group("b")), "ndvi",
                {"nir": image["id"], "nir_band": int(bands.group("a")), "red_band": int(bands.group("b"))})
        if not rasters:
            return "ask_info", {"message": "Para el NDVI necesito una imagen con las bandas roja e infrarroja "
                                           "cercana; no hay capas ráster en el proyecto."}
        return "ask_info", {"message": "Para el NDVI dime qué bandas uso: p. ej. «NDVI de %s con bandas 8 y 4» "
                                       "(NIR y rojo; Sentinel-2: 8 y 4, Landsat 8/9: 5 y 4), o las dos capas si "
                                       "están en archivos separados." % (image["name"] if image else "la imagen")}

    # ---- campos calculados
    if _COORD_FIELDS.search(n) and not re.search(r"\b(?:cuadricula|reticula|grid|layout|mapa)\b", n):
        lyr = _one_layer(n, context, layers)
        if lyr:
            lid = lyr["id"]
            return "plan", {"message": "Agrego a '%s' los campos LON y LAT (grados)." % lyr["name"],
                            "steps": [{"tool": "add_calculated_field",
                                       "args": {"layer": lid, "name": "LON", "expression": "lon"}},
                                      {"tool": "add_calculated_field",
                                       "args": {"layer": lid, "name": "LAT", "expression": "lat"}}]}
    what = _CALC_WHAT.search(n)
    if what and _CALC_VERB.search(n) and (_CALC_UNIT.search(n) or _FIELD_WORD.search(n)) \
            and not re.search(r"\b(?:cuanto|cuantos|cuantas|cual|que)\b", n):
        lyr = _one_layer(n, context, layers)
        if lyr and lyr["kind"] in ("polygon", "line"):
            unit = normalize(_CALC_UNIT.search(n).group("u")) if _CALC_UNIT.search(n) else ""
            measure = what.group("m")
            if lyr["kind"] == "line" or measure in ("longitud", "largo"):
                shortcut, name = ("longitud_m", "LONG_M") if unit in ("metros", "m2", "metros cuadrados") \
                    else ("longitud_km", "LONG_KM")
                if lyr["kind"] == "polygon":
                    shortcut, name = "perimetro_km", "PERIM_KM"
            elif measure == "perimetro":
                shortcut, name = ("perimetro_m", "PERIM_M") if unit == "metros" else ("perimetro_km", "PERIM_KM")
            elif unit in ("hectareas", "ha", "has"):
                shortcut, name = "area_ha", "AREA_HA"
            elif unit in ("m2", "metros cuadrados", "metros"):
                shortcut, name = "area_m2", "AREA_M2"
            else:
                shortcut, name = "area_km2", "AREA_KM2"
            existing = {normalize(f) for f, _t in gk.context_fields(context).get(lyr["id"], [])}
            if normalize(name) in existing:
                name += "_2"
            return _plan("Agrego a '%s' el campo calculado %s." % (lyr["name"], name), "add_calculated_field",
                         {"layer": lyr["id"], "name": name, "expression": shortcut})

    # ---- preguntas sobre los datos
    fields_by_layer = gk.context_fields(context)
    act = _superlative_action(n, context, layers, fields_by_layer)
    if act:
        return act
    m = _COUNT_BY.search(n)
    if m:
        lyr = _one_layer(m.group("what"), context, _vectors(layers), allow_only=False)
        field = gk.field_for(fields_by_layer.get(lyr["id"], []), m.group("field")) if lyr else None
        if lyr and field:
            return _plan("Cuento '%s' por %s." % (lyr["name"], field), "summarize_by_field",
                         {"layer": lyr["id"], "group_field": field})
    m = _STAT_BY.search(n)
    if m:
        lyr = _one_layer(n, context, _vectors(layers))
        if lyr is None:  # sin nombrar la capa: la única que tiene los dos campos
            having = [l for l in _vectors(layers)
                      if gk.field_for(fields_by_layer.get(l["id"], []), m.group("value"), numeric=True)
                      and gk.field_for(fields_by_layer.get(l["id"], []), m.group("field"))]
            lyr = having[0] if len(having) == 1 else None
        fields = fields_by_layer.get(lyr["id"], []) if lyr else []
        value = gk.field_for(fields, m.group("value"), numeric=True)
        group = gk.field_for(fields, m.group("field"))
        if lyr and value and group and value != group:
            stat = {"total": "suma", "promedio": "media"}.get(m.group("stat"), m.group("stat"))
            return _plan("Calculo %s de %s por %s en '%s'." % (stat, value, group, lyr["name"]),
                         "summarize_by_field", {"layer": lyr["id"], "group_field": group, "value_field": value,
                                                "stat": stat})
    m = _TOP_N.search(n)
    if m:
        lyr = _one_layer(m.group("what"), context, _vectors(layers), allow_only=False)
        field = gk.field_for(fields_by_layer.get(lyr["id"], []), m.group("field"), numeric=True) if lyr else None
        if lyr and not field:  # «con mayor población» sin decir el campo
            field = gk.concept_field(fields_by_layer.get(lyr["id"], []), m.group("field"))
        if lyr and field:
            count = int(m.group("n")) if m.group("n") else 1
            desc = m.group("dir") in ("mayor", "mas")
            return _plan("Consulto '%s' ordenando por %s." % (lyr["name"], field), "query_features",
                         {"layer": lyr["id"], "order_by": field, "descending": desc, "limit": max(1, min(count, 50))})
    m = _SUPERLATIVE.search(n)
    if m:
        # «los 5 municipios más poblados», «el estado más grande»: sólo si la capa tiene un campo claro para eso
        lyr = _one_layer(m.group("what"), context, _vectors(layers), allow_only=False)
        field = gk.concept_field(fields_by_layer.get(lyr["id"], []), m.group("adj")) if lyr else None
        if lyr and field:
            desc = (m.group("dir") == "mas") != bool(_SMALL.match(m.group("adj")))
            count = int(m.group("n")) if m.group("n") else 1
            return _plan("Consulto '%s' ordenando por %s." % (lyr["name"], field), "query_features",
                         {"layer": lyr["id"], "order_by": field, "descending": desc, "limit": max(1, min(count, 50))})
    if _MEASURE_SEL.search(n) and not _CALC_VERB.search(n):
        named = gk.mentioned_layers(n, [l for l in layers if l["kind"] in ("line", "polygon")])
        with_sel = [l for l in layers if l["kind"] in ("line", "polygon") and l["id"] in _selected_ids(context)]
        lyr = named[0] if named else (with_sel[0] if len(with_sel) == 1 else None)
        return _plan("Mido la selección.", "measure_features",
                     {"layer": lyr["id"] if lyr else "capa activa", "only_selected": True})
    m = _JOIN.search(n)
    if m:
        # «une la tabla de población a municipios por cvegeo»: lo primero se une A lo segundo (la capa que queda)
        pool = _vectors(layers)
        src = gk.mentioned_layers(m.group("a"), pool)
        dst = gk.mentioned_layers(m.group("b"), pool)
        if len(src) == 1 and len(dst) == 1 and src[0] is not dst[0]:
            tbl, lyr = src[0], dst[0]
            if lyr["kind"] == "table" and tbl["kind"] != "table":
                tbl, lyr = lyr, tbl
            key = gk.field_for(fields_by_layer.get(lyr["id"], []), m.group("f"))
            if key:
                args = {"layer": lyr["id"], "table": tbl["id"], "layer_field": key}
                other = gk.field_for(fields_by_layer.get(tbl["id"], []), m.group("f"))
                if other and other != key:
                    args["table_field"] = other
                return _plan("Uno '%s' a '%s' por %s." % (tbl["name"], lyr["name"], key), "join_table", args)
    m = _MEASURE.search(n)
    if m and not _CALC_VERB.search(n):
        what_text = _ART.sub("", m.group("what")).strip()
        measurable = [l for l in layers if l["kind"] in ("line", "polygon")]
        named = [l for l in gk.mentioned_layers(what_text, measurable)]
        selected = bool(_SELECTED.search(n))
        if named and not selected and _extra_words(what_text, named[0]) and \
                _layer_by_phrase(what_text, measurable) is not named[0]:
            named = []  # nombra algo más concreto que la capa (un río, un estado): se busca como entidad
        if named or (_ACTIVE.search(n) and gk.active_layer(context)) or selected:
            lyr = named[0] if named else None
            if lyr is None and selected and not _ACTIVE.search(n):
                # «lo seleccionado»: la capa medible que tiene selección según el contexto; si no se sabe, la activa
                with_sel = [l for l in measurable if l["id"] in _selected_ids(context)]
                lyr = with_sel[0] if len(with_sel) == 1 else None
            args = {"layer": lyr["id"] if lyr else "capa activa"}
            if selected:
                args["only_selected"] = True
            return _plan("Mido %s." % ("'%s'" % lyr["name"] if lyr else "la capa"), "measure_features", args)
        if what_text and len(what_text.split()) <= 6 and not selected:
            return "measure_place", {"what": what_text}
    return None


def _make_and_place(n, layers):
    """«haz un sombreado y ponlo debajo de las curvas»: sombreado del MDE y luego moverlo junto a esa capa."""
    m = _MAKE_SHADE.match(n.strip(" .?!"))
    if not m:
        return None
    rasters = [l for l in layers if l["kind"] == "raster"]
    named = gk.mentioned_layers(m.group("dem") or "", rasters) if m.group("dem") else []
    dems = named or [l for l in rasters if re.search(r"\b(?:mde|dem|cem|mdt|srtm|elevaci\w*|altitud\w*)\b",
                                                     normalize(l["name"])) and not re.search(
        r"\b(?:pendientes?|sombreado|hillshade|curvas)\b", normalize(l["name"]))]
    if len(dems) != 1:
        return None
    dem = dems[0]
    out = "Sombreado de %s" % dem["name"]
    if any(normalize(l["name"]) == normalize(out) for l in layers):
        return None                       # ya hay uno con ese nombre: moverlo sería ambiguo
    vectors = [l for l in layers if l["kind"] != "raster"]
    refs = gk.mentioned_layers(m.group("ref"), vectors)
    if not refs:
        return None
    pos = "debajo" if m.group("pos") in ("debajo", "abajo") else "encima"
    return "plan", {"message": "Hago el relieve sombreado de «%s» y lo pongo %s de «%s»." % (dem["name"], pos,
                                                                                         refs[0]["name"]),
                    "steps": [{"tool": "hillshade", "args": {"dem": dem["id"], "multidirectional": True}},
                              {"tool": "move_layer", "args": {"layer": out, "position": pos,
                                                              "reference": refs[0]["id"]}}]}


_THEME = re.compile(r"^(?:por favor\s+)?(?:pinta\w*|colorea\w*|simboliza\w*|clasifica\w*|representa\w*|"
                    r"haz(?:me)? un mapa (?:tematico |coropletico )?de|muestra\w*)\s+(?P<layer>.+?)\s+(?:con (?:una |un )?"
                    r"(?:rampa|degradado|gama|escala|gradiente)(?: de colou?res?)?\s+)?(?:por|segun|de acuerdo (?:a|con)|"
                    r"en funcion de|con base en)\s+(?:el |la |su |sus |los |las )?(?:campo |columna )?(?P<field>[\w ]+?)"
                    r"(?:\s+(?:en|con)\s+(?P<classes>\d+|tres|cuatro|cinco|seis|siete)\s+(?:clases|rangos|intervalos|"
                    r"categorias|colou?res))?\s*[.?!]*$")
_NUMWORD = {"tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7}


def _thematic(n, context, layers):
    """«pinta las curvas de nivel con una rampa de colores según la altura», «pinta los municipios por población con
    5 clases»: graduado si el campo es numérico, categorizado si es texto."""
    m = _THEME.match(n.strip())
    if not m or re.search(r"\b(?:paletas?|wada|sanzo|combinacion|mapa de calor|calor|proporcional\w*)\b", n):
        return None
    pool = [l for l in layers if l["kind"] != "raster"]
    named = [l for l in gk.mentioned_layers(m.group("layer"), pool)]
    if not named:
        return None
    lyr = named[0]
    fields = gk.context_fields(context).get(lyr["id"], [])
    phrase = m.group("field").strip()
    field = gk.field_for(fields, phrase) or gk.concept_field(fields, phrase)
    if not field:
        return None
    ftype = dict(fields).get(field, "")
    numeric = gk.is_numeric_type(ftype)
    classes = m.group("classes")
    if classes:
        classes = int(_NUMWORD.get(classes, classes))
    if numeric and not re.search(r"\b(?:tipo|categoria|clase)\b", phrase):
        args = {"layer": lyr["id"], "field": field}
        if classes:
            args["classes"] = classes
        return _plan("Simbología graduada de '%s' por %s%s." % (lyr["name"], field,
                                                                " en %d clases" % classes if classes else ""),
                     "set_graduated_style", args)
    return _plan("Simbología categorizada de '%s' por %s." % (lyr["name"], field), "set_categorized_style",
                 {"layer": lyr["id"], "field": field})


def _dem_layer(n, layers):
    """El MDE cuando la frase dice «el MDE/DEM/CEM» y hay uno solo (los demás ráster son su pendiente, sombreado…)."""
    if not re.search(r"\b(?:mde|dem|cem|mdt|modelo digital|relieve|elevaciones)\b", n):
        return None
    dems = [l for l in layers if l["kind"] == "raster" and re.search(
        r"\b(?:mde|dem|cem|mdt|dtm|srtm|elevaci\w*|altitud\w*)\b", normalize(l["name"])) and not re.search(
        r"\b(?:pendientes?|sombreado|hillshade|slope|aspecto|orientacion|curvas)\b", normalize(l["name"]))]
    return dems[0] if len(dems) == 1 else None


_OPACITY = re.compile(r"\b(?:transparen\w*|opacidad|opaco|opaca|translucid\w*)\b")
_PCT = re.compile(r"(\d{1,3}(?:[.,]\d+)?)\s*(?:%|por ?ciento)")
_ZOOM_TO = re.compile(r"^(?:por favor\s+)?(?:acercate|acerca(?:me)?|zoom|haz zoom|ve|vete|llevame|centra\w*|enfoca\w*|"
                      r"muestrame donde (?:esta|estan))\s+(?:a|al|en|hacia|sobre|el mapa (?:a|en))\s+(?P<what>.+?)\s*[.?!]*$")
_ALL_BUT = re.compile(r"^(?:oculta|apaga|esconde|desactiva)\s+todas?\s+(?:las\s+)?(?:capas\s+)?(?:menos|excepto|salvo|"
                      r"pero no)\s+(?P<keep>.+?)\s*[.?!]*$")
_TOTAL_AREA = re.compile(r"\b(?:area|superficie) (?:total|que (?:ocupan|cubren|abarcan|suman))\b|\bcuant[oa]s? "
                         r"(?:km2|km²|kilometros cuadrados|hectareas|ha)\b|\bcuanto (?:mide|miden|ocupan|cubren)\b")


def _layer_ops(n, context, layers):
    """Órdenes sueltas sobre una capa que dice la gente: transparencia, zoom a una capa, ocultar todas menos una,
    área total de una capa de polígonos."""
    if not layers:
        return None
    if _OPACITY.search(n):
        named = gk.mentioned_layers(n, layers)
        pct = _PCT.search(n)
        if named and pct:
            v = float(pct.group(1).replace(",", "."))
            v = max(0.0, min(100.0, v))
            opacity = (100.0 - v) / 100.0 if re.search(r"\btransparen|\btranslucid", n) else v / 100.0
            return _plan("Pongo «%s» con %g %% de %s." % (named[0]["name"], v, "transparencia" if
                                                        re.search(r"\btransparen|\btranslucid", n) else "opacidad"),
                         "set_layer_opacity", {"layer": named[0]["id"], "opacity": round(opacity, 3)})
    m = _ZOOM_TO.match(n.strip())
    if m:
        what = m.group("what")
        from ..core import marco
        for c in marco.states_in(what):          # «acércate a Colima» es el lugar, no la capa «ANP de Colima»
            for k, _name, _short, syn in marco.STATES:
                if k == c:
                    for w in sorted(syn, key=len, reverse=True):
                        what = re.sub(r"\b%s\b" % re.escape(w), " ", what)
        named = gk.mentioned_layers(what, layers) if re.search(r"[a-z]{4,}", what) else []
        if named and not re.search(r"\b(?:seleccion\w*|coordenadas?|marcador)\b", n):
            return _plan("Me acerco a «%s»." % named[0]["name"], "zoom_to_layer", {"layer": named[0]["id"]})
    m = _ALL_BUT.match(n.strip())
    if m:
        keep = gk.mentioned_layers(m.group("keep"), layers)
        if keep:
            ids = {l["id"] for l in keep}
            steps = [{"tool": "set_layer_visibility", "args": {"layer": l["id"], "visible": False}}
                     for l in layers if l["id"] not in ids]
            steps += [{"tool": "set_layer_visibility", "args": {"layer": l["id"], "visible": True}} for l in keep]
            return "plan", {"message": "Oculto todas las capas menos %s." % ", ".join("«%s»" % l["name"] for l in keep),
                            "steps": steps}
    if _TOTAL_AREA.search(n):
        polys = [l for l in gk.mentioned_layers(n, layers) if l["kind"] == "polygon"]
        if polys:
            units = "km2" if re.search(r"\bkm2?\b|km²|kilometros", n) else "m2" if re.search(
                r"\bm2\b|metros cuadrados", n) else "ha"
            return _plan("Calculo el área de «%s» (total, mínimo, máximo…) en %s." % (polys[0]["name"], units),
                         "polygon_areas", {"layer": polys[0]["id"], "units": units})
    return None
