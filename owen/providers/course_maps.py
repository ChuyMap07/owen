"""Cartografía y automatización."""

import re
from ..core.text import normalize
from .course_layers import _plan, _ask, _layers, _named, _QUESTION, _fields, _field_in, _POB, _path
from .course_layers import _num_es


# ============================================================================== cartografía y layouts
def carto_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    polys = _layers(context, "polygon")
    tgt = next(iter(_named(n, polys)), None)
    # atlas / PDF por entidad
    m = re.search(r"\batlas\b|\b(?:un )?(?:mapa|pdf|lamina)s? (?:en pdf )?(?:por|para) cada (\w+)|\bpdf por (\w+)", n)
    if m:
        word = next((g for g in m.groups() if g), None)
        cov = tgt or next((l for l in polys if word and normalize(l["name"])[:5] == word[:5]), None) or \
            next((l for l in polys if re.search(r"municip", normalize(l["name"]))
                  and re.search(r"municip", n)), None)
        if not cov:
            return _ask("¿Qué capa recorre el atlas (una página por entidad)?")
        args = {"layer": cov["id"]}
        if re.search(r"\bpdf\b|\bexporta", n):
            args["export"] = True
            if re.search(r"\bun solo pdf\b|\bun pdf con todas|\ben un (?:solo )?archivo\b", n):
                args["single_pdf"] = True
        return _plan("Armo un atlas con una página por cada entidad de «%s»%s." % (
            cov["name"], " y exporto los PDF" if args.get("export") else ""),
            [{"tool": "create_atlas", "args": args}])
    # bivariado
    if re.search(r"\bbivariad\w*|\bbivariant\w*", n):
        if not tgt:
            return _ask("¿De qué capa de polígonos hago el mapa bivariado y con qué dos variables?")
        fields = _fields(context, tgt["id"])
        found = [f for f in fields if re.search(r"(?<![\w])%s(?![\w])" % re.escape(normalize(f)), n)]
        dens = re.search(r"\bdensidad\b", n)
        if len(found) >= 2:
            f1, f2 = found[0], found[1]
        elif found and dens:
            f1, f2 = found[0], "densidad"
        else:
            return _ask("¿Qué dos variables cruzo en «%s»? Campos: %s (también puedo usar la densidad)." % (
                tgt["name"], ", ".join(fields)))
        return _plan("Hago el mapa bivariado de «%s» con %s y %s." % (tgt["name"], f1, f2),
                     [{"tool": "bivariate_map", "args": {"layer": tgt["id"], "field1": f1, "field2": f2}}])
    # multivariado
    if re.search(r"\bmultivariad\w*|\bmultivariant\w*|\bvarias variables\b|\bindice compuesto\b", n):
        if not tgt:
            return _ask("¿De qué capa de polígonos hago el mapa multivariado?")
        fields = _fields(context, tgt["id"])
        found = [f for f in fields if re.search(r"(?<![\w])%s(?![\w])" % re.escape(normalize(f)), n)]
        args = {"layer": tgt["id"], "fields": found}
        if re.search(r"\bgrafic|\bpastel|\bpie\b|\bdiagrama", n):
            args["method"] = "graficos"
        return _plan("Hago el mapa multivariado de «%s»%s." % (tgt["name"], " con %s" % ", ".join(found) if found else
                                                              " con sus variables numéricas"),
                     [{"tool": "multivariate_map", "args": args}])
    # densidad (de población)
    if re.search(r"\b(?:mapa|tematico|coropletico)\b.*\bdensidad\b|\bdensidad de (?:poblacion|habitantes|viviendas)\b",
                 n) and not re.search(r"\bdrenaje\b|\bkernel|\bcalor|\bpuntos\b", n):
        if not tgt:
            return _ask("¿De qué capa de polígonos hago el mapa de densidad?")
        fld = _field_in(n, _fields(context, tgt["id"]), _POB if re.search(r"poblac|habit", n) else r"^viv")
        if not fld:
            return _ask("¿Qué campo divido entre el área? Campos de «%s»: %s." % (
                tgt["name"], ", ".join(_fields(context, tgt["id"]))))
        return _plan("Hago el mapa de densidad de «%s» (%s por km²)." % (tgt["name"], fld),
                     [{"tool": "density_map", "args": {"layer": tgt["id"], "field": fld}}])
    # univariado
    if re.search(r"\bunivariad\w*|\bcoropletico\b", n) and tgt:
        fld = _field_in(n, _fields(context, tgt["id"]), _POB)
        if fld:
            return _plan("Hago el mapa univariado (coroplético graduado) de «%s» por %s." % (tgt["name"], fld),
                         [{"tool": "set_graduated_style", "args": {"layer": tgt["id"], "field": fld,
                                                                   "method": "jenks"}}])
    in_layout = "Layouts: ninguno" not in (context or "")
    # leyenda con solo algunas capas
    if re.search(r"\bleyenda\b.*\b(?:solo|solamente|unicamente|personalizada|con)\b", n):
        named = _named(n, _layers(context))
        if named:
            steps = [] if in_layout else [{"tool": "create_layout", "args": {"name": "Mapa"}}]
            steps.append({"tool": "add_layout_legend", "args": {"layers": [l["id"] for l in named]}})
            return _plan("Agrego una leyenda solo con %s." % ", ".join("«%s»" % l["name"] for l in named), steps)
    # fuentes
    m = re.search(r"(?i)\bfuentes?(?: cartogr[aá]ficas?| de (?:los )?datos| de informaci[oó]n)?\s*[:=]\s*(.+)$", text)
    if m and re.search(r"\b(?:agrega|anade|pon|incluye|coloca|escribe)\w*\b", n):
        txt = "Fuente: %s" % m.group(1).strip().rstrip(".")
        steps = [] if in_layout else [{"tool": "create_layout", "args": {"name": "Mapa"}}]
        steps.append({"tool": "add_layout_label", "args": {"text": txt, "font_size": 8}})
        return _plan("Agrego al layout «%s»." % txt, steps)
    # escala
    m = re.search(r"\bescala\s*(?:de\s*|a\s*|en\s*)?1\s*:\s*([\d][\d,. ]*)", n)
    if m and re.search(r"\b(?:configura|pon|ajusta|cambia|establece|fija|usa|define)\w*\b|\ba escala\b", n):
        sc = _num_es(m.group(1).strip().rstrip(".,"))
        if in_layout:
            return _plan("Pongo el mapa del layout a escala 1:%s." % "{:,}".format(sc),
                         [{"tool": "set_layout_map", "args": {"scale": sc}}])
        return _plan("Pongo el lienzo a escala 1:%s." % "{:,}".format(sc),
                     [{"tool": "set_map_view_scale", "args": {"scale": sc}}])
    # PDF a cierta resolución
    m = re.search(r"\bpdf\b.*\b(\d{2,4})\s*(?:dpi|ppp|ppi)\b|\b(\d{2,4})\s*(?:dpi|ppp)\b.*\bpdf\b", n)
    if m and re.search(r"\bexporta\w*|\bguarda\w*|\bgenera\w*|\bsaca\w*", n) and in_layout:
        dpi = int(m.group(1) or m.group(2))
        return _plan("Exporto el layout a PDF a %d dpi." % dpi,
                     [{"tool": "export_layout", "args": {"format": "pdf", "dpi": dpi}}])
    return None


