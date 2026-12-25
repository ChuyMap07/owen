"""Simbología de rásteres al estilo ArcGIS Pro, con renderizadores nativos de QGIS.

* **Estirar**              → pseudocolor continuo (rampa interpolada) entre un mínimo y un máximo
                             calculados por mínimo-máximo, desviación estándar o recorte por porcentaje.
* **Clasificar**           → pseudocolor discreto con los mismos 7 métodos que las capas vectoriales.
* **Valores únicos**       → paletado, un color por valor.
* **Mapa de colores**      → paletado con la tabla de colores de la banda o un archivo ``.clr``.
* **Compuesto RGB**        → tres bandas con estirado.
* **Relieve sombreado**    → sombreado (hillshade).

Las estadísticas salen de una **muestra** de píxeles leída con la API de bloques, que es igual en
QGIS 3 y QGIS 4. Para estadísticas exactas en rásteres enormes, ArcGIS Pro también muestrea.
"""

import math

from qgis.PyQt.QtGui import QColor
from qgis.core import (
    QgsColorRampShader,
    QgsContrastEnhancement,
    QgsGradientColorRamp,
    QgsGradientStop,
    QgsHillshadeRenderer,
    QgsMultiBandColorRenderer,
    QgsPalettedRasterRenderer,
    QgsRasterShader,
    QgsSingleBandPseudoColorRenderer,
)

from ..compat import contrast_algorithm, shader_type, symbol_of
from . import classification as cls
from . import ramps
from ..i18n import tr

MIN_MAX = "minmax"
STD_DEV = "stddev"
PERCENT_CLIP = "percent_clip"
EQUALIZE = "equalize"
SPECIFICATION = "specification"
NONE = "none"
SQUARE_ROOT = "square_root"
LOGARITHM = "logarithm"
ESRI = "esri"
STRETCHES = {
    NONE: tr("Ninguno"),
    MIN_MAX: tr("Mínimo Máximo"),
    STD_DEV: tr("Desviación Típica"),
    PERCENT_CLIP: tr("Porcentaje recortado"),
    EQUALIZE: tr("Histograma de nivelación"),
    SPECIFICATION: tr("Especificación del histograma"),
    SQUARE_ROOT: tr("Raíz cuadrada"),
    LOGARITHM: tr("Logaritmo (aproximado)"),
    ESRI: tr("Esri (aproximado)"),
}
#: El realce de contraste de QGIS es lineal: el compuesto RGB solo admite estos.
RGB_STRETCHES = (NONE, MIN_MAX, STD_DEV, PERCENT_CLIP)
#: Tipos que deforman la rampa entre el mínimo y el máximo.
CURVES = (SQUARE_ROOT, LOGARITHM, ESRI)

DATASET = "dataset"
VIEW = "view"
CUSTOM = "custom"
STATISTICS = {
    DATASET: "Dataset",
    VIEW: tr("Extensión actual de la vista (DRA)"),
    CUSTOM: tr("Personalizado"),
}

MAX_UNIQUE_VALUES = 1024
MAX_DISCRETE_COLORS = 256
#: Tope de valores enteros del Discreto con colores repetidos: cada uno es una parada del renderizador.
MAX_REPEATED_VALUES = 5000
DEFAULT_SAMPLE = 250000


# ---------------------------------------------------------------------------
# Muestra de valores
# ---------------------------------------------------------------------------

def view_extent(canvas, layer):
    """Parte del ráster visible en el lienzo, en el SRC de la capa."""
    from qgis.core import QgsCoordinateTransform, QgsProject

    if canvas is None:
        raise ValueError(tr("No hay una vista de mapa para calcular las estadísticas."))
    extent = canvas.extent()
    source = canvas.mapSettings().destinationCrs()
    if source.isValid() and layer.crs().isValid() and source != layer.crs():
        extent = QgsCoordinateTransform(source, layer.crs(), QgsProject.instance()).transformBoundingBox(extent)
    visible = extent.intersect(layer.extent())
    if visible.isEmpty():
        raise ValueError(tr("La vista actual no cubre el ráster: acércate a él para usar sus estadísticas."))
    return visible


def sample_values(layer, band=1, max_pixels=DEFAULT_SAMPLE, extent=None):
    """Valores de una banda (sin "sin datos"), leídos a una resolución reducida si hace falta.

    ``extent`` (en el SRC de la capa) limita la lectura a una parte del ráster.
    """
    provider = layer.dataProvider()
    if provider is None or band < 1 or band > layer.bandCount():
        raise ValueError(tr("Elige una banda válida."))
    width, height = layer.width(), layer.height()
    if width <= 0 or height <= 0:
        return []
    full = layer.extent()
    if extent is not None:
        width = max(1, int(round(width * extent.width() / full.width())))
        height = max(1, int(round(height * extent.height() / full.height())))
    factor = max(1.0, math.sqrt((width * height) / float(max_pixels)))
    columns = max(1, int(width / factor))
    rows = max(1, int(height / factor))
    block = provider.block(band, extent if extent is not None else full, columns, rows)
    if block is None or not block.isValid():
        raise ValueError(tr("No se pudo leer la banda del ráster."))
    values = []
    has_no_data = block.hasNoDataValue() or block.hasNoData()
    for row in range(rows):
        for column in range(columns):
            if has_no_data and block.isNoData(row, column):
                continue
            value = block.value(row, column)
            if value is None or (isinstance(value, float) and not math.isfinite(value)):
                continue
            values.append(float(value))
    values.sort()
    return values


