"""Colocación de marcadores del CIM (``CIMMarkerPlacement…``) en líneas y polígonos.

Los nombres y valores siguen la especificación pública del CIM (github.com/Esri/cim-spec, v3).
"""

from qgis.core import (
    Qgis,
    QgsCentroidFillSymbolLayer,
    QgsLineSymbol,
    QgsMarkerLineSymbolLayer,
    QgsPointPatternFillSymbolLayer,
    QgsRandomMarkerFillSymbolLayer,
)
from ..i18n import tr

PREFIX = "CIMMarkerPlacement"
#: Colocaciones que siguen una línea (en un polígono, su contorno).
LINE_PLACEMENTS = {
    PREFIX + name for name in (
        "AlongLineSameSize", "AlongLineVariableSize", "AlongLineRandomSize", "AtExtremities", "AtMeasuredUnits",
        "AtRatioPositions", "OnLine", "OnVertices",
    )
}


def _name(value, default):
    return str(value or default).split(".")[-1]


def along_line(marker, placement, notes, polygon=False):
    """Capas de marcadores en línea de QGIS (lista) para una colocación de línea del CIM."""
    kind = str(placement.get("type") or "").replace(PREFIX, "")
    places = Qgis.MarkerLinePlacement
    if kind == "AtRatioPositions":
        return [_ratio_positions(marker, placement, notes, polygon)]
    if kind in ("AlongLineSameSize", "AlongLineVariableSize", "AlongLineRandomSize"):
        return _interval(marker, placement, kind, notes)
    if kind == "AtExtremities":
        return _extremities(marker, placement)
    layer = _marker_line(marker, placement)
    if kind == "AtMeasuredUnits":
        layer.setPlacements(places.Interval)
        layer.setInterval(float(placement.get("interval") or 1))
        layer.sa_map_interval = _map_units()  # lo pone convert_symbol al final
        if placement.get("placeAtExtremities"):
            layer.setPlacements(_flags(places.Interval, places.FirstVertex, places.LastVertex))
        if placement.get("skipMarkerRate"):
            notes.append(tr("marcadores por medida: no se omite uno de cada %s") % placement["skipMarkerRate"])
        notes.append(tr("marcadores por medida (M) aproximados a un intervalo en unidades del mapa"))
    elif kind == "OnVertices":
        flags = []
        if placement.get("placeOnEndPoints"):
            flags += [places.FirstVertex, places.LastVertex]
        if placement.get("placeOnRegularVertices"):
            flags.append(places.InnerVertices)
        if not flags:
            notes.append(tr("marcadores solo en puntos de control: QGIS no los tiene, se omiten"))
            return []
        layer.setPlacements(_flags(*flags))
    else:  # OnLine o sin colocación
        relative = _name(placement.get("relativeTo"), "LineMiddle")
        layer.setPlacements({
            "LineBeginning": places.FirstVertex, "LineEnd": places.LastVertex, "SegmentMidpoint": places.SegmentCenter,
        }.get(relative, places.CentralPoint))
        start = float(placement.get("startPointOffset") or 0)
        if relative in ("LineBeginning", "LineEnd"):
            layer.setOffsetAlongLine(start)
        elif start:
            _shift_along(marker_of(layer), start)
        if kind and kind != "OnLine":
            notes.append(tr("colocación {kind} aproximada al punto central de la línea").format(kind=kind))
    return [layer]


def marker_of(layer):
    return layer.subSymbol()


def _shift_along(marker, distance):
    """Mueve el marcador en la dirección de la línea (su eje X, que gira con ella)."""
    from qgis.PyQt.QtCore import QPointF

    from .cim import _turn

    for layer in marker.symbolLayers():
        x, y = _turn(distance, 0.0, layer.angle())
        layer.setOffset(QPointF(layer.offset().x() + x, layer.offset().y() - y))


def _extremities(marker, placement):
    """Marcadores en las puntas. El del inicio va girado 180° (los dos miran hacia afuera) y ``offsetAlongLine`` los mete."""
    where = _name(placement.get("extremityPlacement"), "Both")
    if where == "None":
        return []
    places, layers = Qgis.MarkerLinePlacement, []
    _shift_along(marker, -float(placement.get("offsetAlongLine") or 0))
    if where != "JustEnd":
        first = marker.clone()
        first.setAngle(first.angle() + 180)
        layers.append(_marker_line(first, placement))
        layers[-1].setPlacements(_flags(places.FirstVertex))
    if where != "JustBegin":
        layers.append(_marker_line(marker, placement))
        layers[-1].setPlacements(_flags(places.LastVertex))
    return layers


