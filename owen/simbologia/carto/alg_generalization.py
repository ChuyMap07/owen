"""Algoritmos del grupo Generalización."""

from qgis.core import (
    QgsCoordinateTransform,
    QgsGeometry,
    QgsProcessing,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterDistance,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterMultipleLayers,
    QgsWkbTypes,
)

from ..compat import LINE, is_null
from . import centerline
from .aggregate import aggregate_points, aggregate_polygons
from .alg_base import Algorithm, features_with_geometry, make_fields, write
from .generalize import bends, bezier, douglas_peucker, paek, visvalingam, weighted_area
from .geometry import Groups, Index, line_parts, polygon_parts
from .topology import FLAG, NO_CHECK, RESOLVE, generalize
from ..i18n import tr

ERRORS = [(NO_CHECK, tr("No revisar")), (FLAG, tr("Marcar")), (RESOLVE, tr("Corregir"))]


class _Generalization(Algorithm):
    GROUP, GROUP_ID = tr("Generalización"), "generalizacion"

    def add_input(self, label, kinds):
        self.add(QgsProcessingParameterFeatureSource("INPUT", label, kinds))

    def add_distance(self, name, label, default=None, optional=False, **more):
        self.add(QgsProcessingParameterDistance(name, label, default, "INPUT", optional, 0.0), **more)

    def add_barriers(self):
        self.add(QgsProcessingParameterMultipleLayers("BARRIERS", tr("Capas de barrera"),
                                                       QgsProcessing.TypeVectorAnyGeometry, None, True))

    def barriers(self, parameters, context, crs):
        found = []
        for layer in self.parameterAsLayerList(parameters, "BARRIERS", context) or []:
            transform = QgsCoordinateTransform(layer.crs(), crs, context.transformContext())
            for feature in layer.getFeatures():
                if feature.hasGeometry() and not feature.geometry().isEmpty():
                    geometry = QgsGeometry(feature.geometry())
                    geometry.transform(transform)
                    found.append(geometry)
        return found

    def positive(self, parameters, name, context):
        value = self.parameterAsDouble(parameters, name, context)
        if value <= 0:
            raise ValueError(tr("«{description}» debe ser mayor que cero.").format(description=self.parameterDefinition(name).description()))
        return value


class _LineOrPolygon(_Generalization):
    """Simplificar y suavizar comparten todo menos el algoritmo."""

    def add_common(self):
        self.add_options("ERRORS", tr("Errores topológicos"), ERRORS,
                         help_text=tr("Cruces consigo misma, con otras entidades o con las barreras que no había antes. "
                                   "Corregir baja la tolerancia solo donde hace falta."))
        self.add_barriers()
        self.add_sink("OUTPUT", tr("Resultado"))

    def generalize(self, parameters, context, feedback, function, tolerance, tolerance_fields):
        source = self.source(parameters, "INPUT", context)
        self.warn_degrees(source.sourceCrs(), feedback)
        handling = self.option(parameters, "ERRORS", ERRORS, context)
        barriers = self.barriers(parameters, context, source.sourceCrs())
        if barriers and handling == NO_CHECK:
            feedback.pushWarning(tr("Las capas de barrera solo se usan al marcar o corregir errores."))
        if QgsWkbTypes.hasZ(source.wkbType()) or QgsWkbTypes.hasM(source.wkbType()):
            feedback.pushWarning(tr("El resultado no conserva los valores Z y M."))
        features = features_with_geometry(source, feedback)
        geometries = []
        for feature in features:
            geometry = QgsGeometry(feature.geometry())
            geometry.convertToStraightSegment()
            geometries.append(geometry)
        flag = [(self.FLAG_FIELD, "Int")] if handling != NO_CHECK else []
        names = [("tol_min", "Double"), ("tol_max", "Double")] if tolerance_fields else []
        fields = make_fields(("FID_origen", "Int"), *names, *flag, base=source.fields())
        line = QgsWkbTypes.geometryType(source.wkbType()) == LINE
        sink, output = self.sink(parameters, "OUTPUT", context, fields,
                                 QgsWkbTypes.MultiLineString if line else QgsWkbTypes.MultiPolygon, source.sourceCrs())
        results = generalize(geometries, function, tolerance, handling, barriers, feedback)
        before = after = wrong = 0
        for feature, original, (geometry, low, high, error) in zip(features, geometries, results):
            extra = [feature.id()] + ([low, high] if tolerance_fields else []) + ([int(error)] if flag else [])
            write(sink, geometry, feature.attributes() + extra)
            before += original.constGet().nCoordinates()
            after += geometry.constGet().nCoordinates()
            wrong += error
        feedback.pushInfo(tr("Vértices: {before} → {after}.").format(before=before, after=after))
        if wrong:
            feedback.pushWarning(tr("{wrong} entidades tienen errores topológicos (campo {FLAG_FIELD} = 1).").format(wrong=wrong, FLAG_FIELD=self.FLAG_FIELD))
        return {"OUTPUT": output}


