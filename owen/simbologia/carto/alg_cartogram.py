"""Cartogramas."""

from qgis.core import QgsProcessing, QgsProcessingParameterField, QgsProcessingParameterVectorLayer, QgsWkbTypes

from .alg_base import Algorithm, make_fields, write
from .cartogram import cartogram_features, diffuse_points, move_points

DETAIL = [(128, "Rápido"), (256, "Normal"), (512, "Fino (muchos polígonos o muy pequeños)")]

METHODS = [(move_points, "Flujo (rápido)"), (diffuse_points, "Difusión (más lento)")]


class ContiguousCartogram(Algorithm):
    ID, TITLE = "cartograma_contiguo", "Cartograma contiguo"
    GROUP_ID, GROUP = "cartogramas", "Cartogramas"
    TAGS = ("generate contiguous cartogram", "cartograma", "anamorfosis", "flow-based", "gastner")
    HELP = ("Deforma los polígonos hasta que el área de cada uno sea proporcional a un campo, sin separar los que son "
            "vecinos. El método de flujo es el de Gastner, Seguy y More (2018); el de difusión, el de Gastner y Newman "
            "(2004), que tarda más y puede deformar menos.\n\nLa capa debe estar en una proyección de "
            "áreas iguales. Las entidades con cero, negativos o sin valor no salen, y donde estaban queda un espacio."
            "\n\nEl campo «error_pct» dice cuánto le falta o le sobra al área de cada polígono. Si el error es alto en "
            "polígonos muy pequeños, usa el detalle fino.")

    def initAlgorithm(self, _config=None):  # noqa: N802
        self.add(QgsProcessingParameterVectorLayer("INPUT", "Polígonos", [QgsProcessing.TypeVectorPolygon]))
        self.add(QgsProcessingParameterField("FIELD", "Campo que define el área", None, "INPUT", QgsProcessingParameterField.Numeric))
        self.add_options("METHOD", "Método", METHODS)
        self.add_options("DETAIL", "Detalle", DETAIL, 1)
        self.add_number("TOLERANCE", "Error de área aceptado (%)", 1.0, 0.01, advanced=True)
        self.add_sink("OUTPUT", "Cartograma", QgsProcessing.TypeVectorPolygon)

    def prepareAlgorithm(self, parameters, context, _feedback):  # noqa: N802
        """La simbología se copia aquí, en el hilo principal."""
        self.keep_style(self.layer(parameters, "INPUT", context))
        return True

    def run_tool(self, parameters, context, feedback):
        layer = self.layer(parameters, "INPUT", context)

        def progress(fraction):
            feedback.setProgress(100 * fraction)
            return not feedback.isCanceled()

        tolerance = self.parameterAsDouble(parameters, "TOLERANCE", context)
        rows, omitted = cartogram_features(layer, self.parameterAsString(parameters, "FIELD", context),
                                           self.option(parameters, "DETAIL", DETAIL, context), tolerance, progress,
                                           self.option(parameters, "METHOD", METHODS, context))
        fields = make_fields(("error_pct", "Double"), base=layer.fields())
        sink, output = self.sink(parameters, "OUTPUT", context, fields, QgsWkbTypes.MultiPolygon, layer.crs())
        for source, geometry, error in rows:
            write(sink, geometry, source.attributes() + [round(error, 2)])
        if omitted:
            feedback.pushWarning(f"Se omitieron {omitted} entidades sin un valor mayor que cero.")
        worst = max(abs(error) for _, _, error in rows)
        if worst > tolerance:
            feedback.pushWarning(f"El mayor error de área quedó en {worst:.1f} %: revisa «error_pct» o usa más detalle.")
        else:
            feedback.pushInfo(f"Mayor error de área: {worst:.2f} %.")
        self._output = output
        return {"OUTPUT": output}

    def postProcessAlgorithm(self, context, _feedback):  # noqa: N802
        self.apply_style(self._output, context)
        return {"OUTPUT": self._output}
