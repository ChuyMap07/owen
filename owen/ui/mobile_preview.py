"""Vista previa cartográfica para un chat de Telegram autorizado expresamente en QGIS."""
from qgis.core import QgsMapRendererParallelJob, QgsMapSettings
from qgis.PyQt.QtCore import QBuffer, QIODevice, QSize, QTimer
from qgis.PyQt.QtGui import QColor

from ..core.i18n import tr
from ..core.result_review import _local

ERROR = "No pude generar el mapa. Revisa la vista y las capas en QGIS."
LOCAL = "Para compartir el mapa usa sólo capas locales visibles y una vista con extensión válida."
NOTHING = "No hay capas visibles en el mapa. Pide que muestre alguna o que haga zoom a una capa."
WAIT = "Owen está ocupado o acaba de preparar un mapa. Intenta de nuevo en unos segundos."


def _view(canvas, web=False):
    settings = QgsMapSettings(canvas.mapSettings())
    layers = settings.layers()
    size = settings.outputSize()
    if (not settings.hasValidSettings() or not layers or len(layers) > 40
            or min(size.width(), size.height()) < 1 or max(size.width(), size.height()) > 10*min(size.width(), size.height())
            or any(not l.isValid() or not (web or _local(l)) for l in layers)):
        raise ValueError
    identity = (settings.extent().toString(12), settings.rotation(), settings.destinationCrs().toWkt(),
                tuple((l.id(), l.source()) for l in layers))
    scale = min(1200/max(size.width(), size.height()), 1)
    settings.setDevicePixelRatio(1)
    settings.setOutputSize(QSize(max(1, round(size.width()*scale)), max(1, round(size.height()*scale))))
    settings.setOutputDpi(settings.outputDpi()*scale)
    settings.setBackgroundColor(QColor("white"))
    return settings, identity


def jpeg(image, side=1200, quality=83):
    if image.isNull() or max(image.width(), image.height()) > side:
        raise ValueError
    buffer = QBuffer()
    if not buffer.open(getattr(QIODevice, "OpenModeFlag", QIODevice).WriteOnly):
        raise ValueError
    if not image.save(buffer, "JPEG", quality):
        raise ValueError
    data = bytes(buffer.data())
    buffer.close()
    if len(data) > 2000000:
        raise ValueError
    return data


class MapPreview:
    def __init__(self, dialog):
        self.dialog = dialog
        self.job = None
        self.next_allowed = 0
        dialog.destroyed.connect(self._forget)

    def _forget(self, *_):
        # Qt destruye después a los hijos. En QGIS 3 el destructor del render puede emitir finished.
        self.job = None

    def cancel(self):
        job, self.job = self.job, None
        if job:
            job.cancelWithoutBlocking()

    def request(self, caption=""):
        """Con control completo también valen los mapas base web: al teléfono sólo va la imagen ya dibujada."""
        dialog = self.dialog
        s = dialog.session
        if not s or not s.owner or not s.share_map or s.whatsapp or s.clock() >= s.remote_until:
            return
        if dialog.dock.busy or self.job or s.clock() < self.next_allowed:
            dialog.reply(tr(WAIT))
            return
        self.next_allowed = s.clock()+(3 if s.full else 10)
        try:
            canvas = dialog.dock.iface.mapCanvas()
            settings, identity = _view(canvas, s.full)
            job = QgsMapRendererParallelJob(settings)
            job.setParent(dialog)
            self.job = job
        except Exception:
            dialog.reply(tr(NOTHING if s.full else LOCAL))
            return

        timer = QTimer(job)
        timer.setSingleShot(True)

        def timeout():
            if self.job is job:
                self.cancel()
                dialog.reply(tr(ERROR))

        def finished():
            if self.job is not job:
                return
            self.job = None
            timer.stop()
            if (s is not dialog.session or s.closed or not s.owner or not s.share_map
                    or s.clock() >= s.remote_until):
                return
            try:
                if (job.errors() and not s.full) or identity != _view(canvas, s.full)[1]:
                    raise ValueError
                image = jpeg(job.renderedImage())
                if not (dialog.poller.send_map(s.owner, image, caption) if caption else
                        dialog.poller.send_map(s.owner, image)):
                    raise ValueError
            except Exception:
                dialog.reply(tr(ERROR))

        timer.timeout.connect(timeout)
        timer.start(45000 if s.full else 20000)
        job.finished.connect(finished)
        # La conexión nativa se desconecta con el objeto. No llamar al envoltorio Python al destruirlo.
        job.finished.connect(job.deleteLater)
        job.start()
