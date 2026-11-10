"""Panel de chat y orquestación del ciclo modelo → validación → confirmación → ejecución."""

import html
import json

from qgis.core import Qgis, QgsMessageLog
from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..core import settings
from ..core.agent import ANSWER, ASK, AUTO, CONFIRM, ERROR, RETRY, Agent
from ..core.schema import RESPONSE_SCHEMA
from ..tools.registry import ToolError
from .workers import ModelWorker

LOG_TAG = "Copiloto"
_RISK_LABEL = {"read": "lectura", "view": "vista", "edit": "modifica", "code": "CÓDIGO"}


def _log(msg, level=None):
    QgsMessageLog.logMessage(msg, LOG_TAG, level if level is not None else Qgis.Info)


def _key(name):
    value = getattr(Qt, name, None)
    return value if value is not None else getattr(Qt.Key, name)


def _shift():
    value = getattr(Qt, "ShiftModifier", None)
    return value if value is not None else Qt.KeyboardModifier.ShiftModifier


class ChatInput(QPlainTextEdit):
    """Caja de texto: Enter envía, Shift+Enter hace salto de línea."""

    submitted = pyqtSignal()

    def keyPressEvent(self, event):
        if event.key() in (_key("Key_Return"), _key("Key_Enter")) and not (event.modifiers() & _shift()):
            event.accept()
            self.submitted.emit()
            return
        super().keyPressEvent(event)


