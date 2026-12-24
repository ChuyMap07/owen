"""Recetas cartográficas de un clic (luciérnaga, curvas iluminadas, costas, acuarela…)."""

from qgis.PyQt.QtCore import pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from qgis.core import QgsVectorLayer
from qgis.gui import QgsColorButton

from ..core import recipes
from .panel_base import RendererPanel
from ..i18n import tr


class RecipesPanel(QWidget):
    failed = pyqtSignal(str)
    done = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layer = None
        self._previous = {}  # id de capa → (renderizador, modo de mezcla) antes de la primera receta
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        self.group = QGroupBox(tr("Recetas cartográficas"))
        form = QFormLayout(self.group)
        self.recipe = RendererPanel.compact(QComboBox())
        self.recipe.currentIndexChanged.connect(self._recipe_changed)
        self.help = QLabel()
        self.help.setWordWrap(True)
        self.color = QgsColorButton()
        self.size = QDoubleSpinBox()
        self.size.setRange(0.1, 10)
        self.size.setSingleStep(0.25)
        self.size.setValue(1)
        self.size.setPrefix("× ")
        self.elevation = RendererPanel.compact(QComboBox())
        self.elevation_label = QLabel(tr("Elevación"))
        self.keep = QCheckBox(tr("Conservar clases y colores"))
        self.keep.setToolTip(tr("Aplica la receta a cada clase con su propio color."))
        self.keep.setChecked(True)
        self.apply_button = QPushButton(tr("Aplicar receta"))
        self.apply_button.clicked.connect(self.apply_recipe)
        self.restore_button = QPushButton(tr("Restaurar"))
        self.restore_button.setToolTip(tr("Vuelve a la simbología anterior a las recetas."))
        self.restore_button.clicked.connect(self.restore)
        form.addRow(tr("Receta"), self.recipe)
        form.addRow(self.help)
        form.addRow(tr("Color"), self.color)
        form.addRow(tr("Tamaño"), self.size)
        form.addRow(self.elevation_label, self.elevation)
        form.addRow(self.keep)
        buttons = QHBoxLayout()
        buttons.addWidget(self.apply_button)
        buttons.addWidget(self.restore_button)
        form.addRow(buttons)
        root.addWidget(self.group)
        self.set_layer(None)

    def set_layer(self, layer):
        self.layer = layer if isinstance(layer, QgsVectorLayer) else None
        keys = recipes.available(self.layer) if self.layer is not None else []
        current = self.recipe.currentData()
        self.recipe.blockSignals(True)
        self.recipe.clear()
        for key in keys:
            self.recipe.addItem(recipes.CATALOG[key][0], key)
        if current in keys:
            self.recipe.setCurrentIndex(keys.index(current))
        self.recipe.blockSignals(False)
        self.elevation.clear()
        if self.layer is not None:
            names = [f.name() for f in self.layer.fields() if f.isNumeric()]
            self.elevation.addItems(names)
            if "ELEV_MIN" in names:
                self.elevation.setCurrentText("ELEV_MIN")
        self.group.setVisible(bool(keys))
        self._recipe_changed()

    def _recipe_changed(self, *_):
        key = self.recipe.currentData()
        self.restore_button.setEnabled(self.layer is not None and self.layer.id() in self._previous)
        if key is None:
            return
        self.help.setText(recipes.CATALOG[key][1])
        self.color.setColor(QColor(recipes.CATALOG[key][2]))
        self.elevation_label.setText(tr("Valor") if key == recipes.CUBES else tr("Elevación"))
        for widget in (self.elevation, self.elevation_label):
            widget.setVisible(key in recipes.NEEDS_FIELD)
        self.keep.setVisible(key not in recipes.WHOLE_LAYER and recipes.has_classes(self.layer))

    def apply_recipe(self):
        key = self.recipe.currentData()
        if self.layer is None or key is None:
            self.failed.emit(tr("Elige una capa vectorial."))
            return
        previous = (self.layer.renderer().clone(), self.layer.blendMode())
        try:
            recipes.apply_recipe(self.layer, key, self.color.color(), self.size.value(),
                                 keep_classes=not self.keep.isHidden() and self.keep.isChecked(),
                                 elevation_field=self.elevation.currentText())
        except (recipes.RecipeError, ValueError) as error:
            self.failed.emit(str(error))
            return
        except Exception as error:
            self.failed.emit(tr("Error inesperado: %s") % error)
            return
        self._previous.setdefault(self.layer.id(), previous)
        self.restore_button.setEnabled(True)
        self.done.emit(tr("Receta aplicada: %s.") % recipes.CATALOG[key][0])

    def restore(self):
        if self.layer is None or self.layer.id() not in self._previous:
            return
        renderer, mode = self._previous.pop(self.layer.id())
        self.layer.setRenderer(renderer)
        self.layer.setBlendMode(mode)
        self.layer.triggerRepaint()
        self.restore_button.setEnabled(False)
        self.done.emit(tr("Simbología anterior restaurada."))