def stretch_range(values, method=MIN_MAX, std_factor=2.0, clip_low=0.5, clip_high=0.5):
    """``(mínimo, máximo)`` del estirado, como en ArcGIS Pro."""
    data = cls.clean_values(values)
    if not data:
        raise ValueError(tr("La banda no tiene valores."))
    if method in (MIN_MAX, EQUALIZE, SPECIFICATION, NONE, *CURVES):
        return data[0], data[-1]
    if method == STD_DEV:
        stats = cls.statistics(data)
        low = max(data[0], stats["mean"] - float(std_factor) * stats["std_dev"])
        high = min(data[-1], stats["mean"] + float(std_factor) * stats["std_dev"])
        return low, high
    if method == PERCENT_CLIP:
        return _percentile(data, float(clip_low)), _percentile(data, 100.0 - float(clip_high))
    raise ValueError(tr("Tipo de extensión desconocido: {method}").format(method=method))


def unstretched_range(layer, band, values):
    """Rango de "Ninguno": todo el del tipo de píxel entero, como ArcGIS Pro; en los decimales, el de los datos.

    Con decimales ArcGIS Pro dibuja todo de un solo color (el centro de la rampa), así que ahí no se imita.
    """
    from qgis.core import Qgis

    types, kind = getattr(Qgis, "DataType", Qgis), layer.dataProvider().dataType(int(band))
    for name, limits in {"Byte": (0, 2 ** 8 - 1), "Int8": (-(2 ** 7), 2 ** 7 - 1), "UInt16": (0, 2 ** 16 - 1), "Int16": (-(2 ** 15), 2 ** 15 - 1),
                         "UInt32": (0, 2 ** 32 - 1), "Int32": (-(2 ** 31), 2 ** 31 - 1)}.items():
        if hasattr(types, name) and kind == getattr(types, name):
            return float(limits[0]), float(limits[1])
    return stretch_range(values, MIN_MAX)


def _percentile(sorted_values, percent):
    percent = max(0.0, min(100.0, percent))
    if len(sorted_values) == 1:
        return sorted_values[0]
    position = percent / 100.0 * (len(sorted_values) - 1)
    lower = int(math.floor(position))
    upper = min(len(sorted_values) - 1, lower + 1)
    weight = position - lower
    return sorted_values[lower] * (1 - weight) + sorted_values[upper] * weight


# ---------------------------------------------------------------------------
# Renderizadores
# ---------------------------------------------------------------------------

def _pseudocolor(layer, band, items, minimum, maximum, kind, ramp=None):
    shader_function = QgsColorRampShader(float(minimum), float(maximum))
    shader_function.setColorRampType(shader_type(kind))
    shader_function.setColorRampItemList(items)
    if ramp is not None:
        shader_function.setSourceColorRamp(ramp.clone())
    shader = QgsRasterShader()
    shader.setRasterShaderFunction(shader_function)
    renderer = QgsSingleBandPseudoColorRenderer(layer.dataProvider(), int(band), shader)
    renderer.setClassificationMin(float(minimum))
    renderer.setClassificationMax(float(maximum))
    return renderer


SAMPLES = 32


LOG_SCALE = 255.0


def _inverse_curve(curve, position, minimum, maximum):
    """Valor donde aparece el color de la posición ``position`` (0 a 1) de la rampa.

    * Raíz cuadrada: medida en ArcGIS Pro 3.4, interpola en ``√valor`` (no en la raíz de la posición).
    * Logarítmico: ArcGIS no publica su fórmula; se usa ``log(1 + 255 t) / log(256)``.
    """
    span = maximum - minimum
    if curve == SQUARE_ROOT:
        if minimum < 0:  # sin raíz real: se mide desde el mínimo
            return minimum + span * position ** 2
        low, high = math.sqrt(minimum), math.sqrt(maximum)
        return (low + position * (high - low)) ** 2
    if curve == LOGARITHM:
        return minimum + span * ((1.0 + LOG_SCALE) ** position - 1.0) / LOG_SCALE
    return minimum + span * position


def esri_position(value, mean):
    """Curva «Esri»: ``valor² / (valor² + media²)``.

    Ajustada a lo que dibuja ArcGIS Pro 3.4 en un ráster de 8 bits (diferencia de hasta 3 niveles de 255 por encima
    de 50; por debajo ArcGIS oscurece un poco más). No llega al último color de la rampa y no usa gamma.
    """
    return value * value / (value * value + mean * mean) if value > 0 else 0.0


SPECIFICATION_SAMPLES = 128


def clean_points(points):
    """Puntos ``(entrada, salida)`` ordenados por entrada; la salida va de 0 a 255."""
    clean = sorted((float(x), min(255.0, max(0.0, float(y)))) for x, y in points)
    if len(clean) < 2:
        raise ValueError(tr("La especificación de histograma necesita al menos dos puntos."))
    if any(b[0] <= a[0] for a, b in zip(clean, clean[1:])):
        raise ValueError(tr("Hay dos puntos de la especificación con el mismo valor de entrada."))
    return clean


