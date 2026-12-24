"""Exporta la simbología de una capa a un ``.lyrx`` de ArcGIS Pro. Es el inverso de :mod:`arcgis_import`.

Aquí van la capa y los tipos por clases, con sus variaciones por atributo, tamaño por escala, efectos, filtros y orden de
dibujo; :mod:`lyrx_export_fields` hace densidad de puntos, gráficos y diccionario, :mod:`lyrx_export_labels` las etiquetas
y :mod:`lyrx_export_raster` los rásteres. Las reglas dan un error claro. Lo que se pierde queda en las notas. Los nombres de propiedades salen de la especificación del CIM (github.com/Esri/cim-spec, v3).
"""

import json
import os
import re

from qgis.core import QgsRenderContext

from . import (
    blend,
    aggregation, cim, class_details, classification, composite, drawing, level_cim, lyrx_export_fields, lyrx_export_labels, lyrx_export_raster, masking,
    renderers, scale_sizes, variation,
)
from .arcgis_import import ARCGIS_NULL
from .cim_export import points, ramp_to_cim, symbol_to_cim
from .class_table import FILL, is_heading
from .expressions import (
    MULTI_FIELD_SEPARATOR, NORMALIZE_FIELD, NORMALIZE_LOG, NORMALIZE_NONE, NORMALIZE_PERCENT, NULL_LABEL, normalized_expression, quote_field,
    unique_values_expression, value_expression,
)
from .state import load_config
from ..simbologia_3d import lyrx_export as simbologia_3d_export
from ..compat import geometry_kind, is_null, is_raster, python_value
from ..i18n import tr

NATIVE = {
    "single_symbol": ("singleSymbol",), "unique_values": ("categorizedSymbol",), "graduated_colors": ("graduatedSymbol",),
    "graduated_symbols": ("graduatedSymbol",), "proportional_symbols": ("singleSymbol", "categorizedSymbol"),
    "unclassed_colors": ("graduatedSymbol",), "heatmap": ("heatmapRenderer",), "bivariate_colors": ("categorizedSymbol",),
    "dictionary": ("categorizedSymbol",), "charts": ("singleSymbol",), "dot_density": ("RuleRenderer",),
}
DEFAULT_KIND = {"singleSymbol": "single_symbol", "categorizedSymbol": "unique_values", "graduatedSymbol": "graduated_colors",
                "heatmapRenderer": "heatmap"}
UNSUPPORTED = {"RuleRenderer": tr("Basado en reglas"), "nullSymbol": tr("Sin símbolos")}
METHODS = {
    classification.NATURAL_BREAKS: "NaturalBreaks", classification.EQUAL_INTERVAL: "EqualInterval",
    classification.DEFINED_INTERVAL: "DefinedInterval", classification.QUANTILE: "Quantile",
    classification.GEOMETRIC_INTERVAL: "GeometricalInterval", classification.STANDARD_DEVIATION: "StandardDeviation",
    classification.MANUAL: "Manual",
}
NORMALIZATIONS = {NORMALIZE_FIELD: "Field", NORMALIZE_LOG: "Log", NORMALIZE_PERCENT: "PercentOfTotal"}
_TOKENS = re.compile(r'''\s*("(?:[^"]|"")+"|'(?:[^']|'')*'|\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|[A-Za-z_]\w*|\|\||<=|>=|<>|!=|[-+*/(),=<>])''')
_SQL_WORDS = {"AND", "OR", "NOT", "IN", "IS", "NULL", "LIKE", "BETWEEN"}


# -- expresiones ---------------------------------------------------------------------

def _tokens(text):
    """Piezas de una expresión simple de QGIS, o ``None`` si lleva algo que no se reconoce."""
    result, position, text = [], 0, text.strip()
    while position < len(text):
        match = _TOKENS.match(text, position)
        if not match:
            return None
        result.append(match.group(1))
        position = match.end()
    return result


def _field_of(token, layer):
    """Campo de la capa que nombra ``token``, o ``None``."""
    name = token[1:-1].replace('""', '"') if token.startswith('"') else token
    return name if (token[0] in '"_' or token[0].isalpha()) and layer.fields().indexFromName(name) >= 0 else None


def to_arcade(source, is_expression, layer):
    """Campo, aritmética simple o textos unidos con ``||`` → Arcade. Lanza ``ValueError`` con lo demás."""
    def feature(name):
        return f"$feature.{name}" if re.fullmatch(r"[A-Za-z_]\w*", name, re.ASCII) else f"$feature[{json.dumps(name, ensure_ascii=False)}]"

    if not is_expression:
        return feature(source)
    tokens = _tokens(source) or []
    joins = "||" in tokens
    allowed = "()" if joins else "+-*/()"
    result = []
    for token in tokens:
        name = _field_of(token, layer)
        if name is not None:
            result.append(f"Text({feature(name)})" if joins else feature(name))
        elif token == "||":
            result.append("+")
        elif joins and token.startswith("'"):
            result.append(json.dumps(token[1:-1].replace("''", "'"), ensure_ascii=False))
        elif token in allowed or (token[0].isdigit() and not joins):
            result.append(token)
        else:
            result = []
            break
    if not result:
        raise ValueError(tr("la expresión «{source}» no se puede pasar a Arcade").format(source=source))
    return " ".join(result)


