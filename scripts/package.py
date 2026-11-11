"""Genera dist/copiloto-<versión>.zip listo para «Instalar desde ZIP» en QGIS.

Uso:
    python scripts/package.py            # ZIP ligero (~100 KB): motor y modelo se descargan en el primer uso
    python scripts/package.py --offline  # incluye copiloto/bundled/ (runtime/ y models/) para instalar sin Internet
"""

import configparser
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = os.path.join(ROOT, "copiloto")


REQUIRED = ("name", "qgisMinimumVersion", "description", "about", "version", "author", "email", "repository",
            "tracker")
BINARY = (".exe", ".dll", ".so", ".dylib", ".gguf", ".bin", ".pyd")


def check_official(meta, names):
    """Requisitos del repositorio oficial de complementos de QGIS (plugins.qgis.org).

    Devuelve la lista de problemas; vacía = listo para subir.
    """
    g = meta["general"]
    problems = ["Falta «%s» en metadata.txt" % k for k in REQUIRED if not g.get(k, "").strip()]
    if "example.com" in g.get("email", "") or "noreply" in g.get("email", ""):
        problems.append("El correo de metadata.txt debe ser real (plugins.qgis.org lo usa para contactar al autor)")
    if not any(n.endswith("/LICENSE") for n in names):
        problems.append("Falta el archivo LICENSE dentro del complemento")
    bad = [n for n in names if n.endswith(BINARY) or "__pycache__" in n or n.endswith((".pyc", ".pyo"))]
    if bad:
        problems.append("Archivos no permitidos (binarios o caché): %s" % ", ".join(bad[:5]))
    if len(g.get("about", "")) < 30 or len(g.get("description", "")) < 10:
        problems.append("Descripción o «about» demasiado cortos")
    return problems


def main():
    meta = configparser.ConfigParser()
    meta.read(os.path.join(PLUGIN, "metadata.txt"), encoding="utf-8")
    version = meta["general"]["version"]
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    offline = "--offline" in sys.argv
    out = os.path.join(ROOT, "dist", "copiloto-%s%s.zip" % (version, "-offline" if offline else ""))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for base, dirs, files in os.walk(PLUGIN):
            dirs[:] = [d for d in dirs if d != "__pycache__" and (offline or d != "bundled"
                                                                   or base != PLUGIN)]
            for name in files:
                if name.endswith((".pyc", ".pyo")):
                    continue
                path = os.path.join(base, name)
                zf.write(path, os.path.relpath(path, ROOT))
    print(out)
    if not offline:
        with zipfile.ZipFile(out) as zf:
            problems = check_official(meta, zf.namelist())
        if problems:
            print("\nPendiente para el repositorio oficial de QGIS (el ZIP sí sirve para instalar):")
            for p in problems:
                print("  - " + p)
        else:
            print("Cumple los requisitos básicos del repositorio oficial de QGIS.")


if __name__ == "__main__":
    main()
