"""Editor de esquemas de color: partes continuas y discretas con peso, como en ArcGIS Pro."""

from qgis.PyQt.QtCore import QSize, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPixmap
from qgis.PyQt.QtWidgets import (
    QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGridLayout, QLabel, QLineEdit, QListView,
    QListWidget, QListWidgetItem, QPushButton, QVBoxLayout,
)
from qgis.core import QgsStyle, QgsSymbolLayerUtils
from qgis.gui import QgsColorDialog

from ..core import color_schemes as cs
from ..i18n import tr

PREVIEW = QSize(360, 26)


class ColorSchemeDialog(QDialog):
    """``ramp()`` devuelve el esquema editado; si se escribió un nombre, también queda guardado en el estilo."""

    def __init__(self, ramp=None, can_apply=True, style=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Editor de esquemas de color"))
        self.can_apply = can_apply
        self.symbol_style = style or QgsStyle.defaultStyle()
        self.saved_name = ""
        self._loading = False
        self._color_row = 0
        try:
            self.parts = cs.parts_from_ramp(ramp)
        except ValueError:  # sin rampa o con colores aleatorios: se empieza de cero
            self.parts = []
        self.parts = self.parts or [cs.new_part(["#ffffcc", "#253494"], weight=100)]

        layout = QVBoxLayout(self)
        self.preview = QLabel()
        self.preview.setMinimumWidth(1)
        self.preview.setScaledContents(True)
        layout.addWidget(self.preview)
        layout.addWidget(QLabel(tr("Partes, en orden:")))
        self.part_list = QListWidget()
        self.part_list.setIconSize(QSize(120, 16))
        self.part_list.setMaximumHeight(130)
        self.part_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.part_list.currentRowChanged.connect(self._show_part)
        layout.addWidget(self.part_list)
        layout.addLayout(self._row(
            (tr("Agregar"), self.add_part), (tr("Quitar"), self.remove_part), ("↑", lambda: self.move_part(-1)),
            ("↓", lambda: self.move_part(1)), (tr("Pesos iguales"), self.even_weights), (tr("Invertir"), self.reverse),
        ))
        form = QFormLayout()
        self.kind = QComboBox()
        for key, name in cs.KINDS.items():
            self.kind.addItem(name, key)
        self.space = QComboBox()
        for key, name in cs.SPACES.items():
            self.space.addItem(name, key)
        self.weight = QDoubleSpinBox()
        self.weight.setRange(0.01, 100000)
        form.addRow(tr("Tipo"), self.kind)
        form.addRow(tr("Mezcla"), self.space)
        form.addRow(tr("Peso"), self.weight)
        layout.addLayout(form)
        for signal in (self.kind.currentIndexChanged, self.space.currentIndexChanged, self.weight.valueChanged):
            signal.connect(self._store_options)
        layout.addWidget(QLabel(tr("Colores de la parte (doble clic para cambiar, arrastra para ordenar):")))
        self.color_list = QListWidget()
        self.color_list.setFlow(QListView.Flow.LeftToRight)
        self.color_list.setWrapping(True)
        self.color_list.setIconSize(QSize(24, 24))
        self.color_list.setMaximumHeight(90)
        self.color_list.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.color_list.itemDoubleClicked.connect(self._edit_color)
        self.color_list.model().rowsMoved.connect(lambda *_: self._store_colors())
        layout.addWidget(self.color_list)
        self.color_list.currentRowChanged.connect(self._show_position)
        layout.addLayout(self._row((tr("Agregar color…"), self._ask_color), (tr("Quitar color"), self.remove_color),
                                   (tr("Repartir"), self.even_colors)))
        self.position = QDoubleSpinBox()
        self.position.setRange(0, 100)
        self.position.setDecimals(1)
        self.position.setSuffix(" %")
        self.position.setToolTip(tr("Lugar del color dentro de su parte. El primero va en 0 % y el último en 100 %."))
        self.position.valueChanged.connect(self._store_position)
        position_form = QFormLayout()
        position_form.addRow(tr("Posición del color"), self.position)
        layout.addLayout(position_form)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(tr("Opcional") if can_apply else tr("Necesario"))
        save_form = QFormLayout()
        save_form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        save_form.addRow(tr("Guardar en el estilo como"), self.name_edit)
        layout.addLayout(save_form)
        self.notice = QLabel("")
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._refresh(0)

    def _row(self, *actions):
        """Botones de tres en tres, para que quepan en el panel."""
        row = QGridLayout()
        for index, (text, slot) in enumerate(actions):
            button = QPushButton(text)
            button.setAutoDefault(False)
            button.clicked.connect(lambda _checked=False, slot=slot: slot())
            row.addWidget(button, index // 3, index % 3)
        return row

    def ramp(self):
        return cs.build_ramp(self.parts)

    # -- partes ----------------------------------------------------------------------
    def _part_text(self, part):
        return tr("{v} · {v2} colores · peso {v3:g}").format(v=cs.KINDS[part['kind']], v2=len(part['colors']), v3=part['weight'])

    def _refresh(self, row=None):
        row = self.part_list.currentRow() if row is None else row
        self._loading = True
        self.part_list.clear()
        for part in self.parts:
            icon = QgsSymbolLayerUtils.colorRampPreviewIcon(cs.build_ramp([part]), self.part_list.iconSize())
            self.part_list.addItem(QListWidgetItem(icon, self._part_text(part)))
        self._loading = False
        self.part_list.setCurrentRow(max(0, min(row, len(self.parts) - 1)))
        self.preview.setPixmap(QgsSymbolLayerUtils.colorRampPreviewPixmap(self.ramp(), PREVIEW))

    def _current(self):
        row = self.part_list.currentRow()
        return self.parts[row] if 0 <= row < len(self.parts) else None

    def _show_part(self, _row):
        part = self._current()
        if self._loading or part is None:
            return
        self._loading = True
        self.kind.setCurrentIndex(self.kind.findData(part["kind"]))
        self.space.setCurrentIndex(self.space.findData(part["space"]))
        self.space.setEnabled(part["kind"] == cs.CONTINUOUS)
        self.weight.setValue(part["weight"])
        self.color_list.clear()
        for color in part["colors"]:
            self._add_color_item(color)
        self.color_list.setCurrentRow(max(0, min(self._color_row, len(part["colors"]) - 1)))
        self._loading = False
        self._show_position()

    def _show_position(self, *_):
        part, row = self._current(), self.color_list.currentRow()
        if self._loading or part is None:
            return
        movable = part["kind"] == cs.CONTINUOUS and 0 < row < len(part["colors"]) - 1
        self._color_row = max(0, row)
        self._loading = True
        self.position.setEnabled(movable)
        self.position.setValue(100 * cs.positions(part)[row] if part["kind"] == cs.CONTINUOUS and row >= 0 else 0)
        self._loading = False

    def _store_position(self, value):
        part, row = self._current(), self.color_list.currentRow()
        if self._loading or part is None or not 0 < row < len(part["colors"]) - 1:
            return
        cs.move_color(part, row, value / 100)
        self._refresh()

    def even_colors(self):
        self._current()["positions"] = None
        self._refresh()

    def _store_options(self, *_):
        part = self._current()
        if self._loading or part is None:
            return
        part.update(kind=self.kind.currentData(), space=self.space.currentData(), weight=self.weight.value())
        self._refresh()

    def add_part(self):
        current = self._current()
        start = current["colors"][-1] if current else QColor("#ffffff")
        row = self.part_list.currentRow() + 1
        self.parts.insert(row, cs.new_part([start, "#ffffff"], weight=current["weight"] if current else 100))
        self._refresh(row)

    def remove_part(self):
        if len(self.parts) > 1:
            del self.parts[self.part_list.currentRow()]
            self._refresh()

    def move_part(self, step):
        row = self.part_list.currentRow()
        if 0 <= row + step < len(self.parts):
            self.parts.insert(row + step, self.parts.pop(row))
            self._refresh(row + step)

    def even_weights(self):
        for part in self.parts:
            part["weight"] = 1.0
        self._refresh()

    def reverse(self):
        self.parts = cs.reverse_parts(self.parts)
        self._refresh()

    # -- colores ---------------------------------------------------------------------
    def _add_color_item(self, color):
        item = QListWidgetItem()
        self._paint_item(item, color)
        self.color_list.addItem(item)

    @staticmethod
    def _paint_item(item, color):
        pixmap = QPixmap(24, 24)
        pixmap.fill(color)
        item.setIcon(QIcon(pixmap))
        item.setToolTip(color.name())
        item.setData(Qt.ItemDataRole.UserRole, QColor(color))

    def _store_colors(self):
        part = self._current()
        if self._loading or part is None:
            return
        part["colors"] = [QColor(self.color_list.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(self.color_list.count())]
        self._refresh()

    def _edit_color(self, item):
        color = QgsColorDialog.getColor(item.data(Qt.ItemDataRole.UserRole), self, tr("Color"), True)
        if color.isValid():
            self._paint_item(item, color)
            self._store_colors()

    def _ask_color(self):
        color = QgsColorDialog.getColor(self._current()["colors"][max(0, self.color_list.currentRow())], self, tr("Color nuevo"), True)
        if color.isValid():
            self.add_color(color)

    def add_color(self, color):
        row = self.color_list.currentRow()
        cs.insert_color(self._current(), row, color)
        self._color_row = row + 1
        self._refresh()

    def remove_color(self):
        if self.color_list.count() > 1 and self.color_list.currentRow() >= 0:
            cs.remove_color(self._current(), self.color_list.currentRow())
            self._refresh()

    # -- guardar ---------------------------------------------------------------------
    def accept(self):
        name = self.name_edit.text().strip()
        if not name and not self.can_apply:
            self.notice.setText(tr("⚠ Esta simbología no usa un esquema de color: escribe un nombre para guardarlo."))
            return
        if name:
            if name in self.symbol_style.colorRampNames():
                self.notice.setText(tr("⚠ Ya existe un esquema llamado «{name}». Escribe otro nombre.").format(name=name))
                return
            if not self.symbol_style.addColorRamp(name, self.ramp(), True):
                self.notice.setText(tr("⚠ QGIS no pudo guardar el esquema."))
                return
            self.saved_name = name
        super().accept()
