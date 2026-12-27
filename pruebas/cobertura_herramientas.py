"""Compara la primera herramienta prevista con las firmas que recibe el modelo en la API 2.

Se usan tablas de desarrollo. No se leen preguntas ni respuestas del examen reservado.
"""
from pathlib import Path
import re
import statistics
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from cobertura import B, CTX, tablas
from owen.core import router, toolset
from owen.core.agent import estimate_tokens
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


def measure():
    reg = load_registry()
    seen, rows = set(), []
    for query, ctx, name in cases():
        if name not in reg.names():
            continue  # hay preguntas, comodines y familias sin una herramienta de referencia
        want = toolset.general_of(name) or name
        key = (query, ctx, want)
        if key in seen:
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
    rows = measure()
    print("Peticiones", len(rows))
    for title, column in zip(("Original", "Primeras 10", "Con firma", "Firmas originales omitidas",
                              "Tokens originales", "Tokens compactos"), zip(*rows)):
        print(title, sum(column) if not title.startswith("Tokens") else statistics.median(column))