SIMPLIFY = [
    (douglas_peucker, tr("Conservar puntos críticos (Douglas-Peucker)")),
    (bends, tr("Conservar curvas críticas (Wang-Müller, aproximado)")),
    (weighted_area, tr("Conservar áreas efectivas ponderadas (Zhou-Jones, aproximado)")),
    (visvalingam, tr("Conservar áreas efectivas (Visvalingam-Whyatt)")),
]
LINES_AND_POLYGONS = [QgsProcessing.TypeVectorLine, QgsProcessing.TypeVectorPolygon]


class Simplify(_LineOrPolygon):
    ID, TITLE, FLAG_FIELD = "simplificar", tr("Simplificar líneas o polígonos"), "error_simplificar"
    TAGS = ("simplify line", "simplify polygon", "generalizar", tr("vértices"))
    HELP = (tr("Quita vértices sin perder la forma. Equivale a Simplify Line y Simplify Polygon.\n\nA diferencia de "
            "«Simplificar» de QGIS, los bordes compartidos entre polígonos vecinos siguen coincidiendo, y puede "
            "marcar o corregir errores topológicos.\n\nLa tolerancia es una distancia en Douglas-Peucker, el diámetro "
            "de la curva en Wang-Müller y el lado de un área (tolerancia al cuadrado) en los otros dos. Zhou-Jones y "
            "Wang-Müller siguen la idea publicada, no el código de Esri: los vértices pueden diferir.\n\nNinguna "
            "entidad desaparece: lo que se colapsaría se simplifica menos (tol_min y tol_max dicen cuánto)."))

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add_input(tr("Líneas o polígonos"), LINES_AND_POLYGONS)
        self.add_options("ALGORITHM", tr("Algoritmo"), SIMPLIFY)
        self.add_distance("TOLERANCE", tr("Tolerancia"), 10.0)
        self.add_common()

    def run_tool(self, parameters, context, feedback):
        tolerance = self.positive(parameters, "TOLERANCE", context)
        function = self.option(parameters, "ALGORITHM", SIMPLIFY, context)
        return self.generalize(parameters, context, feedback, function, tolerance, True)


PAEK, BEZIER = "paek", "bezier"
SMOOTH = [(PAEK, tr("Aproximación polinómica con núcleo exponencial (PAEK)")), (BEZIER, tr("Interpolación de Bézier"))]


class Smooth(_LineOrPolygon):
    ID, TITLE, FLAG_FIELD = "suavizar", tr("Suavizar líneas o polígonos"), "error_suavizar"
    TAGS = ("smooth line", "smooth polygon", "paek", "bezier", "curvas")
    HELP = (tr("Suaviza las esquinas. Equivale a Smooth Line y Smooth Polygon.\n\nPAEK no pasa por los vértices originales "
            "y suaviza más cuanto mayor es la tolerancia (largo de la ventana). Bézier pasa por todos los vértices y "
            "no usa tolerancia; como QGIS no guarda curvas de Bézier, salen en segmentos cortos.\n\nLos bordes "
            "compartidos entre polígonos vecinos siguen coincidiendo."))

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add_input(tr("Líneas o polígonos"), LINES_AND_POLYGONS)
        self.add_options("ALGORITHM", tr("Algoritmo"), SMOOTH)
        self.add_distance("TOLERANCE", tr("Tolerancia (solo PAEK)"), 100.0, optional=True)
        self.add_common()

    def run_tool(self, parameters, context, feedback):
        if self.option(parameters, "ALGORITHM", SMOOTH, context) == PAEK:
            return self.generalize(parameters, context, feedback, paek,
                                   self.positive(parameters, "TOLERANCE", context), False)
        # En Bézier lo que se reduce al corregir errores es la fuerza de la curva: 1 = completa.
        return self.generalize(parameters, context, feedback, bezier, 1.0, False)


