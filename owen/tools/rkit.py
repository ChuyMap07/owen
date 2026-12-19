"""Utilidades compartidas para las herramientas ráster de las clases (GDAL + numpy, sin dependencias extra)."""

import os
import tempfile

from .registry import ToolError

# Bandas por papel según el sensor. En las pilas que arma Owen el número de banda = número oficial de la banda.
SENSOR_BANDS = {
    "landsat8": {"coastal": 1, "blue": 2, "green": 3, "red": 4, "nir": 5, "swir1": 6, "swir2": 7},
    "landsat5": {"blue": 1, "green": 2, "red": 3, "nir": 4, "swir1": 5, "thermal": 6, "swir2": 7},
    "sentinel2": {"blue": 2, "green": 3, "red": 4, "nir": 8, "swir1": 11, "swir2": 12},
    "rgbn": {"blue": 1, "green": 2, "red": 3, "nir": 4},
}
SENSOR_NAMES = {"landsat8": "Landsat 8/9 (OLI)", "landsat5": "Landsat 4/5/7 (TM/ETM+)",
                "sentinel2": "Sentinel-2", "rgbn": "imagen de 4 bandas (azul, verde, rojo, NIR)"}


def tmp(suffix, prefix="owen_"):
    fd, path = tempfile.mkstemp(prefix=prefix, suffix=suffix)
    os.close(fd)
    os.remove(path)
    return path


def out_path(name, suffix=".tif"):
    """Ruta de salida: carpeta de resultados elegida, carpeta del proyecto o temporal."""
    import re
    from qgis.core import QgsProject
    try:
        from ..core.text import normalize
        slug = re.sub(r"[^\w\-]+", "_", normalize(name)).strip("_") or "resultado"
    except Exception:  # noqa: BLE001
        slug = "resultado"
    folder = QgsProject.instance().readEntry("owen", "output_folder", "")[0]
    if not folder or not os.path.isdir(folder):
        return tmp(suffix, prefix="owen_%s_" % slug[:30])
    p = os.path.join(folder, slug + suffix)
    i = 2
    while os.path.exists(p):
        p = os.path.join(folder, "%s_%d%s" % (slug, i, suffix))
        i += 1
    return p


def run(alg, params):
    import processing
    if alg in ("native:voronoipolygons", "native:joinbylocationsummary"):
        from qgis.core import QgsApplication
        registry = QgsApplication.processingRegistry()
        old = alg.replace("native:", "qgis:")
        if not registry.algorithmById(alg) and registry.algorithmById(old):
            alg = old
    try:
        return processing.run(alg, params)
    except Exception as exc:  # noqa: BLE001
        raise ToolError("%s falló: %s" % (alg, str(exc)[:300]))


def source_path(lyr):
    return lyr.source().split("|")[0]


def open_ds(lyr_or_path):
    from osgeo import gdal
    path = lyr_or_path if isinstance(lyr_or_path, str) else source_path(lyr_or_path)
    ds = gdal.Open(path)
    if ds is None:
        raise ToolError("No pude abrir el ráster %s con GDAL." % path)
    return ds


def band(ds, n, ref_ds=None):
    """Banda n (1..) como float64 con NaN en nodata; si ref_ds se da, alineada a su rejilla."""
    import numpy as np
    if ref_ds is not None and not same_grid(ds, ref_ds):
        ds = warp_like(ds, ref_ds)
    b = ds.GetRasterBand(n)
    a = b.ReadAsArray().astype("float64")
    nod = b.GetNoDataValue()
    if nod is not None:
        a[a == nod] = np.nan
    return a


def same_grid(a, b):
    ga, gb = a.GetGeoTransform(), b.GetGeoTransform()
    return (a.RasterXSize == b.RasterXSize and a.RasterYSize == b.RasterYSize
            and all(abs(x - y) < 1e-6 * max(1.0, abs(x)) for x, y in zip(ga, gb)))


