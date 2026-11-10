"""Hilos para no bloquear la interfaz de QGIS durante llamadas al modelo."""

from qgis.PyQt.QtCore import QThread, pyqtSignal


class ModelWorker(QThread):
    done = pyqtSignal(int, str)
    failed = pyqtSignal(int, str)

    def __init__(self, generation, provider, messages, schema, parent=None):
        super().__init__(parent)
        self.generation = generation
        self.provider = provider
        self.messages = messages
        self.schema = schema

    def run(self):
        try:
            text = self.provider.chat(self.messages, self.schema)
            self.done.emit(self.generation, text or "")
        except Exception as exc:  # noqa: BLE001 - se muestra al usuario
            self.failed.emit(self.generation, str(exc))


class PullWorker(QThread):
    progress = pyqtSignal(float, float, str)
    finished_ok = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, provider, model, parent=None):
        super().__init__(parent)
        self.provider = provider
        self.model = model
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            ok = self.provider.pull(self.model, lambda c, t, s: self.progress.emit(float(c or 0), float(t or 0), s),
                                    lambda: self._cancel)
            if ok:
                self.finished_ok.emit()
            else:
                self.failed.emit("La descarga terminó sin confirmación de éxito.")
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
