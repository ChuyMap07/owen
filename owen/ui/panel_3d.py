"""Panel «Capas 3D» de una escena: qué capa se levanta, desde qué altura y con qué forma, como en una escena de ArcGIS Pro.

Se basa en la pestaña 3D del complemento Simbología Avanzada de Jesús Mora. Cada cambio se ve al momento en la escena.
"""
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from ..core import symbol3d as S3
from ..core import symbology
from ..core.i18n import tr


def _combo(options):
    out = QComboBox()
    for key, text in options.items():
        out.addItem(tr(text[0] if isinstance(text, tuple) else text), key)
    return out


def _spin(low, high, suffix="", decimals=1):
    out = QDoubleSpinBox()
    out.setRange(low, high)
    out.setDecimals(decimals)
    out.setSuffix(suffix)
    out.setKeyboardTracking(False)
    return out


class Layer3DPanel(QScrollArea):
    """`layers()` da las capas de la escena y `scale()` su exageración."""

    def __init__(self, layers, scale, parent=None):
        super().__init__(parent)
        from qgis.gui import QgsColorButton, QgsFieldExpressionWidget, QgsFileWidget
        self.layers, self.scale, self.layer, self.loading = layers, scale, None, False
        self.applied = None                  # a quién avisar cuando una capa cambió
        self.full = None                     # la pestaña 3D de Simbología avanzada; se crea al pedirla
        self.mine = False                    # el cambio de la capa lo está haciendo este panel
        self.picked = None                   # y cuando la persona elige otra en la lista
        self.setWidgetResizable(True)
        self.setMinimumWidth(270)
        body = QWidget()
        self.setWidget(body)
        root = QVBoxLayout(body)
        self.pick = QComboBox()
        root.addWidget(self.pick)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        root.addWidget(self.note)
        self.enabled = QCheckBox(tr("Mostrar en 3D"))
        self.enabled.setToolTip(tr("Sin marcar, la capa se dibuja plana sobre el terreno."))
        root.addWidget(self.enabled)
        self.fields = {"enabled": self.enabled}
        self.rows = {}

        def group(title, *rows):
            box = QGroupBox(tr(title))
            form = QFormLayout(box)
            for key, label, widget, kinds in rows:
                form.addRow(tr(label), widget)
                self.fields[key] = widget
                self.rows[key] = (form.labelForField(widget), widget, kinds)
            root.addWidget(box)
            return box
        height = QgsFieldExpressionWidget()
        height.setAllowEmptyFieldName(True)
        model = QgsFileWidget()
        model.setFilter("3D (*.obj *.gltf *.glb *.fbx *.dae *.3ds *.stl *.ply)")
        self.g1 = group("Elevación", ("elevation", "Las entidades están", _combo(S3.ELEVATION), (0, 1, 2)),
                        ("offset", "Subir o bajar", _spin(-100000, 100000, " m", 2), (0, 1, 2)))
        self.g2 = group("Extrusión", ("extrusion", "Tipo", _combo(S3.EXTRUSION), (1, 2)), ("height", "Campo o expresión", height, (1, 2)),
                        ("height_value", "Altura fija", _spin(0, 1000000), (1, 2)), ("unit", "Unidad", _combo(S3.UNITS), (1, 2)))
        self.g3 = group("Símbolo", ("colors", "Color", _combo(S3.COLORS), (0, 1, 2)), ("color", "", QgsColorButton(), (0, 1, 2)),
                        ("material", "Material", _combo(S3.MATERIALS), (0, 1, 2)), ("opacity", "Opacidad", _spin(0, 100, " %", 0), (0, 1, 2)),
                        ("edges", "", QCheckBox(tr("Dibujar bordes")), (2,)), ("edge_color", "Color del borde", QgsColorButton(), (2,)),
                        ("line", "Línea", _combo(S3.LINES), (1,)), ("line_width", "Ancho", _spin(.01, 100000, " m", 2), (1,)),
                        ("line_height", "Alto del muro", _spin(.01, 100000, " m", 2), (1,)),
                        ("shape", "Forma", _combo(S3.SHAPES), (0,)), ("size", "Tamaño", _spin(.01, 1000000, " m", 2), (0,)),
                        ("model", "Archivo", model, (0,)))
        self.more = QPushButton(tr("Todas las opciones"))
        self.more.setCheckable(True)
        self.more.setToolTip(tr("Las de Simbología avanzada: texturas, giro, modelos de tu galería, caras y más."))
        self.more.toggled.connect(self._show_all)
        root.insertWidget(1, self.more)
        self.root = root
        root.addStretch(1)
        self.outside = QTimer(self)
        self.outside.setSingleShot(True)
        self.outside.timeout.connect(self._read_again)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(350)
        self.timer.timeout.connect(self.apply)
        for w in self.fields.values():
            for name in ("toggled", "currentIndexChanged", "valueChanged", "colorChanged", "fieldChanged", "fileChanged"):
                signal = getattr(w, name, None)
                if signal is not None and hasattr(signal, "connect"):
                    signal.connect(self._changed)
                    break
        self.pick.currentIndexChanged.connect(self._picked)
        self.refresh()

    # -------------------------------------------------------- capas
    def refresh(self, *_):
        """La lista de capas, sin perder la elegida."""
        from qgis.core import QgsVectorLayer
        found = [x for x in self.layers() if isinstance(x, QgsVectorLayer) and x.isSpatial()]
        keep = self.layer.id() if self._alive() else ""
        self.pick.blockSignals(True)
        self.pick.clear()
        for x in found:
            self.pick.addItem(x.name(), x.id())
        self.pick.setCurrentIndex(max(0, self.pick.findData(keep)) if found else -1)
        self.pick.blockSignals(False)
        self._choose(self.pick.currentData())

    def _picked(self, *_):
        self._choose(self.pick.currentData())
        if callable(self.picked) and self.layer is not None:
            self.picked(self.layer.id())

    def choose(self, layer_id):
        i = self.pick.findData(layer_id)
        if i >= 0 and i != self.pick.currentIndex():
            self.pick.setCurrentIndex(i)

    def _alive(self):
        try:
            return self.layer is not None and self.layer.isValid()
        except RuntimeError:                 # la capa se borró
            self.layer = None
            return False

    def _choose(self, layer_id):
        if self.timer.isActive():
            self.timer.stop()
            self.apply()
        if self._alive():
            try:
                self.layer.renderer3DChanged.disconnect(self._from_outside)
            except TypeError:
                pass                         # no estaba conectada
        self.layer = next((x for x in self.layers() if x.id() == layer_id), None) if layer_id else None
        if self.layer is not None:
            self.layer.renderer3DChanged.connect(self._from_outside)
        self.more.setVisible(self.layer is not None and symbology.enabled())
        for w in (self.enabled, self.g1, self.g2, self.g3):
            w.setVisible(self.layer is not None)
        self.note.setText("" if self.layer is not None else tr("Enciende en el Contenido una capa de puntos, líneas o polígonos para levantarla."))
        if self.layer is None:
            return
        self.loading = True
        try:
            self.fields["height"].setLayer(self.layer)
            self.show_config(S3.read(self.layer))
        except S3.Symbol3DError as exc:
            self.note.setText(tr(str(exc)))
        finally:
            self.loading = False
        self._rows()
        self._show_all()

    # -------------------------------------------------------- el panel completo y los cambios de otro panel
    def _show_all(self, *_):
        """Cambia entre lo esencial y la pestaña 3D completa de Simbología avanzada; las dos escriben el mismo 3D de la capa."""
        on = self.more.isChecked() and symbology.enabled()
        if on and self.timer.isActive():
            self.timer.stop()
            self.apply()
        if on and self.full is None:
            self.full = symbology.panel_3d(self)
            if self.full is None:
                self.more.setChecked(False)
                return
            for signal in (self.full.failed, self.full.done):
                signal.connect(self.note.setText)
            self.root.insertWidget(self.root.count() - 1, self.full)
        if self.full is not None:
            self.full.set_layer(self.layer if on else None)
            self.full.setVisible(on and self.layer is not None)
        for w in (self.enabled, self.g1, self.g2, self.g3):
            w.setVisible(self.layer is not None and not on)
        if not on:
            self._rows()

    def _from_outside(self):
        """Otro panel cambió el 3D de esta capa. Se lee un momento después: las opciones se guardan luego del renderizador."""
        if not self.mine:
            self.outside.start()

    def _read_again(self):
        if not self._alive() or self.timer.isActive():
            return
        self.loading = True
        try:
            self.show_config(S3.read(self.layer))
        finally:
            self.loading = False
        if not self.more.isChecked():
            self._rows()
        if callable(self.applied):
            self.applied()

    def show_config(self, config):
        for key, w in self.fields.items():
            v = config[key]
            if key == "height":
                w.setField(str(v or ""))
            elif key == "model":
                w.setFilePath(str(v or ""))
            elif key in S3.OPTIONS:
                w.setCurrentIndex(max(0, w.findData(v)))
            elif key in ("color", "edge_color"):
                w.setColor(QColor(v))
            elif isinstance(w, QCheckBox):
                w.setChecked(bool(v))
            else:
                w.setValue(float(v) * (100 if key == "opacity" else 1))

    def config(self):
        out = dict(S3.read(self.layer))      # lo que el panel no enseña (`scaled`) se conserva
        for key, w in self.fields.items():
            if key == "height":
                out[key] = w.currentField()[0] or ""
            elif key == "model":
                out[key] = w.filePath()
            elif key in S3.OPTIONS:
                out[key] = w.currentData()
            elif key in ("color", "edge_color"):
                out[key] = w.color().name()
            elif isinstance(w, QCheckBox):
                out[key] = w.isChecked()
            else:
                out[key] = w.value() / (100 if key == "opacity" else 1)
        return out

    def _rows(self):
        """Sólo lo que aplica al tipo de capa y a lo elegido."""
        if not self._alive():
            return
        kind, c = S3._kind(self.layer), self.config()
        on = c["enabled"]
        extrude = c["extrusion"] != "ninguna"
        hide = {"color": c["colors"] == "mapa", "edge_color": not c["edges"], "height": not extrude, "unit": not extrude,
                "height_value": not extrude or bool(c["height"]), "line_height": c["line"] != "muro" or extrude, "model": c["shape"] != "modelo",
                "size": c["shape"] in ("modelo", "simbolo"), "opacity": c["material"] != "normal"}
        for key, (label, widget, kinds) in self.rows.items():
            show = kind in kinds and not hide.get(key)
            widget.setVisible(show)
            if label is not None:
                label.setVisible(show)
        self.g2.setVisible(kind in (1, 2))
        for g in (self.g1, self.g2, self.g3):
            g.setEnabled(on)

    # -------------------------------------------------------- aplicar
    def _changed(self, *_):
        if not self.loading and self._alive():
            self._rows()
            self.timer.start()

    def apply(self):
        if not self._alive():
            return
        config = self.config()
        if config["shape"] == "modelo" and not config["model"] and S3._kind(self.layer) == 0:
            self.note.setText(tr("Elige el archivo del modelo 3D."))
            return
        self.mine = True
        try:
            S3.apply(self.layer, config, self.scale())
            self.note.setText("")
            if callable(self.applied):
                self.applied()
        except S3.Symbol3DError as exc:
            self.note.setText(tr(str(exc)))
        finally:
            self.mine = False
