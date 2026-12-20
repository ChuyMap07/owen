"""El cuaderno es independiente de v9. Tras integrar las ramas, comprobar el piloto completo sin GPU."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
sys.path.insert(0, str(root/"training"))
from owen.core import countries, recipes
import preparar_v9
import preparar_v10 as v10

notebook = json.loads((root/"training/owen_v10_colab.ipynb").read_text(encoding="utf8"))
for cell in notebook["cells"]:
    if cell["cell_type"] == "code":
        compile("".join(cell["source"]), "v10", "exec")
        assert not cell.get("outputs")
assert "owen-entrenamiento-v10" in str(notebook) and "owen-1.7b-v9-lora" in str(notebook)
with TemporaryDirectory() as tmp:
    previous = Path(tmp)/"previo"
    previous.write_text("prueba")
    try:
        v10.build(Path(tmp), 25)
        raise AssertionError("Se usó un destino ocupado")
    except FileExistsError:
        assert previous.read_text() == "prueba"
    if ("atlas_riesgos" in recipes.names() and "gt" in countries.COUNTRIES
            and (root/"owen/tools/join_review_tools.py").exists()
            and "import_field_data" in preparar_v9.REQUIRED):
        out = Path(tmp)/"v10"
        subprocess.run([sys.executable, str(root/"training/preparar_v10.py"),
                        "--conversations", "35", "--out", str(out)], check=True)
        assert (out/".incremental").is_file()
        seen = set()
        for split in v10.SPLITS:
            groups = set()
            with (out/(split+".jsonl")).open(encoding="utf8") as f:
                for line in f:
                    row = json.loads(line)
                    tag = row["meta"]["template"]
                    if not tag.startswith("v10_"):
                        continue
                    groups.add(tag)
                    assert row["messages"][-1]["role"] == "assistant"
                    signature = json.dumps(row["messages"], sort_keys=True)
                    assert signature not in seen
                    seen.add(signature)
                    if tag == "v10_aclarar":
                        target = json.loads(row["messages"][-1]["content"])
                        assert target["action"] == "ask" and not target["steps"]
            assert len(groups) == 11
        print("OK 3 BAD 0")
    else:
        print("Piloto pendiente de integrar #88 y las ramas funcionales de v10.")
print("OK 2 BAD 0")
