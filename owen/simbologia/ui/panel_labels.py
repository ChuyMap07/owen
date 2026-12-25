"""Pestaña "Etiquetas": etiquetado al estilo de ArcGIS Pro sobre el etiquetado nativo de QGIS."""

from qgis.PyQt.QtCore import pyqtSignal
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from qgis.core import QgsApplication
from qgis.gui import QgsExpressionBuilderDialog, QgsFieldExpressionWidget, QgsFontButton

from ..compat import dialog_accepted, exec_dialog
from .inline import ask
from ..core import labels
from ..i18n import tr


# Opciones que vienen de un .lyrx y no tienen control propio: se conservan al reaplicar.
KEPT_OPTIONS = ("stack", "truncate", "cim_placement", "callout")
DEFAULT_CLASS_NAME = tr("Clase 1")


class LabelsPanel(QWidget):
    """Clases de etiqueta de la capa: los controles editan la clase elegida en ``class_combo``.

    Emite ``changed`` al editar. ``config()`` devuelve ``None`` si las etiquetas están apagadas, un dict si hay
    una sola clase sin filtro (etiquetado simple) o la lista de clases (etiquetado por reglas).
    """

    changed = pyqtSignal()
    keyTableRequested = pyqtSignal()

    def __init__(self, canvas=None, parent=None):
        super().__init__(parent)
        self._loading = False
        self.kind = "point"
        self.layer = None
        self._classes = [{}]
        self._current = 0
        self._kept = {}
        layout = QVBoxLayout(self)
        self.enabled = QCheckBox(tr("Etiquetar esta capa"))
        layout.addWidget(self.enabled)
        layout.addWidget(self._classes_group())
        form = QFormLayout()
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.expression = QgsFieldExpressionWidget()
        form.addRow(tr("Expresión"), self.expression)
        self.font_button = QgsFontButton()
        self.font_button.setDialogTitle(tr("Formato del texto"))
        if canvas is not None:
            self.font_button.setMapCanvas(canvas)
        self.font_button.setTextFormat(labels.default_format())
        form.addRow(QLabel(tr("Texto")))
        form.addRow(self.font_button)
        self.min_scale = QDoubleSpinBox()
        self.max_scale = QDoubleSpinBox()
        for spin, tip in ((self.min_scale, tr("1 : (más lejos). 0 = sin límite")), (self.max_scale, tr("1 : (más cerca). 0 = sin límite"))):
            spin.setRange(0, 1e9)
            spin.setDecimals(0)
            spin.setSingleStep(1000)
            spin.setToolTip(tip)
        form.addRow(tr("Escala mínima 1:"), self.min_scale)
        form.addRow(tr("Escala máxima 1:"), self.max_scale)
        self.overlap = QCheckBox(tr("Permitir etiquetas superpuestas"))
        self.curved = QCheckBox(tr("Etiquetas curvas (líneas)"))
        form.addRow(self.overlap)
        form.addRow(self.curved)
        layout.addLayout(form)
        layout.addWidget(self._maplex_group())
        self.note = QLabel("")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        layout.addStretch(1)
        for signal in (
            self.enabled.toggled, self.expression.fieldChanged, self.font_button.changed,
            self.min_scale.valueChanged, self.max_scale.valueChanged, self.overlap.toggled, self.curved.toggled,
        ):
            signal.connect(self._emit)

    def _classes_group(self):
        group = QGroupBox(tr("Clase de etiqueta"))
        box = QVBoxLayout(group)
        line = QHBoxLayout()
        self.class_combo = QComboBox()
        self.class_combo.addItem(DEFAULT_CLASS_NAME)
        self.class_combo.currentIndexChanged.connect(self._on_class_selected)
        line.addWidget(self.class_combo, 1)

        def button(icon, tip, slot):
            tool = QToolButton()
            tool.setIcon(QgsApplication.getThemeIcon(icon))
            tool.setToolTip(tip)
            tool.clicked.connect(lambda *_: slot())
            line.addWidget(tool)
            return tool

        button("/symbologyAdd.svg", tr("Crear clase (copia el formato de la actual)"), self.add_class)
        button("/mActionToggleEditing.svg", tr("Cambiar el nombre de la clase"), self._ask_name)
        self.remove_button = button("/symbologyRemove.svg", tr("Quitar clase"), self.remove_class)
        box.addLayout(line)
        self.class_enabled = QCheckBox(tr("Etiquetar esta clase"))
        self.class_enabled.setChecked(True)
        self.class_enabled.toggled.connect(self._emit)
        box.addWidget(self.class_enabled)
        query = QHBoxLayout()
        self.filter = QLineEdit()
        self.filter.setPlaceholderText(tr("Consulta: vacía = todas las entidades"))
        self.filter.setToolTip(tr("Solo se etiquetan con esta clase las entidades que cumplen la consulta. "
                               "ELSE = las que no cumplen la de ninguna otra clase."))
        self.filter.editingFinished.connect(self._on_filter_edited)
        query.addWidget(self.filter, 1)
        edit = QToolButton()
        edit.setIcon(QgsApplication.getThemeIcon("/mIconExpression.svg"))
        edit.setToolTip(tr("Editar la consulta"))
        edit.clicked.connect(lambda *_: self._edit_filter())
        query.addWidget(edit)
        box.addLayout(query)
        return group

    # -- clases -----------------------------------------------------------------------------
    def _on_filter_edited(self):
        # editingFinished también llega al perder el foco sin cambios.
        if self.filter.text().strip() != self._classes[self._current].get("filter", ""):
            self._emit()

    def _edit_filter(self):
        if self.layer is None:
            return
        dialog = QgsExpressionBuilderDialog(self.layer, self.filter.text(), self, "generic")
        dialog.setWindowTitle(tr("Consulta de la clase"))
        if dialog_accepted(exec_dialog(dialog)):
            self.set_filter(dialog.expressionText())

    def set_filter(self, text):
        self.filter.setText(text)
        self._on_filter_edited()

    def _try_store(self):
        """Guarda los controles en la clase actual; si algo no es válido lo avisa y devuelve ``False``."""
        try:
            self._store()
        except labels.LabelError as error:
            self.note.setText(f"⚠ {error}")
            return False
        return True

    def _on_class_selected(self, index):
        if self._loading or index < 0 or index == self._current:
            return
        if not self._try_store():
            self._refresh_combo()
            return
        self._show_class(index)

    def _refresh_combo(self):
        previous, self._loading = self._loading, True
        try:
            self.class_combo.clear()
            self.class_combo.addItems([item.get("name") or tr("Clase {v}").format(v=i + 1) for i, item in enumerate(self._classes)])
            self.class_combo.setCurrentIndex(self._current)
            self.remove_button.setEnabled(len(self._classes) > 1)
        finally:
            self._loading = previous

    def _show_class(self, index):
        self._current = index
        self._refresh_combo()
        self._load_class(self._classes[index])

    def add_class(self, name=None):
        """Crea una clase con la expresión y el formato de la actual, sin filtro, y la deja elegida."""
        if not self._try_store():
            return False
        used = {item.get("name") for item in self._classes}
        number = len(self._classes) + 1
        while tr("Clase {number}").format(number=number) in used:
            number += 1
        self._classes.append(dict(self._classes[self._current], name=name or tr("Clase {number}").format(number=number), filter="", enabled=True))
        self._show_class(len(self._classes) - 1)
        self._emit()
        return True

    def remove_class(self):
        if len(self._classes) < 2:
            return
        del self._classes[self._current]
        self._show_class(min(self._current, len(self._classes) - 1))
        self._emit()

    def _ask_name(self):
        ask(self, tr("Clase de etiqueta"), tr("Nombre"), lambda name: name.strip() and self.rename_class(name.strip()),
            self.class_combo.currentText())

    def rename_class(self, name):
        self._classes[self._current]["name"] = name
        self._refresh_combo()
        self._emit()

    @staticmethod
    def _mm_spin(maximum=100.0, tip=""):
        spin = QDoubleSpinBox()
        spin.setRange(0, maximum)
        spin.setDecimals(1)
        spin.setSuffix(" mm")
        spin.setSpecialValueText(tr("No"))
        spin.setToolTip(tip)
        return spin

    def _maplex_group(self):
        """Opciones de ubicación de Maplex con equivalente nativo en QGIS (fase 10)."""
        group = QGroupBox(tr("Ubicación (Maplex)"))
        form = QFormLayout(group)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.priority = QSpinBox()
        self.priority.setRange(0, 10)
        self.priority.setValue(5)
        self.priority.setToolTip(tr("Prioridad de la clase al resolver choques (10 = la más importante)."))
        form.addRow(tr("Prioridad"), self.priority)
        self.weight = QSpinBox()
        self.weight.setRange(0, 1000)
        self.weight.setSingleStep(100)
        self.weight.setValue(500)
        self.weight.setToolTip(tr("Peso de entidad: 0 = la etiqueta puede tapar las entidades; 1000 = evitar taparlas."))
        form.addRow(tr("Peso de entidad"), self.weight)
        self.label_buffer = QSpinBox()
        self.label_buffer.setRange(0, 500)
        self.label_buffer.setSuffix(" %")
        self.label_buffer.setToolTip(tr("Espacio libre alrededor de cada etiqueta, en % del alto del texto (QGIS 3.38+)."))
        form.addRow(tr("Búfer de etiqueta"), self.label_buffer)
        self.duplicates = QCheckBox(tr("Quitar etiquetas duplicadas"))
        self.duplicates_distance = self._mm_spin(500, tr("Distancia mínima entre etiquetas con el mismo texto (QGIS 3.38+)."))
        self.duplicates_distance.setSpecialValueText("0 mm")
        form.addRow(self.duplicates)
        form.addRow(tr("Distancia mínima"), self.duplicates_distance)
        self.min_size = self._mm_spin(500, tr("No etiquetar entidades más pequeñas que esto (líneas y polígonos)."))
        form.addRow(tr("Tamaño mínimo"), self.min_size)
        self.overrun = self._mm_spin(100, tr("Cuánto puede salirse la etiqueta del final de la línea."))
        self.overrun_label = QLabel(tr("Desbordar la línea"))
        form.addRow(self.overrun_label, self.overrun)
        self.repeat = self._mm_spin(1000, tr("Repetir la etiqueta a lo largo de la línea cada esta distancia."))
        self.repeat_label = QLabel(tr("Repetir cada"))
        form.addRow(self.repeat_label, self.repeat)
        self.abbreviations = QPlainTextEdit()
        self.abbreviations.setPlaceholderText(tr("Avenida=Av.\nCalle=C.\n(una por línea)"))
        self.abbreviations.setMaximumHeight(70)
        self.abbreviations.setToolTip(tr("Diccionario de abreviaturas. Maplex abrevia solo si no cabe; aquí se abrevia siempre."))
        form.addRow(QLabel(tr("Abreviaturas")))
        form.addRow(self.abbreviations)
        self.import_abbreviations = QPushButton(tr("Leer de un .mapx…"))
        self.import_abbreviations.setToolTip(tr("Toma los diccionarios de abreviaturas de Maplex de un mapa exportado de ArcGIS Pro."))
        self.import_abbreviations.clicked.connect(lambda *_: self._choose_map())
        form.addRow(self.import_abbreviations)
        self.key_numbers = QCheckBox(tr("Numeración de claves"))
        self.key_numbers.setToolTip(tr("Cambia cada texto por un número (de arriba a abajo, de izquierda a derecha) "
                                    "y crea la tabla de claves. Maplex numera solo lo que no cabe; aquí, todo."))
        self.key_table = QPushButton(tr("Crear tabla de claves"))
        self.key_table.clicked.connect(self.keyTableRequested.emit)
        form.addRow(self.key_numbers)
        form.addRow(self.key_table)
        for signal in (
            self.priority.valueChanged, self.weight.valueChanged, self.label_buffer.valueChanged,
            self.duplicates.toggled, self.duplicates_distance.valueChanged, self.min_size.valueChanged,
            self.overrun.valueChanged, self.repeat.valueChanged, self.key_numbers.toggled,
        ):
            signal.connect(self._emit)
        self.abbreviations.textChanged.connect(self._emit)
        return group

    def _choose_map(self):
        from qgis.PyQt.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(self, tr("Leer abreviaturas"), "", tr("Mapas de ArcGIS Pro (*.mapx)"))
        if path:
            self.load_abbreviations(path)

    def load_abbreviations(self, path):
        """Pone en el cuadro las abreviaturas de todos los diccionarios del mapa."""
        try:
            found = labels.dictionaries_from_map(path)
        except labels.LabelError as error:
            self.note.setText(f"⚠ {error}")
            return False
        lines = []
        for name, pairs in found.items():
            lines += [f"# {name}"] + [f"{text}={short}" for text, short in pairs]
        self.abbreviations.setPlainText("\n".join(lines))
        return True

    def _emit(self, *_):
        if not self._loading:
            self.changed.emit()

    def set_layer(self, layer, kind):
        classes, notes, enabled = [], [], False
        if layer is not None and kind:
            try:
                classes, notes = labels.read_label_classes(layer)
                enabled = bool(classes) and layer.labelsEnabled()
            except labels.LabelError as error:
                notes = [tr("⚠ {error} Si activas las etiquetas aquí, se reemplazan.").format(error=error)]
        self._loading = True
        try:
            self.kind = kind
            self.layer = layer
            self.expression.setLayer(layer)
            self.font_button.setLayer(layer)
            self.curved.setVisible(kind == "line")
            for widget in (self.overrun, self.overrun_label, self.repeat, self.repeat_label):
                widget.setVisible(kind == "line")
            self.enabled.setChecked(enabled)
        finally:
            self._loading = False
        self._classes = classes or [{"expression": self._default_field(layer)}]
        self._classes[0].setdefault("name", DEFAULT_CLASS_NAME)
        self._show_class(0)
        self.note.setText(" ".join(notes))

    @staticmethod
    def _default_field(layer):
        """Campo inicial de una capa sin etiquetas: el campo para mostrar o, si no tiene, el primero."""
        fields = layer.fields() if layer is not None else None
        if fields is None or fields.count() == 0:
            return ""
        return layer.displayField() or fields.at(0).name()

    def _load_class(self, config):
        """Pone en los controles las opciones de una clase."""
        self._loading = True
        try:
            self.class_enabled.setChecked(config.get("enabled", True))
            self.filter.setText(config.get("filter", ""))
            self.expression.setField(config.get("expression", ""))
            self.font_button.setTextFormat(config.get("format") or labels.default_format())
            self.min_scale.setValue(config.get("min_scale", 0))
            self.max_scale.setValue(config.get("max_scale", 0))
            self.overlap.setChecked(config.get("overlap", False))
            self.curved.setChecked(bool(config.get("curved")))
            self.priority.setValue(int(config.get("priority", 5)))
            self.weight.setValue(int(config.get("feature_weight", 500)))
            self.label_buffer.setValue(int(round(config.get("label_buffer", 0))))
            self.duplicates.setChecked(config.get("remove_duplicates") is not None)
            self.duplicates_distance.setValue(float(config.get("remove_duplicates") or 0))
            self.min_size.setValue(float(config.get("min_feature_size", 0)))
            self.overrun.setValue(float(config.get("overrun", 0)))
            self.repeat.setValue(float(config.get("repeat", 0)))
            self.abbreviations.setPlainText("\n".join(f"{w}={a}" for w, a in config.get("abbreviations", [])))
            self.key_numbers.setChecked(bool(config.get("key_numbers")))
            self._kept = {key: config[key] for key in KEPT_OPTIONS if config.get(key)}
            self.note.setText("")
        finally:
            self._loading = False

    def _store(self):
        self._classes[self._current] = {**self._class_config(), "name": self._classes[self._current].get("name")}

    def config(self):
        if not self.enabled.isChecked():
            return None
        self._store()
        first = self._classes[0]
        if len(self._classes) == 1 and first["enabled"] and not first["filter"] and first["name"] in (None, DEFAULT_CLASS_NAME):
            return dict(first)
        return [dict(item) for item in self._classes]

    def _class_config(self):
        text, is_expression, is_valid = self.expression.currentField()
        return {
            "enabled": self.class_enabled.isChecked(),
            "filter": self.filter.text().strip(),
            "expression": (text or "").strip(),
            "is_expression": bool(is_expression),
            "format": self.font_button.textFormat(),
            "min_scale": self.min_scale.value(),
            "max_scale": self.max_scale.value(),
            "overlap": self.overlap.isChecked(),
            "curved": self.curved.isChecked() and self.kind == "line",
            "priority": self.priority.value(),
            "feature_weight": self.weight.value(),
            "label_buffer": self.label_buffer.value(),
            "remove_duplicates": self.duplicates_distance.value() if self.duplicates.isChecked() else None,
            "min_feature_size": self.min_size.value(),
            "overrun": self.overrun.value() if self.kind == "line" else 0,
            "repeat": self.repeat.value() if self.kind == "line" else 0,
            "abbreviations": labels.parse_abbreviations(self.abbreviations.toPlainText()),
            "key_numbers": self.key_numbers.isChecked(),
            **self._kept,
        }
