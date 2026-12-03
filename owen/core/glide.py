"""Zoom suave del lienzo cuando Owen acerca, aleja o mueve el mapa.

En vez de redibujar las capas en cada cuadro (lento con capas pesadas), se toma una foto del mapa antes del
cambio, se aplica la extensión final (QGIS empieza a dibujar el mapa nuevo debajo) y se anima la foto sobre el
lienzo; cuando el mapa nuevo está listo, aparece encima con un fundido. Los saltos largos «vuelan»: se aleja,
viaja y se acerca (trayectoria de van Wijk y Nuij, «Smooth and efficient zooming and panning», 2003).

Uso:
    with gliding(canvas):
        canvas.setExtent(rect)      # o zoomScale, setCenter, zoomToFullExtent…
        canvas.refresh()

Si el usuario toca el mapa (clic, rueda, tecla) la animación se corta al instante. Se apaga en Configuración.
"""

import math
import time
from contextlib import contextmanager

RHO = 1.4               # cuánto se aleja en los saltos largos
MIN_S, MAX_S = 0.45, 1.3
FRAME_MS = 16
WAIT_RENDER_S = 2.0     # tope de espera al mapa nuevo después de la animación
OVERLAY_Z = 950
_ACTIVE = []


def _enabled():
    try:
        from . import settings
        return settings.glide_enabled()
    except Exception:  # noqa: BLE001
        return False


@contextmanager
def gliding(canvas):
    """Anima el cambio de extensión que haga el bloque `with` (si está activado y se puede)."""
    shot = _snapshot(canvas) if canvas is not None and _enabled() else None
    yield
    if shot is None:
        return
    try:
        from qgis.core import QgsRectangle
        after = QgsRectangle(canvas.extent())
        if _same(shot["extent"], after) or canvas.mapSettings().destinationCrs().authid() != shot["crs"]:
            return
        stop_all()
        _ACTIVE.append(_Glide(canvas, shot, after))
    except Exception:  # noqa: BLE001 - la animación nunca debe romper la herramienta
        stop_all()


def stop_all():
    while _ACTIVE:
        _ACTIVE.pop().finish()


def _snapshot(canvas):
    try:
        from qgis.core import QgsRectangle
        if not canvas.isVisible() or canvas.rotation():
            return None
        vp = canvas.viewport()
        if vp.width() < 50 or vp.height() < 50:
            return None
        pix = vp.grab()
        if pix.isNull():
            return None
        return {"pixmap": pix, "extent": QgsRectangle(canvas.extent()), "size": (vp.width(), vp.height()),
                "crs": canvas.mapSettings().destinationCrs().authid()}
    except Exception:  # noqa: BLE001
        return None


def _same(a, b):
    w = max(a.width(), 1e-12)
    return abs(a.width() - b.width()) <= w * 1e-6 and \
        math.hypot(a.center().x() - b.center().x(), a.center().y() - b.center().y()) <= w * 1e-6


def _ease(t):
    t = max(0.0, min(1.0, t))
    return 0.5 - 0.5 * math.cos(math.pi * t)       # suave al salir y al llegar


class _Path:
    """Trayectoria óptima entre dos vistas (centro + ancho): para saltos lejanos se aleja y vuelve a acercar."""

    def __init__(self, a, b):
        self.ratio = a.height() / max(a.width(), 1e-12)
        self.c0 = (a.center().x(), a.center().y())
        self.c1 = (b.center().x(), b.center().y())
        self.w0, self.w1 = a.width(), b.width()
        self.d = math.hypot(self.c1[0] - self.c0[0], self.c1[1] - self.c0[1])
        r2 = RHO * RHO
        if self.d < self.w0 * 1e-6:          # sólo zoom, sin desplazamiento
            self.zoom_only = True
            self.S = abs(math.log(self.w1 / self.w0)) / RHO
            return
        self.zoom_only = False
        d = self.d

        def r(i):
            w = self.w1 if i else self.w0
            b_ = (self.w1 ** 2 - self.w0 ** 2 + (-1 if i else 1) * r2 * r2 * d * d) / (2 * w * r2 * d)
            return math.log(math.sqrt(b_ * b_ + 1) - b_)
        self.r0 = r(0)
        self.S = (r(1) - self.r0) / RHO

    def at(self, k):
        from qgis.core import QgsRectangle
        s = k * self.S
        if self.zoom_only:
            u = k
            w = self.w0 * (self.w1 / self.w0) ** k
        else:
            r2 = RHO * RHO
            ch = math.cosh(self.r0)
            u = self.w0 / (r2 * self.d) * (ch * math.tanh(RHO * s + self.r0) - math.sinh(self.r0))
            w = self.w0 * ch / math.cosh(RHO * s + self.r0)
        x = self.c0[0] + u * (self.c1[0] - self.c0[0])
        y = self.c0[1] + u * (self.c1[1] - self.c0[1])
        h = w * self.ratio
        return QgsRectangle(x - w / 2, y - h / 2, x + w / 2, y + h / 2)


