"""Variar la simbología por atributo (pestaña "Variar por atributo" de ArcGIS Pro).

Aplica, sobre los símbolos del renderizador principal, propiedades definidas por datos:

* **Transparencia** — porcentaje 0-100 a partir de un campo.
* **Tamaño** — puntos: tamaño; líneas: ancho; polígonos: ancho del contorno.
* **Rotación** — geográfica (desde el norte, sentido horario) o aritmética (desde el este, antihorario).
* **Color** — rampa continua a partir de un campo.
* **Desplazamiento** — X/Y (en líneas, desplazamiento perpendicular).

Todo con propiedades nativas de QGIS: funciona sin el plugin instalado.

Cada variación es un dict con al menos ``{"enabled": bool, "source": str, "is_expression": bool}``. Transparencia, tamaño y color
admiten además ``"normalization": [modo, campo]``; color, ``"target"`` (relleno, contorno o ambos en polígonos).
"""

from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsGraduatedSymbolRenderer,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsProperty,
    QgsRuleBasedRenderer,
    QgsSingleSymbolRenderer,
    QgsSizeScaleTransformer,
)

from ..compat import symbol_layer_property, symbol_property
from . import ramps
from .class_table import FILL, OUTLINE
from .expressions import NORMALIZE_NONE, value_expression
from ..i18n import tr

TRANSPARENCY = "transparency"
SIZE = "size"
ROTATION = "rotation"
COLOR = "color"
OFFSET = "offset"
KINDS = (TRANSPARENCY, SIZE, ROTATION, COLOR, OFFSET)

GEOGRAPHIC = "geographic"
ARITHMETIC = "arithmetic"

SCALE_LINEAR = "linear"
SCALE_AREA = "area"
SCALE_FLANNERY = "flannery"
#: Exponente de cada escala: tamaño = mínimo × (valor / valor mínimo) ^ exponente.
SCALE_EXPONENTS = {SCALE_LINEAR: 1.0, SCALE_AREA: 0.5, SCALE_FLANNERY: 0.57}
SCALE_TYPES = {SCALE_LINEAR: tr("Lineal"), SCALE_AREA: tr("Proporcional al área"), SCALE_FLANNERY: tr("Compensación de Flannery")}


# ---------------------------------------------------------------------------
# Propiedades
# ---------------------------------------------------------------------------

def _value(config):
    mode, field = config.get("normalization") or (NORMALIZE_NONE, None)
    return value_expression(config["source"], config.get("is_expression", False), mode, field)


def size_scale_type(name):
    """Tipo de escala para ``QgsSizeScaleTransformer`` (compatible con QGIS 3 y 4)."""
    member = {SCALE_LINEAR: "Linear", SCALE_AREA: "Area", SCALE_FLANNERY: "Flannery"}.get(name, "Linear")
    enum = getattr(QgsSizeScaleTransformer, "ScaleType", None)
    if enum is not None and hasattr(enum, member):
        return getattr(enum, member)
    return getattr(QgsSizeScaleTransformer, member)


def size_property(config, null_size):
    """Propiedad de tamaño con escala (la leyenda de tamaños de QGIS la reconoce)."""
    prop = QgsProperty.fromExpression(_value(config))
    transformer = QgsSizeScaleTransformer(
        size_scale_type(config.get("scale", SCALE_LINEAR)),
        float(config["data_min"]),
        float(config["data_max"]),
        float(config["out_min"]),
        float(config["out_max"]),
        float(null_size),
        0.5,
    )
    prop.setTransformer(transformer)
    return prop


def opacity_property(config):
    """Transparencia de ArcGIS (0 % = opaco) → opacidad de QGIS (0-100, 100 = opaco).

    Es una expresión (no un transformador) para poder combinarla con los filtros de
    visualización. ``scale_linear`` ya limita los valores al rango; los nulos quedan opacos.
    """
    value = _value(config)
    expression = (
        f"coalesce(100 - scale_linear({value}, {float(config['data_min'])!r}, {float(config['data_max'])!r}, "
        f"{float(config['out_min'])!r}, {float(config['out_max'])!r}), 100)"
    )
    return QgsProperty.fromExpression(expression)


def rotation_property(config):
    value = _value(config)
    if config.get("style", GEOGRAPHIC) == ARITHMETIC:
        # Aritmética: 0° = este, sentido antihorario. QGIS rota en sentido horario desde arriba.
        value = f"90 - ({value})"
    return QgsProperty.fromExpression(value)


def color_property(config):
    ramp = ramps.ramp_from_config(config.get("ramp"))
    expression = ramps.ramp_expression(_value(config), config["data_min"], config["data_max"], ramp)
    return QgsProperty.fromExpression(expression)


def color_targets(symbol, target=None):
    """Propiedades de color que recibe la rampa. ``target`` (relleno, contorno o ambos) solo aplica a polígonos."""
    if isinstance(symbol, QgsLineSymbol):
        return ("StrokeColor",)
    if isinstance(symbol, QgsMarkerSymbol) or target in (None, FILL):
        return ("FillColor",)
    return ("StrokeColor",) if target == OUTLINE else ("FillColor", "StrokeColor")