def to_sql(expression, layer, what, notes):
    """Condición de QGIS → SQL de ArcGIS. Las comparaciones simples son iguales; lo demás se copia y se avisa."""
    tokens = _tokens(expression)
    simple = tokens and all(token[0].isdigit() or token[0] in "'(),=<>!+-*/" or token.upper() in _SQL_WORDS or _field_of(token, layer) is not None
                            for token in tokens)
    if not simple:
        notes.append(tr("{what} copiada tal cual ({expression}): revisa que ArcGIS la entienda").format(what=what, expression=expression))
        return expression
    return re.sub(r"!=(?=(?:[^']*'[^']*')*[^']*$)", "<>", expression)


def _expression_info(source, is_expression, layer, returns="Numeric"):
    return {"type": "CIMExpressionInfo", "title": "Custom", "expression": to_arcade(source, is_expression, layer), "returnType": returns}


def _normalization(config, layer):
    mode, field = config.get("normalization") or (NORMALIZE_NONE, None)
    if mode in (None, NORMALIZE_NONE):
        return {"normalizationType": "Nothing"}
    result = {"normalizationType": NORMALIZATIONS[mode]}
    if mode == NORMALIZE_FIELD:
        result["normalizationField"] = field
    elif mode == NORMALIZE_PERCENT and not config.get("without_total"):
        from . import data

        source = config["source"]
        result["normalizationTotal"] = float(sum(data.numeric_values(layer, value_expression(source, _is_expression(config)))))
    return result


def _is_expression(config):
    return bool(config.get("is_expression", config.get("source_is_expression", False)))


def _numeric_source(config, layer):
    """``field`` o ``valueExpressionInfo``, con la normalización."""
    if _is_expression(config):
        return {"valueExpressionInfo": _expression_info(config["source"], True, layer), **_normalization(config, layer)}
    return {"field": config["source"], **_normalization(config, layer)}


# -- símbolos ------------------------------------------------------------------------

class _Exporter:
    def __init__(self, layer, config, notes):
        self.layer, self.config, self.notes = layer, config, notes
        self.kind = geometry_kind(layer)
        self.effects = [e for e in config.get("line_effects") or [] if e.get("enabled", True)]

    def reference(self, symbol, label="", low=0.0, high=0.0):
        """``CIMSymbolReference`` con su rango y su tamaño por escala."""
        local = []
        effects = self.effects if self.kind in ("line", "polygon") else ()
        result = {"type": "CIMSymbolReference", "symbol": symbol_to_cim(symbol, local, effects=effects)}
        self.notes.extend(f"{label}: {note}" if label else note for note in local)
        if low:
            result["minScale"] = low
        if high:
            result["maxScale"] = high
        scale = self.config.get("scale_sizes") or {}
        if scale_sizes.is_active(scale):
            base = scale_sizes._cim_size(result["symbol"])
            unit = symbol.symbolLayer(0).outputUnit()
            result["scaleDependentSizeVariation"] = [
                {"type": "CIMScaleDependentSizeVariation", "scale": stop,
                 "size": round(base * value / 100, 6) if scale.get("mode", scale_sizes.PERCENT) == scale_sizes.PERCENT else points(value, unit, self.notes)}
                for stop, value in scale_sizes.sorted_stops(scale)]
        return result

    def class_item(self, symbol, label, patch=""):
        """Claves comunes de ``CIMUniqueValueClass`` y ``CIMClassBreak``."""
        symbol, label, details = class_details.read(symbol, label, patch)
        item = {"label": label, "patch": "Default", "symbol": self.reference(symbol, label, details["min_scale"], details["max_scale"])}
        if details["description"]:
            item["description"] = details["description"]
        if patch.startswith(class_details.CUSTOM):
            self.notes.append(tr("{label}: forma personalizada del parche de leyenda omitida").format(label=label))
        elif patch:
            item["patch"] = patch
        if details["alternates"]:
            item["alternateSymbols"] = [self.reference(a["symbol"], label, a["min_scale"], a["max_scale"]) for a in details["alternates"]]
        return item

    def patches(self, count):
        saved = self.config.get("patches") or []
        return [p or "" for p in saved] if len(saved) == count else [""] * count

    def default(self, symbol, label):
        symbol, label, _ = class_details.read(symbol, label)
        return {"useDefaultSymbol": True, "defaultLabel": label, "defaultSymbol": self.reference(symbol, label), "defaultSymbolPatch": "Default"}


# -- renderizadores ------------------------------------------------------------------