class AggregatePolygons(_Generalization):
    ID, TITLE = "agregar_poligonos", tr("Agregar polígonos")
    TAGS = ("aggregate polygons", "unir", "edificios", "generalizar")
    HELP = (tr("Une los polígonos que están a la distancia indicada o menos, rellenando el espacio entre ellos. Equivale a "
            "Aggregate Polygons.\n\nLas partes de una misma entidad no se unen entre sí. La tabla relaciona cada "
            "polígono nuevo con los de origen."))

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add_input(tr("Polígonos"), [QgsProcessing.TypeVectorPolygon])
        self.add_distance("DISTANCE", tr("Distancia de agregación"), 10.0)
        self.add_number("MIN_AREA", tr("Área mínima (unidades de la capa al cuadrado)"), 0.0)
        self.add_number("MIN_HOLE", tr("Tamaño mínimo de hueco (unidades de la capa al cuadrado)"), 0.0)
        self.add(QgsProcessingParameterBoolean("ORTHOGONAL", tr("Conservar forma ortogonal (edificios)"), False))
        self.add(QgsProcessingParameterField("FIELD", tr("Unir solo si coincide el campo"), None, "INPUT", optional=True))
        self.add_barriers()
        self.add_sink("OUTPUT", tr("Polígonos agregados"), QgsProcessing.TypeVectorPolygon)
        self.add_sink("TABLE", tr("Tabla de origen"), QgsProcessing.TypeVector, optional=True, by_default=False)

    def run_tool(self, parameters, context, feedback):
        source = self.source(parameters, "INPUT", context)
        crs = source.sourceCrs()
        self.warn_degrees(crs, feedback)
        distance = self.positive(parameters, "DISTANCE", context)
        min_area = self.parameterAsDouble(parameters, "MIN_AREA", context)
        min_hole = self.parameterAsDouble(parameters, "MIN_HOLE", context)
        orthogonal = self.parameterAsBool(parameters, "ORTHOGONAL", context)
        name = self.parameterAsString(parameters, "FIELD", context)
        barriers = self.barriers(parameters, context, crs)
        fields = make_fields(("id_salida", "Int"))
        if name:
            fields.append(source.fields().at(source.fields().lookupField(name)))
        sink, output = self.sink(parameters, "OUTPUT", context, fields, QgsWkbTypes.Polygon, crs)
        table, table_output = self.sink(parameters, "TABLE", context, _table_fields(), QgsWkbTypes.NoGeometry, crs, True)
        groups = {}
        for feature in features_with_geometry(source, feedback):
            value = feature[name] if name else None
            groups.setdefault(None if is_null(value) else value, []).append(feature)
        count = 0
        for number, (value, features) in enumerate(groups.items()):
            if feedback.isCanceled():
                break
            feedback.setProgress(100.0 * number / len(groups))
            geometries = [feature.geometry() for feature in features]
            for polygon, sources in aggregate_polygons(geometries, distance, orthogonal, barriers, min_area, min_hole):
                count += 1
                write(sink, polygon, [count] + ([value] if name else []))
                for position in sources if table is not None else []:
                    write(table, None, [count, features[position].id()])
        return _outputs(output, table, table_output)


def _table_fields():
    return make_fields(("id_salida", "Int"), ("FID_origen", "Int"))


def _outputs(output, table, table_output):
    return {"OUTPUT": output, "TABLE": table_output} if table is not None else {"OUTPUT": output}