def mapping_from_points(points, smooth=False):
    """Puntos de quiebre → pares ``(valor, posición en la rampa de 0 a 1)``.

    ``smooth`` une los puntos con una curva cúbica monótona (Fritsch-Carlson), que no se pasa de ellos.
    """
    points = clean_points(points)
    xs, ys = [p[0] for p in points], [p[1] / 255.0 for p in points]
    steps = [b - a for a, b in zip(xs, xs[1:])]
    slopes = [(b - a) / h for a, b, h in zip(ys, ys[1:], steps)]
    tangents = [slopes[0]]
    for h0, h1, s0, s1 in zip(steps, steps[1:], slopes, slopes[1:]):
        if s0 * s1 <= 0:
            tangents.append(0.0)
        else:
            w0, w1 = 2 * h1 + h0, h1 + 2 * h0
            tangents.append((w0 + w1) / (w0 / s0 + w1 / s1))
    tangents.append(slopes[-1])
    pairs = []
    count = max(2, SPECIFICATION_SAMPLES // len(steps))
    for i, h in enumerate(steps):
        for j in range(count):
            t = j / count
            if smooth:
                y = ((1 + 2 * t) * (1 - t) ** 2 * ys[i] + t * (1 - t) ** 2 * h * tangents[i]
                     + t * t * (3 - 2 * t) * ys[i + 1] + t * t * (t - 1) * h * tangents[i + 1])
            else:
                y = ys[i] + (ys[i + 1] - ys[i]) * t
            pairs.append((xs[i] + h * t, min(1.0, max(0.0, y))))
    pairs.append((xs[-1], ys[-1]))
    return pairs


def reference_quantiles(values):
    """Forma del histograma de referencia: posición (0 a 1 entre su mínimo y su máximo) de cada cuantil."""
    data = cls.clean_values(values)
    if not data or data[-1] <= data[0]:
        raise ValueError(tr("El ráster de referencia no tiene suficiente variación."))
    span = data[-1] - data[0]
    return [(_percentile(data, 100.0 * i / (SPECIFICATION_SAMPLES - 1)) - data[0]) / span for i in range(SPECIFICATION_SAMPLES)]


def quantiles_from_histogram(counts):
    """Lo mismo que ``reference_quantiles``, desde los conteos de un histograma de intervalos iguales."""
    counts = [max(0.0, float(c)) for c in counts or []]
    total = sum(counts)
    if len(counts) < 2 or total <= 0:
        raise ValueError(tr("El histograma de referencia está vacío."))
    result, index, below = [], 0, 0.0
    for i in range(SPECIFICATION_SAMPLES):
        target = total * i / (SPECIFICATION_SAMPLES - 1)
        while index < len(counts) - 1 and (counts[index] == 0 or below + counts[index] < target):
            below += counts[index]
            index += 1
        inside = (target - below) / counts[index] if counts[index] else 1.0
        result.append((index + min(1.0, max(0.0, inside))) / len(counts))
    return result


def mapping_from_reference(values, quantiles):
    """Igualación de histogramas: cada cuantil de los datos toma la posición del mismo cuantil de la referencia."""
    data = cls.clean_values(values)
    if not data:
        raise ValueError(tr("La banda no tiene valores."))
    last = len(quantiles) - 1
    return [(_percentile(data, 100.0 * i / last), float(q)) for i, q in enumerate(quantiles)]


def _stretch_items(ramp, minimum, maximum, gamma, invert, equalize_values, curve=None, center=0.5, mapping=None):
    """Paradas ``(valor, color)`` del estirado.

    * **Gamma**: el color en la posición ``p`` de la rampa aparece en ``mínimo + rango × p^gamma``
      (gamma > 1 aclara los valores medios, como en ArcGIS Pro).
    * **Invertir**: la rampa se recorre de atrás hacia adelante.
    * **Ecualización de histograma**: cada color ocupa el mismo número de píxeles (las paradas
      se ponen en los cuantiles de los datos).
    * **Especificación de histograma** (``mapping``): pares ``(valor, posición)`` ya calculados.
    * **Curvas** (``CURVES``): ver ``_inverse_curve`` y ``esri_position``.
    """
    span = float(maximum) - float(minimum)
    stops = ramps.ramp_stops(ramp)
    if mapping is not None:
        pairs = [(v, ramps.ramp_color_at(ramp, 1 - p if invert else p)) for v, p in mapping]
    elif equalize_values is not None:
        data = cls.clean_values(equalize_values)
        positions = [i / (SAMPLES - 1) for i in range(SAMPLES)]
        values = [_percentile(data, p * 100.0) for p in positions]
        pairs = [(v, ramps.ramp_color_at(ramp, 1 - p if invert else p)) for v, p in zip(values, positions)]
    elif curve == ESRI:
        base = min(0.0, float(minimum))
        mean = max(float(minimum) + span * center - base, span * 1e-6)
        values = [float(minimum) + span * i / (2 * SAMPLES - 1) for i in range(2 * SAMPLES)]
        positions = [esri_position(v - base, mean) for v in values]
        pairs = [(v, ramps.ramp_color_at(ramp, 1 - p if invert else p)) for v, p in zip(values, positions)]
    else:
        if gamma != 1.0 or curve in CURVES:
            positions = [i / (SAMPLES - 1) for i in range(SAMPLES)]
            colors = [(p, ramps.ramp_color_at(ramp, p)) for p in positions]
        else:
            colors = list(stops)
        if invert:
            colors = [(1 - p, c) for p, c in reversed(colors)]
        pairs = [(_inverse_curve(curve, p ** gamma, float(minimum), float(maximum)), c) for p, c in colors]
    # Los valores deben crecer estrictamente: se descartan los repetidos (queda el último).
    items = []
    for value, color in pairs:
        if items and value <= items[-1][0]:
            items[-1] = (items[-1][0], color)
        else:
            items.append((value, color))
    return items


def _add_background(pairs, value, color):
    """Intercala el color de fondo justo en ``value`` sin cambiar los valores vecinos."""
    value = float(value)
    gap = max(abs(value), pairs[-1][0] - pairs[0][0]) * 1e-6
    below, above = value - gap, value + gap

    def color_at(position):
        if position <= pairs[0][0]:
            return QColor(pairs[0][1])
        for (v0, c0), (v1, c1) in zip(pairs, pairs[1:]):
            if position <= v1:
                t = (position - v0) / (v1 - v0)
                a, b = QColor(c0), QColor(c1)
                return QColor(*(int(round(x + (y - x) * t)) for x, y in zip(a.getRgb(), b.getRgb())))
        return QColor(pairs[-1][1])

    spike = [(below, color_at(below)), (value, QColor(color)), (above, color_at(above))]
    return [p for p in pairs if p[0] < below] + spike + [p for p in pairs if p[0] > above]


def _center(mean, minimum, maximum):
    if mean is None:
        return 0.5
    return min(0.95, max(0.05, (float(mean) - float(minimum)) / (float(maximum) - float(minimum))))


def build_stretch(layer, band, ramp, minimum, maximum, decimals=2, gamma=1.0, invert=False, equalize_values=None,
                  curve=None, mean=None, background=None, mapping=None):
    """Rampa continua entre ``minimum`` y ``maximum`` (los valores fuera toman el color del extremo).

    ``curve``: uno de ``CURVES`` (``mean`` centra la de Esri); ``background``: ``(valor, color)`` del fondo.
    """
    if float(maximum) <= float(minimum):
        raise ValueError(tr("El máximo de la extensión debe ser mayor que el mínimo."))
    if float(gamma) <= 0:
        raise ValueError(tr("El gamma debe ser mayor que cero."))
    pairs = _stretch_items(ramp, minimum, maximum, float(gamma), bool(invert), equalize_values,
                           curve, _center(mean, minimum, maximum), mapping)
    if len(pairs) < 2:
        raise ValueError(tr("Los datos no tienen suficiente variación para este tipo de extensión."))
    if background is not None:
        pairs = _add_background(pairs, *background)
    items = []
    for index, (value, color) in enumerate(pairs):
        label = cls.format_number(value, decimals) if index in (0, len(pairs) - 1) else ""
        items.append(QgsColorRampShader.ColorRampItem(value, QColor(color), label))
    renderer = _pseudocolor(layer, band, items, minimum, maximum, "Interpolated", ramp)
    shader_function = renderer.shader().rasterShaderFunction()
    if hasattr(shader_function, "setClip"):
        shader_function.setClip(False)
    return renderer


def can_follow_view(method, background=False):
    """QGIS puede recalcular solo el mínimo y el máximo, no la ecualización, la media ni el fondo."""
    return method in (MIN_MAX, STD_DEV, PERCENT_CLIP, SQUARE_ROOT, LOGARITHM) and not background


def follow_view(renderer, method, std_factor=2.0, clip_low=0.5, clip_high=0.5, ramp=None, gamma=1.0, invert=False):
    """El propio QGIS recalcula el estirado con la vista al mover el mapa (también sin el plugin).

    Al recalcular, QGIS reparte la rampa de origen de forma lineal, así que gamma, inversión y curva
    se dejan ya aplicadas en esa rampa.
    """
    from qgis.core import QgsRasterMinMaxOrigin

    limits = {STD_DEV: "StdDev", PERCENT_CLIP: "CumulativeCut"}.get(method, "MinMax")
    origin = QgsRasterMinMaxOrigin()
    origin.setLimits(QgsRasterMinMaxOrigin.limitsFromString(limits))
    origin.setExtent(QgsRasterMinMaxOrigin.extentFromString("UpdatedCanvas"))
    origin.setStdDevFactor(float(std_factor))
    origin.setCumulativeCutLower(float(clip_low))
    origin.setCumulativeCutUpper(100.0 - float(clip_high))
    renderer.setMinMaxOrigin(origin)
    if ramp is not None:
        items = _stretch_items(ramp, 0.0, 1.0, float(gamma), bool(invert), None, method if method in CURVES else None)
        stops = [QgsGradientStop(position, QColor(color)) for position, color in items[1:-1]]
        shader = renderer.shader()
        function = shader.rasterShaderFunction()
        function.setSourceColorRamp(QgsGradientColorRamp(QColor(items[0][1]), QColor(items[-1][1]), False, stops))


def follows_view(renderer):
    origin = renderer.minMaxOrigin()
    return origin.extentString(origin.extent()) == "UpdatedCanvas"


def set_rgb_background(renderer, values):
    """Vuelve transparentes los píxeles cuyas tres bandas valen ``values`` (``None`` lo quita).

    QGIS compara la transparencia con los colores **ya estirados** (0 a 255), no con los valores de las
    bandas: hay que convertirlos, y los píxeles que acaban con el mismo color también se vuelven transparentes.
    """
    from qgis.core import QgsRasterTransparency

    transparency = QgsRasterTransparency()
    if values is not None:
        enhancements = (renderer.redContrastEnhancement(), renderer.greenContrastEnhancement(), renderer.blueContrastEnhancement())
        red, green, blue = (float(item.enhanceContrast(float(v))) for item, v in zip(enhancements, values))
        kind = QgsRasterTransparency.TransparentThreeValuePixel
        try:
            pixel = kind(red, green, blue, 0.0)  # QGIS 3.38+: opacidad
        except TypeError:
            pixel = kind()
            pixel.red, pixel.green, pixel.blue, pixel.percentTransparent = red, green, blue, 100.0
        transparency.setTransparentThreeValuePixelList([pixel])
    renderer.setRasterTransparency(transparency)


def build_discrete(layer, band, ramp, minimum, maximum, count, decimals=2, repeat=False):
    """Discreto. ``repeat``: como ArcGIS Pro, cada valor entero toma el color ``valor módulo count`` y los colores se
    repiten a lo largo del rango. Sin él, el rango se parte en ``count`` intervalos iguales, uno por color."""
    count = int(count)
    if not 2 <= count <= MAX_DISCRETE_COLORS:
        raise ValueError(tr("El número de colores debe estar entre 2 y {MAX_DISCRETE_COLORS}.").format(MAX_DISCRETE_COLORS=MAX_DISCRETE_COLORS))
    if float(maximum) <= float(minimum):
        raise ValueError(tr("El máximo de la extensión debe ser mayor que el mínimo."))
    if repeat:
        first, last = math.floor(float(minimum)), math.floor(float(maximum))
        if last - first >= MAX_REPEATED_VALUES:
            raise ValueError(tr("El ráster abarca {v} valores enteros y los colores repetidos admiten {MAX_REPEATED_VALUES}: acorta "
                                "el rango o desactiva «Repetir los colores».").format(v=last - first + 1, MAX_REPEATED_VALUES=MAX_REPEATED_VALUES))
        palette = [QColor(ramps.ramp_color_at(ramp, i / (count - 1))) for i in range(count)]
        # El color vale de ``n`` hasta justo antes de ``n + 1``.
        items = [QgsColorRampShader.ColorRampItem(n + 1 - 1e-6, palette[n % count], str(n)) for n in range(first, last + 1)]
        return _pseudocolor(layer, band, items, first, last + 1, "Discrete")
    step = (float(maximum) - float(minimum)) / count
    breaks = [float(minimum) + step * (i + 1) for i in range(count - 1)] + [float(maximum)]
    classification = cls.Classification(float(minimum), breaks)
    colors = [QColor(ramps.ramp_color_at(ramp, i / (count - 1))).name() for i in range(count)]
    return build_classified(layer, band, classification, colors, cls.range_labels(classification, decimals, first_as_range=True))


def build_classified(layer, band, classification, colors, labels):
    """Clases discretas: cada píxel toma el color de la primera clase cuyo límite superior lo contiene."""
    if not classification.breaks:
        raise ValueError(tr("No hay clases."))
    items = [
        QgsColorRampShader.ColorRampItem(float(upper), QColor(color), label)
        for upper, color, label in zip(classification.breaks, colors, labels)
    ]
    # Último límite "infinito" para que los valores por encima del máximo muestral no queden sin color.
    items[-1] = QgsColorRampShader.ColorRampItem(float("inf"), QColor(colors[-1]), labels[-1])
    return _pseudocolor(layer, band, items, classification.minimum, classification.breaks[-1], "Discrete")


def unique_raster_values(layer, band):
    """Valores únicos exactos de la banda (lectura nativa de QGIS). Error si parece continua."""
    classes = QgsPalettedRasterRenderer.classDataFromRaster(layer.dataProvider(), int(band))
    if len(classes) > MAX_UNIQUE_VALUES:
        raise ValueError(
            tr("La banda tiene más de {MAX_UNIQUE_VALUES} valores distintos: parece continua. Usa Extender o Clasificar.").format(MAX_UNIQUE_VALUES=MAX_UNIQUE_VALUES)
        )
    return sorted(float(item.value) for item in classes)


def build_unique(layer, band, entries):
    """``entries``: lista de ``{"value", "color", "label"}``."""
    classes = [
        QgsPalettedRasterRenderer.Class(float(item["value"]), QColor(item["color"]), item.get("label") or _value_label(item["value"]))
        for item in entries
    ]
    if not classes:
        raise ValueError(tr("No hay valores para mostrar."))
    return QgsPalettedRasterRenderer(layer.dataProvider(), int(band), classes)



# ---------------------------------------------------------------------------
# Mapa de colores (Colormap de ArcGIS Pro)
# ---------------------------------------------------------------------------

def colormap_from_band(layer, band):
    """Entradas ``{"value", "color", "label"}`` de la tabla de colores guardada en la banda (GeoTIFF paletado)."""
    table = layer.dataProvider().colorTable(int(band))
    if not table:
        raise ValueError(tr("La banda no tiene tabla de colores. Carga un archivo .clr o usa Valores únicos."))
    classes = QgsPalettedRasterRenderer.colorTableToClassData(table)
    # La tabla de un ráster de 8 bits trae 256 entradas: se dejan solo los valores que hay en la banda.
    try:
        present = set(unique_raster_values(layer, band))
    except ValueError:
        present = None
    if present:
        classes = [item for item in classes if float(item.value) in present]
    return _entries_from_classes(classes)


def colormap_from_file(path):
    """Lee un mapa de colores de ArcGIS (``.clr``: ``valor R G B`` por línea) o de QGIS (``.txt``).

    El lector es el nativo de QGIS (``classDataFromFile``), que acepta espacios, comas o tabuladores y una
    etiqueta opcional al final.
    """
    classes = QgsPalettedRasterRenderer.classDataFromFile(str(path))
    if not classes:
        raise ValueError(tr("No se encontraron colores en el archivo: {path}").format(path=path))
    return _entries_from_classes(classes)


COLOR_ARGB = getattr(getattr(QColor, "NameFormat", QColor), "HexArgb")


def _entries_from_classes(classes):
    entries = []
    for item in classes:
        color = QColor(item.color)
        entries.append({
            "value": float(item.value),
            "color": color.name(COLOR_ARGB) if color.alpha() < 255 else color.name(),
            "label": item.label or _value_label(item.value),
        })
    return sorted(entries, key=lambda entry: entry["value"])


def write_clr(path, entries):
    """Guarda las entradas como ``.clr`` de ArcGIS (``valor R G B``), legible también por QGIS."""
    with open(path, "w", encoding="utf-8") as handle:
        for entry in entries:
            color = QColor(entry["color"])
            value = float(entry["value"])
            text = str(int(value)) if value.is_integer() else repr(value)
            handle.write(f"{text} {color.red()} {color.green()} {color.blue()}\n")


# ---------------------------------------------------------------------------
# Rotar tono (CIMHueRotateEffect) en rásteres con colores propios
# ---------------------------------------------------------------------------

def rotate_color(color, degrees):
    """Gira el tono del color (HSV) conservando saturación, valor y transparencia. Los grises no cambian."""
    color = QColor(color)
    if color.hsvHue() < 0 or not degrees:
        return color
    hue = int(round(color.hsvHue() + float(degrees))) % 360
    return QColor.fromHsv(hue, color.hsvSaturation(), color.value(), color.alpha())


def rotate_hue(renderer, degrees):
    """Rota el tono de los colores de un renderizador paletado o pseudocolor (devuelve un clon).

    QGIS no tiene un filtro de rotación de tono para rásteres; en estos dos renderizadores los colores son
    datos del renderizador y se pueden girar uno a uno. Otros renderizadores lanzan ``ValueError``.
    """
    if isinstance(renderer, QgsPalettedRasterRenderer):
        classes = renderer.classes()
        rotated = [QgsPalettedRasterRenderer.Class(c.value, rotate_color(c.color, degrees), c.label) for c in classes]
        clone = QgsPalettedRasterRenderer(renderer.input(), renderer.band(), rotated)
        clone.copyCommonProperties(renderer)
        return clone
    if isinstance(renderer, QgsSingleBandPseudoColorRenderer):
        clone = renderer.clone()
        shader = clone.shader()
        function = shader.rasterShaderFunction() if shader is not None else None
        if function is None:
            raise ValueError(tr("El renderizador no tiene rampa de colores."))
        source = function.sourceColorRamp()
        if isinstance(source, QgsGradientColorRamp):  # QGIS la usa al recalcular con la vista
            stops = [QgsGradientStop(stop.offset, rotate_color(stop.color, degrees)) for stop in source.stops()]
            function.setSourceColorRamp(QgsGradientColorRamp(
                rotate_color(source.color1(), degrees), rotate_color(source.color2(), degrees), source.isDiscrete(), stops))
        items = function.colorRampItemList()
        function.setColorRampItemList([
            QgsColorRampShader.ColorRampItem(item.value, rotate_color(item.color, degrees), item.label) for item in items
        ])
        return clone
    raise ValueError(tr("Rotar tono solo se aplica a rásteres con colores (Extender con rampa, Clasificar, Discreto, "
                     "Valores únicos o Mapa de color)."))

def _value_label(value):
    value = float(value)
    return str(int(value)) if value.is_integer() else cls.format_number(value, 4, trim_zeros=True)


def build_rgb(layer, bands, ranges):
    """``bands``: (rojo, verde, azul); ``ranges``: tres ``(mínimo, máximo)``."""
    red, green, blue = (int(b) for b in bands)
    renderer = QgsMultiBandColorRenderer(layer.dataProvider(), red, green, blue)
    setters = (renderer.setRedContrastEnhancement, renderer.setGreenContrastEnhancement, renderer.setBlueContrastEnhancement)
    provider = layer.dataProvider()
    for band, (low, high), setter in zip((red, green, blue), ranges, setters):
        enhancement = QgsContrastEnhancement(provider.dataType(band))
        enhancement.setContrastEnhancementAlgorithm(contrast_algorithm("StretchToMinimumMaximum"))
        enhancement.setMinimumValue(float(low))
        enhancement.setMaximumValue(float(high))
        setter(enhancement)
    return renderer


def build_hillshade(layer, band, azimuth=315.0, altitude=45.0, z_factor=1.0, multidirectional=False):
    renderer = QgsHillshadeRenderer(layer.dataProvider(), int(band), float(azimuth), float(altitude))
    renderer.setZFactor(float(z_factor))
    renderer.setMultiDirectional(bool(multidirectional))
    return renderer


# ---------------------------------------------------------------------------
# Campo vectorial
# ---------------------------------------------------------------------------

MAGNITUDE_DIRECTION = "magnitude_direction"
U_V = "u_v"
GEOGRAPHIC = "geographic"
ARITHMETIC = "arithmetic"
MAX_ARROWS = 60000

SCALAR = "scalar"
ARROW = "arrow"
CLASSIFIED_ARROW = "classified_arrow"
WIND_BARBS = "wind_barbs"
BEAUFORT = "beaufort"
OCEAN = "ocean_current"
VECTOR_SYMBOLS = {
    ARROW: tr("Flecha simple"),
    CLASSIFIED_ARROW: tr("Flecha clasificada"),
    WIND_BARBS: tr("Barbas de viento"),
    BEAUFORT: tr("Viento Beaufort"),
    OCEAN: tr("Corriente oceánica"),
    SCALAR: tr("Escalar"),
}
#: Unidad → (nombre, nudos por unidad). 1 nudo = 1852 m/h.
SPEED_UNITS = {
    "m/s": (tr("Metros por segundo"), 3600 / 1852),
    "km/h": (tr("Kilómetros por hora"), 1000 / 1852),
    "nudos": (tr("Nudos"), 1.0),
    "ft/s": (tr("Pies por segundo"), 0.3048 * 3600 / 1852),
    "mph": (tr("Millas por hora"), 1609.344 / 1852),
}
#: Límites iniciales de las corrientes, en m/s. Son **nuestros**: no encontramos publicados los de Esri.
OCEAN_LIMITS = (0.25, 0.5, 0.75, 1.0)
#: Límite inferior en nudos de las fuerzas 1 a 12.
BEAUFORT_KNOTS = (1, 4, 7, 11, 17, 22, 28, 34, 41, 48, 56, 64)


def _read_grid(layer, band, columns, rows):
    provider = layer.dataProvider()
    block = provider.block(int(band), layer.extent(), columns, rows)
    if block is None or not block.isValid():
        raise ValueError(tr("No se pudo leer la banda {band} del ráster.").format(band=band))
    return block


def flow_to_geographic(direction, style=GEOGRAPHIC, comes_from=False):
    """Dirección en grados → rumbo geográfico (desde el norte, horario) hacia donde apunta la flecha."""
    value = float(direction)
    if style == ARITHMETIC:
        value = 90.0 - value  # aritmética: desde el este, antihorario
    if comes_from:
        value += 180.0  # meteorológica: de dónde viene
    return value % 360.0


def vector_field_layer(layer, band_a, band_b, mode=MAGNITUDE_DIRECTION, step=10, style=GEOGRAPHIC,
                       comes_from=False, name=None, symbol=ARROW, unit="m/s", legend_unit=None, limits=None):
    """Capa de puntos (una flecha cada ``step`` píxeles) para mostrar un campo vectorial.

    QGIS no tiene un renderizador de campo vectorial para rásteres, así que, igual que con los
    bins, se genera una capa nueva con ``magnitud`` y ``direccion`` (rumbo geográfico) lista
    para simbolizar con flechas.

    ``symbol``: uno de ``VECTOR_SYMBOLS``. Las barbas y Beaufort necesitan la unidad de los datos (``unit``).
    ``limits``: límites entre las clases de corriente oceánica, en ``legend_unit``.
    """
    from qgis.core import QgsFeature, QgsField, QgsFields, QgsGeometry, QgsPointXY, QgsVectorLayer

    from ..compat import field_type

    if symbol not in VECTOR_SYMBOLS:
        raise ValueError(tr("Tipo de símbolo desconocido: {symbol}").format(symbol=symbol))
    if unit not in SPEED_UNITS or (legend_unit or unit) not in SPEED_UNITS:
        raise ValueError(tr("Unidad de velocidad desconocida: {unit} / {legend_unit}").format(unit=unit, legend_unit=legend_unit))
    if symbol == OCEAN:
        if limits is None:
            limits = [limit * SPEED_UNITS["m/s"][1] / SPEED_UNITS[legend_unit or unit][1] for limit in OCEAN_LIMITS]
        limits = clean_limits(limits)
    wind = symbol in (WIND_BARBS, BEAUFORT, OCEAN)
    step = max(1, int(step))
    width, height = layer.width(), layer.height()
    columns, rows = max(1, width // step), max(1, height // step)
    if columns * rows > MAX_ARROWS:
        raise ValueError(tr("Saldrían {v} flechas (máximo {MAX_ARROWS}). Usa un paso mayor.").format(v=columns * rows, MAX_ARROWS=MAX_ARROWS))
    block_a, block_b = _read_grid(layer, band_a, columns, rows), _read_grid(layer, band_b, columns, rows)
    extent = layer.extent()
    cell_x, cell_y = extent.width() / columns, extent.height() / rows

    fields = QgsFields()
    for field_name in ("magnitud", "direccion", "valor_a", "valor_b"):
        fields.append(QgsField(field_name, field_type("Double")))
    if wind:
        fields.append(QgsField("nudos", field_type("Double")))
        fields.append(QgsField("clase", field_type("Int")))
    output = QgsVectorLayer("Point", name or tr("{name} · flechas").format(name=layer.name()), "memory")
    output.setCrs(layer.crs())
    provider = output.dataProvider()
    provider.addAttributes(list(fields))
    output.updateFields()

    features = []
    for row in range(rows):
        for column in range(columns):
            if block_a.isNoData(row, column) or block_b.isNoData(row, column):
                continue
            a, b = block_a.value(row, column), block_b.value(row, column)
            if mode == U_V:
                magnitude = math.hypot(a, b)
                bearing = math.degrees(math.atan2(a, b)) % 360.0  # u = este, v = norte
                if comes_from:
                    bearing = (bearing + 180.0) % 360.0
            else:
                magnitude = a
                bearing = flow_to_geographic(b, style, comes_from)
            feature = QgsFeature(output.fields())
            attributes = [float(magnitude), float(bearing), float(a), float(b)]
            if wind:
                knots = float(magnitude) * SPEED_UNITS[unit][1]
                if symbol == OCEAN:
                    speed = float(magnitude) if (legend_unit or unit) == unit else knots / SPEED_UNITS[legend_unit][1]
                    group = sum(1 for limit in limits if speed >= limit)
                else:
                    group = barb_knots(knots) if symbol == WIND_BARBS else beaufort_force(knots)
                attributes += [knots, group]
            feature.setAttributes(attributes)
            x = extent.xMinimum() + (column + 0.5) * cell_x
            y = extent.yMaximum() - (row + 0.5) * cell_y
            feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y)))
            features.append(feature)
    if not features:
        raise ValueError(tr("Las bandas no tienen valores válidos."))
    provider.addFeatures(features)
    output.updateExtents()
    if symbol == ARROW:
        style_arrows(output)
    elif symbol == SCALAR:
        style_arrows(output, shape="circle")
    elif symbol == CLASSIFIED_ARROW:
        style_classified_arrows(output)
    elif symbol == WIND_BARBS:
        style_wind_barbs(output)
    elif symbol == OCEAN:
        style_ocean_currents(output, limits, legend_unit or unit)
    else:
        style_beaufort(output, legend_unit or unit)
    return output


