"""Atlas exploratorio. Los servicios de red se ejecutan fuera del hilo de QGIS."""
import json
from pathlib import Path

from ..core import atlas_html, atlas_mx as data, riesgos_mx as mx
from .registry import Param, RISK_EDIT, ToolError
from .open_feature_tools import _add, _area, _write


def _reference(qtools, folder, info):
    from osgeo import gdal, osr
    from qgis.core import QgsRasterLayer
    png = folder/"inundabilidad.png"
    png.write_bytes(info["image"])
    source = gdal.Open(str(png))
    if not source or source.RasterCount < 3:
        raise ValueError("No se pudo abrir la imagen del ANRI.")
    if source.RasterCount == 4 and not source.GetRasterBand(4).Checksum():
        raise ValueError("La imagen no tiene cobertura visible.")
    path = folder/"inundabilidad.tif"
    ds = gdal.GetDriverByName("GTiff").CreateCopy(str(path), source, options=["COMPRESS=DEFLATE"])
    crs = osr.SpatialReference()
    crs.ImportFromEPSG(4326)
    ds.SetProjection(crs.ExportToWkt())
    x, y, u, v = info["box"]
    ds.SetGeoTransform([x, (u-x)/data.SIZE, 0, v, 0, (y-v)/data.SIZE])
    ds = source = None
    layer = QgsRasterLayer(str(path), "ANRI · índice de inundabilidad TR 100 años")
    _add(qtools, layer)
    return layer.name()


