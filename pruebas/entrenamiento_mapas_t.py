"""Preparación del entrenamiento de mapas (sin GPU): cobertura, particiones sin fugas, examen intacto y cuaderno."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "training"))
import preparar_mapas as gen

import hacer_cuadernos as cuadernos

# Cada familia pertenece a una versión y cada cuaderno es el que escribe su plantilla.
assigned = [f for info in gen.VERSIONS.values() for f in info["familias"]]
found = {p.stem[len("familias_"):] for p in (root / "training").glob("familias_*.py")}
assert sorted(assigned) == sorted(found), "familias sin versión en versiones.json, o repetidas: %s" % (set(assigned) ^ found)
before = "v11"
for version, info in gen.VERSIONS.items():
    assert info["desde"] == before and version in cuadernos.WHAT
    before = version
    text = (root / ("entrenamiento/owen_%s_colab.ipynb" % version)).read_text(encoding="utf8")
    assert text == cuadernos.notebook(version), "corre python training/hacer_cuadernos.py"
    for cell in json.loads(text)["cells"]:
        if cell["cell_type"] == "code":
            compile("".join(cell["source"]), version, "exec")
# Al continuar otro día, los ejemplos con «hoy» deben salir con la fecha en que empezó la ejecución.
with TemporaryDirectory() as tmp:
    cell = next(t for kind, t in cuadernos.CELLS if kind == "code" and "con_fecha.py" in t)
    launcher = cell.split('write_text("""', 1)[1].split('""", encoding', 1)[0]
    (Path(tmp) / "con_fecha.py").write_text(launcher, encoding="utf8")
    (Path(tmp) / "ver.py").write_text("from datetime import date, datetime\nimport datetime as d\nassert isinstance(d.datetime.now(d.timezone.utc), date)\n"
                                      "print(date.today(), datetime.now().date())\n", encoding="utf8")
    said = subprocess.run([sys.executable, str(Path(tmp) / "con_fecha.py"), "2026-01-31", str(Path(tmp) / "ver.py")], capture_output=True, text=True)
    assert said.stdout.split() == ["2026-01-31"] * 2, said
assert len(gen.families("v13")) == 7 and gen.families("v13")[-1][1] == gen.ROUNDS
# Lo que falló en la v12 se repasa más en la v13, y sólo ahí; los nombres de «refuerzo» que no son familias son temas que existen en el repaso.
assert gen.families("v13")[0][1][0] == gen.REVIEW[0] * gen.boosted("v13")["mapas"] and gen.families("v14")[0][1] == gen.REVIEW
assert gen.base_boost("v13") == {"imagen", "basemap_grid", "course_census", "designer", "geo_chart"} and not gen.base_boost("v14")

with TemporaryDirectory() as tmp:
    out = Path(tmp) / "piloto"
    summary = gen.build(out, 60)
    rows = {name: gen.v11.load(out / (name + ".jsonl")) for name in gen.v11.SPLITS}
    exam = gen.v11.load(out / "reserva.jsonl")
    assert rows["test"][:len(exam)] == exam
    own = tuple(x + mod.PREFIX for mod, _rounds in gen.families() for x in ("", "examen_"))
    asked = {gen.asked(r) for r in rows["test"] if r["meta"]["template"].startswith(own)}
    for name in ("train", "val"):
        assert not any(gen.is_exam(r) for r in rows[name])
        assert not asked & {gen.asked(r) for r in rows[name]}, "la misma pregunta en prueba y en " + name
    for mod, _rounds in gen.families():
        for counts in summary.values():
            assert all(counts.get(mod.PREFIX + t) for t in mod.TOPICS)
    # El modelo lee la lista corta de herramientas y la referencia, como en el chat; ningún ejemplo enseña una herramienta que no se le mostró.
    first = [r for r in rows["train"] if r["meta"]["template"].startswith(own) and len(r["messages"]) == 3]
    assert sum("Herramientas candidatas" in r["messages"][0]["content"] for r in first) > len(first) * 0.9
    assert any("Referencia SIG local" in json.dumps(r["messages"], ensure_ascii=False) for r in first)
    assert any(t.startswith(("v9_", "v10_", "v11_")) for t in summary["train"]), "falta el repaso"
    try:
        gen.build(out, 60)
        raise AssertionError
    except FileExistsError:
        pass
    # La traducción no debe llevarse los ejemplos escritos a mano en otros idiomas.
    import translate_dataset as tr
    tr.DATA, kept, argv = str(out), rows["val"], sys.argv
    sys.argv = ["translate", "--fraction", "0"]
    tr.main()
    sys.argv = argv
    assert {json.dumps(r) for r in gen.v11.load(out / "val.jsonl")} == {json.dumps(r) for r in kept}
    gen.verify(out)
    gen.v11.write(out / "val.jsonl", rows["train"])
    try:
        gen.verify(out)
        raise AssertionError
    except ValueError:
        pass
print("OK %d BAD 0" % len(exam))
