"""Proveedor de Procesos y menú de las herramientas de cartografía."""

from qgis.core import QgsProcessingProvider
from qgis.PyQt.QtWidgets import QMenu

from .alg_annotation import LabelsToAnnotation
from .alg_cartogram import ContiguousCartogram
from .alg_conflicts import DetectGraphicConflict, PropagateDisplacement, ResolveBuildingConflicts, ResolveRoadConflicts
from .alg_generalization import AggregatePoints, AggregatePolygons, CollapseDualLines, CollapseHydroPolygon, Simplify, Smooth
from .alg_masks import FeatureOutlineMasks, IntersectingLayersMasks, LabelMasks
from .alg_refinement import CreateOverpass, CreateUnderpass, DisperseMarkers, PolygonMainAngle
from ..i18n import tr

PROVIDER_ID = "simbologia_avanzada"
ALGORITHMS = (
    FeatureOutlineMasks, IntersectingLayersMasks, LabelMasks,
    CreateOverpass, CreateUnderpass, DisperseMarkers, PolygonMainAngle,
    Simplify, Smooth, AggregatePolygons, AggregatePoints, CollapseHydroPolygon, CollapseDualLines,
    DetectGraphicConflict, ResolveRoadConflicts, PropagateDisplacement, ResolveBuildingConflicts,
    ContiguousCartogram, LabelsToAnnotation,
)


class CartographyProvider(QgsProcessingProvider):
    def __init__(self, icon=None):
        super().__init__()
        self._icon = icon

    def id(self):
        return PROVIDER_ID

    def name(self):
        return tr("Simbología avanzada (cartografía)")

    def icon(self):
        return self._icon if self._icon is not None else super().icon()

    def loadAlgorithms(self):  # noqa: N802
        for algorithm in ALGORITHMS:
            self.addAlgorithm(algorithm())


def fill_menu(menu, run):
    """Un submenú por grupo; ``run(id)`` abre la herramienta."""
    groups = {}
    for algorithm in ALGORITHMS:
        if algorithm.GROUP not in groups:
            groups[algorithm.GROUP] = QMenu(algorithm.GROUP, menu)
            menu.addMenu(groups[algorithm.GROUP])
        action = groups[algorithm.GROUP].addAction(algorithm.TITLE + "…")
        action.triggered.connect(lambda _checked=False, name=algorithm.ID: run(f"{PROVIDER_ID}:{name}"))
    return menu