def warp_like(ds, ref, resample="near"):
    from osgeo import gdal
    gt = ref.GetGeoTransform()
    x0, y1 = gt[0], gt[3]
    x1, y0 = x0 + gt[1] * ref.RasterXSize, y1 + gt[5] * ref.RasterYSize
    return gdal.Warp("", ds, format="MEM", outputBounds=(x0, y0, x1, y1), width=ref.RasterXSize,
                     height=ref.RasterYSize, dstSRS=ref.GetProjection(), resampleAlg=resample)


def write_like(ref, arr, path, nodata=-9999, dtype=None):
    import numpy as np
    from osgeo import gdal
    drv = gdal.GetDriverByName("GTiff")
    dt = dtype or gdal.GDT_Float32
    out = drv.Create(path, ref.RasterXSize, ref.RasterYSize, 1, dt, ["COMPRESS=DEFLATE", "TILED=YES"])
    out.SetGeoTransform(ref.GetGeoTransform())
    out.SetProjection(ref.GetProjection())
    b = out.GetRasterBand(1)
    a = np.where(np.isnan(arr), nodata, arr) if arr.dtype.kind == "f" else arr
    b.WriteArray(a)
    b.SetNoDataValue(nodata)
    out.FlushCache()
    out = None
    return path


def pixel_area_m2(ds):
    gt = ds.GetGeoTransform()
    a = abs(gt[1] * gt[5] - gt[2] * gt[4])
    from osgeo import osr
    sr = osr.SpatialReference(wkt=ds.GetProjection())
    if sr.IsGeographic():
        import math
        lat = gt[3] + gt[5] * ds.RasterYSize / 2.0
        a *= (111320.0 ** 2) * math.cos(math.radians(lat))
    return a


def geom_mask(ref, layer, expression=None, attribute=None, all_touched=False):
    """Rasteriza las entidades de una capa de QGIS sobre la rejilla de ref -> arreglo (1/0 o el valor del
    atributo numérico 'attribute', que puede ser un dict id->valor)."""
    import numpy as np
    from osgeo import gdal, ogr, osr
    from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeatureRequest, QgsProject)
    dst = QgsCoordinateReferenceSystem()
    dst.createFromWkt(ref.GetProjection())
    ct = QgsCoordinateTransform(layer.crs(), dst, QgsProject.instance())
    sr = osr.SpatialReference(wkt=ref.GetProjection())
    mem = ogr.GetDriverByName("Memory").CreateDataSource("m")
    ol = mem.CreateLayer("m", sr, ogr.wkbUnknown)
    ol.CreateField(ogr.FieldDefn("v", ogr.OFTReal))
    req = QgsFeatureRequest()
    if expression:
        req.setFilterExpression(expression)
    n = 0
    for f in layer.getFeatures(req):
        g = f.geometry()
        if g is None or g.isEmpty():
            continue
        g = type(g)(g)
        g.transform(ct)
        of = ogr.Feature(ol.GetLayerDefn())
        of.SetGeometry(ogr.CreateGeometryFromWkb(bytes(g.asWkb())))
        if isinstance(attribute, dict):
            v = attribute.get(f.id())
        elif attribute:
            v = f[attribute]
        else:
            v = 1
        try:
            of.SetField("v", float(v) if v is not None else 0.0)
        except (TypeError, ValueError):
            of.SetField("v", 0.0)
        ol.CreateFeature(of)
        n += 1
    drv = gdal.GetDriverByName("MEM")
    m = drv.Create("", ref.RasterXSize, ref.RasterYSize, 1, gdal.GDT_Float32)
    m.SetGeoTransform(ref.GetGeoTransform())
    m.SetProjection(ref.GetProjection())
    m.GetRasterBand(1).Fill(0)
    opts = ["ATTRIBUTE=v"] + (["ALL_TOUCHED=TRUE"] if all_touched else [])
    gdal.RasterizeLayer(m, [1], ol, options=opts)
    a = m.GetRasterBand(1).ReadAsArray()
    return a if n else np.zeros_like(a)


