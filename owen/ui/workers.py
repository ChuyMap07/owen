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


class InstallWorker(QThread):
    """Instala motor y modelo en segundo plano."""

    progress = pyqtSignal(str, float, float)
    finished_ok = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, installer, model_id, parent=None):
        super().__init__(parent)
        self.installer = installer
        self.model_id = model_id
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            self.installer.install(self.model_id,
                                   lambda label, done, total: self.progress.emit(label, float(done), float(total)),
                                   lambda: self._cancel)
            self.finished_ok.emit()
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class SelfTestWorker(QThread):
    """Ejecuta el autoexamen del modelo en segundo plano (no toca el proyecto)."""

    progress = pyqtSignal(int, int, float)
    finished_ok = pyqtSignal(object, object)
    failed = pyqtSignal(str)

    def __init__(self, chat, cases, parent=None):
        super().__init__(parent)
        self.chat = chat
        self.cases = cases
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        from ..core.selftest import run
        try:
            summary, failures = run(self.chat, self.cases, lambda i, n, t: self.progress.emit(i, n, t),
                                    lambda: self._cancel)
            self.finished_ok.emit(summary, failures)
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))


class FuncWorker(QThread):
    """Corre una función en otro hilo y devuelve su resultado (o el error)."""
    done = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, func, parent=None):
        super().__init__(parent)
        self.func = func

    def run(self):
        try:
            self.done.emit(self.func())
        except Exception as exc:  # noqa: BLE001
            self.failed.emit(str(exc))
