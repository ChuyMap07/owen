"""Herramientas para perfiles, visibilidad y registro afín de imágenes."""
import csv
import math
from pathlib import Path

from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeatureRequest,
                       QgsGeometry, QgsPointXY, QgsProject, QgsRasterLayer, QgsVectorLayer)
from ..core.text import normalize
from . import rkit
from .registry import RISK_EDIT, Param, ToolError


def _kind(lyr):
    t = lyr.geometryType()
    return int(getattr(t, "value", t))


def _geometry(layer, kind, crs):
    if not isinstance(layer, QgsVectorLayer) or _kind(layer) != kind:
        raise ToolError("Necesito una capa de " + ("líneas." if kind else "puntos."))
    rows = layer.selectedFeatures() if layer.selectedFeatureCount() else list(layer.getFeatures(
        QgsFeatureRequest().setLimit(2)))
    if len(rows) != 1 or not rows[0].hasGeometry():
        raise ToolError("Selecciona exactamente una entidad con geometría.")
    geom = rows[0].geometry()
    if geom.isMultipart():
        parts = geom.asGeometryCollection()
        if len(parts) != 1:
            raise ToolError("Selecciona una geometría de una sola parte.")
        geom = parts[0]
    geom.transform(QgsCoordinateTransform(layer.crs(), crs, QgsProject.instance()))
    return geom


def _metric(layer):
    from osgeo import osr
    if not isinstance(layer, QgsRasterLayer) or layer.bandCount() != 1:
        raise ToolError("Necesito un MDE de una banda.")
    srs = osr.SpatialReference()
    srs.ImportFromWkt(layer.crs().toWkt())
    if not srs.IsProjected() or abs(srs.GetLinearUnits() - 1) > 1e-6:
        raise ToolError("Reproyecta el MDE a un SRC en metros, por ejemplo la zona UTM local.")


def _units(line, crs):
    """Intersecciones de la traza con los polígonos geológicos, incluso las unidades delgadas."""
    import re
    project = QgsProject.instance()
    spans = []
    for layer in project.mapLayers().values():
        if not isinstance(layer, QgsVectorLayer) or _kind(layer) != 2:
            continue
        if not re.search(r"sgm|geolog|litolog|unidades", normalize(layer.name())):
            continue
        fields = {normalize(f.name()): f.name() for f in layer.fields()}
        key = next((fields[k] for k in ("unidad", "litologia", "clave", "codigo", "nombre") if k in fields), None)
        if not key:
            continue
        req = QgsFeatureRequest().setDestinationCrs(crs, project.transformContext()).setFilterRect(line.boundingBox())
        for feature in layer.getFeatures(req):
            cut = line.intersection(feature.geometry())
            if cut.isEmpty():
                continue
            for part in cut.asGeometryCollection() if cut.isMultipart() else [cut]:
                if part.length() <= 0:
                    continue
                vertices = list(part.vertices())
                a, b = sorted(line.lineLocatePoint(QgsGeometry.fromPointXY(QgsPointXY(v)))
                              for v in (vertices[0], vertices[-1]))
                if b > a >= 0:
                    spans.append((a, b, str(feature[key])))
    return sorted(spans)


