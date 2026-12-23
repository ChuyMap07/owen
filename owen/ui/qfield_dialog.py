"""Owen dentro de QField: el código QR, los teléfonos autorizados y lo que piden, siempre en el hilo de QGIS."""
import math
import os
import queue
import threading
import time

from qgis.PyQt.QtCore import QCoreApplication, QObject, QSize, Qt, QTimer
from qgis.PyQt.QtGui import QColor, QImage, QPainter, QPixmap
from qgis.PyQt.QtWidgets import (QApplication, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton,
                                 QVBoxLayout, QWidget)

from ..core import i18n, phone_link, qfield_link, qr, settings, win_network
from ..core.i18n import tr
from . import data_icons, icons, theme
from .widgets import DialogHead, OptionCard
from .data_hub import _row, _text

PACKAGE = os.path.join(os.path.dirname(os.path.dirname(__file__)), "resources", "qfield")
STEPS = ("1. Conecta el teléfono a la misma red Wi-Fi que esta computadora, o esta computadora a la zona Wi-Fi del teléfono.",
         "2. En QField abre el menú lateral, toca ⋮ y entra a los complementos. Si no están ahí, ve a Configuración › General y baja "
         "hasta «Interfaz de usuario». Toca «Instalar complemento desde URL».",
         "3. Toca el icono de código QR de ese cuadro y escanea este código.",
         "4. Permite el complemento Owen. En las dos pantallas saldrá el mismo número: autorízalo aquí.")
HELP = ("¿No conecta? Las redes de hoteles, escuelas u oficinas suelen impedir que dos equipos se vean; usa la zona Wi-Fi del teléfono.")
PERMIT = ("Deja entrar a tu teléfono",
          "El Firewall de Windows no deja que el teléfono llegue a Owen. Pulsa el botón y responde «Sí» a Windows: es una sola vez.",
          "El permiso es sólo para QGIS y sólo para equipos conectados a la misma red que tú, también en redes públicas. "
          "Además, Owen contesta únicamente a los teléfonos que autorices aquí.")
DENIED = ("Windows no dio el permiso. Vuelve a intentarlo o, si es la red de tu casa u oficina, márcala como «Red privada» en la "
          "configuración de Windows y permite QGIS en su Firewall.")
SIDE = 1100
QUALITY = 68        # el teléfono descifra la imagen: pesa más el tamaño que un poco de nitidez