def _single(renderer, exporter):
    symbol, _, _ = class_details.read(renderer.symbol(), "")
    texts = {key: exporter.config[key] for key in ("label", "description") if (exporter.config or {}).get(key)}
    return {"type": "CIMSimpleRenderer", "patch": "Default", **texts, "symbol": exporter.reference(symbol)}


def _value_text(value, notes):
    value = python_value(value)
    if value is None or value == NULL_LABEL:
        return ARCGIS_NULL
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if hasattr(value, "toString"):
        notes.append(tr("valores de fecha escritos como AAAA-MM-DD: ArcGIS puede no reconocerlos"))
        return value.toString("yyyy-MM-dd")
    return str(value)


def _value_fields(attribute, config, layer):
    """Campos con los que clasifica la capa, o ``None`` si es una expresión."""
    candidates = [config.get("fields") or []] + [[field.name()] for field in layer.fields()]
    for fields in candidates:
        fields = [name for name in fields if name]
        if fields and attribute in (quote_field(fields[0]) if len(fields) == 1 else None,
                                    unique_values_expression(fields), unique_values_expression(fields, True)):
            return fields
    return None


def _joined_values(layer, fields):
    """Texto «a, b» de cada entidad → sus valores por separado (por si un valor lleva una coma)."""
    result = {}
    indexes = [layer.fields().indexFromName(name) for name in fields]
    for feature in layer.getFeatures():
        parts = tuple(NULL_LABEL if is_null(feature[i]) else str(python_value(feature[i])) for i in indexes)
        result.setdefault(MULTI_FIELD_SEPARATOR.join(parts), parts)
    return result


def _unique_values(renderer, exporter):
    layer, notes, config = exporter.layer, exporter.notes, exporter.config
    attribute = renderer.classAttribute()
    fields = _value_fields(attribute, config, layer)
    result = {"type": "CIMUniqueValueRenderer", "defaultLabel": renderers.OTHER_VALUES_LABEL, "useDefaultSymbol": False,
              "polygonSymbolColorTarget": config.get("color_target") or FILL}
    if fields:
        result["fields"] = fields
    else:
        result["valueExpressionInfo"] = _expression_info(attribute, True, layer, "String")
        notes.append(tr("los valores únicos usan una expresión: al volver a importar el archivo en QGIS hay que elegir el campo a mano"))
    joined = None

    def split(value):
        nonlocal joined
        text = _value_text(value, notes)
        if not fields or len(fields) == 1:
            return [text]
        parts = text.split(MULTI_FIELD_SEPARATOR)
        if len(parts) != len(fields):
            joined = _joined_values(layer, fields) if joined is None else joined
            if text not in joined:
                raise ValueError(tr("No se pudo separar el valor «{text}» en los campos {join}.").format(text=text, join=', '.join(fields)))
            parts = joined[text]
        return [ARCGIS_NULL if part == NULL_LABEL else part for part in parts]

    categories = renderer.categories()

    def is_other(value):
        return not isinstance(value, (list, tuple)) and (is_null(value) or value == "")

    patches = iter(exporter.patches(sum(not is_heading(c.value()) and not is_other(c.value()) for c in categories)))
    groups = []
    for category in categories:
        value = category.value()
        if is_heading(value):
            groups.append({"type": "CIMUniqueValueGroup", "heading": category.label(), "classes": []})
        elif is_other(value):
            if category.renderState():
                result.update(exporter.default(category.symbol(), category.label()))
        else:
            values = value if isinstance(value, (list, tuple)) else [value]
            if not groups:
                groups.append({"type": "CIMUniqueValueGroup", "heading": None, "classes": []})
            groups[-1]["classes"].append({
                "type": "CIMUniqueValueClass", "editable": True, "visible": category.renderState(),
                **exporter.class_item(category.symbol(), category.label(), next(patches)),
                "values": [{"type": "CIMUniqueValue", "fieldValues": split(item)} for item in values],
            })
    groups = [group for group in groups if group["classes"]]
    if not groups:
        raise ValueError(tr("La capa no tiene clases de valores únicos que exportar."))
    if groups[0]["heading"] is None:  # como ArcGIS: sin encabezados, el del grupo es el nombre del campo
        groups[0]["heading"] = "" if len(groups) > 1 else (fields or [""])[0]
    result["groups"] = groups
    ramp = renderer.sourceColorRamp()
    ramp = ramp_to_cim(ramp) if ramp is not None else None
    if ramp:
        result["colorRamp"] = ramp
    return result


def _graduated_source(attribute, config, layer):
    """Configuración de la fuente numérica; se comprueba que siga siendo la que usa el renderizador."""
    if config.get("source"):
        arguments = (config["source"], _is_expression(config), *(config.get("normalization") or (NORMALIZE_NONE, None)))
        if attribute == normalized_expression(*arguments) or value_expression(*arguments) in attribute:
            return config
    for field in layer.fields():
        if attribute in (field.name(), quote_field(field.name())):
            return {"source": field.name()}
    return {"source": attribute, "is_expression": True}


