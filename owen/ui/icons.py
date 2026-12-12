"""Iconos de línea dibujados con QPainter (nítidos a cualquier tamaño, del color del texto del tema)."""

import math

from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _canvas(size, scale):
    pix = QPixmap(int(size * scale), int(size * scale))
    pix.setDevicePixelRatio(scale)
    pix.fill(QColor(0, 0, 0, 0))
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.scale(size / 24.0, size / 24.0)          # se dibuja en una caja de 24 × 24
    return pix, p


def _pen(color, width=1.8):
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _icon(draw, color, size=20):
    icon = QIcon()
    for scale in (1.0, 2.0):
        pix, p = _canvas(size, scale)
        p.setPen(_pen(color))
        p.setBrush(Qt.BrushStyle.NoBrush)
        draw(p)
        p.end()
        icon.addPixmap(pix)
    return icon


def mic_icon(color, size=20):
    """Micrófono de línea (cápsula, arco y pie), como el de Claude."""
    def draw(p):
        p.drawRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
        arc = QPainterPath()
        arc.moveTo(5.5, 11)
        arc.cubicTo(5.5, 15, 8.5, 17.5, 12, 17.5)
        arc.cubicTo(15.5, 17.5, 18.5, 15, 18.5, 11)
        p.drawPath(arc)
        p.drawLine(QPointF(12, 17.5), QPointF(12, 21))
    return _icon(draw, color, size)


def gear_icon(color, size=20):
    """Tuerca de configuración: rueda con 8 dientes y un hueco al centro."""
    def draw(p):
        path = QPainterPath()
        teeth, r_out, r_in = 8, 9.6, 7.4
        pts = []
        for i in range(teeth * 4):
            a = (i / (teeth * 4.0)) * 2 * math.pi - math.pi / 2
            r = r_out if i % 4 in (1, 2) else r_in
            pts.append(QPointF(12 + r * math.cos(a), 12 + r * math.sin(a)))
        path.moveTo(pts[0])
        for pt in pts[1:]:
            path.lineTo(pt)
        path.closeSubpath()
        p.drawPath(path)
        p.drawEllipse(QPointF(12, 12), 3.0, 3.0)
    return _icon(draw, color, size)


def new_chat_icon(color, size=20):
    """Nueva conversación: hoja con un lápiz."""
    def draw(p):
        sheet = QPainterPath()
        sheet.moveTo(11, 4)
        sheet.lineTo(6, 4)
        sheet.quadTo(4, 4, 4, 6)
        sheet.lineTo(4, 18)
        sheet.quadTo(4, 20, 6, 20)
        sheet.lineTo(18, 20)
        sheet.quadTo(20, 20, 20, 18)
        sheet.lineTo(20, 13)
        p.drawPath(sheet)
        pencil = QPainterPath()
        pencil.moveTo(17.5, 3.5)
        pencil.lineTo(20.5, 6.5)
        pencil.lineTo(12, 15)
        pencil.lineTo(8.5, 15.5)
        pencil.lineTo(9, 12)
        pencil.closeSubpath()
        p.drawPath(pencil)
    return _icon(draw, color, size)


def globe_icon(color, size=20):
    """Fuentes de datos: globo con meridiano y paralelos, y una flecha de descarga."""
    def draw(p):
        p.drawEllipse(QPointF(11, 11), 8, 8)
        p.drawEllipse(QRectF(7.6, 3, 6.8, 16))
        p.drawLine(QPointF(3, 11), QPointF(19, 11))
        p.drawLine(QPointF(4.2, 7), QPointF(17.8, 7))
        p.drawLine(QPointF(4.2, 15), QPointF(17.8, 15))
        p.setBrush(QColor(0, 0, 0, 0))
        p.drawLine(QPointF(19, 15.5), QPointF(19, 21.5))
        p.drawLine(QPointF(16.6, 19.2), QPointF(19, 21.5))
        p.drawLine(QPointF(21.4, 19.2), QPointF(19, 21.5))
    return _icon(draw, color, size)


def close_icon(color, size=20):
    def draw(p):
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    return _icon(draw, color, size)


def text_color(widget):
    """Color del texto del tema actual (claro u oscuro)."""
    try:
        from qgis.PyQt.QtGui import QPalette
        role = QPalette.ColorRole.WindowText if hasattr(QPalette, "ColorRole") else QPalette.WindowText
        return widget.palette().color(role).name()
    except Exception:  # noqa: BLE001
        return "#6b7280"