def paletted(lyr, values, labels, colors):
    from qgis.core import QgsPalettedRasterRenderer
    from qgis.PyQt.QtGui import QColor
    classes = [QgsPalettedRasterRenderer.Class(v, QColor(c), lab) for v, lab, c in zip(values, labels, colors)]
    lyr.setRenderer(QgsPalettedRasterRenderer(lyr.dataProvider(), 1, classes))
    lyr.triggerRepaint()


def ramp(lyr, stops, discrete=False):
    """stops: [(valor, color, etiqueta)]."""
    from qgis.core import QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer
    from qgis.PyQt.QtGui import QColor
    items = [QgsColorRampShader.ColorRampItem(v, QColor(c), lab) for v, c, lab in stops]
    fn = QgsColorRampShader(stops[0][0], stops[-1][0])
    kind = "Discrete" if discrete else "Interpolated"
    fn.setColorRampType(getattr(QgsColorRampShader, kind, None) or getattr(QgsColorRampShader.Type, kind))
    fn.setColorRampItemList(items)
    sh = QgsRasterShader()
    sh.setRasterShaderFunction(fn)
    r = QgsSingleBandPseudoColorRenderer(lyr.dataProvider(), 1, sh)
    try:
        r.setClassificationMin(stops[0][0])
        r.setClassificationMax(stops[-1][0])
    except Exception:  # noqa: BLE001
        pass
    lyr.setRenderer(r)
    lyr.triggerRepaint()


def polygonize(path, value_names, out_name, min_area_m2=0.0, crs_wkt=None):
    """Ráster de clases -> GeoPackage de polígonos (clase, nombre, area_ha), disueltos por clase."""
    from osgeo import gdal, ogr, osr
    ds = gdal.Open(path)
    b = ds.GetRasterBand(1)
    gpkg = out_path(out_name, ".gpkg")
    drv = ogr.GetDriverByName("GPKG")
    if os.path.exists(gpkg):
        drv.DeleteDataSource(gpkg)
    tmpds = ogr.GetDriverByName("Memory").CreateDataSource("t")
    sr = osr.SpatialReference(wkt=crs_wkt or ds.GetProjection())
    tl = tmpds.CreateLayer("t", sr, ogr.wkbPolygon)
    tl.CreateField(ogr.FieldDefn("clase", ogr.OFTInteger))
    gdal.Polygonize(b, b.GetMaskBand(), tl, 0, [], callback=None)
    groups = {}
    for f in tl:
        c = f.GetField("clase")
        if c not in value_names:
            continue
        g = f.GetGeometryRef()
        if g.GetArea() < min_area_m2:
            continue
        groups.setdefault(c, []).append(g.Clone())
    out = drv.CreateDataSource(gpkg)
    ol = out.CreateLayer("zonas", sr, ogr.wkbMultiPolygon)
    for name, kind in (("clase", ogr.OFTInteger), ("nombre", ogr.OFTString), ("area_ha", ogr.OFTReal)):
        ol.CreateField(ogr.FieldDefn(name, kind))
    for c, geoms in sorted(groups.items()):
        mp = ogr.Geometry(ogr.wkbMultiPolygon)
        for g in geoms:
            if g.GetGeometryType() == ogr.wkbPolygon:
                mp.AddGeometry(g)
            else:
                for i in range(g.GetGeometryCount()):
                    mp.AddGeometry(g.GetGeometryRef(i))
        f = ogr.Feature(ol.GetLayerDefn())
        f.SetGeometry(mp)
        f.SetField("clase", int(c))
        f.SetField("nombre", value_names[c])
        f.SetField("area_ha", round(mp.GetArea() / 1e4, 2))
        ol.CreateFeature(f)
    out = None
    return gpkg


def class_areas(arr, values, px_m2):
    import numpy as np
    total = float(np.count_nonzero(np.isin(arr, values)))
    res = []
    for v in values:
        n = float(np.count_nonzero(arr == v))
        res.append((v, n * px_m2 / 1e4, 100.0 * n / total if total else 0.0))
    return res


def fmt_ha(ha):
    return ("{:,.1f} km²".format(ha / 100.0) if ha >= 1000 else "{:,.1f} ha".format(ha))
