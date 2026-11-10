"""Asistente de primer uso y configuración del modelo local."""

import os
import shutil

from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.PyQt.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
)

from ..core import settings
from ..providers.ollama import DEFAULT_PROFILE, DOWNLOAD_PAGE, PROFILES, OllamaProvider
from .workers import PullWorker

_CUSTOM = "personalizado"


def _free_gb(path):
    try:
        return shutil.disk_usage(path).free / 1e9
    except OSError:
        return None


class SetupDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Copiloto — modelo local")
        self.setMinimumWidth(520)
        self._pull = None
        self._build_ui()
        self._load()
        self.check_status()

    def _build_ui(self):
        lay = QVBoxLayout(self)
        intro = QLabel("Copiloto usa un modelo de lenguaje que se ejecuta en tu computadora con "
                       "<b>Ollama</b>. No necesita claves de API ni créditos; sólo la primera "
                       "descarga requiere Internet. Tus datos no salen del equipo.")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        # 1. Motor
        box1 = QGroupBox("1. Motor local (Ollama)")
        f1 = QVBoxLayout(box1)
        self.lbl_runtime = QLabel()
        self.lbl_runtime.setWordWrap(True)
        f1.addWidget(self.lbl_runtime)
        row = QHBoxLayout()
        b_get = QPushButton("Descargar Ollama…")
        b_get.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(DOWNLOAD_PAGE)))
        b_chk = QPushButton("Comprobar de nuevo")
        b_chk.clicked.connect(self.check_status)
        row.addWidget(b_get)
        row.addWidget(b_chk)
        row.addStretch(1)
        f1.addLayout(row)
        form_url = QFormLayout()
        self.ed_url = QLineEdit()
        form_url.addRow("Dirección:", self.ed_url)
        f1.addLayout(form_url)
        lay.addWidget(box1)

        # 2. Modelo
        box2 = QGroupBox("2. Modelo")
        f2 = QFormLayout(box2)
        self.cb_profile = QComboBox()
        for key in PROFILES:
            self.cb_profile.addItem(key.capitalize(), key)
        self.cb_profile.addItem("Personalizado", _CUSTOM)
        self.cb_profile.currentIndexChanged.connect(self._profile_changed)
        f2.addRow("Perfil:", self.cb_profile)
        self.ed_model = QLineEdit()
        f2.addRow("Modelo:", self.ed_model)
        self.lbl_profile = QLabel()
        self.lbl_profile.setWordWrap(True)
        f2.addRow(self.lbl_profile)
        self.lbl_model = QLabel()
        self.lbl_model.setWordWrap(True)
        f2.addRow(self.lbl_model)
        self.progress = QProgressBar()
        self.progress.hide()
        f2.addRow(self.progress)
        row2 = QHBoxLayout()
        self.b_pull = QPushButton("Descargar modelo")
        self.b_pull.clicked.connect(self.pull_model)
        self.b_cancel = QPushButton("Cancelar descarga")
        self.b_cancel.clicked.connect(self.cancel_pull)
        self.b_cancel.hide()
        self.b_del = QPushButton("Eliminar modelo")
        self.b_del.clicked.connect(self.delete_model)
        row2.addWidget(self.b_pull)
        row2.addWidget(self.b_cancel)
        row2.addWidget(self.b_del)
        row2.addStretch(1)
        f2.addRow(row2)
        lay.addWidget(box2)

        # 3. Modo
        box3 = QGroupBox("3. Modo")
        f3 = QVBoxLayout(box3)
        self.rb_ollama = QRadioButton("Modelo local (recomendado)")
        self.rb_mock = QRadioButton("Simulado: sin modelo, sólo órdenes básicas (para probar)")
        f3.addWidget(self.rb_ollama)
        f3.addWidget(self.rb_mock)
        lay.addWidget(box3)

        btns = QHBoxLayout()
        btns.addStretch(1)
        b_save = QPushButton("Guardar")
        b_save.setDefault(True)
        b_save.clicked.connect(self.save)
        b_close = QPushButton("Cerrar")
        b_close.clicked.connect(self.reject)
        btns.addWidget(b_save)
        btns.addWidget(b_close)
        lay.addLayout(btns)

    # ------------------------------------------------------------ estado
    def _load(self):
        self.ed_url.setText(settings.ollama_url())
        profile = settings.get("profile", DEFAULT_PROFILE) or DEFAULT_PROFILE
        idx = self.cb_profile.findData(profile)
        self.cb_profile.setCurrentIndex(max(idx, 0))
        self.ed_model.setText(settings.model_name())
        self._profile_changed()
        (self.rb_mock if settings.provider_name() == "mock" else self.rb_ollama).setChecked(True)

    def _provider(self):
        return OllamaProvider(self.ed_model.text().strip(), self.ed_url.text().strip())

    def _profile_changed(self):
        key = self.cb_profile.currentData()
        custom = key == _CUSTOM
        self.ed_model.setReadOnly(not custom)
        free = _free_gb(os.path.expanduser("~"))
        free_txt = "Espacio libre: %.1f GB." % free if free is not None else ""
        if custom:
            self.lbl_profile.setText("Escribe el nombre de cualquier modelo de ollama.com/library. " + free_txt)
            return
        p = PROFILES[key]
        self.ed_model.setText(p["model"])
        warn = ""
        if free is not None and free < p["size_gb"] * 1.2:
            warn = " <b style='color:#c62828'>Espacio insuficiente.</b>"
        self.lbl_profile.setText("%s Descarga ≈ %.1f GB; recomendado ≥ %d GB de RAM. %s%s"
                                 % (p["desc"], p["size_gb"], p["ram_gb"], free_txt, warn))

    def check_status(self):
        prov = self._provider()
        if not prov.is_running():
            self.lbl_runtime.setText("<span style='color:#c62828'>○ Ollama no responde en %s.</span> "
                                     "Instálalo desde ollama.com (gratis), ábrelo y pulsa «Comprobar de nuevo»."
                                     % html_escape(prov.base_url))
            self.lbl_model.setText("")
            self.b_pull.setEnabled(False)
            self.b_del.setEnabled(False)
            return False
        self.lbl_runtime.setText("<span style='color:#2e7d32'>● Ollama %s en ejecución.</span>"
                                 % html_escape(prov.version()))
        try:
            installed = prov.has_model()
        except Exception as exc:  # noqa: BLE001
            self.lbl_model.setText(str(exc))
            return False
        self.lbl_model.setText(("<span style='color:#2e7d32'>● Modelo instalado. Funciona sin Internet.</span>"
                                if installed else "○ Modelo no descargado todavía."))
        self.b_pull.setEnabled(self._pull is None)
        self.b_pull.setText("Actualizar modelo" if installed else "Descargar modelo")
        self.b_del.setEnabled(installed)
        return installed

    # --------------------------------------------------------- descarga
    def pull_model(self):
        model = self.ed_model.text().strip()
        if not model:
            return
        self.progress.setRange(0, 0)
        self.progress.show()
        self.b_pull.setEnabled(False)
        self.b_cancel.show()
        self._pull = PullWorker(self._provider(), model, self)
        self._pull.progress.connect(self._on_progress)
        self._pull.finished_ok.connect(self._on_pull_ok)
        self._pull.failed.connect(self._on_pull_failed)
        self._pull.start()

    def cancel_pull(self):
        if self._pull:
            self._pull.cancel()

    def _on_progress(self, completed, total, status):
        if total > 0:
            self.progress.setRange(0, 1000)
            self.progress.setValue(int(1000 * completed / total))
            self.progress.setFormat("%s — %.2f / %.2f GB" % (status, completed / 1e9, total / 1e9))
        else:
            self.progress.setRange(0, 0)
            self.progress.setFormat(status)

    def _pull_done(self):
        self._pull = None
        self.b_cancel.hide()
        self.progress.hide()

    def _on_pull_ok(self):
        self._pull_done()
        self.check_status()
        QMessageBox.information(self, "Copiloto", "Modelo descargado. Ya puedes usar Copiloto sin Internet.")

    def _on_pull_failed(self, error):
        self._pull_done()
        self.check_status()
        QMessageBox.warning(self, "Copiloto", error)

    def delete_model(self):
        model = self.ed_model.text().strip()
        if QMessageBox.question(self, "Copiloto", "¿Eliminar el modelo '%s' del disco?" % model) \
                != QMessageBox.StandardButton.Yes:
            return
        try:
            self._provider().delete(model)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.warning(self, "Copiloto", str(exc))
        self.check_status()

    # ------------------------------------------------------------ guardar
    def save(self):
        settings.set_("ollama_url", self.ed_url.text().strip())
        settings.set_("profile", self.cb_profile.currentData())
        settings.set_("model", self.ed_model.text().strip())
        settings.set_("provider", "mock" if self.rb_mock.isChecked() else "ollama")
        settings.set_("first_run_done", "true")
        self.accept()

    def reject(self):
        if self._pull:
            self._pull.cancel()
            self._pull.wait(3000)
        super().reject()


def html_escape(text):
    import html
    return html.escape(str(text))
