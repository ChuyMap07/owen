"""El búho de Owen, animado (diseño propio: el mismo de resources/owen.svg), y el logo de los demás asistentes (`mascot`).

Se dibuja con QPainter sobre una caja de 64 × 64 unidades, así se ve nítido a cualquier tamaño. Tiene vida
propia pero discreta: respira, parpadea, sigue el cursor con la mirada y reacciona a lo que hace Owen.

Estados (set_state): «idle» (normal), «think» (pensando: mira hacia arriba y se balancea), «listen» (dictado:
pupilas grandes), «sleep» (dormido: ojos cerrados y «z»). Reacciones breves (react): «step» (asiente en cada
paso), «done» (ojos felices y saltito), «error» (cejas tristes y niega con la cabeza), «wake».
Con varios clics seguidos se marea (ojos en espiral). Se duerme solo tras 5 minutos sin actividad.

El temporizador sólo corre mientras el búho es visible y QGIS está activo: no gasta CPU en segundo plano.
"""

import math
import os
import random
import re
import time

from qgis.PyQt.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QBrush, QColor, QCursor, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
from qgis.PyQt.QtSvg import QSvgRenderer
from qgis.PyQt.QtWidgets import QApplication, QWidget

# Colores de owen.svg
TEAL_TOP, TEAL_BOTTOM, TEAL_DARK = "#14b8a6", "#0f766e", "#0f766e"
MASK, WHITE, RING = "#ecfeff", "#ffffff", "#99f6e4"
IRIS, IRIS_LINE, PUPIL = "#f59e0b", "#fde68a", "#111827"
BEAK, BEAK_DOT, BLUSH, CHEST = "#f97316", "#fff7ed", "#f472b6", "#ccfbf1"
LID = "#0d9488"

_MASK_PATH = ("M7 31 C7 21 16 17 24 20 C28 21.5 30 24 32 24 C34 24 36 21.5 40 20 C48 17 57 21 57 31 "
              "C57 40 49 44 42 42 C37 41 35 38 32 38 C29 38 27 41 22 42 C15 44 7 40 7 31 Z")
_BEAK_PATH = "M32 36 C29.6 36 28.3 37.8 28.3 39.4 C28.3 41.8 32 45.5 32 45.5 C32 45.5 35.7 41.8 35.7 39.4 " \
             "C35.7 37.8 34.4 36 32 36 Z"
_EYES = ((21.0, 31.0), (43.0, 31.0))
_EYE_R, _IRIS_R, _PUPIL_R = 8.5, 5.6, 2.4

LOGOS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "resources")

SLEEP_AFTER_S = 300.0
_DIZZY_CLICKS, _DIZZY_WINDOW_S, _DIZZY_S = 4, 1.6, 2.2
_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def _path(d):
    """Ruta SVG sencilla (sólo M, L, C y Z en coordenadas absolutas) → QPainterPath."""
    p = QPainterPath()
    for cmd, body in re.findall(r"([MLCZ])([^MLCZ]*)", d):
        n = [float(x) for x in _NUM.findall(body)]
        if cmd == "M":
            p.moveTo(n[0], n[1])
        elif cmd == "L":
            p.lineTo(n[0], n[1])
        elif cmd == "C":
            for i in range(0, len(n) - 5, 6):
                p.cubicTo(n[i], n[i + 1], n[i + 2], n[i + 3], n[i + 4], n[i + 5])
        else:
            p.closeSubpath()
    return p


def _ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


class _Spring:
    """Valor que sigue a su objetivo con un poco de inercia (movimiento natural, sin saltos)."""

    def __init__(self, value=0.0, stiffness=60.0, damping=11.0):
        self.v, self.vel, self.target = value, 0.0, value
        self.k, self.c = stiffness, damping

    def step(self, dt):
        acc = self.k * (self.target - self.v) - self.c * self.vel
        self.vel += acc * dt
        self.v += self.vel * dt
        return self.v


