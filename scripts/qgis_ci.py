"""Ejecuta las pruebas de escritorio en procesos separados dentro de un contenedor desechable."""
import os
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
FAIL = re.compile(r"^(?:MAL|ERR|XX|LENTO|\?\?)(?:\s|$)|Traceback \(most recent call last\)", re.M)
TOTAL = re.compile(r"^(?:RESULTADO|TOTAL)\s+(\d+)\s*/\s*(\d+)", re.M)


def passed(code, output):
    return (code == 0 and not FAIL.search(output)
            and all(a == b and int(b) > 0 for a, b in TOTAL.findall(output))
            and bool(re.search(r"^(?:OK|RESULTADO|TOTAL)\b", output, re.M)))


def main(version):
    from qgis.core import Qgis
    print("QGIS", Qgis.QGIS_VERSION, flush=True)
    if not Qgis.QGIS_VERSION.startswith(version + "."):
        raise SystemExit("La versión del contenedor no coincide con la matriz.")
    files = sorted((ROOT / "pruebas" / "qgis_local").glob("*_t.py"))
    if not files:
        raise SystemExit("No se encontraron pruebas.")
    failed = []
    for path in files:
        with TemporaryDirectory() as profile:
            env = dict(os.environ, HOME=profile, QGIS_CUSTOM_CONFIG_PATH=profile,
                       QT_QPA_PLATFORM="offscreen", OWEN_PLUGINS=str(ROOT), PYTHONUNBUFFERED="1", PYTHONFAULTHANDLER="1")
            print("::group::" + path.name, flush=True)
            try:
                p = subprocess.run([sys.executable, str(path)], cwd=profile, env=env, timeout=900 if path.stem == "simbologia_panel_t" else 300,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace")
                print(p.stdout)
                ok = passed(p.returncode, p.stdout)
            except subprocess.TimeoutExpired:
                print("Tardó demasiado.")
                ok = False
            print("::endgroup::", flush=True)
            if not ok:
                failed.append(path.name)
                print("::error file=%s::Falló con QGIS %s" % (path.relative_to(ROOT).as_posix(), version))
    print("Correctas", len(files)-len(failed), "de", len(files), "Fallos", failed)
    return int(bool(failed))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
