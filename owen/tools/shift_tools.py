"""Medición de desplazamientos y salida temporal revisable."""
from ..core import point_shifts as shifts
from ..core.i18n import tr
from . import version_tools as versions
from .registry import Param, RISK_EDIT, RISK_READ, ToolError

SOURCE = "Elige dos capas de puntos simples en el mismo SRC proyectado en metros."
KEY = "Elige una clave física del mismo nombre y tipo en ambas capas."
OUTPUT = "No se pudo crear la capa de desplazamientos."


def _rows(layer, key):
    from qgis.core import QgsFeatureRequest, NULL
    count = layer.featureCount()
    if count > shifts.LIMIT:
        raise ToolError(shifts.TOO_MANY)
    idx = layer.fields().indexOf(key)
    request = QgsFeatureRequest().setSubsetOfAttributes([idx]).setLimit(shifts.LIMIT+1)
    rows = []
    for feature in layer.getFeatures(request):
        code = feature[idx]
        geom = feature.geometry()
        xy = None
        if not geom.isNull() and not geom.isEmpty():
            if geom.isMultipart():
                raise ToolError(SOURCE)
            point = geom.asPoint()
            xy = (point.x(), point.y())
        rows.append((None if code == NULL else code, xy))
    if len(rows) != count:
        raise ToolError(versions.READ)
    return rows


def inspect(project, before, after, key, threshold_m):
    from qgis.core import Qgis, QgsWkbTypes
    a, b = [versions.resolve(project, ref) for ref in (before, after)]
    if a.id() == b.id():
        raise ToolError(versions.LAYERS)
    try:
        meters = Qgis.DistanceUnit.Meters
    except AttributeError:
        from qgis.core import QgsUnitTypes
        meters = QgsUnitTypes.DistanceMeters
    crs = a.crs()
    if (not crs.isValid() or crs != b.crs() or crs.isGeographic() or crs.mapUnits() != meters
            or not crs.toWkt().startswith(("PROJCS[", "PROJCRS["))
            or any(QgsWkbTypes.displayString(QgsWkbTypes.flatType(l.wkbType())) != "Point" for l in (a, b))):
        raise ToolError(SOURCE)
    left = versions.columns(a)
    if key not in left or left[key] != versions.columns(b).get(key):
        raise ToolError(KEY)
    try:
        rows = [_rows(l, key) for l in (a, b)]
        counts, moves = shifts.measure(*rows, threshold_m)
    except ValueError as exc:
        raise ToolError(str(exc)) from None
    text = ("Pares medidos %d · Sobre el umbral %d · Sin posición %d · Altas %d · Bajas %d"
            % (counts["measured"], counts["moved"], counts["missing"], counts["added"], counts["removed"]))
    if moves:
        text += "\nDesplazamiento máximo en el plano · %s m" % format(moves[0].distance, ".8g")
    return {"message": text, "counts": counts}, moves, crs.toWkt()


def draw(tools, args, reviewed=None):
    from qgis.core import (QgsVectorLayer, QgsFeature, QgsField, QgsGeometry, QgsPointXY,
                           QgsLineSymbol, QgsSingleSymbolRenderer)
    from .data_tools import _variant
    project = tools.project
    snapshot = inspect(project, **args)
    if reviewed is not None and snapshot != reviewed:
        raise ToolError(versions.STALE)
    report, moves, _ = snapshot
    if not moves:
        return report
    out = QgsVectorLayer("LineString", tr("Desplazamientos"), "memory")
    out.setCrs(versions.resolve(project, args["before"]).crs())
    names = ("clave", "dist_m", "este_m", "norte_m", "azimut")
    fields = [QgsField(n, _variant("string" if i == 0 else "double")) for i, n in enumerate(names)]
    if not out.isValid() or not out.dataProvider().addAttributes(fields):
        raise ToolError(OUTPUT)
    out.updateFields()
    batch = []
    for row in moves:
        f = QgsFeature(out.fields())
        f.setAttributes([str(row.key), row.distance, row.east, row.north, row.azimuth])
        f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(*row.start), QgsPointXY(*row.end)]))
        batch.append(f)
    if not out.dataProvider().addFeatures(batch)[0] or out.featureCount() != len(batch):
        raise ToolError(OUTPUT)
    out.updateExtents()
    symbol = QgsLineSymbol.createSimple({"color": "#007d75", "width": "0.8"})
    out.setRenderer(QgsSingleSymbolRenderer(symbol))
    if project.addMapLayer(out) is None:
        raise ToolError(OUTPUT)
    lid = out.id()
    tools.mark_result(out)
    tools._push_undo(out.name(), lambda: project.removeMapLayer(lid))
    report["layer_id"] = lid
    report["message"] += "\nLíneas temporales creadas · %d" % len(batch)
    return report


def register(tools):
    params = [Param("before", "string", "capa puntual anterior"), Param("after", "string", "capa puntual nueva"),
              Param("key", "string", "clave única común"), Param("threshold_m", "number", "umbral en metros")]

    @tools.registry.tool("measure_point_shifts", "Cuenta desplazamientos XY que superan el umbral en metros por "
                         "clave en dos inventarios de puntos. Sólo lectura.", params, risk=RISK_READ)
    def measure_point_shifts(before, after, key, threshold_m):
        return inspect(tools.project, before, after, key, threshold_m)[0]

    @tools.registry.tool("map_point_shifts", "Crea líneas temporales de desplazamiento entre posiciones "
                         "anterior y nueva por clave, si superan el umbral en metros.", params, risk=RISK_EDIT)
    def map_point_shifts(before, after, key, threshold_m):
        return draw(tools, dict(before=before, after=after, key=key, threshold_m=threshold_m))
