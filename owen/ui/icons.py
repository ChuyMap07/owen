"""Iconos de línea dibujados con QPainter (nítidos a cualquier tamaño, del color del texto del tema)."""

import math

from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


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


def mindmap_icon(color, size=20, hover=None):
    """Una idea que se abre en ramas: el diagrama de los pasos."""
    def draw(p):
        p.drawRoundedRect(QRectF(2.5, 9, 7, 6), 2, 2)
        for y in (3, 10, 17):
            p.drawRoundedRect(QRectF(16, y, 5.5, 4), 1.5, 1.5)
            path = QPainterPath(QPointF(9.5, 12))
            path.cubicTo(13.5, 12, 12, y + 2, 16, y + 2)
            p.drawPath(path)
    return _icon(draw, color, size, hover)


def play_icon(color, size=20, hover=None):
    def draw(p):
        p.drawPolygon(QPolygonF([QPointF(7, 4.5), QPointF(19, 12), QPointF(7, 19.5)]))
    return _icon(draw, color, size, hover)


def plus_icon(color, size=20, hover=None):
    def draw(p):
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
    return _icon(draw, color, size, hover)


def undo_icon(color, size=20, hover=None):
    def draw(p):
        path = QPainterPath(QPointF(5, 9))
        path.lineTo(14, 9)
        path.cubicTo(21, 9, 21, 19, 14, 19)
        path.lineTo(9, 19)
        p.drawPath(path)
        p.drawPolyline(QPolygonF([QPointF(9, 5), QPointF(5, 9), QPointF(9, 13)]))
    return _icon(draw, color, size, hover)


def fit_icon(color, size=20, hover=None):
    def draw(p):
        for x, y, dx, dy in ((4, 4, 5, 5), (20, 4, -5, 5), (4, 20, 5, -5), (20, 20, -5, -5)):
            p.drawPolyline(QPolygonF([QPointF(x + dx, y), QPointF(x, y), QPointF(x, y + dy)]))
        p.drawRoundedRect(QRectF(9, 9.5, 6, 5), 1, 1)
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


def map_icon(color, size=20, hover=None):
    """Mapa doblado en tres (ver en el mapa)."""
    def draw(p):
        path = QPainterPath()
        path.moveTo(3.5, 6.5)
        for x, y in ((9, 4), (15, 6.5), (20.5, 4), (20.5, 17.5), (15, 20), (9, 17.5), (3.5, 20)):
            path.lineTo(x, y)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(9, 4), QPointF(9, 17.5))
        p.drawLine(QPointF(15, 6.5), QPointF(15, 20))
    return _icon(draw, color, size, hover)


def layers_icon(color, size=20, hover=None):
    """Capas apiladas."""
    def draw(p):
        top = QPainterPath()
        top.moveTo(12, 3.5)
        for x, y in ((21, 8.5), (12, 13.5), (3, 8.5)):
            top.lineTo(x, y)
        top.closeSubpath()
        p.drawPath(top)
        for y in (12.5, 16.5):
            low = QPainterPath()
            low.moveTo(3, y)
            low.lineTo(12, y + 5)
            low.lineTo(21, y)
            p.drawPath(low)
    return _icon(draw, color, size, hover)


def select_icon(color, size=20, hover=None):
    """Elementos seleccionados: marco punteado y una palomita."""
    def draw(p):
        for x, y, dx, dy in ((4, 4, 1, 1), (20, 4, -1, 1), (4, 20, 1, -1), (20, 20, -1, -1)):
            p.drawLine(QPointF(x, y), QPointF(x + 4 * dx, y))
            p.drawLine(QPointF(x, y), QPointF(x, y + 4 * dy))
        p.drawLine(QPointF(8.5, 12.3), QPointF(11, 14.8))
        p.drawLine(QPointF(11, 14.8), QPointF(15.8, 9.6))
    return _icon(draw, color, size, hover)


def list_icon(color, size=20, hover=None):
    def draw(p):
        for y in (6.5, 12, 17.5):
            p.drawPoint(QPointF(4.5, y))
            p.drawLine(QPointF(9, y), QPointF(20, y))
    return _icon(draw, color, size, hover)


