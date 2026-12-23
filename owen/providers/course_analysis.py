"""Análisis espacial y operaciones vectoriales."""

import re
from ..core.text import normalize
from .course_layers import _plan, _ask, _layers, _named, _dem, _streams, _num, _QUESTION, _fields, _bands
from .course_layers import _field_in, _image, _two_by_year, _path, _num_es


_FLOOD = r"\binundab\w*|\binundacion(?:es)?\b"
_OVERLAY = re.compile(r"\b(?:diferencia|quit\w*|borr\w*|elimin\w*|rest(?:a|ale|ar)|saca\w*|cort\w*|recort\w*|divid\w*|intersec\w*|"
                      r"intersect\w*|cruz\w*|une|unir|cuent\w*|cuant[oa]s?|seleccion\w*|extra\w*)\b")


def _uses_flood_layer(n, context):
    """«Quita de los municipios lo que cae en las zonas inundables», con esa capa en el proyecto y otra más."""
    if not _OVERLAY.search(n):
        return False
    vectors = [l for l in _layers(context) if l["kind"] != "raster"]
    flood = [l for l in vectors if re.search(_FLOOD, normalize(l["name"]))
             and re.search(r"(?<!\w)%s(?!\w)" % re.escape(normalize(l["name"])), n)]
    return bool(flood) and any(l not in flood for l in _named(n, vectors))


# ============================================================================== análisis
def analysis_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    polys = _layers(context, "polygon")
    # localidades dentro de zonas de riesgo
    m = re.search(r"\b(localidades|escuelas|viviendas|poblados|hospitales|pozos|puntos)\b.*\b(?:dentro|ubicad\w*|"
                  r"que (?:estan|caen|quedan)|situad\w*|expuest\w*|afectad\w*)\b.*\b(?:zonas?|areas?) (?:de )?"
                  r"(riesgo|peligro|inundab\w*|inundacion|susceptib\w*|deslizamiento)", n)
    if m:
        pts = _layers(context, "point")
        who = next((l for l in pts if m.group(1)[:5] in normalize(l["name"])), pts[0] if pts else None)
        zone = next((l for l in polys if re.search(r"riesgo|peligro|inundab|suscept|deslizam|amenaza",
                                                     normalize(l["name"]))), None)
        if not who:
            return _ask("¿Cuál es la capa de %s?" % m.group(1))
        if not zone:
            return _ask("No veo una capa de polígonos de zonas de riesgo. Puedo calcularla primero: «identifica las "
                        "zonas inundables» o «susceptibilidad a deslizamientos»; luego cruzo «%s» con ella." %
                        who["name"])
        return _plan("Extraigo las %s de «%s» que caen dentro de «%s»." % (m.group(1), who["name"], zone["name"]),
                     [{"tool": "extract_by_location", "args": {"layer": who["id"], "other": zone["id"],
                                                               "predicate": "intersecta"}}])
    # zonas inundables (si ya es una capa y se pide recortar, restar… con ella, no hay que calcularlas)
    if not _uses_flood_layer(n, context) and re.search(r"\binundab\w*|\binundacion(?:es)?\b|\banegab\w*|\bzonas? de inundacion\b|\bflood", n):
        d, s = _dem(n, context), _streams(n, context)
        if not d:
            return _ask("Para las zonas inundables necesito el MDE.")
        if not s:
            return _ask("También necesito los cauces (líneas). Si no los tienes, pídeme primero «identifica la red "
                        "de drenaje de %s»." % d["name"])
        args = {"dem": d["id"], "streams": s["id"]}
        h = _num(r"\b(\d+(?:[.,]\d+)?)\s*(?:m|metros) (?:sobre|por encima|de altura)", n)
        dist = _num(r"\b(\d+(?:[.,]\d+)?)\s*(?:m|metros) (?:de (?:los |el )?(?:cauces?|rios?)|de distancia)", n)
        if h:
            args["max_height"] = h
        if dist:
            args["max_distance"] = dist
        return _plan("Identifico las zonas susceptibles a inundación con la elevación de «%s» y la cercanía a «%s»." %
                     (d["name"], s["name"]), [{"tool": "flood_zones", "args": args}])
    # deslizamientos
    if re.search(r"\bdeslizamient\w*|\bremocion en masa\b|\bderrumbes?\b|\bmovimientos? (?:de ladera|en masa|"
                 r"gravitacional)|\binestabilidad de laderas\b|\blandslide", n):
        d = _dem(n, context)
        if not d:
            return _ask("Para la susceptibilidad a deslizamientos necesito el MDE (pendiente).")
        args = {"dem": d["id"]}
        g = next((l for l in polys if re.search(r"geolog|litolog|roca|carta geo", normalize(l["name"]))), None)
        if g:
            args["geology"] = g["id"]
        veg = _image(n, context) or next((l for l in _layers(context, "raster") if "ndvi" in normalize(l["name"])),
                                         None) or \
            next((l for l in polys if re.search(r"uso|vegeta|cobertura", normalize(l["name"]))), None)
        if veg:
            args["vegetation"] = veg["id"]
        w = re.findall(r"(\d{1,3})\s*%", n)
        if len(w) >= 2:
            args["weights"] = ",".join(str(int(x) / 100.0) for x in w[:3])
        return _plan("Evalúo la susceptibilidad a deslizamientos con la pendiente de «%s»%s%s." % (
            d["name"], ", la geología de «%s»" % g["name"] if g else "",
            " y la vegetación de «%s»" % veg["name"] if veg else ""),
            [{"tool": "landslide_susceptibility", "args": args}])
    # proximidad
    m = re.search(r"\b(?:mapa de |raster de |analisis de )?(?:proximidad|cercania|distancias?) (?:a|al|a las|a los|"
                  r"desde)\b", n)
    if m and not re.search(r"\bcada\b.*\bmas cercan|\bmas cercan", n):
        cands = [l for l in _layers(context, "point", "line", "polygon")]
        tgt = next(iter(_named(n[m.end():], cands)), None) or next(iter(_named(n, cands)), None)
        if not tgt:
            return _ask("¿A qué capa mido la proximidad?")
        args = {"layer": tgt["id"]}
        ds = re.findall(r"\b(\d+(?:[.,]\d+)?)\s*(km|m)\b", n)
        if ds:
            args["distances"] = ",".join(str(_num_es(v) * (1000 if u == "km" else 1)) for v, u in ds)
        return _plan("Hago el mapa de proximidad a «%s»." % tgt["name"],
                     [{"tool": "proximity_map", "args": args}])
    # cambio de uso de suelo
    if re.search(r"\bcambios? (?:en el |de |del )?uso (?:de|del) suelo\b|\bcambios? de cobertura\b|"
                 r"\btransiciones? de uso\b", n):
        cands = [l for l in _layers(context) if re.search(r"uso|cobertura|vegeta|clasif", normalize(l["name"]))]
        pair = _two_by_year(n, cands)
        if not pair:
            return _ask("Para el cambio de uso de suelo necesito dos capas de fechas distintas (polígonos o "
                        "rásters de clases).")
        return _plan("Comparo el uso de suelo de «%s» y «%s»." % (pair[0]["name"], pair[1]["name"]),
                     [{"tool": "landuse_change", "args": {"before": pair[0]["id"], "after": pair[1]["id"]}}])
    # multicriterio (conservación / aptitud)
    if re.search(r"\bmulticriterio\b|\bevaluacion multicriterio\b|\bprioridad\w* de conservacion|\baptitud\b|"
                 r"\bsuperposicion ponderada\b|\bweighted overlay\b", n):
        rasters = [l for l in _layers(context, "raster") if _bands(context, l["id"]) == 1]
        named = [l for l in _named(n, rasters)]
        if len(named) >= 2:
            return _plan("Hago la evaluación multicriterio con %s." % ", ".join("«%s»" % l["name"] for l in named),
                         [{"tool": "weighted_overlay", "args": {"layers": [l["id"] for l in named]}}])
        return _ask("Para la evaluación multicriterio dime los criterios (rásters) y sus pesos, p. ej. «prioridad de "
                    "conservación con NDVI 40%%, pendiente 20%%, distancia a carreteras 40%%» (invertida: lejos de "
                    "carreteras = más prioridad). Rásters disponibles: %s. Si falta alguno, puedo crearlo: NDVI, "
                    "pendiente, mapa de proximidad." % (", ".join("«%s»" % l["name"] for l in rasters) or "ninguno"))
    return None


