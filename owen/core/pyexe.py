"""Encontrar el intérprete de Python de QGIS en Windows, macOS y Linux (para instalar bibliotecas con pip).

En Windows (OSGeo4W o instalador) es <prefix>\\python.exe; en macOS (QGIS.app) sys.executable es el propio
QGIS y el intérprete está en Contents/MacOS/bin/python3; en Linux suele ser /usr/bin/python3 o el del entorno
conda/flatpak. Se comprueba que la versión coincida con la que corre dentro de QGIS antes de usarlo.
"""

import os
import shutil
import subprocess  # nosec B404 - solo se ejecuta el intérprete de Python de QGIS
import sys

_CACHE = {}
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _version_of(exe):
    try:
        out = subprocess.run([exe, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"],  # nosec B603
                             capture_output=True, text=True, timeout=30, creationflags=_FLAGS)
        return out.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def candidates():
    want = "%d.%d" % sys.version_info[:2]
    names = ["python%s" % want, "python3", "python"]
    found = []
    if os.name == "nt":
        for root in (sys.prefix, sys.exec_prefix, os.path.dirname(sys.executable)):
            found += [os.path.join(root, "python.exe"), os.path.join(root, "python3.exe")]
    if os.path.basename(sys.executable).lower().startswith("python"):
        found.append(sys.executable)
    for root in (sys.prefix, sys.exec_prefix, os.path.dirname(sys.executable)):
        for name in names:
            found += [os.path.join(root, "bin", name), os.path.join(root, name)]
    found += [shutil.which(n) for n in names]
    out, seen = [], set()
    for c in found:
        if c and c not in seen and os.path.isfile(c):
            seen.add(c)
            out.append(c)
    return out


def qgis_python():
    """Ruta del Python que usa QGIS (misma versión), o None si no se encontró."""
    if "exe" in _CACHE:
        return _CACHE["exe"]
    want = "%d.%d" % sys.version_info[:2]
    exe = None
    for cand in candidates():
        if _version_of(cand) == want:
            exe = cand
            break
    _CACHE["exe"] = exe
    return exe


def pip_hint(output):
    """Explicación en español para los errores típicos de pip según el sistema."""
    text = (output or "").lower()
    if "no module named pip" in text:
        if sys.platform.startswith("linux"):
            return ("A este Python le falta pip. Instálalo con el gestor de paquetes "
                    "(p. ej. «sudo apt install python3-pip») y vuelve a intentarlo.")
        return "A este Python le falta pip; reinstala QGIS o instala pip para su Python."
    if "permission denied" in text or "access is denied" in text:
        return "No hay permiso para escribir en la carpeta de bibliotecas; cierra QGIS y ábrelo de nuevo."
    if "could not find a version" in text or "no matching distribution" in text:
        return "No hay una versión de la biblioteca para este sistema o versión de Python."
    return ""
