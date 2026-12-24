"""Capas de un símbolo con sus efectos geométricos, para las pestañas *Capas* y *Estructura*.

Una capa con efectos es un generador de geometría que guarda la lista de efectos (JSON del CIM) en un comentario de su
expresión y la capa original como sub-símbolo: así se pueden cambiar o quitar, también los que vienen de un ``.lyrx``.
El desplazamiento y los guiones de una línea no pasan por aquí: son propiedades de la capa (``line_effects.NATIVE``).
"""

import json

from qgis.core import (
    Qgis, QgsApplication, QgsFillSymbol, QgsFillSymbolLayer, QgsGeometryGeneratorSymbolLayer, QgsLineSymbol, QgsLineSymbolLayer,
    QgsMarkerSymbol, QgsSymbolLayer,
)

from . import line_effects

STACK_MARK = "/*sa_efectos="
#: Efectos que parten de una línea: en un polígono se aplican a su contorno.
FROM_LINE = {"CIMGeometricEffectCut", "CIMGeometricEffectExtension", "CIMGeometricEffectJog", "CIMGeometricEffectOffsetTangent",
             "CIMGeometricEffectArrow", "CIMGeometricEffectTaperedPolygon", "CIMGeometricEffectEnclosingPolygon"}
#: Efectos que solo tienen sentido en un relleno.
ONLY_FILL = {"CIMGeometricEffectDonut"}


def stack_comment(effects):
    """Los efectos como comentario de expresión."""
    return f"{STACK_MARK}{json.dumps(effects)}*/"


def _parse(expression):
    start = expression.find(STACK_MARK)
    if start < 0:
        return None
    start += len(STACK_MARK)
    try:
        return json.loads(expression[start:expression.index("*/", start)])
    except ValueError:  # comentario cambiado a mano: se trata como un generador cualquiera
        return None


def unwrap(layer):
    """``(copia de la capa sin efectos, [efectos])``; una capa cualquiera vuelve tal cual, sin efectos."""
    if isinstance(layer, QgsGeometryGeneratorSymbolLayer):
        effects, sub_symbol = _parse(layer.geometryExpression()), layer.subSymbol()
        if effects is not None and sub_symbol is not None and sub_symbol.symbolLayerCount() == 1:
            inner = sub_symbol.symbolLayer(0).clone()
            _copy_state(layer, inner)
            return inner, effects
    return layer.clone(), []


def _copy_state(source, target):
    target.setEnabled(source.enabled())
    target.setLocked(source.isLocked())
    target.setRenderingPass(source.renderingPass())


def wrap(inner, effects, in_polygon=False):
    """Capa con los efectos aplicados (o ``inner`` si no hay). ``in_polygon``: la capa está en un símbolo de polígono."""
    from .cim import IMPORT_MARK, points_unit

    if not effects:
        return inner
    base = "boundary($geometry)" if in_polygon and effects[0].get("type") in FROM_LINE else "$geometry"
    expression, _skipped = line_effects.build_expression(effects, base)
    if not expression:
        return inner
    stroke = isinstance(inner, QgsLineSymbolLayer)
    filled = not stroke or line_effects.makes_polygon(effects)
    sub_symbol = QgsFillSymbol() if filled else QgsLineSymbol()
    generator = QgsGeometryGeneratorSymbolLayer.create({
        "geometryModifier": f"{IMPORT_MARK} {stack_comment(effects)} {expression}", "SymbolType": "Fill" if filled else "Line"})
    generator.setUnits(points_unit())
    _copy_state(inner, generator)
    inner = inner.clone()
    inner.setEnabled(True)
    sub_symbol.changeSymbolLayer(0, inner)
    generator.setSubSymbol(sub_symbol)
    return generator


def accepts_effects(layer):
    """Los efectos geométricos van en trazos y rellenos; los marcadores ya tienen giro y desplazamiento."""
    return isinstance(layer, (QgsLineSymbolLayer, QgsFillSymbolLayer))


def effects_for(layer, catalog):
    """Los efectos de ``catalog`` (``[(nombre, tipo, parámetros)]``) que sirven para una capa."""
    if not accepts_effects(layer):
        return []
    stroke = isinstance(layer, QgsLineSymbolLayer)
    return [entry for entry in catalog if (entry[1] not in ONLY_FILL if stroke else entry[1] not in FROM_LINE)
            and entry[1] != "CIMGeometricEffectSuppress"]


