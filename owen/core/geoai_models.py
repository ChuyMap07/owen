"""Modelos de IA geoespacial (ONNX): catálogo, descarga con respaldo, respaldo local e importación.

Los modelos se guardan en <perfil>/owen/modelos_ia (fuera de la carpeta del complemento: sobreviven a las
actualizaciones). Cada modelo se busca primero en la copia de respaldo del proyecto (GitHub, release «modelos-ia»
de ChuyMap07/owen-modelos) y, si ahí no está, en el enlace original de sus autores.
"""

import os
import shutil
import zipfile

MIRROR = "https://github.com/ChuyMap07/owen-modelos/releases/download/modelos-ia/%s.onnx"

# clave -> (nombre, enlace original, para qué sirve, autores/licencia conocida)
CATALOG = {
    "arboles": ("Tree-Tops Detection", "https://chmura.put.poznan.pl/s/A9zdp4mKAATEAGu/download",
                "copas de árboles en ortofotos de dron (~10 cm/px)", "PUT Vision (Deepness), YOLOv9"),
    "autos": ("Aerial Cars Detection", "https://chmura.put.poznan.pl/s/vgOeUN4H4tGsrGm/download",
              "autos en fotos aéreas (~10 cm/px)", "PUT Vision (Deepness), YOLOv7"),
    "aviones": ("Airbus Planes Detection", "https://chmura.put.poznan.pl/s/bBIJ5FDPgyQvJ49/download",
                "aviones en imágenes de satélite (~70 cm/px)", "PUT Vision (Deepness), YOLOv7"),
    "tanques": ("Airbus Oil Storage Detection", "https://chmura.put.poznan.pl/s/gMundpKsYUC7sNb/download",
                "tanques de petróleo en imágenes de satélite (~1.5 m/px)", "PUT Vision (Deepness), YOLOv5"),
    "barcos": ("Ship Detection",
               "https://github.com/ArturWoz/ship-detection/releases/download/release/ship-detection-model.onnx",
               "barcos en imágenes aéreas o de satélite (~30 cm/px)", "Artur Woźniak, YOLOv8 (AGPL-3.0)"),
    "edificios": ("Buildings Segmentation", "https://chmura.put.poznan.pl/s/MwhgQNhyQF3fuBs/download",
                  "huellas de edificios en ortofotos (~40 cm/px)", "PUT Vision (Deepness), datos RAMP"),
    "cobertura": ("Land Cover Segmentation", "https://chmura.put.poznan.pl/s/PnAFJw27uneROkV/download",
                  "edificios, bosque, agua y caminos en ortofotos (~40 cm/px; entrenado en Polonia)",
                  "PUT Vision (Deepness), datos LandCover.ai"),
    "cobertura_sentinel2": ("Land Cover Segmentation Sentinel-2", "https://chmura.put.poznan.pl/s/UbljXBr1XSc9hCL/download",
                            "EXPERIMENTAL: 10 coberturas en bloques de 640 m; pide Sentinel-2 L1C con las 13 bandas",
                            "PUT Vision (Deepness), datos EuroSAT"),
    "caminos": ("Roads Segmentation", "https://chmura.put.poznan.pl/s/y6S3CmodPy1fYYz/download",
                "caminos y carreteras en imágenes de satélite (~20 cm/px)", "PUT Vision (Deepness)"),
}


# Resolución de entrenamiento (cm/px) según el catálogo, para los modelos que no la traen en sus metadatos.
DEFAULT_RES_CM = {"arboles": 10, "autos": 10, "aviones": 70, "tanques": 150, "barcos": 30, "edificios": 50,
                  "cobertura": 40, "cobertura_sentinel2": 1000, "caminos": 21}


# No se descargan por defecto (resultados poco fiables fuera de sus datos de entrenamiento).
EXPERIMENTAL = {"cobertura_sentinel2"}


def models_dir():
    from . import settings
    path = os.path.join(settings.data_dir(), "modelos_ia")
    os.makedirs(path, exist_ok=True)
    return path


def model_path(key):
    return os.path.join(models_dir(), key + ".onnx")


def installed():
    """{clave: tamaño en bytes} de los modelos ya descargados (del catálogo o importados)."""
    out = {}
    for f in os.listdir(models_dir()):
        if f.lower().endswith(".onnx"):
            p = os.path.join(models_dir(), f)
            if os.path.getsize(p) > 10000:
                out[f[:-5]] = os.path.getsize(p)
    return out


