"""Simbologías de ArcGIS Pro que QGIS no trae como tales, construidas con renderizadores nativos.

* Símbolos proporcionales → símbolo único con tamaño definido por datos + leyenda de tamaños.
* Colores sin clasificar  → graduado con color continuo definido por datos (la leyenda
  muestra las paradas de la rampa, el mapa se pinta continuo).
* Colores bivariantes      → categorizado por la combinación de clases ``x-y``.
* Densidad de puntos      → basado en reglas: una regla de puntos aleatorios por campo.
"""

import math

from qgis.PyQt.QtGui import QColor
from qgis.core import (
    QgsCentroidFillSymbolLayer,
    QgsCategorizedSymbolRenderer,
    QgsDataDefinedSizeLegend,
    QgsFillSymbol,
    QgsGraduatedSymbolRenderer,
    QgsMarkerSymbol,
    QgsProperty,
    QgsRandomMarkerFillSymbolLayer,
    QgsRendererCategory,
    QgsRendererRange,
    QgsRuleBasedRenderer,
    QgsSingleSymbolRenderer,
)

from ..compat import symbol_layer_property, symbol_of
from . import classification as cls
from . import ramps
from .class_table import FILL, paint
from .expressions import NORMALIZE_NONE, OUT_OF_RANGE_VALUE, guarded_expression, quote_field, source_expression, value_expression
from .variation import SCALE_AREA, SCALE_EXPONENTS, SCALE_FLANNERY, SCALE_LINEAR, color_targets, size_scale_type
from ..i18n import tr

UNBOUNDED = 1e300


# ---------------------------------------------------------------------------
# Símbolos proporcionales
# ---------------------------------------------------------------------------

def proportional_size_property(expression, data_min, data_max, min_size, max_size, scale=SCALE_LINEAR):
    from qgis.core import QgsSizeScaleTransformer

    prop = QgsProperty.fromExpression(expression)
    prop.setTransformer(
        QgsSizeScaleTransformer(
            size_scale_type(scale), float(data_min), float(data_max), float(min_size), float(max_size), 0.0, 0.5
        )
    )
    return prop


MAX_SYMBOL_SIZE = 500.0

#: Unidades reales de los símbolos proporcionales: clave → (nombre, metros por unidad).
REAL_UNITS = {
    "m": (tr("Metros"), 1.0), "km": (tr("Kilómetros"), 1000.0), "ft": (tr("Pies"), 0.3048), "mi": (tr("Millas"), 1609.344),
}
#: Qué representa el dato (nombres de ``ValueRepresentations`` del CIM).
RADIUS, AREA, DISTANCE, WIDTH = "Radius", "Area", "Distance", "Width"
REPRESENTATIONS = {
    "line": {WIDTH: tr("Ancho"), DISTANCE: tr("Distancia desde el centro")},
    "point": {RADIUS: tr("Radio"), AREA: tr("Área")},
}


def unbounded_max_size(data_min, data_max, min_size, scale=SCALE_LINEAR):
    """Tamaño del valor máximo cuando no hay tope: el mínimo crece en proporción al valor, como en ArcGIS Pro."""
    if float(data_min) <= 0:
        raise ValueError(tr("Sin tamaño máximo, el mínimo del rango de datos debe ser mayor que cero."))
    return float(min_size) * (float(data_max) / float(data_min)) ** SCALE_EXPONENTS[scale]


def real_size_expression(expression, unit, representation):
    """Tamaño en metros de un símbolo cuyo dato ya es un radio, un área, una distancia o un ancho."""
    factor = REAL_UNITS[unit][1]
    if representation == AREA:
        return f"2 * sqrt(max(0, {expression}) / pi()) * {factor!r}"
    double = 2.0 if representation in (RADIUS, DISTANCE) else 1.0
    return f"max(0, {expression}) * {double * factor!r}"


def _render_meters():
    from qgis.core import Qgis, QgsUnitTypes

    enum = getattr(Qgis, "RenderUnit", None)
    if enum is not None and hasattr(enum, "MetersInMapUnits"):
        return enum.MetersInMapUnits
    return QgsUnitTypes.RenderMetersInMapUnits


