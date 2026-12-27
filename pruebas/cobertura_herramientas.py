"""Compara la primera herramienta prevista con las firmas que recibe el modelo en la API 2.

Se usan tablas de desarrollo. No se leen preguntas ni respuestas del examen reservado.
"""
import argparse
import json
from pathlib import Path
import re
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from cobertura import B, CTX, tablas
from owen.core import router, toolset
from owen.core.agent import estimate_tokens
from owen.providers.rules import context_of
from training.specs import load_registry


def cases():
    for _, query, wanted in B:
        yield query, CTX, wanted
    suite = tablas(HERE / "prioridades_ml.py")
    for language, query, ctx, _, wanted in suite["CASES"]:
        if language == "es":
            yield query, suite["CTXS"][ctx], wanted
    suite = tablas(HERE / "lote2_usuario_ml.py")
    for query, _, wanted in suite["CASES"]:
        yield query, suite["CTX"], wanted
    for context, query, wanted, _ in tablas(HERE / "usuario_real_ml.py")["CASES"]:
        yield query, context, wanted


def selftest_cases():
    """Mismo historial de las dos últimas peticiones que en el enrutador, sin la respuesta esperada."""
    path = HERE.parent / "owen" / "resources" / "autoexamen.jsonl"
    for line in path.read_text(encoding="utf8").splitlines():
        messages = json.loads(line)["messages"]
        expected = json.loads(messages[-1]["content"])
        if expected["action"] != "tools":
            continue
        previous = [m["content"] for m in messages[:-1] if m["role"] == "user" and not m["content"].startswith(
            ("RESULTADOS", "ERROR DE FORMATO", "PLAN RECHAZADO"))]
        if previous:
            yield " ".join(previous[-2:]), context_of(messages[:-1]), expected["steps"][0]["tool"]


def measure(autoexamen=False):
    reg = load_registry()
    seen, rows = set(), []
    for query, ctx, name in (selftest_cases() if autoexamen else cases()):
        if name not in reg.names():
            continue  # hay preguntas, comodines y familias sin una herramienta de referencia
        want = toolset.general_of(name) or name
        key = (query, ctx, want)
        if not autoexamen and key in seen:
            continue
        seen.add(key)
        full = router.tools_text(reg, query, context=ctx, api=2)
        small = router.tools_text(reg, query, context=ctx, api=2, compact=True)
        # Una mención en la descripción de otra herramienta o un nombre suelto no dan su firma.
        classic = re.findall(r"^- (\w+)\(", full, re.M)
        compact = re.findall(r"^- (\w+)\(", small, re.M)
        rows.append((want in classic, want in compact[:10], want in compact,
                     len(set(classic) - set(compact)), estimate_tokens(full), estimate_tokens(small)))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--autoexamen", action="store_true", help="Medir por separado los casos de herramientas del autoexamen")
    rows = measure(parser.parse_args().autoexamen)
    print("Peticiones", len(rows))
    for title, column in zip(("Original", "Primeras 10", "Con firma", "Firmas originales omitidas",
                              "Tokens originales", "Tokens compactos"), zip(*rows)):
        print(title, sum(column) if not title.startswith("Tokens") else statistics.median(column))
