"""Algoritmos del grupo Máscaras."""

from qgis.core import (
    QgsApplication,
    QgsCoordinateTransform,
    QgsGeometry,
    QgsPointXY,
    QgsProcessing,
    QgsProcessingException,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterExtent,
    QgsProcessingParameterVectorLayer,
    QgsProcessingUtils,
    QgsProject,
    QgsWkbTypes,
)

from .alg_base import (
    KINDS,
    NO_FID,
    ONLY_FID,
    TRANSFER,
    UNITS,
    Algorithm,
    features_with_geometry,
    make_fields,
    simplify_tolerance,
    write,
)
from .footprint import POINTS, Footprints, to_map_units
from .geometry import Index, as_multi, polygon_parts
from .masks import grow, intersection_masks, mask_shape, usable_kind

HOW_TO = ("\n\nPara usarlas: panel Simbología avanzada → pestaña Dibujo → Enmascaramiento, y elige la capa "
          "resultante como capa de máscaras.")


class _MaskAlgorithm(Algorithm):
    GROUP, GROUP_ID = "Máscaras", "mascaras"
    USES_SYMBOLS = True

    def add_mask_options(self, kinds=KINDS, default_kind=1):
        self.add_scale()
        self.add_number("MARGIN", "Margen", 1.0)
        self.add_options("MARGIN_UNITS", "Unidades del margen", UNITS)
        self.add_options("KIND", "Tipo de máscara", kinds, default_kind)

    def read_mask_options(self, parameters, context, crs, kinds=KINDS):
        scale = self.parameterAsDouble(parameters, "SCALE", context)
        margin = to_map_units(self.parameterAsDouble(parameters, "MARGIN", context),
                              self.option(parameters, "MARGIN_UNITS", UNITS, context), scale, crs)
        return scale, margin, self.option(parameters, "KIND", kinds, context)


class FeatureOutlineMasks(_MaskAlgorithm):
    ID, TITLE = "mascaras_contorno_entidades", "Máscaras de contorno de entidades"
    TAGS = ("feature outline masks", "máscara", "contorno", "símbolo")
    HELP = ("Crea un polígono de máscara alrededor de cada entidad tal como se dibuja, con su símbolo a la escala "
            "de referencia. Equivale a Feature Outline Masks.\n\nEl rectángulo, la envolvente convexa y la exacta "
            "simplificada solo se aplican a puntos; en líneas y polígonos la máscara siempre es exacta, como en "
            "ArcGIS Pro. Los guiones se toman como línea continua." + HOW_TO)

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add(QgsProcessingParameterVectorLayer("INPUT", "Capa simbolizada", [QgsProcessing.TypeVectorAnyGeometry]))
        self.add_mask_options()
        self.add_options("ATTRIBUTES", "Atributos que se copian", TRANSFER)
        self.add(QgsProcessingParameterBoolean("KEEP_SMALL", "Conservar máscaras muy pequeñas", False),
                 help_text="Si no, se descartan las que miden menos de 1 punto de ancho y de alto.")
        self.add_calculation_crs()
        self.add_sink("OUTPUT", "Máscaras", QgsProcessing.TypeVectorPolygon)

    def run_tool(self, parameters, context, feedback):
        layer = self.layer(parameters, "INPUT", context)
        crs = self.calculation_crs(parameters, context, layer)
        scale, margin, kind = self.read_mask_options(parameters, context, crs)
        kind = usable_kind(kind, layer)
        transfer = self.option(parameters, "ATTRIBUTES", TRANSFER, context)
        keep_small = self.parameterAsBool(parameters, "KEEP_SMALL", context)
        base = None if transfer == ONLY_FID else layer.fields()
        fields = make_fields(*([] if transfer == NO_FID else [("FID_origen", "Int")]), base=base)
        sink, output = self.sink(parameters, "OUTPUT", context, fields, QgsWkbTypes.MultiPolygon, layer.crs())
        back = QgsCoordinateTransform(crs, layer.crs(), context.project() or QgsProject.instance())
        smallest, tolerance = to_map_units(1.0, POINTS, scale, crs), simplify_tolerance(scale, crs)
        features = features_with_geometry(layer, feedback)
        undrawn = small = 0
        with Footprints(layer, scale, crs, context.project() or QgsProject.instance()) as symbols:
            for number, original in enumerate(features):
                if feedback.isCanceled():
                    break
                feedback.setProgress(100.0 * number / len(features))
                shape = symbols.shape(symbols.project(original))
                if shape is None:
                    undrawn += 1
                    continue
                mask = mask_shape(grow(shape, margin), kind, tolerance)
                box = mask.boundingBox()
                if not keep_small and box.width() < smallest and box.height() < smallest:
                    small += 1
                    continue
                mask = as_multi(polygon_parts(mask))
                mask.transform(back)
                attributes = [] if transfer == ONLY_FID else original.attributes()
                write(sink, mask, attributes + ([] if transfer == NO_FID else [original.id()]))
        if undrawn:
            feedback.pushInfo(f"{undrawn} entidades no se dibujan con la simbología actual: no tienen máscara.")
        if small:
            feedback.pushInfo(f"Se descartaron {small} máscaras de menos de 1 punto.")
        return {"OUTPUT": output}