def build_proportional(kind, template, expression, data_min, data_max, min_size, max_size,
                       scale=SCALE_LINEAR, background=None, legend_classes=None, real_unit=None, outside=None):
    """Símbolo único cuyo tamaño crece con el valor (sin clases), como en ArcGIS Pro.

    En polígonos se dibuja un marcador en el centroide sobre un relleno de fondo.
    ``legend_classes``: valores a mostrar en la leyenda de tamaños (``None`` = automáticos).
    ``max_size=None``: sin tope (ver :func:`unbounded_max_size`).
    ``real_unit``: ``(unidad, representación)``; el dato es una medida del terreno y se ignoran los tamaños.
    ``outside``: ``(símbolo, etiqueta)`` para los nulos y lo que quede fuera del rango. Con él se devuelve un
    renderizador por categorías de dos clases (dentro y fuera).
    """
    if real_unit:
        prop = QgsProperty.fromExpression(real_size_expression(expression, *real_unit))
    elif max_size is None:
        top = unbounded_max_size(data_min, data_max, min_size, scale)
        if top > MAX_SYMBOL_SIZE:
            raise ValueError(tr("Sin tamaño máximo, el símbolo mayor mediría {top:.0f}: baja el tamaño mínimo o fija un máximo.").format(top=top))
        prop = proportional_size_property(expression, 0.0, data_max, 0.0, top, scale)
    else:
        prop = proportional_size_property(expression, data_min, data_max, min_size, max_size, scale)
    if kind == "point":
        symbol = marker = template.clone()
        marker.setDataDefinedSize(prop)
    elif kind == "line":
        symbol = template.clone()
        symbol.setDataDefinedWidth(prop)
        if real_unit:
            symbol.setWidthUnit(_render_meters())
    elif kind == "polygon":
        marker = template.clone() if isinstance(template, QgsMarkerSymbol) else QgsMarkerSymbol()
        marker.setDataDefinedSize(prop)
        symbol = background.clone() if background is not None else QgsFillSymbol()
    else:
        raise ValueError(tr("Tipo de geometría no compatible."))
    if real_unit and kind != "line":
        marker.setSizeUnit(_render_meters())
    if kind == "polygon":
        centroid = QgsCentroidFillSymbolLayer()
        centroid.setSubSymbol(marker)
        if hasattr(centroid, "setPointOnSurface"):
            centroid.setPointOnSurface(True)
        symbol.appendSymbolLayer(centroid)

    if outside is not None:
        value = f"({expression})"
        inside = f"{value} > 0" if real_unit else f"{value} >= {float(data_min)!r} AND {value} <= {float(data_max)!r}"
        renderer = QgsCategorizedSymbolRenderer(f"CASE WHEN {inside} THEN 1 ELSE 0 END", [
            QgsRendererCategory(1, symbol, tr("Dentro del rango")),
            QgsRendererCategory("", outside[0].clone(), outside[1]),
        ])
    else:
        renderer = QgsSingleSymbolRenderer(symbol)
    if kind == "point" and not real_unit:
        legend = QgsDataDefinedSizeLegend()
        legend_type = getattr(getattr(QgsDataDefinedSizeLegend, "LegendType", None), "LegendSeparated", None)
        legend.setLegendType(legend_type if legend_type is not None else QgsDataDefinedSizeLegend.LegendSeparated)
        if legend_classes:
            legend.setClasses([QgsDataDefinedSizeLegend.SizeClass(prop.transformer().size(v), _fmt(v)) for v in legend_classes])
        renderer.setDataDefinedSizeLegend(legend)
    return renderer


def legend_values(data_min, data_max, count):
    """``count`` valores repartidos por igual para la leyenda de tamaños (``None`` = automáticos)."""
    count = int(count or 0)
    if count < 1:
        return None
    if count == 1:
        return [float(data_max)]
    step = (float(data_max) - float(data_min)) / (count - 1)
    return [float(data_min) + step * index for index in range(count)]


def _fmt(value):
    return cls.format_number(value, 2, trim_zeros=True)


# ---------------------------------------------------------------------------
# Colores sin clasificar
# ---------------------------------------------------------------------------