def style_arrows(layer, color="#1f4e79", min_size=3.4, max_size=13.6, shape="arrow"):
    """Flechas rotadas por ``direccion`` (rumbo geográfico) y de tamaño según ``magnitud``.

    Como en ArcGIS Pro: de 20 a 80 % de su cuadro de símbolo (50 píxeles = 17 mm), en línea recta.
    """
    from qgis.core import QgsMarkerSymbol, QgsProperty, QgsSingleSymbolRenderer

    from . import advanced

    values = [f["magnitud"] for f in layer.getFeatures()]
    low, high = (min(values), max(values)) if values else (0.0, 1.0)
    if high <= low:
        high = low + 1.0
    symbol = QgsMarkerSymbol.createSimple({"name": shape, "color": color, "outline_style": "no"})
    symbol.setAngle(0)
    symbol.setDataDefinedAngle(QgsProperty.fromField("direccion"))
    symbol.setDataDefinedSize(advanced.proportional_size_property('"magnitud"', low, high, min_size, max_size))
    layer.setRenderer(QgsSingleSymbolRenderer(symbol))


def barb_knots(knots):
    """Velocidad redondeada a 5 nudos, el paso de las barbas."""
    return int(math.floor(max(0.0, float(knots)) / 5.0 + 0.5)) * 5