def _plot(line, dem, exaggeration):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    length = line.length()
    if not length or not 0 < exaggeration <= 100:
        raise ToolError("Comprueba la longitud de la línea y la exageración vertical (mayor que 0 y hasta 100).")
    count = min(5000, max(2, math.ceil(length/min(dem.rasterUnitsPerPixelX(), dem.rasterUnitsPerPixelY()))))
    spans = _units(line, dem.crs())
    xs = sorted({length*i/count for i in range(count+1)} | {v for a, b, _ in spans for v in (a, b, (a+b)/2)})
    ys = []
    for x in xs:
        z, ok = dem.dataProvider().sample(line.interpolate(x).asPoint(), 1)
        ys.append(z if ok and math.isfinite(z) else math.nan)
    if not any(math.isfinite(v) for v in ys):
        raise ToolError("La línea no atraviesa celdas válidas del MDE.")
    fig = Figure(figsize=(11, 4.5), dpi=130)
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    ax.plot(xs, ys, color="#155561", linewidth=1.8)
    ax.set(xlabel="Distancia (m)", ylabel="Elevación (m)", title="Perfil del terreno · exageración vertical ×%g" % exaggeration)
    ax.set_aspect(exaggeration, adjustable="datalim")
    ax.grid(alpha=.18)
    for i, (a, b, label) in enumerate(spans):
        ax.axvspan(a, b, alpha=.18, color="C%d" % (i % 10))
        ax.text((a+b)/2, .94, label, ha="center", va="top", fontsize=8, transform=ax.get_xaxis_transform())
    fig.tight_layout()
    png = rkit.out_path("perfil", ".png")
    table = rkit.out_path("perfil", ".csv")
    fig.savefig(png)
    with open(table, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["distancia_m", "altura_m", "unidad"])
        for x, y in zip(xs, ys):
            unit = " / ".join(k for a, b, k in spans if a <= x <= b)
            if unit.lstrip().startswith(("=", "+", "-", "@")):
                unit = "'" + unit
            writer.writerow([round(x, 3), round(y, 3) if math.isfinite(y) else "", unit])
    return {"message": "Perfil de %.1f m con %d tramos geológicos. Los vacíos indican falta de datos. "
                       "Gráfica %s · Tabla %s" % (length, len(spans), png, table),
            "path": png, "csv": table, "units": len(spans)}


def _fit(points, width, height):
    import numpy as np
    try:
        p = np.asarray(points, dtype=float)
    except (ValueError, TypeError):
        raise ToolError("Cada control requiere cuatro números [columna, fila, X, Y].")
    if p.ndim != 2 or p.shape[1] != 4 or len(p) < 3 or not np.isfinite(p).all():
        raise ToolError("Usa tres o más cruces no alineados de la cuadrícula. Añade un cuarto para comprobar el ajuste.")
    if (p[:, :2] < 0).any() or (p[:, :2] > [width, height]).any():
        raise ToolError("Hay controles fuera de la imagen.")
    design = np.column_stack([np.ones(len(p)), p[:, :2]])
    coef, _, rank, _ = np.linalg.lstsq(design, p[:, 2:], rcond=None)
    if rank != 3 or np.linalg.matrix_rank(coef[1:]) != 2:
        raise ToolError("Los puntos deben cubrir la imagen en ambas direcciones.")
    rms = float(np.sqrt(np.mean(np.sum((design @ coef - p[:, 2:])**2, axis=1))))
    return tuple(float(v) for v in coef.T.flat), rms


