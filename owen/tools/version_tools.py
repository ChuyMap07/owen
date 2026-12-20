"""Compara versiones locales sin exponer atributos en la respuesta del modelo."""
import os

from ..core import version_diff as diff
from ..core.result_review import _local
from .registry import Param, RISK_READ, ToolError

LAYERS = "Elige dos capas o tablas locales distintas, sin filtros y sin nombres ambiguos."
FIELDS = "Elige una clave y otro campo con los mismos nombres y tipos en ambas versiones."
SPATIAL = "Usa dos tablas o dos capas del mismo tipo de geometría y SRC válido e idéntico."
READ = "No se pudo leer la versión completa. Revisa las fuentes y vuelve a comparar."


def supported(layer):
    from qgis.core import QgsVectorLayer
    if not isinstance(layer, QgsVectorLayer) or not layer.isValid() or layer.subsetString():
        return False
    if _local(layer):
        return True
    path = layer.source().split("|", 1)[0]
    return (layer.providerType() == "ogr" and path.lower().endswith((".csv", ".xlsx", ".xls", ".ods", ".dbf"))
            and not path.lower().startswith(("/vsi", "//", "\\\\")) and "://" not in path and os.path.isfile(path))


def resolve(project, ref):
    layer = project.mapLayer(ref)
    candidates = [layer] if layer is not None else project.mapLayersByName(ref)
    if len(candidates) != 1 or not supported(candidates[0]):
        raise ToolError(LAYERS)
    return candidates[0]


def columns(layer):
    """Excluye campos unidos y calculados que podrían consultar otra fuente."""
    from qgis.core import Qgis, QgsFields
    origin = Qgis.FieldOrigin.Provider if hasattr(Qgis, "FieldOrigin") else QgsFields.OriginProvider
    fields = layer.fields()
    return {f.name(): f.type() for i, f in enumerate(fields) if fields.fieldOrigin(i) == origin}


def _rows(layer, key, field):
    from qgis.core import QgsFeatureRequest, NULL
    from qgis.PyQt.QtCore import QDate, QDateTime, QTime, Qt
    count = layer.featureCount()
    if count > diff.MAX_ROWS:
        raise ToolError(diff.LIMIT)
    if count < 0:
        raise ToolError(READ)
    k, v = (layer.fields().indexOf(name) for name in (key, field))
    req = QgsFeatureRequest().setSubsetOfAttributes([k, v]).setLimit(diff.MAX_ROWS + 1)
    seen = 0
    iterator = layer.getFeatures(req)
    try:
        for feature in iterator:
            seen += 1
            code, value = feature[k], feature[v]
            if code is None or code == NULL:
                raise ToolError(diff.BAD_KEY)
            if value is None or value == NULL:
                value = None
            elif isinstance(value, (QDate, QDateTime, QTime)):
                if not value.isValid():
                    raise ToolError(diff.BAD_VALUE)
                value = value.toString(getattr(Qt, "DateFormat", Qt).ISODateWithMs)
            geom = feature.geometry()
            yield code, value, b"" if geom.isNull() or geom.isEmpty() else bytes(geom.asWkb())
    finally:
        iterator.close()
    if count != seen:
        raise ToolError(READ)


def inspect_versions(project, before, after, key, field):
    a, b = resolve(project, before), resolve(project, after)
    if a.id() == b.id():
        raise ToolError(LAYERS)
    if (a.isSpatial() != b.isSpatial() or a.isSpatial() and
            (not a.crs().isValid() or a.crs() != b.crs() or a.wkbType() != b.wkbType())):
        raise ToolError(SPATIAL)
    left, right = columns(a), columns(b)
    if key == field or any(k not in left or left[k] != right.get(k) for k in (key, field)):
        raise ToolError(FIELDS)
    try:
        old, new = [diff.index(_rows(layer, key, field)) for layer in (a, b)]
    except ToolError:
        raise
    except Exception:
        raise ToolError(READ) from None
    changes = diff.compare(old, new)
    return diff.summary(changes, len(old), a.isSpatial()), changes


def register(qtools):
    params = [Param("before", "string", "capa o tabla anterior"),
              Param("after", "string", "capa o tabla nueva"),
              Param("key", "string", "campo de clave única común"),
              Param("field", "string", "otro campo común a comparar")]

    @qtools.registry.tool("compare_versions", "Cuenta altas, bajas y cambios por clave en dos versiones locales. "
                         "Compara un atributo y, en capas espaciales, la geometría exacta.", params, risk=RISK_READ)
    def compare_versions(before, after, key, field):
        return inspect_versions(qtools.project, before, after, key, field)[0]
