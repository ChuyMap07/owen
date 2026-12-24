"""Pestaña "Efectos": efectos geométricos de línea al estilo de ArcGIS Pro."""

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QListWidget, QPushButton, QToolButton, QVBoxLayout,
    QWidget,
)

# nombre, tipo CIM, [(clave, etiqueta, valor inicial, mínimo, máximo)]
EFFECTS = [
    ("Onda", "CIMGeometricEffectWave", [("amplitude", "Amplitud (pt)", 2, 0, 100), ("period", "Periodo (pt)", 3, 0.1, 500)]),
    ("Onda aleatoria (trazo a mano)", "CIMGeometricEffectWave", [("amplitude", "Amplitud (pt)", 1, 0, 100), ("period", "Periodo (pt)", 8, 0.1, 500), ("seed", "Semilla", 1, 0, 100000)]),
    ("Recorte", "CIMGeometricEffectCut", [("beginCut", "Inicio (pt)", 1, 0, 500), ("endCut", "Final (pt)", 1, 0, 500)]),
    ("Extensión", "CIMGeometricEffectExtension", [("length", "Longitud (pt)", 5, 0, 500)]),
    ("Mover", "CIMGeometricEffectMove", [("offsetX", "X (pt)", 1, -500, 500), ("offsetY", "Y (pt)", -1, -500, 500)]),
    ("Rotar", "CIMGeometricEffectRotate", [("angle", "Ángulo (°)", 15, -360, 360)]),
    ("Invertir", "CIMGeometricEffectReverse", []),
    ("Zigzag (aprox.)", "CIMGeometricEffectJog", [("angle", "Ángulo (°)", 225, 0, 360), ("length", "Longitud (pt)", 20, 0, 500), ("position", "Posición (%)", 50, 0, 100)]),
    ("Escala", "CIMGeometricEffectScale", [("XScaleFactor", "Factor X", 1.15, 0.01, 50), ("YScaleFactor", "Factor Y", 1.15, 0.01, 50)]),
    ("Buffer", "CIMGeometricEffectBuffer", [("size", "Tamaño (pt)", 1, 0, 500)]),
    ("Cónico", "CIMGeometricEffectTaperedPolygon", [("fromWidth", "Ancho inicial (pt)", 0, 0, 500), ("toWidth", "Ancho final (pt)", 1, 0, 500)]),
    ("Donut (polígonos)", "CIMGeometricEffectDonut", [("width", "Ancho (pt)", 2, 0, 500)]),
    ("Mover tangente (inicio)", "CIMGeometricEffectOffsetTangent", [("offset", "Distancia (pt)", 5, -500, 500)]),
    ("Flecha (líneas)", "CIMGeometricEffectArrow", [("width", "Ancho (pt)", 5, 0.1, 500)]),
    ("Envolvente cerrada (líneas)", "CIMGeometricEffectEnclosingPolygon", []),
    ("Suprimir", "CIMGeometricEffectSuppress", []),
]


# Valores fijos que no se editan en el panel (el CIM los guarda como texto).
FIXED = {"Onda aleatoria (trazo a mano)": {"waveform": "Random"}}
LAYER_KEY = "symbolLayer"  # no es del CIM: capa del símbolo que recibe el efecto


