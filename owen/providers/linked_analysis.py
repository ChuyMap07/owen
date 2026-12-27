"""Planes con dependencias explícitas. No se ejecuta nada al preparar la propuesta."""
import math
import re

from ..core import gis_knowledge as gk
from ..core.procedures import MAX_STEPS
from ..core.text import normalize
from .value_rules import numeric_filters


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
_NEXT = re.compile(r" y (?=" + _SPATIAL + r")")
_DISTANCE = re.compile(r"a (mas|menos) de (\d+(?:[.,]\d+)?)\s*(km|kilometros?|m|metros?) (?:de|del) (.+)")
_ZONE = re.compile(r"(dentro|fuera) (?:de|del) (.+)")
_ACTION = re.compile(r"^(cuenta|cuantos|cuantas|lista|cuales|extrae|filtra|busca|muestrame|dame) ")
_ARTICLE = re.compile(r"^(?:(?:los|las|la|el) )?(?:capa (?:de )?)?")
_FILTER = re.compile(r" (?:con|de|donde|que tienen|que tengan) (.+)")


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
    for ref, predicate, buffer in relations:
        if buffer:
            steps.append(("buffer_layer", buffer))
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


def proximity(n, layers, fields):
    """Condiciones numéricas y espaciales unidas por «y». Validar todo antes de proponer."""
    n = n.strip("¿?¡!. ")
    first = _FIRST.search(n)
    if not first:
        return None
    head = re.sub(r" (?:que estan|que esten|hay|estan|esten|ubicad[ao]s?)$", "", n[:first.start()].strip())
    action = _ACTION.match(head)
    sources = _sources(head[action.end():] if action else head, layers)
    if not any(layer["kind"] == "point" for layer, _ in sources):
        return None
    parts = _NEXT.split(n[first.start():])
    if len(parts) == 1 and not any(condition for _, condition in sources) and not action:
        return None  # Las reglas de ubicación siguen atendiendo las peticiones simples.
    if len(sources) != 1:
        return ask("Indica una sola capa de puntos por su nombre completo.")
    source, conditions = sources[0]
    clauses = numeric_filters(conditions, fields.get(source["id"], [])) if conditions else []
    if clauses is None:
        return ask("Indica cada campo numérico y su límite. Une las condiciones con «y».")
    relations = []
    for part in parts:
        dist = _DISTANCE.fullmatch(part)
        zone = _ZONE.fullmatch(part)
        if not (dist or zone):
            return ask("Une las condiciones espaciales con «y» e indica una capa por condición.")
        name = dist[4] if dist else zone[2]
        names = {name, _ARTICLE.sub("", name)}
        refs = [l for l in layers if normalize(l["name"]) in names]
        if len(refs) != 1 or refs[0] == source or refs[0]["kind"] not in ("point", "line", "polygon"):
            return ask("Une las condiciones espaciales con «y» e indica una capa por condición.")
        ref = refs[0]
        if zone:
            if ref["kind"] != "polygon":
                return ask("¿Qué capa de polígonos delimita la zona?")
            relations.append((ref["id"], zone[1], None))
        else:
            distance = float(dist[2].replace(",", "."))
            if distance <= 0 or not math.isfinite(distance) or re.search(r"[.,]\d{3}$", dist[2]):
                return ask("Escribe una distancia positiva en metros o kilómetros sin separador de miles.")
            unit = "km" if dist[3].startswith("k") else "m"
            buffer = dict(layer=ref["id"], distance=distance, unit=unit, dissolve=True)
            relations.append((ref["id"], "fuera" if dist[1] == "mas" else "dentro", buffer))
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
    return proximity(n, layers, fields)
