"""Desplazamientos entre dos inventarios puntuales seleccionados en Datos y conexiones."""
from qgis.core import QgsProject
from qgis.PyQt.QtWidgets import (QAbstractItemView, QDialog, QDoubleSpinBox, QHeaderView,
                                 QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)
from ..core.i18n import tr, translate_text
from ..tools import shift_tools as shifts
from ..tools.registry import ToolError
from . import icons, theme
from .widgets import DialogHead, finish
from .data_hub import _row, _text


class ShiftDialog(QDialog):
    def __init__(self, hub, args):
        super().__init__(hub)
        self.hub = hub
        self.args = args
        self.review = None
        self.result_message = ""
        self.setObjectName("OwenShift")
        self.setWindowTitle(tr("Desplazamientos"))
        self.setStyleSheet(theme.dialog_qss(hub.colors, self.objectName()) + """
            QTableWidget {background: %(bg_field)s; color: %(text_primary)s; border: 1px solid %(border_subtle)s;}
            QHeaderView::section {color: %(text_secondary)s; background: %(bg_elevated)s; padding: 6px; border: none;}
        """ % hub.colors)
        self.resize(650, 425)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(11)
        layout.addWidget(DialogHead(hub.colors, icons.ruler_icon, tr("Medir desplazamientos")))
        project = QgsProject.instance()
        before, after = [shifts.versions.resolve(project, args[k]) for k in ("before", "after")]
        pair = _text("")
        pair.setText("%s → %s   ·   %s" % (before.name(), after.name(), args["key"]))
        layout.addWidget(pair)
        self.threshold = QDoubleSpinBox()
        self.threshold.setDecimals(3)
        self.threshold.setRange(0, 999999999)
        self.threshold.setSuffix(" m")
        self.threshold.setAccessibleName(tr("Umbral en metros"))
        run = QPushButton(tr("Medir"))
        run.clicked.connect(self.measure)
        self.threshold.setMaximumWidth(165)
        layout.addLayout(_row(_text("Distancias mayores que"), self.threshold, run))
        self.info = _text("")
        layout.addWidget(self.info)
        self.grid = QTableWidget(0, 5)
        self.grid.setHorizontalHeaderLabels([tr(k) for k in ("Clave", "Distancia (m)", "Este (m)", "Norte (m)", "Azimut (°)")])
        self.grid.setEditTriggers(getattr(QAbstractItemView, "EditTrigger", QAbstractItemView).NoEditTriggers)
        self.grid.verticalHeader().hide()
        self.grid.horizontalHeader().setSectionResizeMode(getattr(QHeaderView, "ResizeMode", QHeaderView).Stretch)
        self.grid.setShowGrid(False)
        layout.addWidget(self.grid, 1)
        layout.addWidget(_text("Hasta 100 filas, de mayor a menor distancia XY. El azimut parte del norte de la cuadrícula."))
        close = QPushButton(tr("Cancelar"))
        close.clicked.connect(self.reject)
        self.add = QPushButton()
        self.add.setAutoDefault(False)
        theme.set_class(self.add, "primary")
        self.add.clicked.connect(self.publish)
        layout.addLayout(_row(close, self.add))
        self.threshold.valueChanged.connect(self.clear)
        project.cleared.connect(self.reject)
        finish(self, hub.colors, ((run, icons.ruler_icon),))
        self.clear()

    def clear(self, *_):
        self.review = None
        self.grid.setRowCount(0)
        self.info.setText(tr("Se usan todos los puntos con clave compartida. La altura no interviene."))
        self.add.setEnabled(False)
        self.add.setText(tr("Agregar líneas temporales"))

    def measure(self):
        self.clear()
        self.args["threshold_m"] = self.threshold.value()
        try:
            self.review = shifts.inspect(QgsProject.instance(), **self.args)
        except ToolError as exc:
            self.info.setText(translate_text(str(exc)))
            return
        report, moves, _ = self.review
        self.info.setText(translate_text(report["message"]))
        self.grid.setRowCount(min(100, len(moves)))
        for i, move in enumerate(moves[:100]):
            self.grid.setItem(i, 0, QTableWidgetItem(str(move.key)))
            for j, value in enumerate((move.distance, move.east, move.north, move.azimuth), 1):
                self.grid.setItem(i, j, QTableWidgetItem(format(value, ".8g")))
        if moves:
            self.add.setText(tr("Agregar todas las líneas · %d") % len(moves))
            self.add.setEnabled(True)

    def publish(self):
        if not self.review or not self.review[1] or self.hub.busy():
            return
        try:
            result = shifts.draw(self.hub.tools, self.args, self.review)
        except ToolError as exc:
            self.clear()
            self.info.setText(translate_text(str(exc)))
            return
        self.result_message = result["message"].splitlines()[-1]
        self.accept()
