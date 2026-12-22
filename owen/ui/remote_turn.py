"""Un turno del chat iniciado desde Telegram. Sólo se usa en el hilo de QGIS."""
from ..core import modes, remote
from ..core.agent import ANSWER, ASK, AUTO, CONFIRM, RETRY
from ..core.i18n import tr

FAIL = "No pude completar la petición. Revisa el chat en QGIS."
STOP = "Petición remota cancelada. Los pasos que ya terminaron se conservan."
BAD_CODE = "No hay una propuesta vigente con ese código."


def occupied(dock):
    from qgis.PyQt.QtWidgets import QApplication
    return (dock.busy or dock.attachments or dock.input.toPlainText() or dock._recorder is not None
            or dock._checkpoint is not None or dock.mode != modes.ACCIONES or dock.layout_target is not None
            or getattr(dock, "_voice_worker", None) or QApplication.activeModalWidget() is not None)


class RemoteTurn:
    def __init__(self, dialog):
        self.dialog, self.dock, self.session = dialog, dialog.dock, dialog.session
        self.proposal = None
        self.cancelled = False
        self.deadline = self.session.clock()+180

    def current(self):
        s = self.session
        return (self.dock._remote_turn is self and s is self.dialog.session and not s.closed and s.owner
                and s.clock() < s.remote_until and not self.cancelled and self.dock.mode == modes.ACCIONES)

    def reply(self, text):
        if self.session is self.dialog.session and self.session.owner:
            self.dialog.reply(text)

    def finish(self, text, record=True, phone=None):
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
        self.reply(phone if phone is not None else text)

    def cancel(self):
        if self.dock._remote_turn is not self or self.cancelled:
            return
        self.cancelled = True
        if self.dock._exec is not None:
            from ..tools import background
            background.cancel_current()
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

    def decision(self, decision):
        if not self.current():
            self.cancel()
            return
        if decision.kind in (ASK, ANSWER):
            self.finish(decision.message, record=False,
                        phone=remote.answer(decision.message, self.session.share_answers))
        elif decision.kind == RETRY:
            self.dock._ask_model()
        elif decision.kind in (AUTO, CONFIRM):
            try:
                self.proposal = remote.Proposal(self.dock.tools, decision.steps, self.session)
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
                self.deadline = self.session.clock()+180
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
                    and action.step is step and action.valid(self.dock.tools))
        except Exception:
            return False

    def complete(self, ex, stopped):
        if stopped or self.cancelled:
            self.finish(tr(STOP))
        elif ex.get("stale"):
            self.finish(tr(remote.STALE))
        elif ex.get("warning") or any(not r["ok"] for r in ex["results"]):
            self.finish(tr(FAIL))
        else:
            try:
                text = "\n".join(remote.summary(r["tool"], r["result"]) for r in ex["results"])
            except Exception:
                text = tr("Revisa los resultados en QGIS.")
            self.finish(text[:3000])
