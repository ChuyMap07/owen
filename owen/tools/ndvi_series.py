"""Tendencia de NDVI por bloques con GDAL. La tarea de fondo sólo recibe archivos y fechas."""
import os
import tempfile

from ..core.ndvi_series import regression, timeline
from ..core.result_review import _local
from . import background, rkit
from .registry import Param, RISK_EDIT, ToolError

GRID_ERROR = "Comprueba que todos los NDVI tengan el mismo SRC, tamaño, origen y resolución."


def _read(ds, window):
    import numpy as np
    band = ds.GetRasterBand(1)
    data = band.ReadAsArray(*window)
    if data is None or np.iscomplexobj(data):
        raise ToolError("No se pudo leer una banda de NDVI.")
    raw = data.astype("float64")
    mask = band.GetMaskBand().ReadAsArray(*window)
    if mask is None:
        raise ToolError("No se pudo leer una banda de NDVI.")
    raw[mask == 0] = np.nan
    nodata = band.GetNoDataValue()
    if nodata is not None:
        raw[raw == nodata] = np.nan
    scale = band.GetScale()
    return raw * (scale if scale is not None else 1) + (band.GetOffset() or 0)


def calculate(paths, dates, path, progress, canceled):
    import numpy as np
    from osgeo import gdal
    try:
        series = [gdal.Open(p, gdal.GA_ReadOnly) for p in paths]
        if any(not d or d.RasterCount != 1 or not d.GetProjection() for d in series):
            raise ToolError(GRID_ERROR)
        from .reflectance import compatible
        if any((d.GetMetadataItem("OWEN_INDEX") or "NDVI").upper() != "NDVI" for d in series):
            raise ToolError("La tendencia requiere exclusivamente NDVI.")
        compatible([d.GetMetadataItem("OWEN_METHOD") or "" for d in series])
        ref = series[0]
        w, h = ref.RasterXSize, ref.RasterYSize
        grid = ref.GetGeoTransform(can_return_null=True)
        if not grid or not ref.GetSpatialRef() or not np.isfinite(grid).all() or grid[1]*grid[5] == grid[2]*grid[4]:
            raise ToolError(GRID_ERROR)
        for ds in series[1:]:
            if ((ds.RasterXSize, ds.RasterYSize) != (w, h) or ds.GetGeoTransform(can_return_null=True) != grid
                    or not ds.GetSpatialRef() or not ref.GetSpatialRef().IsSame(ds.GetSpatialRef())):
                raise ToolError(GRID_ERROR)
        days = [(d - dates[0]).days for d in dates]
        totals = np.zeros(len(series))
        count = 0
        out = gdal.GetDriverByName("GTiff").Create(path, w, h, 1, gdal.GDT_Float32,
                                                  ["COMPRESS=DEFLATE", "TILED=YES", "BIGTIFF=IF_SAFER"])
        if not out:
            raise ToolError("No se pudo escribir el ráster temporal.")
        try:
            out.SetProjection(ref.GetProjection())
            out.SetGeoTransform(grid)
            out.SetMetadataItem("OWEN_DATES", ",".join(d.isoformat() for d in dates))
            band = out.GetRasterBand(1)
            band.SetDescription("NDVI/year")
            band.SetNoDataValue(-9999)
            for y in range(0, h, 256):
                for x in range(0, w, 256):
                    if canceled():
                        raise background.Cancelled()
                    win = (x, y, min(256, w-x), min(256, h-y))
                    slope, sums, n = regression(np.stack([_read(ds, win) for ds in series]), days)
                    totals += sums
                    count += n
                    if band.WriteArray(np.where(np.isfinite(slope), slope, -9999).astype("float32"), x, y):
                        raise ToolError("No se pudo escribir el ráster temporal.")
                progress(100 * min(h, y+256) / h)
            if not count:
                raise ToolError("No hay píxeles NDVI válidos comunes a todas las fechas.")
            if out.FlushCache():
                raise ToolError("No se pudo escribir el ráster temporal.")
        finally:
            band = out = None
        return count, w*h, (totals/count).tolist()
    finally:
        # La tarea puede retener la excepción. Suelta también las fuentes en Windows.
        series = ds = ref = None



def register(qtools, add):
    @qtools.registry.tool("ndvi_trend", "Calcula la tendencia anual de 3 a 8 capas NDVI locales ya calculadas, "
                          "alineadas y de una banda. Cada capa necesita una fecha de adquisición.",
                          [Param("layers", "array", "nombres únicos o ids de capas NDVI"),
                           Param("dates", "array", "fechas AAAA-MM-DD en el orden de las capas")], risk=RISK_EDIT)
    def ndvi_trend(layers, dates):
        from qgis.core import QgsRasterLayer
        from ..core.i18n import tr
        project = qtools.project
        ordered = timeline(layers, dates)
        when = [row[0] for row in ordered]
        paths, inputs = [], []
        for _, key in ordered:
            layer = project.mapLayer(key)
            if layer is None:
                matches = project.mapLayersByName(key)
                layer = matches[0] if len(matches) == 1 else None
            if (not isinstance(layer, QgsRasterLayer) or not layer.isValid() or not _local(layer)
                    or layer.bandCount() != 1 or not layer.crs().isValid()):
                raise ToolError("Selecciona capas NDVI locales de una banda con SRC válido.")
            source = os.path.realpath(rkit.source_path(layer))
            paths.append(source)
            inputs.append((layer.id(), source, layer.crs()))
        if len(set(map(os.path.normcase, paths))) != len(paths):
            raise ToolError("Cada fecha debe usar un archivo NDVI diferente.")
        fd, path = tempfile.mkstemp(prefix="owen_ndvi_", suffix=".tif")
        os.close(fd)
        try:
            count, total, means = background.run_function(
                lambda progress, canceled: calculate(paths, when, path, progress, canceled), tr("Tendencia de NDVI"))
            out = QgsRasterLayer(path, "%s · %s — %s" % (tr("Tendencia de NDVI"), when[0], when[-1]))
            if not out.isValid():
                raise ToolError("No se pudo escribir el ráster temporal.")
            for lid, source, crs in inputs:
                current = project.mapLayer(lid)
                if (not current or current.crs() != crs or crs != out.crs()
                        or os.path.realpath(rkit.source_path(current)) != source):
                    raise ToolError(GRID_ERROR)
            rkit.ramp(out, [(-0.1, "#a63603", "−0.10"), (0.0, "#f7f7f7", "0"), (0.1, "#006d2c", "+0.10")])
            add(out)
        except Exception:
            out = None
            try:
                os.remove(path)
            except OSError:
                pass
            raise
        series = [{"date": d.isoformat(), "mean": m} for d, m in zip(when, means)]
        msg = tr("NDVI por año · %d de %d píxeles comunes. Medias por fecha") % (count, total)
        msg += "\n" + "\n".join("%s   %.4f" % (d, m) for d, m in zip(when, means))
        msg += "\n" + tr("Comprueba nubes y estacionalidad antes de interpretar la tendencia.")
        return {"layers": [out.name()], "message": msg, "series": series, "common": count, "pixels": total}
