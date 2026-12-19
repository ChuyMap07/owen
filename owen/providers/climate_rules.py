"""Reglas de climogramas y clasificación de Köppen-García (es/en/pt/fr; normalize quita acentos):

- «haz el climograma de la estación 28001», «climograma tipo clásico de 28001 y 28041» → make_climograph
- «¿qué clima tiene la estación 28001?», «explícame el clima de 28001 paso a paso»       → classify_climate
- «clasifica el clima de las estaciones que caen en la cuenca / seleccionadas»          → classify_climate(area)
"""

import re

from ..core import smn

_GRAPH = re.compile(r"\b(?:climogram\w*|climatogram\w*|climograph\w*|diagramas? ombrotermic\w*|"
                    r"diagrammes? ombrothermiques?|climate (?:diagram|graph|chart)s?|grafic[ao]s? (?:de )?clim\w*)\b")
_CLASS = re.compile(r"\b(?:koppen|garcia|formula climatica|tipo de clima|clasific\w* (?:el |del |de )?clim\w*|"
                    r"clasificacion climatica|que clima|cual es el clima|el clima de|clima de la|clima de las|"
                    r"climate classification|classify the climate|what climate|climate of|climate type|"
                    r"classifi\w* o clima|qual (?:e )?o clima|o clima d|classe\w* le climat|classifi\w* le climat|"
                    r"quel (?:est le )?climat|le climat d|explica\w* (?:el )?clima|explain the climate|su clima|its climate|seu clima|"
                    r"son climat|clasific\w* (?:su|la|esa|esas|las) (?:clima|estacion\w*))\b")
_EXPLAIN = re.compile(r"\b(?:explica\w*|paso a paso|como se (?:calcula|obtiene|hace)|ensena\w*|explain\w*|"
                      r"step by step|how (?:is it|it is) calculated|passo a passo|expliqu\w*|etape par etape)\b")
_CLASSIC = re.compile(r"\b(?:clasico|classic\w*|classique|simple|con maximas|with max\w*)\b")
_EXCEL = re.compile(r"\b(?:excel|xlsx|hoja de calculo|hojas de calculo|spreadsheet|planilha|tableur|libro de excel)\b")
_SELECTED = re.compile(r"\b(?:seleccionad\w*|selected|selecionad\w*|selectionnee?s?)\b")
_AREA = re.compile(r"\b(?:caen?|caigan|cubren?|dentro|fall\w*|inside|within|caem|tombent)\b|\b(?:de|en|of|in|da|"
                   r"do|na|no|dans|du) (?:el |la |mi |ese |este |esa |esta |the |this |that |ce |cette )?"
                   r"(?:poligono|polygon|area de estudio|study area|area|zona|zone|cuenca|municipio)\b")
_OPER = re.compile(r"\b(?:operando|activas?|operating|active|ativas?|en service)\b")


def _period(n):
    for key, words in (("1991-2020", ("1991", "9120")), ("1981-2010", ("1981", "8110")),
                       ("1971-2000", ("1971", "7100")), ("1961-1990", ("1961", "6190"))):
        if any(w in n for w in words):
            return key
    return None


_MAP = re.compile(r"\b(?:mapas? (?:de )?(?:los )?climas?|mapas? climatic\w*|carta de climas|rasters? (?:de )?clim\w*|"
                  r"isoyetas?|isotermas?|climate maps?|map of (?:the )?climates?|climate rasters?|isohyets?|"
                  r"isotherms?|mapas? (?:do |dos )?clima\w*|cartes? (?:des |du )?climats?|isohyetes?|"
                  r"interpola\w* (?:el |la )?(?:clima|temperatura|precipitacion|lluvia))\b")


def map_intent(text, n, context=None):
    """«haz el mapa de climas de la cuenca (usando el MDE)» → make_climate_maps."""
    if not _MAP.search(n):
        return None
    from ..core import gis_knowledge as gk
    from .source_rules import area_layer
    area, name = area_layer(text, context)
    args = {"area": area}
    rasters = [l for l in gk.context_layers(context or "") if l["kind"] == "raster"]
    named = gk.mentioned_layers(text, rasters) if rasters else []
    if named:
        args["dem"] = named[0]["id"]
    m = re.search(r"\b(?:celdas?|pixel(?:es)?|cells?|resolucion|resolution)\s+(?:de\s+|of\s+)?(\d+(?:\.\d+)?)\s*(km|m)\b", n)
    if m:
        args["cell_size"] = float(m.group(1)) * (1000 if m.group(2) == "km" else 1)
    per = _period(n)
    if per:
        args["period"] = per
    msg = ("Hago los mapas de clima de «%s» con las normales del SMN." % name) if name else \
        "Hago los mapas de clima de la capa activa con las normales del SMN."
    return "plan", {"message": msg, "steps": [{"tool": "make_climate_maps", "args": args}]}


