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


def _pen(color, width=1.75):
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    return pen


def _icon(draw, color, size=20, hover=None):
    """QIcon nítido (1× y 2×). Con `hover`, el modo Activo (al pasar el ratón) se dibuja en ese color."""
    from qgis.PyQt.QtGui import QIcon as _QIcon
    icon = _QIcon()
    active = getattr(getattr(_QIcon, "Mode", _QIcon), "Active")
    normal = getattr(getattr(_QIcon, "Mode", _QIcon), "Normal")
    for mode, ink in ((normal, color), (active, hover or color)):
        for scale in (1.0, 2.0):
            pix, p = _canvas(size, scale)
            p.setPen(_pen(ink))
            p.setBrush(Qt.BrushStyle.NoBrush)
            draw(p)
            p.end()
            icon.addPixmap(pix, mode)
    return icon


def flow_icon(color, size=20, hover=None):
    def draw(p):
        for x, y in ((3, 3), (15, 15)):
            p.drawRoundedRect(QRectF(x, y, 6, 6), 1.5, 1.5)
        p.drawLine(QPointF(6, 9), QPointF(6, 18))
        p.drawLine(QPointF(6, 18), QPointF(15, 18))
        p.drawLine(QPointF(9, 6), QPointF(18, 6))
        p.drawLine(QPointF(18, 6), QPointF(18, 11))
    return _icon(draw, color, size, hover)


def mic_icon(color, size=20, hover=None):
    """Micrófono de línea (cápsula, arco y pie), como el de Claude."""
    def draw(p):
        p.drawRoundedRect(QRectF(9, 3, 6, 11), 3, 3)
        arc = QPainterPath()
        arc.moveTo(5.5, 11)
        arc.cubicTo(5.5, 15, 8.5, 17.5, 12, 17.5)
        arc.cubicTo(15.5, 17.5, 18.5, 15, 18.5, 11)
        p.drawPath(arc)
        p.drawLine(QPointF(12, 17.5), QPointF(12, 21))
    return _icon(draw, color, size, hover)


def gear_icon(color, size=20, hover=None):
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
    return _icon(draw, color, size, hover)


def new_chat_icon(color, size=20, hover=None):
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
    return _icon(draw, color, size, hover)


def extensions_icon(color, size=20, hover=None):
    """Tres piezas y un signo de suma."""
    def draw(p):
        for x, y in ((3, 3), (3, 14), (14, 14)):
            p.drawRoundedRect(QRectF(x, y, 7, 7), 1.5, 1.5)
        p.drawLine(QPointF(14, 6.5), QPointF(21, 6.5))
        p.drawLine(QPointF(17.5, 3), QPointF(17.5, 10))
    return _icon(draw, color, size, hover)


def globe_icon(color, size=20, hover=None):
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
    return _icon(draw, color, size, hover)


def close_icon(color, size=20, hover=None):
    def draw(p):
        p.drawLine(QPointF(6.5, 6.5), QPointF(17.5, 17.5))
        p.drawLine(QPointF(17.5, 6.5), QPointF(6.5, 17.5))
    return _icon(draw, color, size, hover)


def text_color(widget):
    """Color del texto del tema actual (claro u oscuro)."""
    try:
        from qgis.PyQt.QtGui import QPalette
        role = QPalette.ColorRole.WindowText if hasattr(QPalette, "ColorRole") else QPalette.WindowText
        return widget.palette().color(role).name()
    except Exception:  # noqa: BLE001
        return "#6b7280"


def thumbs_up_icon(color, size=20, hover=None):
    def draw(p):
        p.drawRoundedRect(QRectF(3, 10, 4, 10), 1, 1)
        hand = QPainterPath()
        hand.moveTo(7, 11)
        hand.lineTo(10.5, 4.2)
        hand.quadTo(12.8, 3.6, 13.2, 6)
        hand.lineTo(12.4, 9.5)
        hand.lineTo(18.4, 9.5)
        hand.quadTo(20.6, 9.8, 20.2, 12)
        hand.lineTo(18.6, 18.4)
        hand.quadTo(18.1, 20, 16.4, 20)
        hand.lineTo(7, 20)
        p.drawPath(hand)
    return _icon(draw, color, size, hover)


