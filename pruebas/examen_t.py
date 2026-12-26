"""El examen de 100 peticiones: está completo y ninguna de sus frases aparece en el entrenamiento."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examen import preguntas as P  # noqa: E402
from owen.core.text import normalize  # noqa: E402

ok = n = 0


def check(name, good, extra=""):
    global ok, n
    n, ok = n + 1, ok + bool(good)
    if not good:
        print("MAL", name, extra)


def clean(text):
    return " ".join(re.findall(r"\w+", normalize(text)))


check("son 100", len(P.PREGUNTAS) == 100, len(P.PREGUNTAS))
check("sin repetir", len({clean(q.texto) for q in P.PREGUNTAS}) == 100)
check("mitad reservada", sum(q.reservada for q in P.PREGUNTAS) == 50)
files = [f for f in sorted((ROOT / "training").rglob("*")) if f.suffix in (".py", ".jsonl", ".json") and f.name != "tool_specs.json"]
text = " | ".join(clean(f.read_text("utf-8", "replace")) for f in files)
seen = [q.id for q in P.PREGUNTAS if len(clean(q.texto).split()) >= 5 and clean(q.texto) in text]
check("ninguna frase del examen está en el entrenamiento", not seen, seen)
answers = json.loads((ROOT / "examen" / "respuestas_opus.json").read_text("utf-8"))
check("la referencia contesta todas", {q.id for q in P.PREGUNTAS} == {k.split(".")[0] for k in answers})
print("%d / %d" % (ok, n))
sys.exit(ok != n)
