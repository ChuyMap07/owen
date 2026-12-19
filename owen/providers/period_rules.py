"""Evita confundir imágenes multibanda, clasificaciones y series vectoriales."""
import re
from ..core.text import normalize
from .course_rules import _ask, _bands, _layers, _plan


def period_intent(text, n, context=None):
    if not re.search(r"\bcompar(?:a|ar|ame|emos|acion)\b", n):
        return None
    images = bool(re.search(r"\b(?:sentinel|imagenes|escenas)\b", n))
    use = bool(re.search(r"\b(?:uso[s]? (?:de[l]? )?suelo|series de uso|worldcover|cobertura del suelo)\b", n))
    if not (images or use):
        return None
    pool = []
    for layer in _layers(context, "raster", "polygon"):
        name = normalize(layer["name"])
        if use:
            if not re.search(r"uso|vegetacion|cobertura|landuse|worldcover|usv|serie|clasifica", name):
                continue
            if layer["kind"] == "raster" and _bands(context, layer["id"]) > 1:
                continue
        else:
            if layer["kind"] != "raster" or _bands(context, layer["id"]) < 4:
                continue
            if "sentinel" in n and not re.search(r"sentinel|s2[a-b]?[_ -]", name):
                continue
        pool.append(layer)
    dates = re.findall(r"(?:19|20)\d{2}(?:[-_/]\d{2}[-_/]\d{2})?", n)
    if dates:
        pool_by_date = [[l for l in pool if re.sub(r"\D", "", date) in re.sub(r"\D", "", l["name"])]
                        for date in sorted(dates)]
        pool = [items[0] for items in pool_by_date if len(items) == 1] if len(dates) == 2 else []
    else:
        named = [l for l in pool if normalize(l["name"]) in n]
        if len(named) == 2:
            pool = named
        pool.sort(key=lambda l: re.sub(r"\D", "", l["name"]))
    if len(pool) != 2 or pool[0]["id"] == pool[1]["id"] or pool[0]["kind"] != pool[1]["kind"]:
        return _ask("Carga o identifica dos fechas distintas del mismo tipo. Incluye el año o la fecha en cada nombre.")
    args = dict(before=pool[0]["id"], after=pool[1]["id"], kind="uso" if use else "imagenes")
    return _plan("Comparo las dos fechas y preparo el mapa y la tabla.",
                 [{"tool": "compare_periods", "args": args}])
