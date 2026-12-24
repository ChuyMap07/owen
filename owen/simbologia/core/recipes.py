"""Recetas cartográficas: símbolos compuestos inspirados en técnicas publicadas por John Nelson (Esri).

Todo se dibuja con capas de símbolo nativas de QGIS y colores propios: no se usan sus estilos ni sus texturas
(las de ``textures`` se calculan aquí).
Los valores que él publica (sombra de límite de 7 pt, playa y barranco movidos 1 pt, ocho líneas de agua…) se
respetan; los que no publica son elección nuestra y se escalan con ``size``.
"""

from qgis.PyQt.QtCore import QPointF, Qt
from qgis.PyQt.QtGui import QColor
from qgis.core import (
    Qgis,
    QgsCategorizedSymbolRenderer,
    QgsColorRampShader,
    QgsFeatureRequest,
    QgsFilledMarkerSymbolLayer,
    QgsFillSymbol,
    QgsGeometryGeneratorSymbolLayer,
    QgsGradientColorRamp,
    QgsGradientFillSymbolLayer,
    QgsGradientStop,
    QgsGraduatedSymbolRenderer,
    QgsHashedLineSymbolLayer,
    QgsInterpolatedLineColor,
    QgsInterpolatedLineSymbolLayer,
    QgsInterpolatedLineWidth,
    QgsInvertedPolygonRenderer,
    QgsLineburstSymbolLayer,
    QgsLinePatternFillSymbolLayer,
    QgsLineSymbol,
    QgsMarkerSymbol,
    QgsPointPatternFillSymbolLayer,
    QgsProperty,
    QgsRasterFillSymbolLayer,
    QgsShapeburstFillSymbolLayer,
    QgsSimpleFillSymbolLayer,
    QgsSimpleLineSymbolLayer,
    QgsSimpleMarkerSymbolLayer,
    QgsSingleSymbolRenderer,
    QgsSvgMarkerSymbolLayer,
    QgsUnitTypes,
)

from . import blend, drawings, line_effects, textures
from ..compat import geometry_kind, symbol_layer_property, symbol_of
from ..i18n import tr

POINT, LINE, POLYGON = "point", "line", "polygon"
_POINTS = getattr(QgsUnitTypes, "RenderPoints", None) or QgsUnitTypes.RenderUnit.Points
WHITE = "#ffffff"
SAND = "#e9dcb4"
CLOAK_GRAY = "#808080"  # neutro para Luz fuerte


class RecipeError(Exception):
    """Error de datos del usuario (se muestra tal cual)."""


# ---------------------------------------------------------------------------
# Piezas
# ---------------------------------------------------------------------------

def _alpha(color, opacity):
    result = QColor(color)
    result.setAlphaF(max(0.0, min(1.0, opacity)))
    return result


