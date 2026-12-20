"""Prueba sin GPU de API 2, cobertura, aislamiento y reserva fija."""
import json
import random
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root/"training"))
import preparar_v11 as gen

notebook = json.loads((root/"training/owen_v11_colab.ipynb").read_text(encoding="utf8"))
for cell in notebook["cells"]:
    if cell["cell_type"] == "code":
        compile("".join(cell["source"]), "v11", "exec")
        assert not cell.get("outputs")
assert "owen-entrenamiento-v11" in str(notebook) and "owen-1.7b-v10-lora" in str(notebook)
with TemporaryDirectory() as tmp:
    out = Path(tmp)/"piloto"
    summary = gen.build(out, 30)
    import generate_dataset as g
    plugin = next(f for f, _ in g.TEMPLATES if f.__name__ == "t_plugin")
    conv = plugin(random.Random(23))
    assert conv.samples and conv.samples[0]["template"] == "complemento"
    assert g.to_messages(conv.samples[0])[-1]["role"] == "assistant"
    gen.verify(out)
    for split, counts in summary.items():
        assert all(counts.get("v11_"+k) for k in gen.TOPICS)
        assert any(t.startswith("v9_") for t in counts)
        assert any(t.startswith("v10_") for t in counts)
        rows = gen.load(out/(split+".jsonl"))
        for row in rows:
            name = row["meta"]["template"]
            if name.startswith("examen11_"):
                assert split == "test"
            if name.startswith(("v11_", "examen11_")):
                target = json.loads(row["messages"][-1]["content"])
                ask = name.split("_")[-1] in ("distancia", "fechas", "fuente")
                assert target["action"] == ("ask" if ask else "tools")
                assert bool(target["steps"]) != ask
    before = gen.load(out/"reserva.jsonl")
    assert gen.load(out/"test.jsonl")[:8] == before
    try:
        gen.build(out, 30)
        raise AssertionError
    except FileExistsError:
        pass
    gen.write(out/"val.jsonl", gen.load(out/"train.jsonl")[:1])
    try:
        gen.verify(out)
        raise AssertionError
    except ValueError:
        pass
    assert gen.load(out/"reserva.jsonl") == before
    print("OK %d BAD 0" % len(before))
