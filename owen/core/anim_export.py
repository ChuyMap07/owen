"""Guardar cuadros como GIF o video MP4 (2.55.0). Puro: recibe pixeles RGB, no usa QGIS.

GIF: con Pillow (lo trae QGIS en Windows y macOS) y, si falta, con ffmpeg. MP4 (H.264, el que aceptan WhatsApp, Instagram y
PowerPoint): ffmpeg, un programa libre. Se usa el que ya tenga la computadora; si no hay, se baja UNA vez el del paquete
imageio-ffmpeg de PyPI (20 a 65 MB según el sistema), verificado con SHA-256, a la carpeta de datos de Owen.
"""

import os
import platform
import shutil
import subprocess  # nosec B404 - sólo ejecuta ffmpeg, sin shell y con argumentos propios
import sys
import tempfile
import zipfile
import zlib

VERSION = "0.8.2"
_BASE = "https://files.pythonhosted.org/packages/"
# sistema → (archivo, SHA-256, MB)
WHEELS = {
    "win_amd64": (_BASE + "d9/07/73b19acba7237928a8199c5526d9370b842bf51db457c4cbe835d7d2b9cd/"
                  "imageio_ffmpeg-0.8.2-py3-none-win_amd64.whl",
                  "c5d528e1daa9c17c71d7a600c31e1a0983ca739a20dd014159b2b7431b0b1ea7", 39),
    "win_arm64": (_BASE + "7f/d3/577da0f5ad1f7baec1e7c2052bf6a837de4799b634754a36374348da0184/"
                  "imageio_ffmpeg-0.8.2-py3-none-win_arm64.whl",
                  "bfff5584740caa1e84375f53d3e7dc2dd12051d5c56e3bc3611c76c6e2300c76", 38),
    "mac_x86_64": (_BASE + "9a/ba/3fec33193ac1ac28eb1a096d753955fa1db6cb09affc9eb935f3f6abbb2f/"
                   "imageio_ffmpeg-0.8.2-py3-none-macosx_10_13_x86_64.whl",
                   "f9cbd6416cf0238f0e94167d91b3326b22d4588eeae1fd788c2e7cac9fc0c7c5", 27),
    "mac_arm64": (_BASE + "dc/4d/6dd3d55215c69761ffcdd5042ac761cc8b70f2777f363e0e7850336523d0/"
                  "imageio_ffmpeg-0.8.2-py3-none-macosx_12_0_arm64.whl",
                  "113f7c0b6ea4bbc67005ddb0d8b63ed27a35b01c13c79ea9c459442f627aa4f3", 23),
    "linux_x86_64": (_BASE + "5d/14/3b70aad546d18016d41ab45f41046ea0ab857a9b353fdf12f3f07a7a6f15/"
                     "imageio_ffmpeg-0.8.2-py3-none-manylinux_2_28_x86_64.whl",
                     "4749aa8d7c46c0c194373e97d0dba0b8cee66cd1c4fcea84a91ac37d46f79dc1", 68),
    "linux_aarch64": (_BASE + "1f/bb/215ed2738b3bc7ecfd2021d6017fcecfdd596615ff2ee4316e04ddd34868/"
                      "imageio_ffmpeg-0.8.2-py3-none-manylinux_2_28_aarch64.whl",
                      "adc2265a001ea60b92b11898c01e47a4d1f3ff8443d7d5992c8e907dbfe8da92", 61),
}


class ExportError(Exception):
    pass


def system_key():
    arch = platform.machine().lower()
    arm = arch in ("arm64", "aarch64")
    if sys.platform.startswith("win"):
        return "win_arm64" if arm else "win_amd64"
    if sys.platform == "darwin":
        return "mac_arm64" if arm else "mac_x86_64"
    return "linux_aarch64" if arm else "linux_x86_64"


def find_ffmpeg(folder):
    """Ruta de un ffmpeg que ya esté en la computadora (el del sistema o el que bajó Owen), o None."""
    name = "ffmpeg.exe" if sys.platform.startswith("win") else "ffmpeg"
    own = os.path.join(folder, name)
    if os.path.isfile(own):
        return own
    return shutil.which("ffmpeg")


