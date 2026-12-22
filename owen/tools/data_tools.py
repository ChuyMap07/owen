"""Consultas y trabajo con los datos: contar, ordenar, resumir, medir, campos calculados, uniones de tablas,
selección, orden de capas, coordenadas y proyecto.

Las herramientas de lectura responden preguntas («¿cuántos…?», «¿cuáles son los 5 más…?», «¿cuánto mide…?»)
con cifras reales de la capa, para que el modelo nunca tenga que adivinarlas. Las de edición no tocan los
archivos de origen: los campos calculados son virtuales y las uniones viven sólo en el proyecto.
"""

import os
import re

from qgis.core import (
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsExpression,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsFeatureRequest,
    QgsField,
    QgsPointXY,
    QgsProject,
    QgsVectorLayer,
)

from ..core.text import normalize, similarity
from .registry import RISK_EDIT, RISK_READ, RISK_VIEW, Param, ToolError

MAX_ROWS = 50
MAX_GROUPS = 40
_TEXT_TYPES = ("string", "text", "varchar", "char", "nvarchar", "character varying", "str")

STATS = {"conteo": "count", "cuenta": "count", "count": "count", "suma": "sum", "total": "sum", "sum": "sum",
         "media": "mean", "promedio": "mean", "mean": "mean", "avg": "mean", "minimo": "min", "min": "min",
         "maximo": "max", "max": "max"}
_STAT_ES = {"count": "conteo", "sum": "suma", "mean": "media", "min": "mínimo", "max": "máximo"}

# Atajos de add_calculated_field: nombre -> (función de geometría, divisor, tipos de geometría válidos)
_GEOM_SHORTCUTS = {
    "area_km2": ("area", 1e6, "polygon"), "area_ha": ("area", 1e4, "polygon"), "area_m2": ("area", 1.0, "polygon"),
    "perimetro_km": ("perimeter", 1e3, "polygon"), "perimetro_m": ("perimeter", 1.0, "polygon"),
    "longitud_km": ("length", 1e3, "line"), "longitud_m": ("length", 1.0, "line"),
}
_SHORTCUT_ALIASES = {
    "area": "area_km2", "superficie": "area_km2", "km2": "area_km2", "area_km": "area_km2",
    "hectareas": "area_ha", "ha": "area_ha", "area_hectareas": "area_ha", "m2": "area_m2",
    "perimetro": "perimetro_km", "longitud": "longitud_km", "largo": "longitud_km", "length": "longitud_km",
    "km": "longitud_km", "x": "x", "y": "y", "lon": "lon", "longitud_geografica": "lon", "lat": "lat",
    "latitud": "lat",
}


def _geom_kind(layer):
    """point | line | polygon | none (compatible con los enums de QGIS 3 y 4)."""
    gt = layer.geometryType()
    value = getattr(gt, "value", gt)
    try:
        return {0: "point", 1: "line", 2: "polygon"}.get(int(value), "none")
    except (TypeError, ValueError):
        text = str(gt).lower()
        return next((k for k in ("point", "line", "polygon") if k in text), "none")


def _variant(name):
    """Tipo de campo compatible con QGIS 3 (QVariant) y QGIS 4 (QMetaType)."""
    try:
        from qgis.PyQt.QtCore import QVariant
        return {"string": QVariant.String, "double": QVariant.Double, "int": QVariant.LongLong}[name]
    except (ImportError, AttributeError):
        from qgis.PyQt.QtCore import QMetaType
        return {"string": QMetaType.Type.QString, "double": QMetaType.Type.Double,
                "int": QMetaType.Type.LongLong}[name]


def _is_null(value):
    return value is None or str(value) == "NULL"


def _plain(value):
    """Valor serializable y legible."""
    if _is_null(value):
        return None
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return int(value) if value.is_integer() and abs(value) < 1e15 else round(value, 4)
    if isinstance(value, int):
        return value
    return str(value)


def _fmt(value):
    if value is None:
        return "—"
    if isinstance(value, bool):
        return "sí" if value else "no"
    if isinstance(value, int):
        return "{:,}".format(value)
    if isinstance(value, float):
        return "{:,.2f}".format(value)
    return str(value)


def _metric_crs(layer):
    from .analysis_tools import _metric_crs as metric
    return metric(layer)