def _graduated(renderer, exporter):
    layer, notes = exporter.layer, exporter.notes
    config = _graduated_source(renderer.classAttribute(), exporter.config, layer)
    ranges = renderer.ranges()
    normal, excluded, outside = renderers.split_special_ranges(ranges)
    if not normal:
        raise ValueError(tr("La capa no tiene clases que exportar."))
    patches = exporter.patches(len(normal))
    rows = sorted(zip(normal, patches, range(len(normal))), key=lambda row: row[0].upperValue())
    if any(abs(a[0].upperValue() - b[0].lowerValue()) > 1e-9 * max(1.0, abs(b[0].lowerValue())) for a, b in zip(rows, rows[1:])):
        notes.append(tr("las clases dejan huecos o se enciman: en ArcGIS cada clase empieza donde termina la anterior"))
    if not all(item.renderState() for item in normal):
        notes.append(tr("clases apagadas: ArcGIS no permite ocultar clases de graduados, así que se verán"))
    size_mode = exporter.config.get("renderer") == "graduated_symbols" or _is_size_mode(renderer)
    result = {
        "type": "CIMClassBreaksRenderer", "classBreakType": "GraduatedSymbol" if size_mode else "GraduatedColor", **_numeric_source(config, layer),
        "classificationMethod": METHODS.get(config.get("method"), "Manual"), "minimumBreak": rows[0][0].lowerValue(),
        "showInAscendingOrder": len(normal) < 2 or normal[0].upperValue() < normal[-1].upperValue(),
        "sampleSize": int(config.get("sample_size") or classification.DEFAULT_SAMPLE_SIZE),
        "polygonSymbolColorTarget": config.get("color_target") or FILL, "useDefaultSymbol": False,
    }
    if _is_expression(config):
        notes.append(tr("los graduados usan una expresión: el importador del complemento todavía no la lee de vuelta"))
    markers = [_marker_of(row[0].symbol()) for row in rows] if size_mode and exporter.kind == "polygon" else []
    if markers and all(marker is not None for marker in markers):  # en ArcGIS: marcadores sobre un relleno de fondo común
        background, _, _ = class_details.read(rows[0][0].symbol(), "")
        result["backgroundSymbol"] = exporter.reference(renderers.background_from(background), tr("fondo"))
    else:
        markers = [None] * len(rows)
    result["breaks"] = [
        {"type": "CIMClassBreak", **exporter.class_item(marker or item.symbol(), item.label(), patch), "upperBound": item.upperValue(),
         **({"criticalBreak": True} if config.get("critical") == index else {})}
        for (item, patch, index), marker in zip(rows, markers)]
    if config.get("exclusion"):
        result["exclusionClause"] = to_sql(config["exclusion"], layer, tr("exclusión de datos"), notes)
    if excluded is not None:
        symbol, label, _ = class_details.read(excluded.symbol(), excluded.label())
        result.update(useExclusionSymbol=True, exclusionLabel=label, exclusionSymbol=exporter.reference(symbol, label), exclusionSymbolPatch="Default")
    if outside is not None:
        result.update(exporter.default(outside.symbol(), outside.label()))
    ramp = renderer.sourceColorRamp()
    ramp = ramp_to_cim(ramp) if ramp is not None else None
    if ramp:
        result["colorRamp"] = ramp
    return result


def _is_size_mode(renderer):
    return int(renderer.graduatedMethod()) == 1 if not hasattr(renderer.graduatedMethod(), "name") else renderer.graduatedMethod().name.endswith("Size")


def _marker_of(symbol):
    clean, _, _ = class_details.read(symbol, "")
    marker = renderers.size_marker_from(clean)
    if marker is not None:
        low, high = class_details.read_scales(symbol)
        marker = class_details.set_scales(marker, low, high)
    return marker


def _unscaled(symbol):
    """Copia sin el tamaño definido por datos de los proporcionales."""
    symbol = symbol.clone()
    variation.clear_symbol(symbol, [variation.SIZE])
    return symbol


