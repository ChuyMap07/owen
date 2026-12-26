"""Álgebra de mapas y percepción remota."""

import re
from ..core.text import normalize
from .course_layers import _plan, _ask, _layers, _named, _basin, _num, _QUESTION, _images, _image
from .course_layers import _two_by_year, _path


# ============================================================================== álgebra de mapas
def algebra_intent(text, n, context):
    if not re.search(r"\balgebra de mapas\b|\bcalculadora (?:raster|de raster)\b|\bmap algebra\b|"
                     r"\braster calculator\b", n) or _QUESTION.match(n):
        return None
    rasters = _layers(context, "raster")
    raw = re.split(r"(?i)[áa]lgebra de mapas|calculadora (?:r[áa]ster|de r[áa]ster)|map algebra|raster calculator",
                   text, maxsplit=1)[-1]
    raw = re.sub(r"^\s*(?:con|:|de|para|usando|la f[óo]rmula|f[óo]rmula)\s*", "", raw).strip(" :.")
    if not re.search(r"[-+*/<>=^()]|\b(?:and|or|y|o)\b", raw) or not rasters:
        return _ask("¿Qué fórmula aplico? Escribe las capas por su nombre, p. ej. «álgebra de mapas: mde * 2», "
                    "«(landsat_2023@5 - landsat_2023@4) / (landsat_2023@5 + landsat_2023@4)» o «mde > 2000».")
    expr = raw
    for l in sorted(rasters, key=lambda l: -len(l["name"])):
        nm = l["name"]
        expr = re.sub(r'(?<![\w"@])%s@(\d+)' % re.escape(nm), lambda m, nm=nm: '"%s@%s"' % (nm, m.group(1)), expr,
                      flags=re.I)
        expr = re.sub(r'(?<![\w"@])%s(?![\w@"])' % re.escape(nm), '"%s@1"' % nm, expr, flags=re.I)
    if '@' not in expr:
        return _ask("No reconozco ninguna capa ráster en «%s». Capas: %s." % (raw, ", ".join(
            "«%s»" % l["name"] for l in rasters)))
    expr = re.sub(r"\by\b", "AND", re.sub(r"\bo\b", "OR", expr))
    return _plan("Aplico el álgebra de mapas %s (cada celda se calcula con los valores de esa misma celda en las "
                 "capas)." % expr, [{"tool": "raster_calculator", "args": {"expression": expr}}])


# ============================================================================== percepción remota
_IDX = {"ndvi": "ndvi", "ndwi": "ndwi", "mndwi": "mndwi", "ndbi": "ndbi", "savi": "savi", "evi": "evi", "nbr": "nbr",
        "ndsi": "ndsi", "ndmi": "ndmi", "bsi": "bsi"}