def refresh_icon(color, size=20, hover=None):
    def draw(p):
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 40 * 16, 280 * 16)
        p.drawLine(QPointF(18.2, 3.4), QPointF(18.2, 7.6))
        p.drawLine(QPointF(18.2, 7.6), QPointF(14, 7.6))
    return _icon(draw, color, size, hover)


def plug_icon(color, size=20, hover=None):
    """Conectar datos: enchufe."""
    def draw(p):
        p.drawLine(QPointF(9, 3), QPointF(9, 8))
        p.drawLine(QPointF(15, 3), QPointF(15, 8))
        body = QPainterPath()
        body.moveTo(6, 8)
        body.lineTo(18, 8)
        body.lineTo(18, 11)
        body.cubicTo(18, 15, 15.5, 16.8, 12, 16.8)
        body.cubicTo(8.5, 16.8, 6, 15, 6, 11)
        body.closeSubpath()
        p.drawPath(body)
        p.drawLine(QPointF(12, 16.8), QPointF(12, 21))
    return _icon(draw, color, size, hover)


def buffer_icon(color, size=20, hover=None):
    """Área de influencia: punto con un anillo punteado."""
    def draw(p):
        p.drawEllipse(QPointF(12, 12), 3, 3)
        for i in range(8):
            p.drawArc(QRectF(3.5, 3.5, 17, 17), int((i * 45 + 8) * 16), 29 * 16)
    return _icon(draw, color, size, hover)


def palette_icon(color, size=20, hover=None):
    """Simbología: cuatro muestras."""
    def draw(p):
        for x, y in ((4, 4), (13.5, 4), (4, 13.5)):
            p.drawRoundedRect(QRectF(x, y, 6.5, 6.5), 1.6, 1.6)
        p.drawEllipse(QRectF(13.5, 13.5, 6.5, 6.5))
    return _icon(draw, color, size, hover)


def climate_icon(color, size=20, hover=None):
    """Clima: sol asomado detrás de una nube."""
    def draw(p):
        p.drawArc(QRectF(4.5, 5, 9, 9), 25 * 16, 200 * 16)
        for x1, y1, x2, y2 in ((9, 1.8, 9, 2.8), (2, 9.5, 1.5, 9.5), (3.8, 4.2, 3.2, 3.6), (14.2, 4.2, 14.8, 3.6)):
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        cloud = QPainterPath()
        cloud.moveTo(8.5, 20)
        cloud.cubicTo(3.8, 20, 3.8, 14, 8.6, 14)
        cloud.cubicTo(9.4, 9.4, 16.2, 9.4, 17, 13.6)
        cloud.cubicTo(21.6, 13.6, 21.6, 20, 17, 20)
        cloud.closeSubpath()
        p.drawPath(cloud)
    return _icon(draw, color, size, hover)


def page_icon(color, size=20, hover=None):
    """Hoja del layout."""
    def draw(p):
        p.drawRoundedRect(QRectF(3, 5.5, 18, 13), 2, 2)
        p.drawLine(QPointF(6.5, 15), QPointF(12, 15))
    return _icon(draw, color, size, hover)


def ruler_icon(color, size=20, hover=None):
    """Guías del layout."""
    def draw(p):
        p.drawRoundedRect(QRectF(4, 4, 16, 16), 2, 2)
        p.drawLine(QPointF(8, 4), QPointF(8, 20))
        p.drawLine(QPointF(4, 8), QPointF(20, 8))
    return _icon(draw, color, size, hover)


def download_icon(color, size=20, hover=None):
    def draw(p):
        p.drawLine(QPointF(12, 4), QPointF(12, 15))
        p.drawLine(QPointF(7.5, 10.8), QPointF(12, 15))
        p.drawLine(QPointF(16.5, 10.8), QPointF(12, 15))
        p.drawLine(QPointF(5, 19.5), QPointF(19, 19.5))
    return _icon(draw, color, size, hover)


def chip_icon(color, size=20, hover=None):
    """Modelo: procesador."""
    def draw(p):
        p.drawRoundedRect(QRectF(6, 6, 12, 12), 2, 2)
        p.drawRoundedRect(QRectF(10, 10, 4, 4), 0.8, 0.8)
        for v in (9.5, 14.5):
            for a, b in ((3, 6), (18, 21)):
                p.drawLine(QPointF(v, a), QPointF(v, b))
                p.drawLine(QPointF(a, v), QPointF(b, v))
    return _icon(draw, color, size, hover)


