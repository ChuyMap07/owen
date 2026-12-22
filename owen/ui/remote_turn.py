"""Un turno del chat iniciado desde Telegram. Sólo se usa en el hilo de QGIS."""
from ..core import modes, remote, remote_flow, remote_full
from ..core.agent import ANSWER, ASK, AUTO, CONFIRM, ERROR, RETRY, Decision
from ..core.i18n import tr

FAIL = "No pude completar la petición. Revisa el chat en QGIS."
STOP = "Petición remota cancelada. Los pasos que ya terminaron se conservan."
BAD_CODE = "No hay una propuesta vigente con ese código."


# Tiempo para pensar y para ejecutar. El modelo local puede tardar minutos y una descarga grande, más de una hora.
THINK, RUN = 180, 180
FULL_THINK, FULL_RUN = 1800, 7200


def occupied(dock, full=False):
    from qgis.PyQt.QtWidgets import QApplication
    if full:    # con control completo se guarda el borrador y se vuelve al modo Acciones
        return (dock.busy or dock.attachments or dock._recorder is not None or dock.layout_target is not None
                or getattr(dock, "_voice_worker", None) or QApplication.activeModalWidget() is not None)
    return (dock.busy or dock.attachments or dock.input.toPlainText() or dock._recorder is not None
            or dock._checkpoint is not None or dock.mode != modes.ACCIONES or dock.layout_target is not None
            or getattr(dock, "_voice_worker", None) or QApplication.activeModalWidget() is not None)


