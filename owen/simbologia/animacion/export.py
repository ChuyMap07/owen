"""Exportar la animación: imágenes numeradas, AVI, MP4 y GIF.

QGIS no trae codificador de video. El AVI (Motion JPEG, el mismo códec que usa ArcGIS Pro) se escribe aquí sin programas
externos. MP4 y GIF necesitan **ffmpeg**, que instala el usuario.
"""

import os
import shutil
import struct
import subprocess
import tempfile

from qgis.PyQt.QtCore import QBuffer, QByteArray, QIODevice, QSettings
from qgis.PyQt.QtGui import QImage

from .model import AnimationError, frame_times
from .i18n import tr

PNG, JPG, AVI, MP4, GIF = "png", "jpg", "avi", "mp4", "gif"
FORMATS = {
    MP4: tr("Video MP4 (necesita ffmpeg)"),
    AVI: tr("Video AVI (sin programas externos)"),
    GIF: tr("GIF animado (necesita ffmpeg)"),
    PNG: tr("Imágenes PNG numeradas"),
    JPG: tr("Imágenes JPG numeradas"),
}
#: Tamaños habituales de video; ArcGIS Pro ofrece ajustes con estos nombres.
SIZES = {
    tr("Borrador · 640 × 360"): (640, 360),
    "HD 720 · 1280 × 720": (1280, 720),
    "HD 1080 · 1920 × 1080": (1920, 1080),
    tr("Cuadrado · 1080 × 1080"): (1080, 1080),
    tr("Vertical · 1080 × 1920"): (1080, 1920),
}
FFMPEG_KEY = "simbologia_avanzada/ffmpeg"
AVI_LIMIT = 1_900_000_000  # el índice de AVI usa enteros de 32 bits


def find_ffmpeg():
    """Ruta de ffmpeg: la que eligió el usuario o la del sistema; ``None`` si no está."""
    chosen = str(QSettings().value(FFMPEG_KEY, "") or "")
    if chosen and os.path.isfile(chosen):
        return chosen
    return shutil.which("ffmpeg")


def set_ffmpeg(path):
    QSettings().setValue(FFMPEG_KEY, path)


def jpeg_bytes(image, quality):
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.convertToFormat(QImage.Format.Format_RGB32).save(buffer, "JPG", quality):
        raise AnimationError(tr("No se pudo comprimir un cuadro en JPG."))
    buffer.close()
    return bytes(data)


class AviWriter:
    """AVI con Motion JPEG. Los tamaños se completan al cerrar."""

    def __init__(self, path, size, fps):
        self.width, self.height = size
        self.fps = fps
        self.index = []
        self.largest = 0
        self.file = open(path, "wb")
        self.file.write(self._header())
        self.start = self.file.tell() - 4  # posición de "movi"

    def _header(self):
        count, biggest = len(self.index), self.largest
        scale = 1000
        rate = int(round(self.fps * scale))
        main = struct.pack("<14I", int(round(1e6 / self.fps)), int(biggest * self.fps), 0, 0x10, count, 0, 1, biggest,
                           self.width, self.height, 0, 0, 0, 0)
        stream = b"vids" + b"MJPG" + struct.pack("<IHH8I4H", 0, 0, 0, 0, scale, rate, 0, count, biggest, 0xFFFFFFFF, 0,
                                                 0, 0, self.width, self.height)
        bitmap = struct.pack("<IiiHH4sIiiII", 40, self.width, self.height, 1, 24, b"MJPG",
                             self.width * self.height * 3, 0, 0, 0, 0)
        streams = _list(b"strl", _chunk(b"strh", stream) + _chunk(b"strf", bitmap))
        header = _list(b"hdrl", _chunk(b"avih", main) + streams)
        movie = 4 + sum(8 + size + size % 2 for _, size in self.index)
        total = 4 + len(header) + 8 + movie + 8 + 16 * count
        return b"RIFF" + struct.pack("<I", total) + b"AVI " + header + b"LIST" + struct.pack("<I", movie) + b"movi"

    def add(self, data):
        offset = self.file.tell() - self.start
        if offset + len(data) > AVI_LIMIT:
            raise AnimationError(tr("El AVI pasaría de 2 GB. Baja la calidad o el tamaño, o usa MP4 o imágenes."))
        self.file.write(_chunk(b"00dc", data))
        self.index.append((offset, len(data)))
        self.largest = max(self.largest, len(data))

    def close(self):
        entries = b"".join(b"00dc" + struct.pack("<III", 0x10, offset, size) for offset, size in self.index)
        self.file.write(_chunk(b"idx1", entries))
        self.file.seek(0)
        self.file.write(self._header())
        self.file.close()


