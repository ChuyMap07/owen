"""Conocimiento GIS, selección por ubicación, procesos y exportación."""

import re
from ..core.text import COLORS, normalize, parse_color
from .command_patterns import _COMPLEX
from .map_commands import _ACTIVE, _FILLER


_BUFFER_WORD = re.compile(r"\b(?:buffers?|bufers?|bufer|area de influencia|zona de influencia|zona buffer)\b")
_DIST = re.compile(r"(?P<dist>\d+(?:[.,]\d+)?)\s*(?P<unit>kilometros?|kms?|metros?|mts?|m)\b")
_VIEWS = re.compile(r"\b(?:lienzos?|vistas? de mapa|vistas? del mapa|canvas)\b")
_BASEMAP = re.compile(r"\b(?:mapa base|mapas base|mapa de fondo|basemap|quick ?map ?services?|quickmapservices|qms|"
                      r"openstreetmap|osm|satelit\w*|ortofoto|mapa mundial|google(?: maps)?|esri|carto|opentopomap|"
                      r"open ?topo ?map|bing|national geographic)\b")
_LOAD = re.compile(r"\b(?:carga|cargar|cargame|agrega|anade|abre|pon|ponme|trae|muestra|quiero)\b")
_PRETTY = re.compile(r"\b(?:bonit\w*|lind\w*|atractiv\w*|profesional|buen diseno|buen estilo|mejor diseno|"
                     r"que se vea bien|se vea mejor|elegante|estetic\w*)\b")
_GRID = re.compile(r"\b(?:cuadricula|reticula|grid|malla de coordenadas|cuadro de coordenadas|coordenadas al mapa)\b")


def _layer_phrase(n, *strip):
    """Capa a la que se refiere la petición: 'capa activa' o el texto que queda al quitar el resto."""
    if _ACTIVE.search(n):
        return "capa activa"
    rest = n
    for rx in strip:
        rest = rx.sub(" ", rest)
    rest = re.sub(r"\b\w+(?:ale|ele|nle|zle)\b", " ", rest)  # imperativos: asígnale, ponle, hazle
    rest = _FILLER.sub(" ", rest)
    rest = re.sub(r"[^\w ]", " ", rest)
    rest = " ".join(rest.split())
    return rest or "capa activa"


_SEL_LOC = re.compile(r"\bselecciona\w*\b.*\b(?:que (?:esten|estan|caen|caigan|quedan)\s+(?:dentro|adentro)|dentro de|"
                      r"que (?:tocan|toquen|intersectan|intersecten|cruzan|crucen)|fuera de|cerca de)\b")
_PRED_WORDS = (("fuera", "fuera"), ("toc", "toca"), ("cruz", "cruza"), ("dentro", "dentro"), ("intersect", "intersecta"))
_EXPORT_LAYER = re.compile(r"\b(?:exporta|exportar|guarda|guardar|salva|salvar)\b.*\b(?P<fmt>shapefile|shp|geopackage|gpkg|"
                           r"geojson|json|kml|csv|excel|xlsx)\b")


def _select_location_intent(n, context):
    if not _SEL_LOC.search(n) or "cerca de" in n:
        return None
    from ..core import gis_knowledge as gk
    named = [l for l in gk.mentioned_layers(n, gk.context_layers(context)) if l["kind"] != "raster"]
    if len(named) < 2:
        return None
    predicate = next(p for word, p in _PRED_WORDS if word in n) if any(w in n for w, _p in _PRED_WORDS) \
        else "intersecta"
    return "select_location", {"layer": named[0]["id"], "other_layer": named[1]["id"], "predicate": predicate}


def _export_layer_intent(n, context):
    m = _EXPORT_LAYER.search(n)
    if not m:
        return None
    from ..core import gis_knowledge as gk
    named = [l for l in gk.mentioned_layers(n, gk.context_layers(context)) if l["kind"] != "raster"]
    layer = named[0]["id"] if named else (gk.active_layer(context) if _ACTIVE.search(n) else None)
    if layer is None:
        return None
    fmt = {"shapefile": "shp", "geopackage": "gpkg", "json": "geojson", "excel": "xlsx"}.get(m.group("fmt"),
                                                                                         m.group("fmt"))
    return "export_layer", {"layer": layer, "format": fmt, "only_selected": "seleccion" in n}


