"""Tamaño del símbolo por escala, con paradas (ArcGIS Pro: *Enable scale-based sizing*).

Cada parada asocia una escala con un tamaño (``CIMScaleDependentSizeVariation``: ``scale`` y ``size``).
Medido en ArcGIS Pro 3.4: entre dos paradas el tamaño sigue el **logaritmo** de la escala y fuera de las
paradas se conserva el tamaño de la más cercana.

Puntos: tamaño; líneas: ancho; polígonos: ancho del contorno. Se implementa con propiedades definidas
por datos que usan ``@map_scale``, así que funciona sin el plugin instalado.

Configuración::

    {"enabled": bool, "mode": "percent" | "size", "stops": [[escala, valor], ...]}

* ``percent``: porcentaje del tamaño de cada símbolo (conserva las diferencias entre clases y el tamaño por atributo).
* ``size``: tamaño absoluto, en las unidades del símbolo, igual para todas las clases.
"""

import math

from qgis.core import (
    QgsEllipseSymbolLayer,
    QgsLineSymbol,
    QgsLineSymbolLayer,
    QgsMarkerSymbol,
    QgsMarkerSymbolLayer,
    QgsProperty,
    QgsSimpleFillSymbolLayer,
)

from ..compat import symbol_layer_property
from .variation import for_each_symbol
from ..i18n import tr

PERCENT = "percent"
SIZE = "size"
MODES = {PERCENT: tr("Porcentaje del tamaño del símbolo"), SIZE: tr("Tamaño (unidades del símbolo)")}

#: La expresión original (si la había) queda entre estas marcas para poder restaurarla.
MARK_FIXED = "/*simbologia_avanzada:escala fijo*/"
MARK_DATA = "/*simbologia_avanzada:escala dato*/"
MARK_END = "/*simbologia_avanzada:fin*/"

_PROPERTIES = ("Size", "Width", "Height", "StrokeWidth", "Offset")


def is_active(config):
    return bool((config or {}).get("enabled"))


def sorted_stops(config):
    return sorted((float(scale), float(value)) for scale, value in (config or {}).get("stops") or [])


def validate(config):
    if not is_active(config):
        return
    if config.get("mode", PERCENT) not in MODES:
        raise ValueError(tr("Tamaño por escala: modo desconocido {get!r}.").format(get=config.get('mode')))
    stops = sorted_stops(config)
    if len(stops) < 2:
        raise ValueError(tr("Tamaño por escala: se necesitan al menos dos paradas."))
    if any(scale <= 0 for scale, _ in stops):
        raise ValueError(tr("Tamaño por escala: las escalas deben ser mayores que cero."))
    if any(value < 0 for _, value in stops):
        raise ValueError(tr("Tamaño por escala: los tamaños no pueden ser negativos."))
    if len({scale for scale, _ in stops}) != len(stops):
        raise ValueError(tr("Tamaño por escala: hay dos paradas con la misma escala."))


def value_at(config, scale):
    """Valor interpolado a una escala (la misma cuenta que hace la expresión)."""
    stops = sorted_stops(config)
    if scale <= stops[0][0]:
        return stops[0][1]
    for (s0, v0), (s1, v1) in zip(stops, stops[1:]):
        if scale <= s1:
            return v0 + (v1 - v0) * math.log(scale / s0) / math.log(s1 / s0)
    return stops[-1][1]


def factor_expression(config, base):
    """Factor que multiplica al tamaño según ``@map_scale``; ``base`` es el valor que equivale a 1."""
    stops = [(scale, value / base) for scale, value in sorted_stops(config)]
    parts = [
        "CASE WHEN @map_scale IS NULL OR @map_scale <= 0 THEN 1",  # leyenda y vistas previas
        f"WHEN @map_scale <= {stops[0][0]!r} THEN {stops[0][1]!r}",
    ]
    for (s0, v0), (s1, v1) in zip(stops, stops[1:]):
        parts.append(f"WHEN @map_scale <= {s1!r} THEN {v0!r} + ln(@map_scale / {s0!r}) * ({(v1 - v0) / math.log(s1 / s0)!r})")
    parts.append(f"ELSE {stops[-1][1]!r} END")
    return " ".join(parts)


def _fixed_sizes(layer):
    """``{propiedad: valor fijo}`` de lo que cambia con la escala en una capa de símbolo."""
    if isinstance(layer, QgsEllipseSymbolLayer):
        return {"Width": layer.symbolWidth(), "Height": layer.symbolHeight()}
    if isinstance(layer, QgsMarkerSymbolLayer):
        return {"Size": layer.size()}
    if isinstance(layer, QgsLineSymbolLayer):
        return {"Width": layer.width()}
    if isinstance(layer, QgsSimpleFillSymbolLayer):
        return {"StrokeWidth": layer.strokeWidth()}
    return {}


def _leaves(symbol):
    """Capas de símbolo que se dimensionan, entrando en marcadores sobre línea, centroides y generadores."""
    for index in range(symbol.symbolLayerCount()):
        layer = symbol.symbolLayer(index)
        sub = layer.subSymbol()
        # Un marcador relleno también tiene subsímbolo, pero su tamaño es el del propio marcador.
        if sub is not None and not isinstance(layer, QgsMarkerSymbolLayer):
            yield from _leaves(sub)
        else:
            yield layer