def bookmark_icon(color, size=20, hover=None):
    """Memoria."""
    def draw(p):
        path = QPainterPath()
        path.moveTo(6.5, 20)
        for x, y in ((6.5, 4), (17.5, 4), (17.5, 20), (12, 15.8)):
            path.lineTo(x, y)
        path.closeSubpath()
        p.drawPath(path)
    return _icon(draw, color, size, hover)


def shield_icon(color, size=20, hover=None):
    """Privacidad."""
    def draw(p):
        path = QPainterPath()
        path.moveTo(12, 3)
        path.lineTo(19.5, 6)
        path.lineTo(19.5, 11.5)
        path.cubicTo(19.5, 16.5, 16, 19.8, 12, 21)
        path.cubicTo(8, 19.8, 4.5, 16.5, 4.5, 11.5)
        path.lineTo(4.5, 6)
        path.closeSubpath()
        p.drawPath(path)
    return _icon(draw, color, size, hover)


def chart_icon(color, size=20, hover=None):
    """Mejorar el modelo: tendencia que sube."""
    def draw(p):
        path = QPainterPath()
        path.moveTo(3.5, 17)
        for x, y in ((9, 11), (13, 14.5), (20.5, 6.5)):
            path.lineTo(x, y)
        p.drawPath(path)
        p.drawLine(QPointF(15.5, 6.5), QPointF(20.5, 6.5))
        p.drawLine(QPointF(20.5, 6.5), QPointF(20.5, 11.5))
    return _icon(draw, color, size, hover)


def keyboard_icon(color, size=20, hover=None):
    def draw(p):
        p.drawRoundedRect(QRectF(2.5, 6, 19, 12), 2, 2)
        for x in (6.5, 10.2, 13.8, 17.5):
            p.drawPoint(QPointF(x, 10))
        p.drawLine(QPointF(8.5, 14.2), QPointF(15.5, 14.2))
    return _icon(draw, color, size, hover)


def book_icon(color, size=20, hover=None):
    """Aprender: libro abierto."""
    def draw(p):
        for s in (-1, 1):
            leaf = QPainterPath()
            leaf.moveTo(12, 6.5)
            leaf.quadTo(12 + 4 * s, 4, 12 + 9 * s, 5)
            leaf.lineTo(12 + 9 * s, 18)
            leaf.quadTo(12 + 4 * s, 17, 12, 19.5)
            p.drawPath(leaf)
        p.drawLine(QPointF(12, 6.5), QPointF(12, 19.5))
    return _icon(draw, color, size, hover)


def manual_icon(color, size=20, hover=None):
    """Manual: libro cerrado con un signo de ayuda en la tapa."""
    def draw(p):
        cover = QPainterPath()
        cover.moveTo(19, 17)
        cover.lineTo(19, 3)
        cover.lineTo(7.5, 3)
        cover.quadTo(5, 3, 5, 5.5)
        cover.lineTo(5, 18.8)
        cover.quadTo(5, 21, 7.5, 21)
        cover.lineTo(19, 21)
        p.drawPath(cover)
        spine = QPainterPath()
        spine.moveTo(5, 18.8)
        spine.quadTo(5, 17, 7.5, 17)
        spine.lineTo(19, 17)
        p.drawPath(spine)
        ask = QPainterPath()
        ask.moveTo(10.1, 7.6)
        ask.cubicTo(10.4, 5.4, 14.2, 5.5, 14.1, 7.8)
        ask.cubicTo(14, 9.4, 12.1, 9.4, 12.1, 11)
        p.drawPath(ask)
        p.drawPoint(QPointF(12.1, 13.6))
    return _icon(draw, color, size, hover)


MODE_ICONS = {"✦": sparkle_icon, "?": help_icon, "</>": code_icon, "⊞": table_icon, "!": alert_icon}


def phone_icon(color, size=20, hover=None):
    def draw(p):
        p.drawRoundedRect(QRectF(6.5, 2.5, 11, 19), 2.5, 2.5)
        p.drawLine(QPointF(10.5, 18.3), QPointF(13.5, 18.3))
    return _icon(draw, color, size, hover)