def build_unclassed(template, expression, data_min, data_max, ramp, legend_stops=5, decimals=2, kind="polygon",
                    target=FILL, outside=None):
    """Color continuo según el valor.

    Se usa un renderizador graduado solo para la leyenda: cada clase tiene como color fijo el
    de su parada en la rampa (lo que se ve en la leyenda), y todas comparten la misma
    expresión de color continuo (lo que se ve en el mapa).

    ``target``: en polígonos, si la rampa pinta el relleno, el contorno o ambos. ``outside``:
    ``(símbolo, etiqueta)`` para los nulos y los valores fuera del rango (si no, toman el color del extremo
    y los nulos no se dibujan).
    """
    if float(data_max) < float(data_min):
        raise ValueError(tr("El valor máximo debe ser mayor que el mínimo."))
    color_expression = ramps.ramp_expression(expression, data_min, data_max, ramp)
    stops = max(2, int(legend_stops))
    values = [float(data_min) + (float(data_max) - float(data_min)) * i / (stops - 1) for i in range(stops)]

    ranges = []
    for index, value in enumerate(values):
        symbol = paint(template, ramps.ramp_color_at(ramp, index / (stops - 1)), target)
        prop = QgsProperty.fromExpression(color_expression)
        for layer_index in range(symbol.symbolLayerCount()):
            for name in color_targets(symbol, target):
                symbol.symbolLayer(layer_index).setDataDefinedProperty(symbol_layer_property(name), prop)
        first, last = (-UNBOUNDED, UNBOUNDED) if outside is None else (values[0], values[-1])
        lower = first if index == 0 else (values[index - 1] + value) / 2
        upper = last if index == stops - 1 else (value + values[index + 1]) / 2
        ranges.append(QgsRendererRange(lower, upper, symbol, cls.format_number(value, decimals)))

    if outside is not None:
        ranges.append(QgsRendererRange(OUT_OF_RANGE_VALUE, OUT_OF_RANGE_VALUE, outside[0].clone(), outside[1]))
        expression = guarded_expression(expression, limits=(data_min, data_max))
    renderer = QgsGraduatedSymbolRenderer(expression, ranges)
    renderer.setSourceColorRamp(ramp.clone())
    return renderer


# ---------------------------------------------------------------------------
# Colores bivariantes
# ---------------------------------------------------------------------------

#: Esquemas de 4 esquinas: (bajo-bajo, x alto, y alto, alto-alto).
BIVARIATE_SCHEMES = {
    "turquesa_magenta": (tr("Turquesa / magenta"), ("#e8e8e8", "#5ac8c8", "#be64ac", "#3b4994")),
    "rojo_azul": (tr("Rojo / azul"), ("#e8e8e8", "#c85a5a", "#64acbe", "#574249")),
    "azul_verde": (tr("Azul / verde"), ("#e8e8e8", "#6c83b5", "#73ae80", "#2a5a5b")),
    "ocre_morado": (tr("Ocre / morado"), ("#e8e8e8", "#c8b35a", "#9972af", "#804d36")),
}

LEVEL_NAMES = {
    2: (tr("bajo"), tr("alto")),
    3: (tr("bajo"), tr("medio"), tr("alto")),
    4: (tr("bajo"), tr("medio-bajo"), tr("medio-alto"), tr("alto")),
}


def bivariate_color(scheme, x_index, y_index, count):
    """Interpolación bilineal entre las 4 esquinas del esquema."""
    corners = [QColor(c) for c in BIVARIATE_SCHEMES[scheme][1]]
    low, x_high, y_high, high = corners
    tx = x_index / (count - 1) if count > 1 else 0
    ty = y_index / (count - 1) if count > 1 else 0

    def channel(name):
        value = (
            getattr(low, name)() * (1 - tx) * (1 - ty)
            + getattr(x_high, name)() * tx * (1 - ty)
            + getattr(y_high, name)() * (1 - tx) * ty
            + getattr(high, name)() * tx * ty
        )
        return max(0, min(255, round(value)))

    return QColor(channel("red"), channel("green"), channel("blue"))


def class_case_expression(expression, breaks):
    """``CASE`` que devuelve 1..n según los límites superiores ``breaks``."""
    parts = [f"CASE WHEN ({expression}) IS NULL THEN NULL"]
    for index, upper in enumerate(breaks[:-1], start=1):
        parts.append(f"WHEN ({expression}) <= {float(upper)!r} THEN {index}")
    parts.append(f"ELSE {len(breaks)} END")
    return " ".join(parts)


def bivariate_expression(x_expression, x_breaks, y_expression, y_breaks):
    x_case = class_case_expression(x_expression, x_breaks)
    y_case = class_case_expression(y_expression, y_breaks)
    return f"concat({x_case}, '-', {y_case})"


