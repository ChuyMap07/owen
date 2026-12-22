"""Ventanas de «Enfoque» (qué herramientas usa Owen) y «Voz» (leer en voz alta y dictar)."""

from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout,
                                 QGroupBox, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton, QTreeWidget,
                                 QTreeWidgetItem, QVBoxLayout)

from ..core import settings
from ..core.i18n import tr
from . import theme


def _enum(owner, scoped, name):
    value = getattr(owner, name, None)
    return value if value is not None else getattr(getattr(owner, scoped), name)


CHECKED = _enum(Qt, "CheckState", "Checked")
UNCHECKED = _enum(Qt, "CheckState", "Unchecked")
PARTIAL = _enum(Qt, "CheckState", "PartiallyChecked")
USER_CHECKABLE = _enum(Qt, "ItemFlag", "ItemIsUserCheckable")
AUTO_TRISTATE = getattr(Qt, "ItemIsAutoTristate", None) or getattr(getattr(Qt, "ItemFlag", Qt), "ItemIsAutoTristate")


class FocusDialog(QDialog):
    """Grupos de herramientas (y herramientas sueltas) que Owen puede usar en el modo Acciones."""

    def __init__(self, registry, parent=None):
        super().__init__(parent)
        from ..core import focus
        from .chat_view import STEP_LABELS
        self.setWindowTitle(tr("Owen — Enfoque"))
        theme.dress(self, theme.tokens(self), "OwenFocus")
        self.resize(460, 560)
        lay = QVBoxLayout(self)
        info = QLabel(tr("Elige qué puede hacer Owen en el modo Acciones. Con menos herramientas activas elige mejor y "
                      "responde más rápido. Lo básico (consultar capas, buscar y deshacer) siempre está activo."))
        info.setWordWrap(True)
        lay.addWidget(info)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Buscar herramienta…"))
        self.search.textChanged.connect(self._filter)
        lay.addWidget(self.search)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        lay.addWidget(self.tree, 1)
        disabled = settings.disabled_tools()
        names = registry.names()
        for key, label, tools in focus.groups(names):
            g = QTreeWidgetItem([label])
            g.setFlags(g.flags() | USER_CHECKABLE | AUTO_TRISTATE)
            for n in tools:
                desc = ""
                try:
                    desc = registry.get(n).description.split(".")[0]
                except Exception:  # noqa: BLE001
                    pass
                it = QTreeWidgetItem(["%s  (%s)" % (tr(STEP_LABELS.get(n, n)), n)])
                it.setToolTip(0, desc)
                it.setData(0, _enum(Qt, "ItemDataRole", "UserRole"), n)
                it.setFlags(it.flags() | USER_CHECKABLE)
                it.setCheckState(0, UNCHECKED if n in disabled else CHECKED)
                g.addChild(it)
            self.tree.addTopLevelItem(g)
        row = QHBoxLayout()
        for text, state in ((tr("Activar todo"), True), (tr("Desactivar todo"), False)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, s=state: self._all(s))
            row.addWidget(b)
        row.addStretch(1)
        lay.addLayout(row)
        self.count = QLabel()
        lay.addWidget(self.count)
        self.tree.itemChanged.connect(lambda *_: self._update_count())
        self._update_count()
        bb = QDialogButtonBox(_enum(QDialogButtonBox, "StandardButton", "Ok") |
                              _enum(QDialogButtonBox, "StandardButton", "Cancel"))
        ok = bb.button(_enum(QDialogButtonBox, "StandardButton", "Ok"))
        theme.set_class(ok, "primary")
        ok.setText(tr("Guardar"))
        bb.button(_enum(QDialogButtonBox, "StandardButton", "Cancel")).setText(tr("Cancelar"))
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def _items(self):
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            for j in range(g.childCount()):
                yield g.child(j)

    def _all(self, on):
        for i in range(self.tree.topLevelItemCount()):
            self.tree.topLevelItem(i).setCheckState(0, CHECKED if on else UNCHECKED)

    def _filter(self, text):
        t = text.lower().strip()
        for i in range(self.tree.topLevelItemCount()):
            g = self.tree.topLevelItem(i)
            any_visible = False
            for j in range(g.childCount()):
                c = g.child(j)
                vis = not t or t in c.text(0).lower() or t in (c.toolTip(0) or "").lower()
                c.setHidden(not vis)
                any_visible |= vis
            g.setHidden(not any_visible)
            g.setExpanded(bool(t))

    def _update_count(self):
        items = list(self._items())
        on = sum(1 for it in items if it.checkState(0) == CHECKED)
        self.count.setText(tr("%d de %d herramientas activas") % (on, len(items)))

    def _save(self):
        role = _enum(Qt, "ItemDataRole", "UserRole")
        off = [it.data(0, role) for it in self._items() if it.checkState(0) != CHECKED]
        settings.set_disabled_tools(off)
        self.accept()