# -- tipos de capa -------------------------------------------------------------------------

#: Nombres de ArcGIS Pro para los tipos que tienen equivalente; los demás llevan el de QGIS.
TYPE_NAMES = {
    "SimpleLine": "Trazo sólido", "Lineburst": "Trazo degradado", "RasterLine": "Trazo de imagen", "MarkerLine": "Marcador en la línea",
    "HashLine": "Trazos cruzados", "ArrowLine": "Flecha", "InterpolatedLine": "Línea interpolada",
    "SimpleFill": "Relleno sólido", "GradientFill": "Relleno degradado", "LinePatternFill": "Relleno rayado",
    "RasterFill": "Relleno de imagen", "SVGFill": "Relleno de imagen SVG", "PointPatternFill": "Marcador en trama",
    "RandomMarkerFill": "Marcador al azar", "CentroidFill": "Marcador en el centro", "ShapeburstFill": "Degradado desde el borde",
    "SimpleMarker": "Marcador de forma", "FilledMarker": "Marcador con relleno", "SvgMarker": "Marcador de imagen SVG",
    "RasterMarker": "Marcador de imagen", "FontMarker": "Marcador de carácter", "EllipseMarker": "Marcador elíptico",
    "GeometryGenerator": "Geometría por expresión",
}
#: No se ofrecen al agregar: necesitan datos que aquí no se piden.
_HIDDEN = {"MaskMarker", "VectorField", "AnimatedMarker", "InterpolatedLine", "GeometryGenerator"}


def type_name(kind):
    if kind in TYPE_NAMES:
        return TYPE_NAMES[kind]
    metadata = QgsApplication.symbolLayerRegistry().symbolLayerMetadata(kind)
    return metadata.visibleName() if metadata is not None else kind


def _family(symbol_type):
    return getattr(Qgis.SymbolType, symbol_type)


def layer_types(symbol):
    """``[(grupo, [tipo])]`` que admite el símbolo; un polígono también admite trazos."""
    registry = QgsApplication.symbolLayerRegistry()
    if isinstance(symbol, QgsMarkerSymbol):
        families = [("Marcador", "Marker")]
    elif isinstance(symbol, QgsLineSymbol):
        families = [("Trazo", "Line")]
    else:
        families = [("Trazo", "Line"), ("Relleno", "Fill")]
    order = list(TYPE_NAMES)
    found = []
    for title, family in families:
        kinds = [kind for kind in registry.symbolLayersForType(_family(family)) if kind not in _HIDDEN]
        found.append((title, sorted(kinds, key=lambda kind: (order.index(kind) if kind in order else 99, kind))))
    return found


def new_layer(kind, like=None):
    """Capa nueva del tipo dado, con el color (y el ancho, en trazos) de ``like``."""
    metadata = QgsApplication.symbolLayerRegistry().symbolLayerMetadata(kind)
    if metadata is None:
        raise ValueError(f"QGIS no tiene el tipo de capa «{kind}».")
    layer = metadata.createSymbolLayer({})
    if layer is None:
        raise ValueError(f"QGIS no pudo crear una capa «{type_name(kind)}».")
    if isinstance(like, QgsSymbolLayer):
        if like.color().isValid():
            layer.setColor(like.color())
        if isinstance(like, QgsLineSymbolLayer) and isinstance(layer, QgsLineSymbolLayer) and kind != "MarkerLine":
            layer.setOutputUnit(like.outputUnit())
            layer.setWidth(like.width())
        _copy_state(like, layer)
    return layer


def set_effects(symbol, index, change):
    """``change(capa, efectos)`` edita en sitio copias de la capa ``index`` y de sus efectos; puede devolver otra capa."""
    layer, effects = unwrap(symbol.symbolLayer(index))
    layer = change(layer, effects) or layer
    symbol.changeSymbolLayer(index, wrap(layer, effects, isinstance(symbol, QgsFillSymbol)))


def move_layer(symbol, source, target):
    """Pasa la capa ``source`` a la posición ``target``."""
    layer = symbol.takeSymbolLayer(source)
    symbol.insertSymbolLayer(target, layer)