def thumbs_down_icon(color, size=20, hover=None):
    def draw(p):
        p.translate(0, 24)
        p.scale(1, -1)
        p.drawRoundedRect(QRectF(3, 10, 4, 10), 1, 1)
        hand = QPainterPath()
        hand.moveTo(7, 11)
        hand.lineTo(10.5, 4.2)
        hand.quadTo(12.8, 3.6, 13.2, 6)
        hand.lineTo(12.4, 9.5)
        hand.lineTo(18.4, 9.5)
        hand.quadTo(20.6, 9.8, 20.2, 12)
        hand.lineTo(18.6, 18.4)
        hand.quadTo(18.1, 20, 16.4, 20)
        hand.lineTo(7, 20)
        p.drawPath(hand)
    return _icon(draw, color, size, hover)


def speaker_icon(color, size=20, hover=None):
    def draw(p):
        body = QPainterPath()
        body.moveTo(4, 9.5)
        body.lineTo(7.5, 9.5)
        body.lineTo(12, 5.5)
        body.lineTo(12, 18.5)
        body.lineTo(7.5, 14.5)
        body.lineTo(4, 14.5)
        body.closeSubpath()
        p.drawPath(body)
        p.drawArc(QRectF(11, 8.5, 6, 7), -60 * 16, 120 * 16)
        p.drawArc(QRectF(10.5, 5.5, 10, 13), -60 * 16, 120 * 16)
    return _icon(draw, color, size, hover)


def copy_icon(color, size=20, hover=None):
    def draw(p):
        p.drawRoundedRect(QRectF(8.5, 8.5, 11.5, 11.5), 2.2, 2.2)
        back = QPainterPath()
        back.moveTo(15.5, 8.5)
        back.lineTo(15.5, 6)
        back.quadTo(15.5, 4, 13.5, 4)
        back.lineTo(6, 4)
        back.quadTo(4, 4, 4, 6)
        back.lineTo(4, 13.5)
        back.quadTo(4, 15.5, 6, 15.5)
        back.lineTo(8.5, 15.5)
        p.drawPath(back)
    return _icon(draw, color, size, hover)


def check_icon(color, size=20, hover=None):
    def draw(p):
        path = QPainterPath()
        path.moveTo(5, 12.5)
        path.lineTo(9.5, 17)
        path.lineTo(19, 7)
        p.drawPath(path)
    return _icon(draw, color, size, hover)


def clip_icon(color, size=20, hover=None):
    """Adjuntar: clip."""
    def draw(p):
        path = QPainterPath()
        path.moveTo(16.5, 7.5)
        path.lineTo(9.2, 14.8)
        path.quadTo(8, 16.3, 9.4, 17.6)
        path.quadTo(10.8, 18.8, 12.2, 17.5)
        path.lineTo(19.2, 10.5)
        path.quadTo(21.9, 7.6, 19.3, 5)
        path.quadTo(16.6, 2.4, 13.8, 5.2)
        path.lineTo(6.4, 12.6)
        path.quadTo(2.6, 16.6, 6.2, 20.1)
        path.quadTo(9.8, 23.4, 13.6, 19.6)
        path.lineTo(19.5, 13.7)
        p.drawPath(path)
    return _icon(draw, color, size, hover)


def arrow_up_icon(color, size=20, hover=None):
    def draw(p):
        p.setPen(_pen(p.pen().color(), 2.2))
        p.drawLine(QPointF(12, 19), QPointF(12, 5.5))
        p.drawLine(QPointF(6.5, 11), QPointF(12, 5.5))
        p.drawLine(QPointF(17.5, 11), QPointF(12, 5.5))
    return _icon(draw, color, size, hover)


def stop_icon(color, size=20, hover=None):
    def draw(p):
        p.setBrush(QColor(p.pen().color()))
        p.drawRoundedRect(QRectF(7, 7, 10, 10), 2, 2)
    return _icon(draw, color, size, hover)


def chevron_down_icon(color, size=20, hover=None):
    def draw(p):
        p.drawLine(QPointF(7, 10), QPointF(12, 15))
        p.drawLine(QPointF(17, 10), QPointF(12, 15))
    return _icon(draw, color, size, hover)


def chevron_right_icon(color, size=20, hover=None):
    def draw(p):
        p.drawLine(QPointF(10, 7), QPointF(15, 12))
        p.drawLine(QPointF(10, 17), QPointF(15, 12))
    return _icon(draw, color, size, hover)