def _flags(*members):
    """Une banderas de colocación: en QGIS 3 (PyQt5) ``a | b`` da un entero y hay que envolverlo."""
    container = getattr(Qgis, "MarkerLinePlacements", None)
    flags = container(members[0]) if container is not None else members[0]
    for member in members[1:]:
        flags = flags | member
    return flags


def _marker_line(marker, placement):
    layer = QgsMarkerLineSymbolLayer()
    layer.setSubSymbol(marker)
    layer.setRotateSymbols(bool(placement.get("angleToLine", True)))
    # Mismo sentido que el efecto Desplazamiento (CIMGeometricEffectOffset).
    layer.setOffset(-float(placement.get("offset") or 0))  # positivo: a la izquierda en ArcGIS, a la derecha en QGIS
    return layer


def _interval(marker, placement, kind, notes):
    """Marcadores a intervalos: una capa por cada separación del patrón, todas con el largo total como intervalo.

    Medido en ArcGIS Pro 3.4: el patrón empieza ``offsetAlongLine`` antes de la línea. ArcGIS además ajusta la separación para
    que quepa un número entero (extremos con marcador, medio espacio…); QGIS no puede, y solo se nota en líneas cortas.
    """
    template = [float(v) for v in placement.get("placementTemplate") or [10]]
    if max(template) - min(template) < 1e-9:
        template = template[:1]  # patrón repetido: es un solo intervalo
    interval = sum(template) or 10.0
    endings = _name(placement.get("endings"), "NoConstraint")
    start = {"WithHalfGap": interval / 2.0, "WithFullGap": interval, "WithMarkers": 0.0}.get(endings)
    if start is None:
        start = -float(placement.get("offsetAlongLine") or 0)
    if kind == "AlongLineRandomSize" or placement.get("maxRandomOffset") or int(placement.get("numberOfSizes") or 1) > 1:
        notes.append(tr("tamaño o separación aleatorios de los marcadores aproximados a un patrón regular"))
    layers = []
    for index in range(len(template)):
        layer = _marker_line(marker.clone(), placement)
        layer.setPlacements(Qgis.MarkerLinePlacement.Interval)
        layer.setInterval(interval)
        at = start + sum(template[:index])
        layer.setOffsetAlongLine(at if endings == "WithFullGap" else at % interval)
        layers.append(layer)
    return layers


def _map_units():
    enum = getattr(Qgis, "RenderUnit", None)
    if enum is not None and hasattr(enum, "MapUnits"):
        return enum.MapUnits
    from qgis.core import QgsUnitTypes

    return QgsUnitTypes.RenderMapUnits


def _ratio_positions(marker, placement, notes, polygon=False):
    """Marcadores en proporciones de la línea (0 = inicio, 1 = final) entre los márgenes inicial y final.

    Cada posición es un tramo de medio punto con un marcador en su inicio, así el marcador gira con la línea.
    """
    from .cim import IMPORT_MARK, _generator

    ratios = [float(v) for v in placement.get("positionArray") or [0.5]]
    begin = round(float(placement.get("beginPosition") or 0), 4)
    end = round(float(placement.get("endPosition") or 0), 4)
    if placement.get("flipFirst"):
        notes.append(tr("voltear el primer marcador: omitido"))
    layer = _marker_line(marker, placement)
    layer.setPlacements(Qgis.MarkerLinePlacement.FirstVertex)
    line = QgsLineSymbol()
    line.changeSymbolLayer(0, layer)
    at = f"max(min({begin} + @element * (length(@g) - {begin} - {end}), length(@g) - 0.5), 0)"
    source = "exterior_ring(coalesce(geometry_n($geometry, 1), $geometry))" if polygon else "$geometry"
    pieces = (f"with_variable('g', {source}, collect_geometries(array_foreach(array({', '.join(str(v) for v in ratios)}), "
              f"line_substring(@g, {at}, {at} + 0.5))))")
    return _generator(f"{IMPORT_MARK} {pieces}", "Line", line)