def pin_icon(color, size=20, hover=None):
    """Marcador de lugar: gota con un punto."""
    def draw(p):
        path = QPainterPath(QPointF(12, 21))
        path.cubicTo(7.5, 16.5, 5, 13.2, 5, 9.8)
        path.cubicTo(5, 5.6, 8.1, 3, 12, 3)
        path.cubicTo(15.9, 3, 19, 5.6, 19, 9.8)
        path.cubicTo(19, 13.2, 16.5, 16.5, 12, 21)
        p.drawPath(path)
        p.drawEllipse(QPointF(12, 9.8), 2.4, 2.4)
    return _icon(draw, color, size, hover)


def send_icon(color, size=20, hover=None):
    """Avión de papel."""
    def draw(p):
        path = QPainterPath(QPointF(21, 3.5))
        for x, y in ((2.8, 10.6), (9.8, 13.8), (13.2, 20.8)):
            path.lineTo(x, y)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(9.8, 13.8), QPointF(21, 3.5))
    return _icon(draw, color, size, hover)


def chat_icon(color, size=20, hover=None):
    """Globo de conversación con dos renglones."""
    def draw(p):
        path = QPainterPath(QPointF(7, 17))
        path.lineTo(4, 20.5)
        path.lineTo(4, 6.5)
        path.quadTo(4, 4, 6.5, 4)
        path.lineTo(17.5, 4)
        path.quadTo(20, 4, 20, 6.5)
        path.lineTo(20, 14.5)
        path.quadTo(20, 17, 17.5, 17)
        path.closeSubpath()
        p.drawPath(path)
        p.drawLine(QPointF(8, 8.7), QPointF(16, 8.7))
        p.drawLine(QPointF(8, 12.3), QPointF(13, 12.3))
    return _icon(draw, color, size, hover)


def search_icon(color, size=20, hover=None):
    def draw(p):
        p.drawEllipse(QPointF(10.5, 10.5), 6.5, 6.5)
        p.drawLine(QPointF(15.4, 15.4), QPointF(20.5, 20.5))
    return _icon(draw, color, size, hover)


def arrow_up_right_icon(color, size=20, hover=None):
    def draw(p):
        p.drawLine(QPointF(6, 18), QPointF(18, 6))
        p.drawPolyline(QPolygonF([QPointF(8.5, 6), QPointF(18, 6), QPointF(18, 15.5)]))
    return _icon(draw, color, size, hover)


def trash_icon(color, size=20, hover=None):
    def draw(p):
        p.drawLine(QPointF(4, 6.5), QPointF(20, 6.5))
        p.drawLine(QPointF(9.5, 3.5), QPointF(14.5, 3.5))
        p.drawPolyline(QPolygonF([QPointF(6, 6.5), QPointF(7, 20.5), QPointF(17, 20.5), QPointF(18, 6.5)]))
        p.drawLine(QPointF(10.3, 10.5), QPointF(10.3, 16.5))
        p.drawLine(QPointF(13.7, 10.5), QPointF(13.7, 16.5))
    return _icon(draw, color, size, hover)


def badge_icon(maker, color, size=24):
    """Cuadro redondeado de color con un icono de línea blanco: identifica un servicio sin usar su logotipo."""
    icon = QIcon()
    for scale in (1.0, 2.0):
        pix, p = _canvas(size, scale)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(0.5, 0.5, 23, 23), 6, 6)
        maker("#ffffff", 64).paint(p, 4, 4, 16, 16)
        p.end()
        icon.addPixmap(pix)
    return icon


def mode_icon(symbol, color, size=16, hover=None):
    """Icono de línea para el símbolo de un modo de Owen (modes.MODES[...]['icon'])."""
    return MODE_ICONS.get(symbol, sparkle_icon)(color, size, hover)



def road_icon(color, size=20, hover=None):
    """Camino en perspectiva con su raya central."""
    def draw(p):
        p.drawLine(QPointF(9, 4), QPointF(4.5, 20))
        p.drawLine(QPointF(15, 4), QPointF(19.5, 20))
        for a, b in ((4.5, 7), (10.5, 13.5), (17, 20)):
            p.drawLine(QPointF(12, a), QPointF(12, b))
    return _icon(draw, color, size, hover)