class AggregatePoints(_Generalization):
    ID, TITLE = "agregar_puntos", tr("Agregar puntos en polígonos")
    TAGS = ("aggregate points", "agrupar", tr("cúmulos"))
    HELP = (tr("Crea polígonos alrededor de los grupos de tres o más puntos que están a la distancia indicada o menos. "
            "Equivale a Aggregate Points. Puede haber huecos y polígonos que se tocan en un vértice."))

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add_input(tr("Puntos"), [QgsProcessing.TypeVectorPoint])
        self.add_distance("DISTANCE", tr("Distancia de agregación"), 100.0)
        self.add_sink("OUTPUT", tr("Polígonos"), QgsProcessing.TypeVectorPolygon)
        self.add_sink("TABLE", tr("Tabla de origen"), QgsProcessing.TypeVector, optional=True, by_default=False)

    def run_tool(self, parameters, context, feedback):
        source = self.source(parameters, "INPUT", context)
        crs = source.sourceCrs()
        self.warn_degrees(crs, feedback)
        distance = self.positive(parameters, "DISTANCE", context)
        points, owners = [], []
        for feature in features_with_geometry(source, feedback):
            for vertex in feature.geometry().vertices():
                points.append((vertex.x(), vertex.y()))
                owners.append(feature.id())
        sink, output = self.sink(parameters, "OUTPUT", context, make_fields(("id_salida", "Int"), ("puntos", "Int")),
                                 QgsWkbTypes.MultiPolygon, crs)
        table, table_output = self.sink(parameters, "TABLE", context, _table_fields(), QgsWkbTypes.NoGeometry, crs, True)
        for number, (polygon, members) in enumerate(aggregate_points(points, distance), 1):
            polygon.convertToMultiType()
            write(sink, polygon, [number, len(members)])
            for owner in sorted({owners[i] for i in members}) if table is not None else []:
                write(table, None, [number, owner])
        return _outputs(output, table, table_output)


class CollapseHydroPolygon(_Generalization):
    ID, TITLE = "colapsar_poligono_agua", tr("Colapsar polígonos de agua a línea central")
    TAGS = ("collapse hydro polygon", tr("río"), tr("línea central"), "eje", "centerline")
    HELP = (tr("Convierte ríos y canales dibujados como polígono en su línea central. Equivale a Collapse Hydro Polygon.\n\n"
            "Con un ancho de colapso mayor que cero solo se colapsan los tramos más angostos; los anchos se conservan en "
            "la capa de polígonos (y la línea lleva colapsado = 0). Los huecos (islas) dividen la línea en ramales.\n\n"
            "No se afila la punta del polígono donde empieza la línea (Taper Length de ArcGIS)."))

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add_input(tr("Polígonos de agua"), [QgsProcessing.TypeVectorPolygon])
        self.add(QgsProcessingParameterBoolean("MERGE", tr("Unir antes los polígonos contiguos"), True))
        self.add(QgsProcessingParameterFeatureSource("CONNECTING", tr("Líneas de agua que se conectan"),
                                                     [QgsProcessing.TypeVectorLine], None, True))
        self.add_distance("WIDTH", tr("Ancho de colapso (0 = todo)"), 0.0, True)
        self.add_number("WIDTH_TOLERANCE", tr("Tolerancia del ancho (%)"), 20.0, advanced=True)
        self.add_distance("MIN_LENGTH", tr("Largo mínimo de un polígono que se conserva"), 0.0, True, advanced=True)
        self.add_sink("OUTPUT", tr("Líneas centrales"), QgsProcessing.TypeVectorLine)
        self.add_sink("POLYGONS", tr("Polígonos sin colapsar"), QgsProcessing.TypeVectorPolygon, True, False)

    def run_tool(self, parameters, context, feedback):
        source = self.source(parameters, "INPUT", context)
        crs = source.sourceCrs()
        self.warn_degrees(crs, feedback)
        width = self.parameterAsDouble(parameters, "WIDTH", context)
        percent = self.parameterAsDouble(parameters, "WIDTH_TOLERANCE", context)
        if percent >= 100:
            raise ValueError(tr("La tolerancia del ancho debe ser menor que 100 %."))
        min_length = self.parameterAsDouble(parameters, "MIN_LENGTH", context)
        ends = self._line_ends(parameters, context, crs)
        polygons = [(part, feature.id()) for feature in features_with_geometry(source, feedback)
                    for part in polygon_parts(feature.geometry())]
        if self.parameterAsBool(parameters, "MERGE", context):
            polygons = _merge_adjacent(polygons)
        fields = make_fields(("colapsado", "Int"), ("FID_origen", "Int"), ("ancho_min", "Double"),
                             ("ancho_max", "Double"), ("ancho_prom", "Double"))
        sink, output = self.sink(parameters, "OUTPUT", context, fields, QgsWkbTypes.LineString, crs)
        keep, keep_output = self.sink(parameters, "POLYGONS", context, make_fields(("FID_origen", "Int")),
                                      QgsWkbTypes.Polygon, crs, True)
        if width > 0 and keep is None:
            feedback.pushWarning(tr("Con ancho de colapso conviene pedir también la capa de polígonos sin colapsar."))
        index = Index([QgsGeometry.fromPointXY(point) for point in ends])
        lost = 0
        for number, (polygon, owner) in enumerate(polygons):
            if feedback.isCanceled():
                break
            feedback.setProgress(100.0 * number / len(polygons))
            close = polygon.length() * 1e-6
            edge = centerline.boundary(polygon)
            touching = {(ends[i].x(), ends[i].y()) for i in index.near(polygon, close)
                        if edge.distance(QgsGeometry.fromPointXY(ends[i])) <= close}
            lines, kept = centerline.collapse_polygon(polygon, sorted(touching), width, percent, min_length)
            if not lines:
                lost += 1
            spacing = polygon.area() / polygon.length()
            for line, collapsed in lines:
                write(sink, line, [int(collapsed), owner, *centerline.widths(line, polygon, spacing)])
            for part in kept if keep is not None else []:
                write(keep, part, [owner])
        if lost:
            feedback.pushWarning(tr("No se obtuvo línea central de {lost} polígonos (demasiado simples o pequeños).").format(lost=lost))
        return {"OUTPUT": output, "POLYGONS": keep_output} if keep is not None else {"OUTPUT": output}

    def _line_ends(self, parameters, context, crs):
        source = self.parameterAsSource(parameters, "CONNECTING", context)
        if source is None:
            return []
        transform, ends = QgsCoordinateTransform(source.sourceCrs(), crs, context.transformContext()), []
        for feature in source.getFeatures():
            for part in line_parts(feature.geometry()):
                part.transform(transform)
                points = part.asPolyline()
                ends += [points[0], points[-1]]
        return ends


