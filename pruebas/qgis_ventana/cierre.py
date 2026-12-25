"""¿QGIS termina bien al cerrarlo con Owen encendido? Abre y cierra un QGIS aparte, con su propio perfil, y mira su código de salida.

En Windows (la falla de la 2.80.8 sólo se veía ahí), con el Python de QGIS:
    python3.exe cierre.py "C:/Program Files/QGIS 4.0.2/bin/qgis-bin.exe" <carpeta que contiene owen/> [veces]
Sale con 1 si algún cierre no terminó en 0. No toca el perfil de la persona.
"""
import os
import subprocess
import sys
import tempfile
import time

INSIDE = '''
import os
from qgis.PyQt.QtCore import QTimer
from qgis.core import QgsProject
from qgis.utils import iface, unloadPlugin, plugins
use = os.environ["OWEN_CIERRE"]

def work():
    from owen.core import maps
    m = maps.manager()
    if use == "uso":
        m.add_map(); m.new_layout(); m.new_scene()
    elif use == "apagar":
        unloadPlugin("owen")

def close():
    open(os.environ["OWEN_MARCA"], "w").write("ok")
    QgsProject.instance().setDirty(False)
    iface.mainWindow().close()

assert "owen" in plugins
QTimer.singleShot(3000, work)
QTimer.singleShot(9000, close)
'''


def once(qgis, folder, use):
    base = tempfile.mkdtemp(prefix="owen_cierre_")
    ini = os.path.join(base, "profiles", "default", "QGIS")
    os.makedirs(ini)
    for name in ("QGIS4.ini", "QGIS3.ini"):
        with open(os.path.join(ini, name), "w") as f:
            f.write("[PythonPlugins]\nowen=true\n")
    code, mark = os.path.join(base, "dentro.py"), os.path.join(base, "marca.txt")
    with open(code, "w", encoding="utf-8") as f:
        f.write(INSIDE)
    env = dict(os.environ, QGIS_PLUGINPATH=folder, OWEN_CIERRE=use, OWEN_MARCA=mark, PYTHONUTF8="1")
    p = subprocess.Popen([qgis, "--profiles-path", base, "--nologo", "--noversioncheck", "--code", code], env=env)
    try:
        value = p.wait(90)
    except subprocess.TimeoutExpired:
        p.kill()
        value = "no terminó"
    return value if os.path.exists(mark) else "Owen no cargó (%s)" % value


def main():
    qgis, folder = sys.argv[1], sys.argv[2]
    times = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    good = total = 0
    for use in ("nada", "uso", "apagar"):
        for _n in range(times):
            start, value = time.time(), once(qgis, folder, use)
            total, good = total + 1, good + (value == 0)
            print("%s %s: código %s, %.0f s" % ("OK  " if value == 0 else "FAIL", use, value, time.time() - start), flush=True)
    print("%d / %d" % (good, total))
    return 0 if good == total else 1


if __name__ == "__main__":
    sys.exit(main())