class OwlMascot(QWidget):
    """Búho animado. `size` es el lado en píxeles. Emite `poked` al hacerle clic."""

    poked = pyqtSignal()

    def __init__(self, size=24, parent=None, lively=True):
        super().__init__(parent)
        self.setFixedSize(int(size), int(size))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mask = _path(_MASK_PATH)
        self._beak = _path(_BEAK_PATH)
        self.lively = lively
        self.state = "idle"
        now = time.perf_counter()
        self._t0 = self._last = self._active = now
        self._seed = random.random() * 10
        self._next_blink = now + random.uniform(2.0, 5.0)
        self._blink_t = None
        self._double = False
        self._gx, self._gy = _Spring(0, 90, 14), _Spring(0, 90, 14)     # mirada
        self._bob = _Spring(0, 140, 12)                                  # asentir / saltar
        self._tilt = _Spring(0, 50, 8)                                   # inclinación de la cabeza
        self._react = None        # (nombre, inicio)
        self._clicks = []
        self._dizzy_until = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        app = QApplication.instance()
        if app is not None:
            try:
                app.applicationStateChanged.connect(self._sync)
            except (AttributeError, TypeError):
                pass

    # ------------------------------------------------------------------ API
    def set_state(self, state):
        """idle | think | listen | sleep."""
        if state != self.state:
            self.state = state
            self.touch()
            self.update()

    def react(self, name):
        """Reacción breve: step | done | error | wake."""
        if not self.lively:
            return
        self._react = (name, time.perf_counter())
        if name == "step":
            self._bob.vel += 30
        elif name == "done":
            self._bob.vel -= 55
        elif name == "error":
            self._tilt.vel += 120
        self.touch()

    def touch(self):
        """Hubo actividad: despierta y reinicia la cuenta para dormirse."""
        self._active = time.perf_counter()
        if self.state == "sleep":
            self.state = "idle"
            self._react = ("wake", self._active)
        self._sync()

    # ------------------------------------------------------------------ temporizador
    def _sync(self, *_):
        app = QApplication.instance()
        active = app is None or app.applicationState() == Qt.ApplicationState.ApplicationActive
        if self.lively and self.isVisible() and (active or self.state == "think"):
            if not self._timer.isActive():
                self._last = time.perf_counter()
                self._timer.start(33)
        else:
            self._timer.stop()

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._sync()

    def hideEvent(self, event):  # noqa: N802
        super().hideEvent(event)
        self._timer.stop()

    def _tick(self):
        now = time.perf_counter()
        dt = min(0.05, now - self._last)
        self._last = now
        if self.lively and self.state == "idle" and now - self._active > SLEEP_AFTER_S:
            self.state = "sleep"
        self._timer.setInterval(80 if self.state == "sleep" else 33)
        # mirada
        tx, ty = 0.0, 0.0
        t = now - self._t0 + self._seed
        if now < self._dizzy_until:
            tx, ty = 0.0, 0.0
        elif self.state == "think":
            tx, ty = 1.3 * math.sin(t * 1.7), -1.4 + 0.3 * math.sin(t * 2.3)
        elif self.state in ("idle", "listen") and self.lively:
            tx, ty = self._toward_cursor()
        self._gx.target, self._gy.target = tx, ty
        self._gx.step(dt), self._gy.step(dt)
        self._bob.target = 0.0
        self._bob.step(dt)
        self._tilt.target = 4.0 * math.sin(t * 1.3) if self.state == "think" else 0.0
        self._tilt.step(dt)
        # parpadeo
        if self.state not in ("sleep",) and self._blink_t is None and now >= self._next_blink:
            self._blink_t = now
            self._double = random.random() < 0.18
        if self._blink_t is not None and now - self._blink_t > (0.42 if self._double else 0.2):
            self._blink_t = None
            self._next_blink = now + random.uniform(2.5, 6.0)
        if self._react and now - self._react[1] > 1.6:
            self._react = None
        self.update()

    def _toward_cursor(self):
        try:
            c = self.mapFromGlobal(QCursor.pos())
        except Exception:  # noqa: BLE001
            return 0.0, 0.0
        dx, dy = c.x() - self.width() / 2.0, c.y() - self.height() / 2.0
        d = math.hypot(dx, dy)
        if d < 1:
            return 0.0, 0.0
        reach = min(1.0, d / 160.0)          # lejos = mira al borde; cerca = casi al centro
        return 1.7 * reach * dx / d, 1.5 * reach * dy / d

    # ------------------------------------------------------------------ ratón
    def mousePressEvent(self, event):  # noqa: N802
        now = time.perf_counter()
        self._clicks = [c for c in self._clicks if now - c < _DIZZY_WINDOW_S] + [now]
        if len(self._clicks) >= _DIZZY_CLICKS:
            self._clicks = []
            self._dizzy_until = now + _DIZZY_S
            self._tilt.vel += 200
        else:
            self._bob.vel -= 25
        self.touch()
        self.poked.emit()
        super().mousePressEvent(event)

    def enterEvent(self, event):  # noqa: N802
        self.touch()
        super().enterEvent(event)

    # ------------------------------------------------------------------ dibujo
    def _lid(self, now):
        """Qué tan cerrados están los párpados (0 abiertos, 1 cerrados)."""
        if self.state == "sleep":
            return 1.0
        if self._blink_t is not None:
            t = now - self._blink_t
            if self._double:
                t = t % 0.21
            return math.sin(min(1.0, t / 0.2) * math.pi)
        if self.state == "think":
            return 0.18
        return 0.0

    def _pose(self, p, now, t):
        """Lo que mueve a todo el dibujo: respira, se inclina, salta y niega. Devuelve (reacción, segundos que lleva)."""
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = min(self.width(), self.height()) / 64.0
        p.scale(s, s)
        breathe = 0.012 * math.sin(t * (1.4 if self.state == "sleep" else 2.2))
        react = self._react[0] if self._react else None
        rt = (now - self._react[1]) if self._react else 0.0
        shake = 0.0
        if react == "error":
            shake = 2.2 * math.sin(rt * 28) * max(0.0, 1 - rt / 0.8)
        p.translate(32 + shake, 62)
        p.rotate(self._tilt.v)
        p.scale(1.0, 1.0 + breathe)
        p.translate(-32, -62 + self._bob.v * 0.08)
        return react, rt

    def paintEvent(self, _event):  # noqa: N802
        now = time.perf_counter()
        t = now - self._t0 + self._seed
        p = QPainter(self)
        react, rt = self._pose(p, now, t)

        # penachos (se mueven un poco al reaccionar)
        wig = 0.0
        if react in ("step", "done", "wake"):
            wig = 6.0 * math.sin(rt * 18) * max(0.0, 1 - rt / 0.6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(TEAL_DARK))
        for side, (bx, tip, inner) in ((-1, (12, (10, 3), (23, 10))), (1, (52, (54, 3), (41, 10)))):
            p.save()
            p.translate(bx, 16)
            p.rotate(side * wig)
            tri = QPainterPath()
            tri.moveTo(0, 0)
            tri.lineTo(tip[0] - bx, tip[1] - 16)
            tri.lineTo(inner[0] - bx, inner[1] - 16)
            tri.closeSubpath()
            p.drawPath(tri)
            p.restore()

        # cuerpo
        g = QLinearGradient(0, 8, 0, 62)
        g.setColorAt(0, QColor(TEAL_TOP))
        g.setColorAt(1, QColor(TEAL_BOTTOM))
        p.setBrush(QBrush(g))
        p.drawEllipse(QPointF(32, 35), 27, 27)
        # pecho (curvas de nivel)
        pen = QPen(QColor(CHEST))
        pen.setWidthF(1.6)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setOpacity(0.65)
        for x0, y0 in ((24, 51), (30, 51), (36, 51), (27, 56), (33, 56)):
            # PyQt5 necesita QPolygonF explícito. Una lista puede abortar paintEvent en QGIS 3.
            p.drawPolyline(QPolygonF([QPointF(x0, y0), QPointF(x0 + 2, y0 + 2.5), QPointF(x0 + 4, y0)]))
        p.setOpacity(1.0)
        # antifaz
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(MASK))
        p.drawPath(self._mask)

        lid = self._lid(now)
        dizzy = now < self._dizzy_until
        happy = react == "done" and rt < 1.4
        for i, (ex, ey) in enumerate(_EYES):
            self._eye(p, ex, ey, lid, dizzy, happy, t, i)
        # cejas tristes al fallar
        if react == "error" and rt < 1.5:
            bp = QPen(QColor(TEAL_DARK))
            bp.setWidthF(1.8)
            bp.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(bp)
            p.drawLine(QPointF(15, 21.5), QPointF(25, 19.5))
            p.drawLine(QPointF(49, 21.5), QPointF(39, 19.5))
            p.setPen(Qt.PenStyle.NoPen)

        # pico = pin de mapa (late mientras piensa)
        pulse = 1.0 + (0.07 * math.sin(t * 6) if self.state == "think" else 0.0)
        p.save()
        p.translate(32, 41)
        p.scale(pulse, pulse)
        p.translate(-32, -41)
        p.setBrush(QColor(BEAK))
        p.drawPath(self._beak)
        p.setBrush(QColor(BEAK_DOT))
        p.drawEllipse(QPointF(32, 39.4), 1.2, 1.2)
        p.restore()
        # mejillas (más rosadas cuando está feliz)
        p.setOpacity(0.75 if happy else 0.45)
        p.setBrush(QColor(BLUSH))
        p.drawEllipse(QPointF(13, 38), 2.3, 2.3)
        p.drawEllipse(QPointF(51, 38), 2.3, 2.3)
        p.setOpacity(1.0)

        if self.state == "sleep":
            self._zz(p, t)
        elif self.state == "think" and self.width() >= 36:
            self._dots(p, t)
        p.end()

    def _eye(self, p, ex, ey, lid, dizzy, happy, t, i):
        p.setPen(QPen(QColor(RING), 1.0))
        p.setBrush(QColor(WHITE))
        p.drawEllipse(QPointF(ex, ey), _EYE_R, _EYE_R)
        if happy:       # ojos felices: arcos «^»
            pen = QPen(QColor(PUPIL))
            pen.setWidthF(2.0)
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(ex - 4.5, ey - 1.5, 9, 7), 20 * 16, 140 * 16)
            p.setPen(Qt.PenStyle.NoPen)
            return
        clip = QPainterPath()
        clip.addEllipse(QPointF(ex, ey), _EYE_R - 0.5, _EYE_R - 0.5)
        p.save()
        p.setClipPath(clip)
        p.setPen(Qt.PenStyle.NoPen)
        cx, cy = ex + 1.0 + self._gx.v, ey + 0.5 + self._gy.v
        p.setBrush(QColor(IRIS))
        p.drawEllipse(QPointF(cx, cy), _IRIS_R, _IRIS_R)
        if dizzy:       # espiral que gira
            pen = QPen(QColor(PUPIL))
            pen.setWidthF(1.1)
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            sp = QPainterPath()
            a0 = t * (9 if i == 0 else -9)
            for k in range(0, 60):
                a = a0 + k * 0.32
                r = 0.25 + k * 0.085
                pt = QPointF(cx + r * math.cos(a), cy + r * math.sin(a))
                sp.moveTo(pt) if k == 0 else sp.lineTo(pt)
            p.drawPath(sp)
        else:
            p.setPen(QPen(QColor(IRIS_LINE), 0.9))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, cy), 3.6, 3.6)
            p.setPen(Qt.PenStyle.NoPen)
            big = 1.35 if self.state == "listen" else 1.0
            p.setBrush(QColor(PUPIL))
            p.drawEllipse(QPointF(cx + 0.4, cy + 0.3), _PUPIL_R * big, _PUPIL_R * big)
            p.setBrush(QColor(WHITE))
            p.drawEllipse(QPointF(cx + 1.6, cy - 1.3), 0.9, 0.9)
        if lid > 0.01:  # párpado que baja desde arriba
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(LID))
            h = 2 * _EYE_R * lid
            p.drawRect(QRectF(ex - _EYE_R, ey - _EYE_R, 2 * _EYE_R, h))
            if lid > 0.95:
                pen = QPen(QColor(TEAL_DARK).darker(130))
                pen.setWidthF(1.2)
                p.setPen(pen)
                p.drawLine(QPointF(ex - _EYE_R + 1.5, ey + 1), QPointF(ex + _EYE_R - 1.5, ey + 1))
        p.restore()

    def _zz(self, p, t):
        f = p.font()
        p.setPen(QColor(TEAL_DARK))
        for k in range(3):
            ph = (t * 0.45 + k / 3.0) % 1.0
            f.setPointSizeF(4 + 5 * ph)
            f.setBold(True)
            p.setFont(f)
            p.setOpacity(max(0.0, 1 - ph))
            p.drawText(QPointF(50 + 8 * ph, 22 - 12 * ph), "z")
        p.setOpacity(1.0)

    def _dots(self, p, t):
        p.setPen(Qt.PenStyle.NoPen)
        for k in range(3):
            a = 0.5 + 0.5 * math.sin(t * 5 - k * 0.9)
            p.setOpacity(0.35 + 0.65 * _ease(a))
            p.setBrush(QColor(TEAL_DARK))
            p.drawEllipse(QPointF(52 + k * 4.2, 8 - 1.5 * a), 1.5, 1.5)
        p.setOpacity(1.0)