def onnxruntime_ready():
    import importlib.util
    return importlib.util.find_spec("onnxruntime") is not None


def _fetch(url, dest, progress, canceled, label, raw=False):
    import urllib.request
    if not str(url).lower().startswith("https://"):
        raise ValueError("Dirección de descarga no permitida: %s" % url)
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (QGIS Owen)"})
    tmp = dest + ".part"
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, "wb") as fh:  # nosec B310 - solo URLs https fijas o validadas
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            while True:
                if canceled():
                    raise InterruptedError()
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                progress(done, total, label)
        with open(tmp, "rb") as fh:
            head = fh.read(64)
        if raw and head.lstrip()[:1] != b"<":
            os.replace(tmp, dest)
        elif head[:2] == b"PK":                    # algunos enlaces entregan un .zip con el .onnx dentro
            with zipfile.ZipFile(tmp) as z:
                inner = [n for n in z.namelist() if n.lower().endswith(".onnx")]
                if not inner:
                    raise ValueError("la descarga no contiene un .onnx")
                with z.open(inner[0]) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)
            os.remove(tmp)
        elif head.lstrip()[:1] == b"<":            # página HTML (enlace caído o que pide sesión)
            raise ValueError("el enlace devolvió una página web, no el modelo")
        else:
            os.replace(tmp, dest)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def download(key, progress=lambda done, total, label: None, canceled=lambda: False):
    """Descarga un modelo: primero de la copia de respaldo, luego del original. Devuelve (ruta, origen)."""
    if key not in CATALOG:
        raise KeyError(key)
    dest = model_path(key)
    if os.path.exists(dest) and os.path.getsize(dest) > 10000:
        return dest, "ya estaba"
    errors = []
    for origin, url in (("respaldo", MIRROR % key), ("original", CATALOG[key][1])):
        try:
            _fetch(url, dest, progress, canceled, key)
            return dest, origin
        except InterruptedError:
            raise
        except Exception as exc:  # noqa: BLE001 - se prueba la siguiente fuente
            errors.append("%s: %s" % (origin, exc))
    raise RuntimeError("no pude descargar '%s' (%s)" % (key, "; ".join(errors)))


# ------------------------------------------------------------------ bibliotecas de Python (con respaldo)
# Ruedas de Windows (Python 3.12 y 3.13) respaldadas en el release «dependencias» de owen-modelos. Se instalan sin
# tocar numpy (el de QGIS); si el respaldo no responde o no hay rueda para este Python, se usa PyPI.
DEPS_MIRROR = "https://github.com/ChuyMap07/owen-modelos/releases/download/dependencias/%s"
WHEELS = ['colorama-0.4.6-py2.py3-none-any.whl',
          'flatbuffers-25.12.19-py2.py3-none-any.whl',
          'onnxruntime-1.32.0-cp312-cp312-win_amd64.whl',
          'onnxruntime-1.32.0-cp313-cp313-win_amd64.whl',
          'opencv_python-4.11.0.86-cp37-abi3-win_amd64.whl',
          'packaging-26.4-py3-none-any.whl',
          'pillow-13.0.0-cp312-cp312-win_amd64.whl',
          'pillow-13.0.0-cp313-cp313-win_amd64.whl',
          'protobuf-7.36.2-cp310-abi3-win_amd64.whl',
          'pyclipper-1.4.0-cp312-cp312-win_amd64.whl',
          'pyclipper-1.4.0-cp313-cp313-win_amd64.whl',
          'pymupdf-1.26.7-cp310-abi3-win_amd64.whl',
          'pyyaml-6.0.4-cp312-cp312-win_amd64.whl',
          'pyyaml-6.0.4-cp313-cp313-win_amd64.whl',
          'rapidocr_onnxruntime-1.2.3-py3-none-any.whl',
          'rapidocr_onnxruntime-1.4.4-py3-none-any.whl',
          'shapely-2.2.0-cp312-cp312-win_amd64.whl',
          'shapely-2.2.0-cp313-cp313-win_amd64.whl',
          'six-1.17.0-py2.py3-none-any.whl',
          'tqdm-4.70.1-py3-none-any.whl']
PACKAGES = {"onnxruntime": "onnxruntime", "pymupdf": "pymupdf", "rapidocr-onnxruntime": "rapidocr_onnxruntime"}
# Para qué sirve cada una (se muestra al instalar)
PACKAGE_USE = {"onnxruntime": "modelos de IA (árboles, edificios…)", "pymupdf": "leer cartas en PDF",
               "rapidocr-onnxruntime": "leer el texto de leyendas y márgenes (OCR)"}