def _merge_adjacent(polygons):
    """Une los que comparten borde; el origen es el del polígono más grande de cada grupo."""
    index, groups = Index([part for part, _owner in polygons]), Groups(len(polygons))
    for first, (part, _owner) in enumerate(polygons):
        for second in index.near(part):
            if second > first and part.intersects(polygons[second][0]):
                groups.join(first, second)
    merged = []
    for group in groups.all():
        if len(group) == 1:
            merged.append(polygons[group[0]])
            continue
        owner = polygons[max(group, key=lambda i: polygons[i][0].area())][1]
        union = QgsGeometry.unaryUnion([polygons[i][0] for i in group])
        merged += [(part, owner) for part in polygon_parts(union)]
    return merged


class CollapseDualLines(_Generalization):
    ID, TITLE = "colapsar_lineas_dobles", tr("Colapsar líneas dobles a línea central")
    TAGS = ("collapse dual lines to centerline", "calles", "guarniciones", "eje", tr("línea central"))
    HELP = (tr("Obtiene el eje de calles dibujadas con dos líneas casi paralelas. Equivale a Collapse Dual Lines To "
            "Centerline.\n\ntipo = 1: línea central. tipo = 2: tramos de entrada que no encontraron pareja en el "
            "intervalo de anchos (FID 0). El tipo 3 de ArcGIS (origen dudoso en cruces) no se distingue.\n\nNo es para "
            "autopistas con enlaces ni vías múltiples."))

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add_input(tr("Líneas dobles"), [QgsProcessing.TypeVectorLine])
        self.add_distance("MAX_WIDTH", tr("Ancho máximo"), 20.0)
        self.add_distance("MIN_WIDTH", tr("Ancho mínimo"), 0.0, True)
        self.add_sink("OUTPUT", tr("Líneas centrales"), QgsProcessing.TypeVectorLine)

    def run_tool(self, parameters, context, feedback):
        source = self.source(parameters, "INPUT", context)
        self.warn_degrees(source.sourceCrs(), feedback)
        lines, owners = [], []
        for feature in features_with_geometry(source, feedback):
            for part in line_parts(feature.geometry()):
                lines.append(part)
                owners.append(feature.id())
        centers, alone = centerline.dual_centerlines(
            lines, self.positive(parameters, "MAX_WIDTH", context),
            self.parameterAsDouble(parameters, "MIN_WIDTH", context))
        fields = make_fields(("tipo", "Int"), ("FID_izquierda", "Int"), ("FID_derecha", "Int"))
        sink, output = self.sink(parameters, "OUTPUT", context, fields, QgsWkbTypes.LineString, source.sourceCrs())
        for line, left, right in centers:
            write(sink, line, [1, owners[left], owners[right]])
        for line, _number in alone:
            write(sink, line, [2, 0, 0])
        return {"OUTPUT": output}
