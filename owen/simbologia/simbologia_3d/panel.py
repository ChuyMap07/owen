"""Panel de simbología 3D: elevación, extrusión, símbolo y material de la capa, y la vista 3D del proyecto."""

from qgis.PyQt.QtCore import QTimer, pyqtSignal
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from qgis.core import QgsProject, QgsVectorLayer
from qgis.gui import QgsColorButton, QgsFieldExpressionWidget, QgsFileWidget, QgsMapLayerComboBox

from . import engine, scene

APPLY_DELAY_MS = 300

ALTITUDES = (("ground", "En el suelo"), ("relative", "Relativa al suelo"), ("absolute", "Absoluta"))
EXTRUSIONS = (("none", "Ninguna"), ("base", "Altura base"), ("min", "Altura mínima"), ("max", "Altura máxima"),
              ("absolute", "Altura absoluta"))
UNITS = (("m", "Metros"), ("ft", "Pies"), ("km", "Kilómetros"))
COLORS = (("2d", "Simbología 2D"), ("single", "Color único"))
MATERIALS = (("matte", "Mate"), ("glossy", "Brillante"), ("metal", "Metálico"), ("gooch", "Ilustrado (Gooch)"),
             ("flat", "Sin sombreado"), ("texture", "Textura (imagen)"))
FACES = (("both", "Muros y techo"), ("walls", "Solo muros"), ("roof", "Solo techo"))
CULLINGS = (("none", "Ver ambas caras"), ("back", "Ocultar traseras"), ("front", "Ocultar frontales"))
SHAPES = (("cylinder", "Cilindro"), ("sphere", "Esfera"), ("cube", "Cubo"), ("cone", "Cono"), ("plane", "Plano"),
          ("torus", "Aro"), ("model", "Modelo 3D (glTF, OBJ)"), ("billboard", "Cartel (símbolo 2D)"))
LINES = (("strip", "Cinta"), ("wall", "Muro"), ("square", "Cuadrado"), ("rectangle", "Rectangular"),
         ("simple", "Línea simple (píxeles)"))
ANCHORS = (("bottom", "Abajo"), ("center", "Centro"), ("top", "Arriba"))


def _combo(items):
    combo = QComboBox()
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(8)
    for key, text in items:
        combo.addItem(text, key)
    return combo


def _spin(low, high, suffix="", decimals=2, step=1.0):
    spin = QDoubleSpinBox()
    spin.setRange(low, high)
    spin.setDecimals(decimals)
    spin.setSingleStep(step)
    spin.setSuffix(suffix)
    spin.setMinimumWidth(80)
    return spin