def _proportional(renderer, exporter):
    from . import advanced

    config, notes = exporter.config, exporter.notes
    outside = None
    if renderer.type() == "categorizedSymbol":
        categories = renderer.categories()
        outside = categories[1]
        symbol = categories[0].symbol().clone()
    else:
        symbol = renderer.symbol().clone()
    background = None
    if exporter.kind == "polygon":
        marker = renderers.size_marker_from(symbol)
        background = renderers.background_from(symbol)
        symbol = marker
    symbol = _unscaled(symbol)
    unit = symbol.symbolLayer(0).outputUnit()
    set_size = symbol.setWidth if exporter.kind == "line" else symbol.setSize
    scale, real = config.get("scale"), config.get("unit")
    natural = variation.SCALE_LINEAR if exporter.kind == "line" else (variation.SCALE_AREA, variation.SCALE_FLANNERY)
    bounded = not real and (not config.get("unbounded") or scale not in natural)
    low, high = float(config["data_min"]), float(config["data_max"])
    set_size(float(config["min_size"]))
    if real:
        symbol.setOutputUnit(cim.points_unit())
    # Sin variable de tamaño, ArcGIS Pro 3.4 pone la suya (de 4 a 90 pt): se escribe siempre, con tope o sin él.
    variables = []
    if not real:
        if not bounded and low <= 0:
            raise ValueError(tr("Para exportar símbolos proporcionales sin tamaño máximo, el mínimo del rango de datos debe ser mayor que cero."))
        biggest = config["max_size"] if bounded else advanced.unbounded_max_size(low, high, config["min_size"], scale)
        size = {**config, "out_min": config["min_size"], "out_max": biggest, "from_zero": not bounded}
        variables = [_size_variable(size, unit, exporter)]
    if low <= 0 and not real and exporter.kind != "polygon":
        # Los proporcionales de ArcGIS piden un mínimo mayor que cero; el símbolo único con la misma variable dibuja igual.
        notes.append(tr("proporcionales desde cero: exportados como símbolo único que varía de tamaño por el mismo campo"))
        if outside is not None:
            notes.append(tr("símbolo de los valores fuera de rango omitido"))
        return {"type": "CIMSimpleRenderer", "patch": "Default", "symbol": exporter.reference(symbol), "visualVariables": variables}
    if low <= 0 and not real:
        raise ValueError(tr("Para exportar símbolos proporcionales a ArcGIS, el mínimo del rango de datos debe ser mayor que cero."))
    result = {
        "type": "CIMProportionalRenderer", **_numeric_source(config, exporter.layer), "minDataValue": config["data_min"], "maxDataValue": config["data_max"],
        "flanneryCompensation": scale == variation.SCALE_FLANNERY, "legendSymbolCount": int(config.get("legend_count") or 0),
        "minSymbol": exporter.reference(symbol), "useDefaultSymbol": False, **({"visualVariables": variables} if variables else {}),
    }
    if background is not None:
        result["backgroundSymbol"] = exporter.reference(background, tr("fondo"))
    if real:
        codes = {"m": 9001, "km": 9036, "ft": 9002, "mi": 9093}
        if real not in codes:
            raise ValueError(tr("La unidad «{real}» de los símbolos proporcionales no se puede exportar.").format(real=real))
        result["unitSymbolization"] = {"type": "CIMUnitSymbolization", "valueUnit": {"uwkid": codes[real]},
                                       "valueRepresentation": config.get("representation") or advanced.RADIUS, "symbolShape": "Circle"}
    if outside is not None:
        result.update(exporter.default(outside.symbol(), outside.label()))
    return result


def _unclassed(renderer, exporter):
    config, layer = exporter.config, exporter.layer
    ranges = renderer.ranges()
    normal, _, outside = renderers.split_special_ranges(ranges)
    template = normal[0].symbol().clone()
    variation.clear_symbol(template, [variation.COLOR])
    result = {
        "type": "CIMClassBreaksRenderer", "classBreakType": "UnclassedColor", **_numeric_source({**config, "without_total": True}, layer),
        "minimumBreak": config["data_min"], "useDefaultSymbol": False, "polygonSymbolColorTarget": config.get("target") or FILL,
        "breaks": [{"type": "CIMClassBreak", **exporter.class_item(template, ""), "upperBound": config["data_max"]}],
        "visualVariables": [_color_variable(config, exporter)],
    }
    if outside is not None:
        result.update(exporter.default(outside.symbol(), outside.label()))
    return result


def _heatmap(renderer, exporter):
    config, layer = exporter.config, exporter.layer
    reference = float(config.get("reference_scale") or 0)
    if reference:  # el radio está en metros del terreno
        radius = renderer.radius() / reference * 1000 * 72 / 25.4
    else:
        radius = points(renderer.radius(), renderer.radiusUnit(), exporter.notes)
    ramp = ramp_to_cim(renderer.colorRamp())
    if ramp is None:
        raise ValueError(tr("El esquema de color del mapa de calor no se puede exportar."))
    labels = config.get("labels") or ["", ""]
    result = {"type": "CIMHeatMapRenderer", "colorScheme": ramp, "radius": round(radius),
              "minLabel": labels[0], "maxLabel": labels[1], "referenceScale": reference, "autoAdjustPixelIntensity": True}
    weight = renderer.weightExpression()
    if weight:
        field = next((f.name() for f in layer.fields() if weight in (f.name(), quote_field(f.name()))), None)
        if field is None:
            exporter.notes.append(tr("peso del mapa de calor omitido: ArcGIS solo admite un campo, no «{weight}»").format(weight=weight))
        else:
            result["field"] = field
    exporter.notes.append(tr("la intensidad del mapa de calor la recalcula ArcGIS (su escala de densidad es distinta)"))
    return result


