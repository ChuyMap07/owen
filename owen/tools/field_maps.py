"""Mapa portátil de campaña. Renderiza sólo las capas pedidas y conserva la extensión del mapa."""
from pathlib import Path
import math

from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsMapRendererSequentialJob,
                       QgsMapSettings, QgsProject, QgsRasterLayer, QgsVectorLayer)
from qgis.PyQt.QtCore import QSize
from qgis.PyQt.QtGui import QColor, QImage

from .registry import ToolError

DOWNLOADS = {"inegi": "download_inegi_charts", "cem": "download_cem",
             "sgm": "download_sgm_charts", "usv": "download_land_use"}


def _download(qtools, area, name):
    from . import background
    if background.cancel_requested():
        raise ToolError("Se canceló la preparación del mapa de campo.")
    run = qtools.registry.execute
    out = run(DOWNLOADS[name], {"area": area.id()})
    if out.get("errors") or background.cancel_requested():
        raise ToolError("Descarga incompleta de %s. Revisa las cartas antes de repetir." % name.upper())
    if name == "inegi":
        codes = [f["code"] for f in out["charts"]]
        if not codes:
            raise ToolError("No se descargó ninguna carta para la campaña.")
        out = run("load_inegi_layers", {"codes": codes, "what": "ríos y caminos"})
    project = QgsProject.instance()
    layers = [project.mapLayer(key) for key in out.get("layers", [])]
    for label in out.get("loaded", []):
        if any(layer and layer.name() == label for layer in layers):
            continue
        candidates = project.mapLayersByName(label)
        if len(candidates) != 1:
            raise ToolError("No puedo identificar la capa de apoyo %s." % label)
        layers.append(candidates[0])
    if not layers or not all(layers):
        raise ToolError("No se encontró una capa válida de %s para el mapa de campo." % name.upper())
    return layers


def _extent(area, crs):
    if not isinstance(area, QgsVectorLayer) or not area.crs().isValid():
        raise ToolError("Para llevar un mapa base indica un área vectorial con SRC válido.")
    bb = area.boundingBoxOfSelected() if area.selectedFeatureCount() else area.extent()
    extent = QgsCoordinateTransform(area.crs(), crs, QgsProject.instance().transformContext()).transformBoundingBox(bb)
    if (extent.isEmpty() or not math.isfinite(extent.width()+extent.height()) or extent.width() > 180
            or extent.yMaximum() > 90 or extent.yMinimum() < -90):
        raise ToolError("Usa un área de trabajo local con una extensión válida.")
    extent.scale(1.05)
    return extent


def prepare_map(qtools, area, sources, local, folder, project):
    from osgeo import gdal, osr
    crs = QgsCoordinateReferenceSystem("EPSG:4326")
    extent = _extent(area, crs)
    if any(not isinstance(k, str) or k not in DOWNLOADS for k in sources):
        raise ToolError("Admite inegi, cem, sgm y usv como fuentes de apoyo.")
    if len(local) > 12 or not all(isinstance(k, str) and k for k in local):
        raise ToolError("Elige hasta doce capas locales como mapa base.")
    layers = [qtools.resolve_layer(k) for k in local]
    for layer in layers:
        if layer.providerType() not in ("memory", "ogr", "gdal") or (
                layer.providerType() != "memory" and not Path(layer.source().split("|")[0]).is_file()):
            raise ToolError("El mapa de apoyo requiere capas locales. Descarga primero los servicios remotos.")
    for name in ("inegi", "sgm", "usv", "cem"):
        if name in sources:
            layers.extend(_download(qtools, area, name))
    if not layers or any(not layer.isValid() for layer in layers):
        raise ToolError("Comprueba que estén disponibles las capas de apoyo.")
    ms = QgsMapSettings()
    ms.setDestinationCrs(crs)
    ms.setTransformContext(QgsProject.instance().transformContext())
    ms.setOutputSize(QSize(2010, 900))
    ms.setBackgroundColor(QColor(255, 255, 255, 0))
    ms.setExtent(extent)
    ms.setLayers(layers)
    job = QgsMapRendererSequentialJob(ms)
    job.start()
    job.waitForFinished()
    image = job.renderedImage()
    if job.errors() or image.isNull():
        raise ToolError("No se pudo dibujar el mapa base. Revisa la extensión y las capas.")
    png = folder/"base.png"
    if not image.save(str(png)):
        raise ToolError("No se pudo guardar la vista previa del mapa base.")
    extent = ms.visibleExtent()
    path = str(folder/"base.tif")
    ds = gdal.Translate(path, str(png), format="GTiff", creationOptions=["COMPRESS=DEFLATE"])
    if ds is None:
        raise ToolError("No se pudo convertir el mapa base a GeoTIFF.")
    if ds.RasterCount == 4 and ds.GetRasterBand(4).ComputeRasterMinMax(False)[1] == 0:
        raise ToolError("El mapa de apoyo está vacío. Revisa el área y las escalas visibles de las capas.")
    sr = osr.SpatialReference()
    sr.ImportFromEPSG(4326)
    ds.SetProjection(sr.ExportToWkt())
    ds.SetGeoTransform((extent.xMinimum(), extent.width()/image.width(), 0,
                        extent.yMaximum(), 0, -extent.height()/image.height()))
    ds = None
    layer = QgsRasterLayer(path, "Mapa de apoyo")
    if not layer.isValid():
        raise ToolError("No se pudo abrir el GeoTIFF de apoyo.")
    layer.setCustomProperty("QFieldSync/action", "copy")
    project.addMapLayer(layer)
    (folder/"fuentes.txt").write_text(
        "Mapa de referencia para campo. EPSG:4326. Comprueba la escala y la cobertura antes de salir.\n"
        + "Fuentes solicitadas: " + ", ".join(k.upper() for k in sources) + "\n"
        + "\n".join(layer.name() for layer in layers), encoding="utf-8")
    return [extent.xMinimum(), extent.yMinimum(), extent.xMaximum(), extent.yMaximum()]


def preview(root, info, inside):
    bounds = info.get("bounds")
    if not isinstance(bounds, list) or len(bounds) != 4 or not all(
            isinstance(v, (int, float)) and -540 <= v <= 540 and math.isfinite(v) for v in bounds):
        return None
    if bounds[0] >= bounds[2] or bounds[1] >= bounds[3]:
        return None
    image = QImage(str(inside(root, "base.png")))
    if image.isNull() or image.width() != 2010 or image.height() != 900:
        return None
    return image, bounds
