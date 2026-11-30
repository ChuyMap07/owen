"""Autoexamen: el modelo responde una batería de tareas de todas las categorías SIN ejecutar nada.

Cada caso trae el prompt completo (proyecto ficticio) y la respuesta correcta; se compara con
la misma métrica que el entrenamiento. Los fallos se guardan para convertirlos en lecciones.
"""

import json
import time

from .schema import RESPONSE_SCHEMA
from .scoring import score, summarize


def load_cases(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def run(chat, cases, progress=None, should_cancel=None):
    """chat(messages, schema) -> texto. Devuelve (resumen, fallos)."""
    results, failures = [], []
    start = time.time()
    for i, case in enumerate(cases, 1):
        if should_cancel and should_cancel():
            break
        prompt, gold = case["messages"][:-1], case["messages"][-1]["content"]
        try:
            pred = chat(prompt, RESPONSE_SCHEMA)
        except Exception as exc:  # noqa: BLE001
            pred = "ERROR: %s" % exc
        sc = score(gold, pred)
        template = case.get("meta", {}).get("template", "?")
        results.append((template, sc))
        if not sc["args"]:
            request = next((m["content"] for m in reversed(prompt) if m["role"] == "user"
                            and not m["content"].startswith("RESULTADOS")), "")
            failures.append({"template": template, "request": request, "expected": gold, "got": pred,
                             "messages": prompt[1:], "context": None})
        if progress:
            progress(i, len(cases), (time.time() - start) / i)
    return summarize(results), failures
