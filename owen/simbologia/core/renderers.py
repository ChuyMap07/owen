"""Construcción de renderizadores nativos de QGIS a partir de la configuración estilo ArcGIS Pro.

Siempre se generan renderizadores *nativos* (único, categorizado, graduado…): el proyecto
sigue funcionando y se ve igual aunque el plugin no esté instalado.
"""

import random

from qgis.PyQt.QtGui import QColor
from qgis.core import (
    QgsCategorizedSymbolRenderer,
    QgsCentroidFillSymbolLayer,
    QgsFillSymbol,
    QgsGraduatedSymbolRenderer,
    QgsLimitedRandomColorRamp,
    QgsMarkerSymbol,
    QgsRendererCategory,
    QgsRendererRange,
    QgsSingleSymbolRenderer,
    QgsSymbol,
)

from ..compat import geometry_kind
from .classification import ramp_positions
from .expressions import EXCLUDED_VALUE, OUT_OF_RANGE_VALUE
from .class_table import is_heading
from ..i18n import tr

OTHER_VALUES_LABEL = tr("<todos los demás valores>")
EXCLUDED_LABEL = tr("<excluidos>")
OUT_OF_RANGE_LABEL = tr("<fuera de rango>")


def default_symbol(layer):
    symbol = QgsSymbol.defaultSymbol(layer.geometryType())
    if symbol is None:
        raise ValueError(tr("Esta capa no tiene geometría que simbolizar."))
    return symbol


def first_symbol(renderer):
    """Primer símbolo útil del renderizador actual (sirve de plantilla al cambiar de tipo)."""
    if renderer is None:
        return None
    if isinstance(renderer, QgsSingleSymbolRenderer):
        return renderer.symbol().clone() if renderer.symbol() else None
    if isinstance(renderer, QgsCategorizedSymbolRenderer):
        # Los encabezados de clases llevan un símbolo apagado: no sirven de plantilla.
        # ``categories`` se guarda: si se libera antes de clonar, QGIS se cierra.
        categories = renderer.categories()
        symbols = [c.symbol() for c in categories if c.symbol() and not is_heading(c.value())]
    else:
        symbols = renderer.symbols(_empty_context())
    return symbols[0].clone() if symbols else None


def _empty_context():
    from qgis.core import QgsRenderContext

    return QgsRenderContext()


def ramp_colors(ramp, count, critical=None):
    """``count`` colores tomados de una rampa de QGIS (incluida la de colores aleatorios).

    ``critical``: índice de la clase del corte crítico (ver :func:`classification.ramp_positions`)."""
    if count <= 0:
        return []
    if ramp is None:
        return random_colors(count)
    ramp = ramp.clone()
    if isinstance(ramp, QgsLimitedRandomColorRamp):  # aleatoria con límites: un color propio por clase
        ramp.setCount(count)
        ramp.updateColors()
        return [QColor(ramp.color((i + 0.5) / count)) for i in range(count)]
    if hasattr(ramp, "setTotalColorRampCount"):
        ramp.setTotalColorRampCount(count)
    if count == 1:
        return [QColor(ramp.color(0.0))]
    return [QColor(ramp.color(position)) for position in ramp_positions(count, critical)]


def random_colors(count, seed=7):
    """Colores aleatorios pero reproducibles (mismo resultado en cada ejecución)."""
    rng = random.Random(seed)
    colors = []
    for _ in range(count):
        color = QColor()
        color.setHsv(rng.randrange(0, 360), rng.randrange(70, 180), rng.randrange(170, 245))
        colors.append(color)
    return colors


def colored(symbol, color):
    result = symbol.clone()
    result.setColor(color)
    return result


# ---------------------------------------------------------------------------
# Símbolo único
# ---------------------------------------------------------------------------

def build_single_symbol(symbol):
    return QgsSingleSymbolRenderer(symbol.clone())


# ---------------------------------------------------------------------------
# Valores únicos
# ---------------------------------------------------------------------------

def build_unique_values(expression, classes, other=None, ramp=None):
    """``classes``: lista de dicts ``{"values": [...], "symbol", "label", "visible"}``.

    Un grupo de varios valores se guarda como una sola categoría con una lista de
    valores (función "Agrupar valores" de ArcGIS Pro). ``other`` es ``(símbolo, etiqueta)``
    para "todos los demás valores", o ``None``.
    """
    categories = []
    for item in classes:
        values = list(item["values"])
        value = values[0] if len(values) == 1 else values
        category = QgsRendererCategory(value, item["symbol"].clone(), item.get("label", ""), item.get("visible", True))
        categories.append(category)
    if other is not None:
        symbol, label = other
        categories.append(QgsRendererCategory("", symbol.clone(), label or OTHER_VALUES_LABEL, True))
    renderer = QgsCategorizedSymbolRenderer(expression, categories)
    if ramp is not None:
        renderer.setSourceColorRamp(ramp.clone())
    return renderer