# ============================================================================== automatización
def auto_intent(text, n, context):
    if _QUESTION.match(n):
        return None
    if re.search(r"\b(?:script|codigo|programa)\b.*\b(?:pyqgis|python)\b|\b(?:pyqgis|python)\b.*\bscript\b|"
                 r"\bscript\b", n) and re.search(r"\b(?:crea|escribe|genera|haz|dame|programa|elabora)\w*\b", n):
        return _plan("Escribo el script de PyQGIS.", [{"tool": "write_pyqgis_script", "args": {"task": text}}])
    allx = re.search(r"\b(?:todas|todos) (?:las |los )?(?:capas|archivos|shapefiles|vectores)\b|\ben lote\b|"
                     r"\bmasivamente\b", n)
    named = _named(n, _layers(context, "point", "line", "polygon"))
    # buffers en lote (varias capas)
    d = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(m|metros|km|kilometros)\b", n)
    if re.search(r"\bbuffers?\b|\bareas? de influencia\b", n) and d and (allx or len(named) >= 2):
        dist = _num_es(d.group(1)) * (1000 if d.group(2).startswith("k") else 1)
        layers = "todas" if allx and len(named) < 2 else [l["id"] for l in named]
        return _plan("Genero buffers de %g m para %s." % (dist, "todas las capas" if layers == "todas" else
                                                          ", ".join("«%s»" % l["name"] for l in named)),
                     [{"tool": "batch_process", "args": {"operation": "buffer", "layers": layers, "distance": dist}}])
    if not allx:
        return None
    m = re.search(r"\b(?:epsg\s*:?\s*)(\d{4,6})\b", n)
    if re.search(r"\breproyect\w*|\btransforma\w* (?:al?|el) (?:src|sistema)", n):
        if not m:
            return _ask("¿A qué SRC reproyecto todas las capas? (p. ej. EPSG:32614)")
        return _plan("Reproyecto todas las capas a EPSG:%s (copias nuevas en un grupo)." % m.group(1),
                     [{"tool": "batch_process", "args": {"operation": "reproject", "crs": "EPSG:%s" % m.group(1)}}])
    if re.search(r"\bexporta\w*|\bguarda\w*|\bempaqueta\w*", n):
        fmt = "shp" if re.search(r"\bshape|\bshp\b", n) else "geojson" if "geojson" in n else "gpkg"
        args = {"operation": "export", "format": fmt}
        p = _path(text)
        if p:
            args["path"] = p
        return _plan("Exporto todas las capas a %s." % ("un GeoPackage" if fmt == "gpkg" else fmt),
                     [{"tool": "batch_process", "args": args}])
    if re.search(r"\berror\w* (?:de )?geometri\w*|\bgeometrias? (?:invalidas|con errores|erroneas)|\bvalida\w* (?:las )?"
                 r"geometri", n):
        op = "fix" if re.search(r"\b(?:repara|corrige|arregla)\w*", n) else "check"
        return _plan("%s las geometrías de todas las capas." % ("Reparo" if op == "fix" else "Reviso"),
                     [{"tool": "batch_process", "args": {"operation": op}}])
    if re.search(r"\barea\w*\b", n) and re.search(r"\bpoligonos\b|\bcapas\b", n):
        return _plan("Calculo el área de todas las capas de polígonos.",
                     [{"tool": "polygon_areas", "args": {"layer": "todas"}}])
    return None