def _chunk(name, data):
    return name + struct.pack("<I", len(data)) + data + b"\0" * (len(data) % 2)


def _list(name, data):
    return b"LIST" + struct.pack("<I", len(data) + 4) + name + data


def ffmpeg_arguments(program, pattern, fps, path, kind, quality):
    command = [program, "-y", "-loglevel", "error", "-framerate", f"{fps:g}", "-i", pattern]
    if kind == GIF:
        command += ["-vf", "split[a][b];[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=sierra2_4a", "-loop", "0"]
    else:
        # yuv420p y dimensiones pares: lo que abren PowerPoint, WhatsApp y los navegadores
        command += ["-vf", "crop=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    "-crf", str(int(round(35 - 0.2 * quality))), "-movflags", "+faststart"]
    return command + [path]


def _run_ffmpeg(command):
    options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
    try:
        result = subprocess.run(command, capture_output=True, stdin=subprocess.DEVNULL, check=False, **options)
    except OSError as error:
        raise AnimationError(tr("No se pudo ejecutar ffmpeg: {error}").format(error=error)) from error
    if result.returncode:
        raise AnimationError(tr("ffmpeg falló: ") + result.stderr.decode("utf-8", "replace").strip()[-400:])


def export(renderer, path, kind, quality=85, progress=None):
    """Escribe la animación y devuelve la ruta creada, o ``None`` si se canceló.

    ``progress(hechos, total)`` devuelve ``False`` para cancelar. Al cancelar o fallar no queda un video a medias;
    en una secuencia se conservan las imágenes ya escritas.
    """
    if kind not in FORMATS:
        raise AnimationError(tr("Formato desconocido: {kind}").format(kind=kind))
    times = frame_times(renderer.animation.duration, renderer.fps)
    program = find_ffmpeg() if kind in (MP4, GIF) else None
    if kind in (MP4, GIF) and not program:
        raise AnimationError(tr("No se encontró ffmpeg. Instálalo o indica dónde está, o exporta AVI o imágenes."))

    def frames():
        for index, time in enumerate(times):
            if progress is not None and progress(index, len(times)) is False:
                return
            yield index, renderer.image_at(time)

    if kind in (PNG, JPG):
        stem = os.path.splitext(path)[0]
        first, done = None, 0
        for index, image in frames():
            name = f"{stem}_{index + 1:05d}.{kind}"
            if not image.save(name, kind.upper(), quality if kind == JPG else -1):
                raise AnimationError(tr("No se pudo escribir {name}.").format(name=name))
            first, done = first or name, done + 1
        return first if done == len(times) else None

    folder = tempfile.mkdtemp(prefix=".animacion_", dir=os.path.dirname(os.path.abspath(path)))
    partial = os.path.join(folder, "video." + kind)
    try:
        done = 0
        if kind == AVI:
            writer = AviWriter(partial, (renderer.size.width(), renderer.size.height()), renderer.fps)
            try:
                for _, image in frames():
                    writer.add(jpeg_bytes(image, quality))
                    done += 1
            finally:
                writer.close()
        else:
            for index, image in frames():
                if not image.save(os.path.join(folder, f"{index + 1:05d}.png"), "PNG", 90):
                    raise AnimationError(tr("No se pudo escribir un cuadro temporal. ¿Hay espacio en el disco?"))
                done += 1
        if done < len(times):
            return None
        if kind != AVI:
            _run_ffmpeg(ffmpeg_arguments(program, os.path.join(folder, "%05d.png"), renderer.fps, partial, kind, quality))
        os.replace(partial, path)
        return path
    finally:
        shutil.rmtree(folder, ignore_errors=True)