class EffectsPanel(QWidget):
    """Lista ordenada de efectos. Emite ``applyRequested(lista)`` y ``clearRequested()``."""

    applyRequested = pyqtSignal(list)
    clearRequested = pyqtSignal()

    def __init__(self, catalog=None, hint="Para capas de líneas y polígonos.", parent=None):
        super().__init__(parent)
        self.catalog = catalog if catalog is not None else EFFECTS
        layout = QVBoxLayout(self)
        self.combo = QComboBox()
        self.combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.combo.setMinimumContentsLength(15)
        for name, _kind, _params in self.catalog:
            self.combo.addItem(name)
        self.combo.currentIndexChanged.connect(self._rebuild_params)
        layout.addWidget(self.combo)
        self.target = QComboBox()
        self.target.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.target.setToolTip("Capa del símbolo que recibe el efecto")
        self.target.setVisible(False)
        layout.addWidget(self.target)
        self.form = QFormLayout()
        self.form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        layout.addLayout(self.form)
        self.spins = {}
        add = QPushButton("Añadir")
        add.setToolTip("Añadir el efecto al final de la lista")
        add.clicked.connect(self.add_effect)
        self.change_button = QPushButton("Cambiar")
        self.change_button.setToolTip("Guardar estos valores en el efecto seleccionado")
        self.change_button.clicked.connect(self.change_selected)
        remove = QPushButton("Quitar")
        remove.clicked.connect(self.remove_selected)
        edit_row = QHBoxLayout()
        edit_row.addWidget(add)
        edit_row.addWidget(self.change_button)
        edit_row.addWidget(remove)
        layout.addLayout(edit_row)
        self.list = QListWidget()
        self.list.currentRowChanged.connect(self._show_effect)
        layout.addWidget(self.list)
        row = QHBoxLayout()
        for text, slot in (("Aplicar", self._apply), ("Quitar todos", self.clearRequested.emit)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        for text, tip, step in (("↑", "Subir: se aplica antes", -1), ("↓", "Bajar: se aplica después", 1)):
            button = QToolButton()
            button.setText(text)
            button.setToolTip(tip)
            button.clicked.connect(lambda _checked=False, step=step: self.move_selected(step))
            row.addWidget(button)
        layout.addLayout(row)
        self.status = QLabel(hint)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        layout.addStretch(1)
        self._rebuild_params()

    def _rebuild_params(self, *_):
        while self.form.rowCount():
            self.form.removeRow(0)
        self.spins = {}
        for key, label, value, low, high in self.catalog[self.combo.currentIndex()][2]:
            spin = QDoubleSpinBox()
            spin.setRange(low, high)
            spin.setDecimals(2)
            spin.setValue(value)
            self.form.addRow(label, spin)
            self.spins[key] = spin

    def set_symbol_layers(self, names):
        """Capas del símbolo, de abajo hacia arriba. Con una sola no hace falta elegir."""
        current = self.target.currentData()
        self.target.clear()
        self.target.addItem("Todas las capas del símbolo", None)
        for index in reversed(range(len(names))):  # la de arriba primero, como en ArcGIS Pro
            self.target.addItem(names[index], index)
        self.target.setCurrentIndex(max(0, self.target.findData(current)) if current is not None else 0)
        self.target.setVisible(len(names) > 1)

    def _form_effect(self):
        name, kind, _ = self.catalog[self.combo.currentIndex()]
        effect = {"type": kind, **FIXED.get(name, {}), **{key: spin.value() for key, spin in self.spins.items()}}
        if self.target.currentData() is not None:
            effect[LAYER_KEY] = self.target.currentData()
        return effect

    def _catalog_index(self, effect):
        random_wave = str(effect.get("waveform", "")).endswith("Random")
        return next((i for i, (name, kind, _) in enumerate(self.catalog)
                     if kind == effect.get("type") and (name in FIXED) == random_wave), -1)

    def _text(self, effect):
        index = self._catalog_index(effect)
        name = self.catalog[index][0] if index >= 0 else effect.get("type", "?")
        numbers = ", ".join(f"{k}={v:g}" for k, v in effect.items()
                            if k != LAYER_KEY and isinstance(v, (int, float)) and not isinstance(v, bool))
        layer = effect.get(LAYER_KEY)
        return ((f"[Capa {layer + 1}] " if layer is not None else "") + name + " " + numbers).strip()

    def _put(self, row, effect):
        self.list.item(row).setText(self._text(effect))
        self.list.item(row).setData(Qt.ItemDataRole.UserRole, dict(effect))

    def add_effect(self):
        self.list.addItem("")
        self._put(self.list.count() - 1, self._form_effect())

    def change_selected(self):
        row = self.list.currentRow()
        if row < 0:
            self.show_message("Selecciona en la lista el efecto que quieres cambiar.")
            return
        old = self.list.item(row).data(Qt.ItemDataRole.UserRole)
        new = self._form_effect()
        if self._catalog_index(old) == self.combo.currentIndex():  # conserva las opciones que el panel no muestra
            new = {**{k: v for k, v in old.items() if k != LAYER_KEY}, **new}
        self._put(row, new)

    def move_selected(self, step):
        row = self.list.currentRow()
        if row < 0 or not 0 <= row + step < self.list.count():
            return
        item = self.list.takeItem(row)
        self.list.insertItem(row + step, item)
        self.list.setCurrentRow(row + step)

    def _show_effect(self, row):
        """Lleva el efecto seleccionado al formulario para poder cambiarlo."""
        effect = self.list.item(row).data(Qt.ItemDataRole.UserRole) if row >= 0 else None
        index = self._catalog_index(effect) if effect else -1
        if index < 0:
            return
        self.combo.setCurrentIndex(index)
        for key, spin in self.spins.items():
            if isinstance(effect.get(key), (int, float)):
                spin.setValue(effect[key])
        self.target.setCurrentIndex(max(0, self.target.findData(effect[LAYER_KEY])) if LAYER_KEY in effect else 0)

    def remove_selected(self):
        for item in self.list.selectedItems():
            self.list.takeItem(self.list.row(item))

    def set_effects(self, effects):
        self.list.clear()
        for effect in effects:
            self.list.addItem("")
            self._put(self.list.count() - 1, effect)

    def effects(self):
        return [self.list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.list.count())]

    def _apply(self):
        self.applyRequested.emit(self.effects())

    def show_message(self, text):
        self.status.setText(text)
