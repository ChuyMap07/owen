"""Composición: capas de grupo con modo de mezcla, área hundida/elevada, invertir y rotar tono, brillo difuso.

* **Capa de grupo** (``QgsGroupLayer``): varias capas se dibujan juntas como una sola, con su propio modo de
  mezcla y opacidad (el "grupo con Luz fuerte" de ArcGIS Pro).
* **Máscara**: ArcGIS recorta la capa de fondo con una máscara; aquí la capa gris tiene el área de interés
  como hueco (``difference`` con la extensión del mapa), que da el mismo resultado con Luz fuerte.
"""

import re

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.core import (
    QgsFillSymbol,
    QgsGeometryGeneratorSymbolLayer,
    QgsGroupLayer,
    QgsLineburstSymbolLayer,
    QgsLineSymbol,
    QgsSimpleFillSymbolLayer,
    QgsSingleSymbolRenderer,
    QgsUnitTypes,
)

from . import blend, line_effects
from ..compat import symbol_layer_property, symbol_of
from ..i18n import tr

_POINTS = getattr(QgsUnitTypes, "RenderPoints", None) or QgsUnitTypes.RenderUnit.Points
CLOAK_GRAY = "#808080"  # gris 50 %: neutro para Luz fuerte ("capa de invisibilidad")


class CompositeError(Exception):
    """Error de datos del usuario (se muestra tal cual)."""


# ---------------------------------------------------------------------------
# Capa de grupo
# ---------------------------------------------------------------------------

def group_layer(project, name, layers, mode="Normal", opacity=1.0):
    """Agrupa ``layers`` (de arriba hacia abajo) en una capa de grupo con modo de mezcla propio."""
    if not layers:
        raise CompositeError(tr("No hay capas que agrupar."))
    group = QgsGroupLayer(name, QgsGroupLayer.LayerOptions(project.transformContext()))
    for layer in layers:
        project.addMapLayer(layer, False)  # solo dentro del grupo, no dibujadas aparte
    group.setChildLayers(list(layers))
    blend.apply_blend(group, mode)
    group.setOpacity(float(opacity))
    project.addMapLayer(group)
    return group


# ---------------------------------------------------------------------------
# Área hundida / elevada
# ---------------------------------------------------------------------------

def _edge(width, move_x, move_y, inner_color, outer_color):
    """Trazo con degradado sobre el borde, desplazado con el efecto Mover (dibujo en puntos)."""
    move, _skipped = line_effects.build_expression(
        [{"type": "CIMGeometricEffectMove", "offsetX": move_x, "offsetY": move_y}]
    )
    expression = move.replace("$geometry", "boundary(force_rhr($geometry))")
    burst = QgsLineburstSymbolLayer(outer_color, inner_color)
    burst.setWidth(width)
    burst.setWidthUnit(_POINTS)
    generator = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": expression, "SymbolType": "Line"})
    generator.setUnits(_POINTS)
    generator.setSubSymbol(symbol_of(QgsLineSymbol, [burst]))
    return generator


def _gray_fill():
    layer = QgsSimpleFillSymbolLayer(QColor(CLOAK_GRAY))
    layer.setStrokeStyle(Qt.PenStyle.NoPen)
    return layer


def sunken_symbol(elevated=False, rim="#d3d3d3"):
    """Símbolo del área de interés: dos trazos de sombra con degradado (80 pt / 12 y 20 pt / 6) y borde gris claro.

    Hundida: el negro está afuera y se desvanece hacia adentro. Elevada: degradado invertido y relleno gris al 50 %.
    """
    black, clear = QColor(0, 0, 0, 255), QColor(0, 0, 0, 0)
    inner, outer = (black, clear) if elevated else (clear, black)
    symbol = QgsFillSymbol()
    symbol.deleteSymbolLayer(0)
    symbol.appendSymbolLayer(_edge(80, 12, -12, inner, outer))
    symbol.appendSymbolLayer(_edge(20, 6, -6, inner, outer))
    if elevated:
        symbol.appendSymbolLayer(_gray_fill())
    else:
        symbol.appendSymbolLayer(QgsSimpleFillSymbolLayer(QColor(0, 0, 0, 0), ))
        rim_layer = symbol.symbolLayer(symbol.symbolLayerCount() - 1)
        rim_layer.setStrokeColor(QColor(rim))
        rim_layer.setStrokeWidth(0.4)
    return symbol


def cloak_symbol():
    """Relleno gris 50 % de todo el mapa menos el área de interés (la "máscara" de ArcGIS)."""
    # @map_extent no existe dentro del generador al dibujar, así que se usa un rectángulo enorme alrededor del área.
    expression = (
        "with_variable('all', aggregate(@layer, 'collect', $geometry), "
        "difference(buffer(bounds(@all), 1000 * max(bounds_width(@all), bounds_height(@all))), @all))"
    )
    generator = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": expression, "SymbolType": "Fill"})
    sub = symbol_of(QgsFillSymbol, [_gray_fill()])
    generator.setSubSymbol(sub)
    return symbol_of(QgsFillSymbol, [generator])


