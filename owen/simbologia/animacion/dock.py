"""Panel de animación: fotogramas, textos, símbolos animados, viento y exportación."""

import os

from qgis.PyQt.QtCore import QElapsedTimer, QSize, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QColor, QPixmap
from qgis.PyQt.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QPlainTextEdit,
    QProgressDialog,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from qgis.core import Qgis, QgsMapLayerProxyModel, QgsProject
from qgis.gui import QgsColorButton, QgsFieldExpressionWidget, QgsMapLayerComboBox, QgsMessageBar, QgsRasterBandComboBox

from . import export, morph, sources, symbols, wind
from .model import (
    ADJUSTABLE,
    ARROW,
    CAMERA_TRANSITIONS,
    HOP,
    POINT,
    SHAPES,
    SIDES,
    VALUE_TRANSITIONS,
    Animation,
    AnimationError,
    Overlay,
)
from .render import FrameRenderer
from .i18n import tr

PROJECT_SCOPE, PROJECT_KEY = "SimbologiaAvanzada", "animacion"
PREVIEW_FPS = 15
ANCHORS = {
    tr("Arriba al centro"): (0, 1), tr("Arriba a la izquierda"): (0, 0), tr("Arriba a la derecha"): (0, 2),
    tr("Centro"): (1, 1),
    tr("Abajo al centro"): (2, 1), tr("Abajo a la izquierda"): (2, 0), tr("Abajo a la derecha"): (2, 2),
}


def _filter(name):
    enum = getattr(Qgis, "LayerFilter", None)
    return getattr(enum, name) if enum is not None and hasattr(enum, name) else getattr(QgsMapLayerProxyModel, name)


def _combo(items=()):
    """Combo que se puede encoger: el panel debe caber en 380 px."""
    combo = QComboBox()
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(8)
    for key, text in items:
        combo.addItem(text, key)
    return combo


def _shrink(combo):
    combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    combo.setMinimumContentsLength(8)
    return combo


def _spin(minimum, maximum, value, step=0.5, suffix="", decimals=2):
    spin = QDoubleSpinBox()
    spin.setDecimals(decimals)
    spin.setRange(minimum, maximum)
    spin.setSingleStep(step)
    spin.setValue(value)
    spin.setSuffix(suffix)
    spin.setKeyboardTracking(False)
    return spin


def _button(text, slot, tip=""):
    button = QPushButton(text)
    button.setToolTip(tip)
    button.clicked.connect(lambda *_: slot())
    return button


def _row(*widgets):
    row = QHBoxLayout()
    row.setSpacing(4)
    for widget in widgets:
        row.addWidget(widget)
    return row


def _hint(text):
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet("color: palette(placeholder-text);")
    return label


def _show_row(form, field, visible):
    """Muestra u oculta un campo con su etiqueta (``setRowVisible`` solo existe en Qt 6.4)."""
    field.setVisible(visible)
    label = form.labelForField(field)
    if label is not None:
        label.setVisible(visible)


