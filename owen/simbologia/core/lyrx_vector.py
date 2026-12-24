"""Renderizadores vectoriales del CIM que no son clases simples: proporcional, sin clasificar, bivariado,
densidad de puntos, mapa de calor y gráficos.

Los nombres de propiedades siguen la especificación pública del CIM (github.com/Esri/cim-spec, v3).
"""

import re

from qgis.PyQt.QtGui import QColor

from . import advanced, cim, cim_ramps, ramps, renderers, variation
from .class_table import FILL
from .expressions import NORMALIZE_FIELD, NORMALIZE_NONE, quote_field, value_expression
from ..i18n import tr

POINT_TO_MM = 0.352778
DEFAULT_COLORS = ("#d7191c", "#2c7bb6", "#1a9641", "#fdae61", "#7b3294", "#636363")
CHART_MARKERS = {
    "CIMPieChartMarker": advanced.CHART_PIE, "CIMBarChartMarker": advanced.CHART_BAR, "CIMStackedBarChartMarker": advanced.CHART_STACKED,
}


#: Unidades lineales (identificador EPSG de ``valueUnit.uwkid``) que ofrece el panel.
LINEAR_UNITS = {9001: "m", 9036: "km", 9002: "ft", 9003: "ft", 9093: "mi"}
BIVARIATE_LEVELS = {2: "LH", 3: "LMH"}


def _builder(data):
    kind = data.get("type")
    if kind == "CIMClassBreaksRenderer" and data.get("classBreakType") == "UnclassedColor":
        return _unclassed
    if kind == "CIMUniqueValueRenderer" and (data.get("authoringInfo") or {}).get("type") == "CIMBivariateRendererAuthoringInfo":
        return _bivariate
    return _BUILDERS.get(kind)


def supports(data):
    return _builder(data) is not None


def build(data, layer, notes):
    """``(renderizador, configuración del panel, diagrama o None)``."""
    return _builder(data)(data, layer, notes)


def _outside(data, layer, notes):
    """``useDefaultSymbol``: ``(símbolo, etiqueta)`` de los valores fuera de rango, o ``None``."""
    if not data.get("useDefaultSymbol"):
        return None
    symbol = _symbol(data.get("defaultSymbol"), notes)
    if symbol is None or not renderers.is_compatible(symbol, layer):
        notes.append(tr("símbolo de los valores fuera de rango omitido: no corresponde a la geometría de la capa"))
        return None
    return symbol, data.get("defaultLabel") or renderers.OUT_OF_RANGE_LABEL


def _numeric(data, layer, notes, label):
    """``(fuente, es_expresión, normalización)`` de un renderizador con ``field`` o ``valueExpressionInfo``."""
    from .visual_variables import _normalization, _source

    if (data.get("valueExpressionInfo") or {}).get("expression"):
        source, is_expression = _source(data, layer, notes, label)
    else:
        source, is_expression = data.get("field"), False
        _check(layer, [source] if source else [])
    return source, is_expression, _normalization(data, layer, notes, label)


def _expression_fields(data, layer, notes, label):
    """Campos (o expresiones) de densidad de puntos y gráficos, con la etiqueta de ``fieldLabels``."""
    from .visual_variables import _source

    infos = [info for info in data.get("valueExpressionInfos") or [] if (info or {}).get("expression")]
    items = []
    for info in infos:
        source, is_expression = _source({"valueExpressionInfo": info}, layer, notes, label)
        items.append({"field": source, "is_expression": is_expression})
        if info.get("title") and info["title"] != "Custom":
            items[-1]["label"] = info["title"]
    if not infos:
        names = [name for name in data.get("fieldNames") or [] if name]
        _check(layer, names)
        items = [{"field": name, "is_expression": False} for name in names]
    for item, text in zip(items, data.get("fieldLabels") or []):
        if text and text != item["field"]:
            item["label"] = text
    return items


def _symbol(reference, notes):
    return cim.convert_symbol(reference, notes) if (reference or {}).get("symbol") or (reference or {}).get("symbolLayers") else None


def _require_kind(layer, allowed, what):
    from ..compat import geometry_kind

    kind = geometry_kind(layer)
    if kind not in allowed:
        raise ValueError(tr("{what} de ArcGIS no se puede aplicar a la geometría de esta capa.").format(what=what))
    return kind


