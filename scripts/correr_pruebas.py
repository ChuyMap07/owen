#!/usr/bin/env python3
"""Corre todas las pruebas que no necesitan QGIS ni Internet y dice si alguna falló.

Uso (desde la raíz del repositorio):
    python3 scripts/correr_pruebas.py          # todas
    python3 scripts/correr_pruebas.py censo    # sólo las que tienen «censo» en el nombre

Cada prueba imprime su resumen a su manera («35 / 35», «OK 237 BAD 0», «OK 302, MAL 0»).
Este script los lee: falla si un resumen «a / b» no tiene a == b, si hay más fallos de los
conocidos (ALLOWED) o si la prueba termina con error. Lo usa GitHub Actions en cada PR.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "pruebas"

# No son pruebas: datos que usan las demás o informes sin resumen.
SKIP = {"bateria.py", "bateria_ml.py", "chk_tr.py", "ctx_15dic.py", "ctx_usuario_real.py", "cov.py"}
# Fallos que ya se conocen y están documentados en pruebas/README.md.
ALLOWED = {"ml_t.py": 1}

RATIO = re.compile(r"^(?:.*?:\s*)?(\d+)\s*/\s*(\d+)\s*$")
BAD = re.compile(r"\b(?:BAD|MAL)\s+(\d+)")


def check(name, out):
    """Devuelve (bien, explicación) a partir de la salida de una prueba."""
    found = False
    allowed = ALLOWED.get(name, 0)
    for line in out.splitlines():
        line = line.strip()
        m = RATIO.match(line)
        if m:
            found = True
            ok, total = int(m.group(1)), int(m.group(2))
            if ok != total:
                return False, line
        m = BAD.search(line)
        if m and line.startswith("OK"):
            found = True
            if int(m.group(1)) > allowed:
                return False, line
    if not found:
        return False, "no imprimió ningún resumen"
    return True, ""


def main(argv):
    pattern = argv[1] if len(argv) > 1 else ""
    files = sorted(p for p in TESTS.glob("*.py")
                   if p.name not in SKIP and (p.name.endswith("_ml.py") or p.name.endswith("_t.py"))
                   and pattern in p.name)
    env = dict(os.environ, PYTHONPATH=str(ROOT), PYTHONIOENCODING="utf-8")
    failed = []
    for f in files:
        start = time.time()
        try:
            r = subprocess.run([sys.executable, str(f)], cwd=ROOT, env=env, capture_output=True,
                               text=True, encoding="utf-8", errors="replace", timeout=600)
            out = r.stdout + r.stderr
            ok, why = check(f.name, r.stdout)
            if r.returncode != 0:
                ok, why = False, "terminó con error %d: %s" % (r.returncode, (out.strip().splitlines() or [""])[-1])
        except subprocess.TimeoutExpired:
            ok, why, out = False, "tardó más de 10 minutos", ""
        print("%s %-28s %5.1f s  %s" % ("OK " if ok else "MAL", f.name, time.time() - start, why))
        if not ok:
            failed.append((f.name, out))
    print()
    if failed:
        for name, out in failed:
            print("=" * 20, name, "(últimas 30 líneas)")
            print("\n".join(out.splitlines()[-30:]))
        print("\n%d de %d pruebas fallaron." % (len(failed), len(files)))
        return 1
    print("Las %d pruebas pasaron." % len(files))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
