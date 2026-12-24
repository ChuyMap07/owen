"""Viento animado: líneas de flujo con estela, a partir de un ráster de viento (o de corrientes).

Inspirado en el mapa «silky wind» de John Nelson, que en ArcGIS usa el renderizador de flujo. QGIS no tiene ese
renderizador: aquí se trazan las líneas en una capa y se animan con símbolos nativos, así que se mueven en el mapa y al
exportar, también sin el plugin.
"""

import math

import numpy as np
from qgis.PyQt.QtGui import QColor, QPainter
from qgis.core import (
    QgsCoordinateTransform,
    QgsFeature,
    QgsGeometry,
    QgsGraduatedSymbolRenderer,
    QgsLineSymbol,
    QgsPointXY,
    QgsProject,
    QgsRectangle,
    QgsRendererRange,
    QgsVectorLayer,
)

from .model import AnimationError
from .symbols import FRAME_RATE, animate, symbol_of, trail_layers
from .i18n import tr

UV, SPEED_DIRECTION = "uv", "velocidad_direccion"
MODES = {UV: tr("Componentes U (este) y V (norte)"), SPEED_DIRECTION: tr("Velocidad y dirección")}
MAX_GRID = 720
MAX_LINES = 20000
STEPS = 48
#: Colores propios, de lento a rápido.
COLORS = ("#3d6f8e", "#5fa3b8", "#93cfd3", "#cdeee6", "#ffffff")


def components(a, b, mode=UV, comes_from=False):
    """Bandas → componentes hacia el este y el norte. La dirección es un rumbo desde el norte, en sentido horario."""
    if mode == UV:
        return a, b
    if mode != SPEED_DIRECTION:
        raise AnimationError(tr("Modo desconocido: {mode}").format(mode=mode))
    angle = np.radians(b + (180.0 if comes_from else 0.0))
    return a * np.sin(angle), a * np.cos(angle)


def _sample(grid, column, row):
    """Interpolación bilineal; NaN fuera de la malla o junto a celdas sin datos."""
    rows, columns = grid.shape
    inside = (column >= 0) & (row >= 0) & (column <= columns - 1) & (row <= rows - 1)
    c, r = np.where(inside, column, 0), np.where(inside, row, 0)
    c0 = np.minimum(c.astype(int), max(0, columns - 2))
    r0 = np.minimum(r.astype(int), max(0, rows - 2))
    c1, r1 = np.minimum(c0 + 1, columns - 1), np.minimum(r0 + 1, rows - 1)
    fc, fr = c - c0, r - r0
    value = ((grid[r0, c0] * (1 - fc) + grid[r0, c1] * fc) * (1 - fr)
             + (grid[r1, c0] * (1 - fc) + grid[r1, c1] * fc) * fr)
    return np.where(inside, value, np.nan)


def trace(u, v, count, reach=0.12, steps=STEPS, aspect=None, seed=1):
    """Traza ``count`` líneas sobre la malla (fila 0 = norte) y devuelve ``[(columnas, filas, velocidad media)]``.

    Cada paso es el mismo tiempo, así que donde el viento es más fuerte la línea es más larga. ``reach`` es el largo de
    la línea más rápida respecto al lado mayor de la malla. ``aspect``: estiramiento este-oeste por fila (grados).
    """
    rows, columns = u.shape
    speed = np.hypot(u, v)
    valid = speed[np.isfinite(speed)]
    top = float(np.percentile(valid, 98)) if valid.size else 0.0
    if top <= 0:
        raise AnimationError(tr("El ráster no tiene viento: todos los valores son cero o sin datos."))
    step = reach * max(rows, columns) / steps / top
    stretch = np.ones(rows) if aspect is None else np.asarray(aspect, dtype=float)
    random = np.random.default_rng(seed)
    x, y = random.uniform(0, columns - 1, count), random.uniform(0, rows - 1, count)

    def velocity(px, py):
        factor = np.interp(np.nan_to_num(py), np.arange(rows), stretch)
        return _sample(u, px, py) * step * factor, -_sample(v, px, py) * step

    path_x, path_y, speeds = [x], [y], []
    for _ in range(steps):
        du, dv = velocity(x, y)
        mid_u, mid_v = velocity(x + du / 2, y + dv / 2)  # Runge-Kutta de segundo orden
        speeds.append(_sample(speed, x, y))
        x, y = x + mid_u, y + mid_v
        # Los que acaban de salir se detienen: NaN no vuelve a ser válido
        outside = (x < 0) | (y < 0) | (x > columns - 1) | (y > rows - 1)
        x, y = np.where(outside, np.nan, x), np.where(outside, np.nan, y)
        path_x.append(x)
        path_y.append(y)
    path_x, path_y, speeds = np.array(path_x), np.array(path_y), np.array(speeds)
    lines = []
    for index in range(count):
        length = int(np.isfinite(path_x[:, index]).sum())
        if length >= 4:
            lines.append((path_x[:length, index], path_y[:length, index], float(np.nanmean(speeds[: length - 1, index]))))
    return lines