def _check(layer, names):
    from .arcgis_import import _check_fields

    if not names:
        raise ValueError(tr("La capa de ArcGIS no indica los campos (o usa expresiones Arcade, que no se pueden importar)."))
    _check_fields(layer, names)


def _proportional(data, layer, notes):
    kind = _require_kind(layer, ("point", "line", "polygon"), tr("Los símbolos proporcionales"))
    source, is_expression, normalization = _numeric(data, layer, notes, tr("símbolos proporcionales"))
    low, high = float(data.get("minDataValue") or 0), float(data.get("maxDataValue") or 0)
    real_unit = _real_unit(data.get("unitSymbolization"), kind, notes)
    if real_unit is None and _own_size(data) is None and (low <= 0 or high < low):
        raise ValueError(tr("Los símbolos proporcionales de ArcGIS necesitan un mínimo de datos mayor que cero."))
    template = _symbol(data.get("minSymbol"), notes)
    if template is None:
        raise ValueError(tr("Los símbolos proporcionales de ArcGIS no tienen símbolo mínimo."))
    background = _symbol(data.get("backgroundSymbol"), notes) if kind == "polygon" else None
    if (kind == "line") != hasattr(template, "width") or not hasattr(template, "width" if kind == "line" else "size"):
        raise ValueError(tr("El símbolo proporcional de ArcGIS no corresponde a la geometría de esta capa."))
    base = template.width() if kind == "line" else template.size()
    # ArcGIS: el símbolo mínimo corresponde al valor mínimo y el resto crece sin tope ("Sin tamaño máximo" del panel).
    if kind == "line":
        scale = variation.SCALE_LINEAR  # el ancho de una línea crece con el valor
    else:
        scale = variation.SCALE_FLANNERY if data.get("flanneryCompensation") else variation.SCALE_AREA
    variable = _own_size(data) if real_unit is None else None
    if high <= low:
        high = low + 1.0  # un solo valor (o unidades reales, donde el rango no interviene en el tamaño)
    unbounded, maximum, size_low = True, base, low
    if variable is not None:
        low, high, base, maximum, scale, unbounded = variable
        size_low = low
    elif real_unit is None:
        maximum = advanced.unbounded_max_size(low, high, base, scale)
        if maximum > advanced.MAX_SYMBOL_SIZE:
            # Misma curva desde cero; solo se recorta el extremo.
            notes.append(tr("tamaño máximo de {maximum:.0f} pt recortado a 500").format(maximum=maximum))
            unbounded, maximum, base, size_low = False, advanced.MAX_SYMBOL_SIZE, 0.0, 0.0
    outside = _outside(data, layer, notes)
    legend_count = min(10, int(data.get("legendSymbolCount") or 0))
    renderer = advanced.build_proportional(
        kind, template, value_expression(source, is_expression, *normalization), size_low, high, base, None if unbounded else maximum, scale,
        background or (renderers.default_background() if kind == "polygon" else None),
        advanced.legend_values(size_low, high, legend_count), real_unit, outside,
    )
    config = {"renderer": "proportional_symbols", "source": source, "is_expression": is_expression, "normalization": normalization,
              "data_min": size_low, "data_max": high, "min_size": base, "max_size": maximum, "scale": scale, "unbounded": unbounded,
              "legend_count": legend_count, "unit": real_unit[0] if real_unit else None, "representation": real_unit[1] if real_unit else None}
    if real_unit is None:  # el tamaño ya es la simbología primaria
        data["visualVariables"] = [v for v in data.get("visualVariables") or [] if v.get("type") != "CIMSizeVisualVariable"]
    return renderer, config, None