class IntersectingLayersMasks(_MaskAlgorithm):
    ID, TITLE = "mascaras_interseccion_capas", "Máscaras de intersección de capas"
    TAGS = ("intersecting layers masks", "máscara", "intersección")
    HELP = ("Crea una máscara en cada lugar donde los símbolos de una capa se enciman con los de otra. Equivale a "
            "Intersecting Layers Masks.\n\nLa capa que enmascara se ve completa; la enmascarada se oculta bajo las "
            "máscaras. FID_mascara y FID_enmascarada identifican a las dos entidades." + HOW_TO)

    def initAlgorithm(self, _config=None):  # noqa: N802
        kinds = [QgsProcessing.TypeVectorAnyGeometry]
        self.add(QgsProcessingParameterVectorLayer("MASKING", "Capa que enmascara (se ve completa)", kinds))
        self.add(QgsProcessingParameterVectorLayer("MASKED", "Capa enmascarada (se oculta)", kinds))
        self.add_mask_options()
        self.add_options("ATTRIBUTES", "Atributos que se copian", TRANSFER)
        self.add_calculation_crs()
        self.add_sink("OUTPUT", "Máscaras", QgsProcessing.TypeVectorPolygon)

    def run_tool(self, parameters, context, feedback):
        masking = self.layer(parameters, "MASKING", context)
        masked = self.layer(parameters, "MASKED", context)
        if masking.id() == masked.id():
            raise QgsProcessingException("Elige dos capas distintas.")
        crs = self.calculation_crs(parameters, context, masked)
        scale, margin, kind = self.read_mask_options(parameters, context, crs)
        kind = usable_kind(kind, masking, masked)
        transfer = self.option(parameters, "ATTRIBUTES", TRANSFER, context)
        ids = [] if transfer == NO_FID else [("FID_mascara", "Int"), ("FID_enmascarada", "Int")]
        fields = make_fields(*ids)
        if transfer != ONLY_FID:
            for layer in (masking, masked):
                for field in layer.fields():
                    # Los nombres repetidos llevan un número, como al unir capas.
                    name, number = field.name(), 1
                    while fields.lookupField(name) >= 0:
                        name, number = f"{field.name()}_{number}", number + 1
                    field.setName(name)
                    fields.append(field)
        sink, output = self.sink(parameters, "OUTPUT", context, fields, QgsWkbTypes.Polygon, masked.crs())
        project = context.project() or QgsProject.instance()
        back = QgsCoordinateTransform(crs, masked.crs(), project)
        tolerance = simplify_tolerance(scale, crs)

        def shapes(layer):
            found = []
            with Footprints(layer, scale, crs, project) as symbols:
                for feature in features_with_geometry(layer, feedback):
                    if feedback.isCanceled():
                        break
                    shape = symbols.shape(symbols.project(feature))
                    if shape is not None:
                        found.append((feature, shape))
            return found

        top, bottom = shapes(masking), shapes(masked)
        index = Index([shape for _feature, shape in bottom])
        for number, (first, shape) in enumerate(top):
            if feedback.isCanceled():
                break
            feedback.setProgress(100.0 * number / len(top))
            for position in index.near(shape):
                second, other = bottom[position]
                for mask in intersection_masks(shape, other, margin, kind, tolerance):
                    attributes = [] if transfer == NO_FID else [first.id(), second.id()]
                    if transfer != ONLY_FID:
                        attributes += first.attributes() + second.attributes()
                    for part in polygon_parts(mask):
                        part.transform(back)
                        write(sink, part, attributes)
        return {"OUTPUT": output}