def register(qtools, root):
    from .source_tools import _in_thread

    @qtools.registry.tool("municipal_atlas", "Atlas municipal histórico de México con mapas y fuentes.",
                          [Param("municipality", "string", "municipio, estado o clave de cinco dígitos"),
                           Param("zone", "string", "capa poligonal de peligro para cruzar localidades", required=False),
                           Param("dem", "string", "MDE local en metros para explorar deslizamientos", required=False),
                           Param("flood_only", "boolean", "sólo imagen ANRI y límite", required=False, default=False)],
                          risk=RISK_EDIT)
    def municipal_atlas(municipality, zone=None, dem=None, flood_only=False):
        from osgeo import ogr
        from qgis.core import QgsGeometry, QgsPointXY
        names = [p.strip() for p in municipality.split(",")]
        if not all(names) or len(names) > 2:
            raise ToolError("Usa el nombre del municipio, opcionalmente seguido del estado, o su clave.")
        area = _area(qtools, zone)[0] if zone else None
        if dem:
            from qgis.core import QgsCoordinateReferenceSystem, QgsRasterLayer
            model = qtools.resolve_layer(dem)
            meters = QgsCoordinateReferenceSystem("EPSG:32614").mapUnits()
            if not isinstance(model, QgsRasterLayer) or model.crs().mapUnits() != meters:
                raise ToolError("Elige un MDE local con coordenadas en metros.")
        try:
            shapes = _in_thread(lambda: mx.download(["ciclones"] if flood_only else list(mx.TOPICS), *names))
            row = shapes[0][2]
            name = row["municipio"]+" · "+row["cvegeo"]
            outline = QgsGeometry()
            outline.fromWkb(bytes(ogr.CreateGeometryFromJson(json.dumps(shapes[0][1])).ExportToWkb()))
            if outline.isEmpty() or not outline.isGeosValid():
                raise ValueError("El límite municipal no es válido.")
            b = outline.boundingBox()
            box = [b.xMinimum(), b.yMinimum(), b.xMaximum(), b.yMaximum()]
            if dem:
                from qgis.core import QgsCoordinateTransform, QgsProject
                tx = QgsCoordinateTransform(model.crs(), QgsCoordinateReferenceSystem("EPSG:4326"), QgsProject.instance())
                if not tx.transformBoundingBox(model.extent()).intersects(b):
                    raise ToolError("El MDE indicado está fuera del municipio.")
            info = _in_thread(lambda: data.sources(row["cvegeo"], box, flood_only))
        except (KeyError, ValueError, TypeError, OSError) as exc:
            raise ToolError("Atlas municipal · %s" % exc)
        gaps = info["errors"]
        if flood_only and gaps:
            raise ToolError(gaps[0])
        notes = [mx.NOTICE, "Límite de referencia de la serie municipal de ciclones."]
        points = []
        if "towns" in info:
            towns, source, skipped = info["towns"]
            notes.append("%s · %d localidades con coordenadas y %d omitidas. Se usa la clave censal, "
                         "que puede diferir del límite histórico." % (source, len(towns), skipped))
            points.extend(towns)
        if "events" in info:
            rows, source = info["events"]
            kept = [p for p in rows if outline.intersects(QgsGeometry.fromPointXY(QgsPointXY(*p[1]["coordinates"])))]
            points.extend(kept)
            notes.append(source+" · "+str(len(kept))+" registros.")
        clipped = None
        if area is not None:
            area = area.intersection(outline)
            if area.isEmpty() or not area.area() or area.type() != outline.type():
                raise ToolError("La zona de peligro no se superpone al municipio.")
            clipped = json.loads(area.asJson())
            if "towns" in info:
                hits = []
                for _, obj, attr in towns:
                    inside = area.intersects(QgsGeometry.fromPointXY(QgsPointXY(*obj["coordinates"])))
                    attr["en_zona"] = int(inside)
                    if inside:
                        hits.append(attr["poblacion"])
                notes.append("Zona aportada · %d puntos de localidad dentro, %d sin población publicada. "
                             "Suma de población de localidades con cifra disponible: %s. Es una referencia por "
                             "punto y no un conteo de personas expuestas." % (
                                 len(hits), hits.count(None), sum(v for v in hits if v is not None)
                                 if any(v is not None for v in hits) else "sin datos"))
        elif not flood_only:
            gaps.append("Para el cruce de localidades hace falta una zona de peligro poligonal validada.")
        if not dem and not flood_only:
            gaps.append("Deslizamientos pendientes de un MDE local en metros. No se infieren a partir del grado municipal.")
        result = _write(qtools, root(), "Atlas_MX", shapes+points, None, data.CAUTION+"\n"+mx.ITEM, False)
        folder = Path(result["folder"])
        if info.get("image"):
            try:
                result["layers"].append(_reference(qtools, folder, info))
                notes.append(data.FLOOD)
            except (ValueError, RuntimeError, ToolError) as exc:
                if flood_only:
                    raise ToolError(str(exc))
                gaps.append(str(exc))
                info.pop("image")
        if dem and not flood_only:
            slide = qtools.registry.execute("landslide_susceptibility", {"dem": dem})
            result["layers"].extend(slide["layers"])
            notes.append("Exploración por pendiente sobre el MDE aportado, con su extensión propia. "
                         "Faltan litología, vegetación y validación con inventario.")
        from qgis.core import QgsVectorLayer
        for path in sorted(folder.glob("*.geojson")):
            layer = QgsVectorLayer(str(path), name+" · "+path.stem.split("_")[0], "ogr")
            if "Polygon" in path.stem:
                layer.setOpacity(.18)
            _add(qtools, layer)
            result["layers"].append(layer.name())
        with (folder/"LEEME.txt").open("a", encoding="utf8") as f:
            f.write("\n".join(notes+gaps+[data.ANRI+"2", data.INEGI, data.ssn.USGS_URL])+"\n")
        if flood_only:
            result["message"] = name+" · "+data.FLOOD+" "+str(folder)
        else:
            report = atlas_html.write(folder, name, shapes, points, info["box"], bool(info.get("image")), notes,
                                      gaps, clipped)
            result["report"] = report
            result["message"] = name+" · "+data.CAUTION+" "+report+" "+" ".join(gaps)
        return result
