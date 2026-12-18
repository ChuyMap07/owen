"""Herramientas de análisis y organización de proyecto (flujos tipo «análisis de cuenca»)."""

import datetime
import math
import os
import re
import shutil

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsDistanceArea,
    QgsFeature,
    QgsField,
    QgsFields,
    QgsGeometry,
    QgsProject,
    QgsRasterLayer,
    QgsSpatialIndex,
    QgsVectorLayer,
)

from ..core.text import normalize
from .registry import RISK_EDIT, RISK_READ, Param, ToolError


def _variant(name):
    """Tipo de campo compatible con QGIS 3 (QVariant) y QGIS 4 (QMetaType)."""
    try:  # QGIS 3 (PyQt5): QVariant.String
        from qgis.PyQt.QtCore import QVariant
        return {"string": QVariant.String, "double": QVariant.Double}[name]
    except (ImportError, AttributeError):  # QGIS 4 (PyQt6): QMetaType
        from qgis.PyQt.QtCore import QMetaType
        return {"string": QMetaType.Type.QString, "double": QMetaType.Type.Double}[name]


def _distance_area(crs):
    da = QgsDistanceArea()
    da.setSourceCrs(crs, QgsProject.instance().transformContext())
    da.setEllipsoid(QgsProject.instance().ellipsoid() if QgsProject.instance().ellipsoid() not in ("", "NONE")
                    else "EPSG:7030")
    return da


def _union(layer, target_crs=None):
    geoms = [f.geometry() for f in layer.getFeatures() if f.hasGeometry()]
    if not geoms:
        raise ToolError("La capa '%s' no tiene geometrías." % layer.name())
    geom = QgsGeometry.unaryUnion(geoms)
    if target_crs is not None and target_crs != layer.crs():
        geom.transform(QgsCoordinateTransform(layer.crs(), target_crs, QgsProject.instance()))
    return geom


