"""Pestaña "Terreno y mezcla": modos de mezcla de capa y recetas de terreno (grafito, terrazas falso 3D)."""

from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QLabel, QPushButton, QSpinBox, QVBoxLayout, QWidget,
)
from qgis.core import QgsProject, QgsVectorLayer
from qgis.gui import QgsColorButton, QgsFileWidget, QgsMapLayerComboBox

from ..compat import is_raster
from ..core import bake, blend, composite, terrain
from .panel_base import RendererPanel
from ..i18n import tr


class TerrainPanel(QWidget):
    """Emite ``failed(texto)`` ante un error del usuario y ``done(texto)`` al terminar."""

    failed = pyqtSignal(str)
    done = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.layer = None
        self.canvas = None  # lo pone el panel principal: extensión y tamaño para las mezclas calculadas
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 6, 4, 4)

        mix = QGroupBox(tr("Modo de mezcla"))
        form = QFormLayout(mix)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)  # nombres largos en un panel angosto
        self.layer_mode = RendererPanel.compact(QComboBox())
        self.layer_mode.addItems(blend.labels())
        self.feature_mode = RendererPanel.compact(QComboBox())
        self.feature_mode.addItems(blend.labels())
        self.feature_label = QLabel(tr("Combinación de entidades"))
        form.addRow(tr("Combinación de capas"), self.layer_mode)
        form.addRow(self.feature_label, self.feature_mode)
        apply_blend = QPushButton(tr("Aplicar mezcla"))
        apply_blend.clicked.connect(self.apply_blend)
        form.addRow(apply_blend)
        root.addWidget(mix)

        self.bake_group = QGroupBox(tr("Mezclas calculadas"))
        self.bake_group.setToolTip(tr("Modos que QGIS no tiene: guarda en un ráster la vista actual ya mezclada."))
        form = QFormLayout(self.bake_group)
        self.bake_mode = RendererPanel.compact(QComboBox())
        for key, (label, tip) in bake.MODES.items():
            self.bake_mode.addItem(label, key)
            self.bake_mode.setItemData(self.bake_mode.count() - 1, tip, Qt.ItemDataRole.ToolTipRole)
        self.bake_bottom = RendererPanel.compact(QgsMapLayerComboBox())
        self.bake_file = QgsFileWidget()
        self.bake_file.setStorageMode(QgsFileWidget.StorageMode.SaveFile
                                      if hasattr(QgsFileWidget, "StorageMode") else QgsFileWidget.SaveFile)
        self.bake_file.setFilter("GeoTIFF (*.tif)")
        bake_button = QPushButton(tr("Mezclar la vista actual"))
        bake_button.setToolTip(tr("La capa activa va arriba. El resultado no cambia si cambian las capas."))
        bake_button.clicked.connect(self.create_bake)
        form.addRow(tr("Modo"), self.bake_mode)
        form.addRow(tr("Capa de abajo"), self.bake_bottom)
        form.addRow(tr("Guardar en"), self.bake_file)
        form.addRow(bake_button)
        root.addWidget(self.bake_group)

        vignette = QGroupBox(tr("Viñeta"))
        form = QFormLayout(vignette)
        self.vignette_color = QgsColorButton()
        self.vignette_color.setColor(QColor("#000000"))
        self.vignette_strength = QSpinBox()
        self.vignette_strength.setRange(5, 100)
        self.vignette_strength.setValue(60)
        self.vignette_strength.setSuffix(" %")
        vignette_button = QPushButton(tr("Crear viñeta"))
        vignette_button.setToolTip(tr("Capa que sombrea las orillas de la vista, también en la composición."))
        vignette_button.clicked.connect(self.create_vignette)
        form.addRow(tr("Color"), self.vignette_color)
        form.addRow(tr("Intensidad"), self.vignette_strength)
        form.addRow(vignette_button)
        root.addWidget(vignette)

        self.graphite_group = QGroupBox(tr("Sombreado grafito (MDE)"))
        form = QFormLayout(self.graphite_group)
        self.blur = QSpinBox()
        self.blur.setRange(2, 200)
        self.blur.setValue(6)
        self.blur.setToolTip(tr("Ventana de la curvatura generalizada, en píxeles (la segunda media usa la mitad)."))
        self.with_dem = QCheckBox(tr("Añadir el MDE con Luz suave"))
        self.with_dem.setChecked(True)
        self.graphite_folder = QgsFileWidget()
        self.graphite_folder.setStorageMode(QgsFileWidget.StorageMode.GetDirectory
                                            if hasattr(QgsFileWidget, "StorageMode") else QgsFileWidget.GetDirectory)
        form.addRow(tr("Ventana (px)"), self.blur)
        form.addRow(self.with_dem)
        form.addRow(tr("Carpeta de salida"), self.graphite_folder)
        graphite = QPushButton(tr("Crear sombreado grafito"))
        graphite.clicked.connect(self.create_graphite)
        form.addRow(graphite)
        root.addWidget(self.graphite_group)

        self.shading_group = QGroupBox(tr("Sombreados compuestos"))
        form = QFormLayout(self.shading_group)
        self.shading = RendererPanel.compact(QComboBox())
        for label, key in ((tr("Cromático (tres luces)"), "chromatic"), (tr("Ambiental"), "ambient"), (tr("Bruma en los valles"), "mist"),
                           (tr("Guijarros"), "pebbles"), (tr("Achurado por orientación"), "hachures"),
                           (tr("Vista oblicua (MDE nuevo)"), "oblique")):
            self.shading.addItem(label, key)
        self.shading_folder = QgsFileWidget()
        self.shading_folder.setStorageMode(QgsFileWidget.StorageMode.GetDirectory
                                           if hasattr(QgsFileWidget, "StorageMode") else QgsFileWidget.GetDirectory)
        self.angle = QSpinBox()
        self.angle.setRange(5, 89)
        self.angle.setValue(25)
        self.angle.setSuffix("°")
        self.angle.setToolTip(tr("Menor ángulo = montañas más levantadas."))
        self.angle_label = QLabel(tr("Inclinación"))
        self.shading.currentIndexChanged.connect(self._shading_changed)
        shading_button = QPushButton(tr("Crear sombreado"))
        shading_button.setToolTip(tr("Crea un grupo de capas a partir del MDE activo."))
        shading_button.clicked.connect(self.create_shading)
        form.addRow(tr("Tipo"), self.shading)
        form.addRow(self.angle_label, self.angle)
        form.addRow(tr("Carpeta de salida"), self.shading_folder)
        form.addRow(shading_button)
        root.addWidget(self.shading_group)
        self._shading_changed()

        self.contour_group = QGroupBox(tr("Terrazas con falso 3D"))
        form = QFormLayout(self.contour_group)
        self.interval = QDoubleSpinBox()
        self.interval.setRange(0.001, 100000)
        self.interval.setValue(50)
        self.contour_folder = QgsFileWidget()
        self.contour_folder.setStorageMode(QgsFileWidget.StorageMode.GetDirectory
                                           if hasattr(QgsFileWidget, "StorageMode") else QgsFileWidget.GetDirectory)
        self.contour_button = QPushButton(tr("Crear terrazas desde el MDE"))
        self.contour_button.clicked.connect(self.create_contours)
        form.addRow(tr("Intervalo"), self.interval)
        form.addRow(tr("Carpeta de salida"), self.contour_folder)
        form.addRow(self.contour_button)
        self.field = RendererPanel.compact(QComboBox())
        self.divisor = QDoubleSpinBox()
        self.divisor.setRange(0.001, 100000)
        self.divisor.setValue(10)
        self.divisor.setToolTip(tr("Puntos de desplazamiento = elevación / divisor."))
        self.shadow = QCheckBox(tr("Añadir iluminación"))
        self.shadow.setToolTip(tr("Capa en modo Multiplicar con 50 % de transparencia."))
        self.shadow.setChecked(True)
        self.stack_button = QPushButton(tr("Aplicar falso 3D a la capa"))
        self.stack_button.setToolTip(tr("Apila las curvas de nivel de esta capa de polígonos."))
        self.stack_button.clicked.connect(self.apply_stack)
        form.addRow(tr("Elevación"), self.field)
        form.addRow(tr("Divisor"), self.divisor)
        form.addRow(self.shadow)
        form.addRow(self.stack_button)
        root.addWidget(self.contour_group)

        self.sunken_group = QGroupBox(tr("Área hundida o elevada"))
        self.sunken_group.setToolTip(tr("Crea una capa de grupo con mezcla Luz fuerte."))
        form = QFormLayout(self.sunken_group)
        self.elevated = QCheckBox(tr("Elevada (en vez de hundida)"))
        self.sunken_button = QPushButton(tr("Crear capa de grupo"))
        self.sunken_button.setToolTip(tr("Usa los polígonos de la capa activa."))
        self.sunken_button.clicked.connect(self.create_sunken)
        form.addRow(self.elevated)
        form.addRow(self.sunken_button)
        root.addWidget(self.sunken_group)
        root.addStretch(1)

    # -- capa activa --------------------------------------------------------

    def set_layer(self, layer):
        self.layer = layer
        raster = layer is not None and is_raster(layer)
        vector = isinstance(layer, QgsVectorLayer)
        self.feature_mode.setVisible(vector)
        self.feature_label.setVisible(vector)
        self.graphite_group.setEnabled(raster)
        self.shading_group.setEnabled(raster)
        self.contour_button.setEnabled(raster)
        polygons = vector and layer.geometryType() == 2
        self.stack_button.setEnabled(polygons)
        self.sunken_button.setEnabled(polygons)
        self.field.clear()
        if polygons:
            self.field.addItems([f.name() for f in layer.fields() if f.isNumeric()])
            if "ELEV_MIN" in [self.field.itemText(i) for i in range(self.field.count())]:
                self.field.setCurrentText("ELEV_MIN")
        if layer is not None:
            try:
                layer_mode, feature_mode = blend.current_blend(layer)
            except Exception as error:  # estado inesperado: se informa, no se oculta
                self.failed.emit(tr("No se pudo leer el modo de mezcla: %s") % error)
                return
            self.layer_mode.setCurrentText(layer_mode)
            self.feature_mode.setCurrentText(feature_mode)

    # -- acciones -----------------------------------------------------------

    def _run(self, action, success):
        try:
            action()
        except (terrain.TerrainError, composite.CompositeError, bake.BakeError, ValueError) as error:
            self.failed.emit(str(error))
            return
        except Exception as error:
            self.failed.emit(tr("Error inesperado: %s") % error)
            return
        self.done.emit(success)

    def apply_blend(self):
        if self.layer is None:
            self.failed.emit(tr("Elige una capa."))
            return
        self._run(lambda: blend.apply_blend(self.layer, self.layer_mode.currentText(), self.feature_mode.currentText()),
                  tr("Mezcla aplicada: %s.") % self.layer_mode.currentText())

    def _add_group(self, name, entries):
        root = QgsProject.instance().layerTreeRoot()
        group = root.insertGroup(0, name)
        for layer, _mode in reversed(entries):
            QgsProject.instance().addMapLayer(layer, False)
            group.addLayer(layer)

    def create_graphite(self):
        def action():
            folder = self.graphite_folder.filePath()
            if not folder:
                raise terrain.TerrainError(tr("Elige la carpeta donde guardar las capas de curvatura."))
            entries = terrain.build_graphite(self.layer, folder, blur=self.blur.value(), with_elevation=self.with_dem.isChecked())
            self._add_group(tr("Sombreado grafito (%s)") % self.layer.name(), entries)

        if self.layer is None or not is_raster(self.layer):
            self.failed.emit(tr("Elige una capa ráster de elevación."))
            return
        self._run(action, tr("Sombreado grafito creado."))

    def _shading_changed(self, *_):
        oblique = self.shading.currentData() == "oblique"
        self.angle.setVisible(oblique)
        self.angle_label.setVisible(oblique)

    def create_bake(self):
        def action():
            path = self.bake_file.filePath()
            if not path:
                raise bake.BakeError(tr("Elige el archivo donde guardar la mezcla."))
            if self.canvas is not None:
                settings = self.canvas.mapSettings()
                extent, crs = settings.visibleExtent(), settings.destinationCrs()
                width, height = settings.outputSize().width() * 2, settings.outputSize().height() * 2
            else:
                extent, crs = self.layer.extent(), self.layer.crs()
                width = 1200
                height = max(1, round(width * extent.height() / extent.width())) if extent.width() else 0
            QgsProject.instance().addMapLayer(bake.bake(
                self.layer, self.bake_bottom.currentLayer(), self.bake_mode.currentData(), extent, crs, width, height, path))

        if self.layer is None:
            self.failed.emit(tr("Elige una capa."))
            return
        self._run(action, tr("Mezcla guardada: %s.") % self.bake_mode.currentText())

    def create_vignette(self):
        def action():
            project = QgsProject.instance()
            crs = self.canvas.mapSettings().destinationCrs() if self.canvas is not None else project.crs()
            layer = bake.vignette_layer(crs, self.vignette_color.color(), self.vignette_strength.value() / 100.0)
            project.addMapLayer(layer, False)
            project.layerTreeRoot().insertLayer(0, layer)

        self._run(action, tr("Viñeta creada."))

    def create_shading(self):
        title, key = self.shading.currentText(), self.shading.currentData()

        def action():
            folder = self.shading_folder.filePath()
            if not folder:
                raise terrain.TerrainError(tr("Elige la carpeta donde guardar las capas."))
            if key == "oblique":
                entries = [(terrain.oblique_dem(self.layer, folder, angle=self.angle.value()), "Normal")]
            elif key == "hachures":
                entries = [(terrain.aspect_hachures(self.layer, folder), "Normal")]
            else:
                builder = {"chromatic": terrain.build_chromatic, "ambient": terrain.build_ambient,
                           "mist": terrain.build_mist, "pebbles": terrain.build_pebbles}[key]
                entries = builder(self.layer, folder)
            self._add_group("%s (%s)" % (title, self.layer.name()), entries)

        if self.layer is None or not is_raster(self.layer):
            self.failed.emit(tr("Elige una capa ráster de elevación."))
            return
        self._run(action, tr("Sombreado creado: %s.") % title)

    def create_contours(self):
        def action():
            folder = self.contour_folder.filePath()
            if not folder:
                raise terrain.TerrainError(tr("Elige la carpeta donde guardar las terrazas."))
            path = terrain.contour_polygons(self.layer, folder, self.interval.value(), blur=self.blur.value() * 2)
            layer = QgsVectorLayer(path, tr("Terrazas (%s)") % self.layer.name(), "ogr")
            if not layer.isValid():
                raise terrain.TerrainError(tr("No se pudo abrir el resultado: %s") % path)
            terrain.style_stack(layer, "ELEV_MIN", self.divisor.value())
            QgsProject.instance().addMapLayer(layer)

        if self.layer is None or not is_raster(self.layer):
            self.failed.emit(tr("Elige una capa ráster de elevación."))
            return
        self._run(action, tr("Terrazas creadas con falso 3D."))

    def apply_stack(self):
        def action():
            if not self.field.currentText():
                raise terrain.TerrainError(tr("La capa no tiene campos numéricos para la elevación."))
            terrain.style_stack(self.layer, self.field.currentText(), self.divisor.value())
            if self.shadow.isChecked():
                QgsProject.instance().addMapLayer(terrain.shadow_layer(self.layer, self.field.currentText(), self.divisor.value()))

        if self.layer is None or not self.stack_button.isEnabled():
            self.failed.emit(tr("Elige una capa de polígonos."))
            return
        self._run(action, tr("Falso 3D aplicado."))

    def create_sunken(self):
        if self.layer is None or not self.sunken_button.isEnabled():
            self.failed.emit(tr("Elige una capa de polígonos."))
            return
        self._run(lambda: composite.sunken_area(QgsProject.instance(), self.layer, self.elevated.isChecked()),
                  tr("Capa de grupo creada con Luz fuerte."))