def register(qtools, add):
    reg = qtools.registry
    mde = Param("dem", "string", "MDE proyectado con elevaciones en metros")

    @reg.tool("terrain_profile", "Perfil topográfico en PNG y CSV con cruces de unidades geológicas del SGM.",
              [Param("line", "string", "capa de la traza"), mde,
               Param("exaggeration", "number", "exageración vertical", required=False, default=1)], risk=RISK_EDIT)
    def terrain_profile(line, dem, exaggeration=1):
        raster = qtools.resolve_layer(dem)
        _metric(raster)
        geom = _geometry(qtools.resolve_layer(line), 1, raster.crs())
        return _plot(geom, raster, exaggeration)

    @reg.tool("viewshed", "Cuenca visual desde un punto sobre un modelo digital de elevación.",
              [Param("point", "string", "capa del observador"), mde,
               Param("height", "number", "altura sobre el suelo en metros", required=False, default=1.7),
               Param("radius", "number", "radio en metros", required=False, default=5000)], risk=RISK_EDIT)
    def viewshed(point, dem, height=1.7, radius=5000):
        from osgeo import gdal
        raster = qtools.resolve_layer(dem)
        _metric(raster)
        p = _geometry(qtools.resolve_layer(point), 0, raster.crs()).asPoint()
        z, ok = raster.dataProvider().sample(p, 1)
        if not (ok and math.isfinite(z) and 0 <= height < 10000 and 0 < radius <= 200000):
            raise ToolError("Revisa la altura, el radio y que el punto esté en una celda válida del MDE.")
        ds = rkit.open_ds(raster)
        path = rkit.out_path("cuenca_visual")
        args = (p.x(), p.y(), height, 0, 1, 0, 255, 255, 0.85714, gdal.GVM_Edge, radius)
        try:
            out = gdal.ViewshedGenerate(ds.GetRasterBand(1), "GTiff", path, ["COMPRESS=LZW"], *args)
        except TypeError:
            # GDAL 3.4 (QGIS 3.28) no acepta una lista en creationOptions: sin compresión.
            out = gdal.ViewshedGenerate(ds.GetRasterBand(1), "GTiff", path, None, *args)
        if out is None:
            raise ToolError("GDAL no pudo calcular la cuenca visual.")
        out = None
        layer = QgsRasterLayer(path, "Cuenca visual")
        if not layer.isValid():
            raise ToolError("No se pudo abrir la cuenca visual.")
        from qgis.core import QgsPalettedRasterRenderer as Palette
        from qgis.PyQt.QtGui import QColor
        layer.setRenderer(Palette(layer.dataProvider(), 1, [Palette.Class(0, QColor("#c4cbd1"), "Oculto"),
                                                          Palette.Class(1, QColor("#078864"), "Visible")]))
        add(layer)
        return {"message": "Cuenca visual a %.1f m de altura y %.0f m de radio. Verde visible, gris oculto. "
                           "Los huecos del MDE pueden distorsionar la visibilidad." % (height, radius),
                "path": path, "layers": [layer.name()]}

    @reg.tool("georeference_image", "Ajusta un escaneo por controles de cuadrícula. Produce GeoTIFF y RMS.",
              [Param("image", "string", "ruta local del escaneo"),
               Param("points", "array", "controles [columna, fila, X, Y] desde la esquina superior izquierda"),
               Param("crs", "string", "EPSG de las coordenadas impresas")], risk=RISK_EDIT)
    def georeference_image(image, points, crs):
        from osgeo import gdal
        ref = QgsCoordinateReferenceSystem(crs)
        if not ref.isValid() or not crs.upper().startswith("EPSG:"):
            raise ToolError("Indica el EPSG de la cuadrícula impresa.")
        if Path(image).suffix.lower() not in (".png", ".jpg", ".jpeg", ".tif", ".tiff") or not Path(image).is_file():
            raise ToolError("Elige un archivo PNG, JPEG o TIFF local.")
        ds = rkit.open_ds(image)
        transform, rms = _fit(points, ds.RasterXSize, ds.RasterYSize)
        path = rkit.out_path("mapa_georreferenciado")
        out = gdal.Translate(path, ds, format="GTiff", nogcp=True, creationOptions=["COMPRESS=LZW"])
        if out is None:
            raise ToolError("No se pudo crear el GeoTIFF.")
        out.SetGeoTransform(transform)
        out.SetProjection(ref.toWkt())
        out = None
        layer = QgsRasterLayer(path, "Mapa georreferenciado")
        if not layer.isValid():
            raise ToolError("No pude abrir el GeoTIFF.")
        add(layer)
        units = "grados" if ref.isGeographic() else "unidades del SRC"
        x, y = (ds.RasterXSize/2, ds.RasterYSize/2)
        x0, dx, rx, y0, ry, dy = transform
        return {"message": "GeoTIFF en %s. RMS de ajuste %.5g %s. Para contrastar con la cuadrícula, "
                           "el centro estimado es (%.5f, %.5f). %s" % (
                               ref.authid(), rms, units, x0+x*dx+y*rx, y0+x*ry+y*dy,
                               "Con tres controles el ajuste es exacto por construcción." if len(points) == 3 else ""),
                "path": path, "rms": rms, "layers": [layer.name()]}
