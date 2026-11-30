"""Tareas en segundo plano de la voz: instalar el dictado y transcribir lo grabado."""

from qgis.core import QgsApplication, QgsTask
from qgis.PyQt.QtCore import QObject, QThread, pyqtSignal
from ..core.i18n import tr

_STATE = {"task": None}


def _flag():
    f = getattr(QgsTask, "CanCancel", None)
    return f if f is not None else QgsTask.Flag.CanCancel


class _InstallTask(QgsTask):
    def __init__(self, size, on_done):
        super().__init__(tr("Owen: instalando el dictado por voz"), _flag())
        self.size = size
        self.on_done = on_done
        self.ok, self.msg = False, ""

    def run(self):
        from ..core import geoai_models as gm
        from ..core import voice
        try:
            if not voice.dictation_ready():
                self.setProgress(5)
                ok, text, _origin = gm.install_packages(list(voice.VOICE_PACKAGES), canceled=self.isCanceled)
                if not ok:
                    self.msg = text
                    return False
            self.setProgress(50)
            voice.prepare(self.size)      # descarga el modelo (una vez)
            self.ok = True
            return True
        except Exception as exc:  # noqa: BLE001
            self.msg = str(exc)
            return False

    def finished(self, result):
        _STATE["task"] = None
        if self.on_done:
            self.on_done(self.ok, self.msg)


def start_voice_install(size, on_done=None):
    if _STATE["task"] is not None:
        return _STATE["task"]
    task = _InstallTask(size, on_done)
    _STATE["task"] = task
    QgsApplication.taskManager().addTask(task)
    return task


class TranscribeWorker(QThread):
    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, audio, size, parent=None):
        super().__init__(parent)
        self.audio = audio
        self.size = size

    def run(self):
        from ..core import voice
        try:
            self.done.emit(voice.transcribe(self.audio, self.size))
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class Signals(QObject):
    """Puente para avisos que llegan desde el hilo del micrófono."""
    pause = pyqtSignal()
    level = pyqtSignal(float)
