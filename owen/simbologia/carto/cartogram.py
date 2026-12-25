"""Cartograma contiguo: deforma los polígonos hasta que su área sea proporcional a un campo.

Método de flujo de Gastner, Seguy y More (PNAS, 2018), el mismo tipo que «Flow-Based» de ArcGIS Pro: la densidad
se iguala a velocidad constante, así que basta resolver una ecuación de Poisson por pasada (aquí con la FFT de numpy).
"""

import numpy as np
from qgis.core import QgsGeometry, QgsPointXY, QgsRectangle, QgsWkbTypes

from ..compat import geometry_kind, is_null
from ..i18n import tr

MARGIN = 0.25  # espacio alrededor del mapa, como parte de su tamaño
STEPS = 24     # pasos de integración por pasada


class CartogramError(ValueError):
    pass


def _spectrum(field):
    """Espejo par: equivale a una transformada de coseno, con bordes por los que nada sale."""
    mirrored = np.concatenate([field, field[::-1]], axis=0)
    return np.fft.rfft2(np.concatenate([mirrored, mirrored[:, ::-1]], axis=1))


def flux(density):
    """Flujo ``(x, y)`` en unidades de celda cuya divergencia es ``densidad - media``."""
    rows, columns = density.shape
    spectrum = _spectrum(density - density.mean())
    ky = 2 * np.pi * np.fft.fftfreq(2 * rows)[:, None]
    kx = 2 * np.pi * np.fft.rfftfreq(2 * columns)[None, :]
    square = kx ** 2 + ky ** 2
    square[0, 0] = 1.0
    shape = (2 * rows, 2 * columns)
    out = []
    for k in (kx, ky):
        component = -1j * k * spectrum / square
        component[0, 0] = 0
        out.append(np.fft.irfft2(component, s=shape)[:rows, :columns])
    return out


def _sample(grid, x, y):
    """Interpolación bilineal; las celdas tienen su centro en ``i + 0.5``."""
    rows, columns = grid.shape
    x, y = np.clip(x - 0.5, 0, columns - 1.000001), np.clip(y - 0.5, 0, rows - 1.000001)
    i, j = x.astype(int), y.astype(int)
    fx, fy = x - i, y - j
    return ((grid[j, i] * (1 - fx) + grid[j, i + 1] * fx) * (1 - fy)
            + (grid[j + 1, i] * (1 - fx) + grid[j + 1, i + 1] * fx) * fy)


def _smooth(density, sigma):
    if sigma <= 0:
        return density
    rows, columns = density.shape
    ky = 2 * np.pi * np.fft.fftfreq(2 * rows)[:, None]
    kx = 2 * np.pi * np.fft.rfftfreq(2 * columns)[None, :]
    spectrum = _spectrum(density) * np.exp(-(kx ** 2 + ky ** 2) * sigma ** 2 / 2)
    return np.fft.irfft2(spectrum, s=(2 * rows, 2 * columns))[:rows, :columns]


def move_points(density, x, y, steps=STEPS):
    """Lleva los puntos (en celdas) por el flujo que iguala la densidad."""
    mean = density.mean()
    flow_x, flow_y = flux(density)

    def velocity(px, py, t):
        current = (1 - t) * _sample(density, px, py) + t * mean
        return _sample(flow_x, px, py) / current, _sample(flow_y, px, py) / current

    rows, columns = density.shape
    dt = 1.0 / steps
    for step in range(steps):  # punto medio (segundo orden)
        t = step * dt
        vx, vy = velocity(x, y, t)
        vx, vy = velocity(x + vx * dt / 2, y + vy * dt / 2, t + dt / 2)
        x, y = np.clip(x + vx * dt, 0, columns), np.clip(y + vy * dt, 0, rows)
    return x, y