def _mix(color, other, amount):
    a, b = QColor(color), QColor(other)
    return QColor(*(int(round(x + (y - x) * amount)) for x, y in
                    ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def _ramp(*stops):
    """Rampa desde ``(posición, color)``; la primera posición es 0 y la última 1."""
    middle = [QgsGradientStop(position, color) for position, color in stops[1:-1]]
    return QgsGradientColorRamp(stops[0][1], stops[-1][1], False, middle)


def _line(color, width, offset=0.0, dash=None):
    layer = QgsSimpleLineSymbolLayer(QColor(color), width)
    layer.setWidthUnit(_POINTS)
    layer.setOffset(offset)
    layer.setOffsetUnit(_POINTS)
    layer.setPenJoinStyle(Qt.PenJoinStyle.RoundJoin)
    layer.setPenCapStyle(Qt.PenCapStyle.RoundCap)
    if dash:
        layer.setUseCustomDashPattern(True)
        layer.setCustomDashVector([float(v) for v in dash])
        layer.setCustomDashPatternUnit(_POINTS)
    return layer


def _burst(ramp, width, offset=0.0):
    """Trazo con degradado a lo ancho."""
    layer = QgsLineburstSymbolLayer()
    layer.setGradientColorType(Qgis.GradientColorSource.ColorRamp)
    layer.setColorRamp(ramp.clone())  # la capa se queda con el objeto
    layer.setWidth(width)
    layer.setWidthUnit(_POINTS)
    layer.setOffset(offset)
    layer.setOffsetUnit(_POINTS)
    return layer


def _fill(color):
    layer = QgsSimpleFillSymbolLayer(QColor(color))
    layer.setStrokeStyle(Qt.PenStyle.NoPen)
    return layer


def _texture(image, width):
    """Relleno con un mosaico de ``width`` puntos de ancho."""
    layer = QgsRasterFillSymbolLayer(image)
    layer.setWidth(width)
    layer.setWidthUnit(_POINTS)
    return layer


def _name(color):
    return QColor(color).name()


def _moved_fill(color, x, y):
    """Relleno movido ``x`` pt a la derecha y ``y`` pt hacia abajo."""
    layer = _fill(color)
    layer.setOffset(QPointF(x, y))
    layer.setOffsetUnit(_POINTS)
    return layer


def _generated(expression, kind, sub_symbol):
    """Geometría calculada en puntos de papel (no en unidades del mapa)."""
    layer = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": expression, "SymbolType": kind})
    layer.setUnits(_POINTS)
    layer.setSubSymbol(sub_symbol)
    return layer


def _radial_fill(ramp):
    fill = QgsGradientFillSymbolLayer()
    fill.setGradientColorType(Qgis.GradientColorSource.ColorRamp)
    fill.setColorRamp(ramp.clone())  # la capa se queda con el objeto
    fill.setGradientType(Qgis.GradientType.Radial)
    fill.setReferencePoint1(QPointF(0.5, 0.5))
    fill.setReferencePoint2(QPointF(1.0, 0.5))
    return fill


def _radial(size, ramp, x=0.0, y=0.0):
    """Círculo con degradado radial (del centro al borde)."""
    return _disc(size, _radial_fill(ramp), x, y)


def _disc(size, fill, x=0.0, y=0.0):
    marker = QgsFilledMarkerSymbolLayer(Qgis.MarkerShape.Circle, size)
    marker.setSizeUnit(_POINTS)
    marker.setOffset(QPointF(x, y))
    marker.setOffsetUnit(_POINTS)
    marker.setSubSymbol(symbol_of(QgsFillSymbol, [fill]))
    return marker


def _wavy(amplitude, period, seed):
    expression, _skipped = line_effects.build_expression([{
        "type": "CIMGeometricEffectWave", "amplitude": amplitude, "period": period, "seed": seed, "waveform": "Random"}])
    return expression


# ---------------------------------------------------------------------------
# Símbolos
# ---------------------------------------------------------------------------

def firefly_point(color, size=1.0):
    """Luciérnaga: centro blanco abrupto, color del tema y desvanecido hasta transparente."""
    ramp = _ramp((0.0, QColor(WHITE)), (0.12, QColor(WHITE)), (0.2, _alpha(color, 0.95)), (0.45, _alpha(color, 0.35)),
                 (1.0, _alpha(color, 0.0)))
    return symbol_of(QgsMarkerSymbol, [_radial(18 * size, ramp)])


def firefly_shimmer(color, size=1.0):
    """Luciérnaga con destello: cuatro rayos finos, dos largos y dos cortos en diagonal."""
    ramp = _ramp((0.0, _alpha(WHITE, 0.95)), (0.25, _alpha(_mix(color, WHITE, 0.5), 0.6)), (1.0, _alpha(color, 0)))
    layers = [_radial(26 * size, _ramp((0.0, _alpha(color, 0.55)), (1.0, _alpha(color, 0))))]
    for length, width, angle in ((11, 0.8, 45), (11, 0.8, 135), (22, 1.1, 0), (22, 1.1, 90)):
        # rombo muy delgado: el degradado radial se adapta a su caja, así que se dibuja recto y se gira el símbolo
        points = ("%r 0" % (length * size), "0 %r" % (width * size), "%r 0" % (-length * size), "0 %r" % (-width * size))
        shape = "rotate(geom_from_wkt('POLYGON((%s))'), %d)" % (",".join(points + points[:1]), angle)
        layers.append(_generated("translate(%s, x($geometry), y($geometry))" % shape, "Fill",
                                 symbol_of(QgsFillSymbol, [_radial_fill(ramp)])))
    layers.append(_radial(7 * size, _ramp((0.0, QColor(WHITE)), (0.4, QColor(WHITE)), (1.0, _alpha(color, 0)))))
    return symbol_of(QgsMarkerSymbol, layers)


def _glow(color, size):
    """Núcleo blanco sobre copias cada vez más anchas y transparentes."""
    glow = [_line(_alpha(color, opacity), width * size) for width, opacity in ((12, 0.08), (8, 0.14), (5, 0.25), (2.6, 0.7))]
    return glow + [_line(WHITE, 0.9 * size)]


def firefly_line(color, size=1.0):
    return symbol_of(QgsLineSymbol, _glow(color, size))


def firefly_polygon(color, size=1.0):
    """Borde con el mismo resplandor y relleno tenue del color."""
    return symbol_of(QgsFillSymbol, [_fill(_alpha(color, 0.15))] + _glow(color, size))


def glass_orb(color, size=1.0):
    """Esfera de vidrio: siete degradados apilados."""
    d = 16.0 * size
    clear = _alpha(WHITE, 0)
    base = QgsGradientFillSymbolLayer(_mix(color, WHITE, 0.25), _mix(color, "#000000", 0.45))
    base.setReferencePoint1(QPointF(0.5, 0.0))
    base.setReferencePoint2(QPointF(0.5, 1.0))
    return symbol_of(QgsMarkerSymbol, [
        _radial(d * 1.25, _ramp((0.0, _alpha("#000000", 0.55)), (0.6, _alpha("#000000", 0.35)), (1.0, _alpha("#000000", 0))),
                d * 0.08, d * 0.12),
        _disc(d, base),
        _radial(d, _ramp((0.0, _alpha("#000000", 0)), (0.7, _alpha("#000000", 0)), (1.0, _alpha("#000000", 0.45)))),
        _radial(d * 0.94, _ramp((0.0, clear), (0.88, clear), (0.95, _alpha(WHITE, 0.35)), (1.0, clear))),
        _radial(d * 0.6, _ramp((0.0, _alpha(WHITE, 0.45)), (1.0, clear)), d * 0.1, d * 0.2),
        _radial(d * 0.5, _ramp((0.0, _alpha(WHITE, 0.7)), (1.0, clear)), -d * 0.17, -d * 0.2),
        _radial(d * 0.2, _ramp((0.0, QColor(WHITE)), (0.4, _alpha(WHITE, 0.9)), (1.0, clear)), -d * 0.2, -d * 0.24),
    ])


def boundary_shadow_line(color, size=1.0):
    """Trazo translúcido con sombra a ambos lados (ríos, senderos)."""
    shadow = _ramp((0.0, _alpha("#000000", 0)), (0.5, _alpha("#000000", 0.4)), (1.0, _alpha("#000000", 0)))
    moved = _generated("translate($geometry, %r, %r)" % (0.75 * size, 0.75 * size), "Line",
                       symbol_of(QgsLineSymbol, [_burst(shadow, 9 * size)]))
    return symbol_of(QgsLineSymbol, [moved, _line(color, 1.2 * size)])


def boundary_shadow_polygon(color, size=1.0):
    """Límite de 1 pt al 50 % sobre una sombra de 7 pt con degradado."""
    shadow = _ramp((0.0, _alpha("#000000", 0)), (0.5, _alpha("#000000", 0.4)), (1.0, _alpha("#000000", 0)))
    moved = _generated("translate(boundary($geometry), %r, %r)" % (0.75 * size, 0.75 * size), "Line",
                       symbol_of(QgsLineSymbol, [_burst(shadow, 7 * size)]))
    return symbol_of(QgsFillSymbol, [moved, _line(_alpha(color, 0.5), size)])


def comet(color, size=1.0):
    """Degradado a lo largo de la línea: transparente y delgada al inicio, opaca y ancha al final."""
    return _tapered(_ramp((0.0, _alpha(color, 0)), (1.0, QColor(color))), 0.3 * size, 5 * size)


def tapered_river(color, size=1.0):
    """Río que se ensancha del nacimiento a la desembocadura (sentido de la línea)."""
    return _tapered(_ramp((0.0, QColor(color)), (1.0, QColor(color))), 0.3 * size, 5 * size)


def _tapered(ramp, start, end):
    layer = QgsInterpolatedLineSymbolLayer()
    layer.setExpressionsStringForWidth("0", "1")
    layer.setExpressionsStringForColor("0", "1")
    width = QgsInterpolatedLineWidth()
    width.setIsVariableWidth(True)
    width.setMinimumValue(0)
    width.setMaximumValue(1)
    width.setMinimumWidth(start)
    width.setMaximumWidth(end)
    layer.setInterpolatedWidth(width)
    layer.setWidthUnit(_POINTS)
    shader = QgsColorRampShader(0, 1, ramp)
    shader.classifyColorRamp(32)
    layer.setInterpolatedColor(QgsInterpolatedLineColor(shader))
    return symbol_of(QgsLineSymbol, [layer])


def _light(color, size):
    return _burst(_ramp((0.0, _alpha(color, 0)), (0.5, QColor(color)), (1.0, _alpha(color, 0))), 40 * size)


def illuminate_line(color, size=1.0):
    """Luz ancha para el modo Superponer: aclara el mapa base bajo la entidad."""
    return symbol_of(QgsLineSymbol, [_light(color, size)])


def illuminate_polygon(color, size=1.0):
    return symbol_of(QgsFillSymbol, [_light(color, size)])


def hachure_line(color, size=1.0):
    """Curva de nivel con trazos cortos hacia un lado."""
    hashes = QgsHashedLineSymbolLayer(True, 2.2 * size)
    hashes.setIntervalUnit(_POINTS)
    hashes.setHashLength(5 * size)
    hashes.setHashLengthUnit(_POINTS)
    hashes.setOffset(-2.5 * size)  # cuesta abajo con el sentido de las curvas de GDAL
    hashes.setOffsetUnit(_POINTS)
    hashes.setSubSymbol(symbol_of(QgsLineSymbol, [_line(color, 0.5 * size)]))
    return symbol_of(QgsLineSymbol, [hashes])


def coast(color, size=1.0):
    """Agua con playa, barranco, degradado hacia el centro y ocho líneas de agua."""
    inset = "buffer($geometry, -%r)" % float(size)
    light = _mix(color, WHITE, 0.45)

    def copy(fill_color, x, y):
        return _generated("translate(%s, %r, %r)" % (inset, x * size, y * size), "Fill", symbol_of(QgsFillSymbol, [_fill(fill_color)]))

    water = QgsShapeburstFillSymbolLayer(light, QColor(color))
    water.setUseWholeShape(False)
    water.setMaxDistance(14 * size)
    water.setDistanceUnit(_POINTS)
    dashes = ((23, 4, 9, 3), (17, 5, 8, 4), (14, 6, 9, 5), (12, 7, 5, 6), (9, 8, 6, 7), (8, 9, 4, 11), (6, 12, 4, 9), (4, 13, 3, 15))
    layers = [
        _fill(color),                              # cauces finos que el recorte de 1 pt borraría
        copy(_mix(color, "#000000", 0.45), -1, -1),  # barranco: arriba a la izquierda
        copy(QColor(SAND), 1, 1),                  # playa: abajo a la derecha
        _generated(inset, "Fill", symbol_of(QgsFillSymbol, [water])),
    ]
    for index, dash in enumerate(dashes):
        ring = "boundary(buffer($geometry, -%r))" % ((2.5 + 1.9 * index) * size)
        layers.append(_generated(ring, "Line", symbol_of(QgsLineSymbol, 
            [_line(_alpha(WHITE, 0.65 - 0.07 * index), 0.5 * size, dash=[v * size for v in dash])])))
    return symbol_of(QgsFillSymbol, layers)


def coastal_stipple(color, size=1.0):
    """Tierra rodeada de anillos de puntos, más densos junto a la costa."""
    layers = []
    for index, count in enumerate((420, 260, 150, 80, 38, 16)):
        inner, outer = 4.0 * index * size, 4.0 * (index + 1) * size
        layers.append(_generated("difference(buffer($geometry, %r), buffer($geometry, %r))" % (outer, inner), "Fill",
                                 symbol_of(QgsFillSymbol, [_texture(textures.stipple(_name(color), count), 72 * size)])))
    land = _fill("#f4efe2")
    border = _line(color, 0.6 * size)
    land.setRenderingPass(1)  # la tierra tapa los puntos de las islas vecinas
    border.setRenderingPass(1)
    return symbol_of(QgsFillSymbol, layers + [land, border])


def watercolor(color, size=1.0):
    """Acuarela: pigmento acumulado en el borde y contorno a lápiz tembloroso, sobre papel."""
    layers = [_texture(textures.watercolor(_name(color)), 180 * size)]
    for distance, opacity in ((14, 0.3), (5, 0.4), (1.5, 0.4)):
        wash = QgsShapeburstFillSymbolLayer(_alpha(color, opacity), _alpha(color, 0))
        wash.setUseWholeShape(False)
        wash.setMaxDistance(distance * size)
        wash.setDistanceUnit(_POINTS)
        layers.append(wash)
    layers.append(_texture(textures.paper(), 110 * size))
    pencil = _mix(color, "#202020", 0.7)
    for amplitude, period, seed in ((1.2, 22, 3), (1.8, 31, 11)):
        expression = _wavy(amplitude * size, period * size, seed).replace("$geometry", "boundary($geometry)")
        layers.append(_generated(expression, "Line", symbol_of(QgsLineSymbol, [_line(_alpha(pencil, 0.45), 0.6 * size)])))
    return symbol_of(QgsFillSymbol, layers)


def watercolor_line(color, size=1.0):
    pencil = _mix(color, "#202020", 0.4)
    return symbol_of(QgsLineSymbol, [_line(_alpha(color, 0.25), 4 * size)] + [
        _generated(_wavy(amplitude * size, period * size, seed), "Line",
                   symbol_of(QgsLineSymbol, [_line(_alpha(pencil, 0.5), 0.7 * size, dash=[v * size for v in dash])]))
        for amplitude, period, seed, dash in ((1.0, 22, 3, (30, 3, 17, 2)), (1.6, 31, 11, (21, 4, 38, 3)))])


def cut_paper(color, size=1.0):
    """Papel recortado: sombras escalonadas abajo a la derecha, hoja con grano y canto iluminado."""
    shadows = [_moved_fill(_alpha("#000000", opacity), shift * size, shift * size)
               for shift, opacity in ((6, 0.06), (4.5, 0.08), (3, 0.1), (1.5, 0.16))]
    rim = _generated("boundary(buffer($geometry, -%r))" % (0.6 * size), "Line",
                     symbol_of(QgsLineSymbol, [_line(_mix(color, WHITE, 0.55), 1.2 * size)]))
    return symbol_of(QgsFillSymbol, shadows + [_fill(color), _texture(textures.paper(), 110 * size), rim, _line(_alpha("#000000", 0.25), 0.3 * size)])


def tanaka(color, size=1.0):
    """Curvas iluminadas: luz arriba a la izquierda y sombra abajo a la derecha de cada escalón."""
    return symbol_of(QgsFillSymbol, [_moved_fill("#000000", size, size), _moved_fill(WHITE, -size, -size), _fill(color)])


def fade_symbol(color, size=1.0):
    """Velo del exterior: transparente junto al área y casi opaco a 30 pt."""
    veil = QgsShapeburstFillSymbolLayer(_alpha(color, 0), _alpha(color, 0.85))
    veil.setUseWholeShape(False)
    veil.setMaxDistance(30 * size)
    veil.setDistanceUnit(_POINTS)
    # El renderizador invertido corta el exterior en el borde del mapa: se amplía para que el degradado no nazca ahí.
    outside = "difference(buffer(bounds($geometry), %r), difference(bounds($geometry), $geometry))" % (60 * size)
    inner = symbol_of(QgsFillSymbol, [veil])
    inner.setClipFeaturesToExtent(False)
    symbol = symbol_of(QgsFillSymbol, [_generated(outside, "Fill", inner)])
    symbol.setClipFeaturesToExtent(False)
    return symbol


def cased_line(color, size=1.0):
    """Línea con borde de contraste; los bordes van debajo de todas las líneas para que los cruces queden limpios."""
    dark = QColor(color).lightness() > 110
    case = _line(_mix(color, "#000000", 0.75) if dark else WHITE, 4.6 * size)
    core = _line(color, 2.6 * size)
    core.setRenderingPass(1)
    return symbol_of(QgsLineSymbol, [case, core])


def inner_band(color, size=1.0):
    """Mapa político: relleno claro, dos bandas interiores del color y límite de puntos."""
    layers = [_fill(_mix(color, WHITE, 0.75))]
    for width, opacity in ((9, 0.35), (4, 0.6)):
        layers.append(_generated("difference($geometry, buffer($geometry, -%r))" % (width * size), "Fill",
                                 symbol_of(QgsFillSymbol, [_fill(_alpha(color, opacity))])))
    layers.append(_line("#3a3a3a", 0.9 * size, dash=[0.1 * size, 2.4 * size]))
    return symbol_of(QgsFillSymbol, layers)


def smoke(color, size=1.0):
    """Límites suaves: transparente en el borde y pleno hacia adentro (humo, niebla, zonas graduales)."""
    puff = QgsShapeburstFillSymbolLayer(_alpha(color, 0), _alpha(color, 0.85))
    puff.setUseWholeShape(False)
    puff.setMaxDistance(16 * size)
    puff.setDistanceUnit(_POINTS)
    puff.setBlurRadius(8)
    return symbol_of(QgsFillSymbol, [puff])


def cross_stitch(color, size=1.0):
    """Punto de cruz: puntadas de 12 pt con sombra, hilo y brillo."""
    stitch = []
    for thread, width in ((_alpha("#000000", 0.3), 4), (QColor(color), 2.4), (_alpha(WHITE, 0.5), 0.75)):
        cross = QgsSimpleMarkerSymbolLayer(Qgis.MarkerShape.Cross2, 8.5 * size)
        cross.setSizeUnit(_POINTS)
        cross.setStrokeColor(thread)
        cross.setStrokeWidth(width * size)
        cross.setStrokeWidthUnit(_POINTS)
        cross.setPenCapStyle(Qt.PenCapStyle.RoundCap)
        stitch.append(cross)
    grid = QgsPointPatternFillSymbolLayer()
    for setter in (grid.setDistanceX, grid.setDistanceY):
        setter(12 * size)
    grid.setDistanceXUnit(_POINTS)
    grid.setDistanceYUnit(_POINTS)
    grid.setClipMode(Qgis.MarkerClipMode.CentroidWithin)  # sin puntadas cortadas en el borde
    grid.setSubSymbol(symbol_of(QgsMarkerSymbol, stitch))
    return symbol_of(QgsFillSymbol, [grid])


def surf(color, size=1.0):
    """Oleaje: franjas onduladas con degradado sobre el color del agua."""
    return symbol_of(QgsFillSymbol, [_fill(color), _texture(textures.waves(_name(_mix(color, WHITE, 0.6))), 120 * size)])


def woodcut(color, size=1.0):
    """Grabado en madera: vetas entintadas sobre un tono claro del mismo color."""
    return symbol_of(QgsFillSymbol, [_fill(_mix(color, "#f3e6c8", 0.75)), _texture(textures.wood(_name(color)), 100 * size),
                          _line(color, 1.2 * size)])


def shadowed_hatch(color, size=1.0):
    """Rayado que proyecta sombra sobre el mapa."""
    layers = []
    for thread, width, offset in ((_alpha("#000000", 0.18), 3.2, 1.6), (_alpha("#000000", 0.3), 2.2, 1.2), (QColor(color), 1.8, 0)):
        hatch = QgsLinePatternFillSymbolLayer()
        hatch.setLineAngle(45)
        hatch.setDistance(8 * size)
        hatch.setDistanceUnit(_POINTS)
        hatch.setOffset(-offset * size)
        hatch.setOffsetUnit(_POINTS)
        hatch.setSubSymbol(symbol_of(QgsLineSymbol, [_line(thread, width * size)]))
        layers.append(hatch)
    return symbol_of(QgsFillSymbol, layers + [_line(color, 1.2 * size)])


def generalized(color, size=1.0):
    """Generalización al vuelo: quita salientes y entrantes de menos de unos 6 pt a cualquier escala."""
    d = 3.0 * size
    shape = "buffer(buffer(buffer($geometry, -%r), %r), -%r)" % (d, 2 * d, d)
    return symbol_of(QgsFillSymbol, [_generated(shape, "Fill", symbol_of(QgsFillSymbol, [_fill(color), _line(_mix(color, "#000000", 0.4), 0.7 * size)]))])


def peeled_edge(color, size=1.0):
    """Área despegada: sombra que aparece poco a poco hacia la esquina inferior derecha."""
    layers = []
    for shift in (9, 7, 5, 3, 1.5):
        shade = QgsGradientFillSymbolLayer()
        shade.setGradientColorType(Qgis.GradientColorSource.ColorRamp)
        shade.setColorRamp(_ramp((0.0, _alpha("#000000", 0)), (0.45, _alpha("#000000", 0)), (1.0, _alpha("#000000", 0.28))))
        shade.setReferencePoint1(QPointF(0, 0))
        shade.setReferencePoint2(QPointF(1, 1))
        moved = "difference(translate($geometry, %r, %r), $geometry)" % (shift * size, shift * size)
        layers.append(_generated(moved, "Fill", symbol_of(QgsFillSymbol, [shade])))
    return symbol_of(QgsFillSymbol, layers + [_line(color, 1.2 * size)])


def _drawn(kind, color, width, variant):
    """Dibujo a pluma; ``variant`` es una expresión entera que elige una de las versiones."""
    images = drawings.variants(kind)
    marker = QgsSvgMarkerSymbolLayer(images[0], width)
    marker.setSizeUnit(_POINTS)
    marker.setFillColor(QColor(color))
    marker.setStrokeColor(_mix(color, "#2a1d12", 0.85))
    marker.setVerticalAnchorPoint(Qgis.VerticalAnchorPoint.Bottom if hasattr(Qgis, "VerticalAnchorPoint")
                                  else QgsSvgMarkerSymbolLayer.Bottom)
    marker.setDataDefinedProperty(symbol_layer_property("Name"), QgsProperty.fromExpression(
        "array_get(array(%s), (%s) %% %d)" % (",".join("'%s'" % image for image in images), variant, len(images))))
    return marker


def _drawn_point(kind, width):
    return lambda color, size=1.0: symbol_of(QgsMarkerSymbol, [_drawn(kind, color, width * size, "$id")])


def _drawn_area(kind, width, step_x, step_y):
    """Área cubierta de dibujos en tresbolillo, algo desordenados."""
    def build(color, size=1.0):
        grid = QgsPointPatternFillSymbolLayer()
        grid.setDistanceX(step_x * size)
        grid.setDistanceY(step_y * size)
        grid.setDisplacementX(step_x * size / 2)
        grid.setMaximumRandomDeviationX(step_x * size * 0.16)
        grid.setMaximumRandomDeviationY(step_y * size * 0.16)
        for setter in (grid.setDistanceXUnit, grid.setDistanceYUnit, grid.setDisplacementXUnit,
                       grid.setRandomDeviationXUnit, grid.setRandomDeviationYUnit):
            setter(_POINTS)
        grid.setSeed(7)
        grid.setClipMode(Qgis.MarkerClipMode.CentroidWithin)
        grid.setSubSymbol(symbol_of(QgsMarkerSymbol, [_drawn(kind, color, width * size,
                                                  "abs(@symbol_marker_row * 7 + @symbol_marker_column * 3)")]))
        return symbol_of(QgsFillSymbol, [grid])
    return build


def _cube_faces(center, radius, color, opacity, edge):
    """Tres caras de un cubo isométrico inscrito en un hexágono con vértice arriba (expresiones ``x``, ``y``, ``r``)."""
    x, y = center
    half, side = "%s * 0.5" % radius, "%s * 0.8660254" % radius
    top, bottom = "make_point(%s, %s - %s)" % (x, y, radius), "make_point(%s, %s + %s)" % (x, y, radius)
    middle = "make_point(%s, %s)" % (x, y)
    corner = lambda sx, sy: "make_point(%s %s %s, %s %s %s)" % (x, sx, side, y, sy, half)
    faces = (((middle, corner("-", "-"), top, corner("+", "-")), _mix(color, WHITE, 0.35)),
             ((middle, corner("-", "-"), corner("-", "+"), bottom), QColor(color)),
             ((middle, corner("+", "-"), corner("+", "+"), bottom), _mix(color, "#000000", 0.3)))
    layers = []
    for points, paint in faces:
        shape = "make_polygon(make_line(%s))" % ", ".join(points + points[:1])
        layers.append((shape, symbol_of(QgsFillSymbol, [_fill(_alpha(paint, opacity)), _line(_alpha(edge, 0.8), 0.4)])))
    return layers


def cube_symbol(kind, color, size, field, maximum):
    """Cubo electoral: caja translúcida y dentro un cubo cuyo tamaño (área) sigue al valor."""
    radius = "%r" % (14.0 * size) if kind == POINT else "(sqrt(area($geometry) / 2.5980762) * %r)" % size
    x, y = "x(centroid($geometry))", "y(centroid($geometry))"
    share = "sqrt(clamp(0, coalesce(\"%s\", 0) / %r, 1))" % (field.replace('"', '""'), float(maximum))
    inner = "(%s * %s)" % (radius, share)
    lowered = "(%s + %s - %s)" % (y, radius, inner)  # apoyado en el fondo de la caja
    parts = _cube_faces((x, y), radius, _mix(color, WHITE, 0.6), 0.25, _mix(color, "#000000", 0.2))
    parts += _cube_faces((x, lowered), inner, color, 1.0, _mix(color, "#000000", 0.5))
    layers = [_generated("if(%s > 0, %s, NULL)" % (inner if index > 2 else "1", shape), "Fill", symbol)
              for index, (shape, symbol) in enumerate(parts)]
    return symbol_of(QgsMarkerSymbol, layers) if kind == POINT else symbol_of(QgsFillSymbol, layers)


# ---------------------------------------------------------------------------
# Catálogo y aplicación
# ---------------------------------------------------------------------------

FIREFLY, ORB, SHADOW, COMET, ILLUMINATE = "luciernaga", "orbe", "sombra", "cometa", "iluminar"
HACHURE, COAST, STIPPLE, WATERCOLOR = "achurado", "costa", "punteado", "acuarela"
PAPER, TANAKA, FADE = "papel", "tanaka", "velo"
SHIMMER, CASING, BAND, RIVER, SMOKE = "destello", "borde", "banda", "rio", "humo"
STITCH, SURF, WOODCUT, HATCH, GENERALIZE, PEEL = "cruz", "oleaje", "madera", "rayado", "generalizar", "despegado"

MOUNTAINS, HILLS, TREES, CUBES = "montanas", "cerros", "arboles", "cubos"

#: Recetas que necesitan un campo numérico.
NEEDS_FIELD = (TANAKA, CUBES)

# clave → (nombre, ayuda, color inicial, {geometría: función})
CATALOG = {
    FIREFLY: (tr("Luciérnaga"), tr("Resplandor con núcleo blanco. Pensado para mapas base oscuros."), "#00c8ff",
              {POINT: firefly_point, LINE: firefly_line, POLYGON: firefly_polygon}),
    SHIMMER: (tr("Luciérnaga con destello"), tr("Con rayos de luz. Para mapas base oscuros."), "#ffb347", {POINT: firefly_shimmer}),
    ORB: (tr("Esfera de vidrio"), tr("Siete degradados apilados."), "#c0392b", {POINT: glass_orb}),
    SHADOW: (tr("Límite con sombra"), tr("Trazo fino sobre una sombra difuminada."), "#ffffff",
             {LINE: boundary_shadow_line, POLYGON: boundary_shadow_polygon}),
    CASING: (tr("Línea con borde"), tr("Borde de contraste: se lee sobre cualquier fondo."), "#ffd23f", {LINE: cased_line}),
    RIVER: (tr("Río que se ensancha"), tr("Va de delgado a ancho en el sentido de la línea."), "#3f7fb5", {LINE: tapered_river}),
    COMET: (tr("Cometa"), tr("Degradado a lo largo: se nota hacia dónde va la línea."), "#ff7a1a", {LINE: comet}),
    ILLUMINATE: (tr("Iluminar el mapa base"), tr("Pone la capa en modo Superponer. Úsalo en una copia de la capa."), "#ffffff",
                 {LINE: illuminate_line, POLYGON: illuminate_polygon}),
    HACHURE: (tr("Achurado de curvas"), tr("Trazos cuesta abajo en curvas de nivel."), "#4a3728",
              {LINE: hachure_line}),
    TANAKA: (tr("Curvas iluminadas (Tanaka)"), tr("Polígonos de curvas, dibujados de abajo hacia arriba según la elevación."),
             CLOAK_GRAY, {POLYGON: tanaka}),
    COAST: (tr("Agua con costa"), tr("Playa, barranco y líneas de agua. Para polígonos de agua."), "#4f93b8", {POLYGON: coast}),
    STIPPLE: (tr("Punteado costero"), tr("Puntos alrededor de la tierra. Para polígonos de tierra."), "#2f5d7c",
              {POLYGON: coastal_stipple}),
    WATERCOLOR: (tr("Acuarela y lápiz"), tr("Pigmento en el borde y contorno a mano."), "#5b9a8b",
                 {LINE: watercolor_line, POLYGON: watercolor}),
    PAPER: (tr("Papel recortado"), tr("Hoja con canto iluminado y sombra."), "#e8dcc0", {POLYGON: cut_paper}),
    BAND: (tr("Banda interior (político)"), tr("Relleno claro, banda del color y límite de puntos."), "#c8553d", {POLYGON: inner_band}),
    SMOKE: (tr("Límites suaves"), tr("El color se desvanece en el borde, como humo."), "#6b5b53", {POLYGON: smoke}),
    SURF: (tr("Oleaje"), tr("Franjas onduladas. Para polígonos de agua."), "#3f7fa6", {POLYGON: surf}),
    WOODCUT: (tr("Grabado en madera"), tr("Vetas entintadas."), "#2f3e46", {POLYGON: woodcut}),
    STITCH: (tr("Punto de cruz"), tr("Puntadas en cuadrícula."), "#b5294e", {POLYGON: cross_stitch}),
    HATCH: (tr("Rayado con sombra"), tr("Rayas que proyectan sombra."), "#d1495b", {POLYGON: shadowed_hatch}),
    GENERALIZE: (tr("Generalizar al vuelo"), tr("Suaviza el contorno según la escala, sin cambiar los datos."), "#7a9e7e",
                 {POLYGON: generalized}),
    MOUNTAINS: (tr("Montañas a pluma"), tr("Dibujos de libro de fantasía."), "#efe3c4",
                {POINT: _drawn_point(drawings.MOUNTAIN, 34), POLYGON: _drawn_area(drawings.MOUNTAIN, 34, 27, 15)}),
    HILLS: (tr("Cerros a pluma"), tr("Dibujos de libro de fantasía."), "#e6dcb0",
            {POINT: _drawn_point(drawings.HILL, 26), POLYGON: _drawn_area(drawings.HILL, 26, 24, 12)}),
    TREES: (tr("Árboles a pluma"), tr("Dibujos de libro de fantasía."), "#a9b98a",
            {POINT: _drawn_point(drawings.TREE, 16), POLYGON: _drawn_area(drawings.TREE, 16, 12, 8)}),
    CUBES: (tr("Cubos por valor"), tr("Un cubo que se llena según el campo. Con hexágonos de vértice arriba encaja exacto."), "#3b6fb6",
            {POINT: None, POLYGON: None}),
    PEEL: (tr("Borde despegado"), tr("Sombra gradual en una esquina del área de interés."), "#ffffff", {POLYGON: peeled_edge}),
    FADE: (tr("Desvanecer el exterior"), tr("Velo fuera del área de interés."), "#ffffff", {POLYGON: fade_symbol}),
}

#: Recetas que cambian la capa entera y no conservan las clases.
WHOLE_LAYER = (FADE, TANAKA, ILLUMINATE)


def available(layer):
    """Claves de las recetas que valen para la geometría de la capa."""
    kind = geometry_kind(layer)
    return [key for key, item in CATALOG.items() if kind in item[3]]


def build_symbol(key, kind, color, size=1.0, field=None, maximum=1.0):
    if key not in CATALOG:
        raise RecipeError(tr("Receta desconocida: %s") % key)
    if kind not in CATALOG[key][3]:
        raise RecipeError(tr("«%s» no vale para esta geometría.") % CATALOG[key][0])
    if size <= 0:
        raise RecipeError(tr("El tamaño debe ser mayor que 0."))
    if key == CUBES:
        return cube_symbol(kind, QColor(color), float(size), field, maximum)
    return CATALOG[key][3][kind](QColor(color), float(size))


def has_classes(layer):
    return isinstance(layer.renderer(), (QgsCategorizedSymbolRenderer, QgsGraduatedSymbolRenderer))


def apply_recipe(layer, key, color, size=1.0, keep_classes=False, elevation_field=None):
    """Aplica la receta. Con ``keep_classes`` cada clase conserva su color y su etiqueta."""
    kind = geometry_kind(layer)
    maximum = 1.0
    if key in NEEDS_FIELD:
        index = layer.fields().indexOf(elevation_field) if elevation_field else -1
        if index < 0:
            raise RecipeError(tr("Elige un campo numérico."))
        if key == CUBES:
            maximum = layer.maximumValue(index)
            if not isinstance(maximum, (int, float)) or maximum <= 0:
                raise RecipeError(tr("El campo «%s» no tiene valores mayores que 0.") % elevation_field)
    symbol = build_symbol(key, kind, color, size, elevation_field, maximum)
    if keep_classes and key not in WHOLE_LAYER and has_classes(layer):
        renderer = layer.renderer().clone()
        if isinstance(renderer, QgsCategorizedSymbolRenderer):
            for index, category in enumerate(renderer.categories()):
                renderer.updateCategorySymbol(index, build_symbol(key, kind, category.symbol().color(), size,
                                                                    elevation_field, maximum))
        else:
            for index, item in enumerate(renderer.ranges()):
                renderer.updateRangeSymbol(index, build_symbol(key, kind, item.symbol().color(), size,
                                                                 elevation_field, maximum))
    else:
        renderer = QgsSingleSymbolRenderer(symbol)
    if key in (STIPPLE, CASING):
        renderer.setUsingSymbolLevels(True)
    if key == TANAKA:
        renderer.setOrderBy(QgsFeatureRequest.OrderBy([QgsFeatureRequest.OrderByClause('"%s"' % elevation_field, True)]))
        renderer.setOrderByEnabled(True)
    if key == FADE:
        renderer = QgsInvertedPolygonRenderer(renderer)
        renderer.setPreprocessingEnabled(True)
    layer.setRenderer(renderer)
    if key == ILLUMINATE:
        blend.apply_blend(layer, tr("Superponer"))
    elif key == TANAKA and QColor(color) == QColor(CLOAK_GRAY):
        blend.apply_blend(layer, tr("Luz fuerte"))  # el gris 50 % desaparece y solo quedan luz y sombra
    layer.triggerRepaint()
