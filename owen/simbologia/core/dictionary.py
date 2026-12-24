"""Renderizador Diccionario de ArcGIS Pro, aproximado con un renderizador por categorías nativo de QGIS.

En ArcGIS Pro un estilo de diccionario guarda símbolos con nombre (claves) y un script Arcade que, con los
atributos de cada entidad, arma una o varias claves; los símbolos de esas claves se dibujan superpuestos.

Aquí la clave se arma con campos:

* **Clave unida**: los valores de los campos unidos con un separador (``Tuberia_PVC``) → un símbolo.
* **Superponer**: cada campo da su propia clave (su valor) y los símbolos encontrados se apilan en el orden
  de los campos, como las capas de un símbolo de diccionario.

Los símbolos se buscan por nombre en el estilo de QGIS (los ``.stylx`` importados en la Galería quedan ahí con
su nombre). El script Arcade del diccionario no se ejecuta: las reglas de composición de un diccionario real
(p. ej. simbología militar) no se reproducen.
"""

from qgis.core import QgsExpression, QgsExpressionContext, QgsExpressionContextUtils, QgsFeatureRequest

from . import renderers, scale_sizes
from .variation import for_each_symbol
from ..i18n import tr

JOINED = "joined"
OVERLAY = "overlay"
MODES = {JOINED: tr("Clave unida"), OVERLAY: tr("Superponer un símbolo por campo")}
MISSING_LABEL = tr("Sin símbolo en el diccionario")
MAX_KEYS = 2000


def _field_text(name):
    return "coalesce(to_string(\"{}\"), '')".format(name.replace('"', '""'))


def key_expression(fields, separator="_", mode=JOINED):
    """Expresión de QGIS que da la clave de cada entidad (en Superponer, las claves unidas con ``;``)."""
    fields = [f for f in fields if f]
    if not fields:
        raise ValueError(tr("Elige al menos un campo para armar la clave del diccionario."))
    glue = ";" if mode == OVERLAY else separator
    glue = glue.replace("'", "''")
    return " || '{}' || ".format(glue).join(_field_text(f) for f in fields)


def feature_keys(layer, expression):
    """Claves distintas que dan las entidades de la capa, en orden de aparición."""
    parsed = QgsExpression(expression)
    if parsed.hasParserError():
        raise ValueError(tr("Expresión de clave no válida: {parserErrorString}").format(parserErrorString=parsed.parserErrorString()))
    context = QgsExpressionContext()
    context.appendScopes(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    parsed.prepare(context)
    keys = []
    seen = set()
    for feature in layer.getFeatures(QgsFeatureRequest()):
        context.setFeature(feature)
        value = parsed.evaluate(context)
        if parsed.hasEvalError():
            raise ValueError(tr("Error al evaluar la clave: {evalErrorString}").format(evalErrorString=parsed.evalErrorString()))
        key = "" if value is None else str(value)
        if key not in seen:
            seen.add(key)
            keys.append(key)
            if len(keys) > MAX_KEYS:
                raise ValueError(tr("Hay más de {MAX_KEYS} claves distintas: revisa los campos elegidos.").format(MAX_KEYS=MAX_KEYS))
    return keys


def lookup(style, key, layer, mode=JOINED):
    """Símbolo de la clave (en Superponer, los símbolos de cada parte apilados). ``None`` si falta alguno.

    Devuelve ``(símbolo o None, partes que faltan)``.
    """
    parts = [part for part in key.split(";")] if mode == OVERLAY else [key]
    parts = [part for part in parts if part != ""]
    symbols, missing = [], []
    for part in parts:
        symbol = style.symbol(part)
        if symbol is None or not renderers.is_compatible(symbol, layer):
            missing.append(part)
        else:
            symbols.append(symbol)
    if not symbols or missing:
        return None, missing or parts or [key]
    combined = symbols[0].clone()
    for extra in symbols[1:]:
        for index in range(extra.symbolLayerCount()):
            combined.appendSymbolLayer(extra.symbolLayer(index).clone())
    return combined, []


def build_dictionary(layer, style, fields, separator="_", mode=JOINED, missing_symbol=None, scaling=None):
    """Renderizador por categorías con un símbolo del estilo por clave.

    Devuelve ``(renderer, reporte)``; el reporte trae ``found`` (claves con símbolo) y ``missing``
    (clave → partes sin símbolo). Las entidades sin símbolo usan ``missing_symbol`` (o el de la capa) en la
    categoría "Sin símbolo en el diccionario". ``scaling``: expresión numérica que multiplica el tamaño del
    símbolo de cada entidad (``scalingExpressionInfo`` de ArcGIS; 1 = tamaño original).
    """
    expression = key_expression(fields, separator, mode)
    classes, found, missing = [], [], {}
    for key in feature_keys(layer, expression):
        symbol, absent = lookup(style, key, layer, mode)
        if symbol is None:
            missing[key] = absent
            continue
        found.append(key)
        label = key.replace(";", " + ") if mode == OVERLAY else key
        classes.append({"values": [key], "symbol": symbol, "label": label})
    if not classes:
        raise ValueError(tr("Ninguna clave tiene un símbolo con ese nombre en el estilo. "
                         "Importa el .stylx del diccionario en la Galería o revisa los campos y el separador."))
    fallback = missing_symbol if missing_symbol is not None else renderers.default_symbol(layer)
    renderer = renderers.build_unique_values(expression, classes, other=(fallback, MISSING_LABEL))
    if scaling:
        apply_scaling(renderer, scaling)
    return renderer, {"found": found, "missing": missing}


def apply_scaling(renderer, expression):
    parsed = QgsExpression(expression)
    if parsed.hasParserError():
        raise ValueError(tr("Expresión de escala no válida: {parserErrorString}").format(parserErrorString=parsed.parserErrorString()))
    # Sin valor (o en la leyenda, donde no hay entidad) queda el tamaño original.
    factor = f"with_variable('sa_factor', try(({expression})), if(@sa_factor IS NULL, 1, max(0, @sa_factor)))"
    return for_each_symbol(renderer, lambda symbol: scale_sizes.multiply_symbol(symbol, factor))


def unscaled(symbol):
    """Símbolo sin la escala por expresión, ni el tamaño por escala del mapa que pudiera llevar encima."""
    return scale_sizes.clear_symbol(scale_sizes.clear_symbol(symbol.clone()))