def _ask(parent, title, rows):
    """Diálogo corto con filas ``(etiqueta, control)``. Devuelve si se aceptó."""
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    form = QFormLayout(dialog)
    for label, widget in rows:
        form.addRow(label, widget)
    flags = QDialogButtonBox.StandardButton
    buttons = QDialogButtonBox(flags.Ok | flags.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    return dialog.exec() == QDialog.DialogCode.Accepted


class PreviewLabel(QLabel):
    """Vista previa: avisa en qué punto se hizo clic, en % de la imagen."""

    clicked = pyqtSignal(float, float)

    def mousePressEvent(self, event):  # noqa: N802 - API de Qt
        pixmap = self.pixmap()
        if pixmap is not None and not pixmap.isNull():
            place = event.pos()
            x = (place.x() - (self.width() - pixmap.width()) / 2) / pixmap.width() * 100
            y = (place.y() - (self.height() - pixmap.height()) / 2) / pixmap.height() * 100
            if 0 <= x <= 100 and 0 <= y <= 100:
                self.clicked.emit(x, y)
        super().mousePressEvent(event)


class AnimationDock(QDockWidget):
    def __init__(self, iface, parent=None):
        super().__init__(tr("Animación de mapas"), parent)
        self.setObjectName("SimbologiaAvanzadaAnimacion")
        self.iface = iface
        self.canvas = iface.mapCanvas()
        self.animation = Animation()
        self._loading = False
        self._clock = QElapsedTimer()
        self._clock_start = 0.0
        self._renderer = None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._tick)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(6, 6, 6, 6)
        self.message_bar = QgsMessageBar()
        root.addWidget(self.message_bar)
        root.addWidget(self._build_preview())
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        font = self.tabs.tabBar().font()  # las cinco pestañas caben en 380 px
        font.setPointSizeF(font.pointSizeF() * 0.88)
        self.tabs.tabBar().setFont(font)
        for title, page in ((tr("Vistas"), self._build_keyframes()), (tr("Texto"), self._build_overlays()),
                            (tr("Símbolos"), self._build_symbols()), (tr("Viento"), self._build_wind()),
                            (tr("Video"), self._build_export())):
            page.layout().setContentsMargins(4, 6, 4, 4)
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QScrollArea.Shape.NoFrame)
            area.setWidget(page)
            self.tabs.addTab(area, title)
        self.tabs.currentChanged.connect(self._refresh_layers)
        root.addWidget(self.tabs, 1)
        self.setWidget(content)

        project = QgsProject.instance()
        project.readProject.connect(self._load)
        project.cleared.connect(self._load)
        self._load()

    # -- construcción --------------------------------------------------------------------
    def _build_preview(self):
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        self.preview = PreviewLabel(tr("Agrega vistas para ver aquí la animación."))
        self.preview.clicked.connect(self._place_overlay)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumSize(160, 150)
        self.preview.setStyleSheet("background: palette(dark);")
        self.play_button = QToolButton()
        self.play_button.setText("▶")
        self.play_button.setToolTip(tr("Reproducir en la vista previa"))
        self.play_button.clicked.connect(lambda *_: self.toggle_play())
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 0)
        self.slider.valueChanged.connect(self._scrubbed)
        self.clock_label = QLabel("0.0 / 0.0 s")
        layout.addWidget(self.preview)
        row = QHBoxLayout()
        row.addWidget(self.play_button)
        row.addWidget(self.slider, 1)
        row.addWidget(self.clock_label)
        layout.addLayout(row)
        return box

    def _build_keyframes(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        add = _button(tr("Agregar vista"), self.add_view, tr("Guarda la cámara, el tiempo y las capas del mapa actual"))
        pause = _button(tr("Pausa"), self.add_hold, tr("Deja quieta la última vista 2 segundos"))
        self.create_button = QToolButton()
        self.create_button.setText(tr("Crear ▾"))
        self.create_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.create_button)
        for text, slot in (
            (tr("Vuelo por los marcadores"), lambda: self.create_from_bookmarks(False)),
            (tr("Recorrido por los marcadores (con pausas)"), lambda: self.create_from_bookmarks(True)),
            (tr("Seguir la línea seleccionada"), lambda: self.create_from_line(False)),
            (tr("Seguir la línea girando el mapa"), lambda: self.create_from_line(True)),
            (tr("Pasos del controlador temporal"), self.create_from_controller),
            (tr("Avanzar por los valores de un campo…"), self.ask_range),
            (tr("Barrer la capa activa…"), self.ask_swipe),
            (tr("Transformar las entidades seleccionadas…"), self.ask_morph),
        ):
            menu.addAction(text).triggered.connect(lambda *_, slot=slot: slot())
        menu.addSeparator()
        self.no_range = menu.addAction(tr("Quitar el intervalo"))
        self.no_range.triggered.connect(lambda *_: self.remove_range())
        self.no_swipe = menu.addAction(tr("Quitar el barrido"))
        self.no_swipe.triggered.connect(lambda *_: self.remove_swipe())
        menu.addAction(tr("Borrar todas las vistas")).triggered.connect(lambda *_: self.clear_views())
        self.create_button.setMenu(menu)
        layout.addLayout(_row(add, pause, self.create_button))
        self.list = QListWidget()
        self.list.setMinimumHeight(110)
        self.list.currentRowChanged.connect(self._selected)
        layout.addWidget(self.list, 1)
        self.key_buttons = [
            _button(tr("Ver"), self.go_to_view, tr("Lleva el mapa a esta vista")),
            _button(tr("Cambiar"), self.update_view, tr("Reemplaza esta vista con el mapa actual")),
            _button("▲", lambda: self.move_view(-1), tr("Pasar antes")),
            _button("▼", lambda: self.move_view(1), tr("Pasar después")),
            _button(tr("Quitar"), self.remove_view),
        ]
        for button in self.key_buttons[2:4]:
            button.setMaximumWidth(26)
        layout.addLayout(_row(*self.key_buttons))
        self.key_form = QWidget()
        form = QFormLayout(self.key_form)
        form.setContentsMargins(0, 0, 0, 0)
        self.name = QLineEdit()
        self.name.editingFinished.connect(self._edited)
        self.gap = _spin(0.05, 3600, 3, suffix=" s")
        self.gap.setToolTip(tr("Tiempo que tarda en llegar desde la vista anterior"))
        self.camera = _combo(CAMERA_TRANSITIONS.items())
        self.time_transition = _combo(VALUE_TRANSITIONS.items())
        self.layer_transition = _combo(VALUE_TRANSITIONS.items())
        self.curve = _spin(0, 1, 0.5, 0.1)
        self.curve.setToolTip(tr("Curva: 0 es más cerrada, 1 más amplia"))
        self.hop = _spin(0, 50, 1, 0.5, " ×")
        self.hop.setToolTip(tr("Cuánto se aleja a medio camino: 1 muestra el doble de ancho"))
        form.addRow(tr("Nombre"), self.name)
        form.addRow(tr("Tarda"), self.gap)
        form.addRow(tr("Cámara"), self.camera)
        form.addRow(tr("Curva"), self.curve)
        form.addRow(tr("Salto"), self.hop)
        form.addRow(tr("Tiempo"), self.time_transition)
        form.addRow(tr("Capas"), self.layer_transition)
        self.low, self.high = _spin(-1e12, 1e12, 0, 1), _spin(-1e12, 1e12, 0, 1)
        for spin in (self.low, self.high):
            spin.setMinimumWidth(90)  # sin esto reserva sitio para un billón
        self.range_transition = _combo(VALUE_TRANSITIONS.items())
        self.swipe = _spin(0, 100, 0, 10, " %", 0)
        self.swipe.setToolTip(tr("Parte de la vista donde la capa ya no se ve"))
        form.addRow(tr("Valor desde"), self.low)
        form.addRow(tr("Valor hasta"), self.high)
        form.addRow(tr("Intervalo"), self.range_transition)
        form.addRow(tr("Barrido"), self.swipe)
        self.range_transition.currentIndexChanged.connect(self._edited)
        for spin in (self.gap, self.curve, self.hop, self.low, self.high, self.swipe):
            spin.valueChanged.connect(self._edited)
        for combo in (self.camera, self.time_transition, self.layer_transition):
            combo.currentIndexChanged.connect(self._edited)
        layout.addWidget(self.key_form)
        return page

    def _build_overlays(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        self.add_button = QToolButton()
        self.add_button.setText(tr("Agregar ▾"))
        self.add_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        menu = QMenu(self.add_button)
        menu.addAction(tr("Texto")).triggered.connect(lambda *_: self.add_text())
        menu.addAction(tr("Imagen…")).triggered.connect(lambda *_: self.add_image())
        menu.addSeparator()
        for shape, text in SHAPES.items():
            menu.addAction(text).triggered.connect(lambda *_, shape=shape: self.add_shape(shape))
        self.add_button.setMenu(menu)
        layout.addLayout(_row(self.add_button, _button(tr("Quitar"), self.remove_overlay)))
        self.overlay_list = QListWidget()
        self.overlay_list.setMaximumHeight(90)
        self.overlay_list.currentRowChanged.connect(self._overlay_selected)
        layout.addWidget(self.overlay_list)
        self.overlay_form = QWidget()
        form = QFormLayout(self.overlay_form)
        form.setContentsMargins(0, 0, 0, 0)
        self.text = QPlainTextEdit()
        self.text.setMaximumHeight(60)
        self.text.textChanged.connect(self._overlay_edited)
        self.anchor = _combo((value, key) for key, value in ANCHORS.items())
        self.anchor.addItem(tr("Punto señalado"), None)
        self.shape_width = _spin(0.5, 300, 20, 1, " %")
        self.shape_width.setToolTip(tr("Ancho respecto al alto del video"))
        self.shape_line = _spin(0.1, 20, 0.8, 0.1, " %")
        self.shape_rotation = _spin(-360, 360, 0, 15, "°", 0)
        self.shape_fill = QgsColorButton()
        self.shape_fill.setAllowOpacity(True)
        self.shape_fill.colorChanged.connect(self._overlay_edited)
        for spin in (self.shape_width, self.shape_line, self.shape_rotation):
            spin.valueChanged.connect(self._overlay_edited)
        self.anchor.currentIndexChanged.connect(self._overlay_edited)
        self.text_size = _spin(1, 100, 6, 1, " %")
        self.text_size.setToolTip(tr("Alto del texto o de la imagen respecto al alto del video"))
        self.text_color, self.text_halo = QgsColorButton(), QgsColorButton()
        for button in (self.text_color, self.text_halo):
            button.colorChanged.connect(self._overlay_edited)
        self.text_start = _spin(0, 36000, 0, suffix=" s")
        self.text_end = _spin(0, 36000, 0, suffix=" s")
        self.text_end.setSpecialValueText(tr("Hasta el final"))
        self.text_fade = _spin(0, 60, 0.5, 0.1, " s")
        for spin in (self.text_size, self.text_start, self.text_end, self.text_fade):
            spin.valueChanged.connect(self._overlay_edited)
        form.addRow(tr("Texto"), self.text)
        form.addRow(tr("Posición"), self.anchor)
        form.addRow(tr("Tamaño"), self.text_size)
        form.addRow(tr("Color"), self.text_color)
        form.addRow(tr("Halo"), self.text_halo)
        form.addRow(tr("Relleno"), self.shape_fill)
        form.addRow(tr("Ancho"), self.shape_width)
        form.addRow(tr("Grosor"), self.shape_line)
        form.addRow(tr("Rotación"), self.shape_rotation)
        form.addRow(tr("Aparece"), self.text_start)
        form.addRow(tr("Desaparece"), self.text_end)
        form.addRow(tr("Desvanecer"), self.text_fade)
        layout.addWidget(self.overlay_form)
        layout.addWidget(_hint(tr("Haz clic en la vista previa para poner ahí lo seleccionado; la flecha señala ese punto.")))
        layout.addWidget(_hint(tr("Texto dinámico: [% format_date(@map_start_time, 'yyyy') %] pone el año y "
                               "[% round(@map_scale) %] la escala.")))
        layout.addStretch(1)
        return page

    def _build_symbols(self):
        page = QWidget()
        form = QFormLayout(page)
        self.symbol_layer = _shrink(QgsMapLayerComboBox())
        self.symbol_layer.setFilters(_filter("HasGeometry"))
        self.symbol_layer.layerChanged.connect(lambda *_: self._fill_effects())
        self.effect = _combo()
        self.cycle = _spin(0.1, 600, 2, suffix=" s")
        self.amount = _spin(0, 100, 40, 5, " %", 0)
        self.effect_color = QgsColorButton()
        self.effect_color.setColor(QColor("#ffffff"))
        self.effect_color.setToolTip(tr("Para la onda y el flujo"))
        self.repeat = _combo(symbols.REPEATS.items())
        self.easing = _combo((key, value[0]) for key, value in symbols.EASINGS.items())
        self.random_start = QCheckBox(tr("Inicio al azar por entidad"))
        self.random_start.setChecked(True)
        self.reverse = QCheckBox(tr("En reversa"))
        form.addRow(tr("Capa"), self.symbol_layer)
        form.addRow(tr("Efecto"), self.effect)
        form.addRow(tr("Duración"), self.cycle)
        form.addRow(tr("Intensidad"), self.amount)
        form.addRow(tr("Color"), self.effect_color)
        form.addRow(tr("Repetición"), self.repeat)
        form.addRow(tr("Ritmo"), self.easing)
        form.addRow(self.random_start)
        form.addRow(self.reverse)
        form.addRow(_row(_button(tr("Animar"), self.animate_layer), _button(tr("Quitar animación"), self.stop_layer)))
        form.addRow(_hint(tr("Se mueve en el mapa de QGIS y en el video. Si después cambias la simbología de la capa, "
                          "vuelve a animarla.")))
        self._fill_effects()
        return page

    def _build_wind(self):
        page = QWidget()
        form = QFormLayout(page)
        self.wind_layer = _shrink(QgsMapLayerComboBox())
        self.wind_layer.setFilters(_filter("RasterLayer"))
        self.wind_mode = _combo(wind.MODES.items())
        self.band_a, self.band_b = _shrink(QgsRasterBandComboBox()), _shrink(QgsRasterBandComboBox())
        self.wind_layer.layerChanged.connect(self._wind_layer_changed)
        self.wind_from = QCheckBox(tr("La dirección es de dónde viene"))
        self.wind_from.setChecked(True)
        self.wind_from.setToolTip(tr("Convención meteorológica: 0° es viento del norte"))
        self.wind_view = QCheckBox(tr("Solo la vista actual"))
        self.wind_count = QSpinBox()
        self.wind_count.setRange(10, wind.MAX_LINES)
        self.wind_count.setSingleStep(500)
        self.wind_count.setValue(2000)
        self.wind_reach = _spin(1, 100, 12, 1, " %", 0)
        self.wind_reach.setToolTip(tr("Recorrido del viento más rápido respecto al lado mayor de la zona"))
        self.wind_tail = _spin(5, 100, 45, 5, " %", 0)
        self.wind_width = _spin(0.05, 5, 0.35, 0.05, " mm")
        self.wind_cycle = _spin(0.5, 60, 6, 0.5, " s")
        self.wind_cycle.setToolTip(tr("Duración del ciclo. Si el video dura un múltiplo de este tiempo, se repite sin corte."))
        self.wind_glow = QCheckBox(tr("Resplandor"))
        self.wind_glow.setChecked(True)
        self.wind_mode.currentIndexChanged.connect(self._wind_mode_changed)
        self.band_a_label, self.band_b_label = QLabel(), QLabel()
        form.addRow(tr("Ráster"), self.wind_layer)
        form.addRow(tr("Datos"), self.wind_mode)
        form.addRow(self.band_a_label, self.band_a)
        form.addRow(self.band_b_label, self.band_b)
        form.addRow(self.wind_from)
        form.addRow(tr("Líneas"), self.wind_count)
        form.addRow(tr("Recorrido"), self.wind_reach)
        form.addRow(tr("Estela"), self.wind_tail)
        form.addRow(tr("Ancho"), self.wind_width)
        form.addRow(tr("Ciclo"), self.wind_cycle)
        form.addRow(self.wind_glow)
        form.addRow(self.wind_view)
        form.addRow(_button(tr("Crear viento animado"), self.create_wind))
        form.addRow(_hint(tr("Crea una capa temporal: guárdala para conservarla con el proyecto. Luce mejor sobre un fondo "
                          "oscuro. Para el efecto de seda, crea una capa por mes y déjalas todas encendidas.")))
        self._wind_layer_changed(self.wind_layer.currentLayer())
        self._wind_mode_changed()
        return page

    def _build_export(self):
        page = QWidget()
        form = QFormLayout(page)
        self.format = _combo(export.FORMATS.items())
        self.format.setCurrentIndex(self.format.findData(export.MP4 if export.find_ffmpeg() else export.AVI))
        self.size = _combo((value, key) for key, value in export.SIZES.items())
        self.size.addItem(tr("Personalizado"), None)
        self.size.setCurrentIndex(1)
        self.size.currentIndexChanged.connect(self._size_changed)
        self.width_box, self.height_box = QSpinBox(), QSpinBox()
        for box, value in ((self.width_box, 1280), (self.height_box, 720)):
            box.setRange(64, 7680)
            box.setValue(value)
            box.setEnabled(False)
        self.fps = _spin(1, 60, 24, 1, "", 0)
        self.quality = QSpinBox()
        self.quality.setRange(10, 100)
        self.quality.setValue(85)
        self.quality.setSuffix(" %")
        self.total = _spin(0.1, 36000, 10, 1, " s")
        self.ffmpeg_label = QLabel()
        self.ffmpeg_label.setWordWrap(True)
        form.addRow(tr("Formato"), self.format)
        form.addRow(tr("Tamaño"), self.size)
        form.addRow(tr("Píxeles"), _row(self.width_box, self.height_box))
        form.addRow(tr("Cuadros/s"), self.fps)
        form.addRow(tr("Calidad"), self.quality)
        form.addRow(tr("Duración"), _row(self.total, _button(tr("Ajustar"), self.fit_duration,
                                                               tr("Estira o encoge toda la animación"))))
        form.addRow(_button(tr("Exportar…"), self.export))
        form.addRow(self.ffmpeg_label)
        form.addRow(_button(tr("Buscar ffmpeg…"), self.choose_ffmpeg))
        self._show_ffmpeg()
        return page

    # -- mensajes y guardado -------------------------------------------------------------
    def _message(self, text, level="Info", duration=6):
        enum = getattr(Qgis, "MessageLevel", Qgis)
        self.message_bar.pushMessage(tr("Animación"), text, level=getattr(enum, level), duration=duration)

    def _guard(self, action):
        """Ejecuta una acción y muestra los errores de datos. Devuelve si salió bien."""
        try:
            action()
        except AnimationError as error:
            self._message(str(error), "Warning", 10)
            return False
        return True

    def _load(self, *_):
        self.pause()
        text, found = QgsProject.instance().readEntry(PROJECT_SCOPE, PROJECT_KEY, "")
        self.animation = Animation()
        if found and text:
            self._guard(lambda: setattr(self, "animation", Animation.from_json(text)))
        self._refresh(0)
        self._refresh_overlays(0)

    def _save(self):
        QgsProject.instance().writeEntry(PROJECT_SCOPE, PROJECT_KEY, self.animation.to_json())

    def close_down(self):
        self.pause()
        project = QgsProject.instance()
        project.readProject.disconnect(self._load)
        project.cleared.disconnect(self._load)

    # -- vistas --------------------------------------------------------------------------
    def _change(self, action, select=None):
        """Cambia los fotogramas: si algo falla, la animación queda como estaba."""
        self.pause()
        before = self.animation.to_json()
        if not self._guard(action):
            self.animation = Animation.from_json(before)
            return
        self._save()
        self._refresh(len(self.animation.keyframes) - 1 if select is None else select)

    def _refresh(self, row):
        self._loading = True
        self.no_range.setVisible(bool(self.animation.range))
        self.no_swipe.setVisible(bool(self.animation.swipe))
        self.list.clear()
        for index, key in enumerate(self.animation.keyframes):
            self.list.addItem(f"{index + 1}. {key.time:.1f} s · {key.name or tr('Vista')}")
        count = len(self.animation.keyframes)
        row = max(0, min(count - 1, row)) if count else -1
        self.list.setCurrentRow(row)
        self.slider.setRange(0, int(round(self.animation.duration * 100)))
        if self.animation.duration > 0:
            self.total.setValue(self.animation.duration)
        self._loading = False
        self._selected(row)

    def _selected(self, row):
        if self._loading:
            return
        valid = 0 <= row < len(self.animation.keyframes)
        self.key_form.setEnabled(valid)
        for button in self.key_buttons:
            button.setEnabled(valid)
        if valid:
            key = self.animation.keyframes[row]
            self._loading = True
            self.name.setText(key.name)
            self.gap.setValue(self.animation.gap(row))
            for combo, value in ((self.camera, key.camera), (self.time_transition, key.time_transition),
                                 (self.layer_transition, key.layer_transition)):
                combo.setCurrentIndex(combo.findData(value))
            self.curve.setValue(key.curve)
            self.hop.setValue(key.hop)
            self.range_transition.setCurrentIndex(self.range_transition.findData(key.range_transition))
            self.low.setValue(key.low or 0)
            self.high.setValue(key.high or 0)
            self.swipe.setValue(key.swipe)
            self._loading = False
            for widget in (self.gap, self.camera, self.time_transition, self.layer_transition, self.range_transition):
                widget.setEnabled(row > 0)
            self._show_options(row)
        self.slider.setValue(int(round(self.animation.keyframes[row].time * 100)) if valid else 0)
        self._show(self.slider.value() / 100)

    def _show_options(self, row):
        self.curve.setEnabled(row > 0 and self.camera.currentData() == ADJUSTABLE)
        self.hop.setEnabled(row > 0 and self.camera.currentData() == HOP)
        for widget in (self.low, self.high, self.range_transition):
            _show_row(self.key_form.layout(), widget, bool(self.animation.range))
        _show_row(self.key_form.layout(), self.swipe, bool(self.animation.swipe))

    def _edited(self, *_):
        row = self.list.currentRow()
        if self._loading or row < 0:
            return
        self.pause()
        key = self.animation.keyframes[row]
        key.name = self.name.text()
        key.camera = self.camera.currentData()
        key.time_transition = self.time_transition.currentData()
        key.layer_transition = self.layer_transition.currentData()
        key.curve, key.hop, key.swipe = self.curve.value(), self.hop.value(), self.swipe.value()
        key.range_transition = self.range_transition.currentData()
        # Los campos redondean a dos decimales: solo se guarda lo que de verdad cambió
        if self.animation.range and self.sender() in (self.low, self.high):
            if self.sender() is self.low or key.low is None:
                key.low = self.low.value()
            if self.sender() is self.high or key.high is None:
                key.high = self.high.value()
        # El campo muestra dos decimales: solo se aplica si de verdad cambió
        if row > 0 and abs(self.gap.value() - self.animation.gap(row)) > 0.006:
            self.animation.set_gap(row, self.gap.value())
        self._save()
        self._refresh(row)

    def _start(self):
        """La primera vista fija el sistema de coordenadas de la animación."""
        if not self.animation.keyframes:
            crs = self.canvas.mapSettings().destinationCrs()
            self.animation.crs = crs.authid() or crs.toWkt()

    def _capture(self):
        """La vista del mapa; hereda el intervalo y el barrido de la última."""
        self._start()
        keyframe = sources.capture(self.canvas, self.animation.crs)
        if self.animation.keyframes:
            last = self.animation.keyframes[-1]
            keyframe.low, keyframe.high, keyframe.swipe = last.low, last.high, last.swipe
        return keyframe

    def add_view(self):
        self._change(lambda: self.animation.append(self._capture()))

    def add_hold(self):
        self._change(self.animation.append_hold)

    def update_view(self):
        row = self.list.currentRow()

        def action():
            new, old = self._capture(), self.animation.keyframes[row]
            for name in ("x", "y", "width", "rotation", "begin", "end", "layers"):
                setattr(old, name, getattr(new, name))

        self._change(action, row)

    def go_to_view(self):
        sources.go_to(self.canvas, self.animation.keyframes[self.list.currentRow()], self.animation.crs)

    def move_view(self, offset):
        row = self.list.currentRow()
        self._change(lambda: self.animation.move(row, offset), max(0, row + offset))

    def remove_view(self):
        row = self.list.currentRow()
        self._change(lambda: self.animation.remove(row), row)

    def clear_views(self):
        self._change(self.animation.keyframes.clear)

    def create_from_bookmarks(self, tour):
        def action():
            self._start()
            sources.from_bookmarks(self.animation, sources.bookmarks(), sources.layer_states(), tour)

        self._change(action)

    def create_from_line(self, follow_heading):
        def action():
            layer = self.iface.activeLayer()
            if symbols.kind_of(layer) != "line" or layer.selectedFeatureCount() != 1:
                raise AnimationError(tr("Activa una capa de líneas y selecciona una sola línea."))
            view = self._capture()
            sources.from_line(self.animation, layer.selectedFeatures()[0].geometry(), layer.crs(), view.width,
                              view.layers, follow_heading=follow_heading)

        self._change(action)

    def create_from_controller(self):
        self._change(lambda: sources.from_temporal_controller(self.animation, self.canvas.temporalController(),
                                                              self._capture()))

    def ask_range(self):
        layer = self.iface.activeLayer()
        if symbols.kind_of(layer) is None:
            self._message(tr("Activa la capa vectorial que quieres recorrer."), "Warning")
            return
        field = QgsFieldExpressionWidget()
        field.setLayer(layer)
        steps = QSpinBox()
        steps.setRange(2, sources.MAX_KEYFRAMES)
        steps.setValue(10)
        seconds = _spin(0.05, 60, 0.5, 0.1, " s")
        cumulative, smooth = QCheckBox(tr("Conservar lo ya mostrado")), QCheckBox(tr("Avanzar sin saltos"))
        cumulative.setChecked(True)
        rows = ((tr("Campo"), field), (tr("Pasos"), steps), (tr("Cada paso"), seconds), ("", cumulative), ("", smooth))
        if _ask(self, tr("Avanzar por los valores · {name}").format(name=layer.name()), rows):
            self.create_from_range(layer, field.asExpression(), steps.value(), seconds.value(), cumulative.isChecked(),
                                   smooth.isChecked())

    def create_from_range(self, layer, field, count, step, cumulative, smooth):
        self._change(lambda: sources.from_range(self.animation, layer, field, self._capture(), count, step, cumulative,
                                                smooth))

    def remove_range(self):
        def action():
            self.animation.range = {}
            for keyframe in self.animation.keyframes:
                keyframe.low = keyframe.high = None

        self._change(action, self.list.currentRow())

    def ask_swipe(self):
        layer = self.iface.activeLayer()
        if layer is None:
            self._message(tr("Activa la capa que quieres barrer."), "Warning")
            return
        side = _combo(SIDES.items())
        if _ask(self, tr("Barrer · {name}").format(name=layer.name()), ((tr("Empieza por"), side),)):
            self.create_swipe(layer, side.currentData())

    def create_swipe(self, layer, side):
        """La capa desaparece en la transición hacia la vista seleccionada (o en una nueva, si no hay dos)."""
        row = self.list.currentRow()

        def action():
            while len(self.animation.keyframes) < 2:
                self.animation.append(self._capture())
            self.animation.swipe = {"layer": layer.id(), "side": side}
            for index, keyframe in enumerate(self.animation.keyframes):
                keyframe.swipe = 100.0 if index >= max(1, row) else 0.0

        self._change(action, max(1, row))

    def remove_swipe(self):
        def action():
            self.animation.swipe = {}
            for keyframe in self.animation.keyframes:
                keyframe.swipe = 0.0

        self._change(action, self.list.currentRow())

    def ask_morph(self):
        layer = self.iface.activeLayer()
        if symbols.kind_of(layer) is None or layer.selectedFeatureCount() < 2:
            self._message(tr("Activa una capa vectorial y selecciona al menos dos entidades."), "Warning")
            return
        order = QgsFieldExpressionWidget()
        order.setLayer(layer)
        order.setToolTip(tr("Las geometrías se recorren de menor a mayor"))
        start = _spin(0, 36000, self.slider.value() / 100, suffix=" s")
        seconds = _spin(0.1, 3600, 3, suffix=" s")
        if _ask(self, tr("Transformar · {name}").format(name=layer.name()), ((tr("Ordenar por"), order), (tr("Empieza"), start), (tr("Dura"), seconds))):
            self.create_morph(layer, order.asExpression(), start.value(), seconds.value())

    def create_morph(self, layer, order, start, seconds):
        def action():
            result = morph.morph_layer(layer, sources.ordered(layer, order), start, seconds)
            QgsProject.instance().addMapLayer(result)
            self._message(tr("Se creó «{name}». Es una capa temporal: guárdala para conservarla.").format(name=result.name()), "Success")

        self._guard(action)

    def fit_duration(self):
        self._change(lambda: self.animation.scale_to(self.total.value()), self.list.currentRow())

    # -- vista previa --------------------------------------------------------------------
    def _make_renderer(self, size, fps):
        return FrameRenderer(self.animation, self.canvas.mapSettings(), size, fps)

    def _preview_size(self):
        width, height = self.width_box.value(), self.height_box.value()
        factor = min(max(160, self.preview.width()) / width, 200 / height)
        return max(16, int(width * factor)), max(16, int(height * factor))

    def _show(self, time):
        self.clock_label.setText(f"{time:.1f} / {self.animation.duration:.1f} s")
        if not self.animation.keyframes:
            self.preview.setPixmap(QPixmap())
            self.preview.setText(tr("Agrega vistas para ver aquí la animación."))
            return

        def action():
            renderer = self._renderer or self._make_renderer(self._preview_size(), PREVIEW_FPS)
            self.preview.setPixmap(QPixmap.fromImage(renderer.image_at(time)))

        if not self._guard(action):
            self.pause()

    def _scrubbed(self, value):
        if not self._loading and not self.timer.isActive():
            self._show(value / 100)

    def toggle_play(self):
        if self.play_button.text() == "⏸":
            self.pause()
            return
        if self.animation.duration <= 0:
            self._message(tr("Agrega al menos dos vistas."))
            return
        if not self._guard(lambda: setattr(self, "_renderer", self._make_renderer(self._preview_size(), PREVIEW_FPS))):
            return
        start = self.slider.value() / 100
        self._clock_start = 0.0 if start >= self.animation.duration - 0.01 else start
        self._clock.start()
        self.play_button.setText("⏸")
        self.timer.start(0)

    def pause(self):
        self.timer.stop()
        self._renderer = None
        self.play_button.setText("▶")

    def _tick(self):
        """Va al ritmo del reloj: si un cuadro tarda, se saltan los siguientes."""
        time = self._clock_start + self._clock.elapsed() / 1000
        done = time >= self.animation.duration
        time = min(time, self.animation.duration)
        self._loading = True
        self.slider.setValue(int(round(time * 100)))
        self._loading = False
        self._show(time)
        if self._renderer is None:
            return
        if done:
            self.pause()
        else:
            self.timer.start(int(1000 / PREVIEW_FPS / 2))

    # -- textos --------------------------------------------------------------------------
    def _refresh_overlays(self, row):
        self._loading = True
        self.overlay_list.clear()
        for overlay in self.animation.overlays:
            self.overlay_list.addItem(self._overlay_name(overlay))
        count = len(self.animation.overlays)
        row = max(0, min(count - 1, row)) if count else -1
        self.overlay_list.setCurrentRow(row)
        self._loading = False
        self._overlay_selected(row)

    @staticmethod
    def _overlay_name(overlay):
        return (SHAPES.get(overlay.shape) or os.path.basename(overlay.image) or overlay.text.split("\n")[0]
                or tr("(vacío)"))

    def _overlay_selected(self, row):
        if self._loading:
            return
        valid = 0 <= row < len(self.animation.overlays)
        self.overlay_form.setEnabled(valid)
        if not valid:
            return
        overlay = self.animation.overlays[row]
        self._loading = True
        self.text.setPlainText(overlay.text)
        placed = overlay.x is not None and overlay.y is not None
        self.anchor.setCurrentIndex(len(ANCHORS) if placed else list(ANCHORS.values()).index(tuple(overlay.anchor)))
        self.shape_fill.setColor(QColor(overlay.fill or "#00ffffff"))
        self.shape_width.setValue(overlay.width)
        self.shape_line.setValue(overlay.line)
        self.shape_rotation.setValue(overlay.rotation)
        self.text_size.setValue(overlay.size)
        self.text_color.setColor(QColor(overlay.color))
        self.text_halo.setColor(QColor(overlay.halo))
        self.text_start.setValue(overlay.start)
        self.text_end.setValue(overlay.end or 0)
        self.text_fade.setValue(overlay.fade)
        self._loading = False
        form = self.overlay_form.layout()
        solid = overlay.shape in (ARROW, POINT)
        for widget, visible in (
            (self.text, not overlay.image and not overlay.shape),
            (self.text_color, not overlay.image),
            (self.text_halo, not overlay.image and (solid or not overlay.shape)),
            (self.shape_fill, bool(overlay.shape) and not solid),
            (self.shape_width, bool(overlay.shape) and not solid),
            (self.shape_line, bool(overlay.shape)),
            (self.shape_rotation, bool(overlay.shape) and overlay.shape != POINT),
        ):
            _show_row(form, widget, visible)

    def _overlay_edited(self, *_):
        row = self.overlay_list.currentRow()
        if self._loading or row < 0:
            return
        overlay = self.animation.overlays[row]
        overlay.text = self.text.toPlainText()
        if self.anchor.currentIndex() < len(ANCHORS):
            overlay.anchor = list(ANCHORS.values())[self.anchor.currentIndex()]
            overlay.x = overlay.y = None
        elif overlay.x is None:
            overlay.x = overlay.y = 50.0
        fill = self.shape_fill.color()
        overlay.fill = fill.name(QColor.NameFormat.HexArgb) if fill.alpha() else ""
        overlay.width, overlay.line = self.shape_width.value(), self.shape_line.value()
        overlay.rotation = self.shape_rotation.value()
        overlay.size = self.text_size.value()
        overlay.color, overlay.halo = self.text_color.color().name(), self.text_halo.color().name()
        overlay.start, overlay.end = self.text_start.value(), self.text_end.value() or None
        overlay.fade = self.text_fade.value()
        self.overlay_list.item(row).setText(self._overlay_name(overlay))
        self._save()
        self._show(self.slider.value() / 100)

    def _add_overlay(self, overlay):
        self.pause()
        self.animation.overlays.append(overlay)
        self._save()
        self._refresh_overlays(len(self.animation.overlays) - 1)
        self._show(self.slider.value() / 100)

    def add_text(self):
        self._add_overlay(Overlay(text=tr("Título")))

    def add_shape(self, shape):
        size = {ARROW: 20, POINT: 4}.get(shape, 20)
        self._add_overlay(Overlay(shape=shape, x=50.0, y=50.0, size=size, width=30, color="#ffcc00"))

    def _place_overlay(self, x, y):
        row = self.overlay_list.currentRow()
        if row < 0 or self.tabs.currentIndex() != 1:
            return
        self.pause()
        overlay = self.animation.overlays[row]
        overlay.x, overlay.y = round(x, 1), round(y, 1)
        self._save()
        self._overlay_selected(row)
        self._show(self.slider.value() / 100)

    def add_image(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Imagen"), "", tr("Imágenes (*.png *.jpg *.jpeg *.svg *.webp)"))
        if path:
            self._add_overlay(Overlay(image=path, size=12, anchor=(2, 2)))

    def remove_overlay(self):
        row = self.overlay_list.currentRow()
        if row >= 0:
            self.pause()
            del self.animation.overlays[row]
            self._save()
            self._refresh_overlays(row)
            self._show(self.slider.value() / 100)

    # -- símbolos ------------------------------------------------------------------------
    def _refresh_layers(self, *_):
        """Al cambiar de pestaña: el combo puede haber elegido una capa sin avisar (al agregarla al proyecto)."""
        self._fill_effects()
        if self.band_a.layer() is not self.wind_layer.currentLayer():
            self._wind_layer_changed(self.wind_layer.currentLayer())

    def _fill_effects(self):
        kind = symbols.kind_of(self.symbol_layer.currentLayer())
        if self.effect.property("tipo") == kind and self.effect.count():
            return
        self.effect.setProperty("tipo", kind)
        self.effect.clear()
        for key, (text, kinds) in symbols.EFFECTS.items():
            if kind in kinds:
                self.effect.addItem(text, key)

    def animate_layer(self):
        layer = self.symbol_layer.currentLayer()

        def action():
            if layer is None or self.effect.currentData() is None:
                raise AnimationError(tr("Elige una capa vectorial."))
            symbols.apply(layer, self.effect.currentData(), amount=self.amount.value() / 100,
                          color=self.effect_color.color().name(), duration=self.cycle.value(),
                          random_start=self.random_start.isChecked(), reverse=self.reverse.isChecked(),
                          repeat=self.repeat.currentData(), easing=self.easing.currentData())

        if self._guard(action):
            self._message(tr("«{name}» quedó animada.").format(name=layer.name()), "Success")

    def stop_layer(self):
        layer = self.symbol_layer.currentLayer()
        result = []
        if layer is not None and self._guard(lambda: result.append(symbols.remove(layer))):
            self._message(tr("Animación quitada.") if result[0] else tr("Esa capa no tenía animación de este panel."))

    # -- viento --------------------------------------------------------------------------
    def _wind_layer_changed(self, layer):
        self.band_a.setLayer(layer)
        self.band_b.setLayer(layer)
        if layer is not None and layer.bandCount() > 1:
            self.band_a.setBand(1)
            self.band_b.setBand(2)

    def _wind_mode_changed(self, *_):
        uv = self.wind_mode.currentData() == wind.UV
        self.band_a_label.setText(tr("Banda U") if uv else tr("Velocidad"))
        self.band_b_label.setText(tr("Banda V") if uv else tr("Dirección"))
        self.wind_from.setEnabled(not uv)

    def create_wind(self):
        def action():
            layer = self.wind_layer.currentLayer()
            if layer is None:
                raise AnimationError(tr("Agrega un ráster con el viento: dos bandas, U y V o velocidad y dirección."))
            if self.band_a.currentBand() == self.band_b.currentBand():
                raise AnimationError(tr("Elige dos bandas distintas."))
            settings = self.canvas.mapSettings()
            view = self.wind_view.isChecked()
            result = wind.streamlines(
                layer, self.band_a.currentBand(), self.band_b.currentBand(), self.wind_mode.currentData(),
                self.wind_from.isChecked(), self.wind_count.value(), self.wind_reach.value() / 100,
                settings.visibleExtent() if view else None, settings.destinationCrs() if view else None,
                width=self.wind_width.value(), duration=self.wind_cycle.value(), tail=self.wind_tail.value() / 100,
                glow=self.wind_glow.isChecked(),
            )
            QgsProject.instance().addMapLayer(result)
            self._message(tr("«{name}»: {featureCount} líneas.").format(name=result.name(), featureCount=result.featureCount()), "Success")

        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self._guard(action)
        finally:
            QApplication.restoreOverrideCursor()

    # -- exportar ------------------------------------------------------------------------
    def _size_changed(self, *_):
        size = self.size.currentData()
        for box, position in ((self.width_box, 0), (self.height_box, 1)):
            box.setEnabled(size is None)
            if size is not None:
                box.setValue(size[position])
        self._show(self.slider.value() / 100)

    def _show_ffmpeg(self):
        program = export.find_ffmpeg()
        self.ffmpeg_label.setText(
            f"ffmpeg: {program}" if program else
            tr("Para MP4 y GIF instala ffmpeg (gratuito, ffmpeg.org) e indica dónde está ffmpeg.exe. "
            "El AVI y las imágenes no lo necesitan."))

    def choose_ffmpeg(self):
        path, _ = QFileDialog.getOpenFileName(self, tr("Ubicación de ffmpeg"), "", tr("ffmpeg (ffmpeg.exe ffmpeg);;Todos (*)"))
        if path:
            export.set_ffmpeg(path)
            self._show_ffmpeg()

    def export(self):
        self.pause()
        if self.animation.duration <= 0:
            self._message(tr("Agrega al menos dos vistas antes de exportar."), "Warning")
            return
        kind = self.format.currentData()
        folder = QgsProject.instance().homePath() or os.path.expanduser("~")
        path, _ = QFileDialog.getSaveFileName(self, tr("Exportar animación"), os.path.join(folder, "animacion." + kind),
                                              f"{export.FORMATS[kind]} (*.{kind})")
        if not path:
            return
        if not path.lower().endswith("." + kind):
            path += "." + kind
        self.run_export(path, kind)

    def run_export(self, path, kind):
        dialog = QProgressDialog(tr("Dibujando cuadros…"), tr("Cancelar"), 0, 100, self)
        dialog.setWindowTitle(tr("Exportar animación"))
        dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        dialog.setMinimumDuration(0)

        def progress(done, total):
            dialog.setMaximum(total)
            dialog.setValue(done)
            dialog.setLabelText(tr("Cuadro {v} de {total}").format(v=done + 1, total=total))
            QApplication.processEvents()
            return not dialog.wasCanceled()

        result = []

        def action():
            size = (self.width_box.value(), self.height_box.value())
            try:
                renderer = self._make_renderer(size, self.fps.value())
                result.append(export.export(renderer, path, kind, self.quality.value(), progress))
            except OSError as error:
                raise AnimationError(tr("No se pudo escribir el archivo: {error}").format(error=error)) from error

        try:
            good = self._guard(action)
        finally:
            dialog.close()
            dialog.deleteLater()
        if good:
            self._message(tr("Listo: {v}").format(v=result[0]) if result[0] else tr("Exportación cancelada."),
                          "Success" if result[0] else "Info", 0 if result[0] else 6)

    def sizeHint(self):  # noqa: N802 - API de Qt
        return QSize(360, 640)