_VIEW = re.compile(r"\b(?:a la vista|la vista actual|en la vista|lo que se ve|que se ve|(?:a la|en|en la) pantalla|"
                   r"al encuadre|a la extension actual|al area visible|a lo visible)\b")


_TERRAIN_ALGS = ("native:slope", "native:hillshade", "gdal:contour", "native:aspect", "gdal:slope", "gdal:hillshade",
                 "gdal:aspect", "native:ruggednessindex")
_DERIVED = re.compile(r"\b(?:pendientes?|sombreado|hillshade|slope|aspecto|orientacion|curvas|rugosidad)\b")


def _knowledge_intent(text, n, context):
    """Geoprocesos del diccionario (core/gis_knowledge) con las capas resueltas por contexto."""
    from ..core import gis_knowledge as gk
    hit = gk.match(n)
    if not hit:
        return None
    # Peticiones encadenadas («…y clasifícala», «…y luego…»): mejor que las planee el modelo.
    if _COMPLEX.search(n) or re.search(r"\b(?:y|luego|despues|ademas)\s+(?:\w+(?:la|lo|le|las|los)|luego|despues|"
                                       r"tambien|ponle|pintala|clasifica\w*)\b", n):
        return None
    if re.match(r"(?:etiquet|rotul|simboliz|estiliz|filtr|ocult|renombr|elimin|borr|quit|exporta|zoom|acerc|"
                r"selecciona|pinta|colorea)\w*\b", n):
        return None     # «etiqueta las curvas de nivel…» actúa sobre una capa, no crea curvas nuevas
    if re.match(r"(?:pon\w*|agrega\w*|anade\w*|muestra\w*|activa\w*)\s+(?:\w+\s+){0,2}(?:etiquetas?|rotulos?|"
                r"nombres?)\b|(?:cuant[oa]s?|que tantos?|numero de)\b", n):
        return None     # «ponle etiquetas a las curvas…», «¿cuántas curvas de nivel hay?»: es sobre una capa
    alg0 = hit[0]
    if alg0 == "gdal:contour" and context and not re.search(
            r"\b(?:genera\w*|crea\w*|haz|hazme|haga|hacer|calcula\w*|saca\w*|obten\w*|extrae\w*|traza\w*|"
            r"dibuja\w*|deriva\w*|construye\w*|cada \d+|a partir|del (?:mde|dem|cem|raster)|intervalo)\b", n) and \
            any(l["kind"] != "raster" and "curva" in normalize(l["name"]) for l in gk.context_layers(context)):
        return None     # «pinta las curvas de nivel…» con una capa de curvas cargada: es esa capa
    if re.search(r"\b(?:mapa base|mapas base|basemap|mapa de fondo)\b", n):
        return None     # «mapa base de relieve sombreado de Esri» no es un sombreado del MDE
    alg, label, kind, num, roles = hit
    if kind == "raster" and context:
        # «¿cuántos elementos tiene la capa Curvas de nivel F14B24?»: «curvas de nivel» es el NOMBRE de una capa
        # vectorial, no pedir curvas de un MDE
        rest = n
        for lay in sorted(gk.mentioned_layers(n, [l for l in gk.context_layers(context) if l["kind"] != "raster"]),
                          key=lambda l: -len(l["name"])):
            rest = rest.replace(normalize(lay["name"]), " ")
        if rest != n and not gk.match(rest):
            return None
    if _CHAINED.search(n) or (alg == "native:dissolve" and (_BUFFER_WORD.search(n) or _AROUND.search(n))):
        return None
    if kind == "raster" and re.search(r"\b(?:solo|solamente|unicamente) (?:dentro|en)\b|\bdentro de\b|\brecort", n):
        return None     # «pendiente solo dentro de la cuenca»: recortar y luego calcular, lo planea el modelo
    layers = gk.context_layers(context)
    params = {}
    if kind in ("one", "points"):
        allow_raster = alg == "native:reprojectlayer"
        named = [l for l in gk.mentioned_layers(n, layers) if allow_raster or l["kind"] != "raster"]
        if named:
            params["INPUT"] = named[0]["id"]
        else:
            phrase = _layer_phrase(n, gk.synonyms_for_compiled(alg))
            phrase = re.split(r"\b(?:que|para|con|y)\b", phrase)[0].strip() or "capa activa"
            params["INPUT"] = gk.active_layer(context) if phrase == "capa activa" and gk.active_layer(context) \
                else phrase
    elif kind in ("two", "mask") and alg in ("native:clip", "gdal:cliprasterbymasklayer") and _VIEW.search(n):
        named = gk.mentioned_layers(n, layers)
        if not named and kind == "mask":
            named = [l for l in layers if l["kind"] == "raster"][:1] if \
                len([l for l in layers if l["kind"] == "raster"]) == 1 else []
        if not named:
            return None
        return ("geoproc", {"algorithm": "gdal:cliprasterbymasklayer" if named[0]["kind"] == "raster"
                            else "native:clip", "label": "Recortar a la vista",
                            "params": {"INPUT": named[0]["id"], "MASK" if named[0]["kind"] == "raster"
                                       else "OVERLAY": "vista"}})
    elif kind in ("two", "mask"):
        if alg == "native:countpointsinpolygon":
            # «cuenta las escuelas por tipo» es un resumen por campo, no un conteo en polígonos: lo que sigue a
            # «por / en cada» debe ser una capa de polígonos.
            tail = re.split(r"\b(?:en cada|por cada|dentro de cada|por)\b", n, 1)[-1]
            polys = [l for l in layers if l["kind"] == "polygon"]
            if not polys or not gk.mentioned_layers(tail, polys):
                return None
        assigned = gk.assign_two_layers(n, layers, roles, alg) if layers else None
        if not assigned:
            return None  # papeles dudosos: mejor que decida el modelo
        params.update(assigned)
    elif kind == "merge":
        named = [l for l in gk.mentioned_layers(n, layers) if l["kind"] != "raster"]
        if len(named) < 2:
            return None
        params["LAYERS"] = [l["id"] for l in named]
    elif kind == "raster":
        rasters = [l for l in layers if l["kind"] == "raster"]
        named = [l for l in gk.mentioned_layers(n, rasters)]
        if alg in _TERRAIN_ALGS:
            # «calcula la pendiente» no es «la capa Pendiente de MDE…»: un producto derivado sólo cuenta si se
            # nombra completo
            named = [l for l in named if not _DERIVED.search(normalize(l["name"])) or normalize(l["name"]) in n]
        pick = named[0] if named else (rasters[0] if len(rasters) == 1 else None)
        if pick is None and alg in _TERRAIN_ALGS:
            # varios ráster pero uno solo es el MDE (los demás son su pendiente, sombreado…)
            dems = [l for l in rasters if re.search(r"\b(?:mde|dem|cem|mdt|dtm|srtm|elevaci\w*|altitud\w*|alos)\b",
                                                      normalize(l["name"])) and not _DERIVED.search(normalize(l["name"]))]
            pick = dems[0] if len(dems) == 1 else None
        if pick is None:
            return ("ask_info", {"message": "¿Sobre qué ráster (DEM) lo calculo?" if rasters else
                                 "No hay ninguna capa ráster (DEM) en el proyecto; carga una primero."})
        params["INPUT"] = pick["id"]
    if num:
        pname, ptype = num
        value = gk.numeric_value(n, ptype)
        if value is None:
            question = {"dist": "¿Con qué valor (distancia/intervalo, p. ej. 100 m)?",
                        "count": "¿Cuántos?", "crs": "¿A qué SRC (p. ej. EPSG:6372 o UTM 14N)?"}[ptype]
            return ("ask_info", {"message": "Para «%s» necesito un dato: %s" % (label, question)})
        params[pname] = value
    params.update(_geo_options(alg, n))
    k = re.search(r"\b(?:en|con)\s+(\d{1,2}|tres|cuatro|cinco|seis|siete)\s+(?:clases|rangos|categorias|intervalos)\b", n)
    if alg == "native:slope" and k and context:
        # «mapa de pendientes en 5 clases»: la pendiente y luego reclasificarla
        kk = {"tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7}.get(k.group(1)) or int(k.group(1))
        dem = next((l for l in layers if l["id"] == params["INPUT"]), None)
        if dem is not None:
            unit = "porcentaje" if params.get("AS_PERCENT") or re.search(r"\b(?:porcentaje|por ciento|%)", n) \
                else "grados"
            return ("plan", {"message": "Calculo la pendiente de «%s» en %s y la reclasifico en %d clases." % (
                dem["name"], unit, kk), "steps": [
                {"tool": "slope", "args": {"dem": dem["id"], "unit": unit}},
                {"tool": "reclassify_raster", "args": {"layer": "Pendiente de %s" % dem["name"],
                                                       "breaks": "%d clases" % kk}}]})
    return ("geoproc", {"algorithm": alg, "label": label, "params": params})


def _geo_options(alg, n):
    """Opciones dichas en la frase: campo del conteo, sol del sombreado, pendiente en %, punto interior…"""
    opts = {}
    if alg == "native:countpointsinpolygon":
        m = re.search(r"\b(?:en (?:un|el) campo|campo (?:llamado|nuevo)?|columna)\s+(?:llamado\s+)?([a-z_][\w]*)", n)
        if m and m.group(1) not in ("nuevo", "llamado", "que"):
            opts["FIELD"] = m.group(1)
    elif alg == "native:hillshade":
        m = re.search(r"\bsol (?:a|en|al?)\s*(\d{1,3})\s*(?:grados|°)?|\bazimut\w*\s*(?:de\s*)?(\d{1,3})", n)
        if m:
            opts["AZIMUTH"] = int(m.group(1) or m.group(2))
        if re.search(r"\bmultidireccional\b", n):
            opts["MULTIDIRECTIONAL"] = True
        m = re.search(r"\bexagera\w*\s*(?:por\s*)?(\d+(?:[.,]\d+)?)\s*(?:x|veces)?", n)
        if m:
            z = float(m.group(1).replace(",", "."))
            opts["Z_FACTOR"] = int(z) if z.is_integer() else z
    elif alg == "native:slope":
        if re.search(r"\b(?:porcentaje|por ciento)\b|%", n):
            opts["UNIT"] = "porcentaje"
    elif alg == "native:centroids":
        if re.search(r"\b(?:dentro del poligono|caigan? dentro|punto interior|siempre dentro)\b", n):
            opts["INSIDE"] = True
    return opts


_AROUND = re.compile(r"\b(?:zona|area|franja|radio)\s+de\s+\d+(?:[.,]\d+)?\s*(?:kilometros?|kms?|metros?|mts?|m)\s+"
                     r"(?:alrededor|en torno|a la redonda)\b")
_BUFFER_DISSOLVE = re.compile(r"\b(?:une todo|unelo todo|un solo poligono|una sola (?:area|zona)|disuelt[oa]s?|"
                              r"disuelve(?:lo|los)?|sin traslapes?)\b")
_CHAINED = re.compile(r"\b(?:y|luego|despues)\s+(?:cuent\w*|cuenta\w*|calcula\w*|recorta\w*|selecciona\w*|saca\w*|"
                      r"pinta\w*|clasifica\w*|exporta\w*)\b|\?.+\b(?:haz|crea)\b")


def _special_rest(text, n, context=None):
    """Lo de _special_intent que va después de los flujos (ver priority.LEVELS["general"])."""
    if (_BUFFER_WORD.search(n) or _AROUND.search(n)) and not _CHAINED.search(n):
        d = _DIST.search(n)
        if d:
            clean = _BUFFER_DISSOLVE.sub(" ", _AROUND.sub(" ", n))
            return "buffer", {"dist": d.group("dist"), "unit": d.group("unit"),
                              "layer": _layer_phrase(clean, _BUFFER_WORD, _DIST, re.compile(r"\balrededor de\b")),
                              "dissolve": bool(_BUFFER_DISSOLVE.search(n))}
    sel = _select_location_intent(n, context)
    if sel:
        return sel
    exp = _export_layer_intent(n, context)
    if exp:
        return exp
    from .data_rules import data_intent
    data = data_intent(text, n, context)
    if data:
        return data
    geo = _knowledge_intent(text, n, context)
    if geo:
        return geo
    if _VIEWS.search(n) and not re.search(r"\b(?:renombra|nombre a|llamarse|se llame)\b.*\ba\b", n):
        which = "active" if re.search(r"\b(?:activo|actual|este|estoy)\b", n) else "all"
        return "views", {"which": which, "layers": bool(re.search(r"\bcapas?\b", n))}
    if _GRID.search(n):
        return "grid", {"style": "cruces" if "cruz" in n else "lineas"}
    if _BASEMAP.search(n) and (_LOAD.search(n) or n.startswith(("mapa base", "basemap"))):
        name = "openstreetmap"
        m = re.search(r"\b(?:mapa base|mapa de fondo|basemap|mapa|fondo)\s+(?:de\s+|del\s+|tipo\s+|con\s+)?"
                      r"(?:(?:la|el|las|los)\s+)?(?P<n>[a-z0-9][a-z0-9 ]{1,40}?)\s*(?:al fondo|de fondo|como fondo|"
                      r"por favor|en el mapa)?\s*[.!]*$", n)
        if m and m.group("n") not in ("base", "mapa", "fondo"):
            return "basemap", {"name": m.group("n").strip()}
        m = re.search(r"\b(google|bing|esri|carto|stamen|here|yandex|opentopo\w*)\s+([a-z ]{0,30}?)\s*"
                      r"(?:al fondo|de fondo|como fondo)?\s*[.!]*$", n)
        if m:       # «agrega google satélite»: el nombre tal cual (QuickMapServices lo puede tener)
            return "basemap", {"name": (m.group(1) + " " + m.group(2)).strip()}
        for word, key in (("satelit", "satelite"), ("ortofoto", "satelite"), ("topograf", "topografico"),
                          ("relieve", "topografico"), ("calles", "calles"), ("oscuro", "oscuro"), ("claro", "claro"),
                          ("gris", "gris"), ("mapa mundial", "mapa mundial"), ("opentopo", "opentopomap"),
                          ("open topo", "opentopomap"), ("national geographic", "national geographic"),
                          ("google", "google"), ("bing", "bing")):
            if word in n:
                name = key
                break
        return "basemap", {"name": name}
    if _PRETTY.search(n) and re.search(r"\b(?:simbolog\w*|estilo|diseno|colores|capa|mapa)\b", n):
        return "pretty", {"layer": _layer_phrase(n, _PRETTY, re.compile(
            r"\b(?:simbolog\w*|estilo|diseno|colores|asign\w*|dale|ponle|pon|bien)\b"))}
    if re.search(r"\b(?:carga|cargar|cargame|trae|traeme)\b", n) and re.search(r"\bcapas?\b", n):
        path = re.search(r"([a-zA-Z]:[\\/][^\s]+|/[^\s]+\.(?:shp|gpkg|geojson|json|kml|tif|tiff|csv))", text)
        return "load", {"path": path.group(1) if path else None,
                        "plugin": bool(re.search(r"\bcomplemento|plugin\b", n))}
    return None


def _concept_rule(text, n, context=None):
    from ..core.concepts import match as _concept
    concept = _concept(text)
    return ("concept", {"message": concept}) if concept else None


def _context_layer(phrase, context, threshold=0.8):
    """Id de la capa del contexto que nombra «phrase» (ríos → Rios_INEGI_2020), o None."""
    from ..core.text import best_layer, context_layers
    layers = context_layers(context)
    if not layers:
        return None
    name, _score = best_layer(phrase, [n for n, _i in layers], threshold=threshold)
    if name is None:
        return None
    ids = [i for n, i in layers if n == name]
    return ids[0] if len(ids) == 1 else None