def _base_size(symbol):
    if isinstance(symbol, QgsMarkerSymbol):
        return symbol.size()
    if isinstance(symbol, QgsLineSymbol):
        return symbol.width()
    return max([value for layer in _leaves(symbol) for value in _fixed_sizes(layer).values()], default=0.0)


def _property(layer, name):
    return layer.dataDefinedProperties().property(symbol_layer_property(name))


def scale_symbol(symbol, config):
    """Aplica el tamaño por escala a un símbolo (lo modifica en sitio y lo devuelve)."""
    absolute = config.get("mode", PERCENT) == SIZE
    base = _base_size(symbol) if absolute else 100.0
    if base <= 0:
        return symbol  # sin tamaño (p. ej. polígono sin contorno): no hay nada que escalar
    return multiply_symbol(symbol, factor_expression(config, base), absolute)


def multiply_symbol(symbol, factor, absolute=False):
    """Multiplica los tamaños del símbolo por la expresión ``factor`` (en sitio). :func:`clear_symbol` lo deshace.

    ``absolute``: el factor sustituye al tamaño, así que no se puede combinar con un tamaño por atributo.
    """
    for layer in list(_leaves(symbol)):
        for name, fixed in _fixed_sizes(layer).items():
            current = _property(layer, name)
            if current.isActive():
                if absolute:
                    raise ValueError(tr("Tamaño por escala: el símbolo ya varía su tamaño por atributo; "
                                     "usa el modo de porcentaje para combinar los dos."))
                text = f"{MARK_DATA}{current.asExpression()}{MARK_END}"
                text = f"coalesce(({text}), {fixed!r}) * ({factor})"
            else:
                text = f"{MARK_FIXED}{fixed!r}{MARK_END} * ({factor})"
            layer.setDataDefinedProperty(symbol_layer_property(name), QgsProperty.fromExpression(text))
        _scale_offset(layer, factor)
    return symbol


def _scale_offset(layer, factor):
    """El desplazamiento fijo crece con el símbolo, como al cambiar el tamaño en QGIS."""
    if isinstance(layer, QgsSimpleFillSymbolLayer) or not hasattr(layer, "offset") or _property(layer, "Offset").isActive():
        return
    offset = layer.offset()
    if isinstance(offset, (int, float)):
        if not offset:
            return
        text = f"{MARK_FIXED}{float(offset)!r}{MARK_END} * ({factor})"
    else:
        if offset.isNull():
            return
        text = f"{MARK_FIXED}array({offset.x()!r} * ({factor}), {offset.y()!r} * ({factor})){MARK_END}"
    layer.setDataDefinedProperty(symbol_layer_property("Offset"), QgsProperty.fromExpression(text))


def clear_symbol(symbol):
    """Quita el tamaño por escala de un símbolo y restaura las propiedades que había."""
    for index in range(symbol.symbolLayerCount()):
        layer = symbol.symbolLayer(index)
        for name in _PROPERTIES:
            text = _property(layer, name).expressionString()
            if MARK_DATA in text:
                original = text[text.index(MARK_DATA) + len(MARK_DATA):text.rindex(MARK_END)]
                layer.setDataDefinedProperty(symbol_layer_property(name), QgsProperty.fromExpression(original))
            elif MARK_FIXED in text:
                layer.setDataDefinedProperty(symbol_layer_property(name), QgsProperty())
        if layer.subSymbol() is not None:
            clear_symbol(layer.subSymbol())
    return symbol


def apply_to_renderer(renderer, config):
    if not is_active(config):
        return renderer
    validate(config)
    try:
        return for_each_symbol(renderer, lambda symbol: scale_symbol(symbol, config))
    except ValueError as error:
        if tr("variaciones por atributo") in str(error):
            raise ValueError(tr("Este tipo de simbología no admite tamaño por escala.")) from error
        raise


def strip_renderer(renderer):
    return for_each_symbol(renderer, clear_symbol)


# ---------------------------------------------------------------------------
# Importar de ArcGIS Pro
# ---------------------------------------------------------------------------

def _cim_size(symbol):
    """Tamaño de un símbolo del CIM: el mayor ``size`` (marcadores) o ``width`` (trazos) de sus capas."""
    sizes = [float(item.get("size") or item.get("width") or 0) for item in (symbol or {}).get("symbolLayers") or []
             if item.get("enable", True)]
    return max(sizes, default=0.0)


def config_from_cim(references):
    """``(configuración o None, notas)`` a partir de las ``CIMSymbolReference`` de un renderizador.

    En ArcGIS las paradas son de cada símbolo; aquí son de la capa, en porcentaje del tamaño de cada uno.
    """
    found = []
    for reference in references:
        stops = (reference or {}).get("scaleDependentSizeVariation") or []
        base = _cim_size((reference or {}).get("symbol"))
        if len(stops) >= 2 and base > 0:
            found.append(sorted([float(s["scale"]), round(float(s["size"]) / base * 100, 4)] for s in stops))
        else:
            found.append(None)
    usable = [item for item in found if item]
    if not usable:
        return None, []
    notes = []
    if any(item != usable[0] for item in found):
        notes.append(tr("tamaño por escala: las clases tenían paradas distintas y se usan las de la primera para todas"))
    return {"enabled": True, "mode": PERCENT, "stops": usable[0]}, notes
