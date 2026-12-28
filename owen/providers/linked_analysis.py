"""Planes con dependencias explícitas. No se ejecuta nada al preparar la propuesta."""
import math
import re

from ..core import gis_knowledge as gk
from ..core.procedures import MAX_STEPS
from ..core.text import normalize
from .value_rules import context_values, numeric_filters


def plan(message, *steps):
    return "plan", {"message": message, "steps": [{"tool": t, "args": a} for t, a in steps]}


def ask(message):
    return "ask_info", {"message": message}


def column(name):
    return '"' + name.replace('"', '""') + '"'


def single(text, layers):
    found = gk.mentioned_layers(text, layers)
    return found[0] if len(found) == 1 else None


_SPATIAL = r"(?:a (?:mas|menos) de \d|(?:dentro|fuera) (?:de|del) )"
_FIRST = re.compile(r"\b" + _SPATIAL)
_POSITION = r"(?:que )?(?:estan|esten|caen|caigan|quedan|queden|se encuentr[ae]n|se locali(?:zan|cen)|se ubican)"
_NEXT = re.compile(r"(?:,? y |, )(?:" + _POSITION + r" )?(?=" + _SPATIAL + r")")
_MEASURE = r"(\d+(?:[.,]\d+)?)\s*(km|kilometros?|m|metros?)"
_DISTANCE = re.compile(r"a (mas|menos) de " + _MEASURE + r" (?:de|del) (.+)")
_BUFFER_FIRST = re.compile(
    r"(?:(?:construye|crea|haz|genera|traza) )?(?:un |una )?(?:radio|buffer|zona de influencia) de "
    + _MEASURE + r" (?:en|para|alrededor de|de) (.+?),? y (?:luego )?extrae (?:los )?puntos de (.+?) "
    r"(?:que (?:caen|caigan|quedan|queden|estan|esten) )?(dentro|fuera)(?: del buffer| de (?:esa|la) zona)?")
_ZONE = re.compile(r"(dentro|fuera) (?:de|del) (.+)")
_ACTION = re.compile(r"^(cuenta|cuantos|cuantas|lista|cuales|que|extrae|filtra|busca|muestra|muestrame|dame|"
                     r"encuentra|identifica|obten|saca) (?:son |cuantas |cuantos )?")
_ARTICLE = re.compile(r"^(?:(?:los|las|la|el) )?(?:capa (?:de )?)?")
_FILTER = re.compile(r" (?:con|de|donde|que tienen|que tengan) (.+)")
_MAP = re.compile(r"(?:,? y |, )(?:genera|crea|prepara|haz)(?:me)? (?:un |el )?mapa para imprimir$")
_UNKNOWN_ZONE = "No encuentro «%s» entre las capas o sus valores. ¿Qué capa de polígonos delimita esa zona?"
_MANY_ZONES = "Hay varias coincidencias para «%s». Añade «de la capa» y el nombre de la capa de polígonos."
_EXTRA_FILTER = re.compile(r"(?:,? y |, )(?:con |(?:que )?tengan )")


def _distance_layers(name, layers):
    """«Cualquier hospital» puede referirse a Hospitales. No aceptar nombres parciales."""
    bare = re.sub(r"^(?:cualquier|algun|alguna|un|una) ", "", _ARTICLE.sub("", name))
    names = {name, bare}
    words = bare.split()
    if words and all(re.fullmatch(r"[a-z]{3,}", word) for word in words):
        # Concordancia de nombre y adjetivo, sin pluralizar preposiciones ni identificadores.
        def plural(word):
            if word.endswith("z"):
                return word[:-1] + "ces"
            return word + ("s" if word[-1] in "aeiou" else "es")
        names.add(" ".join(plural(w) for w in words))
    return [layer for layer in layers if normalize(layer["name"]) in names]


def _zone_value(name, layers, fields, values):
    """Un nombre de lugar puede ser un valor, no la capa completa. Sólo coincidencias explícitas."""
    place, _, qualifier = name.partition(" de la capa ")
    matches = []
    for layer in layers:
        if layer["kind"] != "polygon" or qualifier and normalize(layer["name"]) != qualifier:
            continue
        lid = layer["id"]
        for field, options in values.get(lid, {}).items():
            if field not in {f for f, _ in fields.get(lid, ())}:
                continue
            for value in options:
                if normalize(value) == place:
                    matches.append(dict(layer=lid, field=field, values=[value]))
    return matches


