"""Pruebas del informe y el cuaderno v14 sin Colab, GPU, QGIS ni datos del usuario."""
import json
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "training"), str(root)]
import hacer_cuadernos as books
import preparar_mapas as gen
import train
import familias_seguimiento as follow
import familias_sitios as sites
from scoring import summarize


def response(tool, **args):
    return json.dumps({"action": "tools", "message": "Lo hago.", "steps": [{"tool": tool, "args": args}]})


families = {m.PREFIX: rounds[0] for m, rounds in gen.families("v14")}
assert families["mundo_"] == 32 and families["cadenas_"] == families["diario_"] == 24
assert families["sigue_"] == 16 and families["sitios_"] == 20
assert gen.new_prefixes("v14") == ["mundo_", "examen_mundo_"]
assert "diario_" not in gen.new_prefixes("v14")
assert gen.VERSIONS["v14"]["desde"] == "v13"
assert "diario_" in gen.new_prefixes("v19")

from examen.preguntas import PREGUNTAS

def dialogue(*texts):
    return {"messages": [{"role": "user", "content": t} for t in texts]}


unseen = dialogue("Petición sintética para comprobar la exclusión")
assert gen.exclude_exam([unseen] + [dialogue(q.texto.upper(), "otra solicitud") for q in PREGUNTAS]) == [unseen]

with TemporaryDirectory() as folder:
    # Las primeras copias de datos.zip omitían estrena.json.
    assert train.new_prefixes(folder, "owen-1.7b-v14") == ("mundo_", "examen_mundo_")
    assert "examen_cadenas_" in train.new_prefixes(folder, "owen-1.7b-v13")
    assert train.new_prefixes(folder, "owen-1.7b-v9") == ("course",)
    (Path(folder) / "estrena.json").write_text('["mundo_", "examen_mundo_"]', encoding="utf8")
    assert train.new_prefixes(folder) == ("mundo_", "examen_mundo_")


def result(correct):
    return {k: correct for k in ("valid", "action", "tools", "args")}


old = summarize([("course", result(True)), ("mundo_bosque", result(False)), ("examen_mundo_luz", result(False))])
new = summarize([("course", result(False)), ("mundo_bosque", result(True)), ("examen_mundo_luz", result(False))])
report = train.forgetting_report(old, new, new=tuple(gen.new_prefixes("v14")))
assert report["lo_nuevo"] == dict(n=2, antes=0, despues=50)
assert report["lo_anterior"] == dict(n=1, antes=100, despues=0)
assert report["plantillas_con_pocos_casos"] == 3

query = response("describe_tools", names=["clip_layer"])
plan = response("clip_layer", layer="abc", mask="pqr")
wrong = response("clip_layer", layer="pqr", mask="abc")
row = {"messages": [{"content": plan}], "consulta": [{"content": query}]}
assert train.check_plan(row, plan, query)
assert train.check_plan(row, wrong, plan)
assert not train.check_plan(row, plan, wrong)
assert not train.check_plan(row, wrong, query)
assert train.check_plan(row, plan, None) is None


def exam(*scores):
    return {"reserva": {str(i): dict(familia="cadenas", ok=ok) for i, ok in enumerate(scores)}}


assert train.compare_exam(exam(True, False, None), exam(False, True, True)) == {
    "cadenas": dict(n=2, antes=1, despues=1, ganadas=1, perdidas=1, omitidas=1)}
try:
    train.compare_exam(exam(True), exam(True, False))
    raise AssertionError("No se deben comparar reservas distintas.")
except ValueError:
    pass

rng = random.Random(88)
cases = 0
for split in range(3):
    for i in range(5):
        case = next(c for c in follow.examples(split, i, rng) if c.topic == "cadena")
        assert [s["tool"] for s in case.steps] == ["clip_layer", "set_style"]
        assert case.steps[1]["args"]["layer"] == "{paso-1.1}"
        assert case.steps[1]["args"]["color"] in case.request
        ctx, tasks = sites.examples(split, i, rng)
        args = next(t[3][0]["args"] for t in tasks if t[0] == "alternativas")
        assert all("[id=%s]" % args[k] in ctx for k in ("sites", "population"))
        assert args["field"] + ":Integer" in ctx
        cases += 1

book = json.loads(books.notebook("v14"))
code = "\n".join("".join(cell["source"]) for cell in book["cells"] if cell["cell_type"] == "code")
assert "codeload.github.com" in code and "owen-entrenamiento.zip" not in code
assert books.REVISION_V14 in code and books.REVISION_V14 in books.readme()
assert "estrena.json" in code and "z.read(n)" in code and "z.write(datos/n, n)" in code
assert "reserva_por_familia" in code and "--init-adapter" in code
print("OK %d BAD 0" % cases)
