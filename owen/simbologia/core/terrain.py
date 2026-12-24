"""Recetas de terreno: sombreado "grafito" (curvatura) y terrazas con falso 3D (curvas de nivel apiladas).

Equivalen a las técnicas con funciones ráster y capas de ArcGIS Pro: hillshade + curvatura fina +
curvatura generalizada mezcladas con Luz suave, y polígonos de curvas desplazados según su elevación.
"""

import os

import numpy as np
from qgis.PyQt.QtGui import QColor
from qgis.core import (
    QgsBilinearRasterResampler,
    QgsGradientColorRamp,
    QgsGradientStop,
    QgsLinePatternFillSymbolLayer,
    QgsLineSymbol,
    QgsProperty,
    QgsRasterLayer,
    QgsSingleBandGrayRenderer,
    QgsContrastEnhancement,
    QgsHillshadeRenderer,
    QgsFillSymbol,
    QgsSingleSymbolRenderer,
    QgsSymbolLayer,
    QgsUnitTypes,
)

from . import blend, raster as raster_core
from ..compat import symbol_layer_property, symbol_of
from ..i18n import tr


_POINTS = getattr(QgsUnitTypes, "RenderPoints", None) or QgsUnitTypes.RenderUnit.Points


class TerrainError(Exception):
    """Error de datos del usuario (se muestra tal cual)."""


# ---------------------------------------------------------------------------
# Álgebra de matrices (sin scipy)
# ---------------------------------------------------------------------------

def box_blur(grid, size):
    """Media móvil de ``size`` × ``size`` píxeles (ArcGIS: Estadística → Media)."""
    size = int(size)
    if size < 1:
        raise TerrainError(tr("La ventana de suavizado debe ser de al menos 1 píxel."))
    if size == 1:
        return grid.copy()
    before = size // 2
    after = size - before - 1
    padded = np.pad(grid, ((before, after), (before, after)), mode="edge")
    total = padded.cumsum(axis=0).cumsum(axis=1)
    total = np.pad(total, ((1, 0), (1, 0)), mode="constant")
    rows, cols = grid.shape
    window = (total[size:size + rows, size:size + cols] - total[:rows, size:size + cols]
              - total[size:size + rows, :cols] + total[:rows, :cols])
    return window / float(size * size)


def curvature(grid, cell_size):
    """Curvatura total de ArcGIS Pro (Zevenbergen-Thorne): ``-2 (D + E) × 100``; positiva en crestas, negativa en valles.

    Verificada contra ``arcpy.sa.Curvature`` sobre un MDE de 200 × 200 (correlación 1.0, diferencia máxima 1e-8).
    """
    padded = np.pad(grid, 1, mode="edge")
    laplacian = (padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:] - 4 * grid)
    return -100.0 * laplacian / float(cell_size) ** 2


# ---------------------------------------------------------------------------
# Lectura y escritura de rásteres
# ---------------------------------------------------------------------------

def _gdal():
    try:
        from osgeo import gdal
    except ImportError as error:
        raise TerrainError(tr("No se encontró GDAL en este QGIS: %s") % error)
    gdal.UseExceptions()
    return gdal


def read_dem(layer, band=1):
    """Matriz del ráster (nodata → media) y su tamaño de celda."""
    gdal = _gdal()
    source = layer.source().split("|")[0]
    dataset = gdal.Open(source)
    if dataset is None:
        raise TerrainError(tr("No se pudo abrir el ráster %s.") % layer.name())
    data_band = dataset.GetRasterBand(int(band))
    grid = data_band.ReadAsArray().astype("float64")
    nodata = data_band.GetNoDataValue()
    mask = ~np.isfinite(grid)
    if nodata is not None:
        mask |= grid == nodata
    if mask.all():
        raise TerrainError(tr("El ráster %s no tiene celdas con datos.") % layer.name())
    grid[mask] = grid[~mask].mean()
    transform = dataset.GetGeoTransform()
    cell = abs(transform[1])
    if cell <= 0:
        raise TerrainError(tr("El ráster %s no tiene tamaño de celda válido.") % layer.name())
    return grid, cell, dataset