def complete_zone(previous, asked, reply, context):
    """Completar sólo nuestra aclaración de homónimos con una capa de polígonos actual."""
    if not asked or not asked.startswith(_MANY_ZONES.split("%s")[0]):
        return None
    name = normalize(reply).strip(" .!?")
    polygons = [l for l in gk.context_layers(context) if l["kind"] == "polygon"
                and normalize(l["name"]) in (name, _ARTICLE.sub("", name))]
    if len(polygons) != 1:
        return None
    place = asked.partition("«")[2].partition("»")[0]
    if not place or asked != _MANY_ZONES % place:
        return None
    pattern = r"(\b(?:dentro|fuera) (?:de|del) " + re.escape(place) + r")(?=$|[,.?!]| y )"
    updated, count = re.subn(pattern, lambda m: m[1] + " de la capa " + polygons[0]["name"], normalize(previous))
    return updated if count == 1 else None


def _sources(text, layers):
    """Separar el nombre antes de analizar «de» o «con» en nombres como «Pozos de agua»."""
    matches = []
    for layer in layers:
        name = normalize(layer["name"])
        for phrase in {text, _ARTICLE.sub("", text)}:
            if phrase == name:
                matches.append((layer, ""))
            elif phrase.startswith(name):
                m = _FILTER.fullmatch(phrase[len(name):])
                if m:
                    matches.append((layer, m[1]))
    return matches


def _spatial_steps(source, clauses, relations, query):
    """Mantener la posición de la última salida de puntos aunque se intercalen buffers."""
    steps = []
    expr = " AND ".join(clauses)
    points_at = None
    if expr and not query:
        steps.append(("extract_to_new_layer", dict(layer=source, expression=expr)))
        points_at = len(steps)
    for ref, predicate, preparation in relations:
        if preparation:
            steps.append(preparation)
            ref = "{paso-1.1}"
        layer = source if points_at is None else "{paso-%d.1}" % (len(steps) + 1 - points_at)
        steps.append(("extract_by_location", dict(layer=layer, other=ref, predicate=predicate)))
        points_at = len(steps)
    if query:
        # Consultar al final permite responder cero cuando ningún atributo cumple.
        args = dict(layer="{paso-1.1}")
        if expr:
            args["expression"] = expr
        if query == "query_features":
            args["limit"] = 50
        steps.append((query, args))
    return steps


