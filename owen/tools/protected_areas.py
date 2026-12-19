"""Filtrado local de polígonos WDPA. No envía ubicaciones ni abre URLs."""
from pathlib import Path
import re
from .registry import ToolError


def extract(layer, country, area):
    from qgis.core import (QgsCategorizedSymbolRenderer, QgsCoordinateReferenceSystem, QgsFeature, QgsFeatureRequest,
                           QgsFillSymbol, QgsProject, QgsRendererCategory, QgsVectorLayer)
    if not isinstance(layer, QgsVectorLayer) or layer.providerType() != "ogr":
        raise ToolError("Usa una capa vectorial WDPA de un archivo local.")
    kind = layer.geometryType()
    path = layer.source().split("|")[0]
    if int(getattr(kind, "value", kind)) != 2 or not Path(path).is_file():
        raise ToolError("Selecciona una capa local de polígonos de WDPA, por ejemplo un GeoPackage descomprimido.")
    cols = {n.upper(): n for n in layer.fields().names()}
    iso, cat = cols.get("ISO3"), cols.get("IUCN_CAT")
    if not cat or (country and not iso):
        raise ToolError("Comprueba los campos IUCN_CAT e ISO3 de la versión descargada.")
    if country and not re.fullmatch(r"[a-zA-Z]{3}", country):
        raise ToolError("Usa tres letras para el país, por ejemplo PER.")
    request = QgsFeatureRequest().setDestinationCrs(QgsCoordinateReferenceSystem("EPSG:4326"),
                                                     QgsProject.instance().transformContext())
    if area is not None:
        request.setFilterRect(area.boundingBox())
    result = QgsVectorLayer("MultiPolygon?crs=EPSG:4326", "WDPA · áreas protegidas", "memory")
    provider = result.dataProvider()
    provider.addAttributes(list(layer.fields()))
    result.updateFields()
    features, categories = [], set()
    for src in layer.getFeatures(request):
        if country and country.upper() not in re.split(r"[\s,;|]+", str(src[iso]).upper()):
            continue
        geom = src.geometry()
        if area is not None:
            geom = geom.intersection(area)
        if geom.isEmpty() or geom.area() <= 0:
            continue
        geom.convertToMultiType()
        f = QgsFeature(result.fields())
        f.setGeometry(geom)
        attrs = src.attributes()
        attrs[layer.fields().indexOf(cat)] = str(src[cat] or "Sin categoría")
        f.setAttributes(attrs)
        features.append(f)
        categories.add(f[cat])
    if not features:
        raise ToolError("No hay áreas protegidas que coincidan con la selección.")
    if not provider.addFeatures(features)[0]:
        raise ToolError("No se pudieron copiar los polígonos.")
    result.updateExtents()
    colors = ["#005a32", "#238b45", "#41ab5d", "#78c679", "#addd8e", "#225ea8", "#41b6c4", "#a1dab4", "#888888"]
    symbols = []
    for i, category in enumerate(sorted(categories)):
        symbol = QgsFillSymbol.createSimple({"color": colors[i % len(colors)], "outline_color": "#414141"})
        symbols.append(QgsRendererCategory(category, symbol, category))
    result.setRenderer(QgsCategorizedSymbolRenderer(cat, symbols))
    return result, len(features)
