"""Decisiones de ubicación con vista previa y pesos locales por proyecto."""
from qgis.PyQt.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QFormLayout,
                                 QHeaderView, QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                                 QStackedWidget, QVBoxLayout, QWidget)
from ..core import settings
from ..core.memory import project_key
from ..core.i18n import tr, translate_text
from ..tools import site_tools as sites
from ..tools.registry import ToolError
from . import icons, theme
from .widgets import DialogHead, finish
from .data_hub import _text, _row


def _table(labels):
    table = QTableWidget(0, len(labels))
    table.setHorizontalHeaderLabels([tr(k) for k in labels])
    table.setEditTriggers(getattr(QAbstractItemView, "EditTrigger", QAbstractItemView).NoEditTriggers)
    table.horizontalHeader().setSectionResizeMode(getattr(QHeaderView, "ResizeMode", QHeaderView).Stretch)
    table.verticalHeader().hide()
    table.verticalHeader().setDefaultSectionSize(24)
    return table


def _fill(table, index, values):
    for j, val in enumerate(values):
        text = "—" if val is None else "%.2f" % val if isinstance(val, float) else str(val)
        item = QTableWidgetItem(text)
        item.setToolTip(str(val) if val is not None else text)
        table.setItem(index, j, item)


class SiteDialog(QDialog):
    def __init__(self, tools, parent=None, ask=False):
        super().__init__(parent)
        self.request = ""
        self.tools, self.busy, self.reviewed, self.result_text = tools, False, None, ""
        self.key = project_key(tools.project.fileName())
        self.pref = "site_weights/" + (self.key or "")
        self.setWindowTitle(tr("Owen · Priorizar sitios"))
        self.setObjectName("OwenSites")
        self.setStyleSheet(theme.dialog_qss(theme.tokens(), self.objectName()) + """
            QTableWidget {background: %(bg_field)s; color: %(text_primary)s; border: 1px solid %(border_subtle)s;}
            QHeaderView::section {color: %(text_secondary)s; background: %(bg_elevated)s; padding: 6px; border: none;}
        """ % theme.tokens())
        self.resize(820, 620)
        v = QVBoxLayout(self)
        v.setContentsMargins(18, 16, 18, 18)
        v.setSpacing(10)
        t = theme.tokens()
        v.addWidget(DialogHead(t, icons.pin_icon, tr("Priorizar sitios"),
                               tr("Se favorece mayor demanda, mayor distancia al servicio existente y menor distancia "
                                  "a la vía. Son distancias en línea recta, sin tiempos de viaje.")))
        if ask:
            v.addLayout(self.finder())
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
        self.step = QSpinBox()
        self.step.setRange(1, 100)
        self.step.setValue(10)
        self.step.valueChanged.connect(self.reset)
        self.step.setToolTip(tr("Puntos porcentuales que pasan de un criterio activo a otro."))
        form.addRow(tr("Variación (puntos)"), _row(self.step, self.remember))
        self.views = QStackedWidget()
        self.table = _table(("Orden", "FID", "Demanda", "Servicio (m)", "Vía (m)", "Puntos", "Puestos", "1.º / total"))
        self.scenarios = _table(("Escenario", "Pesos (%)", "Efectivos (%)", "Primero (FID)", "Puntos", "Cambio"))
        self.views.addWidget(self.table)
        self.views.addWidget(self.scenarios)
        v.addWidget(self.views, 1)
        self.finding = _text("")
        self.finding.setStyleSheet("font-weight: bold")
        v.addWidget(self.finding)
        self.info = _text("")
        v.addWidget(self.info)
        self.evaluate = theme.set_class(QPushButton(tr("Evaluar sitios")), "primary")
        self.toggle = QPushButton()
        self.toggle.clicked.connect(lambda: self.view(1-self.views.currentIndex()))
        self.add = theme.set_class(QPushButton(tr("Añadir capa temporal")), "secondary")
        self.evaluate.clicked.connect(self.run)
        self.add.clicked.connect(self.publish)
        v.addLayout(_row(self.evaluate, self.toggle, self.add))
        finish(self, t, ((self.evaluate, icons.chart_icon), (self.add, icons.layers_icon)))
        self.reset()

    def finder(self):
        """«Que Owen consiga los datos»: arma la petición y la contesta el chat, con su confirmación de siempre."""
        from ..core.site_study import SERVICES
        self.service, self.town = QComboBox(), QLineEdit()
        for key, info in SERVICES.items():
            self.service.addItem(tr(info[0]).capitalize(), key)
        self.town.setPlaceholderText(tr("Municipio y estado, p. ej. Reynosa, Tamaulipas"))
        go = theme.set_class(QPushButton(tr("Buscar los datos y comparar")), "secondary")
        go.setAutoDefault(False)
        go.setEnabled(False)
        self.town.textChanged.connect(lambda text: go.setEnabled(bool(text.strip())))
        go.clicked.connect(self.find)
        theme.outline(go, icons.search_icon)
        self.service.setMaximumWidth(170)
        row = _row(_text("¿No tienes las capas? Yo las consigo:"), self.service, self.town, go)
        row.setStretch(2, 1)
        return row

    def find(self):
        from ..core.site_study import SERVICES
        if self.busy or not self.town.text().strip():
            return
        self.request = "¿Dónde conviene poner %s en %s?" % (SERVICES[self.service.currentData()][0], self.town.text().strip())
        self.accept()

    def view(self, index):
        self.views.setCurrentIndex(index)
        self.toggle.setText(tr("Volver a sitios" if index else "Comparar escenarios"))
        if self.reviewed:
            if index:
                self.info.setText(tr("Pesos en orden de demanda, servicio y vía. Cambio indica si varían los "
                                     "FID en primer lugar respecto a la base. Los empates comparten puesto."))
            else:
                used = self.reviewed[2]
                effective = tuple(used.get(k, 0) for k in ("demand", "service", "road"))
                self.info.setText(tr("Pesos efectivos de demanda, servicio y vía · %.2f %%, %.2f %%, %.2f %%. "
                                     "Se omiten criterios constantes. El resultado es relativo a estos sitios.") % effective)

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
        self.view(0)
        self.finding.clear()
        self.finding.hide()
        self.scenarios.setRowCount(0)
        self.toggle.setEnabled(False)
        self.table.setRowCount(0)
        self.add.setEnabled(False)
        total = sum(w.value() for w in self.weights)
        self.evaluate.setEnabled(total == 100)
        self.info.setText(tr("Usa puntos y capas completas; mido en metros sobre copias. Suma de pesos · %d %%") % total)

    def reject(self):
        if not self.busy:
            super().reject()

    def args(self):
        ids = [b.currentData() for b in self.boxes]
        return dict(ids=ids if ids[-1] else ids[:3], demand=self.field.currentText(),
                    weights=[w.value() for w in self.weights], step=self.step.value())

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
            _, rows, _, cases, ranges = self.reviewed
            self.table.setRowCount(len(rows))
            for i, s in enumerate(rows):
                r = ranges.get(s.fid)
                bounds = ("%d–%d" % (r.best, r.worst) if r.best != r.worst else r.best) if r else None
                _fill(self.table, i, [tr("Excluido") if s.excluded else s.rank, s.fid, s.demand, s.service,
                                      s.road, s.score, bounds, "%d / %d" % (r.first, len(cases)) if r else None])
            self.scenarios.setRowCount(len(cases))
            for i, case in enumerate(cases):
                _fill(self.scenarios, i, [i if i else tr("Base"), " / ".join(map(str, case.weights)),
                      " / ".join("%g" % w for w in case.effective), ", ".join(map(str, case.leaders)),
                      case.score, None if not i else tr("Sí" if case.leaders != cases[0].leaders else "No")])
            changed = sum(s.leaders != cases[0].leaders for s in cases)
            if len(cases) == 1:
                finding = tr("Sólo hay un escenario. Reduce la variación o asigna peso a dos criterios que varíen.")
            elif changed:
                finding = tr("El primer lugar cambia en %d de %d variantes. Compara los escenarios antes de elegir.") % (
                    changed, len(cases)-1)
            else:
                finding = tr("El primer lugar se mantiene en los %d escenarios evaluados, incluida la base.") % len(cases)
            self.finding.setText(finding)
            self.finding.show()
            self.toggle.setEnabled(True)
            self.view(0)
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
