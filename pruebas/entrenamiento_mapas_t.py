"""Preparación del entrenamiento de mapas (sin GPU): cobertura, particiones sin fugas, examen intacto y cuaderno."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "training"))
import preparar_mapas as gen

notebook = json.loads((root / "training/owen_v12_mapas_colab.ipynb").read_text(encoding="utf8"))
for cell in notebook["cells"]:
    if cell["cell_type"] == "code":
        compile("".join(cell["source"]), "v12", "exec")
        assert not cell.get("outputs")
assert "owen-entrenamiento-v12" in str(notebook) and "owen-1.7b-v11-lora" in str(notebook) and "preparar_mapas.py" in str(notebook)
with TemporaryDirectory() as tmp:
    out = Path(tmp) / "piloto"
    summary = gen.build(out, 60)
    rows = {name: gen.v11.load(out / (name + ".jsonl")) for name in gen.v11.SPLITS}
    exam = gen.v11.load(out / "reserva.jsonl")
    assert rows["test"][:len(exam)] == exam
    asked = {r["messages"][-2]["content"] for r in rows["test"] if r["meta"]["template"].startswith(("mapas_", "examen_mapas_"))}
    for name in ("train", "val"):
        assert not any(gen.is_exam(r) for r in rows[name])
        assert not asked & {r["messages"][-2]["content"] for r in rows[name]}, "la misma pregunta en prueba y en " + name
    for mod in gen.families():
        for counts in summary.values():
            assert all(counts.get(mod.PREFIX + t) for t in mod.TOPICS)
    assert any(t.startswith(("v9_", "v10_", "v11_")) for t in summary["train"]), "falta el repaso"
    try:
        gen.build(out, 60)
        raise AssertionError
    except FileExistsError:
        pass
    gen.v11.write(out / "val.jsonl", rows["train"])
    try:
        gen.verify(out)
        raise AssertionError
    except ValueError:
        pass
print("OK %d BAD 0" % len(exam))
