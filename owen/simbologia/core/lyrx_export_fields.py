"""Densidad de puntos, gráficos y diccionario → renderizadores del CIM. Es el inverso de :mod:`lyrx_vector`."""

import json

from qgis.core import QgsRuleBasedRenderer

from . import advanced, class_details, data, dictionary, renderers, scale_sizes
from .cim_export import color_to_cim, symbol_to_cim
from .expressions import NULL_LABEL, value_expression
from .lyrx_vector import POINT_TO_MM
from ..compat import is_null, python_value
from ..i18n import tr

MAX_UNIQUE_FIELDS = 3  # los que admiten los valores únicos de ArcGIS Pro


def _points(millimeters):
    return round(float(millimeters) / POINT_TO_MM, 6)


def _fields(items, exporter, info):
    """``fieldNames`` o, si alguno es una expresión, ``valueExpressionInfos``; con sus etiquetas."""
    result = {"fieldLabels": [advanced.item_label(item) for item in items]}
    if any(item.get("is_expression") for item in items):
        result["valueExpressionInfos"] = [info(item["field"], bool(item.get("is_expression")), exporter.layer) for item in items]
    else:
        result["fieldNames"] = [item["field"] for item in items]
    return result


def dot_density(renderer, exporter, info):
    config, notes = exporter.config, exporter.notes
    if not isinstance(renderer, QgsRuleBasedRenderer) or not config.get("fields"):
        raise ValueError(tr("No se encontró la configuración de la densidad de puntos."))
    root = renderer.rootRule()  # se guarda: sus reglas dependen de él
    background = root.children()[0].symbol().clone()
    scale_sizes.clear_symbol(class_details.with_filter(background, ""))
    symbol = symbol_to_cim(background, notes)
    size = _points(config["dot_size"])
    ring = [[-0.5, 0], {"b": [[0, 0.5], [-0.5, 0.276], [-0.276, 0.5]]}, {"b": [[0.5, 0], [0.276, 0.5], [0.5, 0.276]]},
            {"b": [[0, -0.5], [0.5, -0.276], [0.276, -0.5]]}, {"b": [[-0.5, 0], [-0.276, -0.5], [-0.5, -0.276]]}]
    dots = [{
        "type": "CIMVectorMarker", "enable": True, "size": size, "frame": {"xmin": -0.5, "ymin": -0.5, "xmax": 0.5, "ymax": 0.5},
        "markerPlacement": {"type": "CIMMarkerPlacementInsidePolygon", "gridType": "RandomFixedQuantity", "stepX": 5, "stepY": 5, "clipping": "RemoveIfCenterOutsideBoundary"},
        "markerGraphics": [{"type": "CIMMarkerGraphic", "geometry": {"curveRings": [ring]},
                            "symbol": {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "enable": True, "color": color_to_cim(item["color"])}]}}],
    } for item in config["fields"]]
    symbol["symbolLayers"] = dots + symbol["symbolLayers"]
    result = {
        "type": "CIMDotDensityRenderer", **_fields(config["fields"], exporter, info), "dotDensitySymbol": {"type": "CIMSymbolReference", "symbol": symbol},
        "dotSize": size, "dotValue": float(config["dot_value"]), "randomSeed": int(config.get("seed") or 1000), "symbolLabel": config.get("dot_name") or "",
        "unitLabel": config.get("unit") or "", "maintainDensity": False, "useMasking": False,
    }
    density = config.get("density") or advanced.DENSITY_FIXED
    if density != advanced.DENSITY_FIXED:
        result.update(maintainDensity=True, referenceScale=float(config["reference_scale"]))
        if density != advanced.DENSITY_SIZE:
            notes.append(tr("mantener densidad cambiando el valor del punto: el archivo no guarda ese detalle; ArcGIS decide cómo la mantiene"))
    if config.get("mask"):
        notes.append(tr("máscara de la densidad de puntos omitida: elígela en ArcGIS Pro"))
    return result


def _fill(color):
    return {"type": "CIMPolygonSymbol", "symbolLayers": [{"type": "CIMSolidFill", "enable": True, "color": color_to_cim(color)}]}