class RemoteTurn:
    def __init__(self, dialog):
        self.dialog, self.dock, self.session = dialog, dialog.dock, dialog.session
        self.proposal = None
        self.cancelled = False
        self.full = self.session.full
        self.deadline = self.session.clock()+(FULL_THINK if self.full else THINK)
        self.results = []           # de todas las vueltas de este turno
        self.layouts = {l.name() for l in self.dock.tools.project.layoutManager().printLayouts()} if self.full else set()

    def current(self):
        s = self.session
        return (self.dock._remote_turn is self and s is self.dialog.session and not s.closed and s.owner
                and s.clock() < s.remote_until and not self.cancelled and self.dock.mode == modes.ACCIONES)

    def reply(self, text):
        if self.session is self.dialog.session and self.session.owner:
            self.dialog.reply(text)

    def finish(self, text, record=True, phone=None, keyboard=None):
        dock = self.dock
        if dock._remote_turn is not self:
            return
        dock._remote_turn = None
        if self.proposal:
            self.proposal.release()
        self.proposal = None
        dock._turn_steps, dock._turn_created = [], []
        dock._set_busy(False)
        if record:
            dock.agent.record_answer(text)
        dock.chat.add_assistant(text)
        answer = phone if phone is not None else text
        if keyboard and self.session is self.dialog.session and self.session.owner:
            self.dialog.reply(answer, keyboard)
        else:
            self.reply(answer)
        if self.full and self.results:
            self.dialog.deliver(self.results, self.layouts)

    def cancel(self):
        if self.dock._remote_turn is not self or self.cancelled:
            return
        self.cancelled = True
        if self.dock._exec is not None:
            from ..tools import background
            background.cancel_current()
            if self.proposal:
                self.proposal.release()
            return
        if self.dock._worker is not None:
            self.dock._generation += 1
            self.dock._worker = None
        self.finish(tr(STOP))

    def tick(self):
        if not self.current() or self.session.clock() >= self.deadline:
            self.cancel()
        elif self.proposal and self.proposal.code and self.session.clock() >= self.proposal.until:
            self.finish(tr(remote.STALE))

    def start_flow(self, text):
        from qgis.PyQt.QtCore import QTimer
        if self.full:       # Owen ya sabe encadenar pasos y la aprobación cubre el plan entero
            return False
        parts = remote_flow.parts(text)
        if len(parts) < 2:
            return False
        self.dock._configure_turn()
        self.dock._set_busy(True)
        QTimer.singleShot(0, lambda: self.plan(text, parts))
        return True

    def plan(self, text, parts):
        from ..core import plan_review
        if not self.current():
            self.cancel()
            return
        if len(parts) > remote_flow.LIMIT:
            self.finish(tr("Divide tu petición en grupos de hasta seis pasos."))
            return
        steps = []
        for number, part in enumerate(parts, 1):
            try:
                steps.append(remote_flow.parse(part))
            except ValueError:
                self.finish(tr("No reconocí el paso %d. Reformula la secuencia completa. No ejecuté ningún paso.") % number)
                return
        try:
            steps, _ = plan_review.review(text, steps, self.dock.tools, self.dock._available)
        except Exception:
            self.finish(tr(remote.DENIED))
            return
        self.decision(Decision(CONFIRM, steps=steps), sequence=True)

    def decision(self, decision, sequence=False):
        if not self.current():
            self.cancel()
            return
        if self.full:
            self.decide_full(decision)
        elif decision.kind in (ASK, ANSWER):
            self.finish(decision.message, record=False,
                        phone=remote.answer(decision.message, self.session.share_answers))
        elif decision.kind == RETRY:
            self.dock._ask_model()
        elif decision.kind in (AUTO, CONFIRM):
            try:
                self.proposal = remote.Proposal(self.dock.tools, decision.steps, self.session, sequence)
            except Exception:  # También rechazar capas eliminadas o parámetros inesperados, sin exponer detalles.
                self.finish(tr(remote.DENIED))
                return
            if self.proposal.code:
                self.deadline = self.proposal.until+180
                self.dock.chat.stop_thinking()
                self.dock.chat.add_assistant(tr("Esperando confirmación en Telegram.")+"\n"+
                                             "\n".join(a.preview for a in self.proposal.actions))
                self.dialog.reply(self.proposal.prompt(), self.proposal.keyboard())
            else:
                self.execute()
        else:
            self.finish(tr(FAIL))

    def decide_full(self, decision):
        if decision.kind == RETRY:
            self.dock._ask_model()
        elif decision.kind in (ASK, ANSWER, ERROR):
            self.finish(decision.message, record=False, phone=remote_full.clean(decision.message) or tr(FAIL),
                        keyboard=self.dialog.after_buttons(self.results) if decision.kind != ASK else None)
        elif decision.kind in (AUTO, CONFIRM):
            from .chat_view import describe_args, step_title

            def title(step):
                detail = describe_args(self.named(step.args), 220)
                return step_title(step.tool, step.args)+(" · "+detail if detail else "")
            try:
                self.proposal = remote_full.FullProposal(self.dock.tools, decision.steps, self.session, title)
            except remote_full.DeskOnly as exc:
                self.finish(tr(remote_full.DENIED) % step_title(exc.tool))
                return
            except Exception:
                self.finish(tr(FAIL))
                return
            if not self.proposal.code:
                self.execute()
                return
            self.deadline = self.proposal.until+60
            self.dock.chat.stop_thinking()
            self.dock.chat.add_assistant(tr("Esperando confirmación en Telegram.")+"\n"+
                                         "\n".join(a.preview for a in self.proposal.actions))
            self.dialog.reply(self.proposal.prompt(), self.proposal.keyboard())
        else:
            self.finish(tr(FAIL))

    def named(self, args):
        """Los identificadores internos de las capas, por su nombre."""
        def one(v):
            layer = self.dock.tools.project.mapLayer(v) if isinstance(v, str) else None
            return layer.name() if layer else v
        return {k: [one(x) for x in v] if isinstance(v, list) else one(v) for k, v in args.items()}

    def answer(self, text):
        """Contestar el plan escribiendo «sí» o «no». Devuelve False si es otra petición."""
        choice = remote_full.reply_to_plan(text) if self.proposal and self.proposal.code else None
        if choice:
            self.button("ow:"+choice+":"+self.proposal.button_id)
        return bool(choice)

    def approve(self, message):
        if (not self.current() or self.dock._exec is not None or not self.proposal
                or not self.proposal.authorize(message)):
            self.reply(tr(BAD_CODE))
            return
        self.execute()

    def button(self, data):
        if not self.current() or self.dock._exec is not None or not self.proposal:
            self.reply(tr(BAD_CODE))
            return
        choice = self.proposal.button(data)
        if choice == "ok":
            self.execute()
        elif choice == "cancel":
            self.cancel()
        elif choice == "edit":
            self.finish(tr("Descarté la propuesta. Escribe la petición completa con los cambios y te mostraré el nuevo plan."))
        else:
            self.reply(tr(BAD_CODE))

    def execute(self):
        try:
            if self.current() and not self.proposal.code and self.proposal.valid(self.dock.tools):
                self.deadline = self.session.clock()+(FULL_RUN if self.full else RUN)
                self.dock._run_steps([a.step for a in self.proposal.actions])
                return
        except Exception:
            pass
        self.finish(tr(remote.STALE))

    def allowed(self, index, step):
        try:
            action = self.proposal.actions[index]
            return (self.current() and not self.proposal.code and not self.proposal.changed
                    and self.session.clock() < self.deadline
                    and not action.pending and action.step is step and action.valid(self.dock.tools))
        except Exception:
            return False

    def complete(self, ex, stopped):
        self.results += ex["results"]
        if self.full:
            self.complete_full(ex, stopped)
            return
        done = sum(r["ok"] for r in ex["results"])
        progress = (tr("Pasos ejecutados · %d/%d") % (done, len(ex["steps"]))+"\n"
                    if len(ex["steps"]) > 1 else "")
        if stopped or self.cancelled:
            self.finish(progress+tr(STOP))
        elif ex.get("stale"):
            self.finish(progress+tr(remote.STALE))
        elif ex.get("warning") or any(not r["ok"] for r in ex["results"]):
            self.finish(progress+tr(FAIL))
        else:
            try:
                text = "\n".join(remote.summary(r["tool"], r["result"]) for r in ex["results"])
            except Exception:
                text = tr("Revisa los resultados en QGIS.")
            self.finish(progress+text[:3000])

    def failed(self):
        """El modelo no respondió. Si ya se había hecho algo, se cuenta con lo que dijeron las herramientas."""
        texts = [str(r["result"].get("message") or "") for r in self.results
                 if r["ok"] and isinstance(r.get("result"), dict)]
        text = "\n".join(t for t in texts if t)
        if self.full and text:
            self.finish(text, phone=remote_full.clean(text), keyboard=self.dialog.after_buttons(self.results))
        else:
            self.finish(tr(FAIL))

    def complete_full(self, ex, stopped):
        done, total = sum(r["ok"] for r in ex["results"]), len(ex["steps"])
        progress = tr("Pasos ejecutados · %d/%d") % (done, total)+"\n" if total > 1 else ""
        if stopped or self.cancelled:
            self.finish(progress+tr(STOP))
        elif ex.get("stale"):
            self.finish(progress+tr(remote.STALE))
        elif not ex["results"][-1]["ok"] or ex.get("warning"):
            last = ex["results"][-1]
            detail = str(ex.get("warning") or last.get("error") or tr(FAIL))
            self.finish(progress+detail, phone=remote_full.clean(progress+detail),
                        keyboard=self.dialog.after_buttons(self.results))
        else:       # igual que en el escritorio: Owen resume lo hecho o propone el paso que falta
            if self.proposal:
                self.proposal.release()
            self.proposal = None
            self.deadline = self.session.clock()+FULL_THINK
            self.dock._ask_model()
