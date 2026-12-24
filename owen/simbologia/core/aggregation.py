"""Agregación de puntos: agrupamiento (clustering) y bins hexagonales o cuadrados.

* **Agrupamiento**: ``QgsPointClusterRenderer`` alrededor de la simbología primaria, con un
  símbolo de grupo cuyo tamaño crece con la cantidad de puntos y que muestra el recuento.
* **Bins**: QGIS no tiene bins dinámicos, así que se genera una capa nueva de hexágonos o
  cuadrados con el recuento (y suma/media de un campo) de los puntos que caen en cada celda,
  ya simbolizada con colores graduados. Las celdas están alineadas a una cuadrícula fija
  (origen 0,0), así que con el mismo tamaño de celda siempre salen iguales.
"""

import math

from qgis.PyQt.QtGui import QColor
from qgis.core import (
    QgsFeature,
    QgsField,
    QgsFields,
    QgsFontMarkerSymbolLayer,
    QgsGeometry,
    QgsGradientColorRamp,
    QgsMarkerSymbol,
    QgsPointClusterRenderer,
    QgsPointXY,
    QgsProperty,
    QgsVectorLayer,
)

from ..compat import field_type, is_null, python_value, symbol_layer_property
from . import classification as cls
from . import renderers
from ..i18n import tr

HEXAGON = "hexagon"
SQUARE = "square"
SHAPES = {HEXAGON: tr("Hexágonos"), SQUARE: tr("Cuadrados")}


# ---------------------------------------------------------------------------
# Agrupamiento
# ---------------------------------------------------------------------------

def render_unit_millimeters():
    from qgis.core import Qgis, QgsUnitTypes

    enum = getattr(Qgis, "RenderUnit", None)
    if enum is not None and hasattr(enum, "Millimeters"):
        return enum.Millimeters
    return QgsUnitTypes.RenderMillimeters


def cluster_symbol(color="#3a6ea5", min_size=5.0, max_size=12.0, show_count=True):
    """Círculo cuyo tamaño crece con el logaritmo del número de puntos, con el recuento encima."""
    circle = QgsMarkerSymbol.createSimple(
        {"name": "circle", "color": QColor(color).name(), "outline_color": "#ffffff", "outline_width": "0.4"}
    )
    size = f"min({float(max_size)!r}, {float(min_size)!r} + ({float(max_size) - float(min_size)!r}) * log10(@cluster_size) / 2)"
    circle.setDataDefinedSize(QgsProperty.fromExpression(size))
    if show_count:
        text = QgsFontMarkerSymbolLayer()
        text.setColor(QColor("#ffffff"))
        text.setDataDefinedProperty(symbol_layer_property("Character"), QgsProperty.fromExpression("@cluster_size"))
        text.setDataDefinedProperty(symbol_layer_property("Size"), QgsProperty.fromExpression(f"({size}) * 0.5"))
        circle.appendSymbolLayer(text)
    return circle


def wrap_cluster(renderer, config):
    """Envuelve el renderizador primario en un agrupamiento de puntos."""
    cluster = QgsPointClusterRenderer()
    cluster.setEmbeddedRenderer(renderer.clone())
    cluster.setTolerance(float(config.get("tolerance", 6.0)))
    cluster.setToleranceUnit(render_unit_millimeters())
    cluster.setClusterSymbol(
        cluster_symbol(
            config.get("color", "#3a6ea5"),
            config.get("min_size", 5.0),
            config.get("max_size", 12.0),
            config.get("show_count", True),
        )
    )
    return cluster


def unwrap(renderer):
    """``(renderizador primario, es_agrupamiento)``."""
    if isinstance(renderer, QgsPointClusterRenderer) and renderer.embeddedRenderer() is not None:
        return renderer.embeddedRenderer().clone(), True
    return renderer, False


# ---------------------------------------------------------------------------
# Bins
# ---------------------------------------------------------------------------

def hex_cell(x, y, cell_size):
    """Celda hexagonal (axial ``q, r``) que contiene el punto. ``cell_size`` = distancia entre centros."""
    radius = cell_size / math.sqrt(3)
    q = (math.sqrt(3) / 3 * x - y / 3) / radius
    r = (2 / 3 * y) / radius
    # Redondeo en coordenadas cúbicas.
    cx, cz = q, r
    cy = -cx - cz
    rx, ry, rz = round(cx), round(cy), round(cz)
    dx, dy, dz = abs(rx - cx), abs(ry - cy), abs(rz - cz)
    if dx > dy and dx > dz:
        rx = -ry - rz
    elif dy > dz:
        ry = -rx - rz
    else:
        rz = -rx - ry
    return int(rx), int(rz)


