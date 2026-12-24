"""Lectura de valores de una capa vectorial."""

from qgis.core import (
    QgsExpression,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsFeatureRequest,
)

from ..compat import is_null, no_geometry_flag, python_value
from ..i18n import tr


def _context(layer):
    context = QgsExpressionContext()
    context.appendScopes(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    return context


def _prepared(layer, expression_text):
    expression = QgsExpression(expression_text)
    if expression.hasParserError():
        raise ValueError(tr("Expresión no válida: {parserErrorString}").format(parserErrorString=expression.parserErrorString()))
    context = _context(layer)
    expression.prepare(context)
    return expression, context


def _request(layer, expressions):
    request = QgsFeatureRequest()
    columns = set()
    needs_geometry = False
    for expression in expressions:
        referenced = expression.referencedColumns()
        if getattr(QgsFeatureRequest, "ALL_ATTRIBUTES", "#!allattributes!#") in referenced:
            return request
        columns.update(referenced)
        needs_geometry = needs_geometry or expression.needsGeometry()
    request.setSubsetOfAttributes(list(columns), layer.fields())
    if not needs_geometry:
        request.setFlags(no_geometry_flag())
    return request


def numeric_values(layer, expression_text):
    """Valores numéricos (sin nulos) de una expresión o campo, en el orden de las entidades."""
    expression, context = _prepared(layer, expression_text)
    values = []
    for feature in layer.getFeatures(_request(layer, [expression])):
        context.setFeature(feature)
        value = expression.evaluate(context)
        if expression.hasEvalError():
            raise ValueError(tr("Error al evaluar la expresión: {evalErrorString}").format(evalErrorString=expression.evalErrorString()))
        if is_null(value):
            continue
        try:
            values.append(float(python_value(value)))
        except (TypeError, ValueError):
            continue
    return values


def graduated_values(layer, expression_text, exclusion=""):
    """Valores para clasificar → ``(valores, nulos, excluidos)``; ``exclusion`` es una condición opcional."""
    expression, context = _prepared(layer, expression_text)
    compiled = [expression]
    condition = None
    if exclusion:
        condition, _ = _prepared(layer, exclusion)
        compiled.append(condition)
    values, nulls, excluded = [], 0, 0
    for feature in layer.getFeatures(_request(layer, compiled)):
        context.setFeature(feature)
        if condition is not None:
            matches = condition.evaluate(context)
            if condition.hasEvalError():
                raise ValueError(tr("Error en la exclusión de datos: {evalErrorString}").format(evalErrorString=condition.evalErrorString()))
            if not is_null(matches) and bool(python_value(matches)):
                excluded += 1
                continue
        value = expression.evaluate(context)
        if expression.hasEvalError():
            raise ValueError(tr("Error al evaluar la expresión: {evalErrorString}").format(evalErrorString=expression.evalErrorString()))
        try:
            values.append(float(python_value(value)))
        except (TypeError, ValueError):
            nulls += 1
    return values, nulls, excluded


def unique_value_counts(layer, fields=None, expression=None):
    """Valores únicos y su recuento.

    Acepta 1 a 3 campos, o una expresión. Devuelve ``(lista[(clave, recuento)], hay_nulos)``.
    La clave ``None`` representa los nulos. Con varios campos o con una expresión, la clave
    sale de evaluar la misma expresión que usa el renderizador, así siempre coincide.
    """
    from .expressions import unique_values_expression

    fields = [f for f in (fields or []) if f]
    if not fields and not expression:
        return [], False

    single_index = None
    if not expression and len(fields) == 1:
        single_index = layer.fields().indexFromName(fields[0])
        if single_index < 0:
            raise ValueError(tr("La capa no tiene el campo '{v}'.").format(v=fields[0]))
        request = QgsFeatureRequest().setSubsetOfAttributes([single_index])
        request.setFlags(no_geometry_flag())
    else:
        for name in fields:
            if layer.fields().indexFromName(name) < 0:
                raise ValueError(tr("La capa no tiene el campo '{name}'.").format(name=name))
        compiled, context = _prepared(layer, unique_values_expression(fields, expression=expression))
        request = _request(layer, [compiled])

    counts = {}
    for feature in layer.getFeatures(request):
        if single_index is not None:
            key = python_value(feature.attribute(single_index))
        else:
            context.setFeature(feature)
            key = python_value(compiled.evaluate(context))
            if compiled.hasEvalError():
                raise ValueError(tr("Error al evaluar la expresión: {evalErrorString}").format(evalErrorString=compiled.evalErrorString()))
        counts[key] = counts.get(key, 0) + 1

    items = sorted(counts.items(), key=lambda pair: sort_key(pair[0]))
    return items, None in counts


def sort_key(value):
    """Orden estable para valores mezclados: nulos al final, números antes que texto."""
    if value is None:
        return (2, 0, "")
    if isinstance(value, bool):
        return (0, int(value), "")
    if isinstance(value, (int, float)):
        return (0, float(value), "")
    return (1, 0, str(value).lower())


def paired_values(layer, x_expression, y_expression):
    """Pares ``(x, y)`` numéricos de la misma entidad (se descartan las que tengan algún nulo)."""
    x_compiled, context = _prepared(layer, x_expression)
    y_compiled, _ = _prepared(layer, y_expression)
    pairs = []
    for feature in layer.getFeatures(_request(layer, [x_compiled, y_compiled])):
        context.setFeature(feature)
        x = x_compiled.evaluate(context)
        y = y_compiled.evaluate(context)
        if is_null(x) or is_null(y):
            continue
        try:
            pairs.append((float(python_value(x)), float(python_value(y))))
        except (TypeError, ValueError):
            continue
    return pairs
