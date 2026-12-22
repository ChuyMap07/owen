"""Descargas vectoriales por área y diversidad observada por celda."""
from collections import defaultdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from tempfile import mkdtemp

from ..core import open_features as data
from .registry import Param, RISK_EDIT, ToolError


def _area(qtools, ref):
    from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsProject, QgsVectorLayer
    layer = qtools.resolve_layer(ref)
    if not isinstance(layer, QgsVectorLayer):
        raise ToolError("Indica una capa de polígonos.")
    rows = layer.getSelectedFeatures() if layer.selectedFeatureCount() else layer.getFeatures()
    geom = QgsGeometry.unaryUnion([f.geometry() for f in rows if f.hasGeometry()])
    if geom.isEmpty() or not geom.area() or not geom.isGeosValid():
        raise ToolError("El área no contiene polígonos válidos.")
    geom.transform(QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance()))
    b = geom.boundingBox()
    if b.width() > 180:
        raise ToolError("Divide el área antes de cruzar el antimeridiano.")
    return geom, [b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()]


def _add(qtools, layer):
    from qgis.core import QgsProject
    if not layer.isValid():
        raise ToolError("No se pudo abrir la capa.")
    QgsProject.instance().addMapLayer(layer)
    qtools.mark_result(layer)
    qtools._push_undo(layer.name(), lambda lid=layer.id(): QgsProject.instance().removeMapLayer(lid))


def _clip(features, area):
    from qgis.core import QgsGeometry
    from osgeo import ogr
    for topic, obj, props in features:
        if area is not None:
            shape = QgsGeometry()
            raw = ogr.CreateGeometryFromJson(json.dumps(obj))
            if raw is None:
                raise ToolError("La fuente devolvió una geometría inválida.")
            shape.fromWkb(bytes(raw.ExportToWkb()))
            if not area.intersects(shape):
                continue
            if obj["type"] != "Point":
                original = shape.type()
                shape = area.intersection(shape)
                if shape.isEmpty() or shape.type() != original:
                    continue
                obj = json.loads(shape.asJson())
        yield topic, obj, props


def _write(qtools, root, source, features, area, note, load):
    from qgis.core import QgsVectorLayer
    parts = defaultdict(list)
    datasets = set()
    for topic, obj, props in _clip(features, area):
        category = obj["type"].replace("Multi", "")
        parts[topic+"_"+category].append({"type": "Feature", "geometry": obj, "properties": props})
        if props.get("datasetKey"):
            datasets.add(props["datasetKey"])
    if not parts:
        raise ToolError("No hubo registros dentro del polígono. " + note)
    base = Path(root)/(source+"_Owen")
    base.mkdir(parents=True, exist_ok=True)
    folder = Path(mkdtemp(prefix="consulta_", dir=str(base)))
    if datasets:
        note += "\n" + "\n".join("https://www.gbif.org/dataset/"+key for key in sorted(datasets))
    (folder/"LEEME.txt").write_text(datetime.now(timezone.utc).isoformat()+"\n"+note+"\n", encoding="utf-8")
    layers = []
    for name, rows in parts.items():
        path = folder/(name+".geojson")
        path.write_text(json.dumps({"type": "FeatureCollection", "features": rows}, ensure_ascii=False),
                        encoding="utf-8")
        if load:
            layer = QgsVectorLayer(str(path), source+" · "+name, "ogr")
            _add(qtools, layer)
            layers.append(layer.name())
    count = sum(map(len, parts.values()))
    return {"message": "%s · %d elementos en %s. %s" % (source, count, folder, note.split("\n")[0]),
            "layers": layers, "count": count, "folder": str(folder)}


