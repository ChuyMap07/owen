"""Símbolos animados con lo nativo de QGIS: propiedades definidas por datos que dependen de ``@symbol_frame``.

QGIS redibuja solo la capa mientras se ve el mapa, y al exportar usa el número de cuadro. El proyecto se ve igual sin el
plugin. Los parámetros son los de ``CIMAnimatedSymbolProperties``: duración, inicio al azar, reversa, repetición y easing.
"""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtXml import QDomDocument
from qgis.core import (
    Qgis,
    QgsGeometryGeneratorSymbolLayer,
    QgsLineSymbol,
    QgsProperty,
    QgsReadWriteContext,
    QgsRenderContext,
    QgsSimpleLineSymbolLayer,
    QgsSimpleMarkerSymbolLayer,
    QgsSymbol,
    QgsSymbolLayer,
    QgsWkbTypes,
)

from .model import AnimationError
from .render import SECONDS_VARIABLE
from .i18n import tr


def symbol_of(kind, layers):
    """``QgsLineSymbol([capa])`` cierra el QGIS 3.28 de Ubuntu: así el símbolo sí se queda con las capas."""
    symbol = kind()
    for layer in layers:
        symbol.appendSymbolLayer(layer)
    if symbol.symbolLayerCount() > 1:
        symbol.deleteSymbolLayer(0)
    return symbol


PULSE, SPIN, BLINK, RADAR, FLOW, GROW = "pulso", "giro", "parpadeo", "onda", "flujo", "crecer"
EFFECTS = {
    PULSE: (tr("Pulso (cambia de tamaño)"), ("point",)),
    SPIN: (tr("Giro"), ("point",)),
    RADAR: (tr("Onda que se expande"), ("point",)),
    BLINK: (tr("Parpadeo"), ("point", "line", "polygon")),
    FLOW: (tr("Flujo a lo largo de la línea"), ("line",)),
    GROW: (tr("Crecimiento de la línea (al exportar)"), ("line",)),
}
LOOP, OSCILLATE = "Loop", "Oscillate"
REPEATS = {LOOP: tr("Repetir"), OSCILLATE: tr("Ida y vuelta")}
EASINGS = {
    "Linear": (tr("Constante"), "{0}"),
    "EaseIn": (tr("Acelera"), "({0})^2"),
    "EaseOut": (tr("Frena"), "(1 - (1 - {0})^2)"),
    "EaseInOut": (tr("Acelera y frena"), "(({0})^2 * (3 - 2 * {0}))"),
}
ORIGINAL_KEY = "simbologia_avanzada/animacion_original"
FRAME_RATE = 15


def _member(owner, scoped, name, legacy):
    container = getattr(owner, scoped, None)
    return getattr(container, name) if container is not None and hasattr(container, name) else getattr(owner, legacy)


def _layer_property(name):
    return _member(QgsSymbolLayer, "Property", name, "Property" + name)


def kind_of(layer):
    """``"point"``, ``"line"``, ``"polygon"`` o ``None``."""
    if layer is None or not hasattr(layer, "geometryType") or not hasattr(layer, "renderer"):
        return None
    for name, new, old in (("point", "Point", "PointGeometry"), ("line", "Line", "LineGeometry"),
                           ("polygon", "Polygon", "PolygonGeometry")):
        enum = getattr(Qgis, "GeometryType", None)
        value = getattr(enum, new) if enum is not None and hasattr(enum, new) else getattr(QgsWkbTypes, old)
        if layer.geometryType() == value:
            return name
    return None


def animate(symbol, fps=FRAME_RATE):
    settings = symbol.animationSettings()
    settings.setIsAnimated(True)
    settings.setFrameRate(fps)
    symbol.setAnimationSettings(settings)


def symbol_type(name):
    """``"Marker"``, ``"Line"`` o ``"Fill"`` como enum."""
    if hasattr(Qgis, "SymbolType"):
        return _member(Qgis, "SymbolType", name, name)
    return _member(QgsSymbol, "SymbolType", name, name)


def generator(expression, sub_symbol):
    """Capa de símbolo que dibuja ``sub_symbol`` (línea) sobre una geometría calculada."""
    layer = QgsGeometryGeneratorSymbolLayer.create({"geometryModifier": expression})
    layer.setSymbolType(symbol_type("Line"))
    layer.setSubSymbol(sub_symbol)
    return layer