class ChatDock(QDockWidget):
    def __init__(self, iface, tools, open_settings, parent=None):
        super().__init__("Copiloto", parent)
        self.setObjectName("CopilotoChatDock")
        self.iface = iface
        self.tools = tools
        self.open_settings = open_settings
        reg = tools.registry
        from ..core.router import tools_text
        self.agent = Agent(reg.names(), reg.risk_of,
                           lambda request: tools_text(reg, request, settings.code_enabled()))
        self.provider = settings.make_provider()
        self.memory = settings.memory()
        self.failures = settings.failures()
        self._last_context = None
        self._turn_steps = []
        self._generation = 0
        self._worker = None
        self._pending = None
        self._build_ui()
        self.refresh_status()

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        body = QWidget()
        lay = QVBoxLayout(body)

        top = QHBoxLayout()
        self.status = QLabel()
        self.status.setWordWrap(True)
        top.addWidget(self.status, 1)
        btn_new = QPushButton("Nueva")
        btn_new.setToolTip("Nueva conversación (borra el historial)")
        btn_new.clicked.connect(self.new_conversation)
        btn_cfg = QPushButton("Modelo…")
        btn_cfg.setToolTip("Configurar o descargar el modelo local")
        btn_cfg.clicked.connect(self.open_settings)
        btn_bad = QPushButton("👎")
        btn_bad.setToolTip("Reportar que la última respuesta salió mal (se guarda para mejorar el modelo)")
        btn_bad.setMaximumWidth(36)
        btn_bad.clicked.connect(self.report_failure)
        top.addWidget(btn_new)
        top.addWidget(btn_bad)
        top.addWidget(btn_cfg)
        lay.addLayout(top)

        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        lay.addWidget(self.view, 1)

        self.confirm = QFrame()
        self.confirm.setFrameShape(getattr(QFrame, "StyledPanel", None) or QFrame.Shape.StyledPanel)
        cl = QHBoxLayout(self.confirm)
        cl.addWidget(QLabel("¿Ejecutar el plan?"), 1)
        b_ok = QPushButton("Ejecutar")
        b_ok.clicked.connect(self._confirm_plan)
        b_no = QPushButton("Cancelar")
        b_no.clicked.connect(self._reject_plan)
        cl.addWidget(b_ok)
        cl.addWidget(b_no)
        self.confirm.hide()
        lay.addWidget(self.confirm)

        bottom = QHBoxLayout()
        self.input = ChatInput()
        self.input.setPlaceholderText("Escribe y pulsa Enter (Shift+Enter: nueva línea)")
        self.input.submitted.connect(self._on_send_clicked)
        self.input.setMaximumHeight(70)
        bottom.addWidget(self.input, 1)
        self.btn_send = QPushButton("Enviar")
        self.btn_send.clicked.connect(self._on_send_clicked)
        bottom.addWidget(self.btn_send)
        lay.addLayout(bottom)

        self.setWidget(body)
        self._append_html("<i>Hola, soy Copiloto. Pídeme cosas como «pinta México de verde», "
                          "«¿qué capas hay?», «crea una capa con Tamaulipas», «mi layout tamaño carta con "
                          "guías de 2 y 6 mm» o «buffer de 500 m a escuelas». "
                          "Los cambios se muestran antes de aplicarse y puedes pedir «deshaz».</i>")

    def _append_html(self, fragment):
        self.view.append(fragment)
        bar = self.view.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _say(self, who, text, color):
        body = html.escape(text).replace("\n", "<br>")
        self._append_html('<p><b style="color:%s">%s:</b> %s</p>' % (color, who, body))

    def _note(self, text, color="#777"):
        self._append_html('<p style="color:%s; margin-left:12px">%s</p>'
                          % (color, html.escape(text).replace("\n", "<br>")))

    def _set_busy(self, busy, label=None):
        self.btn_send.setText("Detener" if busy else "Enviar")
        if busy:
            self.status.setText(label or "Pensando…")
        else:
            self.refresh_status()

    @property
    def busy(self):
        return self._worker is not None or self._pending is not None

    # ------------------------------------------------------------ acciones
    def refresh_status(self):
        ok, msg = self.provider.status()
        self.status.setText(("● " if ok else "○ ") + msg)
        self.status.setStyleSheet("color: %s" % ("#2e7d32" if ok else "#c62828"))

    def reload_provider(self):
        try:
            self.provider.shutdown()
        except Exception:  # noqa: BLE001
            pass
        self.provider = settings.make_provider()
        self.refresh_status()

    def new_conversation(self):
        self._generation += 1
        self._worker = None
        self._pending = None
        self.confirm.hide()
        self.agent.reset()
        self._turn_steps = []
        self.view.clear()
        self._set_busy(False)
        self._note("Nueva conversación.")

    def _on_send_clicked(self):
        if self._worker is not None:  # botón "Detener"
            self._generation += 1
            self._worker = None
            self._note("Detenido.")
            self._set_busy(False)
            return
        if self._pending is not None:
            self._note("Primero confirma o cancela el plan pendiente.", "#c62828")
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        self.input.clear()
        self._say("Tú", text, "#1565c0")
        ok, msg = self.provider.status()
        if not ok:
            self._note("No puedo responder: %s Pulsa «Modelo…» para configurarlo." % msg, "#c62828")
            return
        self.agent.start_turn(text)
        self._turn_steps = []
        self._ask_model()

    # --------------------------------------------------------- ciclo modelo
    def _ask_model(self):
        try:
            context = self.tools.project_context()
        except Exception as exc:  # noqa: BLE001
            context = "(no se pudo leer el proyecto: %s)" % exc
        examples = ""
        if settings.learning_enabled():
            from ..core.memory import format_examples
            examples = format_examples(self.memory.similar(self.agent.current_request()))
        self._last_context = context
        messages = self.agent.build_request(context, examples)
        self._generation += 1
        worker = ModelWorker(self._generation, self.provider, messages, RESPONSE_SCHEMA, self)
        worker.done.connect(self._on_model_output)
        worker.failed.connect(self._on_model_failed)
        worker.finished.connect(worker.deleteLater)
        self._worker = worker
        from ..providers.llamacpp import SERVER, LlamaCppProvider
        cold = isinstance(getattr(self.provider, "model", None), LlamaCppProvider) and not SERVER.running()
        self._set_busy(True, "Pensando… (la primera vez se carga el modelo; puede tardar)" if cold else "Pensando…")
        worker.start()

    def _on_model_failed(self, generation, error):
        if generation != self._generation:
            return
        self._worker = None
        self._set_busy(False)
        _log("Error del modelo: %s" % error, Qgis.Warning)
        self._note("Error del modelo: %s" % error, "#c62828")

    def _on_model_output(self, generation, text):
        if generation != self._generation:
            return  # respuesta de una petición detenida
        self._worker = None
        _log("Modelo → %s" % text)
        decision = self.agent.on_model_output(text)
        route = getattr(self.provider, "last_route", None)
        if decision.kind == RETRY:
            kind = "plan_rechazado" if self.agent.messages[-1]["content"].startswith("PLAN RECHAZADO") \
                else "respuesta_invalida"
            self._log_failure(kind, detail={"problema": decision.message, "salida": text[:2000], "ruta": route})
            _log("Respuesta mal formada, reintentando: %s" % decision.message, Qgis.Warning)
            self._ask_model()
        elif decision.kind in (ASK, ANSWER):
            self._set_busy(False)
            self._say("Copiloto", decision.message, "#2e7d32")
            if decision.kind == ANSWER:
                self._remember_turn()
                from ..core.feedback import says_cannot
                if says_cannot(decision.message):
                    self._log_failure("no_puede", detail={"respuesta": decision.message, "ruta": route})
        elif decision.kind == ERROR:
            self._log_failure("respuesta_invalida", detail={"problema": decision.message, "salida": text[:2000],
                                                            "ruta": route})
            self._set_busy(False)
            self._note(decision.message, "#c62828")
        elif decision.kind == AUTO:
            if decision.message:
                self._note(decision.message)
            self._run_steps(decision.steps)
        elif decision.kind == CONFIRM:
            self._show_plan(decision)

    # ------------------------------------------------------------- plan
    def _describe_step(self, step):
        risk = _RISK_LABEL.get(self.tools.registry.risk_of(step.tool), "?")
        args = json.dumps(step.args, ensure_ascii=False)
        return "• %s %s  [%s]" % (step.tool, args, risk)

    def _show_plan(self, decision):
        self._pending = decision.steps
        parts = ['<p><b style="color:#2e7d32">Copiloto:</b> %s</p>' % html.escape(
            decision.message or "Plan propuesto:")]
        for s in decision.steps:
            if s.tool == "run_pyqgis":
                parts.append('<p style="margin-left:12px"><b style="color:#c62828">⚠ Código PyQGIS</b> — %s<br>'
                             'Revísalo antes de ejecutarlo; no se puede deshacer automáticamente.</p>'
                             '<pre style="background:#f4f4f4; color:#222; margin-left:12px">%s</pre>'
                             % (html.escape(str(s.args.get("explanation", ""))),
                                html.escape(str(s.args.get("code", "")))))
            else:
                parts.append('<p style="margin-left:12px">%s</p>' % html.escape(self._describe_step(s)))
        self._append_html("".join(parts))
        self.confirm.show()
        self.status.setText("Esperando confirmación…")

    def _confirm_plan(self):
        steps, self._pending = self._pending, None
        self.confirm.hide()
        if steps:
            self._run_steps(steps)

    def _remember_turn(self):
        """Guarda la petición si se ejecutó al menos una acción y nada falló."""
        steps, self._turn_steps = self._turn_steps, []
        if not settings.learning_enabled() or not steps or any(s.get("failed") for s in steps):
            return
        if all(self.tools.registry.risk_of(s["tool"]) == "read" for s in steps):
            return
        try:
            self.memory.add(self.agent.current_request(), steps)
        except OSError as exc:
            _log("No se pudo guardar la memoria: %s" % exc, Qgis.Warning)

    def _log_failure(self, kind, detail=None, comment=None):
        try:
            self.failures.add(kind, self.agent.current_request(), messages=self.agent.messages[-14:],
                              context=self._last_context, detail=detail, comment=comment)
        except OSError as exc:
            _log("No se pudo guardar el fallo: %s" % exc, Qgis.Warning)

    def report_failure(self):
        from qgis.PyQt.QtWidgets import QInputDialog
        if not self.agent.messages:
            self._note("Todavía no hay nada que reportar en esta conversación.")
            return
        text, ok = QInputDialog.getMultiLineText(
            self, "Reportar fallo", "¿Qué esperabas que hiciera Copiloto? (opcional, ayuda mucho)")
        if not ok:
            return
        self._log_failure("reportado", comment=text.strip() or None)
        self._note("Gracias: guardé este caso para mejorar el modelo (%d en total). "
                   "Puedes exportarlos en «Modelo…»." % len(self.failures))

    def _reject_plan(self):
        if self._pending:
            self._log_failure("plan_cancelado", detail={"pasos": [s.to_dict() for s in self._pending]})
        self._turn_steps = []
        self._pending = None
        self.confirm.hide()
        self.agent.record_cancelled()
        self._note("Plan cancelado; no se cambió nada.")
        self._set_busy(False)

    def _run_steps(self, steps):
        results = []
        for step in steps:
            try:
                result = self.tools.registry.execute(step.tool, step.args)
                results.append({"tool": step.tool, "ok": True, "result": result})
                self._turn_steps.append(step.to_dict())
                msg = result.get("message") if isinstance(result, dict) else None
                self._note("✓ %s%s" % (step.tool, ": " + msg if msg else ""), "#2e7d32")
            except ToolError as exc:
                self._turn_steps.append({"tool": step.tool, "failed": True})
                self._log_failure("error_herramienta", detail={"tool": step.tool, "args": step.args,
                                                               "error": str(exc)})
                results.append({"tool": step.tool, "ok": False, "error": str(exc)})
                self._note("✗ %s: %s" % (step.tool, exc), "#c62828")
                break
            except Exception as exc:  # noqa: BLE001 - errores inesperados de QGIS
                self._turn_steps.append({"tool": step.tool, "failed": True})
                _log("Fallo en %s: %r" % (step.tool, exc), Qgis.Critical)
                results.append({"tool": step.tool, "ok": False, "error": "Error interno: %s" % exc})
                self._note("✗ %s: error interno (%s)" % (step.tool, exc), "#c62828")
                break
        self.agent.record_results(results)
        self._ask_model()