def sunken_area(project, aoi_layer, elevated=False):
    """Crea la capa de grupo con Luz fuerte. Devuelve la capa de grupo."""
    if aoi_layer is None or not hasattr(aoi_layer, "geometryType") or aoi_layer.geometryType() != 2:
        raise CompositeError(tr("Elige una capa de polígonos como área de interés."))
    area = aoi_layer.clone()
    area.setName(tr("Área de interés (%s)") % aoi_layer.name())
    area.setRenderer(QgsSingleSymbolRenderer(sunken_symbol(elevated)))
    layers = [area]
    if not elevated:
        cloak = aoi_layer.clone()
        cloak.setName(tr("Máscara gris (%s)") % aoi_layer.name())
        cloak.setRenderer(QgsSingleSymbolRenderer(cloak_symbol()))
        layers = [cloak, area]  # el gris queda arriba y tapa lo que se sale del perímetro
    return group_layer(project, "%s (%s)" % (tr("Elevada") if elevated else tr("Hundida"), aoi_layer.name()),
                       layers, mode=tr("Luz fuerte"))


# ---------------------------------------------------------------------------
# Invertir y rotar tono (efectos de capa de ArcGIS sin efecto de dibujo en QGIS)
# ---------------------------------------------------------------------------

_MARK = re.compile(r"/\*sa:(#[0-9a-fA-F]{6})\*/")
_COLOR_KEYS = ("FillColor", "StrokeColor")


def _expression(base, invert, hue):
    r, g, b = base.red(), base.green(), base.blue()
    if invert:
        r, g, b = 255 - r, 255 - g, 255 - b
    shifted = QColor(r, g, b)
    if hue:
        h = (max(shifted.hue(), 0) + hue) % 360
        shifted = QColor.fromHsv(int(h) % 360, shifted.saturation(), shifted.value(), 255)
    return "/*sa:%s*/ color_rgb(%d, %d, %d)" % (base.name(), shifted.red(), shifted.green(), shifted.blue())


def _symbol_layer_colors(layer):
    """(clave de propiedad, color actual) de los colores editables de una capa de símbolo."""
    found = []
    if hasattr(layer, "fillColor") and hasattr(layer, "strokeColor"):
        found += [("FillColor", layer.fillColor()), ("StrokeColor", layer.strokeColor())]
    elif hasattr(layer, "color"):
        found.append(("StrokeColor" if "Line" in type(layer).__name__ else "FillColor", layer.color()))
    return found


RASTER_HUE_PROPERTY = "simbologia_avanzada/raster_hue"


def apply_color_transform(layer, invert=False, hue=0.0, renderer=None):
    """Invierte y/o rota el tono de los colores de la capa.

    Ráster: invertir es nativo (filtro de la capa). Rotar tono gira los colores del renderizador paletado o
    pseudocolor; el ángulo ya aplicado se guarda en la capa, así reaplicar solo gira la diferencia. Vector: se
    escribe una expresión de color con el color original incrustado (``/*sa:#rrggbb*/``), así reaplicar o quitar
    el efecto no acumula cambios; ``renderer`` es el renderizador que se va a poner (por defecto, el de la capa).
    Devuelve una lista de avisos.
    """
    notes = []
    if hasattr(layer, "hueSaturationFilter"):
        layer.hueSaturationFilter().setInvertColors(bool(invert))
        applied = float(layer.customProperty(RASTER_HUE_PROPERTY, 0.0) or 0.0)
        delta = (float(hue or 0.0) - applied) % 360
        if delta:
            from . import raster as rr

            current = layer.renderer()
            try:
                layer.setRenderer(rr.rotate_hue(current, delta))
                layer.setCustomProperty(RASTER_HUE_PROPERTY, float(hue or 0.0))
            except ValueError as error:
                notes.append(tr("rotar tono no aplicado: {error}").format(error=error))
        layer.triggerRepaint()
        return notes
    renderer = renderer if renderer is not None else layer.renderer()
    if renderer is None:
        return notes
    from qgis.core import QgsProperty, QgsRenderContext

    for symbol in renderer.symbols(QgsRenderContext()):
        for index in range(symbol.symbolLayerCount()):
            sl = symbol.symbolLayer(index)
            for key, color in _symbol_layer_colors(sl):
                try:
                    prop_key = symbol_layer_property(key)
                except AttributeError:
                    continue
                current = sl.dataDefinedProperties().property(prop_key)
                match = _MARK.search(current.expressionString()) if current and current.isActive() else None
                base = QColor(match.group(1)) if match else color
                if not (invert or hue):
                    if match:
                        sl.setDataDefinedProperty(prop_key, QgsProperty())  # quitar el efecto
                    continue
                sl.setDataDefinedProperty(prop_key, QgsProperty.fromExpression(_expression(base, invert, hue)))
    layer.triggerRepaint()
    return notes