def build_bivariate(template, x_expression, x_breaks, y_expression, y_breaks, scheme, x_name="X", y_name="Y",
                    colors=None, outside=None):
    """Renderizador categorizado con una clase por celda de la cuadrícula (n × n).

    ``colors``: colores propios ``{(índice x, índice y): color}`` que sustituyen a los del esquema.
    ``outside``: ``(símbolo, etiqueta)`` para las entidades sin alguno de los dos valores.
    """
    count = len(x_breaks)
    if count != len(y_breaks) or count < 2:
        raise ValueError(tr("Los dos campos deben tener el mismo número de clases (al menos 2)."))
    names = LEVEL_NAMES.get(count) or tuple(str(i + 1) for i in range(count))
    categories = []
    # Orden: de alto-alto a bajo-bajo por filas, como se lee la cuadrícula de ArcGIS Pro.
    for y_index in reversed(range(count)):
        for x_index in range(count):
            symbol = template.clone()
            custom = (colors or {}).get((x_index, y_index))
            symbol.setColor(QColor(custom) if custom else bivariate_color(scheme, x_index, y_index, count))
            label = f"{x_name} {names[x_index]} · {y_name} {names[y_index]}"
            categories.append(QgsRendererCategory(f"{x_index + 1}-{y_index + 1}", symbol, label))
    if outside is not None:
        categories.append(QgsRendererCategory("", outside[0].clone(), outside[1]))
    return QgsCategorizedSymbolRenderer(bivariate_expression(x_expression, x_breaks, y_expression, y_breaks), categories)


# ---------------------------------------------------------------------------
# Densidad de puntos
# ---------------------------------------------------------------------------

def _absolute_method():
    from qgis.core import Qgis

    enum = getattr(Qgis, "PointCountMethod", None)
    if enum is not None:
        return enum.Absolute
    return QgsRandomMarkerFillSymbolLayer.Absolute


DENSITY_FIXED = "fixed"
DENSITY_SIZE = "size"
DENSITY_VALUE = "value"
DENSITY_BOTH = "both"
DENSITY_MODES = {
    DENSITY_FIXED: tr("No (tamaño y valor fijos)"),
    DENSITY_SIZE: tr("Cambiar el tamaño del punto"),
    DENSITY_VALUE: tr("Cambiar el valor del punto"),
    DENSITY_BOTH: tr("Cambiar tamaño y valor"),
}
#: Tope de puntos por entidad y campo: al acercarse mucho, "cambiar el valor" pediría millones.
MAX_DOTS = 50000


def item_expression(item):
    """Expresión de una fila ``{"field", "is_expression"}`` de densidad de puntos o gráficos."""
    return source_expression(item["field"], item.get("is_expression", False))


def item_label(item):
    return item.get("label") or item["field"]


def normalized_items(items, normalization=None):
    """Las mismas filas con cada valor dividido por el campo de ``normalization`` (``[modo, campo]``); conservan etiqueta y color."""
    mode, field = normalization or (NORMALIZE_NONE, None)
    if mode in (None, NORMALIZE_NONE):
        return items
    return [{**item, "field": value_expression(item["field"], item.get("is_expression", False), mode, field), "is_expression": True,
             "label": item_label(item)} for item in items]


def density_factors(mode, reference_scale):
    """Expresiones ``(factor de tamaño, factor de cantidad)`` que mantienen la proporción de tinta al cambiar de escala.

    En pantalla el área de un polígono crece con (referencia / escala)²; el área cubierta por los puntos debe crecer igual.
    """
    if mode == DENSITY_FIXED:
        return None, None
    if float(reference_scale or 0) <= 0:
        raise ValueError(tr("Indica la escala de referencia para mantener la densidad."))
    ratio = f"({float(reference_scale)!r} / coalesce(nullif(@map_scale, 0), {float(reference_scale)!r}))"
    return {DENSITY_SIZE: (ratio, None), DENSITY_VALUE: (None, f"{ratio} ^ 2"), DENSITY_BOTH: (f"sqrt({ratio})", ratio)}[mode]


MASK_OUTSIDE = "outside"
MASK_INSIDE = "inside"
MASK_MODES = {MASK_OUTSIDE: tr("Fuera de la máscara"), MASK_INSIDE: tr("Solo dentro de la máscara")}


def dot_mask_expression(layer, mask_id, mode=MASK_OUTSIDE):
    """Parte de cada polígono donde caben los puntos. La cantidad no cambia: se reparten en el área que queda."""
    from . import masking

    config = {"enabled": True, "sources": [mask_id]}
    masking.validate(layer, config)
    mask = masking.mask_geometry_expression(layer, config)
    if mode == MASK_INSIDE:
        return f"intersection($geometry, {mask})"
    return f"with_variable('sa_mascara', {mask}, if(@sa_mascara IS NULL, $geometry, difference($geometry, @sa_mascara)))"


def _confined(layer, expression):
    """Envuelve una capa de relleno para que use la geometría de ``expression``."""
    from qgis.core import QgsGeometryGeneratorSymbolLayer

    symbol = QgsFillSymbol()
    symbol.changeSymbolLayer(0, layer)
    generator = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": expression, "SymbolType": "Fill"})
    generator.setSubSymbol(symbol)
    return generator