def _own_size(data):
    """Tamaños de la variable visual del proporcional: ``(dato mín., dato máx., tamaño mín., tamaño máx., escala, ¿sin tope?)``.

    Desde ArcGIS Pro 3 el tamaño mínimo y el máximo están ahí y no en ``minSymbol``. Entre los dos crece en línea recta,
    o por los tramos que traiga. ``None`` si no hay variable (archivos anteriores).
    """
    from .visual_variables import size_scale

    variable = next((v for v in data.get("visualVariables") or [] if v.get("type") == "CIMSizeVisualVariable"), None)
    if variable is None or variable.get("maxValue") is None or float(variable["maxValue"]) <= float(variable.get("minValue") or 0):
        return None
    smallest, biggest = float(variable.get("minSize") or 0), float(variable.get("maxSize") or 0)
    if not 0 < smallest <= biggest <= advanced.MAX_SYMBOL_SIZE:
        return None
    growing = size_scale(variable, from_zero=True)
    scale = growing or size_scale(variable) or variation.SCALE_LINEAR
    return float(variable.get("minValue") or 0), float(variable["maxValue"]), smallest, biggest, scale, growing is not None


def _real_unit(info, kind, notes):
    """``CIMUnitSymbolization`` → ``(unidad, representación)`` del panel, o ``None`` si el dato no es una medida."""
    if not info or not info.get("valueUnit"):
        return None
    code = int((info["valueUnit"] or {}).get("uwkid") or 0)
    unit = LINEAR_UNITS.get(code)
    allowed = advanced.REPRESENTATIONS["line" if kind == "line" else "point"]
    representation = info.get("valueRepresentation") or next(iter(allowed))
    if unit is None or representation not in allowed:
        notes.append(tr("unidad de los símbolos proporcionales sin equivalente: se usan los tamaños en puntos"))
        return None
    if code == 9003:
        notes.append(tr("pies de EE. UU. tratados como pies internacionales"))
    if representation == advanced.AREA and info.get("symbolShape") == "Square":
        notes.append(tr("símbolo cuadrado por área: el lado se calcula como si fuera un círculo"))
    return unit, representation


def _unclassed(data, layer, notes):
    """Colores sin clasificar: ``CIMClassBreaksRenderer`` con ``UnclassedColor`` y la rampa en una variable visual de color."""
    from .visual_variables import _color

    kind = _require_kind(layer, ("point", "line", "polygon"), tr("Los colores sin clasificar"))
    variable = next((v for v in data.get("visualVariables") or [] if v.get("type") == "CIMColorVisualVariable"), None)
    if variable is None:
        raise ValueError(tr("Los colores sin clasificar de ArcGIS no indican la rampa (falta la variable visual de color)."))
    color = _color(variable, layer, kind, notes)
    data["visualVariables"] = [v for v in data["visualVariables"] if v is not variable]  # ya es la simbología primaria
    breaks = data.get("breaks") or []
    template = _symbol(breaks[0].get("symbol"), notes) if breaks else None
    if template is None or not renderers.is_compatible(template, layer):
        template = renderers.default_symbol(layer)
        notes.append(tr("plantilla de los colores sin clasificar no legible: se usa el símbolo predeterminado"))
    target = color["target"] if kind == "polygon" else FILL
    expression = value_expression(color["source"], color["is_expression"], *color["normalization"])
    renderer = advanced.build_unclassed(template, expression, color["data_min"], color["data_max"], ramps.ramp_from_config(color["ramp"]),
                                        kind=kind, target=target, outside=_outside(data, layer, notes))
    config = {key: color[key] for key in ("source", "is_expression", "normalization", "data_min", "data_max", "ramp")}
    config.update(renderer="unclassed_colors", legend_stops=5, decimals=2, target=target)
    return renderer, config, None


def _bivariate_cells(classes, count):
    """``{(índice campo 1, índice campo 2): clase}`` a partir de los valores de las clases, o ``None`` si no se entienden.

    La especificación del CIM no dice cómo se escriben esos valores: se aceptan pares de letras (``HL`` = alto en el
    campo 1 y bajo en el campo 2, como en ``BivariateGridLegendOrientationType``) o pares de números.
    """
    texts = []
    for item in classes:
        values = [str(v) for value in item.get("values") or [] for v in value.get("fieldValues") or []]
        texts.append(" ".join(values).strip())
    levels = BIVARIATE_LEVELS.get(count, "")
    if levels and all(re.fullmatch(f"[{levels}]{{2}}", text) for text in texts):
        keys = [(levels.index(text[0]), levels.index(text[1])) for text in texts]
    elif all(re.fullmatch(r"\d+\D+\d+", text) for text in texts):
        pairs = [tuple(int(n) for n in re.findall(r"\d+", text)) for text in texts]
        first = min((min(pair) for pair in pairs), default=0)
        keys = [(x - first, y - first) for x, y in pairs]
    else:
        return None
    if set(keys) != {(x, y) for x in range(count) for y in range(count)} or len(keys) != count * count:
        return None
    return dict(zip(keys, classes))


