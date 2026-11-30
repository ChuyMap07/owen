"""Empaqueta el complemento: dist/owen-<versión>.zip (carpeta owen/) y dist/owen-entrenamiento.zip."""
import configparser
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def add_tree(z, folder, skip_dirs=()):
    for base, dirs, files in os.walk(os.path.join(ROOT, folder)):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__"
                         and os.path.relpath(os.path.join(base, d), ROOT) not in skip_dirs)
        for f in sorted(files):
            if not f.endswith(".pyc"):
                full = os.path.join(base, f)
                z.write(full, os.path.relpath(full, ROOT))


def main():
    meta = configparser.ConfigParser(interpolation=None)
    meta.read(os.path.join(ROOT, "owen", "metadata.txt"), encoding="utf-8")
    version = meta["general"]["version"]
    os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
    plugin = os.path.join(ROOT, "dist", "owen-%s.zip" % version)
    with zipfile.ZipFile(plugin, "w", zipfile.ZIP_DEFLATED) as z:
        add_tree(z, "owen")
    training = os.path.join(ROOT, "dist", "owen-entrenamiento.zip")
    with zipfile.ZipFile(training, "w", zipfile.ZIP_DEFLATED) as z:
        add_tree(z, "owen")
        add_tree(z, "training", skip_dirs=(os.path.join("training", "data"),))
    print(plugin)
    print(training)


if __name__ == "__main__":
    main()
