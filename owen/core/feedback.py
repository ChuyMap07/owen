"""Registro local de fallos («lo que el asistente no pudo hacer») para crear nuevas lecciones.

Cada caso guarda la petición, la conversación del turno, el contexto del proyecto y qué
falló. Nada sale del equipo: el usuario exporta el archivo cuando quiere compartirlo.
"""

import json
import os
import re
import time

from .text import normalize

KINDS = {
    "error_herramienta": "Una herramienta falló",
    "respuesta_invalida": "El modelo no produjo un plan válido",
    "plan_rechazado": "El plan contradecía la petición",
    "plan_cancelado": "El usuario canceló el plan",
    "no_puede": "El asistente dijo que no podía",
    "reportado": "El usuario lo marcó como fallo",
    "autoexamen": "Falló en el autoexamen",
}

_CANT = re.compile(r"\b(no puedo|no es posible|no se puede|no tengo (?:una )?herramienta|no hay (?:una )?herramienta|"
                   r"no pude|queda fuera|no esta disponible|no encontre la forma)\b")


def says_cannot(text):
    return bool(_CANT.search(normalize(text or "")))


class FailureLog:
    def __init__(self, path, max_items=2000):
        self.path = path
        self.max_items = max_items

    def add(self, kind, request, messages=None, context=None, detail=None, comment=None, **extra):
        entry = {"ts": int(time.time()), "kind": kind, "request": request or "",
                 "detail": detail, "comment": comment, "context": context,
                 "messages": [m for m in (messages or []) if m.get("role") != "system"]}
        entry.update(extra)
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        self._trim()
        return entry

    def _trim(self):
        items = self.items()
        if len(items) > self.max_items:
            self._write(items[-self.max_items:])

    def _write(self, items):
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            for item in items:
                fh.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")
        os.replace(tmp, self.path)

    def items(self):
        if not os.path.exists(self.path):
            return []
        out = []
        with open(self.path, encoding="utf-8") as fh:
            for line in fh:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
        return out

    def __len__(self):
        return len(self.items())

    def summary(self):
        counts = {}
        for item in self.items():
            counts[item["kind"]] = counts.get(item["kind"], 0) + 1
        return counts

    def export(self, dest, include_context=True):
        items = self.items()
        if not include_context:
            items = [dict(i, context=None) for i in items]
        tmp = dest + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            for item in items:
                fh.write(json.dumps(item, ensure_ascii=False, default=str) + "\n")
        os.replace(tmp, dest)
        return len(items)

    def clear(self):
        if os.path.exists(self.path):
            os.remove(self.path)