def _bivariate(data, layer, notes):
    """Bivariado: ``CIMUniqueValueRenderer`` con los cortes de los dos campos en ``authoringInfo``."""
    _require_kind(layer, ("point", "line", "polygon"), tr("Los colores bivariantes"))
    info = data["authoringInfo"]
    count = {"TwoByTwo": 2, "ThreeByThree": 3, "FourByFour": 4}.get(info.get("gridSize"), 3)
    field_infos = info.get("fieldInfos") or []
    if len(field_infos) != 2:
        raise ValueError(tr("Los colores bivariantes de ArcGIS no indican los dos campos."))
    axes = []
    for number, field_info in enumerate(field_infos, start=1):
        source, is_expression, normalization = _numeric(field_info, layer, notes, tr("campo {number}").format(number=number))
        breaks = [float(value) for value in field_info.get("upperBounds") or []]
        if len(breaks) != count:
            raise ValueError(tr("Los colores bivariantes de ArcGIS traen {breaks} cortes en el campo {number}; se esperaban {count}.").format(breaks=len(breaks), number=number, count=count))
        axes.append({"source": source, "is_expression": is_expression, "normalization": normalization,
                     "breaks": breaks, "label": field_info.get("defaultLabel") or ""})
    classes = [item for group in data.get("groups") or [] for item in group.get("classes") or []]
    cells = _bivariate_cells(classes, count)
    colors = {}
    template = _symbol(info.get("templateSymbol"), notes)
    if cells is None:
        notes.append(tr("colores bivariantes: no se reconoció qué clase es cada celda; se usa el esquema turquesa / magenta, revísalo"))
    else:
        for key, item in cells.items():
            symbol = _symbol(item.get("symbol"), notes)
            if symbol is not None:
                colors[key] = symbol.color().name()
                template = template or symbol
    if template is None or not renderers.is_compatible(template, layer):
        template = renderers.default_symbol(layer)
    scheme = next(iter(advanced.BIVARIATE_SCHEMES))
    x, y = axes
    names = [axis["label"] or axis["source"] for axis in axes]
    renderer = advanced.build_bivariate(
        template, value_expression(x["source"], x["is_expression"], *x["normalization"]), x["breaks"],
        value_expression(y["source"], y["is_expression"], *y["normalization"]), y["breaks"], scheme, *names,
        colors=colors, outside=_outside(data, layer, notes),
    )
    keys = ("source", "is_expression", "normalization")
    config = {"renderer": "bivariate_colors", "x": {k: x[k] for k in keys}, "y": {k: y[k] for k in keys}, "classes": count,
              "method": "manual", "scheme": scheme, "colors": {f"{i}-{j}": color for (i, j), color in colors.items()},
              "x_label": x["label"], "y_label": y["label"], "x_breaks": x["breaks"], "y_breaks": y["breaks"]}
    return renderer, config, None


def _dot_colors(data, count, notes):
    """Color de cada campo: las capas de marcador del símbolo de puntos, de arriba abajo; si no, la rampa."""
    colors = []
    symbol = (data.get("dotDensitySymbol") or {}).get("symbol") or {}
    for layer_json in symbol.get("symbolLayers") or []:
        if "Marker" in str(layer_json.get("type")):
            color = _marker_color(layer_json, notes)
            if color is not None:
                colors.append(color)
    if len(colors) >= count:
        return colors[:count]
    ramp = cim_ramps.ramp_from_cim(data.get("colorRamp"), notes)
    if ramp is not None:
        return [c.name() for c in renderers.ramp_colors(ramp, count)]
    return [DEFAULT_COLORS[i % len(DEFAULT_COLORS)] for i in range(count)]