def register(qtools, root):
    from . import geocode_tools, world_tools, zone_tools
    zone_tools.register(qtools, root)
    world_tools.register(qtools)
    from .source_tools import _in_thread
    reg = qtools.registry
    load_param = Param("load", "boolean", "añadir al mapa", required=False, default=True)

    @reg.tool("download_osm", "Descarga calles, ríos, edificios, hospitales o escuelas de OpenStreetMap.",
              [Param("area", "string", "capa de polígonos"), Param("themes", "array", "temas de OSM"), load_param])
    def download_osm(area, themes, load=True):
        geom, box = _area(qtools, area)
        topics = data.themes(" ".join(str(t) for t in themes))
        folder = root()
        try:
            rows = _in_thread(lambda: list(data.osm(box, topics, geocode_tools._get)))
        except (OSError, ValueError, KeyError) as exc:
            raise ToolError("OpenStreetMap · %s" % exc)
        return _write(qtools, folder, "OSM", rows, geom,
                      "© colaboradores de OpenStreetMap · ODbL · https://www.openstreetmap.org/copyright\n"
                      "Overpass · nodos y vías. Las relaciones multipolígono complejas se omiten.", load)

    @reg.tool("download_biodiversity", "GBIF por taxón o área. Áreas protegidas por país o área desde una capa WDPA local.",
              [Param("source", "string", "gbif o areas_protegidas (capa local WDPA)", enum=["gbif", "areas_protegidas"]),
               Param("layer", "string", "capa local de áreas protegidas", required=False),
               Param("country", "string", "código ISO de tres letras de WDPA", required=False),
               Param("area", "string", "polígono de consulta", required=False),
               Param("taxon", "string", "nombre científico o grupo", required=False),
               Param("limit", "integer", "máximo de registros", required=False, default=900), load_param])
    def download_biodiversity(source, area=None, taxon=None, limit=900, load=True, layer=None, country=None):
        if source == "areas_protegidas":
            from .protected_areas import extract
            if not layer or not (area or country) or taxon or not load:
                raise ToolError("Carga WDPA como capa local e indica un país ISO3 o una capa de área.")
            geom = _area(qtools, area)[0] if area else None
            result, count = extract(qtools.resolve_layer(layer), country, geom)
            _add(qtools, result)
            return {"message": "WDPA local · %d áreas por categoría UICN en una capa temporal. "
                               "Conserva la atribución, fecha y condiciones de la versión descargada." % count,
                    "count": count, "layers": [result.name()]}
        if layer or country:
            raise ToolError("Para GBIF elige un taxón o una capa de área.")
        geom, box = _area(qtools, area) if area else (None, None)
        folder = root()
        try:
            rows, total = _in_thread(lambda: data.gbif(box, taxon, geocode_tools._get, limit))
        except (OSError, ValueError, KeyError) as exc:
            raise ToolError("GBIF · %s" % exc)
        note = ("GBIF.org · %d coincidencias antes del recorte, hasta %d solicitadas. %s"
                "La búsqueda admite hasta 100 000 resultados y no genera DOI. Para un conjunto completo "
                "y citable usa la descarga con cuenta en GBIF.\nhttps://www.gbif.org/occurrence/search\n"
                "Consulta las licencias de cada registro y cita los conjuntos de origen." % (
                    total, limit, "Muestra parcial. " if total > limit else ""))
        return _write(qtools, folder, "GBIF", rows, geom, note, load)

    @reg.tool("species_richness", "Cuenta especies distintas por celda de una rejilla UTM.",
              [Param("layer", "string", "puntos con speciesKey"),
               Param("cell_m", "number", "lado de celda en metros", required=False, default=1000)], risk=RISK_EDIT)
    def species_richness(layer, cell_m=1000):
        from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature, QgsGeometry,
                               QgsProject, QgsRectangle, QgsVectorLayer)
        lyr = qtools.resolve_layer(layer)
        if isinstance(lyr, QgsVectorLayer):
            kind = lyr.geometryType()
            if int(getattr(kind, "value", kind)) != 0:
                raise ToolError("Usa una capa de puntos de GBIF.")
        if not 1 <= cell_m <= 100000 or not isinstance(lyr, QgsVectorLayer) or "speciesKey" not in lyr.fields().names():
            raise ToolError("Elige puntos de GBIF y un tamaño de celda entre 1 y 100 000 m.")
        tr = QgsCoordinateTransform(lyr.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
        bbox = tr.transformBoundingBox(lyr.extent())
        if bbox.width() > 6 or bbox.yMinimum() < -80 or bbox.yMaximum() > 84:
            raise ToolError("Selecciona una región que quepa en una zona UTM.")
        center = bbox.center()
        code = (32600 if center.y() >= 0 else 32700) + min(60, math.floor((center.x()+180)/6)+1)
        crs = QgsCoordinateReferenceSystem("EPSG:%s" % code)
        xf = QgsCoordinateTransform(lyr.crs(), crs, QgsProject.instance())
        cells = defaultdict(set)
        for f in lyr.getFeatures():
            key = str(f["speciesKey"])
            if not key.isdigit() or not f.hasGeometry():
                continue
            p = xf.transform(f.geometry().asPoint())
            cells[(math.floor(p.x()/cell_m), math.floor(p.y()/cell_m))].add(key)
        if not cells:
            raise ToolError("No hay registros con identificador de especie.")
        result = QgsVectorLayer("Polygon?crs=%s&field=riqueza:integer" % crs.authid(), "Riqueza GBIF", "memory")
        for (i, j), species in cells.items():
            f = QgsFeature(result.fields())
            f.setAttributes([len(species)])
            f.setGeometry(QgsGeometry.fromRect(QgsRectangle(i*cell_m, j*cell_m, (i+1)*cell_m, (j+1)*cell_m)))
            result.dataProvider().addFeature(f)
        result.updateExtents()
        from qgis.core import QgsFillSymbol, QgsGraduatedSymbolRenderer, QgsRendererRange
        colors = ["#edf8fb", "#b2e2e2", "#66c2a4", "#2ca25f", "#006d2c"]
        step = max(1, math.ceil(max(map(len, cells.values()))/5))
        ranges = []
        for i, color in enumerate(colors):
            a, b = 1 + i*step, (i+1)*step
            symbol = QgsFillSymbol.createSimple({"color": color, "outline_color": "#777777"})
            ranges.append(QgsRendererRange(a, b, symbol, "%d–%d" % (a, b)))
        result.setRenderer(QgsGraduatedSymbolRenderer("riqueza", ranges))
        _add(qtools, result)
        return {"message": "Riqueza observada en %d celdas de %g m. El esfuerzo de muestreo influye en los "
                           "resultados. Se omiten celdas sin observaciones." % (len(cells), cell_m),
                "layers": [result.name()]}