def package_ready(pkg):
    import importlib.util
    mod = PACKAGES.get(pkg) or pkg.replace("-", "_")
    if mod == "pymupdf" and importlib.util.find_spec("fitz") is not None:
        return True
    return importlib.util.find_spec(mod) is not None


def missing_packages():
    return [p for p in PACKAGES if not package_ready(p)]


def deps_dir():
    from . import settings
    path = os.path.join(settings.data_dir(), "dependencias")
    os.makedirs(path, exist_ok=True)
    return path


def _wheel_fits(fname):
    """¿Sirve esta rueda para el Python de QGIS? (solo Windows 64 bits; abi3 = cualquier Python ≥ el indicado)"""
    import sys
    parts = fname[:-4].split("-")
    if len(parts) < 5:
        return False
    py, abi, plat = parts[-3], parts[-2], parts[-1]
    if plat not in ("any", "win_amd64"):
        return False
    if plat == "win_amd64" and os.name != "nt":
        return False
    ours = "cp%d%d" % sys.version_info[:2]
    if abi == "none" and py.startswith("py"):
        return True
    if abi == "abi3":
        try:
            return int(py[3:]) <= sys.version_info[1] and py[2] == "3"
        except ValueError:
            return False
    return py == ours


def _python():
    from .pyexe import qgis_python
    return qgis_python()


def install_packages(pkgs, progress=lambda done, total, label: None, canceled=lambda: False):
    """Instala las bibliotecas en el Python de QGIS (para el usuario, sin administrador): primero desde el
    respaldo de Owen en GitHub, si no desde PyPI. Nunca cambia numpy. Devuelve (ok, texto, origen)."""
    import subprocess
    import sys
    pkgs = [p for p in pkgs if not package_ready(p)]
    if not pkgs:
        return True, "", "ya instaladas"
    exe = _python()
    if not exe:
        return False, ("No encontré el intérprete de Python de QGIS para instalar bibliotecas. Instálalas a mano: "
                       "%s" % " ".join(pkgs)), "ninguno"
    flags = 0x08000000 if os.name == "nt" else 0
    cons = os.path.join(deps_dir(), "restricciones.txt")
    try:
        import numpy
        with open(cons, "w") as fh:
            fh.write("numpy==%s\n" % numpy.__version__)
    except ImportError:
        open(cons, "w").close()
    base = [exe, "-m", "pip", "install", "--user", "--disable-pip-version-check", "-c", cons]
    errors = []
    if os.name == "nt" and all(p in PACKAGES for p in pkgs):
        folder = deps_dir()
        files = [w for w in WHEELS if _wheel_fits(w)]
        total = len(files)
        try:
            for i, w in enumerate(files):
                dest = os.path.join(folder, w)
                if not (os.path.exists(dest) and os.path.getsize(dest) > 0):
                    _fetch(DEPS_MIRROR % w, dest, lambda d, t, lbl, i=i: progress(i + (d / t if t else 0.5),
                                                                                 total, lbl),
                           canceled, w, raw=True)
                progress(i + 1, total, w)
            proc = subprocess.run(base + ["--no-index", "--find-links", folder] + pkgs, capture_output=True,
                                  text=True, timeout=1800, creationflags=flags)
            if proc.returncode == 0:
                _refresh_path()
                return True, (proc.stdout or "")[-400:], "respaldo"
            errors.append((proc.stderr or proc.stdout or "")[-400:])
        except InterruptedError:
            raise
        except Exception as exc:  # noqa: BLE001 - se intenta con PyPI
            errors.append(str(exc))
    cmd = base + ["--upgrade-strategy", "only-if-needed"] + pkgs
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=1800, creationflags=flags)  # nosec B603
    if proc.returncode != 0 and "externally-managed" in (proc.stderr or "") + (proc.stdout or ""):
        # Linux (Debian/Ubuntu/Fedora): el Python del sistema no deja instalar sin este permiso; con --user
        # las bibliotecas quedan solo en la carpeta del usuario y no tocan las del sistema.
        proc = subprocess.run(cmd + ["--break-system-packages"], capture_output=True, text=True,  # nosec B603
                              timeout=1800, creationflags=flags)
    _refresh_path()
    if proc.returncode == 0:
        return True, (proc.stdout or "")[-400:], "PyPI"
    from .pyexe import pip_hint
    out = (proc.stderr or proc.stdout or "")
    errors.append((pip_hint(out) + " " + out[-600:]).strip())
    return False, " | ".join(errors)[-800:], "ninguno"
    _ = sys  # noqa