def phase(duration=2.0, random_start=False, reverse=False, repeat=LOOP, easing="Linear", fps=FRAME_RATE):
    """Expresión de 0 a 1 que recorre el ciclo. Con inicio al azar, cada entidad empieza en otro momento."""
    if duration <= 0:
        raise AnimationError(tr("La duración debe ser mayor que cero."))
    if repeat not in REPEATS or easing not in EASINGS:
        raise AnimationError(tr("Repetición o ritmo desconocido: {repeat} / {easing}").format(repeat=repeat, easing=easing))
    offset = " + $id * 0.618034" if random_start else ""
    cycle = f"((coalesce(@symbol_frame, 0) / {fps * duration:.6g}{offset}) % 1)"
    if repeat == OSCILLATE:
        cycle = f"(1 - abs(1 - 2 * ((coalesce(@symbol_frame, 0) / {2 * fps * duration:.6g}{offset}) % 1)))"
    if reverse:
        cycle = f"(1 - {cycle})"
    return EASINGS[easing][1].format(cycle)


def _existing(prop, fallback):
    """Expresión de una propiedad que ya estaba definida por datos, o el valor fijo."""
    if prop is not None and prop.isActive():
        text = prop.asExpression()
        if text:
            return f"coalesce({text}, {fallback})"
    return f"{fallback}"


def animate_symbol(symbol, effect, amount=0.4, color="#ffffff", **timing):
    """Agrega un efecto a un símbolo. ``amount`` es la intensidad (0 a 1)."""
    cycle = phase(**timing)
    if effect == PULSE:
        wave = f"(1 + {amount:g} * sin(2 * pi() * {cycle}))"
        base = _existing(symbol.dataDefinedSize(), symbol.size())
        symbol.setDataDefinedSize(QgsProperty.fromExpression(f"({base}) * {wave}"))
    elif effect == SPIN:
        base = _existing(symbol.dataDefinedAngle(), symbol.angle())
        symbol.setDataDefinedAngle(QgsProperty.fromExpression(f"({base}) + 360 * {cycle}"))
    elif effect == BLINK:
        key = _member(QgsSymbol, "Property", "Opacity", "PropertyOpacity")
        base = _existing(symbol.dataDefinedProperties().property(key), symbol.opacity() * 100)
        symbol.setDataDefinedProperty(key, QgsProperty.fromExpression(
            f"({base}) * (1 - {amount:g} * (0.5 - 0.5 * cos(2 * pi() * {cycle})))"))
    elif effect == RADAR:
        _add_radar(symbol, amount, color, cycle)
    elif effect == FLOW:
        _add_flow(symbol, amount, color, cycle)
    elif effect == GROW:
        _grow(symbol, timing.get("duration", 2.0), timing.get("easing", "Linear"))
    else:
        raise AnimationError(tr("Efecto desconocido: {effect}").format(effect=effect))
    animate(symbol, timing.get("fps", FRAME_RATE))
    return symbol


def _add_radar(symbol, amount, color, cycle):
    size = symbol.size()
    ring = QgsSimpleMarkerSymbolLayer()
    ring.setSize(size)
    ring.setSizeUnit(symbol.sizeUnit())
    ring.setColor(QColor(0, 0, 0, 0))
    ring.setStrokeColor(QColor(color))
    ring.setStrokeWidth(0.5)
    base = _existing(symbol.dataDefinedSize(), size)
    ring.setDataDefinedProperty(_layer_property("Size"),
                                QgsProperty.fromExpression(f"({base}) * (1 + {6 * amount:g} * {cycle})"))
    ring.setDataDefinedProperty(_layer_property("StrokeColor"), QgsProperty.fromExpression(
        f"set_color_part('{QColor(color).name()}', 'alpha', 255 * (1 - {cycle}))"))
    symbol.insertSymbolLayer(0, ring)


def trail_expression(head, tail, start, end):
    """Tramo de la línea entre dos partes de la estela (0 = cola, 1 = cabeza); nulo si queda fuera."""
    low = f"max(0, {head} - {tail} * {1 - start:.6g})"
    high = f"min(1, {head} - {tail} * {1 - end:.6g})"
    return (f"with_variable('a', {low}, with_variable('b', {high}, "
            "if(@b > @a, line_substring($geometry, @a * length($geometry), @b * length($geometry)), NULL)))")


