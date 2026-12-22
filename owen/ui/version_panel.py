"""Vista local de diferencias. Sólo la confirmación agrega la capa temporal."""
from qgis.core import QgsProject
from qgis.PyQt.QtCore import QObject, Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (QAbstractItemView, QComboBox, QGridLayout, QHeaderView, QLineEdit,
                                 QMessageBox, QTableWidget, QTableWidgetItem, QSizePolicy)

from ..core.data_access import field_hint
from ..core.i18n import tr
from ..tools import version_tools as versions
from ..tools.registry import ToolError
from .automations import _Picker
from .data_hub import _row, _text

DARK_COLORS = {"alta": "#50d6b1", "baja": "#ff977a", "atributo": "#8ebeff",
               "geometria": "#efbd65", "ambos": "#d6a5ef"}


def _combo():
    picker = _Picker()
    policy = getattr(QSizePolicy, "Policy", QSizePolicy)
    picker.setSizePolicy(policy.Expanding, policy.Fixed)
    picker.setStyleSheet("QComboBox::down-arrow {image: none;}")
    picker.setSizeAdjustPolicy(getattr(QComboBox, "SizeAdjustPolicy", QComboBox).AdjustToMinimumContentsLengthWithIcon)
    picker.setMinimumContentsLength(7)
    return picker


def shown(value):
    if value is None:
        return tr("(nulo)")
    if value == "":
        return tr("(vacío)")
    return str(value)


