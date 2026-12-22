"""Mis automatizaciones. La ventana prepara la propuesta, el chat pide confirmación."""
import json

from qgis.core import QgsCoordinateReferenceSystem, QgsRasterLayer, QgsVectorLayer
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QHBoxLayout,
                                 QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton,
                                 QVBoxLayout)

from ..core import automations as A, settings
from ..core.i18n import tr
from . import icons, theme
from .widgets import DialogHead, finish

ROLE = getattr(Qt, "ItemDataRole", Qt).UserRole
STATE = getattr(Qt, "CheckState", Qt)
BUTTON = getattr(QMessageBox, "StandardButton", QMessageBox)


def _label(s):
    label = QLabel()
    label.setTextFormat(getattr(Qt, "TextFormat", Qt).PlainText)
    label.setWordWrap(True)
    label.setText(tr(s))
    return label


def _line(*widgets):
    layout = QHBoxLayout()
    for widget in widgets:
        layout.addWidget(widget)
    layout.setStretch(0, 1)
    return layout


_Picker = QComboBox         # la flecha ya la pone ui/theme.py


class Automations(QDialog):
    def __init__(self, tools, parent=None):
        super().__init__(parent)
        self.tools = tools
        self.proposal = None
        self.phrase = ""
        self.setWindowTitle(tr("Mis automatizaciones") + " · Owen")
        self.setObjectName("OwenAutomations")
        t = theme.tokens(self)
        self.setStyleSheet(theme.dialog_qss(t, self.objectName()))
        self.resize(580, 570)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(11)
        layout.addWidget(DialogHead(t, icons.flow_icon, tr("Mis automatizaciones"),
                                    tr("Guarda los parámetros en este perfil y elige las capas cada vez que los uses.")))
        self.series = QPushButton(tr("Tendencia de NDVI"))
        self.series.clicked.connect(self.open_series)
        self.maps = QPushButton(tr("Mapa comparativo"))
        self.maps.clicked.connect(lambda: self.subplan(PairDialog(self.tools, self)))
        self.procedures = QPushButton(tr("Mis procedimientos"))
        self.procedures.clicked.connect(self.open_procedures)
        self.procedures.setToolTip(tr("¿Quieres repetir algo que Owen ya hizo?"))
        self.header = QHBoxLayout()
        self.header.setSpacing(8)
        for button in (self.procedures, self.series, self.maps):
            self.header.addWidget(button, 1)
        layout.addLayout(self.header)
        from ..core import session_pause
        self.pause_key = session_pause.key(tools.project)
        self.recovered = None
        self.pause_data = settings.get(self.pause_key, "") if self.pause_key else ""
        if self.pause_data:
            self.restore = QPushButton(tr("Recuperar pausa"))
            self.restore.clicked.connect(self.recover)
            self.erase = QPushButton(tr("Borrar pausa"))
            self.erase.clicked.connect(self.erase_pause)
            layout.addLayout(_line(self.restore, self.erase))
        self.saved = _Picker()
        self.saved.setMinimumContentsLength(14)
        self.delete = QPushButton(tr("Eliminar"))
        self.delete.clicked.connect(self.remove)
        layout.addLayout(_line(self.saved, self.delete))
        self.kind = _Picker()
        for key, title in A.LABELS.items():
            self.kind.addItem(tr(title), key)
        row = QFormLayout()
        row.addRow(tr("Operación"), self.kind)
        self.distance_label = _label("Distancia")
        self.distance = QDoubleSpinBox()
        self.distance.lineEdit().setTextMargins(8, 0, 0, 0)     # la hoja de estilos no alcanza este margen
        self.distance_label.setBuddy(self.distance)
        self.distance.setDecimals(2)
        self.distance.setRange(0.01, 1000000)
        self.distance.setValue(500)
        self.distance.setSuffix(" m")
        self.dissolve = QCheckBox(tr("Disolver por capa"))
        self.percent = QCheckBox(tr("Pendiente en porcentaje en lugar de grados"))
        self.epsg = QLineEdit()
        self.epsg.setPlaceholderText(tr("Código EPSG de destino"))
        self.epsg.setMaxLength(6)
        row.addRow(self.distance_label, _line(self.distance, self.dissolve))
        layout.addLayout(row)
        layout.addWidget(self.percent)
        layout.addWidget(self.epsg)
        self.name = QLineEdit()
        self.name.setMaxLength(60)
        self.name.setPlaceholderText(tr("Nombre para reutilizar esta configuración"))
        self.save = QPushButton(tr("Guardar"))
        self.save.clicked.connect(self.store)
        layout.addLayout(_line(self.name, self.save))
        self.inputs = QListWidget()
        self.inputs.setMinimumHeight(100)
        layout.addWidget(_label("Capas de entrada · Hasta 8"))
        layout.addWidget(self.inputs, 1)
        self.summary = _label("")
        layout.addWidget(self.summary)
        self.status = _label("")
        self.status.setStyleSheet("font-weight: bold;")
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        actions.addStretch()
        close = QPushButton(tr("Cancelar"))
        close.clicked.connect(self.reject)
        actions.addWidget(close)
        self.preview = QPushButton(tr("Revisar plan"))
        theme.set_class(self.preview, "primary")
        self.preview.setDefault(True)
        self.preview.clicked.connect(self.prepare)
        actions.addWidget(self.preview)
        layout.addLayout(actions)
        finish(self, t, ((self.procedures, icons.list_icon), (self.series, icons.chart_icon), (self.maps, icons.map_icon),
                         (self.delete, icons.trash_icon), (self.save, icons.bookmark_icon)))
        self.saved.currentIndexChanged.connect(self.select)
        self.kind.currentIndexChanged.connect(self.refresh)
        self.inputs.itemChanged.connect(self.update_summary)
        self.reload()
        tools.project.cleared.connect(self.reject)

    def recover(self):
        from ..core import session_pause
        try:
            if settings.get(self.pause_key, "") != self.pause_data:
                raise ValueError
            self.recovered = session_pause.decode(self.pause_data, self.tools)
        except session_pause.ERRORS:
            self.status.setText(tr("No se puede recuperar la pausa. Revisa el proyecto y los archivos de entrada."))
            return
        self.proposal = self.recovered.remaining
        self.accept()

    def erase_pause(self):
        if self.confirm("¿Borrar la pausa guardada?") and settings.get(self.pause_key, "") == self.pause_data:
            settings.set_(self.pause_key, "")
            self.restore.hide()
            self.erase.hide()

    def open_procedures(self):
        from .procedures import Procedures
        dialog = Procedures(self.tools, self)
        try:
            if (getattr(dialog, "exec", None) or dialog.exec_)() and dialog.phrase:
                self.phrase = dialog.phrase
                self.accept()
        finally:
            dialog.deleteLater()

    def open_series(self):
        from .ndvi_series import SeriesDialog
        self.subplan(SeriesDialog(self.tools, self))

    def subplan(self, dialog):
        try:
            if (getattr(dialog, "exec", None) or dialog.exec_)() and dialog.proposal:
                self.proposal = dialog.proposal
                self.accept()
        finally:
            dialog.deleteLater()

    def reload(self, current=""):
        self.saved.blockSignals(True)
        self.saved.clear()
        self.saved.addItem(tr("Nueva automatización"), "")
        try:
            self.raw = settings.get(A.KEY, "") or ""
            self.library = A.load(self.raw)
        except (ValueError, TypeError, RecursionError):
            self.library = {}
            self.save.setEnabled(False)
            self.status.setText(tr("No se pudieron leer las automatizaciones guardadas. Se conservan sin cambios."))
        for name in sorted(self.library, key=str.casefold):
            self.saved.addItem(name, name)
        self.saved.setCurrentIndex(max(0, self.saved.findData(current)))
        self.saved.blockSignals(False)
        self.select()

    def select(self, *_):
        name = self.saved.currentData() or ""
        self.name.setText(name)
        self.delete.setEnabled(name in self.library)
        cfg = self.library.get(name, {"kind": "quality"})
        self.kind.setCurrentIndex(self.kind.findData(cfg["kind"]))
        self.distance.setValue(cfg.get("meters", 500))
        self.dissolve.setChecked(cfg.get("dissolve", False))
        self.percent.setChecked(cfg.get("percent", False))
        self.epsg.setText(str(cfg.get("epsg", "")))
        self.refresh()

    def allowed(self, layer):
        from ..core.result_review import _local
        if not layer or not layer.isValid() or not _local(layer):
            return False
        kind = self.kind.currentData()
        vector = isinstance(layer, QgsVectorLayer) and layer.isSpatial()
        raster = isinstance(layer, QgsRasterLayer)
        if kind == "quality":
            return vector or raster
        if not layer.crs().isValid():
            return False
        if kind == "terrain":
            return raster and layer.bandCount() == 1
        if kind == "buffer":
            return vector
        return vector or raster

    def refresh(self, *_):
        kind = self.kind.currentData()
        self.distance_label.setVisible(kind == "buffer")
        self.distance.setVisible(kind == "buffer")
        self.dissolve.setVisible(kind == "buffer")
        self.percent.setVisible(kind == "terrain")
        self.epsg.setVisible(kind == "project")
        self.inputs.clear()
        layers = sorted(self.tools.project.mapLayers().values(), key=lambda l: l.name().casefold())
        for layer in layers:
            if not self.allowed(layer):
                continue
            name = layer.name()
            if len(self.tools.project.mapLayersByName(name)) > 1:
                name += " · " + layer.id()[-8:]
            item = QListWidgetItem(name + "   ·   " + (layer.crs().authid() or "—"))
            item.setData(ROLE, layer.id())
            item.setCheckState(STATE.Unchecked)
            self.inputs.addItem(item)
        self.update_summary()

    def chosen(self):
        return [self.inputs.item(i).data(ROLE) for i in range(self.inputs.count())
                if self.inputs.item(i).checkState() == STATE.Checked]

    def update_summary(self, *_):
        n = len(self.chosen())
        self.preview.setEnabled(0 < n <= A.MAX_LAYERS)
        if n > A.MAX_LAYERS:
            text = tr("Elige hasta 8 capas por lote.")
        elif not self.inputs.count():
            text = tr("Carga capas locales compatibles con la operación.")
        elif self.kind.currentData() == "terrain":
            text = tr("Selecciona modelos de elevación de una banda y comprueba las unidades verticales.")
        else:
            text = tr("Owen revisará cada entrada antes de procesarla.")
        self.summary.setText(tr("Capas marcadas · %d") % n + "\n" + text)

    def config(self):
        cfg = {"kind": self.kind.currentData()}
        if cfg["kind"] == "terrain":
            cfg["percent"] = self.percent.isChecked()
        elif cfg["kind"] == "buffer":
            cfg.update(meters=self.distance.value(), dissolve=self.dissolve.isChecked())
        elif cfg["kind"] == "project":
            value = self.epsg.text().strip()
            if not value.isdecimal() or not QgsCoordinateReferenceSystem("EPSG:" + value).isValid():
                raise ValueError
            cfg["epsg"] = int(value)
        return A.validate(cfg)

    def write(self, new, name):
        if self.raw != (settings.get(A.KEY, "") or ""):
            self.reload()
            self.status.setText(tr("La lista cambió. Vuelve a elegir la configuración."))
            return
        settings.set_(A.KEY, json.dumps(new, ensure_ascii=False))
        self.reload(name)
        self.status.setText(tr("Lista de automatizaciones actualizada."))

    def confirm(self, message):
        return QMessageBox.question(self, "Owen", tr(message), BUTTON.Yes | BUTTON.No, BUTTON.No) == BUTTON.Yes

    def store(self):
        name = self.name.text().strip()
        if not A.valid_label(name):
            self.status.setText(tr("Usa un nombre breve con letras o números."))
            return
        try:
            cfg = self.config()
        except ValueError:
            self.status.setText(tr("Revisa los parámetros y el código EPSG."))
            return
        if name in self.library and not self.confirm("¿Reemplazar la configuración guardada?"):
            return
        selected = self.chosen()
        self.write({**self.library, name: cfg}, name)
        if self.library.get(name) == cfg:
            for i in range(self.inputs.count()):
                item = self.inputs.item(i)
                if item.data(ROLE) in selected:
                    item.setCheckState(STATE.Checked)

    def remove(self):
        name = self.saved.currentData()
        if name in self.library and self.confirm("¿Eliminar esta automatización del perfil?"):
            self.write({key: v for key, v in self.library.items() if key != name}, "")

    def prepare(self):
        ids = self.chosen()
        if any(not self.allowed(self.tools.project.mapLayer(lid)) for lid in ids):
            self.refresh()
            self.status.setText(tr("Las capas cambiaron. Revisa la selección."))
            return
        try:
            self.proposal = A.plan(self.config(), ids)
        except ValueError:
            self.status.setText(tr("Revisa los parámetros y el código EPSG."))
            return
        self.accept()