def charts(renderer, exporter, info):
    config, notes = exporter.config, exporter.notes
    kind, fields = config["chart_type"], config["fields"]
    if not fields:
        raise ValueError(tr("El gráfico no tiene campos."))
    outline = float(config.get("outline_width", 0.2))
    marker = {
        "enable": True, "size": _points(config["size"]),
        "parts": [{"type": "CIMChartPart", "value": 1.0, "polygonSymbol": _fill(item["color"])} for item in fields], "display3D": False,
    }
    if config.get("bar_width") and kind != advanced.CHART_PIE:
        marker["width"] = _points(config["bar_width"])
    if kind == advanced.CHART_BAR:
        marker.update(type="CIMBarChartMarker", verticalBars=not config.get("horizontal"), showAxes=bool(config.get("show_axis")),
                      spacing=_points(config.get("spacing") or 0))
    else:
        marker["showOutline"] = outline > 0
        if outline > 0:
            marker["outlineSymbol"] = {"type": "CIMLineSymbol", "symbolLayers": [
                {"type": "CIMSolidStroke", "enable": True, "width": _points(outline), "color": color_to_cim(config.get("outline") or "#ffffff")}]}
        if kind == advanced.CHART_PIE:
            marker.update(type="CIMPieChartMarker", clockwise=bool(config.get("clockwise")))
            if config.get("slice_threshold") is not None:
                marker.update(aggregateSmallSlices=True, sliceAggregationThreshold=float(config["slice_threshold"]),
                              aggregateSliceSymbol=_fill(config.get("threshold_color") or advanced.OTHER_SLICES_COLOR),
                              aggregateSliceLabel=config.get("threshold_label") or advanced.OTHER_SLICES_LABEL)
            if config.get("show_invalid"):
                marker.update(showInvalidValues=True, invalidValuesSymbol=_fill(config.get("invalid_color") or advanced.INVALID_PIE_COLOR),
                              invalidValuesLabel=config.get("invalid_label") or advanced.INVALID_PIE_LABEL)
        else:
            marker.update(type="CIMStackedBarChartMarker", verticalBar=not config.get("horizontal"), fixedLength=not config.get("scaled"))
    symbol, _, _ = class_details.read(renderer.symbol(), "")
    names = _fields(fields, exporter, info)
    divisor = (config.get("normalization") or (None, None))[1]
    if divisor:  # CIMChartRenderer no tiene claves de normalización: se escribe la división, y vacío donde el divisor es 0
        bottom = info(divisor, False, exporter.layer)["expression"]
        names.pop("fieldNames", None)
        names["valueExpressionInfos"] = []
        for item in fields:
            top = info(item["field"], bool(item.get("is_expression")), exporter.layer)
            text = f"({top['expression']})" if item.get("is_expression") else top["expression"]
            names["valueExpressionInfos"].append({**top, "expression": f"IIf({bottom} == 0, null, {text} / {bottom})"})
        fields = advanced.normalized_items(fields, config["normalization"])
    outline_color, leader_color = (color_to_cim(config.get(key) or advanced.LEGEND_COLOR) for key in ("legend_outline", "legend_leader"))
    totals = [float(sum(data.numeric_values(exporter.layer, value_expression(i["field"], bool(i.get("is_expression")))))) for i in fields]
    result = {
        "type": "CIMChartRenderer", **names, "fieldTotals": totals, "drawChartSymbolsAboveAllLayers": False,
        "showSizeLegend": bool(config.get("size_legend")) and (kind == advanced.CHART_BAR or bool(config.get("scaled"))),
        "sizeLegendOutlineColor": outline_color, "sizeLegendLeaderlineColor": leader_color, "baseSymbol": exporter.reference(symbol),
        "chartSymbol": {"type": "CIMSymbolReference", "symbol": {"type": "CIMPointSymbol", "symbolLayers": [marker]}},
        "preventChartOverlap": bool(config.get("avoid_overlap")),
    }
    if config.get("legend_title"):
        result["sizeLegendHeading"] = config["legend_title"]
    diagram = exporter.layer.diagramRenderer()
    if kind == advanced.CHART_BAR and hasattr(diagram, "upperValue"):
        result["maxValue"] = float(diagram.upperValue())
        marker["size"] = _points(diagram.upperSize().height())
    elif config.get("scaled"):
        if kind == advanced.CHART_PIE:
            result["proportionalPieSizeOptions"] = _pie_size(config, exporter, info, diagram)
        else:
            notes.append(tr("tamaño de las barras apiladas según un valor omitido: en ArcGIS solo los pasteles lo admiten"))
    if config.get("start_angle"):
        notes.append(tr("ángulo inicial de los gráficos omitido"))
    return result


