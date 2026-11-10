"""Memoria local de peticiones resueltas («aprende con el uso», sin reentrenar).

Cada vez que un plan se ejecuta con éxito, se guarda (petición → pasos). Ante una
petición parecida, los ejemplos más similares se añaden al prompt para guiar al modelo.
El archivo JSONL resultante sirve también como conjunto de datos para afinar
(fine-tuning) futuros modelos especializados en QGIS. Nada sale del equipo.
"""

import json
import os
import re
import time

from .text import normalize

_STOP = set("a al con de del el en la las lo los me mi o para por que se su un una y quiero puedes "
            "favor porfa hazme haz dame".split())
_WORD = re.compile(r"[a-z0-9]+")


def _tokens(text):
    return {w for w in _WORD.findall(normalize(text)) if w not in _STOP and len(w) > 1}


class ExampleMemory:
    def __init__(self, path, max_items=500):
        self.path = path
        self.max_items = max_items
        self._items = None

    def _load(self):
        if self._items is None:
            self._items = []
            if os.path.exists(self.path):
                with open(self.path, encoding="utf-8") as fh:
                    for line in fh:
                        try:
                            self._items.append(json.loads(line))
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
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            for item in items:
                fh.write(json.dumps(item, ensure_ascii=False) + "\n")
        os.replace(tmp, self.path)

    def similar(self, request, k=3, min_score=0.25):
        query = _tokens(request)
        if not query:
            return []
        scored = []
        for item in self._load():
            toks = _tokens(item["request"])
            if not toks:
                continue
            score = len(query & toks) / float(len(query | toks))
            if score >= min_score:
                scored.append((score, item))
        scored.sort(key=lambda x: -x[0])
        return [item for _s, item in scored[:k]]

    def clear(self):
        self._items = []
        if os.path.exists(self.path):
            os.remove(self.path)


def format_examples(items):
    if not items:
        return ""
    lines = []
    for item in items:
        lines.append("Petición: %s\nPasos que funcionaron: %s"
                     % (item["request"], json.dumps(item["steps"], ensure_ascii=False)))
    return "\n\n".join(lines)
