"""Revisa el ZIP del complemento antes de subirlo a plugins.qgis.org (el repositorio oficial de QGIS).

    python3 scripts/revisar_publicacion.py               # revisa dist/owen-<versión>.zip
    python3 scripts/revisar_publicacion.py --baseline    # además rehace owen/.secrets.baseline

Lo que revisa (lo mismo que pide la página de aprobación y su escaneo automático):
- una sola carpeta «owen/» con metadata.txt y los campos obligatorios, ligas de GitHub, changelog que empieza con la
  versión, icono y LICENSE dentro;
- nada de __pycache__, .pyc ni ejecutables/bibliotecas (.exe, .dll, .so, .dylib, .pyd…: «Plugins that utilize binaries
  will not be approved»);
- bandit (bloqueante en el escaneo): 0 hallazgos de severidad media o alta;
- detect-secrets (bloqueante): ningún secreto que no esté en owen/.secrets.baseline (ahí sólo debe estar el SHA-256 del
  modelo en resources/catalog.json, que no es un secreto);
- flake8 sólo de errores de sintaxis y nombres sin definir (informativo en el escaneo, pero son fallos reales).
bandit, detect-secrets y flake8 se instalan con «pip install bandit detect-secrets flake8»; si faltan, se avisa.
"""
import configparser
import json
import os
import re
import shutil
import subprocess  # nosec B404
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REQUIRED = ["name", "qgisMinimumVersion", "description", "about", "version", "author", "email", "repository",
            "tracker", "homepage", "icon", "changelog", "tags", "category"]
BINARY = (".exe", ".dll", ".so", ".dylib", ".pyd", ".bin", ".msi", ".bat", ".cmd", ".com", ".jar", ".class", ".o",
          ".a", ".lib", ".whl", ".gguf", ".onnx")
MAX_MB = 25

problems, notes = [], []


def bad(msg):
    problems.append(msg)
    print("  ✗", msg)


def good(msg):
    print("  ✓", msg)


def run(cmd, cwd=None):
    if os.name == "nt" and cmd[0] == "flake8":
        import importlib.util
        if importlib.util.find_spec("flake8") is not None:
            # Evita el lanzador flake8.exe de otra distribución de Python y sus procesos auxiliares.
            return subprocess.run([sys.executable, "-m", "flake8", "-j", "1"] + cmd[1:], cwd=cwd,
                                  capture_output=True, text=True)  # nosec B603
    exe = shutil.which(cmd[0])
    if not exe:
        notes.append("falta %s (pip install %s): no se revisó" % (cmd[0], cmd[0]))
        print("  ? falta", cmd[0])
        return None
    return subprocess.run([exe] + cmd[1:], cwd=cwd, capture_output=True, text=True)  # nosec B603


def main():
    meta = configparser.ConfigParser(interpolation=None)
    meta.read(os.path.join(ROOT, "owen", "metadata.txt"), encoding="utf-8")
    version = meta["general"]["version"]
    if "--baseline" in sys.argv:
        r = run(["detect-secrets", "scan", "--all-files", "."], cwd=os.path.join(ROOT, "owen"))
        if r is not None and r.returncode == 0:
            data = json.loads(r.stdout)
            for items in data["results"].values():
                for item in items:
                    item["is_secret"] = False
            with open(os.path.join(ROOT, "owen", ".secrets.baseline"), "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
                fh.write("\n")
            print("owen/.secrets.baseline: %s" % ", ".join(data["results"]) or "vacío")
            print("Vuelve a correr scripts/package.py para meterlo al ZIP.")
    path = os.path.join(ROOT, "dist", "owen-%s.zip" % version)
    print("ZIP:", path)
    if not os.path.isfile(path):
        bad("no existe: corre primero python3 scripts/package.py")
        return 1
    mb = os.path.getsize(path) / 1e6
    (good if mb <= MAX_MB else bad)("tamaño %.1f MB" % mb)
    z = zipfile.ZipFile(path)
    names = z.namelist()
    tops = {n.split("/")[0] for n in names}
    (good if tops == {"owen"} else bad)("carpeta raíz: %s" % ", ".join(sorted(tops)))
    junk = [n for n in names if "__pycache__" in n or n.endswith(".pyc")]
    (good if not junk else bad)("sin __pycache__/.pyc" if not junk else "sobra: %s" % ", ".join(junk[:5]))
    bins = [n for n in names if n.lower().endswith(BINARY)]
    (good if not bins else bad)("sin binarios" if not bins else "binarios: %s" % ", ".join(bins[:5]))
    for need in ("owen/metadata.txt", "owen/__init__.py", "owen/LICENSE", "owen/.secrets.baseline"):
        (good if need in names else bad)(need)
    g = meta["general"]
    missing = [k for k in REQUIRED if not g.get(k, "").strip()]
    (good if not missing else bad)("metadata completa" if not missing else "faltan en metadata: %s" % ", ".join(missing))
    for k in ("repository", "tracker", "homepage"):
        (good if g.get(k, "").startswith("https://github.com/ChuyMap07/owen") else bad)("%s = %s" % (k, g.get(k)))
    (good if "owen/" + g.get("icon", "") in names else bad)("icono %s" % g.get("icon"))
    first = g.get("changelog", "").strip().split("\n")[0]
    (good if first.startswith(version + " ") else bad)("el changelog empieza con %s" % version)
    (good if g.get("supportsQt6", "").lower() == "true" else bad)("supportsQt6=True (QGIS 4)")

    tmp = tempfile.mkdtemp(prefix="owen_pub_")
    try:
        z.extractall(tmp)  # nosec B202 - ZIP generado por scripts/package.py
        plugin = os.path.join(tmp, "owen")
        r = run(["bandit", "-r", ".", "-f", "json", "-q"], cwd=plugin)
        if r is not None:
            try:
                res = json.loads(r.stdout)["results"]
            except ValueError:
                res = None
                bad("bandit no devolvió JSON: %s" % (r.stderr or r.stdout)[:200])
            if res is not None:
                serious = [x for x in res if x["issue_severity"] in ("MEDIUM", "HIGH")]
                (good if not serious else bad)("bandit: %d bajos, %d medios/altos" % (len(res) - len(serious), len(serious)))
                for x in serious[:10]:
                    print("     ", x["test_id"], x["filename"], x["line_number"], x["issue_text"])
        r = run(["detect-secrets", "scan", "--all-files", "--baseline", ".secrets.baseline", "."], cwd=plugin)
        if r is not None:
            with open(os.path.join(plugin, ".secrets.baseline"), encoding="utf-8") as fh:
                base = json.load(fh)
            new = {f: [x for x in v if x.get("is_secret") is not False] for f, v in base["results"].items()}
            new = {f: v for f, v in new.items() if v}
            (good if not new else bad)("detect-secrets: nada nuevo" if not new else "posibles secretos: %s" % new)
        r = run(["flake8", "--select=E9,F63,F7,F82", "."], cwd=plugin)
        if r is not None:
            out = r.stdout.strip()
            (good if not out else bad)("flake8 (sintaxis, nombres sin definir)" if not out else out[:400])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    for n in notes:
        print("Nota:", n)
    print("LISTO PARA SUBIR" if not problems else "HAY %d PROBLEMA(S)" % len(problems))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