def _read(layer, band, extent, columns, rows):
    block = layer.dataProvider().block(int(band), extent, columns, rows)
    if block is None or not block.isValid():
        raise AnimationError(tr("No se pudo leer la banda {band} del ráster.").format(band=band))
    values = [
        math.nan if block.isNoData(row, column) else block.value(row, column)
        for row in range(rows) for column in range(columns)
    ]
    return np.array(values, dtype=float).reshape(rows, columns)


def streamlines(layer, band_a, band_b, mode=UV, comes_from=False, count=1500, reach=0.12, extent=None, extent_crs=None,
                name=None, seed=1, **style):
    """Capa de líneas de flujo ya animada. ``extent`` limita la zona (por ejemplo, la vista actual)."""
    if not 1 <= count <= MAX_LINES:
        raise AnimationError(tr("El número de líneas debe estar entre 1 y {MAX_LINES}.").format(MAX_LINES=MAX_LINES))
    area = QgsRectangle(layer.extent())
    if extent is not None:
        if extent_crs is not None:
            extent = QgsCoordinateTransform(extent_crs, layer.crs(), QgsProject.instance()).transformBoundingBox(extent)
        area = area.intersect(extent)
        if area.isEmpty():
            raise AnimationError(tr("El ráster de viento no está en la vista actual."))
    cell_x, cell_y = layer.rasterUnitsPerPixelX(), layer.rasterUnitsPerPixelY()
    factor = max(1.0, area.width() / cell_x / MAX_GRID, area.height() / cell_y / MAX_GRID)
    columns = max(2, int(round(area.width() / cell_x / factor)))
    rows = max(2, int(round(area.height() / cell_y / factor)))
    a, b = (_read(layer, band, area, columns, rows) for band in (band_a, band_b))
    u, v = components(a, b, mode, comes_from)
    size_x, size_y = area.width() / columns, area.height() / rows
    aspect = np.full(rows, size_y / size_x)
    if layer.crs().isGeographic():
        latitude = area.yMaximum() - (np.arange(rows) + 0.5) * size_y
        aspect = aspect / np.clip(np.cos(np.radians(latitude)), 0.1, 1.0)
    lines = trace(u, v, count, reach, aspect=aspect, seed=seed)
    if not lines:
        raise AnimationError(tr("No salió ninguna línea: el ráster casi no tiene datos en esta zona."))

    columns_uri = "&".join(f"field={key}:double" for key in ("velocidad", "fase", "parte"))
    output = QgsVectorLayer(f"LineString?{columns_uri}", name or tr("{name} · viento animado").format(name=layer.name()), "memory")
    output.setCrs(layer.crs())
    provider = output.dataProvider()
    phases = np.random.default_rng(seed + 1).uniform(0, 1, len(lines))
    features = []
    for (xs, ys, mean), start in zip(lines, phases):
        feature = QgsFeature(output.fields())
        feature.setAttributes([mean, float(start), (len(xs) - 1) / STEPS])
        feature.setGeometry(QgsGeometry.fromPolylineXY([
            QgsPointXY(area.xMinimum() + (float(x) + 0.5) * size_x, area.yMaximum() - (float(y) + 0.5) * size_y)
            for x, y in zip(xs, ys)
        ]))
        features.append(feature)
    provider.addFeatures(features)
    output.updateExtents()
    style_wind(output, **style)
    return output


def wind_symbol(color, width=0.35, duration=6.0, tail=0.35, glow=True, fps=FRAME_RATE):
    """Un destello con estela que recorre la línea. Todas comparten la duración: el ciclo se repite sin corte."""
    # «parte» es la fracción del recorrido completo que cubre la línea: las que se cortan antes no van más despacio
    head = f"(((coalesce(@symbol_frame, 0) / {fps * duration:g} + \"fase\") % 1) * {1 + tail:g} / \"parte\")"
    symbol = symbol_of(QgsLineSymbol, trail_layers(head, f"({tail:g} / \"parte\")", color, width, glow=glow))
    animate(symbol, fps)
    return symbol


def style_wind(layer, colors=COLORS, width=0.35, duration=6.0, tail=0.35, glow=True, fps=FRAME_RATE):
    """Colores graduados por velocidad (cuantiles) y mezcla Pantalla, para que las líneas se sumen como luz."""
    index = layer.fields().indexOf("velocidad")
    speeds = sorted(feature.attribute(index) for feature in layer.getFeatures())
    breaks = [speeds[0]] + [float(np.quantile(speeds, (i + 1) / len(colors))) for i in range(len(colors))]
    breaks[-1] = speeds[-1]
    ranges = []
    for position, color in enumerate(colors):
        low, high = breaks[position], breaks[position + 1]
        if high <= low and position:
            continue
        symbol = wind_symbol(QColor(color), width * (0.7 + 0.6 * position / max(1, len(colors) - 1)), duration, tail,
                             glow, fps)
        ranges.append(QgsRendererRange(low, high, symbol, f"{low:.1f} – {high:.1f}"))
    layer.setRenderer(QgsGraduatedSymbolRenderer("velocidad", ranges))
    layer.setBlendMode(QPainter.CompositionMode.CompositionMode_Screen)