class VoiceDialog(QDialog):
    """Ajustes de voz, como los de Audio del asistente de ArcGIS Pro."""

    def __init__(self, parent=None):
        super().__init__(parent)
        from ..core import voice
        self.setWindowTitle(tr("Owen — Voz"))
        theme.dress(self, theme.tokens(self), "OwenVoice")
        lay = QVBoxLayout(self)
        self.setMinimumWidth(480)
        lay.setContentsMargins(20, 14, 20, 16)
        lay.setSpacing(12)
        g1 = QGroupBox(tr("Dictar (micrófono)"))
        f1 = QFormLayout(g1)
        self.allow = QCheckBox(tr("Permitir dictar con el micrófono  (Ctrl+Shift+Espacio)"))
        self.allow.setChecked(settings.voice_bool("input", True))
        self.autosend = QCheckBox(tr("Enviar solo después de una pausa"))
        self.autosend.setChecked(settings.voice_bool("autosubmit", True))
        self.pause = QDoubleSpinBox()
        self.pause.lineEdit().setTextMargins(8, 0, 0, 0)     # la hoja de estilos no alcanza este margen
        self.pause.setRange(0.6, 5.0)
        self.pause.setSingleStep(0.2)
        self.pause.setSuffix(" s")
        self.pause.setValue(float(settings.voice_value("pause", 1.6)))
        self.size = QComboBox()
        for k, label in voice.WHISPER_SIZES.items():
            self.size.addItem(label, k)
        self.size.setCurrentIndex(max(0, self.size.findData(settings.voice_value("size", "base"))))
        f1.addRow(self.allow)
        f1.addRow(self.autosend)
        f1.addRow(tr("Pausa para enviar:"), self.pause)
        f1.addRow("Reconocimiento:", self.size)
        self.state = QLabel()
        self.state.setWordWrap(True)
        self.state.setMinimumHeight(3 * self.state.fontMetrics().lineSpacing())
        self.btn_install = QPushButton(tr("Instalar dictado"))
        self.btn_install.clicked.connect(self._install)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.hide()
        f1.addRow(self.state)
        f1.addRow(self.btn_install)
        f1.addRow(self.bar)
        lay.addWidget(g1)

        g2 = QGroupBox(tr("Leer en voz alta"))
        f2 = QFormLayout(g2)
        self.read = QCheckBox(tr("Leer las respuestas automáticamente"))
        self.read.setChecked(settings.voice_bool("read", False))
        self.flow = QCheckBox(tr("Conversación por voz (después de leer, vuelve a escuchar)"))
        self.flow.setChecked(settings.voice_bool("flow", False))
        self.flow.toggled.connect(self._flow)
        self.speed = QComboBox()
        for v in (0.5, 0.75, 1.0, 1.25, 1.5, 1.75, 2.0):
            self.speed.addItem("%gx" % v, v)
        self.speed.setCurrentIndex(max(0, self.speed.findData(float(settings.voice_value("speed", 1.0)))))
        self.voice = QComboBox()
        self.voice.addItem(tr("Automática (español si hay)"), "")
        f2.addRow(self.read)
        f2.addRow(self.flow)
        f2.addRow("Velocidad:", self.speed)
        f2.addRow("Voz:", self.voice)
        test = QPushButton(tr("Probar"))
        test.clicked.connect(lambda: voice.SPEAKER.speak("Hola, soy Owen. Así se oyen mis respuestas.",
                                                         self.speed.currentData(), self.voice.currentData()))
        f2.addRow(test)
        lay.addWidget(g2)
        bb = QDialogButtonBox(_enum(QDialogButtonBox, "StandardButton", "Ok") |
                              _enum(QDialogButtonBox, "StandardButton", "Cancel"))
        ok = bb.button(_enum(QDialogButtonBox, "StandardButton", "Ok"))
        theme.set_class(ok, "primary")
        ok.setText(tr("Guardar"))
        bb.button(_enum(QDialogButtonBox, "StandardButton", "Cancel")).setText(tr("Cancelar"))
        bb.accepted.connect(self._save)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._refresh()
        QTimer.singleShot(50, self._load_voices)

    def _load_voices(self):
        from ..core import voice
        current = settings.voice_value("name", "")
        for name, culture in voice.SPEAKER.voices():
            self.voice.addItem("%s (%s)" % (name, culture), name)
        i = self.voice.findData(current)
        if i >= 0:
            self.voice.setCurrentIndex(i)

    def _flow(self, on):
        if on:
            self.allow.setChecked(True)
            self.autosend.setChecked(True)
            self.read.setChecked(True)

    def _refresh(self):
        from ..core import voice
        size = self.size.currentData()
        if not voice.dictation_ready():
            self.state.setText(tr("Para dictar hay que instalar el reconocimiento de voz (Whisper, sin Internet "
                               "después): unos 70 MB de bibliotecas más el modelo elegido."))
            self.btn_install.setText(tr("Instalar dictado"))
            self.btn_install.show()
        elif not voice.model_downloaded(size):
            self.state.setText(tr("Bibliotecas listas. Falta descargar el modelo de voz «%s».") % size)
            self.btn_install.setText(tr("Descargar modelo de voz"))
            self.btn_install.show()
        else:
            self.state.setText(tr("✓ Dictado listo."))
            self.btn_install.hide()

    def _install(self):
        from .voice_task import start_voice_install
        self.btn_install.setEnabled(False)
        self.bar.show()
        self.state.setText(tr("Instalando… puedes cerrar esta ventana; sigue en segundo plano."))

        def done(ok, msg):
            try:
                self.bar.hide()
                self.btn_install.setEnabled(True)
                self._refresh()
                if not ok:
                    self.state.setText(tr("No se pudo instalar: %s") % msg)
            except RuntimeError:   # la ventana ya se cerró
                pass
        start_voice_install(self.size.currentData(), done)

    def _save(self):
        settings.set_voice("input", self.allow.isChecked())
        settings.set_voice("autosubmit", self.autosend.isChecked())
        settings.set_voice("pause", self.pause.value())
        settings.set_voice("size", self.size.currentData())
        settings.set_voice("read", self.read.isChecked())
        settings.set_voice("flow", self.flow.isChecked())
        settings.set_voice("speed", self.speed.currentData())
        settings.set_voice("name", self.voice.currentData() or "")
        self.accept()


