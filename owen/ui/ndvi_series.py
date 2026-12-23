"""Editor de una serie con fechas de adquisición explícitas."""
from qgis.PyQt.QtWidgets import QDialog, QFormLayout, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout
from qgis.core import QgsRasterLayer

from .automations import _label, _Picker, _line
from . import icons, theme
from .widgets import DialogHead
from ..core.i18n import tr
from ..core.ndvi_series import timeline
from ..core.result_review import _local
from ..core.schema import Step
from ..tools.registry import ToolError


class SeriesDialog(QDialog):
    def __init__(self, tools, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Tendencia de NDVI"))
        self.setObjectName("OwenSeries")
        self.setStyleSheet(theme.dialog_qss(theme.tokens(self), self.objectName()))
        self.resize(570, 450)
        self.proposal = None
        self.project = tools.project
        box = QVBoxLayout(self)
        box.setContentsMargins(18, 18, 18, 18)
        t = theme.tokens(self)
        box.addWidget(DialogHead(t, icons.chart_icon, tr("Tendencia de NDVI"),
                                 tr("Elige entre 3 y 8 capas NDVI distintas, cada una con su fecha.")))
        box.addWidget(_label("Usa imágenes de una banda ya alineadas y con las nubes enmascaradas."))
        rows = QFormLayout()
        box.addLayout(rows)
        self.rows = []
        sources = sorted((l.name(), l.id()) for l in self.project.mapLayers().values()
                         if isinstance(l, QgsRasterLayer) and l.isValid() and l.bandCount() == 1
                         and l.crs().isValid() and _local(l))
        for i in range(8):
            src = _Picker()
            src.addItem("—", "")
            for name, lid in sources:
                src.addItem(name + (" · " + lid[-8:] if len(self.project.mapLayersByName(name)) > 1 else ""), lid)
            day = QLineEdit()
            day.setPlaceholderText(tr("AAAA-MM-DD"))
            day.setMaxLength(10)
            day.setFixedWidth(135)
            rows.addRow(str(i+1), _line(src, day))
            self.rows.append((src, day))
        self.info = _label("Sólo se compararán los píxeles válidos en todas las fechas.")
        box.addWidget(self.info)
        actions = QHBoxLayout()
        actions.addStretch()
        close = QPushButton(tr("Cancelar"))
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        run = QPushButton(tr("Revisar plan"))
        run.clicked.connect(self.prepare)
        theme.set_class(run, "primary")
        actions.addWidget(run)
        box.addLayout(actions)
        self.project.cleared.connect(self.reject)

    def prepare(self):
        pairs = [(src.currentData(), day.text().strip()) for src, day in self.rows
                 if src.currentData() or day.text().strip()]
        try:
            ordered = timeline([k for k, d in pairs], [d for k, d in pairs])
        except ToolError as exc:
            self.info.setText(tr(str(exc)))
            return
        if any(not self.project.mapLayer(lid) for _, lid in ordered):
            self.info.setText(tr("Las capas cambiaron. Revisa la selección."))
            return
        self.proposal = [Step("ndvi_trend", {"layers": [lid for _, lid in ordered],
                                            "dates": [d.isoformat() for d, _ in ordered]})]
        self.accept()