class PairDialog(QDialog):
    """Elección explícita de los dos paneles y de la fuente de los datos."""
    def __init__(self, tools, parent=None):
        super().__init__(parent)
        self.setObjectName("OwenPair")
        self.setWindowTitle(tr("Mapa comparativo"))
        self.setStyleSheet(theme.dialog_qss(theme.tokens(self), self.objectName()))
        self.proposal = None
        self.resize(530, 315)
        box = QVBoxLayout(self)
        form = QFormLayout()
        self.title = QLineEdit()
        self.title.setMaxLength(70)
        self.source = QLineEdit()
        self.source.setMaxLength(110)
        self.left, self.right = _Picker(), _Picker()
        from ..core.result_review import _local
        for picker in (self.left, self.right):
            picker.addItem("—", "")
            for layer in sorted(tools.project.mapLayers().values(), key=lambda l: l.name().casefold()):
                if layer.isValid() and _local(layer) and layer.isSpatial() and layer.crs().isValid():
                    name = layer.name()
                    if len(tools.project.mapLayersByName(name)) > 1:
                        name += " · " + layer.id()[-8:]
                    picker.addItem(name, layer.id())
        box.addWidget(DialogHead(theme.tokens(self), icons.map_icon, tr("Mapa comparativo"),
                                 tr("Dos mapas en A3 con la misma escala y el SRC del proyecto.")))
        form.addRow(tr("Título"), self.title)
        form.addRow(tr("Izquierda"), self.left)
        form.addRow(tr("Derecha"), self.right)
        form.addRow(tr("Fuente"), self.source)
        box.addLayout(form)
        self.info = _label("Revisa que ambas capas tengan una simbología comparable.")
        box.addWidget(self.info)
        close = QPushButton(tr("Cancelar"))
        close.clicked.connect(self.reject)
        run = QPushButton(tr("Revisar plan"))
        theme.set_class(run, "primary")
        run.clicked.connect(self.prepare)
        box.addLayout(_line(close, run))
        tools.project.cleared.connect(self.reject)

    def prepare(self):
        from ..core.map_pair import caption
        from ..core.schema import Step
        from ..tools.registry import ToolError
        left, right = self.left.currentData(), self.right.currentData()
        if not left or not right or left == right:
            self.info.setText(tr("Elige dos capas locales distintas con extensión y SRC válidos."))
            return
        try:
            self.proposal = [Step("comparison_layout", dict(left=left, right=right,
                                                           title=caption(self.title.text(), 70),
                                                           source=caption(self.source.text(), 110)))]
        except ToolError as exc:
            self.info.setText(tr(str(exc)))
            return
        self.accept()
