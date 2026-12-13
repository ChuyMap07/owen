"""Logos de las fuentes de datos como «tarjetas»: rectángulo redondeado claro, el logo recortado a su parte visible
y centrado con margen, y dibujado a la resolución real de la pantalla (devicePixelRatio). Así se ve nítido con el
escalado de Windows (125 %, 150 %…) en vez de estirar una imagen pequeña.

Acepta SVG (se dibuja como vector) o PNG (se recorta el margen transparente). Las tarjetas se guardan en caché.
"""

import os

from qgis.PyQt.QtCore import QRectF, QSize, Qt
from qgis.PyQt.QtGui import QColor, QImage, QPainter, QPainterPath, QPixmap

LOGOS = os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "sources")
GROUND = QColor(250, 250, 251)
EDGE = QColor(0, 0, 0, 30)
_cache = {}


def screen_ratio(widget=None):
    """Píxeles físicos por píxel lógico (1.25 con escalado de 125 %, 2 en pantallas retina…)."""
    try:
        if widget is not None and hasattr(widget, "devicePixelRatioF"):
            r = float(widget.devicePixelRatioF())
            if r > 0:
                return r
        from qgis.PyQt.QtWidgets import QApplication
        screen = QApplication.primaryScreen()
        return float(screen.devicePixelRatio()) if screen else 1.0
    except Exception:  # noqa: BLE001
        return 1.0


def logo_path(key):
    for ext in (".svg", ".png"):
        path = os.path.join(LOGOS, key + ext)
        if os.path.isfile(path):
            return path
    return None


def _visible_box(image):
    """Rectángulo con tinta (alfa > 20) de una imagen; None si está vacía."""
    img = image.convertToFormat(QImage.Format.Format_ARGB32)
    small = img.scaled(min(img.width(), 160), min(img.height(), 160), Qt.AspectRatioMode.KeepAspectRatio,
                       Qt.TransformationMode.SmoothTransformation)
    left, top, right, bottom = small.width(), small.height(), -1, -1
    for y in range(small.height()):
        for x in range(small.width()):
            if QColor.fromRgba(small.pixel(x, y)).alpha() > 20:
                left, right = min(left, x), max(right, x)
                top, bottom = min(top, y), max(bottom, y)
    if right < 0:
        return None
    kx, ky = img.width() / float(small.width()), img.height() / float(small.height())
    x0, y0 = max(0, int((left - 1) * kx)), max(0, int((top - 1) * ky))
    x1, y1 = min(img.width(), int((right + 2) * kx)), min(img.height(), int((bottom + 2) * ky))
    return x0, y0, x1 - x0, y1 - y0


def _art(path, box_w, box_h, ratio):
    """El logo como QImage de, a lo más, box_w × box_h píxeles lógicos (a resolución física)."""
    pw, ph = max(1, int(box_w * ratio)), max(1, int(box_h * ratio))
    if path.lower().endswith(".svg"):
        from qgis.PyQt.QtSvg import QSvgRenderer
        ren = QSvgRenderer(path)
        size = ren.defaultSize()
        if size.isEmpty():
            size = QSize(100, 40)
        scale = min(pw / float(size.width()), ph / float(size.height()))
        w, h = max(1, int(size.width() * scale)), max(1, int(size.height() * scale))
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        ren.render(p, QRectF(0, 0, w, h))
        p.end()
        return img
    img = QImage(path)
    if img.isNull():
        return None
    box = _visible_box(img)
    if box:
        img = img.copy(*box)
    return img.scaled(pw, ph, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)


def logo_card(key, width, height, ratio=1.0, radius=None, ground=GROUND, inset=0.16):
    """Tarjeta del logo (QPixmap con devicePixelRatio). None si no hay archivo del logo."""
    path = logo_path(key)
    if not path:
        return None
    ratio = max(1.0, float(ratio or 1.0))
    ckey = (path, int(width), int(height), round(ratio, 2), radius, ground.rgba(), inset)
    if ckey in _cache:
        return _cache[ckey]
    pix = QPixmap(int(round(width * ratio)), int(round(height * ratio)))
    pix.setDevicePixelRatio(ratio)
    pix.fill(Qt.GlobalColor.transparent)
    r = radius if radius is not None else min(height, width) * 0.24
    shape = QPainterPath()
    shape.addRoundedRect(QRectF(0.5, 0.5, width - 1, height - 1), r, r)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    p.fillPath(shape, ground)
    pad = min(width, height) * inset
    pad_x = max(pad, width * 0.11)          # los logos anchos no tocan los lados
    art = _art(path, width - 2 * pad_x, height - 2 * pad, ratio)
    if art is not None and not art.isNull():
        aw, ah = art.width() / ratio, art.height() / ratio
        p.setClipPath(shape)
        p.drawImage(QRectF((width - aw) / 2.0, (height - ah) / 2.0, aw, ah), art)
        p.setClipping(False)
    p.setPen(EDGE)
    p.drawPath(shape)
    p.end()
    _cache[ckey] = pix
    return pix
