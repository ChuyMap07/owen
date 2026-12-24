"""Navegador sobre la escena 3D: el aro gira la vista, el centro la inclina y los botones acercan, alejan o la ponen completa.

La vista 3D de QGIS es una ventana nativa encima de toda la ventana principal: un control normal queda tapado. Por eso éste es una
ventanita sin marco, recortada a su forma, que sigue a la vista y nunca toma el teclado.
"""
import math

from qgis.PyQt.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt, QTimer
from qgis.PyQt.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF, QRegion
from qgis.PyQt.QtWidgets import QWidget

from ..core.i18n import tr
from .common import qenum
from .scene_icons import icon

RING, BUTTON, GAP = 88, 24, 6
_ORDER = (("todo", "Ver la escena completa"), ("arriba", "Ver desde arriba"), ("acercar", "Acercar"), ("alejar", "Alejar"))


class Navigator(QWidget):
    """`act(nombre)` atiende los botones; `turn(grados)` y `tilt(grados)`, el arrastre."""

    def __init__(self, container, tokens, act, turn, tilt):
        flags = [qenum(Qt, "WindowType", x) for x in ("Tool", "FramelessWindowHint", "WindowDoesNotAcceptFocus", "NoDropShadowWindowHint")]
        super().__init__(container.parentWidget(), flags[0] | flags[1] | flags[2] | flags[3])
        self.container, self.t, self.act, self.turn, self.tilt = container, tokens, act, turn, tilt
        self.yaw, self.drag, self.hover, self.wanted = 0.0, None, None, True
        self.setAttribute(qenum(Qt, "WidgetAttribute", "WA_ShowWithoutActivating"), True)
        self.follows = None                  # la ventana donde está la vista: al moverla, se mueve el navegador
        self.setMouseTracking(True)
        width = len(_ORDER) * (BUTTON + 2) - 2
        self.resize(max(RING, width), RING + GAP + BUTTON)
        self.ring = QRectF((self.width() - RING) / 2, BUTTON + GAP, RING, RING)
        left = (self.width() - width) // 2
        self.boxes = {name: QRect(left + i * (BUTTON + 2), 0, BUTTON, BUTTON) for i, (name, _tip) in enumerate(_ORDER)}
        self.icons = {name: icon(name, tokens["text_chip"], tokens["accent_text"]) for name in self.boxes}
        shape = QRegion(self.ring.toRect(), qenum(QRegion, "RegionType", "Ellipse"))
        for box in self.boxes.values():
            shape = shape.united(QRegion(box))
        self.setMask(shape)
        container.installEventFilter(self)
        self.place()

    def place(self):
        try:
            box, window = self.container.rect(), self.container.window()
            if window is not self.follows:
                if self.follows is not None:
                    self.follows.removeEventFilter(self)
                window.installEventFilter(self)
                self.follows = window
            fits = box.width() > self.width() * 2 and box.height() > self.height() * 2
            show = self.wanted and fits and self.container.isVisible() and not window.isMinimized()
            if show:
                corner = self.container.mapToGlobal(box.bottomLeft())
                self.move(corner.x() + 14, corner.y() - self.height() - 14)
            if show != self.isVisible():
                self.setVisible(show)
        except RuntimeError:                 # la vista 3D ya se cerró
            pass

    def set_wanted(self, on):
        self.wanted = bool(on)
        self.place()

    def set_yaw(self, yaw):
        if abs((yaw - self.yaw + 180) % 360 - 180) > .4:
            self.yaw = yaw
            self.update()

    def eventFilter(self, _obj, event):
        if event.type() in (qenum(QEvent, "Type", "Resize"), qenum(QEvent, "Type", "Move"), qenum(QEvent, "Type", "Show"),
                            qenum(QEvent, "Type", "Hide"), qenum(QEvent, "Type", "WindowStateChange")):
            QTimer.singleShot(0, self.place)
        return False

    # ------------------------------------------------------ dibujo
    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(qenum(QPainter, "RenderHint", "Antialiasing"), True)
        t = self.t
        p.fillRect(self.rect(), QColor(t["bg_base"]))
        for name, box in self.boxes.items():
            if self.hover == name:
                p.fillRect(box, QColor(t["bg_elevated"]))
            self.icons[name].paint(p, box.adjusted(4, 4, -4, -4))
        c, r = self.ring.center(), RING / 2
        p.setPen(QPen(QColor(t["accent"] if self.hover == "aro" else t["text_chip"]), 2))
        p.drawEllipse(c, r - 2, r - 2)
        p.setPen(QPen(QColor(t["accent"] if self.hover == "centro" else t["border_strong"]), 1.5))
        p.setBrush(QColor(t["bg_surface"]))
        p.drawEllipse(c, r * .5, r * .5)
        p.save()
        p.translate(c)
        p.rotate(-self.yaw)                  # la flecha señala siempre al norte
        p.setPen(qenum(Qt, "PenStyle", "NoPen"))
        p.setBrush(QColor(t["accent"]))
        arrow = QPainterPath()
        arrow.addPolygon(QPolygonF([QPointF(0, -r + 5), QPointF(8, -r + 21), QPointF(0, -r + 17), QPointF(-8, -r + 21)]))
        p.drawPath(arrow)
        p.setPen(QColor(t["text_secondary"]))
        font = p.font()
        font.setPixelSize(10)
        p.setFont(font)
        for a, letter in ((90, tr("E")), (180, tr("S")), (270, tr("O"))):
            x, y = math.sin(math.radians(a)) * (r - 12), -math.cos(math.radians(a)) * (r - 12)
            p.save()
            p.translate(x, y)
            p.rotate(self.yaw)
            p.drawText(QRectF(-8, -8, 16, 16), qenum(Qt, "AlignmentFlag", "AlignCenter"), letter)
            p.restore()
        p.restore()
        p.end()

    # ------------------------------------------------------ ratón
    def _where(self, pos):
        for name, box in self.boxes.items():
            if box.contains(pos):
                return name
        d = QPointF(pos) - self.ring.center()
        away = math.hypot(d.x(), d.y())
        return "centro" if away <= RING * .25 else "aro" if away <= RING / 2 else None

    def _angle(self, pos):
        d = QPointF(pos) - self.ring.center()
        return math.degrees(math.atan2(d.x(), -d.y()))

    @staticmethod
    def _pos(event):
        return event.position().toPoint() if hasattr(event, "position") else event.pos()

    def mousePressEvent(self, event):
        pos = self._pos(event)
        where = self._where(pos)
        if where in self.boxes:
            self.act(where)
        elif where:
            self.drag = {"where": where, "at": pos, "angle": self._angle(pos), "moved": False}

    def mouseMoveEvent(self, event):
        pos = self._pos(event)
        if self.drag is None:
            hover = self._where(pos)
            if hover != self.hover:
                self.hover = hover
                self.setToolTip(tr(dict(_ORDER).get(hover) or {"aro": "Arrastra para girar. Un clic en la flecha pone el norte arriba.",
                                                                "centro": "Arrastra para inclinar y girar"}.get(hover, "")))
                self.update()
            return
        d = self.drag
        if not d["moved"] and (pos - d["at"]).manhattanLength() < 3:
            return
        d["moved"] = True
        if d["where"] == "aro":
            angle = self._angle(pos)
            self.turn(-((angle - d["angle"] + 180) % 360 - 180))
            d["angle"] = angle
        else:
            step = pos - d["at"]
            self.turn(step.x() * .6)
            self.tilt(step.y() * .5)
        d["at"] = pos

    def mouseReleaseEvent(self, _event):
        d, self.drag = self.drag, None
        if d is not None and not d["moved"] and d["where"] == "aro":
            near = (self._angle(d["at"]) + self.yaw + 180) % 360 - 180
            if abs(near) < 25:
                self.act("al_norte")

    def leaveEvent(self, _event):
        self.hover = None
        self.update()

    def sizeHint(self):
        return QSize(self.width(), self.height())