def _utm_for(layer):
    """Zona UTM (authid) del centro de una capa en cualquier SRC."""
    center = QgsCoordinateTransform(layer.crs(), QgsCoordinateReferenceSystem("EPSG:4326"),
                                    QgsProject.instance()).transform(layer.extent().center())
    zone = int((center.x() + 180) // 6) + 1
    return "EPSG:%d" % ((32600 if center.y() >= 0 else 32700) + zone)


def _distance_area(layer):
    from .analysis_tools import _distance_area as da
    return da(layer.crs())


def _label_field(layer):
    """Campo de texto más útil para nombrar entidades (el de visualización o el primero de texto)."""
    names = layer.fields().names()
    display = layer.displayField() if hasattr(layer, "displayField") else ""
    if display in names:
        return display
    for hint in ("nombre", "nomgeo", "name", "nom_"):
        for n in names:
            if normalize(n).startswith(hint):
                return n
    for f in layer.fields():
        if f.typeName().lower() in _TEXT_TYPES:
            return f.name()
    return names[0] if names else None


def _unique_path(folder, base, ext):
    path = os.path.join(folder, "%s.%s" % (base, ext))
    i = 2
    while os.path.exists(path):
        path = os.path.join(folder, "%s_%d.%s" % (base, i, ext))
        i += 1
    return path


def _default_folder():
    folder = QgsProject.instance().homePath() or os.path.join(os.path.expanduser("~"), "Documents")
    return folder if os.path.isdir(folder) else os.path.expanduser("~")


def register(qtools):  # noqa: C901 - una función por herramienta
    from . import join_review_tools, version_tools, shift_tools
    join_review_tools.register(qtools)
    version_tools.register(qtools)
    shift_tools.register(qtools)
    reg = qtools.registry
    project = QgsProject.instance
    target = [
        Param("layer", "string", "nombre o id de la capa vectorial"),
        Param("field", "string", "campo a comparar", required=False),
        Param("values", "array", "valores exactos del campo", required=False),
        Param("expression", "string", "expresión QGIS, p. ej. \"POB\" > 100000", required=False),
    ]

    def _request(lyr, field, values, expression):
        """QgsFeatureRequest + texto del filtro (None si no hay filtro)."""
        req = QgsFeatureRequest()
        if not (field and values) and not expression:
            return req, None
        expr = qtools.build_expression(lyr, field, values, expression)
        return req.setFilterExpression(expr), expr

    def _features(lyr, req, only_selected):
        if only_selected:
            if not lyr.selectedFeatureCount():
                raise ToolError("No hay entidades seleccionadas en '%s'." % lyr.name())
            ids = set(lyr.selectedFeatureIds())
            return (f for f in lyr.getFeatures(req) if f.id() in ids)
        return lyr.getFeatures(req)

    # ------------------------------------------------------------ consultas
    @reg.tool("count_features",
              "Cuenta las entidades de una capa, opcionalmente sólo las que cumplen un filtro (field+values o "
              "expression). Úsala para «¿cuántos/cuántas…?».",
              target + [Param("only_selected", "boolean", "contar sólo las seleccionadas", required=False,
                              default=False)])
    def count_features(layer, field=None, values=None, expression=None, only_selected=False):
        lyr = qtools.resolve_layer(layer, vector=True)
        req, expr = _request(lyr, field, values, expression)
        req.setNoAttributes()
        try:
            from .qgis_tools import _flag
            req.setFlags(_flag("NoGeometry"))
        except Exception:  # noqa: BLE001
            pass
        total = lyr.featureCount()
        if expr is None and not only_selected:
            count = total
        else:
            count = sum(1 for _f in _features(lyr, req, only_selected))
        what = " que cumplen %s" % expr if expr else ""
        sel = " seleccionadas" if only_selected else ""
        return {"message": "%s entidad(es)%s%s en '%s' (de %s en total)." % (_fmt(count), sel, what, lyr.name(),
                                                                           _fmt(total)),
                "count": count, "total": total, "expression": expr}

    @reg.tool("query_features",
              "Devuelve filas de la tabla de atributos: filtradas, ordenadas por un campo y limitadas. Úsala para "
              "«los 5 municipios más poblados» (order_by + descending + limit), «el río más largo», «cuáles "
              "tienen…» o «qué valor tiene X en…».",
              [Param("layer", "string", "nombre o id de la capa vectorial"),
               Param("fields", "array", "campos a mostrar (por defecto el nombre y el de orden)", required=False),
               Param("expression", "string", "filtro QGIS, p. ej. \"TIPO\" = 'Primaria'", required=False),
               Param("order_by", "string", "campo para ordenar", required=False),
               Param("descending", "boolean", "de mayor a menor", required=False, default=True),
               Param("limit", "integer", "máximo de filas (1 a 50)", required=False, default=10)],
              aliases={"sort_by": "order_by", "orden": "order_by", "desc": "descending", "top": "limit",
                       "n": "limit", "campos": "fields", "filter": "expression", "where": "expression"})
    def query_features(layer, fields=None, expression=None, order_by=None, descending=True, limit=10):
        lyr = qtools.resolve_layer(layer, vector=True)
        req, expr = _request(lyr, None, None, expression)
        show = [qtools._field(lyr, f) for f in (fields or [])]
        if order_by:
            order_by = qtools._field(lyr, order_by)
            req.addOrderBy(QgsExpression.quotedColumnRef(order_by), not bool(descending))
        if not show:
            label = _label_field(lyr)
            show = [f for f in (label, order_by) if f]
            show = list(dict.fromkeys(show)) or lyr.fields().names()[:4]
        elif order_by and order_by not in show:
            show.append(order_by)
        limit = max(1, min(int(limit or 10), MAX_ROWS))
        try:
            from .qgis_tools import _flag
            req.setFlags(_flag("NoGeometry"))
        except Exception:  # noqa: BLE001
            pass
        rows, matched = [], 0
        for feat in lyr.getFeatures(req):
            if order_by and _is_null(feat[order_by]):
                continue  # los nulos no cuentan como «el mayor/menor»
            matched += 1
            if len(rows) < limit:
                rows.append({f: _plain(feat[f]) for f in show})
        if not rows:
            # «ninguna» es una respuesta válida a la pregunta, no un fallo de la herramienta
            return {"message": "Ninguna entidad de '%s' cumple %s." % (lyr.name(), expr or "la consulta"),
                    "rows": [], "matched": 0}
        lines = ["%d. %s" % (i, " · ".join("%s: %s" % (k, _fmt(v)) for k, v in row.items()))
                 for i, row in enumerate(rows, 1)]
        head = "%d de %s entidad(es) de '%s'" % (len(rows), _fmt(matched), lyr.name())
        if order_by:
            head += ", ordenadas por %s (%s)" % (order_by, "mayor a menor" if descending else "menor a mayor")
        if expr:
            head += ", filtro %s" % expr
        return {"message": head + ":\n" + "\n".join(lines), "rows": rows, "matched": matched}

    @reg.tool("summarize_by_field",
              "Resumen por categoría (como una tabla dinámica): agrupa por un campo y cuenta las entidades, o "
              "suma/promedia/mínimo/máximo de otro campo numérico. Úsala para «¿cuántas escuelas hay por tipo?» o "
              "«población total por estado».",
              [Param("layer", "string", "nombre o id de la capa vectorial"),
               Param("group_field", "string", "campo de categorías"),
               Param("value_field", "string", "campo numérico a resumir (vacío = contar entidades)", required=False),
               Param("stat", "string", "conteo | suma | media | minimo | maximo", required=False, default="conteo"),
               Param("expression", "string", "filtro QGIS opcional", required=False),
               Param("limit", "integer", "máximo de categorías a mostrar", required=False, default=20)],
              aliases={"field": "group_field", "by": "group_field", "group_by": "group_field",
                       "categoria": "group_field", "value": "value_field", "sum_field": "value_field",
                       "statistic": "stat", "operation": "stat", "op": "stat"})
    def summarize_by_field(layer, group_field, value_field=None, stat="conteo", expression=None, limit=20):
        lyr = qtools.resolve_layer(layer, vector=True)
        group_field = qtools._field(lyr, group_field)
        key = STATS.get(normalize(stat or "conteo"))
        if key is None:
            raise ToolError("Estadística desconocida '%s'. Usa: conteo, suma, media, minimo o maximo." % stat)
        if value_field:
            value_field = qtools._field(lyr, value_field)
            if not lyr.fields().field(value_field).isNumeric():
                raise ToolError("El campo '%s' no es numérico; sólo puedo contarlo." % value_field)
            if key == "count":
                key = "sum"  # pidieron un campo de valores: lo natural es sumarlo
        elif key != "count":
            raise ToolError("Para %s necesito 'value_field' (un campo numérico)." % _STAT_ES[key])
        req, expr = _request(lyr, None, None, expression)
        req.setSubsetOfAttributes([f for f in (group_field, value_field) if f], lyr.fields())
        try:
            from .qgis_tools import _flag
            req.setFlags(_flag("NoGeometry"))
        except Exception:  # noqa: BLE001
            pass
        groups = {}
        for feat in lyr.getFeatures(req):
            g = feat[group_field]
            g = "(sin dato)" if _is_null(g) else _plain(g)
            bucket = groups.setdefault(g, [0, 0.0, None, None])
            bucket[0] += 1
            if value_field:
                v = feat[value_field]
                if _is_null(v):
                    continue
                v = float(v)
                bucket[1] += v
                bucket[2] = v if bucket[2] is None else min(bucket[2], v)
                bucket[3] = v if bucket[3] is None else max(bucket[3], v)
        if not groups:
            raise ToolError("La capa '%s' no tiene entidades%s." % (lyr.name(), " que cumplan %s" % expr if expr else ""))

        def value(b):
            if key == "count":
                return b[0]
            if key == "sum":
                return b[1]
            if key == "mean":
                return b[1] / b[0] if b[0] else 0.0
            return b[2] if key == "min" else b[3]

        table = sorted(((g, _plain(float(value(b))) if key != "count" else b[0], b[0]) for g, b in groups.items()),
                       key=lambda r: (-(r[1] or 0), str(r[0])))
        limit = max(1, min(int(limit or 20), MAX_GROUPS))
        shown = table[:limit]
        title = "Conteo" if key == "count" else "%s de %s" % (_STAT_ES[key].capitalize(), value_field)
        lines = ["- %s: %s" % (g, _fmt(v)) for g, v, _n in shown]
        more = "\n… y %d categorías más." % (len(table) - limit) if len(table) > limit else ""
        return {"message": "%s por %s en '%s' (%d categorías):\n%s%s" % (title, group_field, lyr.name(), len(table),
                                                                        "\n".join(lines), more),
                "groups": [{"value": g, "result": v, "count": n} for g, v, n in shown],
                "total_groups": len(table), "stat": key}

    @reg.tool("measure_features",
              "Mide entidades con precisión (sobre el elipsoide, sin importar el SRC): superficie y perímetro de "
              "polígonos, longitud de líneas. De toda la capa, de lo seleccionado o de las que cumplen un filtro. "
              "Úsala para «¿cuánto mide…?», «¿qué superficie tiene…?», «¿cuántos km de carreteras hay?».",
              target + [Param("only_selected", "boolean", "medir sólo las seleccionadas", required=False,
                              default=False)])
    def measure_features(layer, field=None, values=None, expression=None, only_selected=False):
        lyr = qtools.resolve_layer(layer, vector=True)
        kind = _geom_kind(lyr)
        if kind not in ("line", "polygon"):
            raise ToolError("'%s' es una capa de puntos: no tiene longitud ni superficie. Puedo contarla con "
                            "count_features." % lyr.name())
        req, expr = _request(lyr, field, values, expression)
        req.setNoAttributes()
        da = _distance_area(lyr)
        n, area, length = 0, 0.0, 0.0
        for feat in _features(lyr, req, only_selected):
            if not feat.hasGeometry():
                continue
            geom = feat.geometry()
            n += 1
            if kind == "polygon":
                area += da.measureArea(geom)
                length += da.measurePerimeter(geom)
            else:
                length += da.measureLength(geom)
        if not n:
            return {"features": 0, "expression": expr,
                    "message": "Ninguna entidad de '%s' cumple %s: no hay nada que medir."
                               % (lyr.name(), expr or "la selección")}
        scope = "%s entidad(es) de '%s'" % (_fmt(n), lyr.name()) + (" (%s)" % expr if expr else "") + \
                (" seleccionadas" if only_selected else "")
        if kind == "polygon":
            result = {"features": n, "area_km2": round(area / 1e6, 4), "area_ha": round(area / 1e4, 2),
                      "perimeter_km": round(length / 1e3, 3)}
            msg = "%s: superficie %s km² (%s ha), perímetro %s km." % (
                scope, _fmt(result["area_km2"]), _fmt(result["area_ha"]), _fmt(result["perimeter_km"]))
        else:
            result = {"features": n, "length_km": round(length / 1e3, 3), "length_m": round(length, 1)}
            msg = "%s: longitud total %s km." % (scope, _fmt(result["length_km"]))
        result["message"] = msg
        result["expression"] = expr
        return result

    # ------------------------------------------------------- campos y uniones
    @reg.tool("add_calculated_field",
              "Agrega a la capa un campo calculado (virtual: no modifica el archivo de origen y se puede "
              "deshacer). 'expression' es una fórmula QGIS (p. ej. \"POB\" / \"AREA_KM2\") o un atajo: area_km2, "
              "area_ha, area_m2, perimetro_km, longitud_km, longitud_m, x, y, lon, lat. El campo sirve luego para "
              "etiquetas, simbología graduada y estadísticas.",
              [Param("layer", "string", "nombre o id de la capa vectorial"),
               Param("name", "string", "nombre del campo nuevo, p. ej. AREA_KM2"),
               Param("expression", "string", "fórmula QGIS o atajo (area_km2, area_ha, longitud_km, lon, lat…)")],
              risk=RISK_EDIT,
              aliases={"field": "name", "field_name": "name", "new_field": "name", "formula": "expression",
                       "calc": "expression"})
    def add_calculated_field(layer, name, expression):
        lyr = qtools.resolve_layer(layer, vector=True)
        name = re.sub(r"[^\w]+", "_", str(name).strip()).strip("_")
        if not name:
            raise ToolError("Indica un nombre para el campo nuevo.")
        if any(normalize(n) == normalize(name) for n in lyr.fields().names()):
            raise ToolError("La capa '%s' ya tiene un campo '%s'. Usa otro nombre." % (lyr.name(), name))
        kind = _geom_kind(lyr)
        key = re.sub(r"[^a-z0-9]+", "_", normalize(expression)).strip("_")
        key = _SHORTCUT_ALIASES.get(key, key)
        if key == "longitud_km" and kind == "polygon":
            key = "perimetro_km"
        note = ""
        if key in _GEOM_SHORTCUTS:
            func, divisor, needs = _GEOM_SHORTCUTS[key]
            if needs != kind:
                raise ToolError("El atajo '%s' necesita una capa de %s y '%s' es de %s." % (
                    key, {"polygon": "polígonos", "line": "líneas"}[needs], lyr.name(),
                    {"polygon": "polígonos", "line": "líneas", "point": "puntos"}.get(kind, "otro tipo")))
            src = lyr.crs().authid()
            if func == "area":
                # Superficie: siempre en una proyección equivalente (igual área), sea cual sea el SRC de la capa.
                metric = "EPSG:6933"
                note = " Superficie medida en proyección equivalente (%s)." % metric
            elif lyr.crs().isGeographic() or src in ("EPSG:3857", "EPSG:900913"):
                metric = _metric_crs(lyr).authid() if lyr.crs().isGeographic() else _utm_for(lyr)
                note = " Como la capa está en %s, medí en %s." % (
                    "grados" if lyr.crs().isGeographic() else "Web Mercator (que deforma las distancias)", metric)
                ext = lyr.extent()
                if lyr.crs().isGeographic() and ext.width() > 12:
                    note += " La capa es muy extensa: la medida es aproximada."
            else:
                metric = src
            geom = "$geometry" if metric == src else "transform($geometry, '%s', '%s')" % (src, metric)
            formula = "round(%s(%s) / %g, 4)" % (func, geom, divisor) if divisor != 1.0 \
                else "round(%s(%s), 2)" % (func, geom)
        elif key in ("x", "y", "lon", "lat"):
            point = "centroid($geometry)" if kind != "point" else "$geometry"
            if key in ("lon", "lat") and lyr.crs().authid() != "EPSG:4326":
                point = "transform(%s, '%s', 'EPSG:4326')" % (point, lyr.crs().authid())
            formula = "round(%s(%s), 6)" % ("x" if key in ("x", "lon") else "y", point)
        else:
            formula = expression
        expr = QgsExpression(formula)
        if expr.hasParserError():
            raise ToolError("Fórmula inválida: %s. Los campos van entre comillas dobles (\"POB\") y los textos "
                            "entre comillas simples ('Primaria')." % expr.parserErrorString())
        missing = [c for c in expr.referencedColumns()
                   if c not in lyr.fields().names() and c != QgsFeatureRequest.ALL_ATTRIBUTES]
        if missing:
            raise ToolError("La fórmula usa campos inexistentes: %s. Campos: %s"
                            % (", ".join(missing), ", ".join(lyr.fields().names()[:40])))
        # Probar la fórmula en algunas entidades para deducir el tipo y detectar errores.
        ctx = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(lyr))
        sample, error = [], None
        for feat in lyr.getFeatures(QgsFeatureRequest().setLimit(25)):
            ctx.setFeature(feat)
            value = expr.evaluate(ctx)
            if expr.hasEvalError():
                error = expr.evalErrorString()
                break
            if not _is_null(value):
                sample.append(value)
        if error:
            raise ToolError("La fórmula falla al evaluarse: %s" % error)
        if sample and all(isinstance(v, bool) or isinstance(v, int) for v in sample):
            ftype = "int"
        elif sample and all(isinstance(v, (int, float)) for v in sample):
            ftype = "double"
        else:
            ftype = "string" if sample else "double"
        type_name = {"int": "integer", "double": "double", "string": "string"}[ftype]
        idx = lyr.addExpressionField(formula, QgsField(name, _variant(ftype), type_name))
        if idx < 0:
            raise ToolError("QGIS no pudo crear el campo '%s'." % name)

        def undo():
            i = lyr.fields().indexOf(name)
            if i >= 0:
                lyr.removeExpressionField(i)

        qtools._push_undo("campo '%s' de '%s'" % (name, lyr.name()), undo)
        example = " Ejemplo: %s." % _fmt(_plain(sample[0])) if sample else ""
        return {"message": "Agregué el campo calculado '%s' a '%s' (%s).%s%s" % (name, lyr.name(), formula, example,
                                                                               note),
                "field": name, "expression": formula}

    @reg.tool("join_table",
              "Une a una capa los atributos de otra capa o tabla (CSV, Excel…) mediante un campo en común (clave). "
              "La unión vive en el proyecto: no modifica archivos y se puede deshacer.",
              [Param("layer", "string", "capa que recibe los datos"),
               Param("table", "string", "capa o tabla con los datos a unir (cargada, o la ruta de un CSV/Excel)"),
               Param("layer_field", "string", "campo clave en la capa (vacío = lo busco por los valores)",
                     required=False),
               Param("table_field", "string", "campo clave en la tabla (por defecto el mismo nombre)",
                     required=False),
               Param("fields", "array", "campos de la tabla a traer (por defecto todos)", required=False),
               Param("prefix", "string", "prefijo de los campos unidos", required=False)],
              risk=RISK_EDIT,
              aliases={"join_layer": "table", "other_layer": "table", "field": "layer_field",
                       "target_field": "layer_field", "join_field": "table_field", "key": "layer_field"})
    def join_table(layer, table, layer_field=None, table_field=None, fields=None, prefix=None):
        from qgis.core import QgsVectorLayerJoinInfo
        lyr = qtools.resolve_layer(layer, vector=True)
        tpath = os.path.expanduser(str(table).strip().strip('"').strip("'"))
        if os.path.splitext(tpath)[1].lower() in (".csv", ".txt", ".xlsx", ".xls", ".ods", ".dbf") \
                and os.path.exists(tpath):
            tbl = _load_table(tpath)     # la tabla se carga sola desde el archivo
        else:
            tbl = qtools.resolve_layer(table, vector=True)
        if not layer_field:
            layer_field, guess = _guess_keys(lyr, tbl, table_field)
            table_field = table_field or guess
        if lyr.id() == tbl.id():
            raise ToolError("La capa y la tabla son la misma ('%s')." % lyr.name())
        if not lyr.isSpatial() and tbl.isSpatial():
            # Vienen al revés (error típico): los datos de la tabla se unen A la capa con geometría.
            lyr, tbl = tbl, lyr
            if table_field:
                layer_field, table_field = table_field, layer_field
        layer_field = qtools._field(lyr, layer_field)
        table_field = qtools._field(tbl, table_field or layer_field)
        left = {str(v).strip() for v in lyr.uniqueValues(lyr.fields().indexOf(layer_field), 100000) if not _is_null(v)}
        right = {str(v).strip() for v in tbl.uniqueValues(tbl.fields().indexOf(table_field), 100000)
                 if not _is_null(v)}
        matched = len(left & right)
        fix_note, fix_undo = "", None
        if not matched:
            # Caso típico (claves INEGI): '01' en la capa y 1 en la tabla, o al revés. Se une con una clave
            # de texto virtual rellenada con ceros, sin tocar los datos.
            strip = lambda v: v.lstrip("0") or "0"  # noqa: E731
            if {strip(v) for v in left} & {strip(v) for v in right}:
                lens_left, lens_right = {len(v) for v in left}, {len(v) for v in right}
                if len(lens_left) == 1 and max(lens_right) <= max(lens_left):
                    fixed, width, source, src_field = tbl, max(lens_left), "tabla", table_field
                elif len(lens_right) == 1 and max(lens_left) <= max(lens_right):
                    fixed, width, source, src_field = lyr, max(lens_right), "capa", layer_field
                else:
                    fixed = None
                if fixed is not None:
                    key_name = "%s_txt" % src_field
                    n = 2
                    while fixed.fields().indexOf(key_name) >= 0:
                        key_name, n = "%s_txt%d" % (src_field, n), n + 1
                    formula = "lpad(to_string(%s), %d, '0')" % (QgsExpression.quotedColumnRef(src_field), width)
                    fixed.addExpressionField(formula, QgsField(key_name, _variant("string"), "string"))

                    def fix_undo(fixed=fixed, key_name=key_name):
                        i = fixed.fields().indexOf(key_name)
                        if i >= 0:
                            fixed.removeExpressionField(i)

                    if fixed is tbl:
                        table_field = key_name
                        right = {v.zfill(width) for v in right}
                    else:
                        layer_field = key_name
                        left = {v.zfill(width) for v in left}
                    matched = len(left & right)
                    fix_note = (" Las claves diferían en los ceros a la izquierda: usé el campo virtual '%s' (texto de "
                                "%d dígitos) en la %s." % (key_name, width, source))
        if not matched:
            raise ToolError("Ningún valor de '%s'.%s coincide con '%s'.%s (p. ej. %s vs %s). Revisa las claves: "
                            "pueden diferir en ceros a la izquierda o en el tipo."
                            % (lyr.name(), layer_field, tbl.name(), table_field,
                               ", ".join(sorted(left)[:3]) or "—", ", ".join(sorted(right)[:3]) or "—"))
        info = QgsVectorLayerJoinInfo()
        info.setJoinLayer(tbl)
        info.setJoinFieldName(table_field)
        info.setTargetFieldName(layer_field)
        info.setUsingMemoryCache(True)
        info.setPrefix(prefix if prefix is not None else "")
        if fields:
            info.setJoinFieldNamesSubset([qtools._field(tbl, f) for f in fields])
        before = set(lyr.fields().names())
        if not lyr.addJoin(info):
            if fix_undo:
                fix_undo()
            raise ToolError("QGIS no pudo crear la unión.")
        added = [n for n in lyr.fields().names() if n not in before]
        tid = tbl.id()

        def undo():
            lyr.removeJoin(tid)
            if fix_undo:
                fix_undo()

        qtools._push_undo("unión de '%s' con '%s'" % (lyr.name(), tbl.name()), undo)
        return {"message": "Uní '%s' a '%s' por %s = %s: %d de %d claves coinciden. Campos nuevos: %s.%s"
                           % (tbl.name(), lyr.name(), layer_field, table_field, matched, len(left),
                              ", ".join(added[:15]) or "ninguno", fix_note),
                "matched": matched, "keys": len(left), "fields": added}

    def _load_table(path):
        name = os.path.splitext(os.path.basename(path))[0]
        same = [l for l in project().mapLayersByName(name) if isinstance(l, QgsVectorLayer)]
        if same:
            return same[0]
        if path.lower().endswith((".csv", ".txt")):
            from qgis.PyQt.QtCore import QUrl
            import csv
            delim, text_cols = ",", set()
            try:
                with open(path, encoding="utf-8-sig", errors="replace") as fh:
                    lines = [fh.readline() for _ in range(200)]
                delim = max((",", ";", "\t", "|"), key=lines[0].count)
                rows = list(csv.reader([l for l in lines if l], delimiter=delim))
                for row in rows[1:]:       # claves con ceros a la izquierda («003») se quedan como texto
                    for col, value in zip(rows[0], row):
                        if len(value.strip()) > 1 and value.strip().isdigit() and value.strip().startswith("0"):
                            text_cols.add(col.strip())
            except (OSError, csv.Error, IndexError):
                pass
            uri = QUrl.fromLocalFile(path).toString() + "?type=csv&detectTypes=yes&geomType=none&delimiter=%s" % (
                "%5Ct" if delim == "\t" else delim)
            for col in sorted(text_cols):
                uri += "&field=%s:text" % col
            tbl = QgsVectorLayer(uri, name, "delimitedtext")
        else:
            tbl = QgsVectorLayer(path, name, "ogr")
        if not tbl.isValid():
            raise ToolError("QGIS no pudo leer la tabla '%s'." % path)
        project().addMapLayer(tbl)
        return tbl

    def _guess_keys(lyr, tbl, table_field=None):
        """El par de campos (capa, tabla) cuyos valores más coinciden (ignorando ceros a la izquierda)."""
        def vals(layer, name):
            idx = layer.fields().indexOf(name)
            return {(str(v).strip().lstrip("0") or "0") for v in layer.uniqueValues(idx, 5000) if not _is_null(v)}
        best, score = None, 0
        tnames = [qtools._field(tbl, table_field)] if table_field else tbl.fields().names()
        tv = {n: vals(tbl, n) for n in tnames}
        for ln in lyr.fields().names():
            lv = vals(lyr, ln)
            if not lv:
                continue
            for tn, t in tv.items():
                hit = len(lv & t)
                if hit > score:
                    best, score = (ln, tn), hit
        if best is None:
            raise ToolError("No encontré un campo en común entre '%s' y '%s'. Dime los campos clave." % (
                lyr.name(), tbl.name()))
        return best

    @reg.tool("add_csv_layer",
              "Carga un archivo de texto delimitado (CSV/TXT). Si tiene columnas de coordenadas (lon/lat, x/y…) "
              "lo carga como capa de PUNTOS; si no, como tabla (útil para join_table).",
              [Param("path", "string", "ruta del archivo .csv o .txt"),
               Param("x_field", "string", "columna de X/longitud (se detecta sola)", required=False),
               Param("y_field", "string", "columna de Y/latitud (se detecta sola)", required=False),
               Param("crs", "string", "SRC de las coordenadas", required=False, default="EPSG:4326"),
               Param("name", "string", "nombre de la capa", required=False)],
              risk=RISK_EDIT, aliases={"file": "path", "lon_field": "x_field", "lat_field": "y_field"})
    def add_csv_layer(path, x_field=None, y_field=None, crs="EPSG:4326", name=None):
        import csv
        from qgis.PyQt.QtCore import QUrl
        path = os.path.expanduser(str(path).strip().strip('"'))
        if not os.path.exists(path):
            raise ToolError("No existe el archivo '%s'." % path)
        header, delimiter = [], ","
        for encoding in ("utf-8-sig", "latin-1"):
            try:
                with open(path, encoding=encoding, newline="") as fh:
                    head = fh.read(8192)
                first = head.splitlines()[0] if head else ""
                delimiter = max((",", ";", "\t", "|"), key=first.count)
                header = next(csv.reader([first], delimiter=delimiter), [])
                break
            except (UnicodeDecodeError, IndexError):
                continue
        header = [h.strip() for h in header]
        # Columnas tipo clave ('01', '09015'): si QGIS las detecta como número pierden los ceros a la izquierda.
        text_cols = set()
        try:
            for row in list(csv.reader(head.splitlines()[1:200], delimiter=delimiter))[:-1] or []:
                for col, value in zip(header, row):
                    value = value.strip()
                    if len(value) > 1 and value.isdigit() and value.startswith("0"):
                        text_cols.add(col)
        except (csv.Error, NameError):
            pass

        def pick(given, hints):
            if given:
                for h in header:
                    if normalize(h) == normalize(given):
                        return h
                raise ToolError("El archivo no tiene la columna '%s'. Columnas: %s" % (given, ", ".join(header)))
            for hint in hints:
                for h in header:
                    if normalize(h) == hint:
                        return h
            return None

        x = pick(x_field, ("lon", "long", "longitud", "longitude", "lng", "x", "este", "coord_x", "x_coord",
                           "easting"))
        y = pick(y_field, ("lat", "latitud", "latitude", "y", "norte", "coord_y", "y_coord", "northing"))
        name = name or os.path.splitext(os.path.basename(path))[0]
        uri = QUrl.fromLocalFile(path).toString() + "?type=csv&detectTypes=yes&delimiter=%s" % (
            "%5Ct" if delimiter == "\t" else delimiter)
        for col in sorted(text_cols - {x, y}):
            uri += "&field=%s:text" % col
        if x and y:
            target_crs = QgsCoordinateReferenceSystem(crs or "EPSG:4326")
            if not target_crs.isValid():
                raise ToolError("SRC no válido: %s" % crs)
            uri += "&xField=%s&yField=%s&crs=%s&spatialIndex=yes" % (x, y, target_crs.authid())
        else:
            uri += "&geomType=none"
        lyr = QgsVectorLayer(uri, name, "delimitedtext")
        if not lyr.isValid():
            raise ToolError("QGIS no pudo leer '%s' como texto delimitado." % path)
        project().addMapLayer(lyr)
        lid = lyr.id()
        qtools._push_undo("capa '%s'" % name, lambda: project().removeMapLayer(lid))
        if x and y:
            return {"message": "Cargué '%s' como capa de puntos (%s registros; X=%s, Y=%s, %s)."
                               % (name, _fmt(lyr.featureCount()), x, y, crs or "EPSG:4326"), "layer_id": lid}
        return {"message": "Cargué '%s' como tabla sin geometría (%s registros). No encontré columnas de "
                           "coordenadas; columnas: %s." % (name, _fmt(lyr.featureCount()), ", ".join(header[:20])),
                "layer_id": lid}

    @reg.tool("open_attribute_table", "Abre la tabla de atributos de una capa (opcionalmente filtrada).",
              [Param("layer", "string", "capa vectorial"),
               Param("expression", "string", "filtro QGIS opcional", required=False)], risk=RISK_VIEW)
    def open_attribute_table(layer, expression=None):
        lyr = qtools.resolve_layer(layer, vector=True)
        if expression:
            qtools.build_expression(lyr, expression=expression)
        try:
            qtools.iface.showAttributeTable(lyr, expression or "")
        except TypeError:
            qtools.iface.showAttributeTable(lyr)
        return {"message": "Abrí la tabla de atributos de '%s' (%s entidades)." % (lyr.name(),
                                                                                _fmt(lyr.featureCount()))}

    # ------------------------------------------------------------- selección
    def _vector_layers(layer=None):
        if layer:
            return [qtools.resolve_layer(layer, vector=True)]
        return [l for l in project().mapLayers().values() if isinstance(l, QgsVectorLayer)]

    @reg.tool("clear_selection", "Quita la selección (deselecciona) de una capa o de todas.",
              [Param("layer", "string", "capa (por defecto todas)", required=False)], risk=RISK_VIEW)
    def clear_selection(layer=None):
        n = 0
        for lyr in _vector_layers(layer):
            n += lyr.selectedFeatureCount()
            lyr.removeSelection()
        return {"message": "Selección quitada (%d entidad(es) deseleccionadas)." % n, "cleared": n}

    @reg.tool("invert_selection", "Invierte la selección de una capa (selecciona las que no lo estaban).",
              [Param("layer", "string", "capa vectorial")], risk=RISK_VIEW)
    def invert_selection(layer):
        lyr = qtools.resolve_layer(layer, vector=True)
        lyr.invertSelection()
        return {"message": "Selección invertida en '%s': %d entidad(es) seleccionadas." % (
            lyr.name(), lyr.selectedFeatureCount()), "selected": lyr.selectedFeatureCount()}

    @reg.tool("zoom_to_selection", "Acerca el mapa a las entidades seleccionadas.",
              [Param("layer", "string", "capa (por defecto la que tenga selección)", required=False)],
              risk=RISK_VIEW)
    def zoom_to_selection(layer=None):
        layers = [l for l in _vector_layers(layer) if l.selectedFeatureCount()]
        if not layers:
            raise ToolError("No hay entidades seleccionadas%s." % (" en '%s'" % layer if layer else ""))
        lyr = layers[0]
        rect = lyr.boundingBoxOfSelected()
        qtools._canvas_extent_for(lyr, rect)
        return {"message": "Mapa centrado en %d entidad(es) seleccionadas de '%s'." % (lyr.selectedFeatureCount(),
                                                                                      lyr.name())}

    # ------------------------------------------------------------------ vista
    @reg.tool("zoom_full", "Muestra todo el mapa: zoom a la extensión completa de todas las capas.",
              risk=RISK_VIEW)
    def zoom_full():
        canvas = qtools.active_canvas()
        from ..core.glide import gliding
        with gliding(canvas):
            canvas.zoomToFullExtent()
            canvas.refresh()
        return {"message": "Mapa a extensión completa."}

    @reg.tool("zoom_to_coordinates",
              "Centra el mapa en unas coordenadas. Por defecto latitud/longitud en grados (EPSG:4326); con otro "
              "'crs', lat es Y y lon es X.",
              [Param("lat", "number", "latitud (o Y)"), Param("lon", "number", "longitud (o X)"),
               Param("crs", "string", "SRC de las coordenadas", required=False, default="EPSG:4326"),
               Param("scale", "number", "denominador de escala, p. ej. 25000", required=False)],
              risk=RISK_VIEW, aliases={"y": "lat", "x": "lon", "latitude": "lat", "longitude": "lon",
                                       "latitud": "lat", "longitud": "lon", "lng": "lon"})
    def zoom_to_coordinates(lat, lon, crs="EPSG:4326", scale=None):
        src = QgsCoordinateReferenceSystem(crs or "EPSG:4326")
        if not src.isValid():
            raise ToolError("SRC no válido: %s" % crs)
        lat, lon = float(lat), float(lon)
        note = ""
        if src.isGeographic():
            if abs(lat) > 90 and abs(lon) <= 90:
                lat, lon = lon, lat  # venían al revés
                note = " (interpreté el primer valor como longitud)"
            if abs(lat) > 90 or abs(lon) > 180:
                raise ToolError("Coordenadas fuera de rango para grados: lat %s, lon %s. Si están en metros indica "
                                "el SRC (p. ej. EPSG:32614)." % (lat, lon))
        canvas = qtools.active_canvas()
        dest = canvas.mapSettings().destinationCrs()
        try:
            point = QgsCoordinateTransform(src, dest, project()).transform(QgsPointXY(lon, lat))
        except Exception as exc:  # noqa: BLE001
            raise ToolError("No pude convertir las coordenadas a %s: %s" % (dest.authid(), exc))
        from ..core.glide import gliding
        with gliding(canvas):
            canvas.setCenter(point)
            if scale:
                canvas.zoomScale(float(scale))
            elif canvas.scale() > 100000:
                canvas.zoomScale(25000.0)
            canvas.refresh()
        try:
            from qgis.core import QgsGeometry
            canvas.flashGeometries([QgsGeometry.fromPointXY(point)], dest)
        except Exception:  # noqa: BLE001
            pass
        return {"message": "Mapa centrado en lat %.6f, lon %.6f%s, escala 1:%s." % (
            lat, lon, note, "{:,}".format(int(round(canvas.scale()))))}

    @reg.tool("export_map_image",
              "Guarda lo que se ve en el lienzo del mapa como imagen PNG (con archivo de georreferencia). Para "
              "mapas con título, leyenda y escala usa un layout.",
              [Param("path", "string", "ruta de salida (por defecto la carpeta del proyecto o Documentos)",
                     required=False)], risk=RISK_EDIT)
    def export_map_image(path=None):
        if path:
            path = os.path.expanduser(path)
            if not path.lower().endswith((".png", ".jpg", ".jpeg", ".tif")):
                path += ".png"
            if os.path.exists(path):
                raise ToolError("Ya existe '%s'. Indica otro nombre." % path)
            if not os.path.isdir(os.path.dirname(path) or "."):
                raise ToolError("No existe la carpeta '%s'." % os.path.dirname(path))
        else:
            path = _unique_path(_default_folder(), "mapa_owen", "png")
        qtools.active_canvas().saveAsImage(path)
        if not os.path.exists(path):
            raise ToolError("QGIS no pudo guardar la imagen en '%s'." % path)
        return {"message": "Guardé la vista del mapa en %s." % path, "path": path}

    # ----------------------------------------------------------------- capas
    @reg.tool("move_layer",
              "Cambia el orden de dibujo de una capa en el panel de capas: hasta arriba, hasta abajo (al fondo), o "
              "justo encima/debajo de otra capa.",
              [Param("layer", "string", "capa a mover"),
               Param("position", "string", "arriba (hasta arriba) | abajo (al fondo) | encima | debajo (de "
                                           "'reference')"),
               Param("reference", "string", "capa de referencia para encima/debajo", required=False)],
              risk=RISK_EDIT, aliases={"other_layer": "reference", "to": "position", "where": "position"})
    def move_layer(layer, position, reference=None):
        lyr = qtools.resolve_layer(layer)
        root = project().layerTreeRoot()
        node = root.findLayer(lyr.id())
        if node is None:
            raise ToolError("La capa '%s' no está en el árbol de capas." % lyr.name())
        old_parent = node.parent()
        old_index = old_parent.children().index(node)
        words = normalize(position)
        if reference and re.search(r"encima|sobre|arriba|antes|above|over", words):
            position = "encima"
        elif reference and re.search(r"debajo|abajo|bajo|detras|despues|below|under", words):
            position = "debajo"
        elif re.search(r"arriba|frente|top|primer|encima|sube|principio|tope", words):
            position = "arriba"
        elif re.search(r"abajo|fondo|bottom|ultim|final|debajo|baja|atras", words):
            position = "abajo"
        else:
            raise ToolError("No entiendo la posición '%s'. Usa: arriba, abajo, encima o debajo (con 'reference')."
                            % position)
        if position in ("encima", "debajo"):
            if not reference:
                raise ToolError("Indica la capa de referencia ('reference') para ponerla %s." % position)
            ref = qtools.resolve_layer(reference)
            if ref.id() == lyr.id():
                raise ToolError("La capa y la referencia son la misma.")
            ref_node = root.findLayer(ref.id())
            parent = ref_node.parent()
            index = parent.children().index(ref_node) + (1 if position == "debajo" else 0)
            where = "%s de '%s'" % (position, ref.name())
        else:
            parent = root
            index = 0 if position == "arriba" else len(root.children())
            where = "hasta arriba" if position == "arriba" else "hasta abajo (al fondo)"
        clone = node.clone()
        parent.insertChildNode(index, clone)
        old_parent.removeChildNode(node)
        lid = lyr.id()

        def undo():
            current = root.findLayer(lid)
            if current is None:
                return
            back = current.clone()
            old_parent.insertChildNode(min(old_index, len(old_parent.children())), back)
            current.parent().removeChildNode(current)

        qtools._push_undo("orden de la capa '%s'" % lyr.name(), undo)
        return {"message": "Moví la capa '%s' %s." % (lyr.name(), where)}

    @reg.tool("duplicate_layer", "Duplica una capa en el proyecto (misma fuente de datos, estilo independiente).",
              [Param("layer", "string", "capa a duplicar"),
               Param("new_name", "string", "nombre de la copia", required=False)], risk=RISK_EDIT,
              aliases={"name": "new_name"})
    def duplicate_layer(layer, new_name=None):
        lyr = qtools.resolve_layer(layer)
        copy = lyr.clone()
        copy.setName(new_name or "%s copia" % lyr.name())
        project().addMapLayer(copy)
        lid = copy.id()
        qtools._push_undo("capa '%s'" % copy.name(), lambda: project().removeMapLayer(lid))
        return {"message": "Dupliqué '%s' como '%s'." % (lyr.name(), copy.name()), "layer_id": lid}

    @reg.tool("set_layer_crs",
              "Asigna (define) el SRC de una capa cuando falta o está mal declarado. NO transforma las coordenadas: "
              "para convertirlas usa reproject_layer.",
              [Param("layer", "string", "capa"), Param("crs", "string", "SRC correcto, p. ej. EPSG:6372")],
              risk=RISK_EDIT)
    def set_layer_crs(layer, crs):
        lyr = qtools.resolve_layer(layer)
        target = QgsCoordinateReferenceSystem(crs)
        if not target.isValid():
            raise ToolError("SRC no válido: %s" % crs)
        prev = lyr.crs()
        lyr.setCrs(target)
        lyr.triggerRepaint()
        qtools._push_undo("SRC de la capa '%s'" % lyr.name(), lambda: (lyr.setCrs(prev), lyr.triggerRepaint()))
        return {"message": "SRC de '%s': %s (antes %s). Las coordenadas no se transformaron." % (
            lyr.name(), target.authid(), prev.authid() or "sin definir")}

    @reg.tool("show_feature_count", "Muestra u oculta el número de entidades junto al nombre de la capa en el panel "
                                    "de capas (y en la leyenda).",
              [Param("layer", "string", "capa vectorial (por defecto todas)", required=False),
               Param("show", "boolean", "mostrar (true) u ocultar (false)", required=False, default=True)],
              risk=RISK_VIEW, aliases={"visible": "show", "enabled": "show"})
    def show_feature_count(layer=None, show=True):
        root = project().layerTreeRoot()
        names = []
        for lyr in _vector_layers(layer):
            node = root.findLayer(lyr.id())
            if node is not None:
                node.setCustomProperty("showFeatureCount", 1 if show else 0)
                names.append(lyr.name())
        if not names:
            raise ToolError("No hay capas vectoriales en el panel de capas.")
        return {"message": "Conteo de entidades %s en: %s." % ("visible" if show else "oculto", ", ".join(names[:12]))}

    @reg.tool("save_project", "Guarda el proyecto de QGIS (o lo guarda con otro nombre si se indica una ruta).",
              [Param("path", "string", "ruta .qgz para «guardar como» (vacío = guardar el actual)", required=False)],
              risk=RISK_EDIT)
    def save_project(path=None):
        proj = project()
        if path:
            path = os.path.expanduser(path)
            if not path.lower().endswith((".qgz", ".qgs")):
                path += ".qgz"
            same = os.path.normcase(os.path.abspath(path)) == os.path.normcase(os.path.abspath(proj.fileName() or ""))
            if os.path.exists(path) and not same:
                raise ToolError("Ya existe '%s'. Indica otro nombre." % path)
            if not os.path.isdir(os.path.dirname(path) or "."):
                raise ToolError("No existe la carpeta '%s'." % os.path.dirname(path))
            ok = proj.write(path)
        else:
            if not proj.fileName():
                raise ToolError("El proyecto todavía no tiene archivo. Dime dónde guardarlo, p. ej. "
                                "C:/proyectos/mi_mapa.qgz.")
            ok = proj.write()
        if not ok:
            raise ToolError("No se pudo guardar el proyecto: %s" % (proj.error() or "error desconocido"))
        from ..core import maps
        found = {l.id(): l for l in proj.mapLayers().values()}
        for x in maps.items():               # también las de los demás mapas
            found.update({l.id(): l for l in maps.layers_of(x["id"])})
        temp = [l.name() for l in found.values() if l.providerType() == "memory"]
        warn = (" Ojo: %d capa(s) temporales no se guardan con el proyecto (%s); guárdalas con export_layer."
                % (len(temp), ", ".join(temp[:5]))) if temp else ""
        return {"message": "Proyecto guardado en %s.%s" % (proj.fileName(), warn), "path": proj.fileName()}

    return reg
