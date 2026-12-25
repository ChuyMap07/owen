"""Diálogo "Importar simbología de otra capa" (como en ArcGIS Pro)."""

from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
)

from ..core import transfer
from .panel_base import RendererPanel
from ..i18n import tr


class TransferDialog(QDialog):
    """Elige la capa de origen y, si hace falta, la correspondencia de campos."""

    def __init__(self, target, candidates, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Importar simbología de otra capa"))
        self.target = target
        self.candidates = candidates
        self.mapping_combos = {}
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.source_combo = QComboBox()
        for layer in candidates:
            self.source_combo.addItem(layer.name(), layer.id())
        form.addRow(tr("Copiar la simbología de"), self.source_combo)
        layout.addLayout(form)
        self.mapping_box = QFormLayout()
        self.mapping_title = QLabel("")
        self.mapping_title.setWordWrap(True)
        layout.addWidget(self.mapping_title)
        layout.addLayout(self.mapping_box)
        self.note = RendererPanel.hint("")
        layout.addWidget(self.note)
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.source_combo.currentIndexChanged.connect(self._rebuild)
        self._rebuild()

    def source_layer(self):
        index = self.source_combo.currentIndex()
        return self.candidates[index] if 0 <= index < len(self.candidates) else None

    def _rebuild(self, *_):
        while self.mapping_box.rowCount():
            self.mapping_box.removeRow(0)
        self.mapping_combos = {}
        source = self.source_layer()
        ok = self.buttons.button(QDialogButtonBox.StandardButton.Ok)
        if source is None:
            self.mapping_title.setText(tr("No hay otra capa compatible en el proyecto."))
            ok.setEnabled(False)
            return
        ok.setEnabled(True)
        missing = transfer.missing_fields(source, self.target)
        if not missing:
            self.mapping_title.setText("")
            self.note.setText(tr("Se copian los símbolos, las etiquetas y los gráficos de la capa elegida."))
            return
        self.mapping_title.setText(tr("La capa de destino no tiene estos campos. Elige con cuál se reemplaza cada uno:"))
        self.note.setText("")
        target_fields = [field.name() for field in self.target.fields()]
        for name in missing:
            combo = QComboBox()
            combo.addItem(tr("— elegir —"), "")
            for field_name in target_fields:
                combo.addItem(field_name, field_name)
            self.mapping_box.addRow(name, combo)
            self.mapping_combos[name] = combo
            combo.currentIndexChanged.connect(self._validate)
        self._validate()

    def _validate(self, *_):
        complete = all(combo.currentData() for combo in self.mapping_combos.values())
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(complete)

    def mapping(self):
        return {name: combo.currentData() for name, combo in self.mapping_combos.items() if combo.currentData()}


class MultiTransferDialog(QDialog):
    """Elige a qué capas se copia la simbología de ``source``."""

    def __init__(self, source, candidates, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Aplicar esta simbología a otras capas"))
        self.candidates = candidates
        layout = QVBoxLayout(self)
        title = QLabel(tr("Copiar los símbolos, las etiquetas y los gráficos de «{name}» a:").format(name=source.name()))
        title.setWordWrap(True)
        layout.addWidget(title)
        self.list = QListWidget()
        for layer in candidates:
            _, missing = transfer.automatic_mapping(source, layer)
            item = QListWidgetItem(layer.name())
            if missing:
                item.setText(tr("{name} (le falta: {join})").format(name=layer.name(), join=', '.join(missing)))
                item.setToolTip(tr("Para elegir otro campo, abre esa capa y usa «Importar simbología de otra capa»."))
                item.setFlags(Qt.ItemFlag.NoItemFlags)
            else:
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Unchecked)
            self.list.addItem(item)
        self.list.itemChanged.connect(self._validate)
        layout.addWidget(self.list)
        layout.addWidget(RendererPanel.hint(tr("Reemplaza su simbología actual. Cada capa se puede deshacer desde su propio menú.")))
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self._validate()

    def selected_layers(self):
        return [layer for index, layer in enumerate(self.candidates)
                if self.list.item(index).flags() & Qt.ItemFlag.ItemIsUserCheckable
                and self.list.item(index).checkState() == Qt.CheckState.Checked]

    def _validate(self, *_):
        self.buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(bool(self.selected_layers()))
