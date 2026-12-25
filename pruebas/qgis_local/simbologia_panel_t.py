"""Las pruebas del panel Simbología avanzada (`pruebas/simbologia`), que vienen de su complemento y usan pytest, un proceso por
núcleo. Si pytest no está instalado, lo dice."""
import glob
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    import pytest  # noqa: F401
except ImportError:
    if os.path.isdir("/extras"):                # en GitHub sí debe estar: que no se salte sin que nadie lo note
        raise
    print("OK sin pytest: no se corrieron las pruebas de pruebas/simbologia")
    sys.exit(0)
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
files = sorted(glob.glob(os.path.join(ROOT, "pruebas", "simbologia", "test_*.py")), key=os.path.getsize, reverse=True)
runs = []
PARTS = max(3, min(6, os.cpu_count() or 3))
for i in range(PARTS):
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([ROOT, os.environ.get("PYTHONPATH", "")]),
               QGIS_CUSTOM_CONFIG_PATH=os.path.join(os.environ.get("QGIS_CUSTOM_CONFIG_PATH") or os.path.expanduser("~"), "panel%d" % i))
    os.makedirs(env["QGIS_CUSTOM_CONFIG_PATH"], exist_ok=True)
    runs.append(subprocess.Popen([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-W", "ignore"] + files[i::PARTS], env=env,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace"))
good = 0
for run in runs:
    out = run.communicate()[0]
    done = re.search(r"(\d+) passed", out)
    good += int(done.group(1)) if done else 0
    if run.returncode:
        print("MAL pytest terminó con", run.returncode)
        print(out[-5000:])
bad = any(run.returncode for run in runs)
print("RESULTADO %d / %d" % (good, good + bad))
sys.exit(bad)