def proximity(n, layers, fields, context=None):
    """Condiciones numéricas y espaciales unidas por «y». Validar todo antes de proponer."""
    n = n.strip("¿?¡!. ")
    make_map = _MAP.search(n)
    if make_map:
        n = n[:make_map.start()]
    # Un radio seguido de una extracción debe producir ambos pasos, incluso si se menciona primero el radio.
    radius = _BUFFER_FIRST.fullmatch(n)
    if radius:
        distance, unit, reference, points, side = radius.groups()
        bound = "menos" if side == "dentro" else "mas"
        n = "extrae %s a %s de %s %s de %s" % (points, bound, distance, unit, reference)
    first = _FIRST.search(n)
    if not first:
        return None
    head = re.sub(r" (?:" + _POSITION + r"|hay|ubicad[ao]s?)$", "", n[:first.start()].strip().rstrip(","))
    head = re.sub(r"^(?:quiero (?:ver |saber )?|dime |necesito )", "", head)
    action = _ACTION.match(head)
    sources = _sources(head[action.end():] if action else head, layers)
    if not any(layer["kind"] == "point" for layer, _ in sources):
        return ask("Indica una sola capa de puntos por su nombre completo.") if radius else None
    tail = n[first.start():]
    parts = _NEXT.split(tail)
    if len(parts) == 1 and not any(condition for _, condition in sources) and not action and not make_map:
        return None  # Las reglas de ubicación siguen atendiendo las peticiones simples.
    if len(sources) != 1:
        return ask("Indica una sola capa de puntos por su nombre completo.")
    source, conditions = sources[0]
    if re.match(r"dentro de cada ", tail) and len(parts) == 1 and not conditions and not make_map:
        return None  # Conteo por polígono de gis_commands, no un único total de toda la capa.
    if make_map and action and action[1] in ("cuenta", "cuantos", "cuantas", "lista", "cuales", "que"):
        return ask("¿Quieres consultar los puntos o preparar un mapa para imprimir?")
    # También se admiten comparaciones introducidas por «con» o «tengan» tras una distancia.
    for i, part in enumerate(parts):
        main, *extra = _EXTRA_FILTER.split(part)
        if extra:
            conditions = " y ".join(([conditions] if conditions else []) + extra)
            parts[i] = main
    clauses = numeric_filters(conditions, fields.get(source["id"], [])) if conditions else []
    if clauses is None:
        if "pendiente" in conditions and ("%" in conditions or "por ciento" in conditions):
            return ask("¿Qué campo numérico contiene la pendiente en porcentaje? Necesito distinguir entre porcentajes y grados.")
        return ask("Indica cada campo numérico y su límite. Une las condiciones con «y».")
    relations = []
    for part in parts:
        dist = _DISTANCE.fullmatch(part)
        zone = _ZONE.fullmatch(part)
        if not (dist or zone):
            return ask("Une las condiciones espaciales con «y» e indica una capa por condición.")
        name = dist[4] if dist else zone[2]
        if zone:
            names = {name, _ARTICLE.sub("", name)}
            refs = [l for l in layers if normalize(l["name"]) in names]
            options = _zone_value(name, layers, fields, context_values(context))
            if len(refs) + len(options) > 1:
                return ask(_MANY_ZONES % name)
            if options:
                relations.append((None, zone[1], ("extract_to_new_layer", options[0])))
                continue
            if not refs:
                if zone[1] == "dentro" and len(parts) == 1 and not conditions and not make_map and action and action[1] in (
                        "identifica", "extrae", "muestra", "busca") and re.fullmatch(
                            r"(?:las )?(?:zonas|areas) (?:de )?(?:riesgo|peligro|inundables|inundacion|susceptibilidad|deslizamiento)", name):
                    return None  # La regla de riesgo explica cómo obtener la capa que falta.
                return ask(_UNKNOWN_ZONE % name)
            if refs[0]["kind"] != "polygon":
                return ask("¿Qué capa de polígonos delimita la zona?")
            relations.append((refs[0]["id"], zone[1], None))
        else:
            refs = _distance_layers(name, layers)
            if len(refs) != 1 or refs[0] == source or refs[0]["kind"] not in ("point", "line", "polygon"):
                return ask("Indica una sola capa de referencia para la distancia a «%s»." % name)
            ref = refs[0]
            distance = float(dist[2].replace(",", "."))
            if distance <= 0 or not math.isfinite(distance) or re.search(r"[.,]\d{3}$", dist[2]):
                return ask("Escribe una distancia positiva en metros o kilómetros sin separador de miles.")
            unit = "km" if dist[3].startswith("k") else "m"
            buffer = dict(layer=ref["id"], distance=distance, unit=unit, dissolve=True)
            relations.append((ref["id"], "fuera" if dist[1] == "mas" else "dentro", ("buffer_layer", buffer)))
    query = None
    if action and action[1] in ("lista", "cuales"):
        query = "query_features"
        message = "Listo hasta 50 puntos que cumplen todas las condiciones."
    elif action and action[1] in ("cuenta", "cuantos", "cuantas"):
        query = "count_features"
        message = "Cuento los puntos que cumplen todas las condiciones."
    else:
        message = "Extraigo en una capa nueva los puntos que cumplen todas las condiciones."
    steps = _spatial_steps(source["id"], clauses, relations, query)
    if action and action[1] == "que":
        # Conservar la extracción filtrada y responder con las filas de esa misma salida.
        steps.append(("query_features", dict(layer="{paso-1.1}", limit=50)))
        message = "Listo hasta 50 puntos que cumplen todas las condiciones."
    if make_map:
        message = "Extraigo los puntos que cumplen las condiciones y preparo un mapa para imprimir."
        steps.append(("design_map", dict(title=source["name"], layer="{paso-1.1}", layers=["{paso-1.1}"],
                                         inset=False, replace=False)))
    if len(steps) > MAX_STEPS:
        return ask("El plan es demasiado largo. Divide la consulta en dos partes.")
    return plan(message, *steps)