_BUILDERS = {
    "single_symbol": _single, "unique_values": _unique_values, "graduated_colors": _graduated, "graduated_symbols": _graduated,
    "proportional_symbols": _proportional, "unclassed_colors": _unclassed, "heatmap": _heatmap,
    "dot_density": lambda renderer, exporter: lyrx_export_fields.dot_density(renderer, exporter, _expression_info),
    "charts": lambda renderer, exporter: lyrx_export_fields.charts(renderer, exporter, _expression_info),
    "bivariate_colors": lambda renderer, exporter: lyrx_export_fields.bivariate(renderer, exporter, _numeric_source, to_arcade),
    "dictionary": lambda renderer, exporter: lyrx_export_fields.dictionary_values(renderer, exporter, ARCGIS_NULL),
}


# -- variar por atributo -------------------------------------------------------------

def _variable_base(config, exporter):
    base = _numeric_source({**config, "without_total": True}, exporter.layer)
    base.pop("field", None)
    return {"valueExpressionInfo": _expression_info(config["source"], _is_expression(config), exporter.layer), **base}


#: Tramos con que se aproxima una curva de tamaños (error menor que 0.5 % del rango).
SIZE_STEPS = 10


def _size_variable(config, unit, exporter):
    low, high = float(config["data_min"]), float(config["data_max"])
    result = {
        "type": "CIMSizeVisualVariable", **_variable_base(config, exporter), "variableType": "Graduated",
        "minSize": points(config["out_min"], unit, exporter.notes), "maxSize": points(config["out_max"], unit, exporter.notes),
        "minValue": low, "maxValue": high,
    }
    exponent = variation.SCALE_EXPONENTS.get(config.get("scale"), 1.0)
    if exponent != 1.0 and high > low:
        # ArcGIS Pro siempre interpola el tamaño en línea recta (no mira ``valueRepresentation``): la curva va por tramos.
        first = low / high if config.get("from_zero") else 0.0  # sin tope: la curva nace en cero, no en el mínimo
        steps = [(i / SIZE_STEPS) ** 2 for i in range(SIZE_STEPS + 1)]
        values = [low + (high - low) * t for t in steps]
        shares = [(v / high) ** exponent if first else t ** exponent for v, t in zip(values, steps)]
        if first:
            bottom = shares[0]
            shares = [(s - bottom) / (1 - bottom) for s in shares]
        smallest, biggest = result["minSize"], result["maxSize"]
        result.update(dataValues=[round(v, 9) for v in values], sizeValues=[round(smallest + (biggest - smallest) * s, 6) for s in shares])
    return result


def _color_variable(config, exporter):
    from . import ramps

    ramp = ramp_to_cim(ramps.ramp_from_config(config.get("ramp")))
    if ramp is None:
        raise ValueError(tr("el esquema de color no se puede exportar"))
    return {"type": "CIMColorVisualVariable", **_variable_base(config, exporter), "minValue": float(config["data_min"]),
            "maxValue": float(config["data_max"]), "colorRamp": ramp, "polygonSymbolColorTarget": config.get("target") or FILL}


def _transparency_variable(config, exporter):
    return {"type": "CIMTransparencyVisualVariable", **_variable_base(config, exporter), "dataValues": [float(config["data_min"]), float(config["data_max"])],
            "transparencyValues": [float(config["out_min"]), float(config["out_max"])]}


def _rotation_variable(config, exporter):
    info = _expression_info(config["source"], _is_expression(config), exporter.layer)
    return {"type": "CIMRotationVisualVariable", "rotationTypeZ": "Arithmetic" if config.get("style") == variation.ARITHMETIC else "Geographic",
            "visualVariableInfoZ": {"type": "CIMVisualVariableInfo", "visualVariableInfoType": "Expression", "valueExpressionInfo": info}}


def _variables(variations, unit, exporter):
    names = {variation.SIZE: tr("tamaño"), variation.COLOR: tr("color"), variation.TRANSPARENCY: tr("transparencia"), variation.ROTATION: tr("rotación"),
             variation.OFFSET: tr("desplazamiento")}
    builders = {variation.SIZE: lambda c: _size_variable(c, unit, exporter), variation.COLOR: lambda c: _color_variable(c, exporter),
                variation.TRANSPARENCY: lambda c: _transparency_variable(c, exporter), variation.ROTATION: lambda c: _rotation_variable(c, exporter)}
    result = []
    for kind in variation.active_kinds(variations):
        if kind not in builders:
            exporter.notes.append(tr("desplazamiento por atributo omitido: ArcGIS no tiene esa variable"))
            continue
        try:
            result.append(builders[kind](variations[kind]))
        except ValueError as error:
            exporter.notes.append(tr("variar {v} por atributo omitido: {error}").format(v=names[kind], error=error))
    return result