class LogoMascot(OwlMascot):
    """El logo (SVG de 64 × 64) de otro asistente, con los mismos movimientos y estados que el búho. Si junto a
    «nombre.svg» hay un «nombre_cerrados.svg» (el mismo dibujo con los ojos cerrados), también parpadea y duerme."""

    def __init__(self, logo, size=24, parent=None, lively=True):
        super().__init__(size, parent, lively)
        self._svg = QSvgRenderer(logo, self)
        shut = logo[:-4] + "_cerrados.svg"
        self._shut = QSvgRenderer(shut, self) if os.path.exists(shut) else self._svg

    def paintEvent(self, _event):  # noqa: N802
        now = time.perf_counter()
        t = now - self._t0 + self._seed
        p = QPainter(self)
        react, rt = self._pose(p, now, t)
        shut = self._lid(now) > 0.5 or (react == "done" and rt < 1.4)
        (self._shut if shut else self._svg).render(p, QRectF(0, 0, 64, 64))
        if self.state == "sleep":
            self._zz(p, t)
        elif self.state == "think" and self.width() >= 36:
            self._dots(p, t)
        p.end()


def logo_path(who):
    return os.path.join(LOGOS, who.logo)


def mascot(who, size=24, parent=None, lively=True):
    """El dibujo animado del asistente `who` (core/persona.py)."""
    if who.key == "owen":
        return OwlMascot(size, parent, lively)
    return LogoMascot(logo_path(who), size, parent, lively)