def dot_layer(field, color, dot_value, dot_size, seed, is_expression=False, density=DENSITY_FIXED, reference_scale=0, confine=None):
    """Capa de relleno con un punto aleatorio por cada ``dot_value`` unidades del campo.

    ``confine``: expresión de :func:`dot_mask_expression`, o ``None`` para usar el polígono entero.
    """
    size_factor, count_factor = density_factors(density, reference_scale)
    marker = QgsMarkerSymbol.createSimple({"name": "circle", "color": QColor(color).name(), "outline_style": "no"})
    marker.setSize(float(dot_size))
    if size_factor:
        marker.setDataDefinedSize(QgsProperty.fromExpression(f"{float(dot_size)!r} * {size_factor}"))
    layer = QgsRandomMarkerFillSymbolLayer(1, _absolute_method(), 250.0, int(seed))
    layer.setSubSymbol(marker)
    layer.setClipPoints(True)
    count = f"coalesce({source_expression(field, is_expression)}, 0) / {float(dot_value)!r}"
    if count_factor:
        count = f"{count} * {count_factor}"
    layer.setDataDefinedProperty(symbol_layer_property("PointCount"), QgsProperty.fromExpression(f"clamp(0, round({count}), {MAX_DOTS})"))
    return _confined(layer, confine) if confine else layer


def build_dot_density(fields, dot_value, dot_size, background, dot_name="", unit="", seed=1000,
                      density=DENSITY_FIXED, reference_scale=0, confine=None):
    """``fields``: lista de ``{"field", "color", "label", "is_expression"}``. Un punto representa ``dot_value`` unidades.

    Se usa un renderizador basado en reglas (todas activas) para que la leyenda muestre
    cada campo con su color, más el fondo. ``dot_name`` y ``unit`` son los textos de la leyenda
    ("1 punto = 100 personas"); ``density`` y ``reference_scale``, ver :func:`density_factors`; ``confine``, :func:`dot_mask_expression`.
    """
    if float(dot_value) <= 0:
        raise ValueError(tr("El valor de cada punto debe ser mayor que cero."))
    if not fields:
        raise ValueError(tr("Agrega al menos un campo."))
    root = QgsRuleBasedRenderer.Rule(None)
    background_rule = QgsRuleBasedRenderer.Rule(background.clone(), 0, 0, "", tr("Fondo"))
    root.appendChild(background_rule)
    value_text = f"{cls.format_number(float(dot_value), 2, trim_zeros=True)} {unit or ''}".strip()
    for index, item in enumerate(fields):
        symbol = QgsFillSymbol()
        symbol.deleteSymbolLayer(0)
        symbol.appendSymbolLayer(dot_layer(item["field"], item["color"], dot_value, dot_size, int(seed) + index,
                                           item.get("is_expression", False), density, reference_scale, confine))
        label = f"{item_label(item)} (1 {dot_name or tr('punto')} = {value_text})"
        root.appendChild(QgsRuleBasedRenderer.Rule(symbol, 0, 0, "", label))
    return QgsRuleBasedRenderer(root)