def install_ffmpeg(folder, progress=None, canceled=None):
    """Baja y prepara ffmpeg. Devuelve su ruta."""
    from ..installer.manager import download
    url, sha, _mb = WHEELS[system_key()]
    wheel = os.path.join(folder, "ffmpeg-%s.whl" % VERSION)
    download(url, wheel, progress=progress, should_cancel=canceled, sha256=sha, label="ffmpeg")
    out = os.path.join(folder, "ffmpeg.exe" if sys.platform.startswith("win") else "ffmpeg")
    with zipfile.ZipFile(wheel) as zf:
        inner = [n for n in zf.namelist() if "/binaries/ffmpeg" in n]
        if not inner:
            raise ExportError("El paquete de ffmpeg no trae el programa.")
        with zf.open(inner[0]) as src, open(out + ".part", "wb") as dst:
            shutil.copyfileobj(src, dst)
    os.chmod(out + ".part", 0o755)  # nosec B103 - tiene que poder ejecutarse
    os.replace(out + ".part", out)
    os.remove(wheel)
    return out


def _hidden():
    """En Windows ffmpeg abriría una ventana negra; en Linux y macOS no debe usar las bibliotecas que trae QGIS."""
    if sys.platform.startswith("win"):
        return {"creationflags": 0x08000000}
    return {"env": {k: v for k, v in os.environ.items() if not k.startswith(("LD_LIBRARY_PATH", "DYLD_"))}}


class FFmpegWriter:
    """Recibe cuadros RGB de `size` y los pasa a ffmpeg conforme se dibujan (no se guardan en memoria)."""

    def __init__(self, exe, path, size, seconds):
        self.path, self.size = path, size
        self.part = path + ".part"
        w, h = size
        rate = "%.6f" % (1.0 / seconds)
        cmd = [exe, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (w, h),
               "-framerate", rate, "-i", "-"]
        if path.lower().endswith(".gif"):
            cmd += ["-filter_complex", "split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=none",
                    "-loop", "0", "-f", "gif"]
        else:
            fps = 30 if seconds >= 1 / 30.0 else 60
            cmd += ["-an", "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(fps),
                    "-movflags", "+faststart", "-f", "mp4"]
        self.log = tempfile.TemporaryFile()
        self.proc = subprocess.Popen(cmd + [self.part], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,  # nosec B603
                                     stderr=self.log, **_hidden())

    def add(self, rgb, times=1):
        try:
            for _i in range(times):
                self.proc.stdin.write(rgb)
        except OSError:
            self.close()                                     # cuenta por qué se detuvo ffmpeg

    def close(self):
        try:
            self.proc.stdin.close()
        except OSError:
            pass
        code = self.proc.wait()
        self.log.seek(0)
        text = self.log.read().decode("utf-8", "replace").strip()
        self.log.close()
        if code != 0:
            self._drop()
            raise ExportError("ffmpeg no pudo crear el archivo: %s" % (text.splitlines() or ["código %d" % code])[-1][:200])
        os.replace(self.part, self.path)

    def abort(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        self.log.close()
        self._drop()

    def _drop(self):
        try:
            os.remove(self.part)
        except OSError:
            pass


class PillowGif:
    """GIF con una sola paleta para todos los cuadros: así los colores de los datos no parpadean."""

    def __init__(self, path, size, seconds, smooth=False):
        self.path, self.size, self.seconds, self.smooth = path, size, seconds, smooth
        self.rows = []

    def add(self, rgb, times=1):
        self.rows.append((zlib.compress(bytes(rgb), 1), times))

    def _image(self, i):
        from PIL import Image
        return Image.frombytes("RGB", self.size, zlib.decompress(self.rows[i][0]))

    def close(self):
        from PIL import Image
        n = len(self.rows)
        picks = sorted({int(round(i * (n - 1) / 5.0)) for i in range(6)} if n > 1 else {0})
        w, h = self.size
        sheet = Image.new("RGB", (w, h * len(picks)))
        for i, k in enumerate(picks):
            sheet.paste(self._image(k), (0, i * h))
        # sin las vueltas de k-means los degradados suaves (la costa, el relieve) se tiñen de otro color
        palette = sheet.reduce(2).quantize(colors=255, method=getattr(Image, "Quantize", Image).MEDIANCUT, kmeans=3)
        dither = getattr(Image, "Dither", Image)
        dither = dither.FLOYDSTEINBERG if self.smooth else dither.NONE

        def frame(i):
            return self._image(i).quantize(palette=palette, dither=dither)
        times = [max(20, int(round(self.seconds * 100)) * 10) * t for _z, t in self.rows]
        part = self.path + ".part"
        try:
            frame(0).save(part, format="GIF", save_all=True, append_images=(frame(i) for i in range(1, n)),
                          duration=times, loop=0, disposal=1, optimize=False)
            os.replace(part, self.path)
        finally:
            self.abort()

    def abort(self):
        self.rows = []
        try:
            os.remove(self.path + ".part")
        except OSError:
            pass


def has_pillow():
    try:
        from PIL import Image  # noqa: F401
        return True
    except ImportError:
        return False
