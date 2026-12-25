"""Detectar conflictos gráficos: dónde se enciman los símbolos de dos capas a una escala de referencia.

Se compara la huella del símbolo dibujado (no la geometría), como «Detect Graphic Conflict» de ArcGIS Pro.
"""

from qgis.core import QgsFeature, QgsGeometry, QgsPointXY, QgsProject, QgsSpatialIndex, QgsWkbTypes

from ..compat import geometry_kind
from .footprint import POINTS, Footprints, to_map_units
from ..i18n import tr

UNSUPPORTED = {
    "heatmapRenderer": tr("mapa de calor"),
    "pointCluster": "agrupamiento",
    "pointDisplacement": tr("desplazamiento de puntos"),
    "nullSymbol": tr("sin símbolos"),
    "invertedPolygonRenderer": tr("polígonos invertidos"),
}


class ConflictError(ValueError):
    pass


def footprints(layer, crs, scale, project):
    """``[(id, geometría del terreno, huella)]`` en el sistema ``crs``."""
    kind = geometry_kind(layer)
    if kind is None or layer.renderer() is None:
        raise ConflictError(tr("La capa «{name}» no tiene geometría con símbolos.").format(name=layer.name()))
    if layer.renderer().type() in UNSUPPORTED:
        raise ConflictError(tr("La capa «{name}» usa {v}, que no se puede evaluar.").format(name=layer.name(), v=UNSUPPORTED[layer.renderer().type()]))
    if layer.hasScaleBasedVisibility() and not layer.isInScaleRange(scale):
        raise ConflictError(tr("La capa «{name}» no se ve a la escala 1:{scale:g}.").format(name=layer.name(), scale=scale))
    result = []
    with Footprints(layer, scale, crs, project) as shapes:
        for source in layer.getFeatures():
            feature = shapes.project(source)
            shape = shapes.shape(feature) if feature is not None else None
            if shape is not None and not shape.isEmpty():
                result.append((source.id(), QgsGeometry(feature.geometry()), shape))
    return result


def _ends(geometry):
    lines = geometry.asMultiPolyline() if geometry.isMultipart() else [geometry.asPolyline()]
    return [QgsPointXY(p) for line in lines if len(line) > 1 for p in (line[0], line[-1])]


def _joints(first, second, tolerance):
    """Puntos donde se unen dos líneas: un extremo de una que toca a la otra."""
    return ([p for p in _ends(first) if second.distance(QgsGeometry.fromPointXY(p)) <= tolerance]
            + [p for p in _ends(second) if first.distance(QgsGeometry.fromPointXY(p)) <= tolerance])


def detect(layer, other, crs, scale, distance=0.0, allowance=1.0, project=None, feedback=None):
    """Conflictos ``[(id, id de la otra, polígono)]``.

    ``distance``: separación mínima entre símbolos, en unidades del mapa (0 = solo si se enciman). ``allowance``:
    radio, en unidades del mapa, alrededor de la unión de dos líneas de la misma capa donde encimarse es normal.
    """
    if distance < 0 or allowance < 0:
        raise ConflictError(tr("Las distancias no pueden ser negativas."))
    tiny = to_map_units(1e-3, POINTS, scale, crs)
    project = project or QgsProject.instance()
    same = layer.id() == other.id()
    grow = distance / 2

    def grown(items):
        return [(i, g, f.buffer(grow, 8) if grow > 0 else f) for i, g, f in items]

    first = grown(footprints(layer, crs, scale, project))
    second = first if same else grown(footprints(other, crs, scale, project))
    index = QgsSpatialIndex()
    for position, (_, _, footprint) in enumerate(second):
        item = QgsFeature(position)
        item.setGeometry(footprint)
        index.addFeature(item)
    conflicts = []
    lines = same and geometry_kind(layer) == "line"
    for position, (fid, geometry, footprint) in enumerate(first):
        if feedback is not None:
            if feedback.isCanceled():
                break
            feedback.setProgress(100 * position / len(first))
        engine = QgsGeometry.createGeometryEngine(footprint.constGet())
        engine.prepareGeometry()
        for candidate in sorted(index.intersects(footprint.boundingBox())):
            if same and candidate <= position:
                continue
            other_id, other_geometry, other_footprint = second[candidate]
            if not engine.intersects(other_footprint.constGet()):
                continue
            overlap = footprint.intersection(other_footprint)
            if lines and allowance > 0:
                for joint in _joints(geometry, other_geometry, tiny):
                    overlap = overlap.difference(QgsGeometry.fromPointXY(joint).buffer(allowance, 16))
            overlap.convertGeometryCollectionToSubclass(QgsWkbTypes.PolygonGeometry)
            if overlap.isEmpty() or overlap.area() <= tiny ** 2:
                continue  # solo se tocan
            overlap.convertToMultiType()
            conflicts.append((fid, other_id, overlap))
    return conflicts
