"""Base común de los algoritmos de Procesos."""

import re

from qgis.core import (
    QgsField,
    QgsFeature,
    QgsFeatureSink,
    QgsFields,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterCrs,
    QgsProcessingParameterDefinition,
    QgsProcessingParameterEnum,
    QgsProcessingParameterFeatureSink,
    QgsProcessingParameterNumber,
    QgsProcessingParameterScale,
    QgsProcessingUtils,
)

from ..compat import field_type
from .footprint import MAP_UNITS, MILLIMETERS, POINTS, to_map_units
from .masks import BOX, EXACT, EXACT_SIMPLIFIED, HULL
from ..i18n import tr

VERIFY = tr("\n\nHecho a partir de la ayuda pública de ArcGIS Pro; el resultado no se ha comparado contra ArcGIS Pro.")


class Algorithm(QgsProcessingAlgorithm):
    """Los hijos definen estos textos, ``initAlgorithm`` y ``run_tool``."""

    ID = TITLE = GROUP_ID = GROUP = HELP = ""
    TAGS = ()
    #: Usa la simbología de una capa del proyecto: debe correr en el hilo principal.
    USES_SYMBOLS = False

    def name(self):
        return self.ID

    def displayName(self):  # noqa: N802
        return self.TITLE

    def group(self):
        return self.GROUP

    def groupId(self):  # noqa: N802
        return self.GROUP_ID

    def shortHelpString(self):  # noqa: N802
        return self.HELP + VERIFY

    def tags(self):
        return list(self.TAGS)

    def createInstance(self):  # noqa: N802
        return type(self)()

    def flags(self):
        flags = super().flags()
        return flags | QgsProcessingAlgorithm.FlagNoThreading if self.USES_SYMBOLS else flags

    def processAlgorithm(self, parameters, context, feedback):  # noqa: N802
        try:
            return self.run_tool(parameters, context, feedback)
        except ValueError as error:  # los módulos de geometría no conocen Procesos
            raise QgsProcessingException(str(error)) from error

    # -- parámetros ------------------------------------------------------------------
    def add(self, parameter, advanced=False, help_text=""):
        if advanced:
            parameter.setFlags(parameter.flags() | QgsProcessingParameterDefinition.FlagAdvanced)
        if help_text:
            parameter.setHelp(help_text)
        self.addParameter(parameter)

    def add_options(self, name, label, options, default=0, **more):
        """``options``: lista de ``(valor interno, texto)``; se lee con ``option``."""
        self.add(QgsProcessingParameterEnum(name, label, [text for _value, text in options], defaultValue=default), **more)

    def option(self, parameters, name, options, context):
        return options[self.parameterAsEnum(parameters, name, context)][0]

    def add_number(self, name, label, default, minimum=0.0, optional=False, **more):
        self.add(QgsProcessingParameterNumber(name, label, QgsProcessingParameterNumber.Double, default, optional, minimum),
                 **more)

    def add_scale(self):
        self.add(QgsProcessingParameterScale("SCALE", tr("Escala de referencia"), 50000),
                 help_text=tr("Escala a la que se va a presentar el mapa: de ella depende el tamaño de los símbolos."))

    def add_calculation_crs(self):
        self.add(QgsProcessingParameterCrs("CALC_CRS", tr("SRC de cálculo (el del mapa)"), "ProjectCrs"), advanced=True)

    def calculation_crs(self, parameters, context, layer):
        crs = self.parameterAsCrs(parameters, "CALC_CRS", context)
        return crs if crs.isValid() else layer.crs()

    def add_sink(self, name, label, kind=QgsProcessing.TypeVectorAnyGeometry, optional=False, by_default=True):
        self.add(QgsProcessingParameterFeatureSink(name, label, kind, None, optional, by_default))

    # -- entradas y salidas --------------------------------------------------------------
    def source(self, parameters, name, context):
        source = self.parameterAsSource(parameters, name, context)
        if source is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, name))
        return source

    def layer(self, parameters, name, context):
        layer = self.parameterAsVectorLayer(parameters, name, context)
        if layer is None:
            raise QgsProcessingException(self.invalidSourceError(parameters, name))
        return layer

    def sink(self, parameters, name, context, fields, wkb_type, crs, optional=False):
        sink, destination = self.parameterAsSink(parameters, name, context, fields, wkb_type, crs)
        if sink is None and not optional:
            raise QgsProcessingException(self.invalidSinkError(parameters, name))
        return sink, destination

    def keep_style(self, layer):
        """Guarda la simbología de ``layer`` para ponerla en la salida ``OUTPUT`` (ver ``apply_style``)."""
        self._style = (layer.renderer().clone() if layer.renderer() is not None else None,
                       layer.labeling().clone() if layer.labeling() is not None else None, layer.labelsEnabled())

    def apply_style(self, output, context):
        layer = QgsProcessingUtils.mapLayerFromString(output, context)
        renderer, labeling, labels = self._style
        if layer is None:
            return None
        if renderer is not None:
            layer.setRenderer(renderer.clone())
        if labeling is not None:
            layer.setLabeling(labeling.clone())
            layer.setLabelsEnabled(labels)
        return layer

    def warn_degrees(self, crs, feedback):
        if crs.isGeographic():
            feedback.pushWarning(tr("La capa está en grados: las distancias y áreas también se toman en grados. "
                                 "Conviene reproyectarla antes a un SRC en metros."))


def make_fields(*definitions, base=None):
    """Campos ``(nombre, tipo)`` nuevos, después de los de ``base``. Falla si un nombre se repite."""
    fields = QgsFields(base) if base is not None else QgsFields()
    for name, kind in definitions:
        if not fields.append(QgsField(name, field_type(kind))):
            raise ValueError(tr("La capa ya tiene un campo «{name}»: cámbiale el nombre y vuelve a intentar.").format(name=name))
    return fields


def write(sink, geometry, attributes):
    feature = QgsFeature()
    if geometry is not None:
        feature.setGeometry(geometry)
    feature.setAttributes(list(attributes))
    if not sink.addFeature(feature, QgsFeatureSink.FastInsert):
        raise QgsProcessingException(tr("No se pudo guardar una entidad: {lastError}").format(lastError=sink.lastError()))


def features_with_geometry(source, feedback):
    """Entidades con geometría, avisando cuántas se omiten."""
    features, empty = [], 0
    for feature in source.getFeatures():
        if feature.hasGeometry() and not feature.geometry().isEmpty():
            features.append(feature)
        else:
            empty += 1
    if empty:
        feedback.pushWarning(tr("Se omitieron {empty} entidades sin geometría.").format(empty=empty))
    return features


def safe_name(text):
    return re.sub(r"\W+", "_", text).strip("_") or "capa"


# -- opciones compartidas por las máscaras ----------------------------------------------------

UNITS = [(POINTS, tr("Puntos")), (MILLIMETERS, tr("Milímetros")), (MAP_UNITS, tr("Unidades de mapa"))]
PAGE_UNITS = UNITS[:2]
KINDS = [(BOX, tr("Rectángulo")), (HULL, tr("Envolvente convexa")),
         (EXACT_SIMPLIFIED, tr("Contorno exacto simplificado")), (EXACT, tr("Contorno exacto"))]
ONLY_FID, NO_FID, ALL = "only_fid", "no_fid", "all"
TRANSFER = [(ONLY_FID, tr("Solo el identificador")), (NO_FID, tr("Todos menos el identificador")), (ALL, tr("Todos los atributos"))]


def simplify_tolerance(scale, crs):
    """Tolerancia del contorno «exacto simplificado»: medio punto de papel."""
    return to_map_units(0.5, POINTS, scale, crs)
