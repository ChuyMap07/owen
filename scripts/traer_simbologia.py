#!/usr/bin/env python3
"""Trae a Owen lo nuevo del complemento Simbología Avanzada (repositorio ChuyMap07/Simbolog-a-QGIS, privado).

    python3 scripts/traer_simbologia.py <carpeta del repositorio> [<versión nueva, por omisión origin/HEAD>]

Compara la versión que ya está dentro (`COMMIT` en owen/simbologia/__init__.py) con la nueva y mezcla los cambios conservando los
arreglos hechos en Owen. Donde los dos cambiaron las mismas líneas deja las marcas <<<<<<< y lo dice. El original no se toca."""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PAIRS = (("simbologia_avanzada/", "owen/simbologia/"), ("tests/", "pruebas/simbologia/"))
OWN = {"simbologia_avanzada/metadata.txt", "simbologia_avanzada/__init__.py"}          # los de Owen son otros
INIT = os.path.join(ROOT, "owen", "simbologia", "__init__.py")


def git(repo, *args):
    return subprocess.run(["git", "-C", repo] + list(args), check=True, stdout=subprocess.PIPE).stdout


def adapt(path, data):
    """El paquete cambia de nombre sólo en las pruebas: dentro del complemento todo es relativo."""
    if path.startswith("tests/") and path.endswith(".py"):
        data = re.sub(rb"\b(from|import) simbologia_avanzada\b", rb"\1 owen.simbologia", data)
        data = re.sub(rb"(['\"])simbologia_avanzada\.(?=[a-z_])", rb"\1owen.simbologia.", data)
    return data


def show(repo, commit, path, names):
    return adapt(path, git(repo, "show", commit + ":" + path)) if path in names else None


def names_of(repo, commit):
    return set(git(repo, "-c", "core.quotepath=off", "ls-tree", "-r", "--name-only", commit).decode().split("\n"))


def main():
    repo = sys.argv[1]
    new = git(repo, "rev-parse", sys.argv[2] if len(sys.argv) > 2 else "origin/HEAD").decode().strip()
    text = open(INIT, encoding="utf-8").read()
    old = re.search(r'COMMIT = "(\w+)"', text).group(1)
    before, after = names_of(repo, old), names_of(repo, new)
    clash = changed = 0
    for path in sorted(before | after):
        pair = next((p for p in PAIRS if path.startswith(p[0])), None)
        if pair is None or path in OWN:
            continue
        a, b = show(repo, old, path, before), show(repo, new, path, after)
        if a == b:
            continue
        target = os.path.join(ROOT, pair[1] + path[len(pair[0]):])
        mine = open(target, "rb").read() if os.path.exists(target) else None
        changed += 1
        if mine == a or mine is None and a is None:
            if b is None:
                os.remove(target)
                continue
        elif b is None or mine is None or a is None:
            print("REVISAR a mano:", path)
            clash += 1
            continue
        else:
            with tempfile.TemporaryDirectory() as tmp:
                files = []
                for name, data in (("owen", mine), ("antes", a), ("nuevo", b)):
                    files.append(os.path.join(tmp, name))
                    with open(files[-1], "wb") as fh:
                        fh.write(data)
                run = subprocess.run(["git", "merge-file", "-p"] + files, stdout=subprocess.PIPE)
            b = run.stdout
            if run.returncode:
                print("CHOQUE:", target)
                clash += 1
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "wb") as fh:
            fh.write(b)
    version = re.search(r"^version=(.+)$", git(repo, "show", new + ":simbologia_avanzada/metadata.txt").decode(), re.M).group(1).strip()
    text = text.replace(old, new)
    text = re.sub(r'(VERSION = ")[^"]+', r"\g<1>" + version, text)
    text = re.sub(r"(Simbología Avanzada )\d[\d.]*\d", r"\g<1>" + version, text)
    open(INIT, "w", encoding="utf-8").write(text)
    print("%d archivos con cambios; %d por revisar. Ahora dentro: %s" % (changed, clash, version))
    return bool(clash)


if __name__ == "__main__":
    sys.exit(main())