# ---------------------------------------------------------------------------
# Graduados
# ---------------------------------------------------------------------------

def build_graduated(expression, ranges, ramp=None, size_mode=False):
    """``ranges``: lista de dicts ``{"lower", "upper", "symbol", "label", "visible"}``."""
    renderer_ranges = [
        QgsRendererRange(r["lower"], r["upper"], r["symbol"].clone(), r.get("label", ""), r.get("visible", True))
        for r in ranges
    ]
    renderer = QgsGraduatedSymbolRenderer(expression, renderer_ranges)
    if ramp is not None:
        renderer.setSourceColorRamp(ramp.clone())
    if size_mode:
        _set_graduated_size_mode(renderer)
    return renderer


def special_range(value, special):
    """Clase para excluidos o fuera de rango: ``special`` es un dict ``{"symbol", "label", "visible"}``."""
    return {"lower": value, "upper": value, **special}


def split_special_ranges(ranges):
    """Separa las clases normales de las especiales → ``(normales, excluidos, fuera de rango)``."""
    normal, excluded, outside = [], None, None
    for item in ranges:
        if item.lowerValue() == item.upperValue() == EXCLUDED_VALUE:
            excluded = item
        elif item.lowerValue() == item.upperValue() == OUT_OF_RANGE_VALUE:
            outside = item
        else:
            normal.append(item)
    return normal, excluded, outside


def _set_graduated_size_mode(renderer):
    from qgis.core import Qgis

    method = getattr(getattr(Qgis, "GraduatedMethod", None), "Size", None)
    if method is None:
        method = getattr(QgsGraduatedSymbolRenderer, "GraduatedSize", None)
    if method is not None:
        renderer.setGraduatedMethod(method)


def sized_symbol(template, kind, size, background=None):
    """Símbolo de una clase de "Símbolos graduados".

    * Puntos: el marcador con el tamaño de la clase.
    * Líneas: la línea con el ancho de la clase.
    * Polígonos: como en ArcGIS Pro, un marcador en el centroide sobre un relleno de fondo.
    """
    if kind == "point":
        symbol = template.clone()
        symbol.setSize(size)
        return symbol
    if kind == "line":
        symbol = template.clone()
        symbol.setWidth(size)
        return symbol
    if kind == "polygon":
        marker = template.clone() if isinstance(template, QgsMarkerSymbol) else default_marker()
        marker.setSize(size)
        fill = background.clone() if background is not None else default_background()
        centroid = QgsCentroidFillSymbolLayer()
        centroid.setSubSymbol(marker)
        if hasattr(centroid, "setPointOnSurface"):
            centroid.setPointOnSurface(True)
        fill.appendSymbolLayer(centroid)
        return fill
    raise ValueError(tr("Tipo de geometría no compatible."))


def default_marker():
    return QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": "#4e7fb8", "outline_color": "#ffffff", "outline_width": "0.2"}
    )


def default_background():
    return QgsFillSymbol.createSimple(
        {"color": "#f1f1ee", "outline_color": "#9c9c9c", "outline_width": "0.26"}
    )


def size_marker_from(symbol):
    """Recupera el marcador de un símbolo de polígono creado por :func:`sized_symbol`."""
    for index in range(symbol.symbolLayerCount() - 1, -1, -1):
        layer = symbol.symbolLayer(index)
        if isinstance(layer, QgsCentroidFillSymbolLayer) and layer.subSymbol() is not None:
            return layer.subSymbol().clone()
    return None


def background_from(symbol):
    """El relleno de fondo de un símbolo creado por :func:`sized_symbol` (sin el marcador)."""
    result = symbol.clone()
    for index in range(result.symbolLayerCount() - 1, -1, -1):
        if isinstance(result.symbolLayer(index), QgsCentroidFillSymbolLayer):
            result.deleteSymbolLayer(index)
    if result.symbolLayerCount() == 0:
        return default_background()
    return result


def is_compatible(symbol, layer):
    kind = geometry_kind(layer)
    if symbol is None or kind is None:
        return False
    from qgis.core import QgsLineSymbol

    expected = {"point": QgsMarkerSymbol, "line": QgsLineSymbol, "polygon": QgsFillSymbol}[kind]
    return isinstance(symbol, expected)