def hex_polygon(q, r, cell_size):
    radius = cell_size / math.sqrt(3)
    cx = radius * math.sqrt(3) * (q + r / 2)
    cy = radius * 1.5 * r
    points = []
    for i in range(6):
        angle = math.radians(60 * i - 30)
        points.append(QgsPointXY(cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return QgsGeometry.fromPolygonXY([points + [points[0]]])


def square_cell(x, y, cell_size):
    return math.floor(x / cell_size), math.floor(y / cell_size)


def square_polygon(i, j, cell_size):
    x0, y0 = i * cell_size, j * cell_size
    points = [QgsPointXY(x0, y0), QgsPointXY(x0 + cell_size, y0), QgsPointXY(x0 + cell_size, y0 + cell_size), QgsPointXY(x0, y0 + cell_size)]
    return QgsGeometry.fromPolygonXY([points + [points[0]]])


def suggested_cell_size(layer, cells_across=30):
    extent = layer.extent()
    span = max(extent.width(), extent.height())
    if span <= 0:
        return 1.0
    return cls.suggested_interval([0, span], cells_across)


def create_bins(layer, shape=HEXAGON, cell_size=None, stat_field=None, name=None):
    """Crea una capa en memoria con las celdas que contienen puntos de ``layer``."""
    from ..compat import geometry_kind

    if geometry_kind(layer) != "point":
        raise ValueError(tr("Los bins solo están disponibles para capas de puntos."))
    cell_size = float(cell_size or suggested_cell_size(layer))
    if cell_size <= 0:
        raise ValueError(tr("El tamaño de celda debe ser mayor que cero."))
    cell_of = hex_cell if shape == HEXAGON else square_cell
    polygon_of = hex_polygon if shape == HEXAGON else square_polygon

    stat_index = layer.fields().indexFromName(stat_field) if stat_field else -1
    if stat_field and stat_index < 0:
        raise ValueError(tr("La capa no tiene el campo '{stat_field}'.").format(stat_field=stat_field))

    cells = {}
    for feature in layer.getFeatures():
        geometry = feature.geometry()
        if geometry is None or geometry.isEmpty():
            continue
        point = geometry.asPoint() if not geometry.isMultipart() else geometry.centroid().asPoint()
        key = cell_of(point.x(), point.y(), cell_size)
        entry = cells.setdefault(key, {"count": 0, "sum": 0.0, "n": 0})
        entry["count"] += 1
        if stat_index >= 0:
            value = feature.attribute(stat_index)
            if not is_null(value):
                try:
                    entry["sum"] += float(python_value(value))
                    entry["n"] += 1
                except (TypeError, ValueError):
                    pass
    if len(cells) > 200000:
        raise ValueError(tr("Saldrían demasiadas celdas. Usa un tamaño de celda mayor."))

    fields = QgsFields()
    fields.append(QgsField("conteo", field_type("Int")))
    if stat_index >= 0:
        fields.append(QgsField(f"suma_{stat_field}"[:60], field_type("Double")))
        fields.append(QgsField(f"media_{stat_field}"[:60], field_type("Double")))

    uri = f"Polygon?crs={layer.crs().authid()}" if layer.crs().authid() else "Polygon"
    shape_name = SHAPES.get(shape, shape).lower()
    output = QgsVectorLayer(uri, name or tr("{name} · bins ({shape_name})").format(name=layer.name(), shape_name=shape_name), "memory")
    if not layer.crs().authid():
        output.setCrs(layer.crs())
    provider = output.dataProvider()
    provider.addAttributes(fields)
    output.updateFields()

    features = []
    for key, entry in sorted(cells.items()):
        feature = QgsFeature(output.fields())
        attributes = [entry["count"]]
        if stat_index >= 0:
            attributes += [entry["sum"], entry["sum"] / entry["n"] if entry["n"] else None]
        feature.setAttributes(attributes)
        feature.setGeometry(polygon_of(key[0], key[1], cell_size))
        features.append(feature)
    provider.addFeatures(features)
    output.updateExtents()
    style_bins(output, "conteo")
    return output


def style_bins(layer, field, classes=5):
    """Colores graduados (cortes naturales) sobre el campo de conteo, como los bins de ArcGIS Pro."""
    values = [f[field] for f in layer.getFeatures()]
    classification = cls.natural_breaks(values, classes)
    if not classification.breaks:
        return
    ramp = QgsGradientColorRamp(QColor("#fff2b3"), QColor("#b2182b"))
    colors = renderers.ramp_colors(ramp, classification.class_count)
    template = renderers.default_symbol(layer)
    template.setColor(QColor("#ffffff"))
    labels = cls.range_labels(classification, 0)
    ranges = []
    for index, (lower, upper) in enumerate(classification.ranges()):
        symbol = renderers.colored(template, colors[index])
        symbol.symbolLayer(0).setStrokeColor(QColor(255, 255, 255, 160))
        ranges.append({"lower": lower, "upper": upper, "symbol": symbol, "label": labels[index]})
    layer.setRenderer(renderers.build_graduated(field, ranges, ramp))
    from .state import save_config

    save_config(
        layer,
        {
            "renderer": "graduated_colors",
            "source": field,
            "source_is_expression": False,
            "normalization": ["none", None],
            "method": cls.NATURAL_BREAKS,
            "classes": classification.class_count,
            "decimals": 0,
        },
    )