def _marker_color(layer_json, notes):
    for graphic in layer_json.get("markerGraphics") or []:
        for inner in (graphic.get("symbol") or {}).get("symbolLayers") or []:
            if inner.get("type") == "CIMSolidFill" and inner.get("color"):
                return cim.cim_color(inner["color"], notes).name()
    return None


def _dot_density(data, layer, notes):
    _require_kind(layer, ("polygon",), tr("La densidad de puntos"))
    fields = _expression_fields(data, layer, notes, tr("densidad de puntos"))
    dot_value, dot_size = float(data.get("dotValue") or 0), float(data.get("dotSize") or 2)
    options = {"dot_name": data.get("symbolLabel") or tr("punto"), "unit": data.get("unitLabel") or "",
               "seed": max(1, min(999999, int(data.get("randomSeed") or 1000))), "density": advanced.DENSITY_FIXED, "reference_scale": 0}
    if data.get("maintainDensity"):
        if float(data.get("referenceScale") or 0) > 0:
            options.update(density=advanced.DENSITY_SIZE, reference_scale=float(data["referenceScale"]))
            notes.append(tr("mantener densidad: el archivo no dice si cambia el tamaño o el valor del punto; se cambia el tamaño"))
        else:
            notes.append(tr("mantener densidad omitido: el archivo no trae la escala de referencia"))
    if data.get("useMasking"):
        name = re.split(r"[/\\\\=]", str(data.get("maskingLayer") or ""))[-1].rsplit(".", 1)[0]
        notes.append(tr("máscara de la densidad de puntos: elige la capa «{v}» en el panel").format(v=name or tr('de máscara')))
    for item, color in zip(fields, _dot_colors(data, len(fields), notes)):
        item["color"] = color
    # excludeDotsFromMaskedArea: fuera de la máscara; si no, se supone que los puntos van solo dentro.
    mask_mode = advanced.MASK_INSIDE if data.get("excludeDotsFromMaskedArea") is False else advanced.MASK_OUTSIDE
    background = None
    symbol = (data.get("dotDensitySymbol") or {}).get("symbol") or {}
    base_layers = [item for item in symbol.get("symbolLayers") or [] if "Marker" not in str(item.get("type"))]
    if base_layers:
        background = cim.convert_symbol({"type": "CIMPolygonSymbol", "symbolLayers": base_layers}, notes)
    size_mm = round(dot_size * POINT_TO_MM, 2)  # el panel trabaja en milímetros
    renderer = advanced.build_dot_density(fields, dot_value, size_mm, background or renderers.default_background(), **options)
    return renderer, {"renderer": "dot_density", "fields": fields, "dot_value": dot_value, "dot_size": size_mm, "mask_mode": mask_mode, **options}, None


def _heat_map(data, layer, notes):
    _require_kind(layer, ("point",), tr("El mapa de calor"))
    ramp = cim_ramps.ramp_from_cim(data.get("colorScheme"), notes)
    if ramp is None:
        raise ValueError(tr("El mapa de calor de ArcGIS no tiene un esquema de color que se pueda leer."))
    field = data.get("field")
    weight = None
    if field:
        _check(layer, [field])
        weight = quote_field(field)
    radius = float(data.get("searchRadius") or data.get("radius") or 25) * POINT_TO_MM
    scale = float(data.get("referenceScale") or 0)
    labels = [data.get("minLabel") or "", data.get("maxLabel") or ""]
    notes.append(tr("intensidad máxima del mapa de calor calculada por QGIS (la escala de densidad es distinta)"))
    renderer = advanced.build_heatmap(ramp, radius, weight, reference_scale=scale, labels=labels)
    return renderer, {"renderer": "heatmap", "reference_scale": scale, "labels": labels}, None