def _pie_size(config, exporter, info, diagram):
    limits = config.get("size_range")
    if not limits:
        source = value_expression(config["size_field"], bool(config.get("size_is_expression"))) if config.get("size_field") else advanced.sum_expression(config["fields"])
        values = [v for v in data.numeric_values(exporter.layer, source) if v > 0]
        limits = [min(values), max(values)] if values else None
    if not limits or float(limits[0]) <= 0:
        raise ValueError(tr("Para exportar pasteles de tamaño proporcional, el valor mínimo debe ser mayor que cero."))
    result = {"type": "CIMProportionalPieSizeOptions", "minimumSize": _points(config["min_size"]), "minimumValue": float(limits[0]),
              "flanneryCompensation": bool(config.get("flannery")), "proportionalBySum": not config.get("size_field")}
    if config.get("size_field"):
        if config.get("size_is_expression"):
            result["proportionalExpressionInfo"] = info(config["size_field"], True, exporter.layer)
        else:
            result["proportionalFieldName"] = config["size_field"]
    if not config.get("unbounded"):
        result.update(maximumSize=_points(config["max_size"]), maximumValue=float(limits[1]))
    return result


def dictionary_values(renderer, exporter, null):
    """Diccionario → valores únicos: el diccionario del plugin son símbolos sueltos, que en ArcGIS no existen como estilo."""
    config, layer, notes = exporter.config, exporter.layer, exporter.notes
    fields = [name for name in config.get("fields") or [] if name]
    if not 0 < len(fields) <= MAX_UNIQUE_FIELDS:
        raise ValueError(tr("El diccionario se exporta como valores únicos y ArcGIS admite hasta {MAX_UNIQUE_FIELDS} campos; esta "
                            "capa usa {fields}.").format(MAX_UNIQUE_FIELDS=MAX_UNIQUE_FIELDS, fields=len(fields)))
    glue = ";" if config.get("mode") == dictionary.OVERLAY else config.get("separator", "_")
    indexes = [layer.fields().indexFromName(name) for name in fields]
    combinations = {}
    for feature in layer.getFeatures():
        values = [None if is_null(feature[i]) else python_value(feature[i]) for i in indexes]
        key = glue.join("" if value is None else str(value) for value in values)
        combinations.setdefault(key, {})[tuple(NULL_LABEL if v is None else str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)
                                               for v in values)] = None
    result = {"type": "CIMUniqueValueRenderer", "fields": fields, "defaultLabel": renderers.OTHER_VALUES_LABEL, "useDefaultSymbol": False}
    classes = []
    categories = renderer.categories()
    for category in categories:
        symbol = dictionary.unscaled(category.symbol())
        value = category.value()
        if is_null(value) or value == "":
            result.update(exporter.default(symbol, category.label()))
        elif value in combinations:
            classes.append({"type": "CIMUniqueValueClass", "editable": True, "visible": category.renderState(), **exporter.class_item(symbol, category.label()),
                            "values": [{"type": "CIMUniqueValue", "fieldValues": [null if v == NULL_LABEL else v for v in combination]}
                                       for combination in combinations[value]]})
    if not classes:
        raise ValueError(tr("Ninguna clave del diccionario aparece en los datos de la capa."))
    result["groups"] = [{"type": "CIMUniqueValueGroup", "heading": fields[0], "classes": classes}]
    notes.append(tr("diccionario exportado como valores únicos, con los símbolos de las claves que hay en los datos"))
    if config.get("scaling"):
        notes.append(tr("escala por expresión del diccionario omitida"))
    return result


#: Letras con que ArcGIS nombra las clases de cada campo, de menor a mayor. No se conoce el código de la cuadrícula de 4 × 4.
BIVARIATE_CODES = {2: ("L", "H"), 3: ("L", "M", "H"), 4: ("1", "2", "3", "4")}
BIVARIATE_GRIDS = {2: "TwoByTwo", 3: "ThreeByThree", 4: "FourByFour"}

_BIVARIATE_ARCADE = """var value1 = %s;
var value2 = %s;
if (IsEmpty(value1) || IsEmpty(value2)) {
  return null;
}
var codes = %s;
function classCode(value, breaks) {
  for (var i in breaks) {
    if (value <= breaks[i]) { return codes[i]; }
  }
  return codes[Count(codes) - 1];
}
return classCode(value1, %s) + "%s" + classCode(value2, %s);"""