def _refresh_path():
    import importlib
    import site
    import sys
    importlib.invalidate_caches()
    if site.getusersitepackages() not in sys.path:
        sys.path.append(site.getusersitepackages())


def install_onnxruntime():
    """Compatibilidad: instala onnxruntime. Devuelve (ok, texto)."""
    ok, text, _origin = install_packages(["onnxruntime"])
    return ok, text


def backup(zip_path):
    """Copia todos los modelos descargados a un .zip (para otra computadora o por si un enlace desaparece)."""
    files = installed()
    if not files:
        raise ValueError("no hay modelos descargados")
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as z:
        for key in files:
            z.write(model_path(key), key + ".onnx")
        z.writestr("LEEME.txt", _credits(files))
    return len(files)


def import_files(paths):
    """Agrega modelos desde archivos .onnx o un .zip de respaldo. Devuelve las claves importadas."""
    done = []
    for p in paths:
        if p.lower().endswith(".zip"):
            with zipfile.ZipFile(p) as z:
                for n in z.namelist():
                    if n.lower().endswith(".onnx"):
                        key = os.path.splitext(os.path.basename(n))[0]
                        with z.open(n) as src, open(model_path(key), "wb") as out:
                            shutil.copyfileobj(src, out)
                        done.append(key)
        elif p.lower().endswith(".onnx"):
            key = os.path.splitext(os.path.basename(p))[0]
            if os.path.abspath(p) != os.path.abspath(model_path(key)):
                shutil.copy2(p, model_path(key))
            done.append(key)
    return done


def _credits(keys):
    lines = ["Modelos de IA geoespacial usados por Owen (complemento de QGIS). Créditos y origen:", ""]
    for k in keys:
        if k in CATALOG:
            name, url, what, who = CATALOG[k]
            lines.append("%s.onnx — %s: %s. Autores: %s. Original: %s" % (k, name, what, who, url))
        else:
            lines.append("%s.onnx — modelo importado por el usuario." % k)
    lines += ["", "Catálogo original: https://qgis-plugin-deepness.readthedocs.io/en/latest/main/main_model_zoo.html"]
    return "\n".join(lines)


def make_task(keys, with_runtime, on_done=None):
    """QgsTask que instala las bibliotecas que falten (onnxruntime, pymupdf, rapidocr) y descarga los modelos
    indicados, en segundo plano."""
    from qgis.core import QgsTask
    flag = getattr(QgsTask, "CanCancel", None) or QgsTask.Flag.CanCancel

    class _Download(QgsTask):
        def __init__(self):
            super().__init__("Owen: modelos de IA geoespacial", flag)
            self.report = []
            self.failed = []
            self.label = ""

        def run(self):
            pkgs = missing_packages() if with_runtime else []
            steps = len(keys) + (1 if pkgs else 0)
            step = 0
            if pkgs:
                self.label = "instalando %s" % ", ".join(pkgs)

                def pprog(done, total, _label):
                    self.setProgress(100.0 * (done / total if total else 0.5) / max(steps, 1))
                try:
                    ok, text, origin = install_packages(pkgs, pprog, self.isCanceled)
                except InterruptedError:
                    return False
                if ok:
                    self.report.append("%s (%s)" % (", ".join(pkgs), origin))
                else:
                    self.failed.append("%s: %s" % (", ".join(pkgs), text[-200:]))
                step += 1
                self.setProgress(100.0 * step / steps)
            for key in keys:
                if self.isCanceled():
                    return False
                self.label = "descargando %s" % key

                def prog(done, total, _label, base=step):
                    frac = done / total if total else 0.5
                    self.setProgress(100.0 * (base + frac) / steps)
                try:
                    _path, origin = download(key, prog, self.isCanceled)
                    self.report.append("%s (%s)" % (key, origin))
                except InterruptedError:
                    return False
                except Exception as exc:  # noqa: BLE001
                    self.failed.append("%s: %s" % (key, exc))
                step += 1
                self.setProgress(100.0 * step / steps)
            return True

        def finished(self, ok):
            if on_done:
                on_done(ok, self.report, self.failed)

    return _Download()
