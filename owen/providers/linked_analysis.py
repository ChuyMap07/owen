"""Planes con dependencias explícitas. No se ejecuta nada al preparar la propuesta."""
import math
import re

from ..core import gis_knowledge as gk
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


_DISTANCE = re.compile(r"\ba (mas|menos) de (\d+(?:[.,]\d+)?)\s*(km|kilometros?|m|metros?) (?:de|del) (.+)")
_ACTION = re.compile(r"^(cuenta|cuantos|cuantas|lista|cuales|extrae|filtra|busca|muestrame|dame) ")
_ARTICLE = re.compile(r"^(?:(?:los|las|la|el) )?(?:capa (?:de )?)?")
_FILTER = re.compile(r" (?:con|de|donde|que tienen|que tengan) (.+)")


def _sources(text, layers):
    """Separar el nombre antes de analizar «de» o «con» en nombres como «Pozos de agua»."""
    matches = []
    for layer in layers:
        name = normalize(layer["name"])
        for phrase in {text, _ARTICLE.sub("", text)}:
            if phrase.startswith(name):
                m = _FILTER.fullmatch(phrase[len(name):])
                if m:
                    matches.append((layer, m[1]))
    return matches


def proximity(n, layers, fields):
    """Una sola distancia y condiciones numéricas unidas por «y». Consumir la petición completa."""
    n = n.strip("¿?¡!. ")
    dist = _DISTANCE.search(n)
    if not dist:
        return None
    head = re.sub(r" (?:que estan|que esten|hay|estan|esten|ubicad[ao]s?)$", "", n[:dist.start()].strip())
    action = _ACTION.match(head)
    sources = _sources(head[action.end():] if action else head, layers)
    if not any(layer["kind"] == "point" for layer, _ in sources):
        return None
    names = {dist[4], _ARTICLE.sub("", dist[4])}
    refs = [l for l in layers if normalize(l["name"]) in names]
    if (len(sources) != 1 or len(refs) != 1 or refs[0] == sources[0][0]
            or refs[0]["kind"] not in ("point", "line", "polygon")):
        return ask("Indica una sola capa de puntos y una capa de referencia distinta, con sus nombres completos.")
    source, conditions = sources[0]
    ref = refs[0]
    distance = float(dist[2].replace(",", "."))
    if distance <= 0 or not math.isfinite(distance) or re.search(r"[.,]\d{3}$", dist[2]):
        return ask("Escribe una distancia positiva en metros o kilómetros sin separador de miles.")
    clauses = numeric_filters(conditions, fields.get(source["id"], []))
    if not clauses:
        return ask("Indica cada campo numérico y su límite. Une las condiciones con «y».")
    expr = " AND ".join(clauses)
    buffer = ("buffer_layer", dict(layer=ref["id"], distance=distance, unit="km" if dist[3].startswith("k") else "m",
                                   dissolve=True))
    predicate = "fuera" if dist[1] == "mas" else "dentro"
    last = "{paso-1.1}"
    if action and action[1] in ("cuenta", "cuantos", "cuantas", "lista", "cuales"):
        # Aplicar el filtro al consultar admite cero coincidencias sin crear un extracto vacío.
        spatial = ("extract_by_location", dict(layer=source["id"], other=last, predicate=predicate))
        if action[1] in ("lista", "cuales"):
            return plan("Aplico la distancia y listo hasta 50 puntos que cumplen todos los filtros.",
                        buffer, spatial, ("query_features", dict(layer=last, expression=expr, limit=50)))
        return plan("Aplico la distancia y cuento los puntos que cumplen todos los filtros.",
                    buffer, spatial, ("count_features", dict(layer=last, expression=expr)))
    return plan("Filtro una copia de los puntos y extraigo los que cumplen la distancia solicitada.",
                ("extract_to_new_layer", dict(layer=source["id"], expression=expr)), buffer,
                ("extract_by_location", dict(layer="{paso-2.1}", other=last, predicate=predicate)))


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
