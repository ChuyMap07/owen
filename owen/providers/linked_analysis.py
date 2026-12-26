"""Planes con dependencias explícitas. No se ejecuta nada al preparar la propuesta."""
import re

from ..core import gis_knowledge as gk
from ..core.text import normalize


def plan(message, *steps):
    return "plan", {"message": message, "steps": [{"tool": t, "args": a} for t, a in steps]}


def ask(message):
    return "ask_info", {"message": message}


def column(name):
    return '"' + name.replace('"', '""') + '"'


def single(text, layers):
    found = gk.mentioned_layers(text, layers)
    return found[0] if len(found) == 1 else None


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
    dist = re.search(r"\ba (mas|menos) de (\d+(?:[.,]\d+)?) (km|kilometros?|m|metros?) de (.+)", n)
    if dist and re.search(r"\b(?:habitantes|poblacion|personas)\b", n) and len(re.findall(r"\ba (?:mas|menos) de", n)) == 1:
        pop = re.search(r"(mas|menos) de (\d+) (habitantes|personas)", n[:dist.start()])
        src = single(n[:dist.start()], points)
        ref = single(dist[4], [l for l in layers if l["kind"] in ("point", "line", "polygon")])
        if not (pop and src and ref and ref != src) or re.search(r"\b(y|o|excepto|pero)\b", dist[4]):
            return None
        candidates = [f for f, t in fields.get(src["id"], []) if gk.is_numeric_type(t) and
                      re.fullmatch("poblacion|habitantes|pobtot|pob_total", normalize(f))]
        if len(candidates) != 1:
            return ask("¿Qué campo expresa la población total?")
        expr = "%s %s %s" % (column(candidates[0]), ">" if pop[1] == "mas" else "<", pop[2])
        return plan("Filtro la población en una copia, disuelvo el buffer de referencia y extraigo los puntos por ubicación.",
                    ("extract_to_new_layer", dict(layer=src["id"], expression=expr)),
                    ("buffer_layer", dict(layer=ref["id"], distance=float(dist[2].replace(",", ".")),
                                          unit="km" if dist[3].startswith("k") else "m", dissolve=True)),
                    ("extract_by_location", dict(layer="{paso-2.1}", other="{paso-1.1}",
                                                 predicate="fuera" if dist[1] == "mas" else "dentro")))
    return None