# -- capa ----------------------------------------------------------------------------

def _clean_renderer(layer, config, ours, notes):
    """Copia del renderizador sin lo que el plugin agrega encima (se exporta aparte, desde la configuración)."""
    renderer, clustered = aggregation.unwrap(layer.renderer())
    renderer = renderer.clone()
    if clustered:
        notes.append(tr("agrupamiento de puntos omitido: se exporta la simbología de cada punto"))
    if renderer.type() == "heatmapRenderer":
        return renderer
    composite.apply_color_transform(layer, False, 0.0, renderer)
    if renderer.type() not in DEFAULT_KIND:
        return renderer
    masking.strip_renderer(renderer)
    for symbol in renderer.symbols(QgsRenderContext()):
        cim.clear_line_effects(symbol)
    scale_sizes.strip_renderer(renderer)
    if ours:
        kinds = variation.active_kinds(config.get("variations"))
        if kinds:
            renderer = variation.strip_renderer(renderer, kinds)
        if drawing.is_active(config.get("drawing")):
            renderer = drawing.strip_drawing(renderer)
    return renderer


def _sort_infos(layer, notes):
    result = []
    for item in drawing.read_order(layer.renderer()):
        name = next((f.name() for f in layer.fields() if item["expression"] in (f.name(), quote_field(f.name()))), None)
        if name is None:
            notes.append(tr("orden de dibujo por «{v}» omitido: ArcGIS solo ordena por campos").format(v=item['expression']))
        else:
            result.append({"type": "CIMFeatureSortInfo", "fieldName": name, "sortDirection": "Ascending" if item["ascending"] else "Descending"})
    return result


def _filters(filters, layer, notes):
    """Filtros de visualización del panel → claves de la capa. ArcGIS usa uno a la vez: por elección o por escala."""
    def item(data, clause=None):
        clause = clause if clause is not None else (data.get("expression") or "").strip()
        name = data.get("name") or tr("Filtro")
        return {"type": "CIMDisplayFilter", "name": name, "whereClause": to_sql(clause, layer, tr("filtro «{name}»").format(name=name), notes) if clause else "",
                "minScale": float(data.get("min_scale") or 0), "maxScale": float(data.get("max_scale") or 0)}

    active = [f for f in filters or [] if f.get("enabled", True)]
    if not active:
        return {}
    if any(f.get("min_scale") or f.get("max_scale") for f in active):
        ranges = sorted((float(f.get("max_scale") or 0), float(f.get("min_scale") or 0) or float("inf")) for f in active)
        if any(b[0] < a[1] for a, b in zip(ranges, ranges[1:])):
            notes.append(tr("filtros con rangos de escala encimados: ArcGIS usa uno solo en cada escala"))
        return {"enableDisplayFilters": True, "displayFiltersType": "ByScale", "displayFilters": [item(f) for f in active]}
    chosen = item(active[0])
    if len(active) > 1:  # QGIS muestra lo que cumple cualquiera; en ArcGIS solo hay uno activo
        clauses = [(f.get("expression") or "").strip() for f in active]
        chosen = item({"name": " o ".join(f.get("name") or tr("Filtro") for f in active)}, " OR ".join(f"({c})" for c in clauses) if all(clauses) else "")
    choices = [chosen] + [item(f) for f in filters if not f.get("enabled", True)]
    return {"enableDisplayFilters": True, "displayFiltersType": "ByChoice", "displayFilterName": chosen["name"], "displayFilterChoices": choices}


def _raster_connection(layer, notes):
    path = layer.source() if layer.providerType() == "gdal" else ""
    if not os.path.isfile(path):
        notes.append(NOT_LINKED)
        return None
    folder, name = os.path.split(os.path.normpath(path))
    return {"type": "CIMStandardDataConnection", "workspaceConnectionString": "DATABASE=" + folder, "workspaceFactory": "Raster", "dataset": name,
            "datasetType": "esriDTRasterDataset"}


NOT_LINKED = tr("los datos de la capa no van enlazados: en ArcGIS Pro usa el archivo para importar la simbología a una capa que ya tengas")


def _data_connection(layer, notes):
    """Conexión a los datos (shapefile o geodatabase de archivos); con otros formatos se elige en ArcGIS Pro."""
    from qgis.core import QgsProviderRegistry

    parts = QgsProviderRegistry.instance().decodeUri(layer.providerType(), layer.source()) if layer.providerType() == "ogr" else {}
    path = parts.get("path") or ""
    folder, name = os.path.split(path)
    if path.lower().endswith(".shp"):
        workspace, factory, dataset = folder, "Shapefile", os.path.splitext(name)[0]
    elif path.lower().rstrip("/\\").endswith(".gdb") and parts.get("layerName"):
        workspace, factory, dataset = path, "FileGDB", parts["layerName"]
    else:
        notes.append(NOT_LINKED)
        return None
    return {"type": "CIMStandardDataConnection", "workspaceConnectionString": "DATABASE=" + os.path.normpath(workspace), "workspaceFactory": factory,
            "dataset": dataset, "datasetType": "esriDTFeatureClass"}