def beaufort_force(knots):
    return sum(1 for limit in BEAUFORT_KNOTS if float(knots) >= limit)


def wind_barb_svg(knots):
    """SVG de una barba: el asta sale del centro hacia arriba, de donde viene el viento.

    Media barba = 5 nudos, barba = 10, banderola = 50; calma = círculo. Las barbas van a la derecha
    (hemisferio norte).
    """
    knots = barb_knots(knots)
    pen = 'stroke="param(outline) #1f4e79" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"'
    if knots == 0:
        shapes = f'<circle cx="50" cy="50" r="6" fill="none" {pen}/>'
    else:
        pennants, rest = divmod(knots, 50)
        full, half = divmod(rest, 10)
        half = 1 if half else 0
        step = min(7.0, 38.0 / (1.4 * pennants + full + half))
        y = 10.0
        parts = ["M50 50 L50 10"]
        flags = []
        for _ in range(pennants):
            flags.append(f"M50 {y:.2f} L70 {y + step * 0.6:.2f} L50 {y + step * 1.2:.2f} Z")
            y += step * 1.4
        for _ in range(full):
            parts.append(f"M50 {y:.2f} L70 {y - 7:.2f}")
            y += step
        if half:
            if knots == 5:  # una media barba sola no va en la punta
                y += step
            parts.append(f"M50 {y:.2f} L60 {y - 3.5:.2f}")
        shapes = f'<path d="{" ".join(parts)}" fill="none" {pen}/>'
        if flags:
            shapes += f'<path d="{" ".join(flags)}" fill="param(fill) #1f4e79" {pen}/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="100" viewBox="0 0 100 100">{shapes}</svg>'