class Symbology3DPanel(QWidget):
    failed = pyqtSignal(str)
    done = pyqtSignal(str)
    #: Antes de cada cambio en la capa (para guardar el estado y poder deshacer).
    aboutToChange = pyqtSignal()

    def __init__(self, iface=None, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.layer = None
        self._loading = False
        self._applying = False
        self._shown_notes = None
        root = QVBoxLayout(self)
        root.setContentsMargins(4, 6, 4, 4)
        self._widgets = {}  # opción → control
        self._rows = []  # (formulario, opción, etiqueta, control), en orden
        self._shown_rows = None

        self.box = QGroupBox("Simbología 3D de la capa")
        self.box.setCheckable(True)
        self.box.setChecked(False)
        self.box.toggled.connect(self._on_toggled)
        box_layout = QVBoxLayout(self.box)
        root.addWidget(self.box)
        self.native_hint = QLabel("La capa ya tiene un estilo 3D hecho en QGIS: al activar esta casilla se reemplaza.")
        self.native_hint.setWordWrap(True)
        root.insertWidget(0, self.native_hint)

        form = self._group("Elevación", box_layout)
        self._add(form, "altitude", "Elevación", _combo(ALTITUDES),
                  "En el suelo ignora la Z de la geometría; Relativa la suma al relieve; Absoluta no usa el relieve.")
        self._add(form, "elevation", "Sumar campo", QgsFieldExpressionWidget(), "Campo o expresión con la elevación de cada entidad.")
        self._add(form, "offset", "Desplazar", _spin(-100000, 100000, " m"))

        form = self._group("Extrusión", box_layout)
        self._add(form, "extrusion", "Tipo", _combo(EXTRUSIONS))
        self._add(form, "expression", "Altura", QgsFieldExpressionWidget())
        self._add(form, "unit", "Unidad", _combo(UNITS), "Unidad de los campos de altura y elevación.")
        self._add(form, "exaggeration", "Exagerar", _spin(0.01, 10000, " ×"))

        form = self._group("Símbolo", box_layout)
        self._add(form, "shape", "Forma", _combo(SHAPES))
        self._add(form, "model", "Archivo", QgsFileWidget())
        self._widgets["model"].setFilter("Modelos 3D (*.glb *.gltf *.obj *.fbx *.dae *.stl *.ply)")
        self._add(form, "model_color", "", QCheckBox("Pintar con el color de la clase"))
        self._add(form, "width", "Ancho", _spin(0.001, 1000000))
        self._add(form, "height", "Alto", _spin(0.001, 1000000))
        self._add(form, "proportional", "", QCheckBox("El ancho crece con la altura"))
        self._add(form, "anchor_base", "", QCheckBox("Apoyar en la base"))
        self._add(form, "heading", "Rumbo", _spin(-360, 360, " °"))
        self._add(form, "tilt", "Inclinación", _spin(-360, 360, " °"))
        self._add(form, "roll", "Balanceo", _spin(-360, 360, " °"))
        self._add(form, "line_style", "Perfil", _combo(LINES))
        self._add(form, "line_width", "Ancho", _spin(0.01, 100000))
        self._add(form, "line_height", "Alto", _spin(0, 100000, " m"))
        self._add(form, "line_anchor", "Anclaje", _combo(ANCHORS))
        self._add(form, "faces", "Caras", _combo(FACES))
        self._add(form, "culling", "Lados", _combo(CULLINGS))
        self._add(form, "edges", "", QCheckBox("Dibujar bordes"))
        self._add(form, "edge_color", "Color borde", QgsColorButton())
        self._add(form, "edge_width", "Grosor", _spin(0.1, 50, " px"))

        form = self._group("Color y material", box_layout)
        self._add(form, "color_source", "Color", _combo(COLORS))
        self._add(form, "color", "Color único", QgsColorButton())
        self._widgets["color"].setAllowOpacity(True)
        self._add(form, "material", "Material", _combo(MATERIALS))
        self._add(form, "texture", "Imagen", QgsFileWidget())
        self._widgets["texture"].setFilter("Imágenes (*.png *.jpg *.jpeg *.tif *.tiff *.bmp)")
        self._add(form, "texture_size", "Tamaño", _spin(0.01, 100000, " m"), "Metros que mide la imagen sobre la superficie.")

        self.import_button = QPushButton("Leer 3D de un .lyrx…")
        self.import_button.setToolTip("Toma de una capa de ArcGIS Pro la extrusión, la elevación y el estilo 3D.")
        self.import_button.clicked.connect(lambda *_: self.open_lyrx_dialog())
        root.addWidget(self.import_button)

        view = QGroupBox("Vista 3D del proyecto")
        view_form = QFormLayout(view)
        self.terrain = QgsMapLayerComboBox()
        self.terrain.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.terrain.setMinimumContentsLength(8)
        self.terrain.setFilters(_raster_filter())
        self.terrain.setAllowEmptyLayer(True)
        self.terrain_scale = _spin(0.01, 1000, " ×")
        self.terrain_scale.setValue(1)
        self.sun_azimuth = _spin(0, 360, " °", 0, 15)
        self.sun_azimuth.setValue(scene.DEFAULTS["azimuth"])
        self.sun_altitude = _spin(1, 90, " °", 0, 5)
        self.sun_altitude.setValue(scene.DEFAULTS["altitude"])
        self.outline = QCheckBox("Realzar bordes")
        self.outline.setChecked(True)
        self.open_button = QPushButton("Abrir vista 3D")
        self.open_button.clicked.connect(lambda *_: self.open_view())
        view_form.addRow("Relieve (MDE)", self.terrain)
        view_form.addRow("Exagerar", self.terrain_scale)
        view_form.addRow("Azimut del sol", self.sun_azimuth)
        view_form.addRow("Altura del sol", self.sun_altitude)
        view_form.addRow(self.outline)
        view_form.addRow(self.open_button)
        root.addWidget(view)
        root.addStretch(1)
        self.open_button.setEnabled(scene.can_open_view(iface))
        if not scene.can_open_view(iface):
            self.open_button.setToolTip("Disponible desde QGIS 3.36. En esta versión usa Ver → Vistas de mapa 3D.")

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(APPLY_DELAY_MS)
        self.timer.timeout.connect(self.apply)
        self.set_options(engine.DEFAULTS)
        self.set_layer(None)

    # -- construcción ------------------------------------------------------------------------
    @staticmethod
    def _group(title, layout):
        group = QGroupBox(title)
        form = QFormLayout(group)
        layout.addWidget(group)
        return form

    def _add(self, form, key, label, widget, tip=""):
        widget.setToolTip(tip)
        self._widgets[key] = widget
        self._rows.append((form, key, QLabel(label, form.parentWidget()) if label else None, widget))
        widget.setParent(form.parentWidget())
        if isinstance(widget, QComboBox):
            widget.currentIndexChanged.connect(self._on_edited)
        elif isinstance(widget, QDoubleSpinBox):
            widget.valueChanged.connect(self._on_edited)
        elif isinstance(widget, QCheckBox):
            widget.toggled.connect(self._on_edited)
        elif isinstance(widget, QgsColorButton):
            widget.colorChanged.connect(self._on_edited)
        elif isinstance(widget, QgsFileWidget):
            widget.fileChanged.connect(self._on_edited)
        else:
            widget.fieldChanged.connect(self._on_edited)

    # -- opciones ------------------------------------------------------------------------------
    def options(self):
        result = {}
        for key, widget in self._widgets.items():
            if isinstance(widget, QComboBox):
                result[key] = widget.currentData()
            elif isinstance(widget, QDoubleSpinBox):
                result[key] = widget.value()
            elif isinstance(widget, QCheckBox):
                result[key] = widget.isChecked()
            elif isinstance(widget, QgsColorButton):
                result[key] = widget.color().name(QColor.NameFormat.HexArgb)
            elif isinstance(widget, QgsFileWidget):
                result[key] = widget.filePath()
            else:
                result[key] = widget.asExpression()
        return result

    def set_options(self, options):
        options = {**engine.DEFAULTS, **options}
        previous, self._loading = self._loading, True
        try:
            for key, widget in self._widgets.items():
                value = options[key]
                if isinstance(widget, QComboBox):
                    widget.setCurrentIndex(max(0, widget.findData(value)))
                elif isinstance(widget, QDoubleSpinBox):
                    widget.setValue(float(value))
                elif isinstance(widget, QCheckBox):
                    widget.setChecked(bool(value))
                elif isinstance(widget, QgsColorButton):
                    widget.setColor(QColor(value))
                elif isinstance(widget, QgsFileWidget):
                    widget.setFilePath(value)
                else:
                    widget.setExpression(value)
        finally:
            self._loading = previous
        self._update_rows()

    def _update_rows(self):
        """Muestra solo los controles que sirven con la geometría y las opciones elegidas."""
        kind = engine.geometry_type(self.layer) if self.layer is not None else None
        o = self.options()
        point, line, polygon = kind == "point", kind == "line", kind == "polygon"
        solid = point and o["shape"] != "billboard"
        model = point and o["shape"] == "model"
        extruded = o["extrusion"] != "none"
        profile = line and o["line_style"]
        visible = {
            "expression": extruded,
            "exaggeration": extruded,
            "unit": extruded or bool(o["elevation"]),
            "shape": point,
            "model": model,
            "model_color": model,
            "width": solid,
            "height": solid and o["shape"] != "plane" and (not extruded or o["proportional"]),
            "proportional": solid and extruded and o["shape"] != "plane",
            "anchor_base": solid and o["shape"] not in ("plane", "model"),
            "heading": solid,
            "tilt": solid,
            "roll": solid,
            "line_style": line,
            "line_width": line and profile != "wall",
            "line_height": profile in ("wall", "rectangle") and not extruded,
            "line_anchor": profile in ("square", "rectangle") and not extruded,
            "faces": polygon and extruded,
            "culling": polygon,
            "edges": polygon,
            "edge_color": polygon and o["edges"],
            "edge_width": polygon and o["edges"],
            "color": o["color_source"] == "single",
            "texture": o["material"] == "texture",
            "texture_size": o["material"] == "texture",
        }
        self._show_rows([key for _, key, _, _ in self._rows if visible.get(key, True)])
        self._widgets["width"].setSuffix(" ×" if model else " m")
        self._widgets["height"].setSuffix(" ×" if model else " m")
        self._widgets["line_width"].setSuffix(" px" if profile == "simple" else " m")
        # QGIS solo aplica texturas a polígonos.
        item = self._widgets["material"].model().item(len(MATERIALS) - 1)
        item.setEnabled(polygon)

    def _show_rows(self, keys):
        """Deja en los formularios solo esas filas (una fila oculta seguiría ocupando su espacio en Qt 5)."""
        if keys == self._shown_rows:
            return
        self._shown_rows = keys
        for form in {id(row[0]): row[0] for row in self._rows}.values():
            while form.rowCount():
                form.takeRow(0)
        for form, key, label, widget in self._rows:
            shown = key in keys
            widget.setVisible(shown)
            if label is not None:
                label.setVisible(shown)
            if shown and label is not None:
                form.addRow(label, widget)
            elif shown:
                form.addRow(widget)

    # -- capa ------------------------------------------------------------------------------------
    def set_layer(self, layer):
        if self.timer.isActive():
            self.timer.stop()
            self.apply()  # lo pendiente es de la capa anterior
        for name, slot in (("rendererChanged", self._on_2d_changed), ("styleChanged", self.reload)):
            if self.layer is not None:
                try:
                    getattr(self.layer, name).disconnect(slot)
                except (TypeError, RuntimeError):
                    pass  # la capa ya no existe: sus conexiones se fueron con ella
        usable = isinstance(layer, QgsVectorLayer) and engine.geometry_type(layer) is not None
        self.layer = layer if usable else None
        self._shown_notes = None
        self.box.setEnabled(usable)
        self.import_button.setEnabled(usable)
        if usable:
            layer.rendererChanged.connect(self._on_2d_changed)
            layer.styleChanged.connect(self.reload)
        previous, self._loading = self._loading, True
        try:
            for key in ("elevation", "expression"):
                self._widgets[key].setLayer(self.layer)
        finally:
            self._loading = previous
        self.reload()
        self._show_terrain()

    def reload(self):
        """Lee de la capa las opciones guardadas (al elegirla, deshacer o pegar un estilo)."""
        if self._applying or self.timer.isActive():
            return
        stored = engine.load_options(self.layer) if self.layer is not None else None
        native = self.layer is not None and self.layer.renderer3D() is not None
        previous, self._loading = self._loading, True
        try:
            self.box.setChecked(stored is not None and native)
        finally:
            self._loading = previous
        self.native_hint.setVisible(native and stored is None)
        self.set_options(stored or {})

    def _on_toggled(self, checked):
        if self._loading or self.layer is None:
            return
        self.timer.stop()
        if checked:
            self.apply()
            return
        self._change(lambda: engine.remove_from_layer(self.layer))

    def _on_edited(self, *_):
        if self._loading:
            return
        if self.sender() is self._widgets["shape"]:
            # Un modelo trae sus medidas (el panel usa un factor); las demás formas se miden en metros.
            size = 1.0 if self._widgets["shape"].currentData() == "model" else engine.DEFAULTS["width"]
            if (self._widgets["width"].value() == 1.0) != (size == 1.0):
                self._loading = True
                self._widgets["width"].setValue(size)
                self._widgets["height"].setValue(size)
                self._loading = False
        self._update_rows()
        if self.box.isChecked() and self.layer is not None:
            self.timer.start()

    def _on_2d_changed(self):
        """Los colores 3D siguen a la simbología 2D."""
        if self._applying or self._loading or not self.box.isChecked():
            return
        if self._widgets["color_source"].currentData() == "2d" or self._widgets["shape"].currentData() == "billboard":
            self.timer.start()

    def _missing_input(self):
        """Falta un dato que el usuario está por elegir: todavía no es un error."""
        o = self.options()
        kind = engine.geometry_type(self.layer)
        return ((o["extrusion"] != "none" and not o["expression"].strip())
                or (kind == "point" and o["shape"] == "model" and not o["model"])
                or (o["material"] == "texture" and not o["texture"]))

    def apply(self):
        if self.layer is None or not self.box.isChecked() or self._missing_input():
            return
        notes = self._change(lambda: engine.apply_to_layer(self.layer, self.options()))
        if notes and notes != self._shown_notes:
            self.done.emit("Aproximaciones: " + "; ".join(notes))
        if notes is not None:
            self._shown_notes = notes

    def _change(self, action):
        self._applying = True
        try:
            self.aboutToChange.emit()
            result = action()
            self.layer.emitStyleChanged()
            self.native_hint.setVisible(False)
            QgsProject.instance().setDirty(True)
            return result
        except Exception as error:  # el usuario ve el motivo en la barra de mensajes
            self.failed.emit(str(error))
            return None
        finally:
            self._applying = False

    # -- .lyrx --------------------------------------------------------------------------------------
    def open_lyrx_dialog(self):
        from qgis.PyQt.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(self, "Capa de ArcGIS Pro", "", "Capa de ArcGIS Pro (*.lyrx)")
        if path:
            self.import_lyrx(path)

    def import_lyrx(self, path):
        from . import lyrx

        try:
            options, notes = lyrx.options_from_lyrx(path)
            if options is None:
                raise ValueError("La capa de ArcGIS no tiene extrusión, desplazamiento ni símbolos 3D.")
            engine.build_renderer(self.layer, options)  # avisa antes de tocar el panel si algo no sirve en esta capa
        except Exception as error:  # el usuario ve el motivo en la barra de mensajes
            self.failed.emit(str(error))
            return False
        self.timer.stop()
        self.set_options(options)
        previous, self._loading = self._loading, True
        self.box.setChecked(True)
        self._loading = previous
        self.apply()
        if notes:
            self.done.emit("3D importado. Aproximaciones: " + "; ".join(notes))
        return True

    # -- vista 3D --------------------------------------------------------------------------------------
    def _show_terrain(self):
        current = scene.terrain_layer()
        if current is not None:
            self.terrain.setLayer(current)

    def open_view(self):
        try:
            raster = self.terrain.currentLayer()
            if raster is not None:
                scene.set_terrain(raster, self.terrain_scale.value())
            scene.open_view(self.iface, {
                "azimuth": self.sun_azimuth.value(),
                "altitude": self.sun_altitude.value(),
                "outline": self.outline.isChecked(),
            })
        except Exception as error:  # el usuario ve el motivo en la barra de mensajes
            self.failed.emit(str(error))


def _raster_filter():
    from qgis.core import Qgis, QgsMapLayerProxyModel

    enum = getattr(Qgis, "LayerFilter", None)
    return enum.RasterLayer if hasattr(enum, "RasterLayer") else QgsMapLayerProxyModel.RasterLayer