class VersionPanel(QObject):
    def __init__(self, hub):
        super().__init__(hub)
        self.hub = hub
        self.project = QgsProject.instance()
        self.review = None
        v = hub.pages["versions"]
        v.setSpacing(8)
        controls = QGridLayout()
        self.before, self.after, self.key, self.field = [_combo() for _ in range(4)]
        for i, (title, box) in enumerate(zip(("Anterior", "Nueva", "Clave única", "Atributo"),
                                             (self.before, self.after, self.key, self.field))):
            box.setAccessibleName(tr(title))
            controls.addWidget(_text(title), i//2*2, i%2)
            controls.addWidget(box, i//2*2+1, i%2)
        v.addLayout(controls)
        self.run = hub.button("Comparar", self.compare, True)
        self.create = hub.button("Agregar cambios", self.publish)
        self.displacements = hub.button("Desplazamientos", self.open_shifts)
        v.addLayout(_row(self.run, self.create, self.displacements))
        self.metrics = []
        for _ in range(4):
            stat = _text("—")
            stat.setStyleSheet("background: %(bg_elevated)s; color: %(text_primary)s; border-radius: 6px;"
                               "padding: 7px; font-size: 12px; font-weight: bold;" % hub.colors)
            stat.setAlignment(getattr(Qt, "AlignmentFlag", Qt).AlignCenter)
            self.metrics.append(stat)
        v.addLayout(_row(*self.metrics))
        self.kind = _combo()
        self.kind.setAccessibleName(tr("Tipo de cambio"))
        self.kind.addItem(tr("Todos los cambios"), "")
        for code, (label, _) in versions.STYLES.items():
            self.kind.addItem(tr(label), code)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Buscar clave"))
        self.search.setAccessibleName(tr("Buscar clave"))
        self.search.setClearButtonEnabled(True)
        v.addLayout(_row(self.kind, self.search))
        self.grid = QTableWidget(0, 4)
        self.grid.setHorizontalHeaderLabels([tr(k) for k in ("Clave", "Cambio", "Antes", "Después")])
        self.grid.horizontalHeader().setSectionResizeMode(getattr(QHeaderView, "ResizeMode", QHeaderView).Stretch)
        self.grid.horizontalHeader().setSectionResizeMode(1, getattr(QHeaderView, "ResizeMode", QHeaderView).Fixed)
        width = max(self.grid.fontMetrics().horizontalAdvance(tr(label)) for label, _ in versions.STYLES.values())
        self.grid.setColumnWidth(1, width + 32)
        self.grid.verticalHeader().hide()
        self.grid.verticalHeader().setDefaultSectionSize(26)
        self.grid.setMinimumHeight(110)
        self.grid.setEditTriggers(getattr(QAbstractItemView, "EditTrigger", QAbstractItemView).NoEditTriggers)
        self.grid.setSelectionBehavior(getattr(QAbstractItemView, "SelectionBehavior", QAbstractItemView).SelectRows)
        self.grid.setShowGrid(False)
        v.addWidget(self.grid, 1)
        self.caption = _text("")
        v.addWidget(self.caption)
        self.kind.currentIndexChanged.connect(self.render)
        self.search.textChanged.connect(self.render)
        for pick in (self.before, self.after):
            pick.currentIndexChanged.connect(self.fields)
        self.key.currentIndexChanged.connect(self.attributes)
        self.field.currentIndexChanged.connect(self.clear)
        self.project.cleared.connect(self.clear)
        self.clear()

    def clear(self, *_):
        self.review = None
        self.create.setEnabled(False)
        self.grid.setRowCount(0)
        self.search.clear()
        self.kind.setCurrentIndex(0)
        self.caption.setText(tr("Se revisan todas las filas y la geometría exacta cuando existe."))
        self.stats(None)

    def stats(self, counts):
        values = ["—"] * 4
        if counts:
            values = [counts["alta"], counts["baja"], sum(counts[k] for k in ("atributo", "geometria", "ambos")),
                      counts["iguales"]]
        for widget, label, value in zip(self.metrics, ("Altas", "Bajas", "Modificados", "Sin cambios"), values):
            widget.setText("%s  %s" % (tr(label), value))

    def refresh(self):
        layers = sorted((l.name(), l.id()) for l in self.project.mapLayers().values() if versions.supported(l))
        for index, box in enumerate((self.before, self.after)):
            previous = box.currentData()
            box.blockSignals(True)
            box.clear()
            for name, lid in layers:
                suffix = " · " + lid[-6:] if len(self.project.mapLayersByName(name)) > 1 else ""
                box.addItem(name + suffix, lid)
            box.setCurrentIndex(box.findData(previous) if previous and box.findData(previous) >= 0 else index)
            box.blockSignals(False)
        self.fields()
        if len(layers) < 2:
            self.hub.message(versions.LAYERS, True)

    def fields(self, *_):
        self.clear()
        self.common = []
        a, b = [self.project.mapLayer(box.currentData() or "") for box in (self.before, self.after)]
        if versions.supported(a) and versions.supported(b) and a.id() != b.id():
            right = versions.columns(b)
            self.common = [name for name, typ in versions.columns(a).items() if right.get(name) == typ]
        self.key.blockSignals(True)
        self.key.clear()
        self.key.addItems(self.common)
        hint = field_hint(self.common, ["cvegeo", "folio", "clave", "codigo", "code", "uuid"])
        self.key.setCurrentIndex(self.key.findText(hint) if hint else -1)
        self.key.blockSignals(False)
        self.attributes()

    def attributes(self, *_):
        self.clear()
        self.field.clear()
        self.field.addItems([k for k in self.common if k != self.key.currentText()])
        if self.field.count() != 1:
            self.field.setCurrentIndex(-1)

    def args(self):
        return dict(before=self.before.currentData(), after=self.after.currentData(),
                    key=self.key.currentText(), field=self.field.currentText())

    def open_shifts(self):
        from .shift_dialog import ShiftDialog
        args = self.args()
        args.pop("field")
        if not args["before"] or not args["after"] or args["before"] == args["after"]:
            raise ToolError(versions.LAYERS)
        if not args["key"]:
            from ..tools.shift_tools import KEY
            raise ToolError(KEY)
        window = ShiftDialog(self.hub, args)
        try:
            if (window.exec() if hasattr(window, "exec") else window.exec_()):
                self.hub.message(window.result_message)
        finally:
            window.deleteLater()

    def compare(self):
        self.clear()
        args = self.args()
        if not args["before"] or not args["after"] or args["before"] == args["after"]:
            raise ToolError(versions.LAYERS)
        if not args["key"] or not args["field"]:
            raise ToolError(versions.FIELDS)
        self.review = versions.snapshot(self.project, args)
        report, changes = self.review[:2]
        self.stats(report["counts"])
        self.create.setEnabled(bool(changes))
        self.render()
        self.hub.message("\n".join(report["message"].splitlines()[1:]))

    def render(self, *_):
        if self.review is None:
            return
        category = self.kind.currentData()
        needle = self.search.text().casefold()
        matches = [r for r in self.review[1] if (not category or category == r.status)
                   and needle in str(r.key).casefold()]
        self.grid.setRowCount(min(100, len(matches)))
        for i, row in enumerate(matches[:100]):
            name, color = versions.STYLES[row.status]
            items = (row.key, tr(name), "—" if row.status == "alta" else shown(row.old),
                     "—" if row.status == "baja" else shown(row.new))
            for j, value in enumerate(items):
                item = QTableWidgetItem(str(value))
                if j == 1:
                    if self.hub.colors["dark"]:
                        color = DARK_COLORS[row.status]
                    item.setTextAlignment(getattr(Qt, "AlignmentFlag", Qt).AlignCenter)
                    item.setForeground(QColor(color))
                self.grid.setItem(i, j, item)
        self.caption.setText(tr("Vista local · %d de %d coincidencias. Los filtros sólo afectan esta vista.")
                             % (self.grid.rowCount(), len(matches)))

    def confirm(self, n):
        buttons = getattr(QMessageBox, "StandardButton", QMessageBox)
        return QMessageBox.question(self.hub, tr("Agregar cambios"),
                                    tr("¿Crear una capa temporal con los %d cambios, sus claves y valores?") % n,
                                    buttons.Yes | buttons.No, buttons.No) == buttons.Yes

    def publish(self):
        reviewed, args = self.review, self.args()
        if not reviewed or not reviewed[1] or not self.confirm(len(reviewed[1])):
            return
        try:
            if self.review is not reviewed or self.args() != args or self.hub.busy():
                raise ToolError(versions.STALE)
            result = versions.add_changes(self.hub.tools, args, reviewed)
        finally:
            self.clear()
        self.hub.message(result["message"].splitlines()[-1])