# ============================================================================== vectorial y archivos
def vector_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    # carpeta de salida
    if re.search(r"\b(?:crea|haz|genera|prepara)\w*\b.*\bcarpeta\b.*\b(?:salida|resultados|productos|proyecto)\b", n):
        m = re.search(r"(?:llamada|que se llame|con el nombre|nombre)\s+[«\"']?([\w\- ]+?)[»\"']?(?:$|[.,])", text, re.I)
        args = {"name": m.group(1).strip()} if m else {}
        subs = re.search(r"subcarpetas?(?: de| para)?\s+(.+)$", n)
        if subs:
            args["subfolders"] = subs.group(1)
        return _plan("Creo la carpeta de resultados.", [{"tool": "make_output_folder", "args": args}])
    # cargar carpeta o archivo
    p = _path(text)
    if p and re.search(r"\b(?:carga|cargar|abre|abrir|agrega|anade|importa|pon|añade)\w*\b", normalize(text)) and \
            not re.search(r"landsat|sentinel|banda", n):
        if re.search(r"\.(shp|gpkg|geojson|json|kml|kmz|tif|tiff|img|asc|gml|dxf|csv|xlsx?)$", p, re.I):
            if not re.search(r"\.(csv|xlsx?)$", p, re.I):
                return _plan("Cargo «%s»." % p, [{"tool": "add_layer_from_file", "args": {"path": p}}])
        elif re.search(r"\b(?:todas|todos|carpeta|directorio)\b", n):
            return _plan("Cargo todas las capas de «%s» en un grupo." % p,
                         [{"tool": "load_folder", "args": {"folder": p}}])
    # organizar capas en grupos
    if re.search(r"\b(?:organiza|ordena|agrupa|acomoda)\w*\b.*\b(?:capas|informacion|panel)\b|\bgrupos? de capas\b", n) \
            and not re.search(r"\bregistros\b|\bpor (?:campo|categoria)\b", n):
        return _plan("Organizo las capas en grupos por tipo.", [{"tool": "organize_layers", "args": {}}])
    # distancia al más cercano
    m = re.search(r"\bdistancia (?:de|desde) (?:cada|las|los) (\w+) (?:a|al|hasta) (?:la|el|los|las)? ?(\w+) mas "
                  r"cercan", n) or re.search(r"\b(\w+) mas cercan\w* (?:a|de) (?:cada )?(\w+)", n)
    if m:
        lays = _layers(context, "point", "line", "polygon")
        a = next((l for l in lays if normalize(l["name"])[:4] == m.group(1)[:4]), None)
        b = next((l for l in lays if normalize(l["name"])[:3] == m.group(2)[:3] and l is not a), None)
        if a and b:
            return _plan("Calculo la distancia de cada entidad de «%s» a «%s» más cercano." % (a["name"], b["name"]),
                         [{"tool": "near_features", "args": {"layer": a["id"], "near_layer": b["id"]}}])
    # Voronoi / Thiessen
    if re.search(r"\bvoronoi\b|\bthiessen\b", n):
        pts = _layers(context, "point")
        tgt = next(iter(_named(n, pts)), None) or (pts[0] if len(pts) == 1 else None)
        if not tgt:
            return _ask("¿De qué capa de puntos hago los polígonos de Voronoi?")
        args = {"layer": tgt["id"]}
        clip = re.search(r"\b(?:recorta\w*|dentro de|limitad\w* a|con el limite de)\b(.*)$", n)
        if clip:
            c = next(iter(_named(clip.group(1), _layers(context, "polygon"))), None)
            if c:
                args["clip"] = c["id"]
        return _plan("Genero los polígonos de Voronoi (Thiessen) de «%s»." % tgt["name"],
                     [{"tool": "voronoi_polygons", "args": args}])
    # conversión de geometría
    m = re.search(r"\b(?:convierte|convertir|pasa|pasar|transforma|transformar|cambia)\w*\b(.*?)\b(?:a|en|como) "
                  r"(puntos|lineas|poligonos)\b", n)
    if m:
        lays = _layers(context, "point", "line", "polygon")
        tgt = next(iter(_named(m.group(1), lays)), None) or next(iter(_named(n, lays)), None)
        if tgt:
            args = {"layer": tgt["id"], "to": m.group(2)}
            if re.search(r"\bvertices\b", n):
                args["method"] = "vertices"
            elif re.search(r"\bcentroides?\b", n):
                args["method"] = "centroides"
            elif re.search(r"\bcada (\d+)", n):
                args["method"], args["distance"] = "intervalo", _num(r"\bcada (\d+(?:[.,]\d+)?)", n)
            elif re.search(r"\bbuffer\b", n):
                args["method"] = "buffer"
            fld = _field_in(n, _fields(context, tgt["id"]))
            if fld and m.group(2) == "poligonos":
                args["field"] = fld
            return _plan("Convierto «%s» a %s." % (tgt["name"], m.group(2)),
                         [{"tool": "convert_geometry", "args": args}])
    # áreas de polígonos
    if re.search(r"\b(?:calcula|obten|mide|saca|agrega|anade|crea|genera)\w*\b.*\b(?:areas?|superficies?)\b", n) and \
            not re.search(r"\bentre curvas\b|\bcuenca\b|\bbuffer\b|\binfluencia\b|\bcobertura\b|\bvegetacion\b|"
                          r"\bzonas? (?:inundab|de riesgo)|\bpendiente", n):
        polys = _layers(context, "polygon")
        units = "km2" if re.search(r"\bkm2|\bkilometros? cuadrados|\bkm²", n) else \
            "m2" if re.search(r"\bm2\b|\bmetros cuadrados", n) else "ha"
        if re.search(r"\btod[oa]s? (?:los |las )?(?:poligonos|capas)\b", n):
            return _plan("Calculo el área de todas las capas de polígonos (%s)." % units,
                         [{"tool": "polygon_areas", "args": {"layer": "todas", "units": units}}])
        tgt = next(iter(_named(n, polys)), None) or (polys[0] if len(polys) == 1 else None)
        if tgt and (re.search(r"\bpoligonos\b|\bcampo\b|\bestadisticas\b|\bhectareas\b|\bha\b", n) or
                    normalize(tgt["name"]) in n):
            return _plan("Calculo el área de los polígonos de «%s» (%s) y sus estadísticas." % (tgt["name"], units),
                         [{"tool": "polygon_areas", "args": {"layer": tgt["id"], "units": units}}])
    return None