def linked(text, n, context=None):
    if re.search(r"\b(diferencia|distingue|diferencian)\b", n) and "recort" in n and "intersect" in n:
        return "concept", {"message": "Recortar limita la geometría a la máscara y conserva los atributos de la entrada. "
                          "Intersectar crea las partes comunes y combina los atributos de ambas capas."}
    if not context:
        return None
    layers = gk.context_layers(context)
    fields = gk.context_fields(context)
    from .zone_plans import zones
    analysis = zones(n, layers, fields, context)
    if analysis:
        return analysis
    polygons = [l for l in layers if l["kind"] == "polygon"]
    points = [l for l in layers if l["kind"] == "point"]
    if re.search(r"\b(mismo|distinto|diferente)\w* (src|sistema de coordenadas|sistema de referencia|proyeccion)", n) and (
            "capas" in n and re.search(r"\b(revisa|verifica|comprueba|cual|todas tienen)\b", n)
            and not re.search(r"reproyec|cambia|asigna", n)):
        crs = {}
        for line in context.splitlines():
            match = re.match(r"^- (.*?) \[id=[^]]+\] .*?SRC (\w+:\d+)", line)
            if match:
                crs.setdefault(match[2], []).append(match[1])
        if crs:
            return "concept", {"message": "SRC identificados en el contexto. " + ". ".join(
                key + ": " + ", ".join(names) for key, names in sorted(crs.items(), key=lambda p: -len(p[1])))}
    if re.search(r"\b(?:altitud|elevacion|altura)\b", n) and re.search(r"\b(?:promedio|media)\b", n) and (
            re.search(r"\b(?:por|cada)\b", n) and not re.search(r"pendiente|grafica|mediana|maxim|minim", n)):
        zone = single(n, polygons)
        dems = [l for l in layers if l["kind"] == "raster" and re.search(
            r"\b(mde|dem|elevacion|altitud|mdt)\b", normalize(l["name"]).replace("_", " "))]
        dem = single(n, dems) or (dems[0] if len(dems) == 1 else None)
        if zone and dem:
            return plan("Calculo la elevación media en una copia de cada zona y muestro la tabla.",
                        ("zonal_statistics", dict(raster=dem["id"], polygons=zone["id"], stats=["media"], prefix="ow_")),
                        ("query_features", dict(layer="{paso-1.1}", order_by="ow_mean", limit=50)))
    years = re.findall(r"\b(?:19|20)\d{2}\b", n)
    if len(years) == 2 and re.search(r"creci|variacion|cambio", n) and re.search(r"porcent|%", n):
        src = single(n, polygons + points)
        if not src:
            return ask("¿En qué capa están los dos campos que quieres comparar?")
        nums = [f for f, typ in fields.get(src["id"], []) if gk.is_numeric_type(typ)]
        pairs = [(a, b) for a in nums for b in nums if years[0] in a and years[1] in b and
                 a.replace(years[0], "#") == b.replace(years[1], "#")]
        if len(pairs) != 1 or years[0] == years[1]:
            return ask("Indica dos campos numéricos comparables y años distintos.")
        a, b = map(column, pairs[0])
        count = re.search(r"\b([1-9]\d?)\b", n)
        expr = "CASE WHEN %s <> 0 THEN 100.0 * (%s - %s) / %s END" % (a, b, a, a)
        return plan("Calculo el cambio porcentual en una copia. Excluyo bases cero y valores nulos.",
                    ("duplicate_layer", dict(layer=src["id"], new_name="Cambio " + " a ".join(years))),
                    ("add_calculated_field", dict(layer="{paso-1.1}", name="cambio_pct", expression=expr)),
                    ("query_features", dict(layer="{paso-2.1}", order_by="cambio_pct", expression='"cambio_pct" IS NOT NULL',
                                            descending="menos" not in n, limit=int(count[1]) if count else 50)))
    return proximity(n, layers, fields, context)
