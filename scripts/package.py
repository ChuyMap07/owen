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


if __name__ == "__main__":
    main()
