"""Piloto reproducible y aislamiento del examen de v12. Sin Drive ni GPU."""
import json
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/"training"))
import preparar_v12 as gen


book = json.loads((root/"training/owen_v12_colab.ipynb").read_text(encoding="utf8"))
for cell in book["cells"]:
    if cell["cell_type"] == "code":
        compile("".join(cell["source"]), "v12", "exec")
        assert not cell.get("outputs")
assert "owen-entrenamiento-v12" in str(book) and "owen-1.7b-v11-lora" in str(book)
assert "owen-1.7b-v10-lora" not in str(book)

with TemporaryDirectory() as tmp:
    target = Path(tmp)/"piloto"
    summary = gen.build(target, 30)
    for split, counts in summary.items():
        assert all(counts.get("v12_"+topic) for topic in gen.TOPICS)
        assert all(any(k.startswith(prefix) for k in counts) for prefix in ("v9_", "v10_", "v11_"))
        for row in gen.v11.load(target/(split+".jsonl")):
            key = row["meta"]["template"]
            if key.startswith(("v12_", "examen12_")):
                steps = json.loads(row["messages"][-1]["content"])["steps"]
                kind = key.split("_", 1)[1]
                if kind in ("clave", "atributo", "umbral"):
                    assert not steps
                else:
                    assert len(steps) == 1
                    expected = dict(mapa="map_version_changes", medicion="measure_point_shifts",
                                    lineas="map_point_shifts").get(kind, "compare_versions")
                    assert steps[0]["tool"] == expected
                    if kind in ("medicion", "lineas"):
                        assert steps[0]["args"]["threshold_m"] >= 0
                    assert steps[0]["args"]["before"].startswith("fin" if kind == "orden" else "ini")
    test = target/"test.jsonl"
    exam = gen.v11.load(target/"reserva.jsonl")
    rows = gen.v11.load(test)
    assert len(exam) == 17 and rows[:17] == exam
    random.Random(12).shuffle(rows)
    gen.v11.write(test, rows)
    gen.verify(target)
    assert gen.v11.load(test)[:17] == exam
    try:
        gen.build(target, 30)
        raise AssertionError
    except FileExistsError:
        pass
    val = target/"val.jsonl"
    original = gen.v11.load(val)
    for row in (exam[0], gen.v11.load(target/"train.jsonl")[0]):
        gen.v11.write(val, original+[row])
        try:
            gen.verify(target)
            raise AssertionError
        except ValueError:
            pass
print("OK 1 BAD 0")
