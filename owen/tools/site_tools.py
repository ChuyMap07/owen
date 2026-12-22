"""Plan local de ubicación. Lee las fuentes en QGIS y calcula sobre copias sin tocar el proyecto."""
from dataclasses import dataclass
import math
from ..core.site_rank import Site, compare
from ..core.i18n import tr
from . import version_tools
from .registry import ToolError, RISK_VIEW

STALE = "Los datos cambiaron. Vuelve a evaluar antes de añadir la capa."
LIMIT = "Usa hasta 500 sitios, 60 000 elementos por capa de referencia y 1 500 000 vértices en total."
METERS = "No pude pasar las capas a metros. Revisa que tengan su sistema de coordenadas y que los sitios sean de una misma región."
MISSING = "Elige sitios, servicios y vías en capas locales distintas sin filtros."
INVALID = "Hay geometrías vacías o inválidas. Corrige la capa indicada y vuelve a evaluar."


@dataclass(frozen=True)
class Snapshot:
    crs: str
    layers: tuple
    weights: tuple
    source_ids: tuple
    demand: str
    step: int


def metric_crs(layer, project):
    """SRC para medir: el de la capa si ya está en metros; si está en grados o en Web Mercator, su zona UTM (en copias)."""
    from qgis.core import Qgis
    from .site_study_tools import _utm
    crs = layer.crs()
    try:
        meters = Qgis.DistanceUnit.Meters
    except AttributeError:
        from qgis.core import QgsUnitTypes
        meters = QgsUnitTypes.DistanceMeters
    if not crs.isValid():
        raise ToolError(METERS)
    if (crs.isGeographic() or crs.mapUnits() != meters or crs.authid() == "EPSG:3857" or
            not crs.toWkt().startswith(("PROJCS[", "PROJCRS["))):
        crs = _utm(layer.extent(), crs, project)[0]
    return crs


def snapshot(project, ids, demand, weights, step=10):
    from qgis.core import (QgsCoordinateTransform, QgsFeatureRequest, QgsGeometry,
                           QgsWkbTypes, NULL)
    if len(ids) not in (3, 4) or len(set(ids)) != len(ids) or not all(ids):
        raise ToolError(MISSING)
    layers = [version_tools.resolve(project, k) for k in ids]
    crs = metric_crs(layers[0], project)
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
        limit = 60000 if i else 500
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
            if vertices > 1500000 or len(rows) >= limit:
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
    return Snapshot(crs.toWkt(), tuple(copies), tuple(weights), tuple(ids), demand, step)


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
        return compare(sites, state.weights, state.step)
    except ValueError as exc:
        raise ToolError(str(exc)) from exc


def review(tools, args):
    from .source_tools import _in_thread
    state = snapshot(tools.project, **args)
    return (state, *_in_thread(lambda: _calculate(state)))


def _style(layer, groups):
    from qgis.core import QgsCategorizedSymbolRenderer, QgsMarkerSymbol, QgsRendererCategory
    categories = []
    for code, label, shape, color, size in (
        ("siempre", "Primero en todos los escenarios", "diamond", "#087E67", 4.6),
        ("a_veces", "Primero en algunos escenarios", "triangle", "#D98217", 4.2),
        ("base", "Primero sólo evaluado en la base", "diamond", "#684BB2", 4.6),
        ("resto", "Otros sitios admisibles", "circle", "#467DB0", 3.2),
        ("excluido", "Excluido", "cross2", "#757B85", 3.3),
    ):
        if code in groups:
            symbol = QgsMarkerSymbol.createSimple({"name": shape, "color": color, "size": str(size),
                                                   "outline_color": color if code == "excluido" else "#FFFFFF",
                                                   "outline_width": "0.45" if code == "excluido" else "0.2"})
            categories.append(QgsRendererCategory(code, symbol, tr(label)))
    layer.setRenderer(QgsCategorizedSymbolRenderer("grupo", categories))


def publish(tools, args, reviewed):
    from qgis.core import QgsFeature, QgsField, QgsGeometry, QgsPointXY, QgsVectorLayer
    from .data_tools import _variant
    from .open_feature_tools import _add
    import json
    from dataclasses import asdict
    state, rows, effective, scenarios, ranges = reviewed
    if snapshot(tools.project, **args) != state:
        raise ToolError(STALE)
    out = QgsVectorLayer("Point", tr("Prioridad de sitios"), "memory")
    out.setCrs(metric_crs(tools.project.mapLayer(args["ids"][0]), tools.project))
    schema = [("fid_origen", "int"), ("orden", "int"), ("puntos", "double"), ("demanda", "double"),
              ("servicio_m", "double"), ("via_m", "double"), ("excluido", "int"),
              ("mejor", "int"), ("peor", "int"), ("primero", "int"), ("casos", "int"),
              ("pts_min", "double"), ("pts_max", "double"), ("grupo", "string")]
    fields = [QgsField(k, _variant(t)) for k, t in schema]
    if not out.dataProvider().addAttributes(fields):
        raise ToolError(version_tools.READ)
    out.updateFields()
    batch, groups = [], set()
    count = len(scenarios)
    for row in rows:
        f = QgsFeature(out.fields())
        r = ranges.get(row.fid)
        if r is None:
            values, group = [None]*6, "excluido"
        else:
            values = [r.best, r.worst, r.first, count, r.low, r.high]
            group = ("resto" if not r.first else "base" if count == 1 else
                     "siempre" if r.first == count else "a_veces")
        groups.add(group)
        f.setAttributes([row.fid, row.rank, row.score, row.demand, row.service, row.road,
                         int(row.excluded), *values, group])
        f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(*row.xy)))
        batch.append(f)
    if not out.dataProvider().addFeatures(batch)[0] or out.featureCount() != len(batch):
        raise ToolError(version_tools.READ)
    out.setCustomProperty("owen/pesos", str(effective))
    out.setCustomProperty("owen/escenarios", json.dumps({"step": state.step,
                          "scenarios": [asdict(s) for s in scenarios]}, separators=(",", ":")))
    _style(out, groups)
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