class Bridge(QObject):
    """Atiende lo que piden los teléfonos. El hilo de red sólo deja la orden y espera la respuesta."""
    def __init__(self, dock):
        super().__init__(dock)
        self.dock = dock
        self.phones = qfield_link.Phones(settings.data_dir())
        self.awake = phone_link.Awake()
        self.server = None
        self.job = None
        self.canvas_rev = 1
        self.timer = QTimer(self)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.tick)

    # ---- vida
    def start(self):
        if self.server:
            return True
        log = self.dock.chat.log
        log.closed = False
        server = qfield_link.Server(self.phones, log, PACKAGE, i18n.lang())
        if not server.start():
            return False
        self.server = server
        log.set_state(self.state())
        self.dock.iface.mapCanvas().mapCanvasRefreshed.connect(self._refreshed)
        self.timer.start()
        self.keep_awake()
        return True

    def stop(self):
        self.timer.stop()
        self.awake.set(False)
        job, self.job = self.job, None
        if job:
            job[0].cancelWithoutBlocking()
        if self.server:
            self.server.stop()
            self.server = None
            try:
                self.dock.iface.mapCanvas().mapCanvasRefreshed.disconnect(self._refreshed)
            except (TypeError, RuntimeError):
                pass

    def keep_awake(self):
        self.awake.set(bool(self.server and self.phones.items and self.phones.options.get("awake")))

    def _refreshed(self):
        self.canvas_rev += 1

    # ---- estado que ve el teléfono
    def state(self):
        dock = self.dock
        project = dock.tools.project
        modal = self.modal()
        text = ""
        if modal is not None:
            from ..core.remote_full import clean
            body = getattr(modal, "text", None)
            body = body() if callable(body) else ""
            text = clean(" · ".join(t for t in (modal.windowTitle(), body if isinstance(body, str) else "") if t),
                         300, translate=False) or "QGIS"
        chat = dock.chat
        return {"busy": dock.busy, "pending": dock._pending is not None, "modal": text,
                "think": chat._thinking_text if chat._thinking is not None else "",
                "project": project.title() or project.baseName() or tr("Proyecto sin guardar"),
                "layouts": sorted(l.name() for l in project.layoutManager().printLayouts())[:60],
                "canvas": self.canvas_rev}

    def modal(self):
        modal = QApplication.activeModalWidget()
        return None if isinstance(modal, QFieldDialog) else modal

    def tick(self):
        server = self.server
        if not server:
            return
        for _ in range(5):
            try:
                call = server.calls.get_nowait()
            except queue.Empty:
                break
            if call.phone not in self.phones.items:
                call.reply(e="unknown")
                continue
            try:
                getattr(self, "do_"+call.op)(call, call.args)
            except Exception:  # noqa: BLE001 - nada de lo que mande el teléfono debe romper QGIS
                call.reply(e="error", text=tr("No se pudo completar. Revisa QGIS."))
        server.log.set_state(self.state())

    # ---- órdenes
    def do_say(self, call, args):
        dock, text = self.dock, args.get("text")
        text = text.strip()[:4000] if isinstance(text, str) else ""
        if not text:
            call.reply(e="bad")
        elif self.modal() is not None:
            call.reply(e="modal", text=tr("QGIS tiene una ventana abierta. Ciérrala para seguir."))
        elif dock._pending is not None:
            call.reply(e="busy", text=tr("Primero acepta o cancela el plan."))
        elif dock.busy or dock._recorder is not None:
            call.reply(e="busy", text=tr("Owen está ocupado. Espera a que termine o detenlo."))
        else:
            draft = dock.input.toPlainText()
            try:
                dock._send_text(text, phone=True)
            finally:
                if draft:
                    dock.input.setPlainText(draft)
            call.reply(ok=True)

    def do_plan(self, call, args):
        dock = self.dock
        card = dock._plan_card
        if dock._pending is None or card is None or card.log_id != args.get("id"):
            call.reply(e="stale", text=tr("Ese plan ya no está pendiente."))
        elif args.get("ok") is not True:
            dock._reject_plan()
            call.reply(ok=True)
        elif not self.phones.options.get("edits", True):
            call.reply(e="desk", text=tr("En QGIS está desactivado aceptar cambios desde el teléfono."))
        elif dock._desk_only(dock._pending):
            call.reply(e="desk", text=tr("Este plan sólo se puede aceptar frente a QGIS."))
        else:
            dock._phone_turn = True
            dock._confirm_plan()
            call.reply(ok=True)

    def do_stop(self, call, _args):
        self.dock.stop()
        call.reply(ok=True)

    def do_close(self, call, _args):
        modal = self.modal()
        if modal is not None:
            modal.reject() if isinstance(modal, QDialog) else modal.close()
        call.reply(ok=True)

    def do_point(self, call, args):
        from ..tools import phone_tools
        lat, lon, acc, note = (args.get(k) for k in ("lat", "lon", "acc", "note"))
        if not (_number(lat, 90) and _number(lon, 180)):
            call.reply(e="bad")
            return
        note = " ".join(note.split())[:500] if isinstance(note, str) else ""
        _fid, total = phone_tools.add_point(self.dock.tools, float(lat), float(lon), note,
                                            accuracy=float(acc) if _number(acc, 1e5) else None)
        text = tr("Punto guardado en «Puntos del teléfono» (%d en total).") % total
        self.dock.chat.add_note("📍 "+text+(" "+note if note else ""))
        call.reply(ok=True, text=text)

    def do_image(self, call, args):
        entry = self.dock.chat.log.get(args.get("id"))
        image = QImage(entry["_path"]) if entry and entry.get("_path") else QImage()
        if image.isNull():
            call.reply(e="gone", text=tr("Esa imagen ya no existe."))
            return
        call.reply(ok=True, _blob=_compact(image))

    def do_layout(self, call, args):
        from ..tools import phone_tools
        layout = self.dock.tools.project.layoutManager().layoutByName(str(args.get("name")))
        pages = layout.pageCollection().pageCount() if layout is not None else 0
        page = args.get("page")
        if not pages or type(page) is not int or not 0 <= page < pages:
            call.reply(e="gone", text=tr("Ese layout ya no existe."))
        elif self.dock._exec is not None:
            call.reply(e="busy", text=tr("Owen está ocupado. Espera a que termine o detenlo."))
        else:
            call.reply(ok=True, pages=pages, _blob=phone_tools.layout_jpeg(layout, page, 1400, QUALITY))

    def do_map(self, call, args):
        from qgis.core import (QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsMapRendererParallelJob,
                               QgsMapSettings, QgsPointXY, QgsRectangle)
        w, h, view, at = (args.get(k) for k in ("w", "h", "view", "at"))
        if not (type(w) is int and type(h) is int and 50 <= w <= 1400 and 50 <= h <= 1400):
            call.reply(e="bad")
            return
        canvas = self.dock.iface.mapCanvas()
        ms = QgsMapSettings(canvas.mapSettings())
        if not ms.layers():
            call.reply(e="empty", text=tr("No hay capas visibles en el mapa de QGIS."))
            return
        ms.setDevicePixelRatio(1)
        ms.setOutputDpi(max(96, min(220, 96*max(w, h)/650)))
        ms.setBackgroundColor(QColor("white"))
        if isinstance(view, list) and len(view) == 4 and all(_number(v, 1e9) for v in view) \
                and view[0] < view[2] and view[1] < view[3]:
            ms.setRotation(0)
            ms.setExtent(QgsRectangle(*map(float, view)))
        ms.setOutputSize(QSize(w, h))
        spot = None
        if isinstance(at, list) and len(at) == 2 and _number(at[0], 90) and _number(at[1], 180):
            wgs = QgsCoordinateReferenceSystem("EPSG:4326")
            spot = QgsCoordinateTransform(wgs, ms.destinationCrs(), self.dock.tools.project).transform(
                QgsPointXY(float(at[1]), float(at[0])))
            box = ms.visibleExtent()
            ms.setRotation(0)
            ms.setExtent(QgsRectangle.fromCenterAndSize(spot, box.width(), box.height()))
        if not ms.hasValidSettings():
            call.reply(e="empty", text=tr("El mapa de QGIS todavía no tiene una vista válida."))
            return
        if self.job:
            self.job[0].cancelWithoutBlocking()
            self.job[1].reply(e="old")
        job = QgsMapRendererParallelJob(ms)
        self.job = (job, call)
        rev, extent, pixel = self.canvas_rev, ms.visibleExtent(), ms.mapToPixel()

        def done():
            if not self.job or self.job[0] is not job:
                return
            self.job = None
            try:
                image = job.renderedImage()
                if spot is not None:
                    _mark(image, pixel.transform(spot))
                call.reply(ok=True, canvas=rev, _blob=_compact(image),
                           extent=[extent.xMinimum(), extent.yMinimum(), extent.xMaximum(), extent.yMaximum()])
            except (ValueError, RuntimeError):
                call.reply(e="error", text=tr("No se pudo completar. Revisa QGIS."))
        job.finished.connect(done)
        job.finished.connect(job.deleteLater)
        job.start()