def rs_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    # cargar Landsat / Sentinel desde carpeta
    if re.search(r"\b(?:carga|cargar|abre|agrega|anade|importa|pon)\w*\b.*\b(?:landsat|sentinel|imagen(?:es)? "
                 r"satelital|escena|bandas)\b", n):
        p = _path(text)
        if p:
            return _plan("Cargo la escena de «%s» como una imagen multibanda (banda n = banda n del sensor)." % p,
                         [{"tool": "load_landsat", "args": {"folder": p}}])
        return _ask("¿En qué carpeta están las bandas (…_B1.TIF … _B7.TIF)? Arrastra una de ellas al chat o "
                    "escribe la ruta, p. ej. C:/landsat/LC08_2023.")
    # composición RGB
    if re.search(r"\b(?:composicion|combinacion|compuesto|composite)\b.*\b(?:rgb|bandas?|color|falso)\b|"
                 r"\bfalso color\b|\bcolor (?:natural|verdadero|real)\b|\brgb \d", n):
        img = _image(n, context)
        if not img:
            return _ask("¿De qué imagen multibanda hago la composición?")
        m = re.search(r"\b(\d{1,2})\s*[-,/ ]\s*(\d{1,2})\s*[-,/ ]\s*(\d{1,2})\b", n) or re.search(r"\b(\d)(\d)(\d)\b", n)
        if m:
            bands = "%s,%s,%s" % m.groups()
        else:
            bands = next((k for k, w in (("infrarrojo", r"falso color|infrarrojo|cir\b"), ("agricultura", r"agricult"),
                                          ("urbano", r"urban"), ("geologia", r"geolog"), ("agua", r"\bagua\b"),
                                          ("vegetacion", r"vegetacion")) if re.search(w, n)), "natural")
        return _plan("Hago la composición %s de «%s»." % (bands.replace(",", "-"), img["name"]),
                     [{"tool": "band_composite", "args": {"layer": img["id"], "bands": bands}}])
    # índices espectrales
    idx = re.findall(r"\b(ndvi|ndwi|mndwi|ndsi|ndbi|savi|evi|nbr|ndmi|bsi)\b", n)
    if not idx:
        if re.search(r"\bindice (?:de )?(?:vegetacion|verdor)\b", n):
            idx = ["ndvi"]
        elif re.search(r"\bindice (?:de )?agua\b", n):
            idx = ["ndwi"]
        elif re.search(r"\bindice (?:de )?(?:zonas? )?(?:urban|construid|edificad)", n):
            idx = ["ndbi"]
    if idx and not re.search(r"\b(?:compar|cambio|diferencia entre|deforest|perdida)", n):
        imgs = [l for l in _named(n, _images(context))] or ([_image(n, context)] if _image(n, context) else [])
        if not imgs:
            return _ask("¿De qué imagen calculo el %s? No veo imágenes multibanda cargadas." % idx[0].upper())
        pair = re.search(r"\bbandas?\s+(\d{1,2})\s*(?:y|,|/|e)\s*(\d{1,2})\b", n)
        if pair and idx == ["ndvi"]:
            if len(imgs) != 1 or (len(_images(context)) > 1 and not _named(n, _images(context))):
                return _ask("¿De qué imagen tomo las dos bandas del NDVI?")
            a, b = map(int, pair.groups())
            return _plan("Calculo NDVI con NIR %d y rojo %d." % (a, b), [
                {"tool": "ndvi", "args": {"nir": imgs[0]["id"], "nir_band": a, "red_band": b}}])
        steps = [{"tool": "spectral_index", "args": {"layer": im["id"], "index": _IDX[i]}}
                 for im in imgs for i in dict.fromkeys(idx)]
        return _plan("Calculo %s de %s." % (", ".join(i.upper() for i in dict.fromkeys(idx)),
                                            ", ".join("«%s»" % im["name"] for im in imgs)), steps)
    # clasificación no supervisada
    if re.search(r"\bno supervisad|\bk ?-?means\b|\bisodata\b|\bclasificacion automatica\b|\bclusters?\b", n):
        img = _image(n, context)
        if not img:
            return _ask("¿Qué imagen clasifico?")
        k = _num(r"\b(\d{1,2})\s*(?:clases|grupos|categorias|clusters)\b", n, int) or 6
        return _plan("Clasifico «%s» sin muestras (k-means) en %d clases espectrales." % (img["name"], k),
                     [{"tool": "unsupervised_classification", "args": {"layer": img["id"], "classes": k}}])
    # cambio de vegetación / deforestación
    if re.search(r"\bdeforest\w*|\b(?:compar|cambio|cambios|perdida|ganancia|diferencia)\w*\b.*\b(?:vegetacion|"
                 r"cobertura vegetal|ndvi|bosque|verdor)\b", n):
        pair = _two_by_year(n, _images(context) + [l for l in _layers(context, "raster")
                                                   if re.search(r"ndvi", normalize(l["name"]))])
        if pair:
            return _plan("Comparo la vegetación de «%s» (antes) y «%s» (después) con el NDVI." % (
                pair[0]["name"], pair[1]["name"]),
                [{"tool": "vegetation_change", "args": {"before": pair[0]["id"], "after": pair[1]["id"]}}])
        return _ask("Para comparar la vegetación necesito dos imágenes de fechas distintas (o dos NDVI).")
    # cobertura vegetal en un área
    if re.search(r"\bcobertura (?:vegetal|de (?:la )?vegetacion)\b|\bsuperficie (?:con|de) vegetacion\b|"
                 r"\bporcentaje de vegetacion\b", n):
        area = _basin(n, context) or next(iter(_named(n, _layers(context, "polygon"))), None)
        img = _image(n, context)
        if img:
            args = {"layer": img["id"]}
            if area:
                args["area"] = area["id"]
            return _plan("Mido la cobertura vegetal%s con el NDVI de «%s»." % (
                " dentro de «%s»" % area["name"] if area else "", img["name"]),
                [{"tool": "vegetation_cover", "args": args}])
        uso = next((l for l in _layers(context, "polygon") if re.search(r"uso|vegeta|cobertura", normalize(l["name"]))),
                   None)
        if uso and area:
            return _plan("Mido la cobertura de «%s» dentro de «%s»." % (uso["name"], area["name"]),
                         [{"tool": "landuse_stats", "args": {"landuse": uso["id"], "basin": area["id"]}}])
        return _ask("Para la cobertura vegetal necesito una imagen multibanda (o NDVI) o una capa de uso de suelo.")
    return None
