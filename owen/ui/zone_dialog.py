"""Vista previa por fuente y zona. Guardar reutiliza la consulta revisada."""
from qgis.core import QgsVectorLayer
from qgis.PyQt.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QFormLayout, QHeaderView,
                                 QLineEdit, QPushButton, QSpinBox, QTableWidget, QTableWidgetItem,
                                 QVBoxLayout, QWidget)
from ..core.i18n import tr, translate_text
from ..core import zone_sources as data
from ..tools import zone_tools
from ..tools.registry import ToolError
from . import icons, theme
from .widgets import DialogHead, finish
from .data_hub import _row, _text


class ZoneDialog(QDialog):
    def __init__(self, tools, parent=None):
        super().__init__(parent)
        self.tools, self.review, self.busy = tools, None, False
        self.setObjectName("OwenZone")
        self.setWindowTitle(tr("Owen · Buscar por zona"))
        colors = theme.tokens()
        self.setStyleSheet(theme.dialog_qss(colors, self.objectName()) + """
            QTableWidget {background: %(bg_field)s; color: %(text_primary)s; border: 1px solid %(border_subtle)s;}
            QHeaderView::section {color: %(text_secondary)s; background: %(bg_elevated)s; padding: 6px; border: none;}
        """ % colors)
        self.resize(690, 490)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        layout.addWidget(DialogHead(colors, icons.select_icon, tr("Buscar por zona"),
                                    tr("Se envían los límites y el filtro. El recorte por selección o capa se hace aquí.")))
        self.form = QWidget()
        form = QFormLayout(self.form)
        form.setContentsMargins(0, 0, 0, 0)
        self.source, self.area, self.topic = QComboBox(), QComboBox(), QComboBox()
        for key, name in data.SOURCES.items():
            self.source.addItem(name, key)
        self.area.addItem(tr("Vista actual del mapa"), "canvas")
        self.area.addItem(tr("Rectángulo WGS84"), None)
        for layer in tools.project.mapLayers().values():
            if isinstance(layer, QgsVectorLayer) and int(layer.geometryType()) == 2:
                suffix = tr(" · selección de %d") % layer.selectedFeatureCount() if layer.selectedFeatureCount() else ""
                self.area.addItem(layer.name()+suffix, layer.id())
        self.box = QLineEdit()
        self.box.setPlaceholderText(tr("Oeste, sur, este, norte · p. ej. -100, 19, -98, 20"))
        self.days = QSpinBox()
        self.days.setRange(1, 90)
        self.days.setValue(30)
        self.days.setSuffix(tr(" días"))
        form.addRow(tr("Zona"), _row(self.area, self.box))
        form.addRow(tr("Fuente"), _row(self.source, self.topic, self.days))
        layout.addWidget(self.form)
        self.note = _text("")
        self.note.setStyleSheet(theme.muted(colors))
        layout.addWidget(self.note)
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([tr("Resultado"), tr("Fecha"), tr("Detalle")])
        self.table.setEditTriggers(getattr(QAbstractItemView, "EditTrigger", QAbstractItemView).NoEditTriggers)
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(getattr(QHeaderView, "ResizeMode", QHeaderView).Stretch)
        layout.addWidget(self.table, 1)
        self.info = _text("")
        layout.addWidget(self.info)
        self.search = theme.set_class(QPushButton(tr("Consultar")), "primary")
        self.add = theme.set_class(QPushButton(tr("Guardar y añadir al mapa")), "secondary")
        layout.addLayout(_row(self.search, self.add))
        finish(self, colors, ((self.search, icons.search_icon), (self.add, icons.layers_icon)))
        self.search.clicked.connect(self.query)
        self.add.clicked.connect(self.publish)
        self.source.currentIndexChanged.connect(self.configure)
        self.area.currentIndexChanged.connect(self.reset)
        self.box.textChanged.connect(self.reset)
        self.days.valueChanged.connect(self.reset)
        self.topic.currentTextChanged.connect(self.reset)
        self.configure()

    def configure(self):
        source = self.source.currentData()
        self.topic.clear()
        self.topic.setEditable(source == "gbif")
        self.topic.setVisible(source != "metar")
        self.days.setVisible(source == "eonet")
        if source == "eonet":
            self.topic.addItem(tr("Todos los eventos"), "")
            for key, label in data.CATEGORIES.items():
                self.topic.addItem(tr(label), key)
        elif source == "osm":
            for key in data.open_features.THEMES:
                self.topic.addItem(tr("Ríos" if key == "rios" else key.capitalize()), key)
        elif source == "gbif":
            for key in ("aves", "mamiferos", "plantas", "insectos"):
                self.topic.addItem(data.open_features.GROUPS[key])
            self.topic.setToolTip(tr("Escribe un nombre científico o elige un grupo."))
        self.note.setText(tr(data.NOTES[source]))
        self.reset()

    def reset(self):
        self.box.setVisible(self.area.currentData() is None)
        self.table.setRowCount(0)
        self.review = None
        self.add.setEnabled(False)
        self.info.setText(tr("Consulta la zona para ver una muestra antes de guardar."))

    def reject(self):
        if not self.busy:
            super().reject()

    def query(self):
        if self.busy:
            return
        self.reset()
        self.busy = True
        self.form.setEnabled(False)
        self.search.setEnabled(False)
        self.info.setText(tr("Consultando…"))
        try:
            area = self.area.currentData()
            box = None
            if area is None:
                try:
                    box = [float(v) for v in self.box.text().split(",")]
                except ValueError:
                    raise ToolError("Indica cuatro coordenadas WGS84 en grados decimales.")
            source = self.source.currentData()
            topic = self.topic.currentText().strip() if source == "gbif" else self.topic.currentData() or ""
            rows, note = zone_tools.preview(self.tools, source, area, box, topic, self.days.value())
            self.table.setRowCount(min(25, len(rows)))
            for i, (_, _, props) in enumerate(rows[:25]):
                for j, keys in enumerate((("titulo", "nombre", "scientificName", "osm_id"),
                                          ("fecha", "fecha_utc", "eventDate"),
                                          ("categoria", "informe", "license", "clase"))):
                    value = next((str(props[k]) for k in keys if props.get(k)), "—")
                    item = QTableWidgetItem(value)
                    item.setToolTip(value)
                    self.table.setItem(i, j, item)
            if rows:
                self.review = source, rows, note
                self.info.setText(tr("Muestra de %d de %d geometrías. Se guardarán todas las recuperadas.")
                                  % (self.table.rowCount(), len(rows)))
                self.add.setEnabled(True)
            else:
                self.info.setText(tr("Sin resultados en la zona. Amplía el área o cambia de tema."))
        except (ToolError, ValueError, RuntimeError) as exc:
            self.info.setText(translate_text(str(exc)))
        finally:
            self.busy = False
            self.form.setEnabled(True)
            self.search.setEnabled(True)

    def publish(self):
        from ..tools.conabio_tools import _root
        if self.review and not self.busy:
            try:
                result = zone_tools.save(self.tools, *self.review, _root)
                self.info.setText(translate_text(result["message"]))
                self.review = None
                self.add.setEnabled(False)
            except (OSError, ToolError) as exc:
                self.info.setText(translate_text(str(exc)))