class LabelMasks(_MaskAlgorithm):
    ID, TITLE = "mascaras_etiquetas", "Máscaras de contorno de etiquetas"
    TAGS = ("feature outline masks", "annotation", "anotación", "etiquetas", "máscara", "curvas de nivel")
    HELP = ("Crea una máscara alrededor de cada etiqueta visible a la escala de referencia, por ejemplo para cortar "
            "las curvas de nivel bajo sus cotas. ArcGIS lo hace con capas de anotación; aquí se usan las etiquetas, "
            "colocadas con «Extraer etiquetas» de QGIS.\n\nSi después cambian el etiquetado, la escala o la extensión, "
            "hay que volver a crear las máscaras: QGIS puede mover las etiquetas." + HOW_TO)

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add(QgsProcessingParameterVectorLayer("INPUT", "Capa con etiquetas", [QgsProcessing.TypeVectorAnyGeometry]))
        self.add(QgsProcessingParameterExtent("EXTENT", "Extensión del mapa"))
        self.add_scale()
        self.add_number("MARGIN", "Margen", 1.0)
        self.add_options("MARGIN_UNITS", "Unidades del margen", UNITS)
        self.add(QgsProcessingParameterBoolean("UNPLACED", "Incluir las etiquetas sin colocar", False))
        self.add_sink("OUTPUT", "Máscaras de etiquetas", QgsProcessing.TypeVectorPolygon)

    def run_tool(self, parameters, context, feedback):
        layer = self.layer(parameters, "INPUT", context)
        project = context.project()
        if project is None or project.mapLayer(layer.id()) is None:
            raise QgsProcessingException("La capa con etiquetas debe estar en el proyecto.")
        if not layer.labelsEnabled():
            raise QgsProcessingException(f"La capa «{layer.name()}» no tiene las etiquetas encendidas.")
        if sum(1 for other in project.mapLayers().values() if other.name() == layer.name()) > 1:
            raise QgsProcessingException(f"Hay más de una capa llamada «{layer.name()}» y las etiquetas no se podrían "
                                         "distinguir: cambia el nombre de una.")
        algorithm = QgsApplication.processingRegistry().createAlgorithmById("native:extractlabels")
        if algorithm is None:
            raise QgsProcessingException("No está disponible «Extraer etiquetas» de QGIS (native:extractlabels).")
        scale = self.parameterAsDouble(parameters, "SCALE", context)
        margin_unit = self.option(parameters, "MARGIN_UNITS", UNITS, context)
        extent = self.parameterAsExtent(parameters, "EXTENT", context, project.crs())
        box = (f"{extent.xMinimum()},{extent.xMaximum()},{extent.yMinimum()},{extent.yMaximum()} "
               f"[{project.crs().authid()}]")
        results, ok = algorithm.run(
            {"EXTENT": box, "SCALE": scale, "OUTPUT": "memory:",
             "INCLUDE_UNPLACED": self.parameterAsBool(parameters, "UNPLACED", context)}, context, feedback)
        labels = QgsProcessingUtils.mapLayerFromString(results["OUTPUT"], context) if ok else None
        if labels is None:
            raise QgsProcessingException("QGIS no pudo extraer las etiquetas.")
        margin = to_map_units(self.parameterAsDouble(parameters, "MARGIN", context), margin_unit, scale, labels.crs())
        fields = make_fields(("FID_origen", "Int"), ("texto", "String"))
        sink, output = self.sink(parameters, "OUTPUT", context, fields, QgsWkbTypes.Polygon, labels.crs())
        count = 0
        for label in labels.getFeatures():
            if label["Layer"] != layer.name():
                continue
            corner = label.geometry().asPoint()
            write(sink, label_box(corner.x(), corner.y(), label["LabelWidth"], label["LabelHeight"],
                                  label["LabelRotation"], margin), [label["FeatureID"], label["LabelText"]])
            count += 1
        feedback.pushInfo(f"{count} etiquetas enmascaradas.")
        return {"OUTPUT": output}


def label_box(x, y, width, height, rotation, margin):
    """Rectángulo de una etiqueta con esquina inferior izquierda en (x, y), girado a favor del reloj."""
    points = [QgsPointXY(x + dx, y + dy) for dx, dy in (
        (-margin, -margin), (width + margin, -margin), (width + margin, height + margin), (-margin, height + margin))]
    box = QgsGeometry.fromPolygonXY([points + points[:1]])
    box.rotate(rotation, QgsPointXY(x, y))
    return box