def offset_property(config, line=False):
    x = (config.get("x") or "").strip()
    y = (config.get("y") or "").strip()
    x_expr = f"coalesce(({x}), 0)" if x else "0"
    if line:
        return QgsProperty.fromExpression(x_expr)
    y_expr = f"coalesce(({y}), 0)" if y else "0"
    return QgsProperty.fromExpression(f"array({x_expr}, {y_expr})")


# ---------------------------------------------------------------------------
# Aplicación sobre símbolos y renderizadores
# ---------------------------------------------------------------------------

#: Propiedades que administra cada variación (para poder quitarlas al desactivarla).
_MANAGED = {
    TRANSPARENCY: (),
    SIZE: ("Size", "Width", "StrokeWidth"),
    ROTATION: ("Angle",),
    COLOR: ("FillColor", "StrokeColor"),
    OFFSET: ("Offset",),
}


def clear_symbol(symbol, kinds=KINDS):
    """Quita las propiedades definidas por datos de las variaciones indicadas."""
    empty = QgsProperty()
    if TRANSPARENCY in kinds:
        symbol.setDataDefinedProperty(symbol_property("Opacity"), empty)
    names = [name for kind in kinds for name in _MANAGED.get(kind, ())]
    for index in range(symbol.symbolLayerCount()):
        layer = symbol.symbolLayer(index)
        for name in names:
            layer.setDataDefinedProperty(symbol_layer_property(name), empty)


def strip_renderer(renderer, kinds):
    """Quita de un renderizador las variaciones que aplicó antes el plugin.

    Se usa al cargar la capa en el panel: así, al desactivar una variación, desaparece.
    """
    kinds = [k for k in kinds if k in KINDS]
    if not kinds:
        return renderer
    return for_each_symbol(renderer, lambda symbol: clear_symbol(symbol, kinds) or symbol)


def vary_symbol(symbol, kind, variations):
    """Aplica las variaciones activas a un símbolo (lo modifica en sitio)."""
    active = {key: value for key, value in (variations or {}).items() if value and value.get("enabled")}

    if TRANSPARENCY in active:
        symbol.setDataDefinedProperty(symbol_property("Opacity"), opacity_property(active[TRANSPARENCY]))

    if SIZE in active:
        if isinstance(symbol, QgsMarkerSymbol):
            symbol.setDataDefinedSize(size_property(active[SIZE], symbol.size()))
        elif isinstance(symbol, QgsLineSymbol):
            symbol.setDataDefinedWidth(size_property(active[SIZE], symbol.width()))
        else:
            for index in range(symbol.symbolLayerCount()):
                layer = symbol.symbolLayer(index)
                width = getattr(layer, "strokeWidth", lambda: 0.26)()
                layer.setDataDefinedProperty(symbol_layer_property("StrokeWidth"), size_property(active[SIZE], width))

    if ROTATION in active and isinstance(symbol, QgsMarkerSymbol):
        prop = rotation_property(active[ROTATION])
        for index in range(symbol.symbolLayerCount()):
            symbol.symbolLayer(index).setDataDefinedProperty(symbol_layer_property("Angle"), prop)

    if COLOR in active:
        prop = color_property(active[COLOR])
        for index in range(symbol.symbolLayerCount()):
            for name in color_targets(symbol, active[COLOR].get("target")):
                symbol.symbolLayer(index).setDataDefinedProperty(symbol_layer_property(name), prop)

    if OFFSET in active:
        prop = offset_property(active[OFFSET], line=isinstance(symbol, QgsLineSymbol))
        for index in range(symbol.symbolLayerCount()):
            symbol.symbolLayer(index).setDataDefinedProperty(symbol_layer_property("Offset"), prop)
    return symbol


def for_each_symbol(renderer, function):
    """Aplica ``function(símbolo) -> símbolo`` a cada símbolo del renderizador (en sitio)."""
    if isinstance(renderer, QgsSingleSymbolRenderer):
        renderer.setSymbol(function(renderer.symbol().clone()))
    elif isinstance(renderer, QgsCategorizedSymbolRenderer):
        for index, category in enumerate(renderer.categories()):
            renderer.updateCategorySymbol(index, function(category.symbol().clone()))
    elif isinstance(renderer, QgsGraduatedSymbolRenderer):
        for index, item in enumerate(renderer.ranges()):
            renderer.updateRangeSymbol(index, function(item.symbol().clone()))
    elif isinstance(renderer, QgsRuleBasedRenderer):
        for rule in renderer.rootRule().descendants():
            if rule.symbol() is not None:
                rule.setSymbol(function(rule.symbol().clone()))
    else:
        raise ValueError(tr("Este tipo de simbología no admite variaciones por atributo."))
    return renderer


def apply_to_renderer(renderer, kind, variations):
    """Aplica las variaciones activas a todos los símbolos del renderizador."""
    if not has_active(variations):
        return renderer
    for_each_symbol(renderer, lambda symbol: vary_symbol(symbol, kind, variations))

    size = (variations or {}).get(SIZE) or {}
    if size.get("enabled") and kind == "point" and hasattr(renderer, "setDataDefinedSizeLegend"):
        from qgis.core import QgsDataDefinedSizeLegend

        renderer.setDataDefinedSizeLegend(QgsDataDefinedSizeLegend())
    return renderer


def has_active(variations):
    return any(v and v.get("enabled") for v in (variations or {}).values())


def active_kinds(variations):
    return [key for key, value in (variations or {}).items() if value and value.get("enabled")]
