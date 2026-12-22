"""La ruta corresponde a una carpeta local elegida, sin opciones OGR."""
from pathlib import Path
from tempfile import TemporaryDirectory
from owen.core.local_gdb import local_folder, catalog

with TemporaryDirectory() as folder:
    root = Path(folder)
    db = root/"Ríos.GDB"
    db.mkdir()
    file = root/"tabla.gdb"
    file.touch()
    assert local_folder(str(db))
    for invalid in [str(file), str(root), str(db)+"|layername=x", "ruta.gdb", "/vsizip/cartas.gdb",
                    "https://example.invalid/ejemplo.gdb", "//red/unidad/datos.gdb", r"\\red\unidad\a.gdb"]:
        assert not local_folder(invalid)
        try:
            catalog(invalid)
            raise AssertionError
        except ValueError:
            pass
print("OK 1 BAD 0")