class _Glide:
    def __init__(self, canvas, shot, after):
        from qgis.PyQt.QtCore import QObject, QTimer
        from qgis.PyQt.QtGui import QBrush, QPen
        from qgis.PyQt.QtWidgets import QGraphicsPixmapItem, QGraphicsRectItem
        self.canvas = canvas
        self.before, self.after = shot["extent"], after
        self.w, self.h = shot["size"]
        self.path = _Path(self.before, self.after)
        self.secs = min(MAX_S, max(MIN_S, 0.55 * self.path.S))
        self.t0 = time.perf_counter()
        self.done_at = None
        self.scene = canvas.scene()
        o = canvas.mapToScene(0, 0)
        self.origin = (o.x(), o.y())
        self.ground = QGraphicsRectItem(0, 0, self.w, self.h)
        self.ground.setBrush(QBrush(canvas.canvasColor()))
        self.ground.setPen(QPen(_no_pen()))
        self.ground.setZValue(OVERLAY_Z)
        self.old = QGraphicsPixmapItem(shot["pixmap"])
        self.old.setZValue(OVERLAY_Z + 1)
        self.old_dpr = shot["pixmap"].devicePixelRatio() or 1.0
        _smooth(self.old)
        self.new = None
        for item in (self.ground, self.old):
            self.scene.addItem(item)
        self.ground.setPos(*self.origin)
        self.rendered = False
        self.job = None
        self._render_new()
        canvas.mapCanvasRefreshed.connect(self._on_canvas_refreshed)

        class _Hands(QObject):   # si el usuario toca el mapa, se corta
            def __init__(self, glide):
                super().__init__()
                self.glide = glide

            def eventFilter(self, _obj, ev):  # noqa: N802
                if ev.type() in _TOUCH:
                    self.glide.finish()
                return False
        self.hands = _Hands(self)
        canvas.viewport().installEventFilter(self.hands)
        self.timer = QTimer()
        self.timer.setInterval(FRAME_MS)
        self.timer.timeout.connect(self._frame)
        self.timer.start()
        self._frame()

    def _render_new(self):
        """Dibuja aparte la vista final para el fundido (el lienzo también la dibuja por su cuenta)."""
        try:
            from qgis.core import QgsMapRendererParallelJob, QgsMapSettings
            ms = QgsMapSettings(self.canvas.mapSettings())
            self.job = QgsMapRendererParallelJob(ms)
            self.job.finished.connect(self._on_job)
            self.job.start()
        except Exception:  # noqa: BLE001
            self.job = None

    def _on_job(self):
        from qgis.PyQt.QtGui import QPixmap
        from qgis.PyQt.QtWidgets import QGraphicsPixmapItem
        job, self.job = self.job, None
        if job is None or self.scene is None:
            return
        try:
            img = job.renderedImage()
            if img.isNull():
                return
            pix = QPixmap.fromImage(img)
            self.new = QGraphicsPixmapItem(pix)
            self.new_dpr = pix.devicePixelRatio() or 1.0
            self.new.setZValue(OVERLAY_Z + 2)
            self.new.setOpacity(0.0)
            _smooth(self.new)
            self.scene.addItem(self.new)
            self.new_at = time.perf_counter()
        except Exception:  # noqa: BLE001
            self.new = None

    def _on_canvas_refreshed(self):
        self.rendered = True

    def _place(self, item, extent, view, dpr):
        ppu = self.w / max(view.width(), 1e-12)        # píxeles por unidad de mapa en esta vista
        logical_w = item.pixmap().width() / dpr
        item.setScale(extent.width() * ppu / max(logical_w, 1))
        item.setPos(self.origin[0] + (extent.xMinimum() - view.xMinimum()) * ppu,
                    self.origin[1] + (view.yMaximum() - extent.yMaximum()) * ppu)

    def _frame(self):
        if self.scene is None:
            return
        now = time.perf_counter()
        k = _ease((now - self.t0) / self.secs)
        view = self.path.at(k) if k < 1 else self.after
        try:
            self._place(self.old, self.before, view, self.old_dpr)
            if self.new is not None:
                self._place(self.new, self.after, view, self.new_dpr)
                self.new.setOpacity(min(1.0, (now - self.new_at) / 0.25))
        except RuntimeError:          # el lienzo se cerró
            self.finish()
            return
        if k >= 1:
            if self.done_at is None:
                self.done_at = now
            ready = self.rendered and (self.new is None or self.new.opacity() >= 1.0)
            if ready or now - self.done_at > WAIT_RENDER_S:
                self.finish()

    def finish(self):
        if self.scene is None:
            return
        try:
            self.timer.stop()
        except RuntimeError:
            pass
        try:
            self.canvas.mapCanvasRefreshed.disconnect(self._on_canvas_refreshed)
        except (TypeError, RuntimeError):
            pass
        try:
            self.canvas.viewport().removeEventFilter(self.hands)
        except RuntimeError:
            pass
        if self.job is not None:
            try:
                self.job.finished.disconnect(self._on_job)
                self.job.cancelWithoutBlocking()
            except (TypeError, RuntimeError, AttributeError):
                pass
            self.job = None
        for item in (self.ground, self.old, self.new):
            if item is not None:
                try:
                    self.scene.removeItem(item)
                except RuntimeError:
                    pass
        self.scene = None
        if self in _ACTIVE:
            _ACTIVE.remove(self)


def _no_pen():
    from qgis.PyQt.QtCore import Qt
    return Qt.PenStyle.NoPen if hasattr(Qt, "PenStyle") else Qt.NoPen


def _smooth(item):
    from qgis.PyQt.QtCore import Qt
    mode = getattr(Qt, "SmoothTransformation", None)
    item.setTransformationMode(mode if mode is not None else Qt.TransformationMode.SmoothTransformation)


def _touch_types():
    from qgis.PyQt.QtCore import QEvent
    names = ("MouseButtonPress", "Wheel", "KeyPress", "TouchBegin")
    out = set()
    for n in names:
        v = getattr(QEvent, n, None)
        if v is None:
            v = getattr(QEvent.Type, n)
        out.add(v)
    return out


try:
    _TOUCH = _touch_types()
except Exception:  # noqa: BLE001 - fuera de QGIS (pruebas)
    _TOUCH = set()