def trail_layers(head, tail, color, width, steps=6, glow=False):
    """Estela que se desvanece hacia atrás: un tramo por paso, cada uno más opaco y más ancho."""
    layers = []
    for index in range(steps):
        strength = (index + 1) / steps
        cap = Qt.PenCapStyle.RoundCap if index == steps - 1 else Qt.PenCapStyle.FlatCap
        parts = []
        for scale, opacity in ((3.5, 0.18), (1.0, 1.0)) if glow else ((1.0, 1.0),):
            tone = QColor(color)
            tone.setAlphaF(opacity * strength**1.5)
            line = QgsSimpleLineSymbolLayer(tone, width * scale * (0.5 + 0.5 * strength))
            line.setPenCapStyle(cap)
            parts.append(line)
        layers.append(generator(trail_expression(head, tail, index / steps, strength), symbol_of(QgsLineSymbol, parts)))
    return layers


def _add_flow(symbol, amount, color, cycle):
    tail = max(0.05, amount)
    for layer in trail_layers(f"({cycle} * {1 + tail:g})", f"{tail:g}", color, max(0.4, symbol.width() * 0.8)):
        symbol.appendSymbolLayer(layer)


def _grow(symbol, duration, easing):
    """La línea se dibuja de principio a fin. Fuera de la exportación se ve completa."""
    done = EASINGS[easing][1].format(f"min(1, coalesce(@{SECONDS_VARIABLE}, {duration:g}) / {duration:g})")
    inner = symbol.clone()
    while symbol.symbolLayerCount() > 1:
        symbol.deleteSymbolLayer(0)
    symbol.changeSymbolLayer(0, generator(
        f"with_variable('b', {done}, if(@b > 0, line_substring($geometry, 0, @b * length($geometry)), NULL))", inner))


def _map_symbols(renderer, change):
    """Aplica ``change`` a cada símbolo de un renderizador (que ya es una copia)."""
    kind = renderer.type()
    if kind == "singleSymbol":
        renderer.setSymbol(change(renderer.symbol().clone()))
    elif kind == "categorizedSymbol":
        for index, category in enumerate(renderer.categories()):
            renderer.updateCategorySymbol(index, change(category.symbol().clone()))
    elif kind == "graduatedSymbol":
        for index, item in enumerate(renderer.ranges()):
            renderer.updateRangeSymbol(index, change(item.symbol().clone()))
    elif kind == "RuleRenderer":
        root = renderer.rootRule()
        for rule in root.descendants():
            if rule.symbol() is not None:
                rule.setSymbol(change(rule.symbol().clone()))
    else:
        raise AnimationError(tr("Los símbolos animados funcionan con símbolo único, valores únicos, graduados y reglas."))


def is_animated(layer):
    renderer = layer.renderer()
    return renderer is not None and any(s.animationSettings().isAnimated() for s in renderer.symbols(QgsRenderContext()))


def apply(layer, effect, **options):
    """Anima la capa. Siempre parte de la simbología sin animar, así que no se acumulan efectos."""
    kind = kind_of(layer)
    if effect not in EFFECTS or kind not in EFFECTS[effect][1]:
        raise AnimationError(tr("Ese efecto no sirve para el tipo de geometría de la capa."))
    remove(layer)
    original = _to_xml(layer.renderer())
    renderer = layer.renderer().clone()
    _map_symbols(renderer, lambda symbol: animate_symbol(symbol, effect, **options))
    layer.setCustomProperty(ORIGINAL_KEY, original)
    layer.setRenderer(renderer)
    layer.triggerRepaint()


def remove(layer):
    """Vuelve a la simbología sin animar. Devuelve ``False`` si no había nada que quitar."""
    saved = str(layer.customProperty(ORIGINAL_KEY, "") or "")
    layer.removeCustomProperty(ORIGINAL_KEY)
    # Si la simbología cambió después, ya no está animada y lo guardado es viejo
    if not saved or not is_animated(layer):
        return False
    layer.setRenderer(_from_xml(saved))
    layer.triggerRepaint()
    return True


def _to_xml(renderer):
    document = QDomDocument("animacion")
    document.appendChild(renderer.save(document, QgsReadWriteContext()))
    return document.toString()


def _from_xml(text):
    from qgis.core import QgsFeatureRenderer

    document = QDomDocument()
    document.setContent(text)
    renderer = QgsFeatureRenderer.load(document.documentElement(), QgsReadWriteContext())
    if renderer is None:
        raise AnimationError(tr("No se pudo recuperar la simbología anterior a la animación."))
    return renderer