def in_polygon(marker, placement, notes):
    """Capa de relleno de QGIS para una colocación dentro o alrededor de un polígono."""
    kind = str(placement.get("type") or "").replace(PREFIX, "")
    if kind == "InsidePolygon":
        return _inside(marker, placement, notes)
    if kind == "AroundPolygon":
        return _around(marker, placement)
    if kind == "PolygonCenter" and _name(placement.get("method"), "CenterOfMass") == "BoundingBoxCenter":
        return _at_point(marker, "centroid(bounds($geometry))", placement)
    on_polygon = _name(placement.get("method"), "CenterOfMass") == "OnPolygon"
    if kind == "PolygonCenter" and (placement.get("offsetX") or placement.get("offsetY")):
        # El marcador solo puede tener un dueño: se decide antes de crear la capa de centroide.
        return _at_point(marker, "point_on_surface($geometry)" if on_polygon else "centroid($geometry)", placement)
    layer = QgsCentroidFillSymbolLayer()
    layer.setSubSymbol(marker)
    if kind == "PolygonCenter":
        layer.setPointOnSurface(on_polygon)
        layer.setClipPoints(bool(placement.get("clipAtBoundary")))
    elif kind:
        notes.append(tr("colocación {kind} aproximada al centro del polígono").format(kind=kind))
    return layer


def _inside(marker, placement, notes):
    step_x, step_y = float(placement.get("stepX") or 10), float(placement.get("stepY") or 10)
    clip = _name(placement.get("clipping"), "ClipAtBoundary")
    grid = _name(placement.get("gridType"), "Fixed")
    if grid == "RandomFixedQuantity" or (grid != "Fixed" and not hasattr(QgsPointPatternFillSymbolLayer, "setMaximumRandomDeviationX")):
        layer = QgsRandomMarkerFillSymbolLayer()
        layer.setSubSymbol(marker)
        # Misma densidad que la cuadrícula: un marcador por cada stepX × stepY.
        layer.setCountMethod(Qgis.PointCountMethod.DensityBased)
        layer.setPointCount(1)
        layer.setDensityArea(step_x * step_y)
        layer.setSeed(int(placement.get("seed") or 1))
        layer.setClipPoints(clip == "ClipAtBoundary")
        if grid == "RandomFixedQuantity":
            notes.append(tr("cantidad fija de marcadores al azar aproximada por densidad"))
        return layer
    layer = QgsPointPatternFillSymbolLayer()
    layer.setSubSymbol(marker)
    layer.setDistanceX(step_x)
    layer.setDistanceY(step_y)
    if placement.get("shiftOddRows"):
        layer.setDisplacementX(step_x / 2.0)
    if grid != "Fixed":  # cuadrícula con cada marcador movido al azar dentro de su celda
        randomness = float(placement.get("randomness", 100)) / 100.0
        layer.setMaximumRandomDeviationX(step_x * randomness / 2)
        layer.setMaximumRandomDeviationY(step_y * randomness / 2)
        layer.setSeed(int(placement.get("seed") or 1))
    elif hasattr(layer, "setMaximumRandomDeviationX"):
        # Imperceptible: solo evita que QGIS repita un mosaico de píxeles enteros, que encoge y deforma los marcadores.
        layer.setMaximumRandomDeviationX(0.001)
    layer.setOffsetX(float(placement.get("offsetX") or 0))
    layer.setOffsetY(-float(placement.get("offsetY") or 0))
    layer.setAngle(-float(placement.get("gridAngle") or 0))
    layer.setCoordinateReference(Qgis.SymbolCoordinateReference.Viewport)  # como ArcGIS: la trama sigue de un polígono al vecino
    modes = Qgis.MarkerClipMode
    layer.setClipMode({
        "RemoveIfCenterOutsideBoundary": modes.CentroidWithin, "DoNotTouchBoundary": modes.CompletelyWithin,
        "DoNotClip": modes.NoClipping,
    }.get(clip, modes.Shape))
    return layer


def _around(marker, placement):
    """Marcador junto a un lado o esquina del rectángulo que rodea al polígono (eje Y hacia abajo: arriba = y_min)."""
    position = _name(placement.get("position"), "Top")
    gap = round(float(placement.get("offset") or 0), 4)
    x, y = "(x_min(@b) + x_max(@b)) / 2", "(y_min(@b) + y_max(@b)) / 2"
    if "Left" in position:
        x = f"x_min(@b) - {gap}"
    elif "Right" in position:
        x = f"x_max(@b) + {gap}"
    if "Top" in position:
        y = f"y_min(@b) - {gap}"
    elif "Bottom" in position:
        y = f"y_max(@b) + {gap}"
    return _at_point(marker, f"with_variable('b', bounds($geometry), make_point({x}, {y}))", {})


def _at_point(marker, expression, placement):
    from .cim import IMPORT_MARK, _generator

    dx, dy = float(placement.get("offsetX") or 0), -float(placement.get("offsetY") or 0)
    if dx or dy:
        expression = f"translate({expression}, {round(dx, 4)}, {round(dy, 4)})"
    return _generator(f"{IMPORT_MARK} {expression}", "Marker", marker)