def diffuse_points(density, x, y):
    """Lleva los puntos por la difusión de la densidad (Gastner y Newman, 2004) hasta que se iguala."""
    rows, columns = density.shape
    spectrum = _spectrum(density)
    ky = 2 * np.pi * np.fft.fftfreq(2 * rows)[:, None]
    kx = 2 * np.pi * np.fft.rfftfreq(2 * columns)[None, :]
    square = kx ** 2 + ky ** 2

    def velocity(px, py, t):
        now = spectrum * np.exp(-square * t)

        def back(values):
            return np.fft.irfft2(values, s=(2 * rows, 2 * columns))[:rows, :columns]

        current = _sample(back(now), px, py)
        return -_sample(back(1j * kx * now), px, py) / current, -_sample(back(1j * ky * now), px, py) / current

    # La onda más lenta mide lo que el mapa; al final le queda menos de una milésima.
    t, end = 0.0, 7 * (max(rows, columns) / np.pi) ** 2
    dt = 0.25
    vx, vy = velocity(x, y, t)
    while t < end:
        nx, ny = np.clip(x + vx * dt, 0, columns), np.clip(y + vy * dt, 0, rows)
        wx, wy = velocity(nx, ny, t + dt)
        error = np.hypot(wx - vx, wy - vy).max() * dt / 2
        if error > 0.1 and dt > 0.01:  # en celdas
            dt /= 2
            continue
        x, y = np.clip(x + (vx + wx) * dt / 2, 0, columns), np.clip(y + (vy + wy) * dt / 2, 0, rows)
        t += dt
        vx, vy = velocity(x, y, t)
        dt *= 1.5 if error < 0.03 else 1.1
    return x, y


def _rings_area(rings, xy):
    """Área de cada polígono a partir de sus anillos ``(entidad, parte, anillo, inicio, fin)``."""
    areas = {}
    for feature, _part, ring, start, end in rings:
        x, y = xy[start:end, 0], xy[start:end, 1]
        x, y = x - x[0], y - y[0]
        area = abs(np.dot(x[:-1], y[1:]) - np.dot(x[1:], y[:-1])) / 2
        areas[feature] = areas.get(feature, 0.0) + (area if ring == 0 else -area)
    return areas


def _geometries(rings, xy, count):
    parts = [{} for _ in range(count)]
    for feature, part, _ring, start, end in rings:
        points = [QgsPointXY(px, py) for px, py in xy[start:end]]
        parts[feature].setdefault(part, []).append(points)
    return [QgsGeometry.fromMultiPolygonXY(list(p.values())) for p in parts]


def _densities(geometries, values, extent, columns, rows):
    """Densidad por celda, con el promedio general fuera de los polígonos."""
    from osgeo import gdal, ogr

    fine = 2  # se dibuja al doble y se promedia, para que los bordes no salgan dentados
    driver = ogr.GetDriverByName("Memory") or ogr.GetDriverByName("MEM")
    source = driver.CreateDataSource("")
    layer = source.CreateLayer("p", None, ogr.wkbMultiPolygon)
    layer.CreateField(ogr.FieldDefn("d", ogr.OFTReal))
    areas = [g.area() for g in geometries]
    mean = sum(values) / sum(areas)
    for geometry, value, area in zip(geometries, values, areas):
        feature = ogr.Feature(layer.GetLayerDefn())
        feature.SetField("d", value / area / mean if area > 0 else 1.0)
        feature.SetGeometry(ogr.CreateGeometryFromWkb(bytes(geometry.asWkb())))
        layer.CreateFeature(feature)
    raster = gdal.GetDriverByName("MEM").Create("", columns * fine, rows * fine, 1, gdal.GDT_Float64)
    raster.SetGeoTransform((extent.xMinimum(), extent.width() / columns / fine, 0,
                            extent.yMinimum(), 0, extent.height() / rows / fine))
    raster.GetRasterBand(1).Fill(1.0)
    if gdal.RasterizeLayer(raster, [1], layer, options=["ATTRIBUTE=d"]) != 0:
        raise CartogramError(tr("No se pudo calcular la densidad del mapa."))
    grid = raster.GetRasterBand(1).ReadAsArray()
    return grid.reshape(rows, fine, columns, fine).mean(axis=(1, 3))


def errors(areas, values):
    """Diferencia de cada área con la que le toca, en porcentaje."""
    areas, values = np.asarray(areas, float), np.asarray(values, float)
    target = values * areas.sum() / values.sum()
    return 100 * (areas / target - 1)