def _number(value, limit):
    return type(value) in (int, float) and math.isfinite(value) and abs(value) <= limit


def _compact(image):
    from .mobile_preview import jpeg
    if max(image.width(), image.height()) > SIDE:
        keep = getattr(Qt, "AspectRatioMode", Qt).KeepAspectRatio
        image = image.scaled(SIDE, SIDE, keep, getattr(Qt, "TransformationMode", Qt).SmoothTransformation)
    if image.hasAlphaChannel():             # una gráfica transparente saldría con fondo negro en JPEG
        flat = QImage(image.size(), getattr(QImage, "Format", QImage).Format_RGB32)
        flat.fill(QColor("white"))
        painter = QPainter(flat)
        painter.drawImage(0, 0, image)
        painter.end()
        image = flat
    return jpeg(image, SIDE, QUALITY)


def _mark(image, point):
    painter = QPainter(image)
    painter.setRenderHint(getattr(QPainter, "RenderHint", QPainter).Antialiasing)
    r = max(7, image.width()//80)
    x, y = int(point.x()), int(point.y())
    for size, color in ((r+3, "white"), (r, "#1a73e8")):
        painter.setPen(QColor(color))
        painter.setBrush(QColor(color))
        painter.drawEllipse(x-size, y-size, 2*size, 2*size)
    painter.end()


class QFieldDialog(QDialog):
    def __init__(self, dock):
        super().__init__(dock)
        self.dock = dock
        self.bridge = Bridge(dock)
        self.shown = None
        self.problem = ""
        self.setObjectName("OwenQField")
        self.setWindowTitle(tr("Owen · QField"))
        self.resize(600, 560)
        t = theme.tokens()
        self.setStyleSheet(theme.dialog_qss(t, self.objectName()) + """
            QFrame#ask { background: %(accent_soft)s; border: 1px solid %(accent)s; border-radius: 8px; }
            QFrame#notice { background: %(bg_surface)s; border: 1px solid %(warning)s; border-radius: 8px; }
            QLabel#number { color: %(accent_text)s; font-size: 30px; font-weight: bold; }""" % t)
        v = QVBoxLayout(self)
        v.setContentsMargins(19, 16, 19, 18)
        v.setSpacing(10)
        v.addWidget(DialogHead(t, data_icons.icon("qfield"), tr("Owen dentro de QField"),
                               tr("El mismo chat de aquí, el mapa y los layouts, en tu teléfono.")))
        # --- petición de permiso
        self.ask = QFrame()
        self.ask.setObjectName("ask")
        box = QVBoxLayout(self.ask)
        self.who = _text("")
        self.number = QLabel()
        self.number.setObjectName("number")
        self.number.setAlignment(getattr(Qt, "AlignmentFlag", Qt).AlignCenter)
        yes = theme.set_class(QPushButton(tr("Autorizar")), "primary")
        no = QPushButton(tr("Rechazar"))
        yes.clicked.connect(self.accept_phone)
        no.clicked.connect(self.reject_phone)
        for w in (self.who, self.number):
            box.addWidget(w)
        box.addLayout(_row(no, yes))
        v.addWidget(self.ask)
        # --- lo que falta en Windows
        self.waits = self.asking = self.denied = False      # falta el permiso; se está pidiendo; dijeron que no
        self._shape = None
        self.networks, self._checking, self._checked, self._result, self._answer = {}, False, 0.0, None, None
        self.warn = QFrame()
        self.warn.setObjectName("notice")
        box = QVBoxLayout(self.warn)
        title, self.warn_text, detail = (_text(s) for s in PERMIT)
        title.setStyleSheet("font-weight: bold;")
        detail.setStyleSheet(theme.muted(t, 11))
        self.fix = theme.set_class(QPushButton(tr("Permitir mi teléfono")), "primary")
        self.fix.clicked.connect(self.permit)
        for w in (title, self.warn_text, detail):
            box.addWidget(w)
        box.addLayout(_row(self.fix))
        self.warn.hide()
        v.addWidget(self.warn)
        # --- código
        self.pairing = QWidget()
        form = QVBoxLayout(self.pairing)
        form.setContentsMargins(0, 0, 0, 0)
        sides, steps = QHBoxLayout(), QVBoxLayout()     # pasos y código lado a lado: así cabe en pantallas bajas
        sides.setSpacing(14)
        for step in STEPS:
            steps.addWidget(_text(step))
        steps.addStretch(1)
        sides.addLayout(steps, 1)
        self.qr = QLabel()
        self.qr.setAlignment(getattr(Qt, "AlignmentFlag", Qt).AlignCenter)
        sides.addWidget(self.qr)
        form.addLayout(sides)
        self.address = QLabel()
        self.address.setTextInteractionFlags(getattr(Qt, "TextInteractionFlag", Qt).TextSelectableByMouse)
        self.address.setAlignment(getattr(Qt, "AlignmentFlag", Qt).AlignCenter)
        form.addWidget(self.address)
        self.network = QComboBox()
        self.network.currentIndexChanged.connect(self.change_network)
        self.pick = QWidget()
        line = QHBoxLayout(self.pick)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(QLabel(tr("Red")))
        line.addWidget(self.network, 1)
        form.addWidget(self.pick)
        tip = _text(HELP)
        tip.setStyleSheet(theme.muted(t, 11))
        form.addWidget(tip)
        v.addWidget(self.pairing)
        self.status = _text("")
        v.addWidget(self.status)
        # --- teléfonos
        self.phones = QVBoxLayout()
        v.addLayout(self.phones)
        self.add = QPushButton(tr("Conectar otro teléfono"))
        self.add.clicked.connect(self.new_code)
        theme.outline(self.add, icons.phone_icon, t)
        v.addWidget(self.add)
        options = self.bridge.phones.options
        card = OptionCard(t)
        self.edits = card.switch(tr("Aceptar cambios desde el teléfono"), "")
        self.edits.setChecked(options.get("edits", True))
        self.keep = card.switch(tr("No suspender esta computadora mientras QGIS esté abierto"), "")
        self.keep.setChecked(options.get("awake", False))
        for w in (self.edits, self.keep):
            w.toggled.connect(self.save_options)
        v.addWidget(card)
        v.addStretch(1)
        self.timer = QTimer(self)
        self.timer.setInterval(500)
        self.timer.timeout.connect(self.refresh)

    # ---- vida
    def open(self):
        self.problem = ""
        self._checked = 0.0
        self.denied = False
        self.warn_text.setText(tr(PERMIT[1]))
        self.waits = not self.bridge.server and win_network.unknown(self.program())
        if not self.waits:              # escuchar dispara la pregunta de Windows: antes se explica y se pide el permiso exacto
            self.connect_now()
        self.shown = None
        self.refresh()
        self.timer.start()
        self.show()
        self.raise_()
        self.activateWindow()

    def connect_now(self):
        if not self.bridge.start():
            self.problem = tr("Otra ventana de QGIS o un programa ya usa esta conexión. Ciérralo y vuelve a intentar.")
        elif not self.bridge.phones.items:
            self.new_code()

    # ---- la red en Windows
    @staticmethod
    def program():
        return QCoreApplication.applicationFilePath()

    def permit(self):
        """Pide a Windows el permiso para el teléfono; la espera va en otro hilo."""
        if self.asking:
            return
        self.asking = True
        self.fix.setEnabled(False)
        program, window = self.program(), int(self.winId())

        def work():
            try:
                self._answer = win_network.allow_phone(program, list(qfield_link.PORTS), window)
            except Exception:  # noqa: BLE001 - sin permiso todo sigue igual y se explica en la ventana
                self._answer = False
        threading.Thread(target=work, daemon=True).start()

    def watch_network(self, online):
        """Mientras se conecta, revisa cada pocos segundos y en otro hilo si Windows deja entrar al teléfono."""
        if self._answer is not None:
            allowed, self._answer = self._answer, None
            self.asking, self.waits, self.denied, self._checked = False, not allowed, not allowed, 0.0
            self.fix.setEnabled(True)
            self.warn_text.setText(tr(PERMIT[1] if allowed else DENIED))
            if not self.bridge.server:
                self.connect_now()
        if self._result is not None:
            (host, (allowed, found)), self._result = self._result, None
            self._checking = False
            if found and found != self.networks:
                self.networks = found
                self.name_networks()
            if host == self.host() and not self.asking:
                self.waits = not allowed
        if online:
            self.waits = False
        elif (os.name == "nt" and self.bridge.server and self.host() and not self._checking and not self.asking
              and time.monotonic()-self._checked > 8):
            self._checking, self._checked = True, time.monotonic()
            host, program = self.host(), self.program()

            def work():
                self._result = (host, win_network.check(host, program))
            threading.Thread(target=work, daemon=True).start()
        self.warn.setVisible(self.waits)

    def fit(self):
        """Crece a lo alto cuando aparece el código, sin salirse de la pantalla."""
        need = self.layout().totalHeightForWidth(self.width()) if self.layout().hasHeightForWidth() else self.layout().sizeHint().height()
        screen = self.screen()
        if need > self.height():
            self.resize(self.width(), min(need, screen.availableGeometry().height()-40) if screen else need)

    def host(self):
        return self.network.currentData() or ""

    def name_networks(self):
        """«192.168.1.6 · Wi-Fi»: con varias redes, el nombre dice cuál es la del teléfono."""
        for i in range(self.network.count()):
            ip = self.network.itemData(i)
            name = self.networks.get(ip, ("",))[0]
            self.network.setItemText(i, "%s · %s" % (ip, name) if name else ip)

    def resume(self):
        """Al abrir QGIS, si ya hay un teléfono autorizado."""
        self.bridge.start()
        self.refresh()

    def shutdown(self):
        self.timer.stop()
        self.bridge.stop()
        self.hide()

    def hideEvent(self, event):  # noqa: N802
        """Sin esta ventana a la vista nadie puede pedir permiso, y sin teléfonos no queda nada escuchando."""
        super().hideEvent(event)
        if event.spontaneous():         # QGIS minimizado: la ventana sigue abierta
            return
        self.timer.stop()
        if self.bridge.server:
            self.bridge.server.close_link()
            if not self.bridge.phones.items:
                self.bridge.stop()

    # ---- emparejar
    def new_code(self):
        server = self.bridge.server
        if not server and not self.bridge.start():
            return
        server = self.bridge.server
        server.new_link()
        found = qfield_link.addresses()
        self.network.blockSignals(True)
        self.network.clear()
        for ip in found:
            self.network.addItem(ip, ip)
        self.name_networks()
        self.network.blockSignals(False)
        self.pick.setVisible(len(found) > 1)
        self.draw()
        self.refresh()

    def change_network(self, *_):
        self._checked = 0.0
        self.draw()

    def draw(self, *_):
        server, host = self.bridge.server, self.host()
        if not server or not server.link or not host:
            self.qr.clear()
            self.address.setText("")
            return
        url = server.url(host)
        rows = qr.matrix(url)
        side = len(rows)+8
        image = QImage(side, side, getattr(QImage, "Format", QImage).Format_RGB32)
        image.fill(0xFFFFFFFF)
        for r, row in enumerate(rows):
            for c, dark in enumerate(row):
                if dark:
                    image.setPixel(c+4, r+4, 0xFF000000)
        ratio = self.devicePixelRatioF()
        image = image.scaled(side*math.ceil(5*ratio), side*math.ceil(5*ratio))
        image.setDevicePixelRatio(ratio)
        self.qr.setPixmap(QPixmap.fromImage(image))
        self.qr.setMinimumSize(side*5, side*5)      # un código recortado no se puede escanear
        self.address.setText(url)

    def accept_phone(self):
        c = self.bridge.server.candidate if self.bridge.server else None
        if c and c["kid"] == self.shown:
            self.bridge.server.accept(c["kid"])
            self.bridge.keep_awake()
        self.refresh()

    def reject_phone(self):
        if self.bridge.server:
            self.bridge.server.reject()
            self.new_code()

    def save_options(self, *_):
        phones = self.bridge.phones
        phones.options.update(edits=self.edits.isChecked(), awake=self.keep.isChecked())
        phones.save()
        self.bridge.keep_awake()

    def forget(self, kid):
        self.bridge.server.forget(kid) if self.bridge.server else None
        self.bridge.keep_awake()
        self.refresh()

    def refresh(self):
        server, phones = self.bridge.server, self.bridge.phones.items
        self.watch_network(bool(server and (server.candidate or any(server.online(k) for k in phones))))
        server = self.bridge.server
        link = server.link if server else None
        if link and not link.alive() and not server.candidate:
            self.new_code()             # el código dura 15 minutos: se renueva solo mientras se ve
            return
        c = server.candidate if server else None
        self.shown = c["kid"] if c else None
        self.ask.setVisible(bool(c))
        if c:
            self.who.setText(tr("%s quiere conectarse. Autorízalo sólo si ves este número en su pantalla:") % c["name"])
            self.number.setText(c["number"])
        self.pairing.setVisible(bool(link) and not c and (self.denied or not self.waits))     # sin permiso, escanear no sirve
        if self.waits:
            self.status.setText("")
        elif link and not self.network.count():
            self.status.setText(tr("Esta computadora no está conectada a ninguna red. Conéctala y vuelve a abrir esta ventana."))
        elif not server:
            self.status.setText(self.problem)
        else:
            self.status.setText("" if link or not phones else tr("Listo. En la pantalla de inicio de QField toca «Ver mi QGIS»."))
        self.add.setVisible(bool(server and phones and not link))
        shape = (self.waits, self.denied, bool(link), bool(c))
        if shape != self._shape:            # sólo al cambiar lo que se ve: después manda el tamaño que ponga la persona
            self._shape = shape
            QTimer.singleShot(0, self.fit)
        rows = [(kid, p["name"], p["since"], bool(server and server.online(kid))) for kid, p in phones.items()]
        if rows != getattr(self, "_rows", None):
            self._rows = rows
            while self.phones.count():
                w = self.phones.takeAt(0).widget()
                w.hide()
                w.deleteLater()
            for kid, name, since, online in rows:
                t = theme.tokens()
                line = QFrame()
                line.setProperty("class", "card")
                h = QHBoxLayout(line)
                h.setContentsMargins(12, 8, 8, 8)
                h.setSpacing(10)
                picture = QLabel()
                picture.setPixmap(icons.phone_icon(t["accent_text" if online else "text_muted"], 20).pixmap(20, 20))
                h.addWidget(picture)
                h.addWidget(_text("%s · %s" % (name, tr("conectado") if online else since)), 1)
                b = theme.outline(QPushButton(tr("Quitar")), icons.trash_icon, t)
                b.clicked.connect(lambda _=False, k=kid: self.forget(k))
                h.addWidget(b)
                self.phones.addWidget(line)
