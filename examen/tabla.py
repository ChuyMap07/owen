"""Junta todas las corridas guardadas en `examen/resultados/` y escribe `examen/RESULTADOS.md`.

    python examen/tabla.py

Cada corrida es un JSON con el complemento, el modelo, la fecha y las 100 respuestas. Al guardar una corrida nueva, volver a correrlo.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from examen import preguntas  # noqa: E402

FOLDER = ROOT / "examen" / "resultados"
INTRO = """# Resultados del examen de 100 peticiones

Lo escribe `python examen/tabla.py` con los archivos de `examen/resultados/`: no editarlo a mano. Qué mide el examen, sus reglas y sus
límites están en [LEEME.md](LEEME.md); las preguntas y cómo se califican, en [preguntas.py](preguntas.py).

**Cómo leerlo**

- Compara sólo notas con la **misma versión de Owen**. Entre versiones cambian las reglas y las herramientas, no sólo el modelo.
- Las **reservadas** (número par) son la medida más justa: Owen se corrigió mirando los fallos de las abiertas.
- Cada nota es de una sola corrida. Tres o cuatro peticiones de diferencia pueden ser casualidad.
- La nota de Opus es un techo: el mismo Claude escribió las preguntas y sus respuestas, con Owen 2.80.8.
- La mayoría de las peticiones las resuelven las reglas de Owen sin usar el modelo. La fila «sólo reglas» dice cuánto se logra sin él.
"""


def version(run):
    return tuple(int(x) for x in run["complemento"].split("."))


def load():
    runs, samples = [], []
    for path in sorted(FOLDER.glob("*.json")):
        run = json.loads(path.read_text("utf-8"))
        run["archivo"], run["por_id"] = path.name, {q["id"]: q for q in run["preguntas"]}
        (samples if "muestra" in run else runs).append(run)
    for run in runs:
        assert len(run["por_id"]) == 100 and run["bien"] == sum(q["ok"] for q in run["preguntas"]), run["archivo"]
    runs.sort(key=lambda r: ("Opus" in r["modelo"], version(r), r["bien"]))
    return runs, samples


def label(run):
    name = run["modelo"].replace("-Q4_K_M", "").replace("owen-1.7b-", "Owen 1.7B ").replace(" (respuestas_opus.json)", "")
    return name[0].upper() + name[1:]


def table(head, rows):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(map(str, r)) + " |" for r in rows])


def main():
    runs, samples = load()
    odd = [q for q in preguntas.PREGUNTAS if not q.reservada]
    even = [q for q in preguntas.PREGUNTAS if q.reservada]

    def good(run, items):
        return sum(run["por_id"][q.id]["ok"] for q in items)

    out = [INTRO, "## Notas\n", table(
        ["Modelo", "Owen", "Fecha", "Total", "Abiertas (de 50)", "Reservadas (de 50)", "Detalle"],
        [[label(r), r["complemento"], r["fecha"], "**%d**" % r["bien"], good(r, odd), good(r, even),
          "[%s](resultados/%s)" % (r["archivo"], r["archivo"])] for r in runs])]
    for s in samples:
        out.append("\nMuestra aparte, no comparable con la tabla: %s con Owen %s, %d bien de %d peticiones ([detalle](resultados/%s))."
                   % (label(s), s["complemento"], s["bien"], s["muestra"], s["archivo"]))
    names = ["%s · %s" % (label(r), r["complemento"]) for r in runs]
    out += ["\n## Por grupo\n", table(["Grupo"] + names, [["%s (%d)" % (g, len(qs))] + [good(r, qs) for r in runs]
                                                        for g, qs in preguntas.GRUPOS.items()])]
    out += ["\n## Pregunta por pregunta\n", "✓ bien, · mal. La R marca las reservadas.\n",
            table(["N.º", "Petición"] + names,
                  [[q.id + (" R" if q.reservada else ""), " → ".join(list(q.previas) + [q.texto]).replace("|", "\\|").replace("\n", " ")]
                   + ["✓" if r["por_id"][q.id]["ok"] else "·" for r in runs] for q in preguntas.PREGUNTAS])]
    (ROOT / "examen" / "RESULTADOS.md").write_text("\n".join(out) + "\n", "utf-8")
    for r in runs:
        print("%3d  %s, Owen %s" % (r["bien"], label(r), r["complemento"]))


if __name__ == "__main__":
    main()