def write_float_raster(path, grid, dataset):
    """GeoTIFF float32 comprimido con la georreferencia de ``dataset``."""
    gdal = _gdal()
    rows, cols = grid.shape
    out = gdal.GetDriverByName("GTiff").Create(
        path, cols, rows, 1, gdal.GDT_Float32, ["COMPRESS=DEFLATE", "TILED=YES"]
    )
    out.SetGeoTransform(dataset.GetGeoTransform())
    out.SetProjection(dataset.GetProjection())
    out.GetRasterBand(1).WriteArray(grid.astype("float32"))
    out.FlushCache()
    out = None


# ---------------------------------------------------------------------------
# Sombreado grafito
# ---------------------------------------------------------------------------

def _gray_stretched(layer, std_factor):
    values = raster_core.sample_values(layer, 1)
    low, high = raster_core.stretch_range(values, raster_core.STD_DEV, std_factor=std_factor)
    renderer = QgsSingleBandGrayRenderer(layer.dataProvider(), 1)
    enhancement = QgsContrastEnhancement(layer.dataProvider().dataType(1))
    enhancement.setContrastEnhancementAlgorithm(QgsContrastEnhancement.ContrastEnhancementAlgorithm.StretchToMinimumMaximum
                                                if hasattr(QgsContrastEnhancement, "ContrastEnhancementAlgorithm")
                                                else QgsContrastEnhancement.StretchToMinimumMaximum)
    enhancement.setMinimumValue(low)
    enhancement.setMaximumValue(high)
    renderer.setContrastEnhancement(enhancement)
    layer.setRenderer(renderer)
    layer.resampleFilter().setZoomedInResampler(QgsBilinearRasterResampler())
    return low, high