def sparkle_icon(color, size=20, hover=None):
    """Destello de cuatro puntas (modo Acciones y selector del modelo)."""
    def draw(p):
        path = QPainterPath()
        path.moveTo(12, 3)
        path.quadTo(13, 11, 21, 12)
        path.quadTo(13, 13, 12, 21)
        path.quadTo(11, 13, 3, 12)
        path.quadTo(11, 11, 12, 3)
        p.drawPath(path)
    return _icon(draw, color, size, hover)


def help_icon(color, size=20, hover=None):
    def draw(p):
        p.drawEllipse(QPointF(12, 12), 9, 9)
        q = QPainterPath()
        q.moveTo(9.3, 9.4)
        q.quadTo(9.6, 6.8, 12.2, 6.8)
        q.quadTo(14.8, 7, 14.8, 9.4)
        q.quadTo(14.6, 11.2, 12.2, 12.3)
        q.lineTo(12.1, 13.8)
        p.drawPath(q)
        p.drawPoint(QPointF(12.1, 17))
    return _icon(draw, color, size, hover)


def code_icon(color, size=20, hover=None):
    def draw(p):
        p.drawLine(QPointF(8, 7), QPointF(3.5, 12))
        p.drawLine(QPointF(3.5, 12), QPointF(8, 17))
        p.drawLine(QPointF(16, 7), QPointF(20.5, 12))
        p.drawLine(QPointF(20.5, 12), QPointF(16, 17))
        p.drawLine(QPointF(13.5, 5), QPointF(10.5, 19))
    return _icon(draw, color, size, hover)


def table_icon(color, size=20, hover=None):
    def draw(p):
        p.drawRoundedRect(QRectF(3.5, 4.5, 17, 15), 2, 2)
        p.drawLine(QPointF(3.5, 9.5), QPointF(20.5, 9.5))
        p.drawLine(QPointF(3.5, 14.5), QPointF(20.5, 14.5))
        p.drawLine(QPointF(10, 9.5), QPointF(10, 19.5))
    return _icon(draw, color, size, hover)


def alert_icon(color, size=20, hover=None):
    def draw(p):
        tri = QPainterPath()
        tri.moveTo(12, 3.8)
        tri.lineTo(21, 19.5)
        tri.lineTo(3, 19.5)
        tri.closeSubpath()
        p.drawPath(tri)
        p.drawLine(QPointF(12, 9.5), QPointF(12, 14))
        p.drawPoint(QPointF(12, 16.8))
    return _icon(draw, color, size, hover)


def eye_icon(color, size=20, hover=None):
    """Modelo de visión."""
    def draw(p):
        eye = QPainterPath()
        eye.moveTo(2.5, 12)
        eye.quadTo(12, 3, 21.5, 12)
        eye.quadTo(12, 21, 2.5, 12)
        p.drawPath(eye)
        p.drawEllipse(QPointF(12, 12), 3, 3)
    return _icon(draw, color, size, hover)


def wave_icon(color, size=20, hover=None):
    """Voz: ondas de sonido."""
    def draw(p):
        for x, h in ((5, 4), (8.5, 9), (12, 14), (15.5, 9), (19, 4)):
            p.drawLine(QPointF(x, 12 - h / 2.0), QPointF(x, 12 + h / 2.0))
    return _icon(draw, color, size, hover)


def folder_icon(color, size=20, hover=None):
    def draw(p):
        path = QPainterPath()
        path.moveTo(3.5, 7)
        path.quadTo(3.5, 5, 5.5, 5)
        path.lineTo(9.5, 5)
        path.lineTo(11.5, 7.5)
        path.lineTo(18.5, 7.5)
        path.quadTo(20.5, 7.5, 20.5, 9.5)
        path.lineTo(20.5, 17)
        path.quadTo(20.5, 19, 18.5, 19)
        path.lineTo(5.5, 19)
        path.quadTo(3.5, 19, 3.5, 17)
        path.closeSubpath()
        p.drawPath(path)
    return _icon(draw, color, size, hover)


MODE_ICONS = {"✦": sparkle_icon, "?": help_icon, "</>": code_icon, "⊞": table_icon, "!": alert_icon}


def mode_icon(symbol, color, size=16, hover=None):
    """Icono de línea para el símbolo de un modo de Owen (modes.MODES[...]['icon'])."""
    return MODE_ICONS.get(symbol, sparkle_icon)(color, size, hover)