class VisionDialog(QDialog):
    """Descarga y estado del modelo de visión (para preguntar sobre imágenes)."""

    _task = None

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Owen — Modelo de visión"))
        theme.dress(self, theme.tokens(self), "OwenVision")
        lay = QVBoxLayout(self)
        self.setMinimumWidth(480)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        info = QLabel(tr("Con el modelo de visión puedes pegar (Ctrl+V) o arrastrar imágenes al chat: capturas de QGIS, "
                      "mapas, errores, gráficas o fotos, y preguntarle a Owen sobre ellas. Es Qwen2.5-VL 3B "
                      "(Apache 2.0), se descarga una sola vez (~3 GB) y funciona sin Internet. Usa unos 4 GB de RAM "
                      "mientras está cargado."))
        info.setWordWrap(True)
        lay.addWidget(info)
        self.state = QLabel()
        self.state.setWordWrap(True)
        lay.addWidget(self.state)
        self.bar = QProgressBar()
        self.bar.hide()
        lay.addWidget(self.bar)
        row = QHBoxLayout()
        self.btn = QPushButton(tr("Descargar modelo de visión"))
        theme.set_class(self.btn, "primary")
        self.btn.clicked.connect(self._download)
        self.btn_free = QPushButton(tr("Liberar memoria"))
        self.btn_free.setToolTip(tr("Cierra el modelo de visión hasta la próxima imagen"))
        self.btn_free.clicked.connect(self._free)
        row.addWidget(self.btn)
        row.addWidget(self.btn_free)
        row.addStretch(1)
        lay.addLayout(row)
        bb = QDialogButtonBox(_enum(QDialogButtonBox, "StandardButton", "Close"))
        bb.button(_enum(QDialogButtonBox, "StandardButton", "Close")).setText(tr("Cerrar"))
        bb.rejected.connect(self.reject)
        bb.accepted.connect(self.accept)
        lay.addWidget(bb)
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._poll)
        self._refresh()
        if VisionDialog._task is not None:
            self._show_progress()

    def _refresh(self):
        from ..core import vision
        if vision.ready():
            self.state.setText(tr("✓ Listo: pega o arrastra una imagen al chat."))
            self.btn.hide()
        elif not settings.installer().runtime_installed():
            self.state.setText(tr("Primero instala el motor local de Owen en «Modelo y configuración»."))
            self.btn.setEnabled(False)
        else:
            self.state.setText(tr("No está descargado."))
            self.btn.show()

    def _download(self):
        from qgis.core import QgsApplication, QgsTask
        from ..core import vision
        import os
        inst = settings.installer()
        log_dir = os.path.join(settings.data_dir(), "logs")

        class _T(QgsTask):
            def __init__(self):
                flag = getattr(QgsTask, "CanCancel", None)
                super().__init__(tr("Owen: descargando el modelo de visión"),
                                 flag if flag is not None else QgsTask.Flag.CanCancel)
                self.error = ""

            def run(self):
                try:
                    vision.prepare(inst, log_dir)
                    return True
                except Exception as exc:  # noqa: BLE001
                    self.error = str(exc)
                    return False

            def finished(self, ok):
                VisionDialog._task = None
                if not ok:
                    VisionDialog._error = self.error
        VisionDialog._task = _T()
        VisionDialog._error = ""
        QgsApplication.taskManager().addTask(VisionDialog._task)
        self._show_progress()

    def _show_progress(self):
        self.btn.setEnabled(False)
        self.bar.show()
        self.bar.setRange(0, 100)
        self._timer.start()

    def _poll(self):
        from ..core import vision
        if VisionDialog._task is None:
            self._timer.stop()
            self.bar.hide()
            self.btn.setEnabled(True)
            err = getattr(VisionDialog, "_error", "")
            self._refresh()
            if err and not vision.ready():
                self.state.setText(tr("No se pudo descargar: %s") % err)
            return
        got = vision.downloaded_bytes()
        pct = min(99, int(100 * got / vision.APPROX_BYTES))
        self.bar.setValue(pct)
        self.state.setText(tr("Descargando… %.2f de ~%.1f GB (sigue en segundo plano si cierras esta ventana).")
                           % (got / 1e9, vision.APPROX_BYTES / 1e9) if pct < 99 else tr("Cargando el modelo…"))

    def _free(self):
        from ..core import vision
        vision.stop()
        self.state.setText(tr("Memoria liberada. Se vuelve a cargar con la siguiente imagen."))