def suggested_dot_value(values, target_dots=50):
    """Valor por punto "redondo" para que el polígono típico tenga unos ``target_dots`` puntos."""
    clean = sorted(v for v in cls.clean_values(values) if v > 0)
    if not clean:
        return 1.0
    median = clean[len(clean) // 2]
    return cls.suggested_interval([0, median], target_dots)


# ---------------------------------------------------------------------------
# Mapa de calor
# ---------------------------------------------------------------------------

def build_heatmap(ramp, radius=10.0, weight_expression=None, maximum=0.0, quality=3,
                  reference_scale=0, labels=None):
    """Mapa de calor de densidad de puntos (solo capas de puntos).

    ``radius`` en milímetros; ``maximum`` = 0 calcula el máximo automáticamente;
    ``quality`` de 1 (mejor) a 5 (más rápido). ``reference_scale``: escala a la que el radio mide eso en
    pantalla; el radio queda fijo en el terreno. ``labels``: ``(mínimo, máximo)`` de la leyenda, si QGIS los admite.
    """
    from qgis.core import QgsHeatmapRenderer

    from .aggregation import render_unit_millimeters

    if ramp is None:
        raise ValueError(tr("Elige un esquema de color."))
    renderer = QgsHeatmapRenderer()
    renderer.setColorRamp(ramp.clone())
    if float(reference_scale or 0) > 0:
        renderer.setRadius(float(radius) / 1000.0 * float(reference_scale))
        renderer.setRadiusUnit(_render_meters())
    else:
        renderer.setRadius(float(radius))
        renderer.setRadiusUnit(render_unit_millimeters())
    renderer.setMaximumValue(float(maximum or 0))
    renderer.setRenderQuality(int(quality))
    if weight_expression:
        renderer.setWeightExpression(weight_expression)
    if labels and any(labels) and heatmap_has_legend():
        from qgis.core import QgsColorRampLegendNodeSettings

        settings = QgsColorRampLegendNodeSettings()
        settings.setMinimumLabel(labels[0] or "")
        settings.setMaximumLabel(labels[1] or "")
        renderer.setLegendSettings(settings)
    return renderer


def heatmap_has_legend():
    """Las versiones recientes de QGIS muestran la rampa del mapa de calor en la leyenda; las anteriores no."""
    from qgis.core import QgsHeatmapRenderer

    return hasattr(QgsHeatmapRenderer, "setLegendSettings")


# ---------------------------------------------------------------------------
# Gráficos (diagramas)
# ---------------------------------------------------------------------------

CHART_PIE = "pie"
CHART_BAR = "bar"
CHART_STACKED = "stacked"
CHART_TYPES = {CHART_BAR: tr("Gráfico de barras"), CHART_PIE: tr("Gráfico circular"), CHART_STACKED: tr("Gráfico apilado")}


OTHER_SLICES_LABEL, INVALID_PIE_LABEL = tr("Otros valores"), "<Invalid>"  # textos de ArcGIS Pro
LEGEND_COLOR = "#6e6e6e"  # contorno y línea de la leyenda de tamaño
OTHER_SLICES_COLOR, INVALID_PIE_COLOR = "#b2b2b2", "#ffffff"


def pie_slices(slices, threshold=None, other=None, invalid=None):
    """Agrega a ``[(expresión, color, etiqueta)]`` las porciones «Otros valores» y «valores no válidos»."""
    values = [f"max(0, coalesce({expression}, 0))" for expression, _, _ in slices]
    total = " + ".join(values)
    result = list(slices)
    if threshold is not None:
        if not 0 <= float(threshold) <= 100:
            raise ValueError(tr("El umbral de las porciones va de 0 a 100 %."))
        limit = f"({total}) * {float(threshold) / 100!r}"
        result = [(f"CASE WHEN {value} < {limit} THEN 0 ELSE {value} END", color, label)
                  for value, (_, color, label) in zip(values, slices)]
        result.append((" + ".join(f"CASE WHEN {value} < {limit} THEN {value} ELSE 0 END" for value in values), *other))
    if invalid is not None:
        if threshold is None:  # un negativo no debe restarle al pastel liso
            result = [(value, color, label) for value, (_, color, label) in zip(values, slices)]
        result.append((f"CASE WHEN {total} > 0 THEN 0 ELSE 1 END", *invalid))
    return result


def _diagram(chart_type):
    from qgis import core

    names = {CHART_PIE: "QgsPieDiagram", CHART_BAR: "QgsHistogramDiagram", CHART_STACKED: "QgsStackedBarDiagram"}
    klass = getattr(core, names.get(chart_type, ""), None)
    if klass is None:
        raise ValueError(tr("Esta versión de QGIS no tiene ese tipo de gráfico."))
    return klass()


def build_diagram_renderer(chart_type, fields, size=8.0, scaled=False, min_size=4.0, max_size=16.0,
                           max_total=None, outline="#ffffff", opacity=1.0, max_value=None, size_expression=None,
                           min_total=0.0, flannery=False, outline_width=0.2, start_angle=0, clockwise=False,
                           horizontal=False, bar_width=0.0, spacing=0.0, show_axis=False, slice_threshold=None,
                           threshold_color=OTHER_SLICES_COLOR, threshold_label=OTHER_SLICES_LABEL, show_invalid=False,
                           invalid_color=INVALID_PIE_COLOR, invalid_label=INVALID_PIE_LABEL, normalization=None,
                           size_legend=False, legend_outline=LEGEND_COLOR, legend_leader=LEGEND_COLOR, legend_title=""):
    """Diagramas de QGIS configurados como los gráficos de ArcGIS Pro.

    ``fields``: lista de ``{"field", "color", "label", "is_expression"}``. Con ``scaled`` el tamaño crece con
    ``size_expression`` (``None`` = la suma de los campos), de ``min_size`` en ``min_total`` a ``max_size`` en
    ``max_total``. ``max_size=None``: sin tope, el mínimo crece en proporción al valor. En los pasteles crece el
    área, o con ``flannery`` se compensa su apariencia. ``bar_width`` = 0: ancho automático. ``start_angle``: grados
    desde la derecha, en sentido antihorario.

    En las barras el largo siempre es proporcional al valor: ``max_value`` (el mayor valor de
    los campos) mide ``size`` (o ``max_size``). La escala se fija de forma explícita porque el
    valor por defecto cambia entre versiones de QGIS (en QGIS 4 las barras no se dibujaban).

    Solo pasteles: las porciones menores que ``slice_threshold`` (% del total) se juntan en una, y con
    ``show_invalid`` se dibuja un pastel liso donde ningún campo es mayor que cero.

    ``normalization``: ``[modo, campo]``, ver :func:`normalized_items`; ``max_value`` y ``size_expression`` ya deben
    venir normalizados. ``size_legend``: grupo de la leyenda con el tamaño de tres valores (nada si el tamaño es fijo).
    """
    from qgis.PyQt.QtCore import QSizeF
    from qgis.core import QgsDiagramSettings, QgsLinearlyInterpolatedDiagramRenderer, QgsSingleCategoryDiagramRenderer

    from .aggregation import render_unit_millimeters

    if not fields:
        raise ValueError(tr("Agrega al menos un campo al gráfico."))
    fields = normalized_items(fields, normalization)
    settings = QgsDiagramSettings()
    settings.enabled = True
    slices = [(item_expression(item), item["color"], item_label(item)) for item in fields]
    if chart_type == CHART_PIE:
        slices = pie_slices(slices, slice_threshold, (threshold_color, threshold_label), (invalid_color, invalid_label) if show_invalid else None)
    settings.categoryAttributes = [expression for expression, _, _ in slices]
    settings.categoryColors = [QColor(color) for _, color, _ in slices]
    settings.categoryLabels = [label for _, _, label in slices]
    settings.sizeType = render_unit_millimeters()
    settings.lineSizeUnit = render_unit_millimeters()
    settings.penColor = QColor(outline)
    settings.penWidth = float(outline_width)
    if float(outline_width) <= 0:
        settings.penColor = QColor(0, 0, 0, 0)  # un ancho 0 dibujaría la línea más fina, no ninguna
    settings.rotationOffset = float(start_angle)
    directions = getattr(QgsDiagramSettings, "Direction", QgsDiagramSettings)
    settings.setDirection(directions.Clockwise if clockwise else directions.Counterclockwise)
    orientations = getattr(QgsDiagramSettings, "DiagramOrientation", QgsDiagramSettings)
    if chart_type == CHART_STACKED:  # ArcGIS pone el primer campo arriba de la barra apilada
        settings.diagramOrientation = orientations.Right if horizontal else orientations.Down
    else:
        settings.diagramOrientation = orientations.Right if horizontal else orientations.Up
    settings.setSpacing(float(spacing))
    settings.setSpacingUnit(render_unit_millimeters())
    settings.setShowAxis(bool(show_axis))
    settings.opacity = float(opacity)
    is_pie = chart_type == CHART_PIE
    # Con tamaño máximo, ArcGIS Pro interpola el diámetro en línea recta entre los dos tamaños.
    settings.scaleByArea = is_pie and not flannery and max_size is None
    if chart_type == CHART_STACKED:
        settings.barWidth = max(1.0, float(size) * 0.4)  # una sola barra con todos los campos
    else:
        settings.barWidth = max(1.0, float(size) / max(1, len(fields)) * 0.8)
    if float(bar_width) > 0:
        settings.barWidth = float(bar_width)
    settings.size = QSizeF(float(size), float(size))

    diagram = _diagram(chart_type)
    if chart_type == CHART_BAR:
        longest = float(max_size if scaled and max_size is not None else size)
        renderer = QgsLinearlyInterpolatedDiagramRenderer()
        renderer.setDiagram(diagram)
        renderer.setDiagramSettings(settings)
        renderer.setClassificationAttributeIsExpression(True)
        renderer.setClassificationAttributeExpression(
            "max(" + ", ".join(f"coalesce({item_expression(item)}, 0)" for item in fields) + ")"
        )
        renderer.setLowerValue(0.0)
        renderer.setUpperValue(float(max_value or 1.0))
        renderer.setLowerSize(QSizeF(0.0, 0.0))
        renderer.setUpperSize(QSizeF(longest, longest))
        legend_values = legend_steps(0.0, float(max_value or 1.0))
        legend_shape = (settings.barWidth, longest)
    elif scaled:
        total = size_expression or sum_expression(fields)
        low, high = float(min_total or 0), float(max_total or 1.0)
        legend_values = legend_steps(low, high)
        legend_shape = (settings.barWidth, float(max_size or min_size)) if chart_type == CHART_STACKED else None
        lower_size, upper_size = float(min_size), max_size
        if max_size is None:
            scale = (SCALE_FLANNERY if flannery else SCALE_AREA) if is_pie else SCALE_LINEAR
            upper_size = unbounded_max_size(low, high, min_size, scale)
            if upper_size > MAX_SYMBOL_SIZE:
                raise ValueError(tr("Sin tamaño máximo, el gráfico mayor mediría {upper_size:.0f} mm: baja el tamaño mínimo o fija un máximo.").format(upper_size=upper_size))
            low, lower_size = 0.0, 0.0
        if high <= low:
            raise ValueError(tr("Tamaño de los gráficos: el valor máximo debe ser mayor que el mínimo."))
        if is_pie and flannery and max_size is None:
            exponent = SCALE_EXPONENTS[SCALE_FLANNERY]
            total = f"max(0, {total}) ^ {exponent!r}"
            low, high = max(0.0, low) ** exponent, high ** exponent
            legend_values = [(value ** exponent, text) for value, text in legend_values]
        renderer = QgsLinearlyInterpolatedDiagramRenderer()
        renderer.setDiagram(diagram)
        renderer.setDiagramSettings(settings)
        renderer.setClassificationAttributeIsExpression(True)
        renderer.setClassificationAttributeExpression(total)
        renderer.setLowerValue(low)
        renderer.setUpperValue(high)
        renderer.setLowerSize(QSizeF(lower_size, lower_size))
        renderer.setUpperSize(QSizeF(float(upper_size), float(upper_size)))
    else:
        renderer = QgsSingleCategoryDiagramRenderer()
        renderer.setDiagram(diagram)
        renderer.setDiagramSettings(settings)
        size_legend = False
    if size_legend:
        renderer.setDataDefinedSizeLegend(chart_size_legend(legend_values, legend_shape, legend_outline, legend_leader, legend_title))
    return renderer


def legend_steps(low, high):
    """``[(valor, texto)]`` de la leyenda de tamaño: hasta tres valores redondos entre ``low`` y ``high``."""
    if high <= 0:
        return []
    unit = 10.0 ** (math.floor(math.log10(high)) - 1)
    top = math.floor(high / unit + 1e-9) * unit
    values = [v for v in (top, top / 2, top / 5) if v >= low] or [high]
    return [(v, f"{round(v, 10):,.10g}") for v in values]


def chart_size_legend(values, bar, outline, leader, title=""):
    """Leyenda de tamaño: círculos (``bar=None``) o barras ``(ancho, largo)`` encimados, con una línea hasta su valor."""
    from qgis.core import QgsEllipseSymbolLayer, QgsLineSymbol, QgsMarkerSymbol

    if bar is None:
        symbol = QgsMarkerSymbol.createSimple({"color": "0,0,0,0", "outline_color": QColor(outline).name(), "outline_width": "0.2"})
    else:
        width, length = bar
        symbol = symbol_of(QgsMarkerSymbol, [QgsEllipseSymbolLayer.create({
            "symbol_name": "rectangle", "symbol_width": str(width), "symbol_height": str(length), "size": str(length), "color": "0,0,0,0",
            "outline_color": QColor(outline).name(), "outline_width": "0.2"})])
    legend = QgsDataDefinedSizeLegend()
    legend.setLegendType(getattr(QgsDataDefinedSizeLegend, "LegendType", QgsDataDefinedSizeLegend).LegendCollapsed)
    legend.setSymbol(symbol)
    legend.setLineSymbol(QgsLineSymbol.createSimple({"color": QColor(leader).name(), "width": "0.2"}))
    legend.setTitle(title or "")
    legend.setClasses([QgsDataDefinedSizeLegend.SizeClass(value, text) for value, text in values])
    return legend


def sum_expression(fields):
    return " + ".join(f"coalesce({item_expression(item)}, 0)" for item in fields)


def apply_charts(layer, renderer, avoid_overlap=None):
    """``avoid_overlap``: ocultar los gráficos que se encimarían (``None`` = lo guardado en la capa)."""
    from qgis.core import QgsDiagramLayerSettings

    from .state import load_config

    if avoid_overlap is None:
        avoid_overlap = bool(load_config(layer).get("avoid_overlap"))

    settings = QgsDiagramLayerSettings()
    placement = getattr(QgsDiagramLayerSettings, "OverPoint", None)
    if placement is None:
        placement = QgsDiagramLayerSettings.Placement.OverPoint
    settings.setPlacement(placement)
    settings.setShowAllDiagrams(not avoid_overlap)
    layer.setDiagramLayerSettings(settings)
    layer.setDiagramRenderer(renderer)


def remove_charts(layer):
    layer.setDiagramRenderer(None)