def _classes_in(layer):
    index = layer.fields().indexOf("clase")
    return sorted(int(value) for value in layer.uniqueValues(index))


def style_wind_barbs(layer, color="#1f4e79", size=16.0):
    """Una barba por cada paso de 5 nudos presente en la capa, como SVG incrustado."""
    import base64

    from qgis.core import QgsCategorizedSymbolRenderer, QgsMarkerSymbol, QgsProperty, QgsRendererCategory, QgsSvgMarkerSymbolLayer

    categories = []
    for knots in _classes_in(layer):
        encoded = base64.b64encode(wind_barb_svg(knots).encode("utf-8")).decode("ascii")
        marker = QgsSvgMarkerSymbolLayer("base64:" + encoded, size)
        marker.setFillColor(QColor(color))
        marker.setStrokeColor(QColor(color))
        symbol = symbol_of(QgsMarkerSymbol, [marker])
        symbol.setDataDefinedAngle(QgsProperty.fromExpression('("direccion" + 180) % 360'))
        categories.append(QgsRendererCategory(knots, symbol, tr("Calma") if knots == 0 else tr("{knots} nudos").format(knots=knots)))
    layer.setRenderer(QgsCategorizedSymbolRenderer("clase", categories))


def beaufort_label(force, unit="nudos"):
    factor = SPEED_UNITS[unit][1]
    limits = [cls.format_number(limit / factor, 1, trim_zeros=True) for limit in BEAUFORT_KNOTS]
    if force == 0:
        text = f"< {limits[0]}"
    elif force == 12:
        text = f"≥ {limits[-1]}"
    else:
        text = f"{limits[force - 1]} - {limits[force]}"
    unit = SPEED_UNITS[unit][0].lower() if unit == "nudos" else unit  # «m/s» y «km/h» no cambian con el idioma
    return tr("Fuerza {force} ({text} {unit})").format(force=force, text=text, unit=unit)