def _charts(data, layer, notes):
    _require_kind(layer, ("point", "line", "polygon"), tr("Los gráficos"))
    chart = (data.get("chartSymbol") or {}).get("symbol") or {}
    marker = next((m for m in chart.get("symbolLayers") or [] if m.get("type") in CHART_MARKERS), None)
    if marker is None:
        raise ValueError(tr("El tipo de gráfico de ArcGIS no tiene equivalente en QGIS."))
    chart_type = CHART_MARKERS[marker["type"]]
    fields, normalization = _chart_fields(data, layer, notes, chart_type != advanced.CHART_PIE)
    for item, color in zip(fields, _chart_colors(data, marker, len(fields), notes)):
        item["color"] = color
    size = float(marker.get("size") or 32) * POINT_TO_MM
    base = _symbol(data.get("baseSymbol"), notes)
    if base is None or not renderers.is_compatible(base, layer):
        base = renderers.default_symbol(layer)
    max_value = None
    if chart_type == advanced.CHART_BAR:
        max_value = float(data.get("maxValue") or 0) or None
    style = _chart_style(marker, chart_type, notes)
    scaling, config = _pie_size(data.get("proportionalPieSizeOptions"), fields, layer, notes) if chart_type == advanced.CHART_PIE else ({}, {})
    style["flannery"] = config.pop("flannery", False)
    style["normalization"] = normalization
    style["size_legend"] = bool(data.get("showSizeLegend"))
    style["legend_title"] = data.get("sizeLegendHeading") or ""
    for key, name in (("legend_outline", "sizeLegendOutlineColor"), ("legend_leader", "sizeLegendLeaderlineColor")):
        if data.get(name):
            style[key] = cim.cim_color(data[name], notes).name()
    renderer = renderers.build_single_symbol(base)
    diagram = advanced.build_diagram_renderer(chart_type, fields, size=size, max_value=max_value, **scaling, **style)
    config = {"renderer": "charts", "chart_type": chart_type, "fields": fields, "scaled": False, "size": size,
              "avoid_overlap": bool(data.get("preventChartOverlap")), **style, **config}
    return renderer, config, diagram


_DIVISION = re.compile(r"\s*IIf\((?P<zero>.+?) == 0, null, (?P<top>.+) / (?P<bottom>.+)\)\s*|\s*(?P<top2>[^/]+?)\s*/\s*(?P<bottom2>[^/]+?)\s*")
_ONE_FIELD = re.compile(r"\$feature\.\w+|\$feature\[[^\]]+\]")


def _chart_fields(data, layer, notes, normalized):
    """``(campos, normalización)``: si todos los valores se dividen por el mismo campo, ese campo es la normalización."""
    infos = [info for info in data.get("valueExpressionInfos") or [] if (info or {}).get("expression")]
    parts = [_DIVISION.fullmatch(info["expression"]) for info in infos] if normalized else []
    divisors = {part.group("bottom") or part.group("bottom2") for part in parts if part}
    if parts and all(parts) and len(divisors) == 1:
        divisor = divisors.pop()
        if _ONE_FIELD.fullmatch(divisor) and all(part.group("zero") in (None, divisor) for part in parts):
            from .visual_variables import _source

            plain = [{**info, "expression": re.sub(r"^\((.*)\)$", r"\1", part.group("top") or part.group("top2"))} for info, part in zip(infos, parts)]
            field, _ = _source({"valueExpressionInfo": {"expression": divisor}}, layer, notes, tr("gráficos"))
            return _expression_fields({**data, "valueExpressionInfos": plain}, layer, notes, tr("gráficos")), [NORMALIZE_FIELD, field]
    return _expression_fields(data, layer, notes, tr("gráficos")), [NORMALIZE_NONE, None]


