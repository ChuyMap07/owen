"""Decisiones de ubicación con vista previa y pesos locales por proyecto."""
from qgis.PyQt.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFormLayout,
                                 QHeaderView, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                                 QVBoxLayout, QWidget)
from ..core import settings
from ..core.memory import project_key
from ..core.i18n import tr, translate_text
from ..tools import site_tools as sites
from ..tools.registry import ToolError
from . import theme
from .data_hub import _text, _row


class SiteDialog(QDialog):
    def __init__(self, tools, parent=None):
        super().__init__(parent)
        self.tools, self.busy, self.reviewed, self.result_text = tools, False, None, ""
        self.key = project_key(tools.project.fileName())
        self.pref = "site_weights/" + (self.key or "")
        self.setWindowTitle(tr("Owen · Priorizar sitios"))
        self.setObjectName("OwenSites")
        self.setStyleSheet(theme.dialog_qss(theme.tokens(), self.objectName()) + """
            QTableWidget {background: %(bg_field)s; color: %(text_primary)s; border: 1px solid %(border_subtle)s;}
            QHeaderView::section {color: %(text_secondary)s; background: %(bg_elevated)s; padding: 6px; border: none;}
        """ % theme.tokens())
        self.resize(760, 575)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 18)
        v.setSpacing(10)
        title = _text("Priorizar sitios")
        title.setStyleSheet("font-size: 19px; font-weight: bold")
        v.addWidget(title)
        v.addWidget(_text("Se favorece mayor demanda, mayor distancia al servicio existente y menor distancia "
                          "a la vía. Son distancias en línea recta, sin tiempos de viaje."))
        self.form = QWidget()
        v.addWidget(self.form)
        form = QFormLayout(self.form)
        form.setContentsMargins(0, 0, 0, 0)
        self.boxes, self.weights = [], []
        self.field = QComboBox()
        self.field.currentIndexChanged.connect(self.reset)
        saved = settings.get(self.pref, "") if self.key else ""
        try:
            weights = [int(x) for x in saved.split(",")]
            if len(weights) != 3 or min(weights) < 0 or sum(weights) != 100:
                raise ValueError
        except (ValueError, AttributeError):
            weights, saved = [40, 35, 25], ""
        from ..tools.version_tools import supported
        layers = [l for l in tools.project.mapLayers().values() if supported(l)]
        labels = ["Sitios y demanda", "Servicios existentes", "Vías de acceso", "Zonas excluidas"]
        for i, kind in enumerate((0, 0, 1, 2)):
            box = QComboBox()
            box.addItem(tr("Sin exclusiones" if i == 3 else "Elige una capa"), None)
            for layer in layers:
                if int(layer.geometryType()) == kind:
                    box.addItem(layer.name(), layer.id())
            self.boxes.append(box)
            box.currentIndexChanged.connect(self.reset)
            if i == 0:
                box.currentIndexChanged.connect(self.fields)
            row = _row(box, self.field) if not i else _row(box)
            if i < 3:
                spin = QSpinBox()
                spin.setRange(0, 100)
                spin.setSuffix(" %")
                spin.setValue(weights[i])
                spin.valueChanged.connect(self.reset)
                self.weights.append(spin)
                row.addWidget(spin)
            form.addRow(tr(labels[i]), row)
        self.remember = QCheckBox(tr("Recordar sólo los pesos en este proyecto al evaluar"))
        self.remember.setEnabled(bool(self.key))
        self.remember.setChecked(bool(saved))
        if not self.key:
            self.remember.setToolTip(tr("Primero guarda el proyecto en un archivo local."))
        form.addRow(self.remember)
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels([tr(k) for k in ("Orden", "FID", "Demanda", "Servicio (m)",
                                                            "Vía (m)", "Puntos")])
        self.table.setEditTriggers(getattr(QAbstractItemView, "EditTrigger", QAbstractItemView).NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(getattr(QHeaderView, "ResizeMode", QHeaderView).Stretch)
        self.table.verticalHeader().hide()
        v.addWidget(self.table, 1)
        self.info = _text("")
        v.addWidget(self.info)
        self.evaluate = theme.set_class(QPushButton(tr("Evaluar sitios")), "primary")
        self.add = theme.set_class(QPushButton(tr("Añadir capa temporal")), "secondary")
        self.evaluate.clicked.connect(self.run)
        self.add.clicked.connect(self.publish)
        v.addLayout(_row(self.evaluate, self.add))
        self.reset()

    def fields(self):
        self.field.clear()
        layer = self.tools.project.mapLayer(self.boxes[0].currentData() or "")
        if layer:
            physical = sites.version_tools.columns(layer)
            for f in layer.fields():
                if f.name() in physical and f.isNumeric():
                    self.field.addItem(f.name())

    def reset(self):
        self.reviewed = None
        self.table.setRowCount(0)
        self.add.setEnabled(False)
        total = sum(w.value() for w in self.weights)
        self.evaluate.setEnabled(total == 100)
        self.info.setText(tr("Usa puntos en un SRC local en metros y capas completas. Suma de pesos · %d %%") % total)

    def reject(self):
        if not self.busy:
            super().reject()

    def args(self):
        ids = [b.currentData() for b in self.boxes]
        return dict(ids=ids if ids[-1] else ids[:3], demand=self.field.currentText(),
                    weights=[w.value() for w in self.weights])

    def run(self):
        if self.busy:
            return
        self.reset()
        self.form.setEnabled(False)
        self.evaluate.setEnabled(False)
        self.busy = True
        try:
            args = self.args()
            self.reviewed = sites.review(self.tools, args)
            _, rows, used = self.reviewed
            self.table.setRowCount(len(rows))
            for i, s in enumerate(rows):
                for j, val in enumerate([tr("Excluido") if s.excluded else s.rank, s.fid, s.demand, s.service,
                                         s.road, s.score]):
                    value = "—" if val is None else "%.2f" % val if isinstance(val, float) else str(val)
                    self.table.setItem(i, j, QTableWidgetItem(value))
            effective = tuple(used.get(k, 0) for k in ("demand", "service", "road"))
            self.info.setText(tr("Pesos efectivos de demanda, servicio y vía · %.2f %%, %.2f %%, %.2f %%. "
                                 "Se omiten criterios constantes. El resultado es relativo a estos sitios.") % effective)
            if self.key and self.key == project_key(self.tools.project.fileName()):
                value = ",".join(map(str, args["weights"])) if self.remember.isChecked() else ""
                settings.set_(self.pref, value)
            self.add.setEnabled(True)
        except (ToolError, RuntimeError, ValueError) as exc:
            self.info.setText(translate_text(str(exc)))
        finally:
            self.busy = False
            self.form.setEnabled(True)
            self.evaluate.setEnabled(True)

    def publish(self):
        if not self.reviewed or self.busy:
            return
        try:
            out = sites.publish(self.tools, self.args(), self.reviewed)
            self.result_text = tr("Creé una capa temporal con %d sitios.") % out.featureCount()
            self.accept()
        except (ToolError, RuntimeError) as exc:
            self.reset()
            self.info.setText(translate_text(str(exc)))
