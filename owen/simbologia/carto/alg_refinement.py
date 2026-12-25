"""Algoritmos del grupo Refinamiento cartográfico."""

from qgis.core import (
    QgsCoordinateTransform,
    QgsExpression,
    QgsExpressionContext,
    QgsExpressionContextUtils,
    QgsGeometry,
    QgsPointXY,
    QgsProcessing,
    QgsProcessingException,
    QgsProcessingLayerPostProcessorInterface,
    QgsProcessingParameterExpression,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterField,
    QgsProcessingParameterNumber,
    QgsProcessingParameterString,
    QgsProcessingParameterVectorLayer,
    QgsProject,
    QgsWkbTypes,
)

from ..compat import is_null
from . import disperse, overpass
from .alg_base import PAGE_UNITS, UNITS, Algorithm, features_with_geometry, make_fields, write
from .angle import ARITHMETIC, GEOGRAPHIC, GRAPHIC, main_angle
from .footprint import POINTS, Footprints, to_map_units
from .geometry import Index
from ..i18n import tr

WINGS = [(overpass.ANGLED, tr("En ángulo entre las dos líneas")), (overpass.PARALLEL, tr("Paralelos a la línea inferior")),
         (overpass.NONE, tr("Sin aletones"))]


class _Bridge(Algorithm):
    GROUP, GROUP_ID = tr("Refinamiento cartográfico"), "refinamiento"
    USES_SYMBOLS = True
    #: A cuál de las dos capas se le aplica la expresión.
    FILTERED = ""

    def initAlgorithm(self, _config=None):  # noqa: N802
        kinds = [QgsProcessing.TypeVectorLine]
        self.add(QgsProcessingParameterVectorLayer("ABOVE", tr("Líneas superiores"), kinds))
        self.add(QgsProcessingParameterVectorLayer("BELOW", tr("Líneas inferiores (se ocultan en el cruce)"), kinds))
        which = tr("superiores") if self.FILTERED == "ABOVE" else tr("inferiores")
        self.add(QgsProcessingParameterExpression("EXPRESSION", tr("Usar solo las líneas {which} que cumplan").format(which=which), "",
                                                  self.FILTERED, True),
                 help_text=tr("Obligatoria si las dos capas son la misma: las líneas que la cumplen son las {which} y las demás son "
                              "las otras.").format(which=which))
        self.add_scale()
        self.add_number("ALONG", tr("Margen a lo largo de la línea superior"), 2.0)
        self.add_number("ACROSS", tr("Margen a los lados de la línea superior"), 1.0)
        self.add_options("MARGIN_UNITS", tr("Unidades de márgenes y aletones"), UNITS)
        self.add_options("WING_TYPE", tr("Aletones del parapeto"), WINGS)
        self.add_number("WING_LENGTH", tr("Largo de los aletones"), 1.0)
        self.add(QgsProcessingParameterField("KEY", tr("Campo clave de las líneas inferiores"), None, "BELOW", optional=True),
                 help_text=tr("Se guarda en la tabla de relación para que la máscara oculte solo a la línea que pasa "
                           "por debajo. Sin campo se guarda el identificador interno, que el panel no puede usar."))
        self.add_calculation_crs()
        self.add_sink("OUTPUT", tr("Máscaras"), QgsProcessing.TypeVectorPolygon)
        self.add_sink("RELATION", tr("Tabla de relación"), QgsProcessing.TypeVector)
        self.add_sink("DECORATION", tr("Parapetos"), QgsProcessing.TypeVectorLine, optional=True)

    def _matching(self, layer, text):
        """Identificadores de las entidades que cumplen la expresión."""
        expression = QgsExpression(text)
        context = QgsExpressionContext(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
        if expression.hasParserError() or not expression.prepare(context):
            raise ValueError(tr("Expresión inválida: {v}").format(v=expression.parserErrorString() or expression.evalErrorString()))
        found = set()
        for feature in layer.getFeatures():
            context.setFeature(feature)
            value = expression.evaluate(context)
            if expression.hasEvalError():
                raise ValueError(tr("Error al evaluar la expresión: {evalErrorString}").format(evalErrorString=expression.evalErrorString()))
            if not is_null(value) and value:
                found.add(feature.id())
        return found

    def run_tool(self, parameters, context, feedback):
        layers = {name: self.layer(parameters, name, context) for name in ("ABOVE", "BELOW")}
        text = self.parameterAsExpression(parameters, "EXPRESSION", context).strip()
        same = layers["ABOVE"].id() == layers["BELOW"].id()
        if same and not text:
            raise ValueError(tr("Las dos capas son la misma: escribe una expresión que separe las líneas superiores "
                             "de las inferiores (ArcGIS intenta adivinarlo; aquí no)."))
        chosen = self._matching(layers[self.FILTERED], text) if text else None
        crs = self.calculation_crs(parameters, context, layers["BELOW"])
        project = context.project() or QgsProject.instance()
        scale = self.parameterAsDouble(parameters, "SCALE", context)
        unit = self.option(parameters, "MARGIN_UNITS", UNITS, context)
        along, across, wing_length = (to_map_units(self.parameterAsDouble(parameters, name, context), unit, scale, crs)
                                      for name in ("ALONG", "ACROSS", "WING_LENGTH"))
        wing = self.option(parameters, "WING_TYPE", WINGS, context)
        key = self.parameterAsString(parameters, "KEY", context)

        def lines(name):
            layer, result = layers[name], []
            with Footprints(layer, scale, crs, project) as symbols:
                for feature in features_with_geometry(layer, feedback):
                    if chosen is not None and (name == self.FILTERED or same):
                        if (feature.id() in chosen) != (name == self.FILTERED):
                            continue
                    projected = symbols.project(feature)
                    half = symbols.half_width(projected)
                    if half is not None:
                        result.append((feature, projected.geometry(), half))
            return result

        above, below = lines("ABOVE"), lines("BELOW")
        out_crs = layers["BELOW"].crs()
        back = QgsCoordinateTransform(crs, out_crs, project)
        ids = (("mascara_id", "Int"), ("FID_superior", "Int"), ("FID_inferior", "Int"))
        masks, output = self.sink(parameters, "OUTPUT", context, make_fields(*ids), QgsWkbTypes.Polygon, out_crs)
        relation, relation_output = self.sink(
            parameters, "RELATION", context, make_fields(("mascara_id", "Int"), ("clave_inferior", "String")),
            QgsWkbTypes.NoGeometry, out_crs)
        parapets, parapets_output = self.sink(parameters, "DECORATION", context, make_fields(*ids),
                                              QgsWkbTypes.LineString, out_crs, optional=True)
        index, count = Index([geometry for _f, geometry, _h in below]), 0
        for number, (first, upper, upper_half) in enumerate(above):
            if feedback.isCanceled():
                break
            feedback.setProgress(100.0 * number / len(above))
            for position in index.near(upper):
                second, lower, lower_half = below[position]
                for point in overpass.crossings(upper, lower):
                    mask, edges = overpass.bridge(upper, lower, point, upper_half, lower_half, along, across,
                                                  wing, wing_length)
                    if mask is None:
                        continue
                    count += 1
                    attributes = [count, first.id(), second.id()]
                    mask.transform(back)
                    write(masks, mask, attributes)
                    write(relation, None, [count, str(second[key] if key else second.id())])
                    for edge in edges if parapets is not None else []:
                        edge.transform(back)
                        write(parapets, edge, attributes)
        feedback.pushInfo(tr("{count} cruces.").format(count=count) if count else
                          tr("No hay cruces: las líneas deben cruzarse, no solo tocarse en un extremo."))
        result = {"OUTPUT": output, "RELATION": relation_output}
        if parapets is not None:
            result["DECORATION"] = parapets_output
        return result


_BRIDGE_HELP = (
    tr("\n\nCrea la máscara, una tabla que relaciona cada máscara con la línea inferior y, si se quiere, los parapetos. "
    "Los anchos salen de la simbología de las capas a la escala de referencia. Las líneas que solo se tocan en un "
    "extremo no cuentan como cruce.\n\nPara usarla: en la línea inferior, panel Simbología avanzada → pestaña Dibujo → "
    "Enmascaramiento por entidad con tabla intermedia (clave_inferior y mascara_id). Dibuja los parapetos como "
    "cualquier capa de líneas."))


class CreateOverpass(_Bridge):
    ID, TITLE, FILTERED = "crear_puente", tr("Crear puente"), "ABOVE"
    TAGS = ("create overpass", "puente", tr("paso elevado"), "parapeto")
    HELP = tr("Dibuja un puente donde una línea pasa por encima de otra. Equivale a Create Overpass.") + _BRIDGE_HELP


class CreateUnderpass(_Bridge):
    ID, TITLE, FILTERED = "crear_tunel", tr("Crear túnel o paso inferior"), "BELOW"
    TAGS = ("create underpass", tr("túnel"), tr("paso inferior"), "parapeto")
    HELP = (tr("Igual que Crear puente, pero la expresión elige las líneas inferiores. Equivale a Create Underpass.")
            + _BRIDGE_HELP)


class _CopyRenderer(QgsProcessingLayerPostProcessorInterface):
    """Da a la capa resultante la simbología de la original."""

    #: QGIS no conserva la referencia al objeto de Python.
    alive = []

    def __init__(self, renderer):
        super().__init__()
        self.renderer = renderer

    def postProcessLayer(self, layer, _context, _feedback):  # noqa: N802
        layer.setRenderer(self.renderer.clone())
        layer.triggerRepaint()


PATTERNS = [
    (disperse.EXPANDED, tr("Expandido")), (disperse.RANDOM, tr("Aleatorio")), (disperse.SQUARES, tr("Cuadrados concéntricos")),
    (disperse.RINGS, tr("Anillos concéntricos")), (disperse.SQUARE, tr("Cuadrado")), (disperse.RING, tr("Anillo")),
    (disperse.CROSS, tr("Cruz")), (disperse.X_CROSS, tr("Cruz en X")), (disperse.COLUMN, tr("Columna")), (disperse.ROW, tr("Fila")),
]


class DisperseMarkers(Algorithm):
    ID, TITLE = "dispersar_marcadores", tr("Dispersar marcadores")
    GROUP, GROUP_ID = _Bridge.GROUP, _Bridge.GROUP_ID
    USES_SYMBOLS = True
    TAGS = ("disperse markers", "separar", tr("puntos encimados"))
    HELP = (tr("Separa los símbolos de punto que se enciman o están más cerca que la separación mínima a la escala de "
            "referencia. Equivale a Disperse Markers.\n\nArcGIS mueve los puntos de la capa original; aquí se crea "
            "una capa nueva con la misma simbología. Al separar un grupo puede encimarse con otro."))

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add(QgsProcessingParameterVectorLayer("INPUT", tr("Capa de puntos"), [QgsProcessing.TypeVectorPoint]))
        self.add_scale()
        self.add_number("SPACING", tr("Separación mínima"), 1.0)
        self.add_options("SPACING_UNITS", tr("Unidades de la separación"), PAGE_UNITS)
        self.add_options("PATTERN", tr("Patrón de dispersión"), PATTERNS)
        self.add(QgsProcessingParameterNumber("SEED", tr("Semilla del patrón aleatorio"), defaultValue=1), advanced=True)
        self.add_calculation_crs()
        self.add_sink("OUTPUT", tr("Puntos dispersados"), QgsProcessing.TypeVectorPoint)

    def run_tool(self, parameters, context, feedback):
        layer = self.layer(parameters, "INPUT", context)
        if QgsWkbTypes.isMultiType(layer.wkbType()):
            features = features_with_geometry(layer, feedback)
            if any(f.geometry().constGet().numGeometries() > 1 for f in features):
                raise ValueError(tr("La capa tiene multipuntos: conviértela antes a partes sencillas."))
        crs = self.calculation_crs(parameters, context, layer)
        project = context.project() or QgsProject.instance()
        scale = self.parameterAsDouble(parameters, "SCALE", context)
        spacing = to_map_units(self.parameterAsDouble(parameters, "SPACING", context),
                               self.option(parameters, "SPACING_UNITS", PAGE_UNITS, context), scale, crs)
        pattern = self.option(parameters, "PATTERN", PATTERNS, context)
        seed = self.parameterAsInt(parameters, "SEED", context)
        back = QgsCoordinateTransform(crs, layer.crs(), project)
        features, boxes, drawn = list(layer.getFeatures()), [], []
        with Footprints(layer, scale, crs, project) as symbols:
            for number, feature in enumerate(features):
                if feedback.isCanceled():
                    return {}
                projected = symbols.project(feature)
                if projected is None:
                    continue
                projected.setGeometry(QgsGeometry(projected.geometry().vertexAt(0).clone()))
                box = symbols.envelope(projected)
                if box is not None:
                    point = projected.geometry().asPoint()
                    boxes.append((point.x() + box[2], point.y() + box[3], box[0], box[1]))
                    drawn.append((number, box[2], box[3]))
        moved = {}
        groups = disperse.group_boxes(boxes, spacing)
        for group in groups:
            if feedback.isCanceled():
                return {}
            places = disperse.disperse([boxes[i][:2] for i in group], [boxes[i][2:] for i in group],
                                       spacing, pattern, seed)
            for i, (x, y) in zip(group, places):
                number, dx, dy = drawn[i]
                geometry = QgsGeometry.fromPointXY(QgsPointXY(x - dx, y - dy))
                geometry.transform(back)
                moved[number] = geometry
        sink, output = self.sink(parameters, "OUTPUT", context, layer.fields(), QgsWkbTypes.Point, layer.crs())
        for number, feature in enumerate(features):
            geometry = moved.get(number)
            if geometry is None and feature.hasGeometry():
                geometry = QgsGeometry.fromPointXY(QgsPointXY(feature.geometry().vertexAt(0)))
            write(sink, geometry, feature.attributes())
        feedback.pushInfo(tr("{groups} grupos separados ({moved} puntos).").format(groups=len(groups), moved=len(moved)))
        if context.willLoadLayerOnCompletion(output):
            copier = _CopyRenderer(layer.renderer().clone())
            _CopyRenderer.alive[:] = _CopyRenderer.alive[-9:] + [copier]
            context.layerToLoadOnCompletionDetails(output).setPostProcessor(copier)
        return {"OUTPUT": output}


METHODS = [(GEOGRAPHIC, tr("Geográfico (a favor del reloj, 0 al norte)")),
           (ARITHMETIC, tr("Aritmético (contra el reloj, 0 al este)")),
           (GRAPHIC, tr("Gráfico (contra el reloj, 0 al norte)"))]


class PolygonMainAngle(Algorithm):
    ID, TITLE = "angulo_principal_poligono", tr("Calcular ángulo principal de polígono")
    GROUP, GROUP_ID = _Bridge.GROUP, _Bridge.GROUP_ID
    TAGS = ("calculate polygon main angle", tr("ángulo"), tr("orientación"), "edificios", tr("rotación"))
    HELP = (tr("Calcula el ángulo dominante de cada polígono (perpendicular a su mayor conjunto de lados con orientación "
            "parecida), para girar símbolos o achurados según un campo. Equivale a Calculate Polygon Main Angle; está "
            "pensado para polígonos de lados rectos, como edificios.\n\nEl geográfico va de −90 a 90, el aritmético de 0 a 180 y el gráfico de −90 a 90, como en ArcGIS Pro. Para la rotación "
            "de símbolos en QGIS usa el método geográfico. Se crea una capa nueva en vez de modificar la original."))

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add(QgsProcessingParameterFeatureSource("INPUT", tr("Polígonos"), [QgsProcessing.TypeVectorPolygon]))
        self.add(QgsProcessingParameterString("FIELD", tr("Campo del ángulo"), "angulo"),
                 help_text=tr("Si ya existe en la capa, se actualiza; debe ser numérico."))
        self.add_options("METHOD", tr("Método de rotación"), METHODS, 2)
        self.add_sink("OUTPUT", tr("Polígonos con ángulo"), QgsProcessing.TypeVectorPolygon)

    def run_tool(self, parameters, context, feedback):
        source = self.source(parameters, "INPUT", context)
        name = self.parameterAsString(parameters, "FIELD", context).strip()
        if not name:
            raise QgsProcessingException(tr("Escribe el nombre del campo del ángulo."))
        method = self.option(parameters, "METHOD", METHODS, context)
        fields = source.fields()
        position = fields.lookupField(name)
        if position < 0:
            fields = make_fields((name, "Double"), base=fields)
            position = fields.count() - 1
        elif not fields.at(position).isNumeric():
            raise QgsProcessingException(tr("El campo «{name}» no es numérico.").format(name=name))
        sink, output = self.sink(parameters, "OUTPUT", context, fields, source.wkbType(), source.sourceCrs())
        for feature in source.getFeatures():
            if feedback.isCanceled():
                break
            attributes = feature.attributes()
            attributes += [None] * (fields.count() - len(attributes))
            attributes[position] = main_angle(feature.geometry(), method) if feature.hasGeometry() else None
            write(sink, feature.geometry() if feature.hasGeometry() else None, attributes)
        return {"OUTPUT": output}
