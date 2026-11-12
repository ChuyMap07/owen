"""Panel de chat y orquestación del ciclo modelo → validación → confirmación → ejecución."""

import json

from qgis.core import Qgis, QgsMessageLog
from qgis.PyQt.QtCore import Qt, QTimer, pyqtSignal
from qgis.PyQt.QtWidgets import (
    QDockWidget,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..core import settings
from ..core.agent import ANSWER, ASK, AUTO, CONFIRM, ERROR, RETRY, Agent
from ..core.schema import RESPONSE_SCHEMA
from ..tools.registry import ToolError
from .workers import ModelWorker

LOG_TAG = "Owen"
_RISK_LABEL = {"read": "lectura", "view": "vista", "edit": "modifica", "code": "CÓDIGO"}


def _level(name):
    """Qgis.Info (QGIS 3) o Qgis.MessageLevel.Info (QGIS 4)."""
    group = getattr(Qgis, "MessageLevel", None)
    value = getattr(group, name, None) if group is not None else None
    return value if value is not None else getattr(Qgis, name)


def _log(msg, level=None):
    QgsMessageLog.logMessage(msg, LOG_TAG, _level(level or "Info"))


def _key(name):
    value = getattr(Qt, name, None)
    return value if value is not None else getattr(Qt.Key, name)


def _shift():
    value = getattr(Qt, "ShiftModifier", None)
    return value if value is not None else Qt.KeyboardModifier.ShiftModifier


class _Visible:
    """Compatibilidad: dock.confirm.isVisible() indica si hay un plan pendiente."""

    def __init__(self, value):
        self._value = value

    def isVisible(self):  # noqa: N802
        return self._value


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
    def __init__(self, iface, tools, open_settings, parent=None, layout=None):
        super().__init__("Owen", parent)
        self.layout_target = layout  # QgsPrintLayout si el panel vive en un diseñador
        self.setObjectName("CopilotoChatDock")
        self.iface = iface
        self.tools = tools
        self.open_settings = open_settings
        reg = tools.registry
        from ..core.router import tools_text
        self.agent = Agent(reg.names(), reg.risk_of,
                           lambda request, context=None: tools_text(reg, request, settings.code_enabled(),
                                                                    context))
        self.provider = settings.make_provider()
        self.memory = settings.memory()
        self.failures = settings.failures()
        self._last_context = None
        self._turn_steps = []
        self._generation = 0
        self._worker = None
        self._pending = None
        self._exec = None  # plan en ejecución: {"steps", "i", "results", "label"}
        self._plan_card = None
        self._t0 = None
        self._build_ui()
        from qgis.core import QgsProject
        from .chat_view import set_layer_name_resolver

        def _layer_name(ref):
            lyr = QgsProject.instance().mapLayer(ref)
            return lyr.name() if lyr is not None else None

        set_layer_name_resolver(_layer_name)
        self.refresh_status()

    # ------------------------------------------------------------------ UI
    def _icon_button(self, text, tip, slot):
        b = QToolButton()
        b.setObjectName("iconBtn")
        b.setText(text)
        b.setToolTip(tip)
        b.setAutoRaise(True)
        b.clicked.connect(slot)
        return b

    def _build_ui(self):
        from .chat_view import STYLE, ChatView
        body = QWidget()
        body.setObjectName("copilotoBody")
        body.setStyleSheet(STYLE)
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 0, 8)
        lay.setSpacing(0)

        # Encabezado propio (sustituye la barra de título del panel).
        header = QWidget()
        header.setObjectName("copilotoBody")
        header.setStyleSheet(STYLE)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(10, 6, 6, 6)
        import os
        from qgis.PyQt.QtGui import QIcon
        logo = QLabel()
        logo.setPixmap(QIcon(os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "owen.svg"))
                       .pixmap(22, 22))
        hl.addWidget(logo)
        title = QLabel("<b>Owen</b>" + ("  <span style='color:#6b7280'>· Layout</span>"
                                            if self.layout_target is not None else ""))
        title.setStyleSheet("font-size: 14px;")
        self.status_dot = QLabel("●")
        hl.addWidget(self.status_dot)
        hl.addWidget(title)
        hl.addStretch(1)
        hl.addWidget(self._icon_button("✎", "Nueva conversación", self.new_conversation))
        hl.addWidget(self._icon_button("⚙", "Modelo y configuración", self.open_settings))
        hl.addWidget(self._icon_button("✕", "Ocultar Owen", self.hide))
        self.setTitleBarWidget(header)

        self.chat = ChatView(suggestions=ChatView.LAYOUT_SUGGESTIONS if self.layout_target is not None else None)
        self.chat.suggestion.connect(self._send_text)
        self.chat.feedback.connect(self._on_feedback)
        lay.addWidget(self.chat, 1)

        box = QFrame()
        box.setObjectName("inputBox")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(10, 6, 6, 6)
        bl.setSpacing(2)
        self.input = ChatInput()
        self.input.setObjectName("chatInput")
        self.input.setPlaceholderText("Pide algo para este layout…" if self.layout_target is not None
                                      else "Pide una tarea en QGIS…")
        self.input.submitted.connect(self._on_send_clicked)
        self.input.setMaximumHeight(80)
        self.input.setMinimumHeight(40)
        bl.addWidget(self.input)
        row = QHBoxLayout()
        self.model_chip = QToolButton()
        self.model_chip.setObjectName("chipBtn")
        self.model_chip.setToolTip("Modelo en uso (clic para configurar)")
        self.model_chip.clicked.connect(self.open_settings)
        row.addWidget(self.model_chip)
        row.addStretch(1)
        self.btn_send = QToolButton()
        self.btn_send.setObjectName("sendBtn")
        self.btn_send.setText("↑")
        self.btn_send.setToolTip("Enviar (Enter)")
        self.btn_send.clicked.connect(self._on_send_clicked)
        row.addWidget(self.btn_send)
        bl.addLayout(row)
        outer = QHBoxLayout()
        outer.setContentsMargins(10, 4, 10, 0)
        outer.addWidget(box)
        lay.addLayout(outer)
        self.setWidget(body)

    # Compatibilidad con código/pruebas anteriores.
    @property
    def confirm(self):
        return _Visible(self._pending is not None)

    def _say(self, who, text, color=None):
        self.chat.add_assistant(text) if who != "Tú" else self.chat.add_user(text)

    def _note(self, text, color=None):
        self.chat.add_note(text, error=(color == "#c62828"))

    def _set_busy(self, busy, label=None):
        self.btn_send.setText("■" if busy else "↑")
        self.btn_send.setToolTip("Detener" if busy else "Enviar (Enter)")
        if busy:
            self.chat.start_thinking(label or "Pensando")
        else:
            self.chat.stop_thinking()
            self.refresh_status()

    @property
    def busy(self):
        return self._worker is not None or self._pending is not None or self._exec is not None

    # ------------------------------------------------------------ acciones
    def refresh_status(self):
        ok, msg = self.provider.status()
        self.status_dot.setStyleSheet("color: %s;" % ("#2e7d32" if ok else "#c62828"))
        self.status_dot.setToolTip(msg)
        model = getattr(self.provider, "model", None)
        if not ok:
            chip = "Configurar modelo"
        elif model is None or not self.provider.model_ready():
            chip = "Sólo reglas"
        else:
            chip = getattr(model, "label", "Modelo local").split(" — ")[0].split(" (")[0]
        if len(chip) > 30:
            chip = chip[:29] + "…"
        self.model_chip.setText("◆ " + chip)
        self.model_chip.setToolTip(msg)

    def reload_provider(self):
        try:
            self.provider.shutdown()
        except Exception:  # noqa: BLE001
            pass
        self.provider = settings.make_provider()
        self.refresh_status()

    def new_conversation(self):
        if self._exec is not None:
            from ..tools import background
            background.cancel_current()
            self._exec = None
        self._generation += 1
        self._worker = None
        self._pending = None
        self._plan_card = None
        self.agent.reset()
        self._turn_steps = []
        self.chat.clear()
        self.chat.show_welcome()
        self._set_busy(False)

    def _send_text(self, text):
        self.input.setPlainText(text)
        self._on_send_clicked()

    def _on_feedback(self, good):
        if good:
            self._note("¡Gracias! Lo tendré en cuenta.")
        else:
            self.report_failure()

    def _on_send_clicked(self):
        if self.stop():  # botón «Detener»
            return
        if self._pending is not None:
            self._note("Primero confirma o cancela el plan pendiente.", "#c62828")
            return
        text = self.input.toPlainText().strip()
        if not text:
            return
        self.input.clear()
        self.chat.add_user(text)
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
        if self.layout_target is not None:
            try:
                from ..tools.layout_tools import designer_context_for
                try:
                    context += "\n" + designer_context_for(self.layout_target)
                except (ValueError, TypeError, AttributeError) as exc:  # nunca dejar el chat sin responder
                    _log("Contexto del diseñador incompleto: %s" % exc, "Warning")
                    from ..core.designer import designer_context
                    context += "\n" + designer_context(self.layout_target.name())
            except RuntimeError:  # el layout se borró
                self.layout_target = None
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
        import time
        self._t0 = time.time()
        self._set_busy(True, "Cargando el modelo (sólo la primera vez)" if cold else "Pensando")
        worker.start()

    def _on_model_failed(self, generation, error):
        if generation != self._generation:
            return
        self._worker = None
        self._set_busy(False)
        _log("Error del modelo: %s" % error, "Warning")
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
            _log("Respuesta mal formada, reintentando: %s" % decision.message, "Warning")
            self._ask_model()
        elif decision.kind in (ASK, ANSWER):
            self._set_busy(False)
            self.chat.add_assistant(decision.message)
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
            self.chat.stop_thinking()
            self.chat.add_narration(decision.message)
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
        self.chat.stop_thinking()
        self._plan_card = self.chat.add_plan(decision.message, decision.steps)
        self.btn_send.setText("↑")
        self.btn_send.setToolTip("Primero aplica o cancela el plan")
        self._plan_card.run.connect(self._confirm_plan)
        self._plan_card.cancel.connect(self._reject_plan)

    def _confirm_plan(self):
        steps, self._pending = self._pending, None
        if self._plan_card is not None and self._plan_card.b_run.isVisible():
            self._plan_card.run.disconnect()
            self._plan_card._decide(True)
        self._plan_card = None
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
            _log("No se pudo guardar la memoria: %s" % exc, "Warning")

    def _log_failure(self, kind, detail=None, comment=None):
        try:
            self.failures.add(kind, self.agent.current_request(), messages=self.agent.messages[-14:],
                              context=self._last_context, detail=detail, comment=comment)
        except OSError as exc:
            _log("No se pudo guardar el fallo: %s" % exc, "Warning")

    def report_failure(self):
        from qgis.PyQt.QtWidgets import QInputDialog
        if not self.agent.messages:
            self._note("Todavía no hay nada que reportar en esta conversación.")
            return
        text, ok = QInputDialog.getMultiLineText(
            self, "Reportar fallo", "¿Qué esperabas que hiciera Owen? (opcional, ayuda mucho)")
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
        if self._plan_card is not None and self._plan_card.b_cancel.isVisible():
            self._plan_card.cancel.disconnect()
            self._plan_card._decide(False)
        self._plan_card = None
        self.agent.record_cancelled()
        self._set_busy(False)

    # ---------------------------------------------------------- ejecución
    # Los pasos se ejecutan de uno en uno, devolviendo el control a QGIS entre pasos (y durante los algoritmos
    # de Processing, que corren en segundo plano): la interfaz no se congela, se ve «Paso 3/10…» y el botón
    # ■ detiene el plan.
    def _run_steps(self, steps):
        from ..tools import background
        background.reset_cancel()
        self._exec = {"steps": list(steps), "i": 0, "results": [], "label": ""}
        self.btn_send.setText("■")
        self.btn_send.setToolTip("Detener")
        background.set_progress_listener(self._on_step_progress)
        QTimer.singleShot(0, self._next_step)

    def _step_label(self, i, n, step):
        from .chat_view import step_title
        title = step_title(step.tool, step.args)
        return ("Paso %d/%d: %s" % (i + 1, n, title)) if n > 1 else title

    def _on_step_progress(self, pct, _name):
        ex = self._exec
        if ex is None or not ex["label"]:
            return
        if 0 < pct < 100:
            self.chat.set_thinking_text("%s (%d%%)" % (ex["label"], pct))

    def _next_step(self):
        import time
        from ..tools import background, layout_tools
        from .chat_view import describe_args
        ex = self._exec
        if ex is None:  # nueva conversación mientras tanto
            return
        steps, i, results = ex["steps"], ex["i"], ex["results"]
        stopped = background.cancel_requested()
        if stopped or (results and not results[-1]["ok"]) or i >= len(steps):
            self._finish_steps(stopped)
            return
        step = steps[i]
        ex["label"] = self._step_label(i, len(steps), step)
        self.chat.start_thinking(ex["label"])
        layout_tools.set_preferred(self.layout_target)
        t0 = time.time()
        try:
            result = self.tools.registry.execute(step.tool, step.args)
            results.append({"tool": step.tool, "ok": True, "result": result})
            self._turn_steps.append(step.to_dict())
            msg = result.get("message") if isinstance(result, dict) else None
            detail = describe_args(step.args, 400) + ("\n" + msg if msg else "")
            self.chat.stop_thinking()
            self.chat.add_step(step.tool, detail, True, time.time() - t0)
        except ToolError as exc:
            self._turn_steps.append({"tool": step.tool, "failed": True})
            if not background.cancel_requested():
                self._log_failure("error_herramienta", detail={"tool": step.tool, "args": step.args,
                                                               "error": str(exc)})
            results.append({"tool": step.tool, "ok": False, "error": str(exc)})
            self.chat.stop_thinking()
            self.chat.add_step(step.tool, "%s\n%s" % (describe_args(step.args, 400), exc), False,
                               time.time() - t0)
        except Exception as exc:  # noqa: BLE001 - errores inesperados de QGIS
            self._turn_steps.append({"tool": step.tool, "failed": True})
            _log("Fallo en %s: %r" % (step.tool, exc), "Critical")
            results.append({"tool": step.tool, "ok": False, "error": "Error interno: %s" % exc})
            self.chat.stop_thinking()
            self.chat.add_step(step.tool, "Error interno: %s" % exc, False, time.time() - t0)
        finally:
            layout_tools.set_preferred(None)
        if self._exec is ex:
            ex["i"] += 1
            QTimer.singleShot(0, self._next_step)

    def _finish_steps(self, stopped):
        from ..tools import background
        ex, self._exec = self._exec, None
        background.set_progress_listener(None)
        done = sum(1 for r in ex["results"] if r["ok"])
        total = len(ex["steps"])
        if stopped:
            background.reset_cancel()
            self.agent.record_results(ex["results"])
            self.agent.record_stopped(done, total)
            self._turn_steps = []
            self._set_busy(False)
            self._note("Detenido: se completaron %d de %d paso(s). Lo ya hecho se puede deshacer." % (done, total))
            return
        self.agent.record_results(ex["results"])
        self._ask_model()

    def stop(self):
        """Botón ■: detiene el modelo o el plan en curso."""
        from ..tools import background
        if self._exec is not None:
            background.cancel_current()
            self.chat.set_thinking_text("Deteniendo…")
            return True
        if self._worker is not None:
            self._generation += 1
            self._worker = None
            self._note("Detenido.")
            self._set_busy(False)
            return True
        return False
