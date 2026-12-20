"""Aislamiento de ejemplos guardados en el perfil de prueba."""
from pathlib import Path
from tempfile import TemporaryDirectory
from owen.core.memory import project_key, ProjectMemory

steps = [{"tool": "style_layer", "args": {"layer": "Ríos"}}]
request = "pinta los ríos"

with TemporaryDirectory() as folder:
    files = [Path(folder, part, "zona.qgz") for part in ("a", "b")]
    for file in files:
        file.parent.mkdir()
        file.touch()
    a, b = (project_key(str(f)) for f in files)
    assert a and b and a != b
    assert all(project_key(p) is None for p in ("", "zona.qgz", "postgresql://ejemplo/proyecto.qgz"))
    assert project_key(str(files[0].with_suffix(".qgs"))) is None

    def memory(key):
        return ProjectMemory(folder, key, lambda v: "privado" not in str(v))

    first = memory(a)
    first.add(request, steps)
    assert memory(a).similar(request)[0]["steps"] == steps
    assert not memory(b).similar(request)
    assert "zona" not in Path(first.path).name
    first.add("privado", steps)
    first.add(request, [{"tool": "run_postgis_sql"}])
    assert len(first) == 1 and "privado" not in Path(first.path).read_text("utf8")
    with open(first.path, "a", encoding="utf-8") as stream:
        stream.write('null\n[]\n{"steps":[]}\n{\n')
    assert len(memory(a)) == 1
    transient = memory(None)
    transient.add(request, steps)
    assert transient.path is None and len(transient) == 1 and not memory(None)
    assert transient.remove(request) and not transient
    assert memory(a).remove(request) and not memory(a)
    first.clear()
    assert not Path(first.path).exists()
print("12 / 12")