def climate_intent(text, n, context=None):
    if re.search(r"\b(?:worldclim|chirps)\b", n) and re.search(r"clima|climog|climate|klima", n):
        from .course_rules import _ask, _layers, _named, _plan
        args = {"source": "worldclim"}
        coords = re.search(r"(-?\d{1,3}(?:\.\d+)?)\s*,\s*(-?\d{1,2}(?:\.\d+)?)", n)
        areas = _named(n, _layers(context, "polygon"))
        if coords:
            args["point"] = [float(coords[1]), float(coords[2])]
        elif len(areas) == 1:
            args["area"] = areas[0]["id"]
        else:
            return _ask("Indica longitud, latitud en grados decimales o una capa poligonal.")
        if "chirps" in n:
            year = re.search(r"\b(?:19|20)\d\d\b", n)
            if not year:
                return _ask("¿De qué año completo quieres comparar la precipitación de CHIRPS?")
            args["rain_year"] = int(year[0])
        name = "make_climograph" if re.search("climog|climate chart", n) else "classify_climate"
        return _plan("Consulto una celda de la malla de WorldClim.", [{"tool": name, "args": args}])
    mapped = map_intent(text, n, context)
    if mapped:
        return mapped
    graph = bool(_GRAPH.search(n))
    klass = bool(_CLASS.search(n)) and not graph
    if not (graph or klass):
        return None
    codes = smn.stations_in(text)
    from .source_rules import _LATEST, latest_in
    if not codes and _LATEST.search(n):      # «el climograma de la estación que acabas de descargar»
        normal = re.search(r"la m[aá]s reciente con normales: (\d{4,5})", str(context or ""))
        last = normal.group(1) if normal else latest_in(context, "Estaciones del SMN")
        if last:
            codes = [last]
    args = {}
    if codes:
        args["stations"] = codes
    elif _SELECTED.search(n):
        from .smn_rules import stations_layer
        args["area"] = stations_layer(context)[0] if stations_layer(context)[1] else "seleccionadas"
    elif _AREA.search(n):
        from .source_rules import area_layer
        args["area"] = area_layer(text, context)[0]
    elif klass and not re.search(r"\b(?:estacion\w*|stations?|estac\w*)\b", n):
        return None                       # «¿qué clima hace hoy?»: no es de estaciones del SMN
    else:
        return None
    per = _period(n)
    if per:
        args["period"] = per
    if graph:
        if _CLASSIC.search(n):
            args["style"] = "clasico"
        if _EXCEL.search(n):
            args["excel"] = True
        what = ("de la estación %s" % codes[0]) if len(codes) == 1 else (
            ("de %d estaciones (%s)" % (len(codes), ", ".join(codes))) if codes else "de esas estaciones")
        return _with_download(codes, n, "Hago el climograma %s con sus normales del SMN." % what,
                              {"tool": "make_climograph", "args": args})
    if not codes and _OPER.search(re.sub(r"\b(?:capa|layer|camada|couche) ac?tiv\w*", " ", n)):
        args["situacion"] = "operando"
    msg = ("Clasifico el clima de la estación %s con Köppen-García y te explico cada paso." % codes[0]) \
        if len(codes) == 1 else "Clasifico con Köppen-García el clima de esas estaciones."
    return _with_download(codes, n, msg, {"tool": "classify_climate", "args": args})


_GET = re.compile(r"\b(?:descarg\w*|baj(?:a|ar|ame|alos|ala|en)|download\w*|baix\w*|telecharg\w*)\b")


def _with_download(codes, n, msg, step):
    """Si además pide descargar los datos de esas estaciones, primero download_smn_data (dos pasos)."""
    from .source_rules import strip_latest
    if codes and _GET.search(strip_latest(n)):
        return "plan", {"message": "Descargo los datos de %s del SMN y luego: %s" % (
            ("la estación %s" % codes[0]) if len(codes) == 1 else ", ".join(codes), msg[0].lower() + msg[1:]),
            "steps": [{"tool": "download_smn_data", "args": {"stations": list(codes)}}, step]}
    return "plan", {"message": msg, "steps": [step]}


def to_spanish_phrase(text, context=None):
    from ..core.text import normalize
    n = normalize(text).replace("’", "'")
    found = climate_intent(text, n, context)
    if not found:
        return None
    steps = found[1]["steps"]
    step = steps[-1]                       # con «descarga … y haz …», el paso del clima es el último
    args = step["args"]
    first = ""
    if len(steps) > 1 and steps[0]["tool"] == "download_smn_data":
        st = steps[0]["args"].get("stations") or []
        first = "descarga los datos de la estacion %s y " % " y ".join(st)
    if step["tool"] == "make_climate_maps":
        from .source_rules import area_layer
        _id, name = area_layer(text, context)
        out = "haz el mapa de climas de %s" % (("«%s»" % name) if name else "la capa activa")
        if args.get("dem"):
            from ..core import gis_knowledge as gk
            ras = [l for l in gk.context_layers(context or "") if l["id"] == args["dem"]]
            if ras:
                out += " usando «%s»" % ras[0]["name"]
        if args.get("cell_size"):
            out += " con celdas de %g m" % args["cell_size"]
        return out
    where = ""
    if args.get("stations"):
        where = "de la estacion " + " y ".join(args["stations"]) if len(args["stations"]) == 1 else \
            "de las estaciones " + " y ".join(args["stations"])
    elif args.get("area"):
        if _SELECTED.search(n):
            where = "de las estaciones seleccionadas"
        else:
            from .source_rules import area_layer
            _id, name = area_layer(text, context)
            where = "de las estaciones que caen en %s" % (("«%s»" % name) if name else "este poligono")
    per = (" normales " + args["period"]) if args.get("period") else ""
    if step["tool"] == "make_climograph":
        return (first + "haz el climograma%s %s%s%s" % (" clasico" if args.get("style") == "clasico" else "", where,
                                                        per, " en excel" if args.get("excel") else "")).strip()
    sit = " operando" if args.get("situacion") else ""
    return (first + "clasifica el clima %s%s%s" % (where.replace("estaciones que", "estaciones%s que" % sit), per,
                                          " paso a paso" if _EXPLAIN.search(n) else "")).strip()
