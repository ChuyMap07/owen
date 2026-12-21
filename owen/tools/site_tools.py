"""Plan local de ubicación. Lee las fuentes en QGIS y calcula sobre copias sin tocar el proyecto."""
from dataclasses import dataclass
import math
from ..core.site_rank import Site, rank
from ..core.i18n import tr
from . import version_tools
from .registry import ToolError, RISK_VIEW

STALE = "Los datos cambiaron. Vuelve a evaluar antes de añadir la capa."
LIMIT = "Usa hasta 500 sitios, 10 000 elementos por capa de referencia y 250 000 vértices en total."
METERS = "La capa de sitios necesita un SRC proyectado local en metros."
MISSING = "Elige sitios, servicios y vías en capas locales distintas sin filtros."
INVALID = "Hay geometrías vacías o inválidas. Corrige la capa indicada y vuelve a evaluar."


@dataclass(frozen=True)
class Snapshot:
    crs: str
    layers: tuple
    weights: tuple


def snapshot(project, ids, demand, weights):
    from qgis.core import (Qgis, QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry,
                           QgsWkbTypes, NULL)
    if len(ids) not in (3, 4) or len(set(ids)) != len(ids) or not all(ids):
        raise ToolError(MISSING)
    layers = [version_tools.resolve(project, k) for k in ids]
    crs = layers[0].crs()
    try:
        meters = Qgis.DistanceUnit.Meters
    except AttributeError:
        from qgis.core import QgsUnitTypes
        meters = QgsUnitTypes.DistanceMeters
    if (not crs.isValid() or crs.isGeographic() or crs.mapUnits() != meters or
            not crs.toWkt().startswith(("PROJCS[", "PROJCRS[")) or crs.authid() == "EPSG:3857"):
        raise ToolError(METERS)
    if demand not in version_tools.columns(layers[0]):
        raise ToolError("Elige un campo numérico de demanda en los sitios.")
    copies, vertices = [], 0
    for i, layer in enumerate(layers):
        if (int(layer.geometryType()) != (0, 0, 1, 2)[i] or not layer.crs().isValid() or
                (not i and QgsWkbTypes.displayString(QgsWkbTypes.flatType(layer.wkbType())) != "Point")):
            raise ToolError(MISSING)
        transform = QgsCoordinateTransform(layer.crs(), crs, project) if crs != layer.crs() else None
        if transform and not transform.isValid():
            raise ToolError(METERS)
        limit = 10000 if i else 500
        count = layer.featureCount()
        if count > limit:
            raise ToolError(LIMIT)
        idx = layer.fields().indexOf(demand) if not i else -1
        req = QgsFeatureRequest().setSubsetOfAttributes([] if i else [idx]).setLimit(limit+1)
        rows = []
        for f in layer.getFeatures(req):
            g = QgsGeometry(f.geometry())
            if g.isNull() or g.isEmpty():
                raise ToolError(tr(INVALID)+" "+layer.name())
            vertices += g.constGet().nCoordinates()
            if vertices > 250000 or len(rows) >= limit:
                raise ToolError(LIMIT)
            if transform:
                try:
                    if int(g.transform(transform)) != 0:
                        raise ToolError(METERS)
                except Exception as exc:
                    raise ToolError(tr(METERS)+" "+layer.name()) from exc
            value = None
            if i == 0:
                raw = f[idx]
                if raw == NULL or type(raw) not in (float, int) or not math.isfinite(raw) or raw < 0:
                    raise ToolError("Cada sitio necesita una demanda numérica válida de cero o más.")
                value = float(raw)
            rows.append((f.id(), bytes(g.asWkb()), value))
        if not rows or len(rows) != count:
            raise ToolError("Revisa las capas vacías o incompletas.")
        copies.append(tuple(sorted(rows)))
    return Snapshot(crs.toWkt(), tuple(copies), tuple(weights))


def _calculate(state):
    from qgis.core import QgsFeature, QgsGeometry, QgsSpatialIndex

    def features(rows):
        for fid, raw, value in rows:
            g = QgsGeometry()
            g.fromWkb(raw)
            if not g.isGeosValid():
                raise ToolError(tr(INVALID)+" FID "+str(fid))
            yield fid, g, value

    indices = []
    try:
        flag = QgsSpatialIndex.FlagStoreFeatureGeometries
    except AttributeError:
        flag = QgsSpatialIndex.Flag.FlagStoreFeatureGeometries
    for rows in state.layers[1:]:
        index = QgsSpatialIndex(flags=flag)
        for fid, g, _ in features(rows):
            f = QgsFeature()
            f.setId(fid)
            f.setGeometry(g)
            if not index.addFeature(f):
                raise ToolError(INVALID)
        indices.append(index)
    sites = []
    for fid, g, demand in features(state.layers[0]):
        p = g.asPoint()
        dist = []
        for index in indices[:2]:
            match = index.nearestNeighbor(p, 1)
            if not match:
                raise ToolError(INVALID)
            d = g.distance(index.geometry(match[0]))
            if not math.isfinite(d) or d < 0:
                raise ToolError(INVALID)
            dist.append(d)
        blocked = len(indices) == 3 and any(indices[2].geometry(k).intersects(g)
                                           for k in indices[2].intersects(g.boundingBox()))
        sites.append(Site(fid, (p.x(), p.y()), demand, *dist, blocked))
    try:
        return rank(sites, state.weights)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


def review(tools, args):
    from .source_tools import _in_thread
    state = snapshot(tools.project, **args)
    rows, effective = _in_thread(lambda: _calculate(state))
    return state, rows, effective


def publish(tools, args, reviewed):
    from qgis.core import QgsFeature, QgsField, QgsGeometry, QgsPointXY, QgsVectorLayer
    from .data_tools import _variant
    from .open_feature_tools import _add
    state, rows, effective = reviewed
    if snapshot(tools.project, **args) != state:
        raise ToolError(STALE)
    out = QgsVectorLayer("Point", tr("Prioridad de sitios"), "memory")
    out.setCrs(tools.project.mapLayer(args["ids"][0]).crs())
    schema = [("fid_origen", "int"), ("orden", "int"), ("puntos", "double"), ("demanda", "double"),
              ("servicio_m", "double"), ("via_m", "double"), ("excluido", "int")]
    fields = [QgsField(k, _variant(t)) for k, t in schema]
    if not out.dataProvider().addAttributes(fields):
        raise ToolError(version_tools.READ)
    out.updateFields()
    batch = []
    for row in rows:
        f = QgsFeature(out.fields())
        f.setAttributes([row.fid, row.rank, row.score, row.demand, row.service, row.road, int(row.excluded)])
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*row.xy)))
        batch.append(f)
    if not out.dataProvider().addFeatures(batch)[0] or out.featureCount() != len(batch):
        raise ToolError(version_tools.READ)
    out.setCustomProperty("owen/pesos", str(effective))
    out.updateExtents()
    _add(tools, out)
    return out


def register(tools):
    @tools.registry.tool("open_site_planner",
        "Abre el asistente para priorizar ubicaciones por demanda, distancia a servicios y vías, "
        "con exclusiones opcionales. El usuario elige las capas y confirma la salida.", [], risk=RISK_VIEW)
    def open_site_planner():
        from ..ui.site_dialog import SiteDialog
        dlg = SiteDialog(tools, tools.iface.mainWindow() if tools.iface else None)
        dlg.exec()
        return {"message": dlg.result_text or "Asistente de sitios cerrado sin crear capas."}