def cartogram(geometries, values, size=256, tolerance=1.0, passes=20, feedback=None, move=move_points):
    """Geometrías deformadas y su error de área (%). ``feedback(fracción)`` puede devolver ``False`` para cancelar."""
    if not geometries:
        raise CartogramError(tr("No hay polígonos con valores mayores que cero."))
    values = [float(v) for v in values]
    if min(values) <= 0:
        raise CartogramError(tr("Los valores deben ser mayores que cero."))
    extent = QgsRectangle()
    extent.setMinimal()
    for geometry in geometries:
        extent.combineExtentWith(geometry.boundingBox())
    if extent.width() <= 0 or extent.height() <= 0:
        raise CartogramError(tr("Los polígonos no tienen área."))
    center = extent.center()
    margin = MARGIN * max(extent.width(), extent.height())
    extent.grow(margin)
    cell = max(extent.width(), extent.height()) / size
    columns, rows = max(8, int(np.ceil(extent.width() / cell))), max(8, int(np.ceil(extent.height() / cell)))
    extent = QgsRectangle(center.x() - columns * cell / 2, center.y() - rows * cell / 2,
                          center.x() + columns * cell / 2, center.y() + rows * cell / 2)
    # Más vértices: los lados largos deben poder curvarse.
    rings, points = [], []
    for index, geometry in enumerate(geometries):
        dense = geometry.densifyByDistance(cell)
        polygons = dense.asMultiPolygon() if dense.isMultipart() else [dense.asPolygon()]
        for part, polygon in enumerate(polygons):
            for ring, line in enumerate(polygon):
                rings.append((index, part, ring, len(points), len(points) + len(line)))
                points.extend((p.x(), p.y()) for p in line)
    xy = np.array(points, float)
    origin = np.array([extent.xMinimum(), extent.yMinimum()])
    best = None
    for step in range(passes):
        areas = _rings_area(rings, xy)
        error = errors([areas[i] for i in range(len(geometries))], values)
        worst = np.abs(error).max()
        if best is None or worst < best[0]:
            best = (worst, xy.copy(), error)
        if worst <= tolerance:
            break
        if feedback is not None and feedback(step / passes) is False:
            raise CartogramError(tr("Se canceló el cartograma."))
        density = _densities(_geometries(rings, xy, len(geometries)), values, extent, columns, rows)
        # Al principio se suaviza para que un salto grande de densidad no cruce los bordes.
        density = np.maximum(_smooth(density, max(0.0, 2.0 - step)), 1e-3 * density.max())
        x, y = move(density, *((xy - origin) / cell).T)
        xy = np.column_stack([x, y]) * cell + origin
    _, xy, error = best
    return _geometries(rings, xy, len(geometries)), error


def cartogram_features(layer, field, size=256, tolerance=1.0, feedback=None, move=move_points):
    """``([(entidad, geometría nueva, error %)], omitidas)`` para una capa de polígonos."""
    if geometry_kind(layer) != "polygon":
        raise CartogramError(tr("El cartograma necesita una capa de polígonos."))
    if layer.crs().isGeographic():
        raise CartogramError(tr("La capa está en grados: reproyéctala a un sistema de áreas iguales."))
    index = layer.fields().lookupField(field)
    if index < 0:
        raise CartogramError(tr("La capa no tiene el campo «{field}».").format(field=field))
    features, values, omitted = [], [], 0
    for feature in layer.getFeatures():
        value = feature.attribute(index)
        try:
            number = 0.0 if is_null(value) else float(value)
        except (TypeError, ValueError):
            raise CartogramError(tr("El campo «{field}» no es numérico.").format(field=field)) from None
        if not number > 0 or not np.isfinite(number) or not feature.hasGeometry() or feature.geometry().area() <= 0:
            omitted += 1  # como ArcGIS Pro: cero, negativos y vacíos no salen
            continue
        geometry = QgsGeometry(feature.geometry())
        if QgsWkbTypes.isCurvedType(geometry.wkbType()):
            geometry.convertToStraightSegment()
        features.append((feature, geometry))
        values.append(number)
    shapes, error = cartogram([g for _, g in features], values, size, tolerance, feedback=feedback, move=move)
    return [(source, shape, float(value)) for (source, _), shape, value in zip(features, shapes, error)], omitted