def bivariate(renderer, exporter, numeric_source, to_arcade):
    """Colores bivariantes → valores únicos con ``CIMBivariateRendererAuthoringInfo``.

    La forma (códigos ``HL``, orden de los colores, expresión que clasifica) es la de los archivos que trae ArcGIS Pro.
    """
    config, layer = exporter.config, exporter.layer
    axes = [config.get("x") or {}, config.get("y") or {}]
    count = int(config.get("classes") or 0)
    if count not in BIVARIATE_CODES or not all(axis.get("source") for axis in axes):
        raise ValueError(tr("No se encontró la configuración de los colores bivariantes."))
    codes, glue = BIVARIATE_CODES[count], "-" if count == 4 else ""
    symbols, outside = {}, None
    for category in renderer.categories():
        parts = str(category.value()).split("-")
        if len(parts) == 2 and all(part.isdigit() for part in parts):
            symbols[int(parts[0]) - 1, int(parts[1]) - 1] = category
        else:
            outside = category
    if len(symbols) != count * count:
        raise ValueError(tr("Las clases de los colores bivariantes no forman una cuadrícula completa."))

    infos, values, limits = [], [], []
    for axis, name in zip(axes, ("x", "y")):
        breaks = [float(value) for value in config.get(f"{name}_breaks") or _axis_breaks(axis, config, layer)]
        if len(breaks) != count:
            raise ValueError(tr("Los cortes de los colores bivariantes no corresponden al número de clases."))
        arcade = to_arcade(axis["source"], bool(axis.get("is_expression")), layer)
        source = numeric_source(axis, layer)
        values.append(_normalized_arcade(arcade, source, layer, to_arcade))
        limits.append(json.dumps(breaks[:-1]))
        infos.append({"type": "CIMBivariateFieldInfo", **source, "classificationMethod": "Manual", "upperBounds": breaks,
                      "defaultLabel": config.get(f"{name}_label") or axis["source"]})
    classes = []
    for (x, y), category in sorted(symbols.items(), reverse=True):
        symbol, label, _ = class_details.read(category.symbol(), category.label())
        classes.append({
            "type": "CIMUniqueValueClass", "label": label, "patch": "Default", "visible": True, "symbol": exporter.reference(symbol, label),
            "values": [{"type": "CIMUniqueValue", "fieldValues": [codes[x] + glue + codes[y]]}],
        })
    result = {
        "type": "CIMUniqueValueRenderer", "useDefaultSymbol": False, "polygonSymbolColorTarget": "Fill",
        "fields": [axis["source"] for axis in axes if not axis.get("is_expression")],
        "valueExpressionInfo": {"type": "CIMExpressionInfo", "title": "Custom", "returnType": "String",
                                "expression": _BIVARIATE_ARCADE % (*values, json.dumps(codes), limits[0], glue, limits[1])},
        # Colores del campo 1 de alto a bajo y, dentro de cada uno, del campo 2 de bajo a alto.
        "colorRamp": {"type": "CIMFixedColorRamp", "arrangement": "Bivariate",
                      "colors": [color_to_cim(symbols[x, y].symbol().color()) for x in reversed(range(count)) for y in range(count)]},
        "groups": [{"type": "CIMUniqueValueGroup", "classes": classes}],
        "authoringInfo": {"type": "CIMBivariateRendererAuthoringInfo", "fieldInfos": infos, "gridSize": BIVARIATE_GRIDS[count],
                          "gridOrientation": "None", "gridLabelOption": "Sides", "templateSymbol": exporter.reference(symbols[0, 0].symbol())},
    }
    if outside is not None:
        result.update(exporter.default(outside.symbol(), outside.label()))
    return result


def _axis_breaks(axis, config, layer):
    from . import classification as cls
    from . import data
    from .expressions import value_expression

    expression = value_expression(axis["source"], bool(axis.get("is_expression")), *(axis.get("normalization") or ("none", None)))
    return cls.classify(data.numeric_values(layer, expression), config["method"], int(config["classes"])).breaks


def _normalized_arcade(arcade, source, layer, to_arcade):
    kind = source.get("normalizationType")
    if kind == "Field":
        return f"IIf(IsEmpty({(field := to_arcade(source['normalizationField'], False, layer))}) || {field} == 0, null, ({arcade}) / {field})"
    if kind == "PercentOfTotal":
        return f"({arcade}) / {float(source['normalizationTotal'])!r} * 100"
    if kind == "Log":
        return f"IIf({arcade} > 0, Log({arcade}) / Log(10), null)"
    return arcade