def _arrow_symbol(color, size):
    from qgis.core import QgsMarkerSymbol, QgsProperty

    symbol = QgsMarkerSymbol.createSimple({"name": "arrow", "color": color, "outline_style": "no", "size": str(size)})
    symbol.setDataDefinedAngle(QgsProperty.fromField("direccion"))
    return symbol


def _speed_ramp():
    return QgsGradientColorRamp(QColor("#3b6fb6"), QColor("#b2182b"), False, [QgsGradientStop(0.5, QColor("#f0c24b"))])


def style_beaufort(layer, unit="nudos"):
    """Flechas por fuerza de Beaufort (0 a 12); colores propios, no los de ArcGIS Pro."""
    from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory

    ramp = _speed_ramp()
    categories = [
        QgsRendererCategory(force, _arrow_symbol(ramps.ramp_color_at(ramp, force / 12.0), 3.0 + force * 0.5), beaufort_label(force, unit))
        for force in _classes_in(layer)
    ]
    layer.setRenderer(QgsCategorizedSymbolRenderer("clase", categories))


def clean_limits(limits):
    """Límites de velocidad entre clases: positivos y crecientes."""
    limits = [float(limit) for limit in limits]
    if not limits or limits[0] <= 0 or any(b <= a for a, b in zip(limits, limits[1:])) or not all(map(math.isfinite, limits)):
        raise ValueError(tr("Los límites de velocidad deben ser positivos y estar de menor a mayor."))
    return limits