def _chart_style(marker, chart_type, notes):
    """Contorno, sentido y barras del marcador de gráfico (medidas de ArcGIS en puntos)."""
    style = {"outline": "#ffffff", "outline_width": 0.2, "clockwise": False, "horizontal": False, "bar_width": 0.0,
             "spacing": 0.0, "show_axis": False}
    if chart_type == advanced.CHART_BAR:
        # Las barras de ArcGIS no tienen un contorno propio (va en el símbolo de cada parte).
        style["horizontal"] = not marker.get("verticalBars", True)
        style["show_axis"] = bool(marker.get("showAxes"))
        style["spacing"] = round(float(marker.get("spacing") or 0) * POINT_TO_MM, 2)
    else:
        if chart_type == advanced.CHART_STACKED:
            style["horizontal"] = not marker.get("verticalBar", True)
        else:
            style["clockwise"] = bool(marker.get("clockwise"))
        if marker.get("showOutline") is False:
            style["outline_width"] = 0.0
        elif marker.get("outlineSymbol"):
            outline = _symbol(marker["outlineSymbol"], notes)
            if outline is not None and hasattr(outline, "width"):
                style["outline"] = outline.color().name()
                style["outline_width"] = round(outline.width() * POINT_TO_MM, 2)
    if marker.get("width"):
        style["bar_width"] = round(float(marker["width"]) * POINT_TO_MM, 2)
    if chart_type == advanced.CHART_PIE:
        for active, prefix, symbol_key, label_key, label in (
            ("aggregateSmallSlices", "threshold", "aggregateSliceSymbol", "aggregateSliceLabel", advanced.OTHER_SLICES_LABEL),
            ("showInvalidValues", "invalid", "invalidValuesSymbol", "invalidValuesLabel", advanced.INVALID_PIE_LABEL),
        ):
            if not marker.get(active):
                continue
            if active == "aggregateSmallSlices":
                style["slice_threshold"] = float(marker.get("sliceAggregationThreshold") or 0)
            else:
                style["show_invalid"] = True
            style[f"{prefix}_label"] = marker.get(label_key) or label
            symbol = _symbol(marker[symbol_key], notes) if marker.get(symbol_key) else None
            if symbol is not None:
                style[f"{prefix}_color"] = symbol.color().name()
    return style


def _pie_size(options, fields, layer, notes):
    """``CIMProportionalPieSizeOptions`` → ``(argumentos del diagrama, configuración del panel)``."""
    from .visual_variables import _source

    if not options:
        return {}, {}
    minimum, low = float(options.get("minimumSize") or 0) * POINT_TO_MM, float(options.get("minimumValue") or 0)
    if minimum <= 0 or low <= 0:
        notes.append(tr("tamaño de los gráficos según un valor: faltan el tamaño o el valor mínimo; se importan de tamaño fijo"))
        return {}, {}
    field, is_expression = None, False
    info = options.get("proportionalExpressionInfo")
    if not options.get("proportionalBySum"):
        if (info or {}).get("expression"):
            field, is_expression = _source({"valueExpressionInfo": info}, layer, notes, tr("tamaño de los gráficos"))
        elif options.get("proportionalFieldName"):
            field = options["proportionalFieldName"]
            _check(layer, [field])
    from . import data as layer_data

    expression = value_expression(field, is_expression) if field else advanced.sum_expression(fields)
    # El máximo es opcional: sin él, el pastel crece sin tope hasta el mayor valor de los datos.
    maximum = float(options.get("maximumSize") or 0) * POINT_TO_MM or None
    high = options.get("maximumValue")
    if maximum is None or not high:
        high = max(layer_data.numeric_values(layer, expression), default=low)
    high = float(high) if float(high) > low else low * 1.0001
    flannery = bool(options.get("flanneryCompensation"))
    scaling = {"scaled": True, "size_expression": expression, "min_size": minimum, "max_size": maximum, "min_total": low, "max_total": high}
    config = {"scaled": True, "size_field": field, "size_is_expression": is_expression, "size_range": [low, high], "min_size": minimum,
              "unbounded": maximum is None, "flannery": flannery}
    if maximum is not None:
        config["max_size"] = maximum
    return scaling, config


def _chart_colors(data, marker, count, notes):
    colors = []
    for part in marker.get("parts") or []:  # una parte por campo, en el mismo orden
        holder = part.get("polygonSymbol") or {}
        layers = (holder.get("symbol") or holder).get("symbolLayers") or []
        fill = next((item for item in layers if item.get("type") == "CIMSolidFill"), None)
        colors.append(cim.cim_color(fill.get("color"), notes).name() if fill and fill.get("color") else "#808080")
    if len(colors) >= count:
        return colors[:count]
    ramp = cim_ramps.ramp_from_cim(data.get("colorRamp"), notes)
    if ramp is not None:
        return [QColor(c).name() for c in renderers.ramp_colors(ramp, count)]
    return [DEFAULT_COLORS[i % len(DEFAULT_COLORS)] for i in range(count)]


_BUILDERS = {
    "CIMProportionalRenderer": _proportional,
    "CIMDotDensityRenderer": _dot_density,
    "CIMHeatMapRenderer": _heat_map,
    "CIMChartRenderer": _charts,
}
