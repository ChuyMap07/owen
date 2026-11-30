"""Asistente de errores: cuando un geoproceso o un script de Python falla en QGIS, aparece en la barra de mensajes
un botón «Preguntar a Owen» (como «Ask Assistant» en ArcGIS Pro). Owen recibe el registro del error, los
parámetros del algoritmo y lo explica."""

import time

from qgis.core import Qgis, QgsApplication
from qgis.PyQt.QtCore import QObject, QTimer
from qgis.PyQt.QtWidgets import QPushButton
from ..core.i18n import tr

_IGNORE_TAGS = {"Owen", tr("Copiloto")}
_TAGS = {tr("Processing"), tr("Python error"), tr("Python warning"), "GDAL", "OGR"}


def _critical():
    group = getattr(Qgis, "MessageLevel", None)
    v = getattr(group, "Critical", None) if group is not None else None
    return v if v is not None else Qgis.Critical


class ErrorWatcher(QObject):
    def __init__(self, iface, ask, parent=None):
        """ask(texto_del_error) abre Owen en modo Errores con ese texto."""
        super().__init__(parent)
        self.iface = iface
        self.ask = ask
        self._buf = []
        self._last_shown = 0.0
        self._pending = QTimer(self)
        self._pending.setSingleShot(True)
        self._pending.setInterval(700)      # junta las líneas del mismo error
        self._pending.timeout.connect(self._show)
        self._history = None
        QgsApplication.messageLog().messageReceived.connect(self._on_log)
        self._hook_history()

    def stop(self):
        try:
            QgsApplication.messageLog().messageReceived.disconnect(self._on_log)
        except (TypeError, RuntimeError):
            pass
        if self._history is not None:
            try:
                self._history.entryUpdated.disconnect(self._on_history)
            except (TypeError, RuntimeError, AttributeError):
                pass

    # ----------------------------------------------------------- fuentes
    def _on_log(self, message, tag, level):
        if tag in _IGNORE_TAGS or level != _critical():
            return
        if tag not in _TAGS and "error" not in (message or "").lower():
            return
        self._add("[%s] %s" % (tag, message))

    def _hook_history(self):
        """Historial de Processing (QGIS ≥ 3.32): trae el algoritmo, sus parámetros y su registro."""
        try:
            from qgis.gui import QgsGui
            reg = QgsGui.historyProviderRegistry()
            reg.entryUpdated.connect(self._on_history)
            self._history = reg
        except Exception:  # noqa: BLE001 - versiones sin historial
            self._history = None

    def _on_history(self, entry_id, entry, *args):
        try:
            data = entry if isinstance(entry, dict) else dict(entry)
        except Exception:  # noqa: BLE001
            return
        log = str(data.get("log") or "")
        results = data.get("results")
        failed = ("failed" in log.lower() or "error" in log.lower() or "falló" in log.lower()) and \
            not results
        if not failed:
            return
        parts = [tr("Algoritmo: %s") % data.get("algorithm_id", "?")]
        if data.get("parameters"):
            parts.append(tr("Parámetros: %s") % data.get("parameters"))
        parts.append(log)
        self._add("\n".join(parts))

    # ----------------------------------------------------------- aviso
    def _add(self, text):
        now = time.time()
        self._buf = [(t, x) for t, x in self._buf if now - t < 20] + [(now, text)]
        self._pending.start()

    def _text(self):
        from ..core.errors import compact
        return compact("\n".join(x for _t, x in self._buf))

    def _show(self):
        if time.time() - self._last_shown < 8 or not self._buf:
            return
        self._last_shown = time.time()
        text = self._text()
        bar = self.iface.messageBar()
        item = bar.createMessage("Owen", tr("Hubo un error. ¿Quieres que te explique qué pasó y cómo arreglarlo?"))
        btn = QPushButton(tr("Preguntar a Owen"))

        def go():
            try:
                bar.popWidget(item)
            except RuntimeError:
                pass
            self._buf = []
            self.ask(text)
        btn.clicked.connect(go)
        item.layout().addWidget(btn)
        group = getattr(Qgis, "MessageLevel", None)
        level = getattr(group, "Warning", None) if group is not None else None
        bar.pushWidget(item, level if level is not None else Qgis.Warning, 15)