def _metric_crs(layer):
    """SRC en metros para medir distancias: el de la capa si es proyectado, si no la zona UTM del centro."""
    if not layer.crs().isGeographic():
        return layer.crs()
    center = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"),
                                    QgsProject.instance()).transform(layer.extent().center())
    zone = int((center.x() + 180) // 6) + 1
    return QgsCoordinateReferenceSystem("EPSG:%d" % ((32600 if center.y() >= 0 else 32700) + zone))


def _is_result(qtools, layer):
    """Capas creadas por Owen en esta sesión o salidas temporales de Processing."""
    src = layer.source().replace("\\", "/")
    return layer.id() in qtools.result_ids or "/processing_" in src


def register(qtools):
    reg = qtools.registry
    project = QgsProject.instance

    @reg.tool("crs_report",
              "Revisa el sistema de coordenadas de todas las capas y del proyecto: avisa de SRC mezclados, "
              "capas en grados (no aptas para medir) y capas sin SRC.")
    def crs_report():
        proj_crs = project().crs()
        rows, warnings = [], []
        crs_set = set()
        for lyr in project().mapLayers().values():
            crs = lyr.crs()
            rows.append({"layer": lyr.name(), "crs": crs.authid() or "desconocido", "geographic": crs.isGeographic(),
                         "description": crs.description()})
            crs_set.add(crs.authid())
            if not crs.isValid():
                warnings.append("'%s' no tiene SRC definido." % lyr.name())
            elif crs.isGeographic():
                warnings.append("'%s' está en grados (%s): para áreas y distancias conviene reproyectarla."
                                % (lyr.name(), crs.authid()))
        if len(crs_set) > 1:
            warnings.append("Hay %d SRC distintos: %s. QGIS los reproyecta al vuelo, pero para análisis conviene "
                            "unificarlos." % (len(crs_set), ", ".join(sorted(crs_set))))
        return {"project_crs": proj_crs.authid(), "layers": rows, "warnings": warnings,
                "message": "SRC del proyecto %s; %d capa(s), %d aviso(s)." % (proj_crs.authid(), len(rows),
                                                                             len(warnings))}

    @reg.tool("organize_layers",
              "Organiza el panel de capas en grupos: por tipo (Resultados, Ráster, Polígonos, Líneas, Puntos, "
              "Mapas base) o con grupos indicados {grupo: [capas]}.",
              [Param("groups", "object", "opcional {nombre_grupo: [capas]}", required=False)], risk=RISK_EDIT)
    def organize_layers(groups=None):
        root = project().layerTreeRoot()
        plan = {}
        if groups:
            for gname, refs in groups.items():
                plan[gname] = [qtools.resolve_layer(r) for r in (refs if isinstance(refs, list) else [refs])]
        else:
            for lyr in project().mapLayers().values():
                if _is_result(qtools, lyr):
                    g = "Resultados"
                elif isinstance(lyr, QgsRasterLayer):
                    g = "Mapas base" if lyr.providerType() in ("wms", "xyz") else "Ráster"
                elif isinstance(lyr, QgsVectorLayer):
                    gt = str(lyr.geometryType()).lower()
                    val = getattr(lyr.geometryType(), "value", lyr.geometryType())
                    g = "Polígonos" if "polygon" in gt or val == 2 else "Líneas" if "line" in gt or val == 1 \
                        else "Puntos" if "point" in gt or val == 0 else "Tablas"
                else:
                    g = "Otros"
                plan.setdefault(g, []).append(lyr)
        order = ["Resultados", "Puntos", "Líneas", "Polígonos", "Tablas", "Ráster", "Mapas base", "Otros"]
        names = sorted(plan, key=lambda g: order.index(g) if g in order else -1)
        for pos, gname in enumerate(names):
            group = root.findGroup(gname)
            if group is None:
                group = root.insertGroup(pos, gname)
            for lyr in plan[gname]:
                node = root.findLayer(lyr.id())
                if node is None or node.parent() is group:
                    continue
                parent = node.parent()
                group.addChildNode(node.clone())
                parent.removeChildNode(node)
        return {"message": "Organicé las capas en %d grupo(s): %s." % (len(names), ", ".join(
            "%s (%d)" % (g, len(plan[g])) for g in names)), "groups": {g: [l.name() for l in plan[g]] for g in names}}

    @reg.tool("drainage_density",
              "Calcula la densidad de drenaje de una cuenca: longitud total de cauces dentro de la cuenca (km) "
              "entre su área (km²).",
              [Param("rivers", "string", "capa de ríos / red hidrográfica (líneas)"),
               Param("basin", "string", "capa de la cuenca (polígono)")])
    def drainage_density(rivers, basin):
        riv = qtools.resolve_layer(rivers, vector=True)
        bas = qtools.resolve_layer(basin, vector=True)
        basin_geom = _union(bas, riv.crs())
        da_r = _distance_area(riv.crs())
        length = 0.0
        index = QgsSpatialIndex(riv.getFeatures())
        for fid in index.intersects(basin_geom.boundingBox()):
            f = riv.getFeature(fid)
            if f.hasGeometry():
                part = f.geometry().intersection(basin_geom)
                if not part.isEmpty():
                    length += da_r.measureLength(part)
        area = _distance_area(bas.crs()).measureArea(_union(bas))
        if area <= 0:
            raise ToolError("El área de la cuenca es cero.")
        dd = (length / 1000.0) / (area / 1e6)
        level = "baja" if dd < 1.5 else "media" if dd < 3 else "alta"
        return {"message": "Densidad de drenaje: %.2f km/km² (%s). Cauces: %.1f km; cuenca: %.1f km²."
                           % (dd, level, length / 1000.0, area / 1e6),
                "drainage_density_km_km2": round(dd, 3), "river_length_km": round(length / 1000.0, 2),
                "basin_area_km2": round(area / 1e6, 2)}

    @reg.tool("landuse_stats",
              "Estadísticas de uso de suelo y vegetación dentro de una cuenca: superficie (km²) y porcentaje por "
              "categoría. Crea una capa recortada y una tabla de resultados.",
              [Param("landuse", "string", "capa de uso de suelo / vegetación (polígonos)"),
               Param("basin", "string", "capa de la cuenca (polígono)"),
               Param("field", "string", "campo de la categoría (se detecta si falta)", required=False)],
              risk=RISK_EDIT)
    def landuse_stats(landuse, basin, field=None):
        lu = qtools.resolve_layer(landuse, vector=True)
        bas = qtools.resolve_layer(basin, vector=True)
        names = lu.fields().names()
        if field:
            field = qtools._field(lu, field)
        else:
            text_fields = [f.name() for f in lu.fields() if not f.isNumeric()]
            field = next((n for n in text_fields if re.search(r"uso|usv|descrip|vegeta|cobert|tipo|clase|categ",
                                                              normalize(n))), text_fields[0] if text_fields else None)
            if field is None:
                raise ToolError("No encontré un campo de categorías en '%s'. Campos: %s" % (lu.name(), names))
        basin_geom = _union(bas, lu.crs())
        da = _distance_area(lu.crs())
        totals = {}
        clipped = QgsVectorLayer("MultiPolygon?crs=%s" % lu.crs().authid(), "Uso de suelo en la cuenca", "memory")
        cfields = QgsFields()
        cfields.append(QgsField("categoria", _variant("string")))
        cfields.append(QgsField("area_km2", _variant("double")))
        clipped.dataProvider().addAttributes(cfields)
        clipped.updateFields()
        feats = []
        index = QgsSpatialIndex(lu.getFeatures())
        for fid in index.intersects(basin_geom.boundingBox()):
            f = lu.getFeature(fid)
            if not f.hasGeometry():
                continue
            part = f.geometry().intersection(basin_geom)
            if part.isEmpty():
                continue
            area = da.measureArea(part) / 1e6
            cat = str(f[field]) if f[field] is not None else "Sin dato"
            totals[cat] = totals.get(cat, 0.0) + area
            nf = QgsFeature(clipped.fields())
            nf.setGeometry(part)
            nf.setAttributes([cat, round(area, 4)])
            feats.append(nf)
        if not feats:
            raise ToolError("Ningún polígono de '%s' cae dentro de la cuenca." % lu.name())
        clipped.dataProvider().addFeatures(feats)
        clipped.updateExtents()
        total = sum(totals.values())
        table = QgsVectorLayer("None", "Estadísticas de uso de suelo", "memory")
        tfields = QgsFields()
        for name, kind in (("categoria", "string"), ("area_km2", "double"), ("porcentaje", "double")):
            tfields.append(QgsField(name, _variant(kind)))
        table.dataProvider().addAttributes(tfields)
        table.updateFields()
        rows = sorted(totals.items(), key=lambda kv: -kv[1])
        tfeats = []
        for cat, area in rows:
            tf = QgsFeature(table.fields())
            tf.setAttributes([cat, round(area, 3), round(100 * area / total, 2)])
            tfeats.append(tf)
        table.dataProvider().addFeatures(tfeats)
        for layer in (clipped, table):
            project().addMapLayer(layer)
            qtools.mark_result(layer)
            lid = layer.id()
            qtools._push_undo("capa '%s'" % layer.name(), lambda lid=lid: project().removeMapLayer(lid))
        top = ", ".join("%s %.1f%%" % (c, 100 * a / total) for c, a in rows[:5])
        return {"message": "Uso de suelo en la cuenca (%.1f km², campo %s): %s." % (total, field, top),
                "categories": [{"categoria": c, "area_km2": round(a, 3), "porcentaje": round(100 * a / total, 2)}
                               for c, a in rows[:15]]}

    @reg.tool("near_features",
              "Identifica entidades (p. ej. localidades) a menos de cierta distancia de otra capa (p. ej. la red "
              "hidrográfica). Mide en metros, crea una capa con la distancia y las selecciona.",
              [Param("layer", "string", "capa a evaluar (p. ej. localidades)"),
               Param("near_layer", "string", "capa de referencia (p. ej. ríos)"),
               Param("distance_m", "number", "distancia máxima en metros", required=False, default=500)],
              risk=RISK_EDIT)
    def near_features(layer, near_layer, distance_m=500):
        lyr = qtools.resolve_layer(layer, vector=True)
        ref = qtools.resolve_layer(near_layer, vector=True)
        metric = _metric_crs(lyr)
        to_m_lyr = QgsCoordinateTransform(lyr.crs(), metric, project())
        to_m_ref = QgsCoordinateTransform(ref.crs(), metric, project())
        ref_geoms = {}
        index = QgsSpatialIndex()
        for f in ref.getFeatures():
            if f.hasGeometry():
                g = QgsGeometry(f.geometry())
                g.transform(to_m_ref)
                ref_geoms[f.id()] = g
                nf = QgsFeature(f.id())
                nf.setGeometry(g)
                index.addFeature(nf)
        if not ref_geoms:
            raise ToolError("La capa '%s' no tiene geometrías." % ref.name())
        out = QgsVectorLayer("%s?crs=%s" % ("Point" if "point" in str(lyr.geometryType()).lower() or
                                            getattr(lyr.geometryType(), "value", lyr.geometryType()) == 0
                                            else "MultiPolygon", lyr.crs().authid()),
                             "%s a menos de %g m de %s" % (lyr.name(), float(distance_m), ref.name()), "memory")
        fields = QgsFields(lyr.fields())
        fields.append(QgsField("dist_m", _variant("double")))
        out.dataProvider().addAttributes(fields.toList())
        out.updateFields()
        near, feats = [], []
        for f in lyr.getFeatures():
            if not f.hasGeometry():
                continue
            g = QgsGeometry(f.geometry())
            g.transform(to_m_lyr)
            best = math.inf
            for rid in index.nearestNeighbor(g.boundingBox().center(), 5):
                best = min(best, g.distance(ref_geoms[rid]))
            if best <= float(distance_m):
                near.append(f.id())
                nf = QgsFeature(out.fields())
                nf.setGeometry(f.geometry())
                nf.setAttributes(f.attributes() + [round(best, 1)])
                feats.append(nf)
        lyr.selectByIds(near)
        out.dataProvider().addFeatures(feats)
        out.updateExtents()
        project().addMapLayer(out)
        qtools.mark_result(out)
        lid = out.id()
        qtools._push_undo("capa '%s'" % out.name(), lambda: project().removeMapLayer(lid))
        return {"message": "%d de %d entidades de '%s' están a menos de %g m de '%s' (seleccionadas y en la capa "
                           "'%s')." % (len(near), lyr.featureCount(), lyr.name(), float(distance_m), ref.name(),
                                       out.name()), "count": len(near), "layer_name": out.name()}

    @reg.tool("thematic_maps",
              "Crea un mapa temático (layout carta horizontal con título, mapa, leyenda, escala y norte) por cada "
              "capa indicada. Opcionalmente centra todos en la capa de contexto (p. ej. la cuenca).",
              [Param("layers", "array", "capas a cartografiar"),
               Param("context_layer", "string", "capa de contexto y encuadre (p. ej. cuenca)", required=False),
               Param("title_prefix", "string", "prefijo del título", required=False, default="")],
              risk=RISK_EDIT)
    def thematic_maps(layers, context_layer=None, title_prefix=""):
        ctx = qtools.resolve_layer(context_layer) if context_layer else None
        made = []
        for ref in layers:
            lyr = qtools.resolve_layer(ref)
            name = "Mapa - %s" % lyr.name()
            manager = project().layoutManager()
            if manager.layoutByName(name):
                manager.removeLayout(manager.layoutByName(name))
            reg.execute("create_layout", {"name": name, "size": "carta", "orientation": "horizontal",
                                          "margin_mm": 12})
            layout = manager.layoutByName(name)
            from qgis.core import QgsLayoutItemMap
            maps = [i for i in layout.items() if isinstance(i, QgsLayoutItemMap)]
            if maps:
                mp = maps[0]
                shown = [lyr] + ([ctx] if ctx is not None and ctx is not lyr else [])
                mp.setLayers(shown)
                mp.setKeepLayerSet(True)
                extent_layer = ctx or lyr
                xf = QgsCoordinateTransform(extent_layer.crs(), mp.crs(), project())
                mp.zoomToExtent(xf.transformBoundingBox(extent_layer.extent()))
                mp.attemptResize(mp.sizeWithUnits())
            title = ("%s%s" % (title_prefix + " " if title_prefix else "", lyr.name())).strip()
            reg.execute("add_layout_label", {"text": title, "layout": name, "item_id": "Título", "font_size": 18})
            reg.execute("add_layout_legend", {"layout": name, "layers": [lyr.id()], "title": "Simbología",
                                              "position": "abajo-izquierda"})
            reg.execute("add_layout_scalebar", {"layout": name})
            reg.execute("add_layout_north_arrow", {"layout": name})
            made.append(name)
        return {"message": "Creé %d mapa(s) temático(s): %s." % (len(made), ", ".join(made)), "layouts": made}

    @reg.tool("save_products",
              "Guarda todos los productos en una estructura de carpetas: <carpeta>/Owen_resultados/<fecha>/ con "
              "vectores (GeoPackage), raster (GeoTIFF), tablas (CSV) y mapas (PDF de los layouts). Nunca sobrescribe.",
              [Param("folder", "string", "carpeta base (por defecto la del proyecto o Documentos)", required=False),
               Param("only_results", "boolean", "sólo capas temporales/resultados", required=False, default=True),
               Param("export_maps", "boolean", "exportar los layouts a PDF", required=False, default=True)],
              risk=RISK_EDIT)
    def save_products(folder=None, only_results=True, export_maps=True):
        from qgis.core import QgsCoordinateTransformContext, QgsLayoutExporter, QgsVectorFileWriter
        base = folder or project().homePath() or os.path.join(os.path.expanduser("~"), "Documents")
        if not os.path.isdir(base):
            base = os.path.expanduser("~")
        root = os.path.join(base, "Owen_resultados", datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S"))
        dirs = {k: os.path.join(root, k) for k in ("vectores", "raster", "tablas", "mapas")}
        for d in dirs.values():
            os.makedirs(d, exist_ok=True)
        safe = lambda n: re.sub(r"[^\w\- ]+", "_", n).strip() or "capa"  # noqa: E731
        saved = []
        for lyr in project().mapLayers().values():
            if only_results and not _is_result(qtools, lyr):
                continue
            if isinstance(lyr, QgsVectorLayer):
                spatial = lyr.isSpatial()
                path = os.path.join(dirs["vectores" if spatial else "tablas"], safe(lyr.name()) +
                                    (".gpkg" if spatial else ".csv"))
                opts = QgsVectorFileWriter.SaveVectorOptions()
                opts.driverName = "GPKG" if spatial else "CSV"
                opts.fileEncoding = "UTF-8"
                res = QgsVectorFileWriter.writeAsVectorFormatV3(lyr, path, QgsCoordinateTransformContext(), opts)
                ok = getattr(QgsVectorFileWriter, "NoError", None)
                if ok is None:
                    ok = QgsVectorFileWriter.WriterError.NoError
                if res[0] == ok:
                    saved.append(path)
            elif isinstance(lyr, QgsRasterLayer):
                src = lyr.source().split("|")[0]
                if os.path.isfile(src):
                    path = os.path.join(dirs["raster"], safe(lyr.name()) + (os.path.splitext(src)[1] or ".tif"))
                    shutil.copyfile(src, path)
                    saved.append(path)
        if export_maps:
            for lay in project().layoutManager().printLayouts():
                path = os.path.join(dirs["mapas"], safe(lay.name()) + ".pdf")
                exporter = QgsLayoutExporter(lay)
                res = exporter.exportToPdf(path, QgsLayoutExporter.PdfExportSettings())
                success = getattr(QgsLayoutExporter, "Success", None)
                if success is None:
                    success = QgsLayoutExporter.ExportResult.Success
                if res == success:
                    saved.append(path)
        if not saved:
            raise ToolError("No había productos que guardar (capas temporales o layouts).")
        counts = {k: sum(1 for p in saved if os.sep + k + os.sep in p) for k in dirs}
        return {"message": "Guardé %d archivo(s) en %s (%s)." % (len(saved), root, ", ".join(
            "%s: %d" % kv for kv in counts.items() if kv[1])), "folder": root, "files": saved}

    return reg
