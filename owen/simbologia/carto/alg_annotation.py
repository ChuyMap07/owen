"""Anotaciones."""

from qgis.core import (
    QgsProcessing, QgsProcessingException, QgsProcessingOutputNumber, QgsProcessingParameterBoolean,
    QgsProcessingParameterExtent, QgsProcessingParameterMultipleLayers, QgsVectorLayer,
)

from .alg_base import Algorithm
from .annotation import convert_labels


class LabelsToAnnotation(Algorithm):
    ID, TITLE = "etiquetas_a_anotacion", "Convertir etiquetas en anotación"
    GROUP_ID, GROUP = "anotacion", "Anotación"
    TAGS = ("convert labels to annotation", "etiquetas", "anotación", "textos")
    USES_SYMBOLS = True
    HELP = ("Coloca las etiquetas del mapa a una escala y crea con ellas capas de anotación, donde cada texto se mueve y se "
            "edita por separado. Las capas se agregan al proyecto; la escala de conversión queda como escala de "
            "referencia, así que el texto crece y se encoge con el mapa.\n\nTodas las capas visibles participan al "
            "colocar, igual que en el mapa. Las etiquetas originales siguen encendidas a menos que pidas apagarlas.\n\n"
            "La anotación no queda ligada a las entidades: si cambian los datos, hay que convertir de nuevo.")

    def __init__(self):
        super().__init__()
        self._layers, self._sources, self._turn_off = [], [], True

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add(QgsProcessingParameterMultipleLayers("LAYERS", "Capas con etiquetas (vacío = todas las visibles)",
                                                      QgsProcessing.TypeVectorAnyGeometry, None, True))
        self.add(QgsProcessingParameterExtent("EXTENT", "Extensión del mapa"))
        self.add_scale()
        self.add(QgsProcessingParameterBoolean("UNPLACED", "Crear también las etiquetas que no cupieron, en otra capa", False))
        self.add(QgsProcessingParameterBoolean("TURN_OFF", "Apagar las etiquetas convertidas", False))
        self.addOutput(QgsProcessingOutputNumber("COUNT", "Anotaciones creadas"))

    def run_tool(self, parameters, context, feedback):
        project = context.project()
        if project is None:
            raise QgsProcessingException("Esta herramienta necesita un proyecto abierto.")
        chosen = [layer for layer in self.parameterAsLayerList(parameters, "LAYERS", context) or []
                  if isinstance(layer, QgsVectorLayer)]
        root = project.layerTreeRoot()
        visible = [layer for layer in root.layerOrder() if root.findLayer(layer.id()) is not None
                   and root.findLayer(layer.id()).isVisible()]
        layers = visible + [layer for layer in chosen if layer not in visible]
        crs = project.crs()
        extent = self.parameterAsExtent(parameters, "EXTENT", context, crs)
        self._layers, notes = convert_labels(layers, extent, crs, self.parameterAsDouble(parameters, "SCALE", context),
                                             chosen or None, self.parameterAsBool(parameters, "UNPLACED", context))
        for note in notes:
            feedback.pushWarning(note)
        self._sources = [layer for layer in chosen or layers if isinstance(layer, QgsVectorLayer) and layer.labelsEnabled()]
        self._turn_off = self.parameterAsBool(parameters, "TURN_OFF", context)
        for layer in self._layers:
            feedback.pushInfo(f"{layer.name()}: {len(layer.items())} textos.")
        return {"COUNT": sum(len(layer.items()) for layer in self._layers)}

    def postProcessAlgorithm(self, context, _feedback):  # noqa: N802
        """Ya terminó bien: se agregan las capas y, si se pidió, se apagan las etiquetas."""
        for layer in reversed(self._layers):
            context.project().addMapLayer(layer)
        if self._turn_off:
            for layer in self._sources:
                layer.setLabelsEnabled(False)
                layer.triggerRepaint()
        self._layers = []
        return {}
