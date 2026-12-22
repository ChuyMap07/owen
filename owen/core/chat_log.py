"""Copia en datos de lo que se ve en el chat, para enseñarlo igual en otra pantalla (QField). Python puro.

Cada entrada lleva el número de revisión en que cambió: quien se conecta pide «lo que haya cambiado desde N» y puede
quedarse esperando a que haya algo nuevo.
"""
import secrets
import threading
import time

LIMIT = 150


class ChatLog:
    def __init__(self):
        self.cond = threading.Condition()
        self.epoch = secrets.token_hex(4)       # cambia con cada conversación
        self.rev = self.next = 0
        self.items = []
        self.state = {}
        self.state_rev = 0
        self.closed = False

    def add(self, kind, **data):
        with self.cond:
            self.rev += 1
            self.next += 1
            self.items.append(dict(data, id=self.next, rev=self.rev, kind=kind))
            del self.items[:-LIMIT]
            self.cond.notify_all()
            return self.next

    def update(self, item, **data):
        with self.cond:
            for entry in self.items:
                if entry["id"] == item:
                    self.rev += 1
                    entry.update(data, rev=self.rev)
                    self.cond.notify_all()

    def get(self, item):
        with self.cond:
            return next((dict(e) for e in self.items if e["id"] == item), None)

    def clear(self):
        with self.cond:
            self.epoch = secrets.token_hex(4)
            self.items = []
            self.rev += 1
            self.cond.notify_all()

    def set_state(self, state):
        with self.cond:
            if state != self.state:
                self.state = state
                self.rev += 1
                self.state_rev = self.rev
                self.cond.notify_all()

    def wake(self):
        with self.cond:
            self.cond.notify_all()

    def close(self):
        with self.cond:
            self.closed = True
            self.cond.notify_all()

    def changes(self, since, epoch, wait=0):
        """Lo nuevo desde `since`. Espera hasta `wait` segundos si todavía no hay nada."""
        limit = time.monotonic()+wait
        with self.cond:
            while epoch == self.epoch and since >= self.rev and not self.closed:
                left = limit-time.monotonic()
                if left <= 0:
                    break
                self.cond.wait(left)
            fresh = epoch != self.epoch or since > self.rev
            out = {"epoch": self.epoch, "rev": self.rev, "fresh": fresh,
                   "items": [_public(e) for e in self.items if fresh or e["rev"] > since]}
            if fresh or self.state_rev > since:
                out["state"] = self.state
            return out


def _public(entry):
    return {k: v for k, v in entry.items() if k != "rev" and not k.startswith("_")}
