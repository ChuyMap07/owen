"""Texturas propias, calculadas con ruido: papel, acuarela, tinta punteada, madera y oleaje.

Cada una es un mosaico PNG sin costuras con transparencia, incrustado en el símbolo (``base64:``): el proyecto se
ve igual en otra computadora y sin el plugin. No se usa ninguna imagen de terceros.
"""

from functools import lru_cache

import numpy as np
from qgis.PyQt.QtCore import QBuffer, QByteArray, QIODevice
from qgis.PyQt.QtGui import QColor, QImage
from ..i18n import tr

SIZE = 192


def _noise(seed, exponent, stretch=1.0, size=SIZE):
    """Ruido periódico entre 0 y 1; ``exponent`` mayor = manchas más grandes; ``stretch`` alarga en horizontal."""
    frequency = np.fft.fftfreq(size) * size
    fx, fy = np.meshgrid(frequency * stretch, frequency)
    radius = np.hypot(fx, fy)
    radius[0, 0] = 1.0
    spectrum = np.fft.fft2(np.random.default_rng(seed).normal(size=(size, size))) * radius ** -exponent
    spectrum[0, 0] = 0.0
    field = np.real(np.fft.ifft2(spectrum))
    order = np.empty(field.size)
    order[np.argsort(field, axis=None)] = np.linspace(0.0, 1.0, field.size)  # reparto uniforme de tonos
    return order.reshape(field.shape)


def _encode(red, green, blue, alpha):
    """Matrices 0-255 → ``base64:…`` con un PNG."""
    shape = np.shape(alpha)
    pixels = np.empty(shape + (4,), dtype=np.uint8)
    for index, channel in enumerate((red, green, blue, alpha)):
        pixels[..., index] = np.clip(np.round(channel), 0, 255)
    data = pixels.tobytes()
    image = QImage(data, shape[1], shape[0], shape[1] * 4, QImage.Format.Format_RGBA8888)
    content = QByteArray()
    buffer = QBuffer(content)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    if not image.save(buffer, "PNG"):
        raise RuntimeError(tr("No se pudo crear la textura."))
    buffer.close()
    return "base64:" + bytes(content.toBase64()).decode("ascii")


def _tinted(color, alpha):
    color = QColor(color)
    return _encode(color.red(), color.green(), color.blue(), alpha)


@lru_cache(maxsize=4)
def paper():
    """Grano de papel: luces blancas y sombras negras tenues, para poner encima de cualquier color."""
    grain = 0.6 * _noise(1, 0.9) + 0.4 * _noise(2, 0.2, stretch=0.3)
    relief = grain - np.roll(grain, (1, 1), (0, 1)) + 0.25 * (grain - 0.5)  # luz desde arriba a la izquierda
    tone = np.where(relief > 0, 255.0, 0.0)
    return _encode(tone, tone, tone, np.minimum(np.abs(relief) * 90.0, 36.0))


@lru_cache(maxsize=32)
def watercolor(color):
    """Aguada: pigmento irregular con bordes de secado."""
    wash = _noise(5, 1.7)
    edges = np.exp(-((wash % 0.34 - 0.03) / 0.03) ** 2)
    return _tinted(color, 40 + 120 * wash + 35 * edges + 25 * _noise(6, 0.5))


@lru_cache(maxsize=64)
def stipple(color, density):
    """Puntos de tinta de tamaño y forma irregulares; ``density`` = puntos por mosaico."""
    random = np.random.default_rng(int(density))
    rows, columns = np.mgrid[0:SIZE, 0:SIZE]
    points = []
    for _index in range(int(density)):  # el mejor de varios candidatos: separados, sin cuadrícula
        candidates = random.uniform(0, SIZE, (12, 2))
        if points:
            gap = np.abs(candidates[:, None] - np.array(points)[None])
            gap = np.minimum(gap, SIZE - gap)
            candidates = candidates[[np.argmax((gap ** 2).sum(axis=2).min(axis=1))]]
        points.append(candidates[0])
    wobble = (_noise(9, 0.8) - 0.5) * 1.6
    alpha = np.zeros((SIZE, SIZE))
    for row, column in points:
        dy, dx = np.abs(rows - row), np.abs(columns - column)
        distance = np.hypot(np.minimum(dy, SIZE - dy), np.minimum(dx, SIZE - dx)) + wobble
        alpha = np.maximum(alpha, np.clip(random.uniform(1.6, 3.2) - distance + 0.5, 0, 1) * random.uniform(190, 255))
    return _tinted(color, alpha)


@lru_cache(maxsize=32)
def wood(color):
    """Vetas de madera entintada: rayas horizontales onduladas."""
    rows = np.arange(SIZE)[:, None] / SIZE
    bend = _noise(12, 2.2, stretch=0.6)
    grain = 0.5 + 0.5 * np.sin(2 * np.pi * (22 * rows + 1.6 * bend))
    ink = np.clip((grain - 0.32 + 0.35 * (_noise(13, 0.6, stretch=0.12) - 0.5)) * 4, 0, 1)
    return _tinted(color, 255 * ink)


@lru_cache(maxsize=32)
def waves(color):
    """Franjas onduladas que van de opacas a transparentes, como un oleaje."""
    rows, columns = np.mgrid[0:SIZE, 0:SIZE] / SIZE
    phase = 6 * rows + 0.28 * np.sin(2 * np.pi * 4 * columns) + 0.12 * np.sin(2 * np.pi * (2 * columns + rows))
    return _tinted(color, 200 * (phase % 1.0) ** 1.5)