def style_ocean_currents(layer, limits, unit):
    """Flechas por clases de velocidad; límites, colores y tamaños propios, no los de ArcGIS Pro."""
    from qgis.core import QgsCategorizedSymbolRenderer, QgsRendererCategory

    ramp = _speed_ramp()
    texts = [cls.format_number(limit, 3, trim_zeros=True) for limit in limits]
    labels = [f"< {texts[0]} {unit}"] + [f"{a} - {b} {unit}" for a, b in zip(texts, texts[1:])] + [f"≥ {texts[-1]} {unit}"]
    categories = []
    for index, label in enumerate(labels):  # la leyenda muestra todas las clases, aunque alguna no tenga datos
        ratio = index / (len(labels) - 1)
        categories.append(QgsRendererCategory(index, _arrow_symbol(ramps.ramp_color_at(ramp, ratio), 3.0 + 6.0 * ratio), label))
    layer.setRenderer(QgsCategorizedSymbolRenderer("clase", categories))


def style_classified_arrows(layer, classes=5):
    """Flechas en clases de magnitud (intervalos iguales), con color y tamaño crecientes."""
    from qgis.core import QgsGraduatedSymbolRenderer, QgsRendererRange

    values = [f["magnitud"] for f in layer.getFeatures()]
    low, high = min(values), max(values)
    count = classes if high > low else 1
    ramp = _speed_ramp()
    ranges = []
    for index in range(count):
        start = low + (high - low) * index / count
        end = high if index == count - 1 else low + (high - low) * (index + 1) / count
        ratio = index / (count - 1) if count > 1 else 0.0
        label = f"{cls.format_number(start, 2)} - {cls.format_number(end, 2)}"
        ranges.append(QgsRendererRange(start, end, _arrow_symbol(ramps.ramp_color_at(ramp, ratio), 3.0 + 6.0 * ratio), label))
    layer.setRenderer(QgsGraduatedSymbolRenderer("magnitud", ranges))