def _omitted(layer, config, notes):
    """Avisa de lo que tiene la capa y no va en el archivo."""
    for present, note in (
        (masking.is_active(config.get("masking")), tr("enmascaramiento omitido")),
    ):
        if present:
            notes.append(note)


def _raster_definition(layer, notes):
    data = lyrx_export_raster.colorizer(layer, load_config(layer), notes)
    connection = _raster_connection(layer, notes)
    return {"type": "CIMRasterLayer", "colorizer": data, **({"dataConnection": connection} if connection else {})}


def _feature_definition(layer, notes):
    if geometry_kind(layer) is None or layer.renderer() is None:
        raise ValueError(tr("Solo se puede exportar a .lyrx la simbología de rásteres y de capas vectoriales con geometría."))
    config = load_config(layer)
    native = aggregation.unwrap(layer.renderer())[0].type()
    ours = native in NATIVE.get(config.get("renderer"), ())
    kind = config["renderer"] if ours else DEFAULT_KIND.get(native)
    if kind not in _BUILDERS:
        raise ValueError(tr("La simbología «{get}» todavía no se puede exportar a .lyrx.").format(get=UNSUPPORTED.get(kind or native, kind or native)))
    if not ours:
        config = {}
    renderer = _clean_renderer(layer, config, ours, notes)
    exporter = _Exporter(layer, config, notes)
    data = _BUILDERS[kind](renderer, exporter)
    if variation.has_active(config.get("variations")) and kind not in ("heatmap", "dot_density", "charts"):
        first = renderers.first_symbol(renderer)
        variables = _variables(config["variations"], first.symbolLayer(0).outputUnit(), exporter)
        data["visualVariables"] = (data.get("visualVariables") or []) + variables
    _omitted(layer, config, notes)
    levels = level_cim.to_cim(data, renderer, config.get("drawing"), notes)

    table = {"type": "CIMFeatureTable", "displayField": layer.displayField(), "editable": True}
    query = layer.subsetString().strip()
    if query.upper().startswith("SELECT"):
        notes.append(tr("filtro de la capa omitido: es una consulta SELECT completa"))
    elif query:
        table["definitionExpression"] = query
        notes.append(tr("filtro de la capa copiado como consulta de definición ({query}): revisa que ArcGIS lo entienda").format(query=query))
    connection = _data_connection(layer, notes)
    if connection:
        table["dataConnection"] = connection
    result = {"type": "CIMFeatureLayer", "selectable": True, "featureTable": table, "renderer": data, "scaleSymbols": True, "snappable": True, **levels,
              **_filters((config.get("drawing") or {}).get("filters"), layer, notes)}
    classes = lyrx_export_labels.label_classes(layer, geometry_kind(layer), to_arcade, to_sql, notes)
    if classes:
        result.update(labelClasses=classes, labelVisibility=True)
    order = _sort_infos(layer, notes)
    if order:
        result["featureSortInfos"] = order
    effects = [e for e in config.get("layer_effects") or [] if e.get("enabled", True)]
    if effects:
        result.update(enableLayerEffects=True, layerEffectsMode="Layer", layerEffects=[{"type": "CIMLayerEffect", "effects": effects}])
    simbologia_3d_export.add_3d(result, layer, geometry_kind(layer), to_arcade, notes)
    return result


def document_from_layer(layer):
    """``(documento CIM, notas)``. Lanza ``ValueError`` si la simbología no se puede exportar."""
    notes = []
    name = layer.name() or tr("Capa")
    uri = "CIMPATH=map/" + (re.sub(r"\W+", "_", name, flags=re.ASCII).strip("_").lower() or "capa") + ".json"
    definition = {**(_raster_definition if is_raster(layer) else _feature_definition)(layer, notes), "name": name, "uRI": uri, "visibility": True, **blend.to_cim(layer, notes),
                  "expanded": True, "showLegends": True, "transparency": round((1 - layer.opacity()) * 100, 2)}
    if layer.hasScaleBasedVisibility():
        definition.update({key: value for key, value in (("minScale", layer.minimumScale()), ("maxScale", layer.maximumScale())) if value})
    document = {"type": "CIMLayerDocument", "version": "3.0.0", "layers": [uri], "layerDefinitions": [definition]}
    return document, list(dict.fromkeys(notes))


def export_lyrx(layer, path):
    """Escribe el ``.lyrx`` y devuelve las notas de lo que no se conservó."""
    document, notes = document_from_layer(layer)
    text = json.dumps(document, ensure_ascii=False, indent=2, allow_nan=False)
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
    except OSError as error:
        raise ValueError(tr("No se pudo guardar {path}: {error}").format(path=path, error=error)) from error
    return notes
