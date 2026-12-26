"""Resumen de una corrida y comparación entre dos."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from examen import preguntas  # noqa: E402


def leer(folder):
    out = {}
    for q in preguntas.PREGUNTAS:
        path = Path(folder) / ("%s.json" % q.id)
        if path.exists():
            out[q.id] = json.loads(path.read_text("utf-8"))
    return out


def resumen(folder):
    r = leer(folder)
    good = lambda items: sum(r[q.id]["ok"] for q in items if q.id in r)  # noqa: E731
    lines = ["%-26s %3d / %d" % (g, good(qs), sum(q.id in r for q in qs)) for g, qs in preguntas.GRUPOS.items()]
    half = [q for q in preguntas.PREGUNTAS if q.reservada]
    rest = [q for q in preguntas.PREGUNTAS if not q.reservada]
    lines += ["Abiertas %d / %d · Reservadas %d / %d" % (good(rest), sum(q.id in r for q in rest), good(half), sum(q.id in r for q in half)),
              "TOTAL %d / %d" % (good(preguntas.PREGUNTAS), len(r))]
    return "\n".join(lines)


def comparar(owen, otro):
    """De lo que resuelve el otro, ¿cuánto resuelve Owen?"""
    a, b = leer(owen), leer(otro)
    solved = [i for i in b if b[i]["ok"] and i in a]
    both = [i for i in solved if a[i]["ok"]]
    return "Owen resuelve %d de las %d que resuelve el otro (%.0f de cada 100)" % (len(both), len(solved), 100 * len(both) / max(1, len(solved)))


if __name__ == "__main__":
    print(resumen(sys.argv[1]))
    if len(sys.argv) > 2:
        print(comparar(sys.argv[1], sys.argv[2]))
