"""El búho de Owen, animado (diseño propio: el mismo de resources/owen.svg), y el retrato de los demás asistentes (`mascot`).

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
from qgis.PyQt.QtGui import QBrush, QColor, QCursor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPolygonF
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

    MARK = TEAL_DARK        # color de las «z» y de los puntos de «pensando»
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
        p.setPen(QColor(self.MARK))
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
            p.setBrush(QColor(self.MARK))
            p.drawEllipse(QPointF(52 + k * 4.2, 8 - 1.5 * a), 1.5, 1.5)
        p.setOpacity(1.0)


class AvatarMascot(OwlMascot):
    """Un retrato en capas (resources/<asistente>/, las hace scripts/capas_maria.py) con los mismos movimientos que el búho:
    sigue el cursor con la mirada y la cabeza, parpadea, arquea los ojos al terminar, levanta las cejas al fallar, se marea y se
    duerme. Mientras piensa, los circuitos de su ropa brillan.

    Sólo se ve su figura, sin fondo. Las medidas de abajo están en pixeles del retrato original (2048 × 2048), igual que en
    el script."""

    CROP, SIDE = QPointF(235, 205), 1640.0        # el cuadro que guardan las capas
    FULL, HEAD = (1055, 1025, 880.0), (1005, 775, 600.0)     # lo que cabe (x, y, medio lado): entera o, en chico, la cabeza
    NECK = 1130                                   # la cabeza termina ahí, en una curva
    LASH, MARK = "#26141a", TEAL_TOP
    # por ojo: iris (x, y, radio), línea del párpado abierto y cerrado (curvas), feliz «^», pestañas
    EYES = (((857.5, 838, 34.5), ((778, 830), (815, 796), (880, 795), (915, 856)), ((782, 840), (805, 868), (880, 874), (917, 853)),
             ((790, 862), (815, 812), (880, 812), (912, 862)), ((-20, -10), (-14, 2), (-6, 9))),
            ((1137, 838, 37), ((1221, 834), (1180, 800), (1110, 795), (1063, 858)), ((1209, 842), (1185, 870), (1105, 876), (1063, 854)),
             ((1204, 864), (1176, 814), (1108, 814), (1072, 864)), ((20, -10), (14, 2), (6, 9))))
    BROWS = (("ceja_i", (795, 738), -15), ("ceja_d", (1235, 768), 15))      # giran sobre su punta de afuera
    LAYERS = ("frente", "blanco", "iris", "piel", "ceja_i", "ceja_d", "luces")

    def __init__(self, folder, size=24, parent=None, lively=True):
        super().__init__(size, parent, lively)
        self._folder, self._layers, self._ratio = folder, {}, None
        self._head = size < 48
        x, y, self.radius = self.HEAD if self._head else self.FULL
        self.center = QPointF(x, y)

    def _load(self, ratio):
        """Las capas al tamaño justo de la pantalla: reducirlas en cada cuadro se vería dentado."""
        if ratio == self._ratio:
            return
        self._ratio = ratio
        side = max(1, round(self.SIDE * self._scale() * ratio))
        for name in self.LAYERS:
            full = QImage(os.path.join(self._folder, name + ".png")).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            self._layers[name] = full.scaled(side, side, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)

    def _scale(self):
        """Pixeles de pantalla por pixel del retrato."""
        return 0.5 * min(self.width(), self.height()) / self.radius

    def _layer(self, p, name, dx=0.0, dy=0.0):
        p.drawImage(QRectF(self.CROP.x() + dx, self.CROP.y() + dy, self.SIDE, self.SIDE), self._layers[name])

    def paintEvent(self, _event):  # noqa: N802
        now = time.perf_counter()
        t = now - self._t0 + self._seed
        ratio = self.devicePixelRatioF()
        self._load(ratio)
        side = min(self.width(), self.height())
        still = QImage(round(side * ratio), round(side * ratio), QImage.Format.Format_ARGB32_Premultiplied)
        still.setDevicePixelRatio(ratio)
        still.fill(Qt.GlobalColor.transparent)
        p = QPainter(still)
        react, rt = self._pose(p, now, t)
        self._figure(p, now, t, react, rt)
        if self._head:
            self._cut(p)
        p.end()
        p = QPainter(self)
        p.drawImage(0, 0, still)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.scale(side / 64.0, side / 64.0)
        if self.state == "sleep":
            self._zz(p, t)
        elif self.state == "think" and self.width() >= 36:
            self._dots(p, t)
        p.end()

    def _figure(self, p, now, t, react, rt):
        """La persona, sobre la caja de 64 × 64 que deja `_pose`."""
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        gx, gy = self._gx.v, self._gy.v
        asleep, dizzy = self.state == "sleep", now < self._dizzy_until
        happy = react == "done" and rt < 1.4
        sad = _ease(rt / 0.2) * _ease((1.6 - rt) / 0.3) if react == "error" else 0.0
        p.translate(32 + 0.9 * gx, 32 + 0.7 * gy + (1.6 + 0.5 * math.sin(t * 1.4) if asleep else 0.0))
        p.rotate(5.0 if asleep else 4.0 if self.state == "listen" else 1.2 * gx)
        p.scale(32.0 / self.radius, 32.0 / self.radius)
        p.translate(-self.center)
        thin = 0.6 / self._scale()          # en chico, los trazos no bajan de ahí para que se distingan
        lid = 0.0 if self.state == "think" and self._blink_t is None else self._lid(now)
        self._layer(p, "blanco")
        if dizzy:
            for i, (iris, *_rest) in enumerate(self.EYES):
                self._spiral(p, iris, t * (9 if i == 0 else -9), max(5.0, thin))
        else:
            dx, dy = 6.5 * gx, 5.0 * gy
            self._layer(p, "iris", dx, dy)
            if self.state == "listen":                  # pupilas grandes
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(PUPIL))
                for (x, y, r), *_rest in self.EYES:
                    p.drawEllipse(QPointF(x + dx, y + dy), r * 0.55, r * 0.55)
                p.setBrush(QColor(WHITE))
                for (x, y, r), *_rest in self.EYES:
                    p.drawEllipse(QPointF(x + dx - r * 0.4, y + dy - r * 0.35), r * 0.2, r * 0.16)
        self._layer(p, "frente")
        for name, (x, y), turn in self.BROWS:
            lift = -7.0 if happy or self.state == "listen" else -3.0 * max(0.0, -gy)
            p.save()
            p.translate(x, y + lift - 6.0 * sad)
            p.rotate(turn * sad)
            p.translate(-x, -y)
            self._layer(p, name)
            p.restore()
        if happy or lid > 0.01:
            self._lids(p, 1.0 if happy else lid, happy, thin)
        # los circuitos: laten despacio, corren mientras piensa y destellan en cada paso
        glow = 0.25 + 0.25 * math.sin(t * 1.6) if self.lively and not asleep else 0.0
        if self.state == "think":
            glow = 0.6 + 0.4 * math.sin(t * 6)
        elif react in ("step", "done", "wake"):
            glow = max(glow, 1 - rt / 1.2)
        if glow > 0.01:
            p.setOpacity(glow)
            self._layer(p, "luces")
            p.setOpacity(1.0)

    def _cut(self, p):
        """Borra los hombros: la cabeza sola acaba en una curva."""
        x, _y, r = self.HEAD
        edge = QPainterPath(QPointF(x - 2 * r, self.NECK))
        edge.lineTo(x - r, self.NECK)
        edge.cubicTo(QPointF(x - 0.6 * r, self.NECK + 270), QPointF(x + 0.6 * r, self.NECK + 270), QPointF(x + r, self.NECK))
        edge.lineTo(x + 2 * r, self.NECK)
        edge.lineTo(x + 2 * r, self.NECK + 3 * r)
        edge.lineTo(x - 2 * r, self.NECK + 3 * r)
        edge.closeSubpath()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(PUPIL))
        p.drawPath(edge)

    def _lids(self, p, lid, happy, thin):
        """El párpado baja: piel por encima de su línea y las pestañas sobre ella."""
        for _iris, up, down, smile, lashes in self.EYES:
            c = smile if happy else [(a[0] + (b[0] - a[0]) * lid, a[1] + (b[1] - a[1]) * lid) for a, b in zip(up, down)]
            line = QPainterPath(QPointF(*c[0]))
            line.cubicTo(QPointF(*c[1]), QPointF(*c[2]), QPointF(*c[3]))
            p.save()
            out = 45 if c[0][0] > c[3][0] else -45          # hacia la sien
            box = QRectF(min(c[0][0], c[3][0]) - 45, 780, abs(c[0][0] - c[3][0]) + 90, 110)
            if lid < 0.9:
                above = QPainterPath(line)
                above.lineTo(c[3][0] - out, c[3][1])
                above.lineTo(c[3][0] - out, 780)
                above.lineTo(c[0][0] + out, 780)
                above.lineTo(c[0][0] + out, c[0][1])
                above.closeSubpath()
                p.setClipPath(above)
            else:
                p.setClipRect(box)
            self._layer(p, "piel")
            p.restore()
            pen = QPen(QColor(self.LASH))
            pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            pen.setWidthF(max(11.0 if happy else 8.0, thin))
            p.setPen(pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(line)
            pen.setWidthF(4.0)
            p.setPen(pen)
            if not happy:
                for k, (x, y) in enumerate(lashes):
                    at = line.pointAtPercent(0.02 + 0.09 * k)
                    p.drawLine(at, at + QPointF(x, y))

    @staticmethod
    def _spiral(p, iris, turn, width):
        x, y, r = iris
        pen = QPen(QColor(PUPIL))
        pen.setWidthF(width)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)
        path = QPainterPath()
        for k in range(48):
            a, d = turn + k * 0.36, r * (0.05 + k / 50.0)
            pt = QPointF(x + d * math.cos(a), y + d * math.sin(a))
            path.moveTo(pt) if k == 0 else path.lineTo(pt)
        p.drawPath(path)


def logo_path(who):
    return os.path.join(LOGOS, who.logo)


def welcome_size(who):
    """Lado del dibujo en la bienvenida: un retrato lleva más detalle que el búho y necesita más lugar."""
    return 80 if who.key == "owen" else 176


def mascot(who, size=24, parent=None, lively=True):
    """El dibujo animado del asistente `who` (core/persona.py)."""
    if who.key == "owen":
        return OwlMascot(size, parent, lively)
    return AvatarMascot(os.path.dirname(logo_path(who)), size, parent, lively)
