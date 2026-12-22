"""Lo que el teléfono trae al proyecto (ubicaciones y fotos) y lo que se lleva (un layout o una capa)."""
import os
import time

from ..core.i18n import tr
from .registry import ToolError

LAYER = "Puntos del teléfono"
_FIELDS = (("fecha", "String"), ("nota", "String"), ("foto", "String"), ("latitud", "Double"),
           ("longitud", "Double"), ("precision_m", "Double"))
SIDE = 2000


def folder(*parts):
    """<descargas>/Owen_telefono, o la carpeta de Owen si todavía no se ha elegido dónde guardar las descargas."""
    from ..core import settings
    base = settings.download_dir()
    path = os.path.join(base if base and os.path.isdir(base) else settings.data_dir(), "Owen_telefono", *parts)
    os.makedirs(path, exist_ok=True)
    return path


def _create(path):
    from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransformContext, QgsField, QgsFields,
                           QgsVectorFileWriter, QgsWkbTypes)
    try:
        from qgis.PyQt.QtCore import QMetaType
        kinds = {k: getattr(getattr(QMetaType, "Type", QMetaType), v) for k, v in
                 (("String", "QString"), ("Double", "Double"))}
        fields = [QgsField(n, kinds[k]) for n, k in _FIELDS]
    except (TypeError, AttributeError):          # QGIS 3.28
        from qgis.PyQt.QtCore import QVariant
        fields = [QgsField(n, getattr(QVariant, k)) for n, k in _FIELDS]
    schema = QgsFields()
    for f in fields:
        schema.append(f)
    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName, options.layerName, options.fileEncoding = "GPKG", "puntos", "UTF-8"
    writer = QgsVectorFileWriter.create(path, schema, QgsWkbTypes.Point, QgsCoordinateReferenceSystem("EPSG:4326"),
                                        QgsCoordinateTransformContext(), options)
    failed = writer.errorMessage()
    del writer
    if failed or not os.path.isfile(path):
        raise ToolError(failed or "No pude crear la capa de puntos.")


def points_layer(tools):
    """La capa del teléfono: la del proyecto si ya está, si no se abre (o se crea) su GeoPackage."""
    from qgis.core import QgsEditorWidgetSetup, QgsVectorLayer
    path = os.path.join(folder(), "puntos_telefono.gpkg")
    for layer in tools.project.mapLayers().values():
        if isinstance(layer, QgsVectorLayer) and os.path.normcase(os.path.normpath(
                layer.source().split("|")[0])) == os.path.normcase(os.path.normpath(path)):
            return layer
    if not os.path.isfile(path):
        _create(path)
    layer = QgsVectorLayer(path+"|layername=puntos", tr(LAYER), "ogr")
    if not layer.isValid():
        raise ToolError("No pude abrir la capa de puntos.")
    layer.setMapTipTemplate('<b>[% "nota" %]</b><br>[% "fecha" %]<br>'
                            '[% if("foto" is null, \'\', \'<img width="320" src="file:///\' || "foto" || \'">\') %]')
    index = layer.fields().indexOf("foto")
    layer.setEditorWidgetSetup(index, QgsEditorWidgetSetup("ExternalResource", {
        "DocumentViewer": 1, "DocumentViewerWidth": 320, "DocumentViewerHeight": 0, "FileWidget": True}))
    tools.project.addMapLayer(layer, False)
    tools.project.layerTreeRoot().insertLayer(0, layer)
    return layer


def add_point(tools, lat, lon, note="", photo="", accuracy=None):
    """Agrega un punto y devuelve (id, total de puntos)."""
    from qgis.core import QgsFeature, QgsGeometry, QgsPointXY
    layer = points_layer(tools)
    f = QgsFeature(layer.fields())
    f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(lon, lat)))
    values = {"fecha": time.strftime("%Y-%m-%d %H:%M"), "nota": note or None, "foto": photo or None,
              "latitud": lat, "longitud": lon, "precision_m": accuracy}
    for k, v in values.items():
        if v is not None:
            f.setAttribute(k, v)
    ok, out = layer.dataProvider().addFeatures([f])
    if not ok:
        raise ToolError("No pude guardar el punto.")
    layer.updateExtents()
    layer.triggerRepaint()
    return out[0].id(), layer.featureCount()


def update_point(tools, fid, **values):
    layer = points_layer(tools)
    changes = {layer.fields().indexOf(k): v for k, v in values.items() if v}
    if not layer.getFeature(fid).isValid() or not layer.dataProvider().changeAttributeValues({fid: changes}):
        raise ToolError("Ese punto ya no existe.")
    layer.triggerRepaint()


def save_photo(data, suffix):
    from qgis.PyQt.QtGui import QImage
    if QImage.fromData(data).isNull():
        raise ToolError("El archivo no es una imagen.")
    base = os.path.join(folder("fotos"), time.strftime("foto_%Y%m%d_%H%M%S"))
    path, n = base+suffix, 2
    while os.path.exists(path):
        path, n = "%s_%d%s" % (base, n, suffix), n+1
    with open(path, "wb") as fh:
        fh.write(data)
    return path.replace("\\", "/")


def photo_place(path):
    """(lat, lon) del GPS de la foto. Telegram sólo lo conserva si se manda como archivo."""
    from qgis.core import QgsExifTools
    point, ok = QgsExifTools.getGeoTag(path)
    if ok and -90 <= point.y() <= 90 and -180 <= point.x() <= 180 and (point.x() or point.y()):
        return point.y(), point.x()
    return None


# ------------------------------------------------------------------ hacia el teléfono
def layout_jpeg(layout, number=0, side=SIDE, quality=83):
    """Una página del layout como imagen para el teléfono."""
    from qgis.core import QgsLayoutExporter
    from qgis.PyQt.QtCore import QSize
    from ..ui.mobile_preview import jpeg
    page = layout.pageCollection().page(number).pageSize()
    scale = side/max(page.width(), page.height(), 1)
    size = QSize(max(1, int(page.width()*scale)), max(1, int(page.height()*scale)))
    return jpeg(QgsLayoutExporter(layout).renderPageToImage(number, size), side, quality)


def _free(name, ext):
    import re
    base = os.path.join(folder("enviados"), re.sub(r"[^\w\- ]+", "_", name).strip() or "mapa")
    path, n = "%s.%s" % (base, ext), 2
    while os.path.exists(path):
        path, n = "%s %d.%s" % (base, n, ext), n+1
    return path


def export(tools, kind, name, fmt):
    """Exporta a <Owen_telefono>/enviados y devuelve la ruta. Nunca pisa un archivo."""
    if kind == "layout":
        from .layout_tools import resolve_layout
        layout = resolve_layout(name or None)
        return tools.registry.execute("export_layout", {"layout": layout.name(), "format": fmt, "dpi": 200,
                                                        "path": _free(layout.name(), fmt)})["path"]
    layer = tools.resolve_layer(name, vector=True)
    return tools.registry.execute("export_layer", {"layer": layer.id(), "format": fmt, "add_to_project": False,
                                                   "path": _free(layer.name(), fmt)})["path"]