def build_graphite(dem_layer, folder, band=1, blur=6, std_factor=4.0, with_elevation=True):
    """Crea las capas del sombreado grafito. Devuelve ``[(capa, modo_de_mezcla)]`` de abajo hacia arriba.

    Capas: hillshade tradicional (base), curvatura fina y curvatura generalizada (dos medias móviles,
    la segunda de la mitad de tamaño) con Luz suave, y opcionalmente el MDE con Luz suave.
    """
    if not isinstance(dem_layer, QgsRasterLayer) or not dem_layer.isValid():
        raise TerrainError(tr("Elige una capa ráster de elevación."))
    if not os.path.isdir(folder):
        raise TerrainError(tr("La carpeta de salida no existe: %s") % folder)
    grid, cell, dataset = read_dem(dem_layer, band)
    base = os.path.splitext(os.path.basename(dem_layer.source().split("|")[0]))[0]

    hill = QgsRasterLayer(dem_layer.source(), "Hillshade (%s)" % dem_layer.name())
    if not hill.isValid():
        raise TerrainError(tr("No se pudo abrir el MDE para el hillshade."))
    # Con el MDE en grados la elevación (metros) se exagera ~111 000 veces y el sombreado sale negro.
    z_factor = 1.0 / 111320.0 if dem_layer.crs().isGeographic() else 1.0
    hill.setRenderer(raster_core.build_hillshade(hill, band, z_factor=z_factor))
    hill.resampleFilter().setZoomedInResampler(QgsBilinearRasterResampler())

    result = [(hill, "Normal")]
    for title, matrix in (
        (tr("Curvatura fina"), curvature(grid, cell)),
        (tr("Curvatura generalizada"), curvature(box_blur(box_blur(grid, blur), max(1, int(blur) // 2)), cell)),
    ):
        path = os.path.join(folder, "%s_%s.tif" % (base, "fina" if "fina" in title else "general"))
        write_float_raster(path, matrix, dataset)
        layer = QgsRasterLayer(path, "%s (%s)" % (title, dem_layer.name()))
        if not layer.isValid():
            raise TerrainError(tr("No se pudo abrir la curvatura escrita en %s.") % path)
        _gray_stretched(layer, std_factor)
        result.append((layer, tr("Luz suave")))
    if with_elevation:
        top = QgsRasterLayer(dem_layer.source(), tr("Elevación (%s)") % dem_layer.name())
        _gray_stretched(top, std_factor)
        result.append((top, tr("Luz suave")))
    for layer, mode in result:
        blend.apply_blend(layer, mode)
    return result


# ---------------------------------------------------------------------------
# Sombreados compuestos (técnicas publicadas por John Nelson; colores propios)
# ---------------------------------------------------------------------------

def slope_aspect(grid, cell_size):
    """Pendiente (radianes) y orientación (rumbo cuesta abajo, 0-360) con diferencias de Horn (3 × 3).

    ``cell_size``: un número o ``(ancho, alto)`` en las unidades de la elevación.
    """
    cell_x, cell_y = cell_size if isinstance(cell_size, tuple) else (cell_size, cell_size)
    p = np.pad(np.asarray(grid, dtype=float), 1, mode="edge")
    dx = ((p[:-2, 2:] + 2 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2 * p[1:-1, :-2] + p[2:, :-2])) / (8.0 * cell_x)
    dy = ((p[:-2, :-2] + 2 * p[:-2, 1:-1] + p[:-2, 2:]) - (p[2:, :-2] + 2 * p[2:, 1:-1] + p[2:, 2:])) / (8.0 * cell_y)
    return np.arctan(np.hypot(dx, dy)), np.degrees(np.arctan2(-dx, -dy)) % 360.0


def hillshade_grid(grid, cell_size, azimuth=315.0, altitude=45.0):
    """Sombreado de 0 a 255 (terreno plano = 255 · sen(altura))."""
    slope, aspect = slope_aspect(grid, cell_size)
    zenith = np.radians(90.0 - altitude)
    shade = np.cos(zenith) * np.cos(slope) + np.sin(zenith) * np.sin(slope) * np.cos(np.radians(azimuth - aspect))
    return 255.0 * np.clip(shade, 0.0, 1.0)


def _color_layer(path, title, stops, low, high):
    """Ráster de una banda con rampa ``[(posición, color)]`` (admite transparencia)."""
    layer = QgsRasterLayer(path, title)
    if not layer.isValid():
        raise TerrainError(tr("No se pudo abrir el ráster escrito en %s.") % path)
    middle = [QgsGradientStop(position, QColor(color)) for position, color in stops[1:-1]]
    ramp = QgsGradientColorRamp(QColor(stops[0][1]), QColor(stops[-1][1]), False, middle)
    layer.setRenderer(raster_core.build_stretch(layer, 1, ramp, float(low), float(high)))
    layer.resampleFilter().setZoomedInResampler(QgsBilinearRasterResampler())
    return layer


def _extended(grid, empty):
    """Rellena las celdas vacías con las vecinas más cercanas (hasta 100 celdas)."""
    gdal = _gdal()
    dataset = gdal.GetDriverByName("MEM").Create("", grid.shape[1], grid.shape[0], 2, gdal.GDT_Float32)
    data, mask = dataset.GetRasterBand(1), dataset.GetRasterBand(2)
    data.WriteArray(grid.astype("float32"))
    mask.WriteArray((~empty).astype("float32"))
    gdal.FillNodata(data, mask, 100, 0)
    return np.where(empty, data.ReadAsArray().astype("float64"), grid)


class _Workspace:
    """MDE leído una vez y escritura de los rásteres derivados en la carpeta de salida."""

    def __init__(self, dem_layer, folder, band=1):
        if not isinstance(dem_layer, QgsRasterLayer) or not dem_layer.isValid():
            raise TerrainError(tr("Elige una capa ráster de elevación."))
        if not os.path.isdir(folder):
            raise TerrainError(tr("La carpeta de salida no existe: %s") % folder)
        self.grid, self.cell, self.dataset = read_dem(dem_layer, band)
        data_band = self.dataset.GetRasterBand(int(band))
        raw, nodata = data_band.ReadAsArray().astype("float64"), data_band.GetNoDataValue()
        self.empty = ~np.isfinite(raw) | (raw == nodata if nodata is not None else False)
        if self.empty.any():  # se prolonga el borde: con la media saldría un escalón oscuro alrededor
            self.grid = _extended(self.grid, self.empty)
        if dem_layer.crs().isGeographic():  # celda en grados → metros a la latitud media
            transform = self.dataset.GetGeoTransform()
            latitude = np.radians(dem_layer.extent().center().y())
            self.cell = (abs(transform[1]) * 111320.0 * float(np.cos(latitude)), abs(transform[5]) * 111320.0)
        self.name, self.folder = dem_layer.name(), folder
        self.base = os.path.splitext(os.path.basename(dem_layer.source().split("|")[0]))[0]

    def layer(self, suffix, title, matrix, stops, low, high):
        path = os.path.join(self.folder, "%s_%s.tif" % (self.base, suffix))
        write_float_raster(path, np.where(self.empty, np.nan, matrix), self.dataset)  # sin datos queda sin datos
        return _color_layer(path, "%s (%s)" % (title, self.name), stops, low, high)


def _with_blend(entries):
    for layer, mode in entries:
        blend.apply_blend(layer, mode)
    return entries


def build_chromatic(dem_layer, folder, band=1, azimuths=(315.0, 75.0, 195.0), altitude=45.0):
    """Tres luces (roja, verde y azul) desde rumbos distintos, sumadas con Trama. De abajo hacia arriba."""
    work = _Workspace(dem_layer, folder, band)
    entries = []
    for title, suffix, color, azimuth in zip((tr("Luz roja"), tr("Luz verde"), tr("Luz azul")), ("rojo", "verde", "azul"),
                                             ("#ff0000", "#00ff00", "#0000ff"), azimuths):
        layer = work.layer("luz_" + suffix, title, hillshade_grid(work.grid, work.cell, azimuth, altitude),
                           [(0.0, "#000000"), (1.0, color)], 0, 255)
        entries.append((layer, tr("Pantalla") if entries else "Normal"))
    return _with_blend(entries)


def build_ambient(dem_layer, folder, band=1, blurs=(1, 10, 20)):
    """Sombreado ambiental: hillshade y pendiente del MDE y de dos copias suavizadas (10 y 20 píxeles)."""
    work = _Workspace(dem_layer, folder, band)
    gray, inverted = [(0.0, "#000000"), (1.0, "#ffffff")], [(0.0, "#ffffff"), (1.0, "#000000")]
    smooth = [box_blur(work.grid, blur) if blur > 1 else work.grid for blur in blurs]
    entries = []
    for blur, matrix in zip(blurs, smooth):
        layer = work.layer("sombra_%d" % blur, "Hillshade %d px" % blur, hillshade_grid(matrix, work.cell), gray, 0, 255)
        entries.append((layer, tr("Luz suave") if entries else "Normal"))
    slopes = [np.degrees(slope_aspect(matrix, work.cell)[0]) for matrix in smooth]
    for blur, slope in zip(blurs, slopes):
        entries.append((work.layer("pendiente_%d" % blur, tr("Pendiente %d px") % blur, slope, inverted, 0, 90), tr("Multiplicar")))
    edges = hillshade_grid(slopes[0], work.cell)
    # 0 a 361: el terreno plano (180) queda en gris medio, que Luz suave no altera.
    entries.append((work.layer("bordes", tr("Bordes de pendiente"), edges, inverted, 0, 361), tr("Luz suave")))
    for layer, mode in entries:
        if mode == tr("Multiplicar"):
            layer.setOpacity(0.5)  # tres pendientes completas ennegrecen el relieve abrupto
    return _with_blend(entries)


def build_mist(dem_layer, folder, band=1):
    """Relieve con bruma en los valles: dos sombreados de color y niebla según la elevación, sobre la imagen base."""
    work = _Workspace(dem_layer, folder, band)
    shade = [(0.0, "#e61c2a4a"), (0.45, "#8c4a5f86"), (0.7, "#00ffffff"), (1.0, "#b3fff3cf")]
    lights = [hillshade_grid(work.grid, work.cell, azimuth) for azimuth in (225.0, 270.0, 315.0, 0.0)]
    low, high = float(np.nanmin(work.grid)), float(np.nanmax(work.grid))
    return _with_blend([
        (work.layer("relieve_multi", tr("Relieve multidireccional"), np.mean(lights, axis=0), shade, 0, 255), "Normal"),
        (work.layer("relieve", tr("Relieve"), lights[2], shade, 0, 255), "Normal"),
        (work.layer("bruma", tr("Bruma"), work.grid, [(0.0, "#ccdbe9f2"), (0.35, "#59d3e4ef"), (0.7, "#00d3e4ef"), (1.0, "#00ffffff")],
                    low, high), "Normal"),
    ])


def build_pebbles(dem_layer, folder, band=1, step=6, color_light="#fff6dc", color_shade="#1d2b3a"):
    """Relieve de guijarros: un punto de luz y uno de sombra por celda, de tamaño según el sombreado."""
    work = _Workspace(dem_layer, folder, band)
    result = []
    for title, suffix, azimuth, color in ((tr("Guijarros de sombra"), "guijarros_sombra", 135.0, color_shade),
                                          (tr("Guijarros de luz"), "guijarros_luz", 315.0, color_light)):
        shade = hillshade_grid(work.grid, work.cell, azimuth)
        flat = 255.0 * np.sin(np.radians(45.0))
        source = work.layer(suffix, title, np.clip(shade - flat, 0.0, None), [(0.0, "#000000"), (1.0, "#ffffff")], 0, 255)
        points = raster_core.vector_field_layer(source, 1, 1, step=step, name="%s (%s)" % (title, work.name),
                                                symbol=raster_core.SCALAR)
        raster_core.style_arrows(points, color=color, min_size=0.0, max_size=3.5, shape="circle")
        result.append((points, "Normal"))
    return result


def shear_oblique(grid, cell, angle=25.0, empty=None):
    """Relieve oblicuo: cada celda sube hacia el norte ``altura / tan(ángulo)`` y tapa lo que queda detrás.

    Devuelve ``(matriz, filas añadidas al norte)``; las celdas sin terreno quedan en NaN.
    """
    if not 5 <= angle < 90:
        raise TerrainError(tr("El ángulo debe estar entre 5 y 90 grados."))
    rows, columns = grid.shape
    # tan(45°) no da 1 exacto en todos los equipos: sin redondear, sobraría una fila.
    lift = np.round((grid - grid.min()) / np.tan(np.radians(angle)) / cell, 9)
    extra = int(np.ceil(lift.max()))
    if extra > 4 * rows:
        raise TerrainError(tr("El relieve se saldría del mapa: usa un ángulo mayor."))
    target = np.arange(rows)[:, None] - lift + extra  # fila de destino de cada celda
    result = np.full((rows + extra, columns), np.nan)
    if empty is not None:
        grid = np.where(empty, np.nan, grid)
    horizon = np.floor(target[-1]).astype(int) + 1
    index = np.arange(columns)
    previous, height = target[-1], grid[-1]
    for row in range(rows - 1, -1, -1):  # de adelante (sur) hacia atrás
        current = target[row]
        while True:
            line = horizon - 1
            seen = (line >= current) & (line >= 0)
            if not seen.any():
                break
            span = np.where(previous > current, previous - current, 1.0)
            weight = np.clip((previous - line) / span, 0, 1)
            values = height + (grid[row] - height) * weight
            result[line[seen], index[seen]] = values[seen]
            horizon = np.where(seen, line, horizon)
        previous, height = current, grid[row]
    return result, extra


def oblique_dem(dem_layer, folder, band=1, angle=25.0):
    """MDE nuevo en vista oblicua (falso 3D en un mapa plano): sirve para cualquier sombreado."""
    work = _Workspace(dem_layer, folder, band)
    cell_y = work.cell[1] if isinstance(work.cell, tuple) else work.cell
    grid, extra = shear_oblique(work.grid, cell_y, angle, work.empty)
    path = os.path.join(folder, "%s_oblicuo.tif" % work.base)
    x, width, rx, y, ry, height = work.dataset.GetGeoTransform()
    if rx or ry:
        raise TerrainError(tr("El MDE está girado: reproyéctalo primero."))
    out = _gdal().GetDriverByName("GTiff").Create(path, grid.shape[1], grid.shape[0], 1, _gdal().GDT_Float32,
                                                  ["COMPRESS=DEFLATE", "TILED=YES"])
    if out is None:
        raise TerrainError(tr("No se pudo escribir %s.") % path)
    out.SetGeoTransform((x, width, 0, y - extra * height, 0, height))
    out.SetProjection(work.dataset.GetProjection())
    out.GetRasterBand(1).SetNoDataValue(-9999)
    out.GetRasterBand(1).WriteArray(np.where(np.isnan(grid), -9999, grid).astype("float32"))
    out.FlushCache()
    out = None
    layer = QgsRasterLayer(path, tr("%s oblicuo") % work.name)
    if not layer.isValid():
        raise TerrainError(tr("No se pudo abrir el resultado: %s") % path)
    return layer



def _polygonize(raster_path, out, field):
    """Polígonos de celdas contiguas con el mismo valor (GDAL directo, sin programas externos)."""
    from osgeo import ogr, osr

    gdal = _gdal()
    source = gdal.Open(raster_path)
    if os.path.exists(out):
        ogr.GetDriverByName("GPKG").DeleteDataSource(out)
    target = ogr.GetDriverByName("GPKG").CreateDataSource(out)
    if target is None:
        raise TerrainError(tr("No se pudo escribir %s.") % out)
    reference = osr.SpatialReference()
    reference.ImportFromWkt(source.GetProjection())
    layer = target.CreateLayer("achurado", reference, ogr.wkbPolygon)
    layer.CreateField(ogr.FieldDefn(field, ogr.OFTInteger))
    gdal.Polygonize(source.GetRasterBand(1), None, layer, 0)
    layer = None
    target = None


def aspect_hachures(dem_layer, folder, band=1, blur=None, min_slope=2.0, color="#3b2a20"):
    """Achurado a la antigua: polígonos de 8 orientaciones con líneas cuesta abajo, más gruesas en la sombra."""
    from qgis.core import QgsVectorLayer

    work = _Workspace(dem_layer, folder, band)
    if blur is None:  # más suavizado cuanto más grande es el MDE: con polígonos diminutos no se leen las líneas
        blur = max(8, min(work.grid.shape) // 60)
    slope, aspect = slope_aspect(box_blur(work.grid, blur) if blur > 1 else work.grid, work.cell)
    classes = np.floor(((aspect + 22.5) % 360.0) / 45.0) + 1.0
    classes[(np.degrees(slope) < min_slope) | work.empty] = 0.0  # plano o sin datos: sin achurado
    path = os.path.join(folder, "%s_orientacion.tif" % work.base)
    write_float_raster(path, classes, work.dataset)
    out = os.path.join(folder, "%s_achurado.gpkg" % work.base)
    _polygonize(path, out, "clase")
    layer = QgsVectorLayer(out, tr("Achurado (%s)") % work.name, "ogr")
    if not layer.isValid():
        raise TerrainError(tr("No se pudo abrir el resultado: %s") % out)
    layer.setSubsetString('"clase" > 0')
    style_aspect_hachures(layer, color)
    return layer


def style_aspect_hachures(layer, color="#3b2a20"):
    """Líneas en el rumbo de cada polígono (``clase`` 1 = norte … 8 = noroeste); luz desde el noroeste."""
    bearing = '(("clase" - 1) * 45)'
    lines = QgsLinePatternFillSymbolLayer()
    lines.setDistance(2.6)
    lines.setDistanceUnit(_POINTS)
    stroke = QgsLineSymbol.createSimple({"color": color, "width": "0.6", "width_unit": "Point"})
    stroke.symbolLayer(0).setDataDefinedProperty(symbol_layer_property("StrokeWidth"), QgsProperty.fromExpression(
        "0.75 - 0.55 * cos(radians(%s - 315))" % bearing))
    lines.setSubSymbol(stroke)
    # El ángulo del patrón se mide desde el este, en sentido antihorario; el rumbo, desde el norte y horario.
    lines.setDataDefinedProperty(symbol_layer_property("LineAngle"), QgsProperty.fromExpression("90 - %s" % bearing))
    layer.setRenderer(QgsSingleSymbolRenderer(symbol_of(QgsFillSymbol, [lines])))
    layer.triggerRepaint()


# ---------------------------------------------------------------------------
# Terrazas de curvas con falso 3D
# ---------------------------------------------------------------------------

DEFAULT_COLORS = ["#2b1b4d", "#7a2f8f", "#d4457c", "#f59a4d", "#fbe9a6"]


def contour_polygons(dem_layer, folder, interval, blur=12, band=1):
    """Polígonos de curvas apilados (relleno entre curvas) de un MDE suavizado. Devuelve la ruta del GPKG."""
    import processing

    if interval <= 0:
        raise TerrainError(tr("El intervalo de curvas debe ser mayor que 0."))
    grid, _cell, dataset = read_dem(dem_layer, band)
    smooth = box_blur(box_blur(grid, blur), max(1, int(blur) // 2))
    smooth_path = os.path.join(folder, "mde_suave.tif")
    write_float_raster(smooth_path, smooth, dataset)
    out = os.path.join(folder, "terrazas.gpkg")
    processing.run("gdal:contour_polygon", {
        "INPUT": smooth_path, "BAND": 1, "INTERVAL": float(interval), "OFFSET": 0,
        "FIELD_NAME_MIN": "ELEV_MIN", "FIELD_NAME_MAX": "ELEV_MAX", "CREATE_3D": False, "IGNORE_NODATA": False,
        "NODATA": None, "OFFSET_Y": 0, "OPTIONS": "", "OUTPUT": out,
    })
    return out


WALL_COLOR = "#2b2233"


def style_stack(layer, field, divisor=10.0, colors=None, shadow_size=0.0):
    """Falso 3D en 2D: cada polígono sube ``(valor - mínimo) / divisor`` puntos; color por elevación. El más bajo no se mueve.

    El desplazamiento se guarda como propiedad definida por datos (como "Permitir conexiones de
    propiedades del símbolo" + efecto Mover de ArcGIS). En QGIS un desplazamiento Y positivo baja el
    dibujo, así que se resta.
    """
    if layer.fields().indexOf(field) < 0:
        raise TerrainError(tr("La capa no tiene el campo '%s'.") % field)
    if divisor <= 0:
        raise TerrainError(tr("El divisor debe ser mayor que 0."))
    low, high = layer.minimumAndMaximumValue(layer.fields().indexOf(field))
    colors = colors or DEFAULT_COLORS
    symbol = QgsFillSymbol.createSimple({"color": colors[0], "outline_color": "#1b1b1b", "outline_width": "0.3"})
    fill = symbol.symbolLayer(0)
    fill.setOffsetUnit(_POINTS)
    fill.setDataDefinedProperty(symbol_layer_property("Offset"), QgsProperty.fromExpression(
        _lift(field, low, divisor)))
    fill.setDataDefinedProperty(symbol_layer_property("FillColor"), QgsProperty.fromExpression(
        _color_expression(field, float(low), float(high), colors)))
    # la pared de cada escalón: la misma figura sin subir, dibujada antes que todas (por niveles de símbolo)
    wall = QgsFillSymbol.createSimple({"color": WALL_COLOR, "outline_color": WALL_COLOR, "outline_width": "0.3"})     # en una variable: si no, truena
    symbol.appendSymbolLayer(wall.symbolLayer(0).clone())
    fill.setRenderingPass(1)
    renderer = QgsSingleSymbolRenderer(symbol)
    renderer.setUsingSymbolLevels(True)
    layer.setRenderer(renderer)
    layer.triggerRepaint()


def _lift(field, low, divisor, down=0.0):
    """Desplazamiento «x,y» en puntos. Va como texto: QGIS no acepta un punto (``make_point``) en esta propiedad."""
    return "'0,' || to_string(%r - (\"%s\" - %r) / %r)" % (float(down), field, float(low), float(divisor))


def _color_expression(field, low, high, colors):
    """Rampa de colores por elevación como expresión (mezcla lineal entre colores consecutivos)."""
    steps = len(colors) - 1
    span = (high - low) or 1.0
    palette = "array(%s)" % ", ".join("'%s'" % c for c in colors)
    position = "clamp(0, (\"%s\" - %r) / %r, 1) * %d" % (field, low, span, steps)
    index = "min(floor(%s), %d)" % (position, steps - 1)
    return "color_mix_rgb(array_get(%s, %s), array_get(%s, %s + 1), %s - %s)" % (
        palette, index, palette, index, position, index)


def shadow_layer(source_layer, field, divisor=10.0, distance=6.0, width=8.0):
    """Copia de ``source_layer`` que solo aporta sombra: relleno blanco, borde negro grueso desplazado hacia abajo,
    con Multiplicar y 50 % de opacidad (la "capa de iluminación" del tutorial)."""
    clone = source_layer.clone()
    clone.setName(tr("Iluminación (%s)") % source_layer.name())
    symbol = QgsFillSymbol.createSimple({"color": "#ffffff", "outline_color": "#000000", "outline_width": str(width * 0.3528)})
    fill = symbol.symbolLayer(0)
    fill.setOffsetUnit(_POINTS)
    fill.setDataDefinedProperty(symbol_layer_property("Offset"), QgsProperty.fromExpression(
        _lift(field, source_layer.minimumAndMaximumValue(source_layer.fields().indexOf(field))[0], divisor, distance)))
    clone.setRenderer(QgsSingleSymbolRenderer(symbol))
    clone.setOpacity(0.5)
    blend.apply_blend(clone, tr("Multiplicar"))
    return clone
