"""Memoria local de peticiones resueltas («aprende con el uso», sin reentrenar).

Cada vez que un plan se ejecuta con éxito, se guarda (petición → pasos). Ante una
petición parecida, los ejemplos más similares se añaden al prompt para guiar al modelo.
El archivo JSONL resultante sirve también como conjunto de datos para afinar
(fine-tuning) futuros modelos especializados en QGIS. Nada sale del equipo.
"""

import hashlib
import json
import tempfile
import os
import re
import time

from .text import normalize

_STOP = set("a al con de del el en la las lo los me mi o para por que se su un una y quiero puedes "
            "favor porfa hazme haz dame".split())
_WORD = re.compile(r"[a-z0-9]+")


def _tokens(text):
    return {w for w in _WORD.findall(normalize(text)) if w not in _STOP and len(w) > 1}


_FOLLOW_UP = re.compile(r"^(?:si|no|ok|okay|va|vale|dale|hazlo|adelante|continua|continuar|sigue|seguir|"
                        r"puedes continuar|puedes seguir|otra vez|de nuevo|repite|lo mismo|eso|asi|claro|gracias)\b")


def worth_remembering(request):
    """¿La petición se entiende por sí sola? Las respuestas de seguimiento no sirven como ejemplo."""
    text = re.sub(r"[^a-z0-9 ]", " ", normalize(request)).strip()
    return len(_tokens(text)) >= 2 and not (_FOLLOW_UP.match(text) and len(text.split()) <= 3)


def project_key(filename):
    """Únicamente proyectos locales guardados. Una URI de almacenamiento puede incluir credenciales."""
    if not filename or not os.path.isabs(filename) or not filename.lower().endswith((".qgz", ".qgs")):
        return None
    try:
        if not os.path.isfile(filename):
            return None
        path = os.path.normcase(os.path.realpath(filename))
        return hashlib.sha256(os.fsencode(path)).hexdigest()
    except (OSError, ValueError):
        return None


def _valid(item):
    return (isinstance(item, dict) and isinstance(item.get("request"), str)
            and isinstance(item.get("steps"), list) and bool(item["steps"])
            and all(isinstance(s, dict) and isinstance(s.get("tool"), str)
                    and isinstance(s.get("args", {}), dict) for s in item["steps"]))


class ExampleMemory:
    def __init__(self, path, max_items=500):
        self.path = path
        self.max_items = max_items
        self._items = None

    def _load(self):
        if self._items is None:
            self._items = []
            if self.path and os.path.exists(self.path):
                with open(self.path, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        try:
                            item = json.loads(line)
                            if _valid(item):
                                self._items.append(item)
                        except ValueError:
                            continue
        return self._items

    def __len__(self):
        return len(self._load())

    def add(self, request, steps):
        if not request or not steps:
            return
        items = self._load()
        key = normalize(request)
        items[:] = [i for i in items if normalize(i["request"]) != key]
        items.append({"request": request, "steps": steps, "ts": int(time.time())})
        del items[:-self.max_items]
        self._save(items)

    def _save(self, items):
        if not self.path:
            return
        folder = os.path.dirname(self.path) or "."
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                for item in items:
                    fh.write(json.dumps(item, ensure_ascii=False) + "\n")
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)

    def remove(self, request):
        """Olvida la petición (p. ej. el usuario la deshizo o la marcó con 👎). Devuelve True si existía."""
        items = self._load()
        key = normalize(request)
        kept = [i for i in items if normalize(i["request"]) != key]
        if len(kept) == len(items):
            return False
        items[:] = kept
        self._save(items)
        return True

    def similar(self, request, k=3, min_score=0.25):
        query = _tokens(request)
        if not query:
            return []
        scored = []
        for item in self._load():
            toks = _tokens(item["request"])
            if not toks or not worth_remembering(item["request"]):
                continue
            if any(s.get("tool") == "undo_last_change" for s in item.get("steps") or []):
                continue
            score = len(query & toks) / float(len(query | toks))
            if score >= min_score:
                scored.append((score, item))
        scored.sort(key=lambda x: -x[0])
        return [item for _s, item in scored[:k]]

    def clear(self):
        self._items = []
        if self.path and os.path.exists(self.path):
            os.remove(self.path)


def format_examples(items):
    if not items:
        return ""
    lines = []
    for item in items:
        lines.append("Petición: %s\nPasos que funcionaron: %s"
                     % (item["request"], json.dumps(item["steps"], ensure_ascii=False)))
    return "\n\n".join(lines)


class ProjectMemory(ExampleMemory):
    """El panel de configuración y el chat comparten la misma caché. path=None es volátil."""
    def __init__(self, folder, key, allowed):
        self.key = key
        self.allowed = allowed
        self.note = ""
        super().__init__(os.path.join(folder, "proyectos", key + ".jsonl") if key else None)

    def _allowed(self, request, steps):
        return (all(s.get("tool") not in ("run_pyqgis", "run_sql", "run_postgis_sql", "preview_db_sql",
                                         "create_query_layer", "remember_note", "forget_note")
                    for s in steps) and self.allowed([request, steps]))

    def add(self, request, steps):
        if request and steps and self._allowed(request, steps):
            super().add(request, steps)

    def _load(self):
        if self._items is None:
            try:
                self._items = [i for i in super()._load() if self._allowed(i["request"], i["steps"])]
            except OSError:
                self._items = []
        return self._items
